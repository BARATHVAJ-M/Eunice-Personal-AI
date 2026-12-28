"""Continuous Observe-Diff-Decide-Act Task Controller (100% Offline Local LLM)."""
import asyncio
import hashlib
import json
import time
from typing import Any, AsyncGenerator, Dict, Optional

from eunice.core.orchestrator import CognitiveOrchestrator
from eunice.core.planning.decomposer import _normalize_tool_and_action
from eunice.core.planning.dependency_graph import DependencyGraphBuilder
from eunice.core.planning.goal_planner import GoalPlanner
from eunice.core.schemas.contracts import (
    ContinuousGoalSpec,
    StepAction,
    StepStatus,
    Task,
    TaskStatus,
    TaskStep,
)
from eunice.core.schemas.events import CoreEvent, EventType
from eunice.foundation.utils.logger import logger
from eunice.storage.contracts.task_repo import ITaskRepository
from .schemas import TaskStreamEvent
from .synthesizer import TaskResponseSynthesizer


def _normalize_for_hash(value: Any) -> Any:
    if isinstance(value, str):
        return " ".join(value.split())
    if isinstance(value, list):
        return [_normalize_for_hash(item) for item in value]
    if isinstance(value, dict):
        return {str(k): _normalize_for_hash(v) for k, v in value.items()}
    return value


def _hash_observation(observation: Dict[str, Any]) -> str:
    normalized = _normalize_for_hash(observation)
    canonical = json.dumps(normalized, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ContinuousTaskController:
    """Drives bounded continuous observe-diff-decide-act loops using CognitiveOrchestrator."""

    def __init__(
        self,
        orchestrator: CognitiveOrchestrator,
        task_repo: ITaskRepository,
        planner: GoalPlanner,
        synthesizer: TaskResponseSynthesizer,
    ):
        self._orchestrator = orchestrator
        self._task_repo = task_repo
        self._planner = planner
        self._synthesizer = synthesizer

    @staticmethod
    def _to_stream_event(core_ev: CoreEvent, conversation_id: str) -> TaskStreamEvent:
        ev_payload = dict(core_ev.payload or {})
        ev_payload.setdefault("conversation_id", conversation_id)
        return TaskStreamEvent(
            event_type=core_ev.event_type.value,
            task_id=core_ev.task_id,
            step_id=core_ev.step_id,
            payload=ev_payload,
        )

    def _is_cancelled(self, task: Task) -> bool:
        return (
            self._orchestrator.is_task_cancelled(task.task_id)
            or task.status == TaskStatus.CANCELLED
        )

    async def _cancellable_sleep(self, task: Task, seconds: float) -> bool:
        """Sleeps in short 0.2s slices so Kill Switch cancellation wakes immediately."""
        remaining = max(0.0, float(seconds))
        while remaining > 0.0:
            if self._is_cancelled(task):
                return True
            slice_dur = min(0.2, remaining)
            await asyncio.sleep(slice_dur)
            remaining -= slice_dur
        return self._is_cancelled(task)

    @staticmethod
    async def _observe(driver: Any, spec: ContinuousGoalSpec) -> Dict[str, Any]:
        """Performs a SAFE, zero-LLM screen or DOM observation."""
        if spec.watch_tool == "web":
            web_conn = (
                driver.get_connector("web")
                if hasattr(driver, "get_connector")
                else driver._registry.get("web")
            )
            if web_conn is None or getattr(web_conn, "browser_session", None) is None:
                return {
                    "status": "no_active_page",
                    "message": "Web browser connector unavailable.",
                }
            try:
                dom_snapshot = await web_conn.browser_session.extract_compact_dom()
                return dom_snapshot if isinstance(dom_snapshot, dict) else {"snapshot": dom_snapshot}
            except RuntimeError as exc:
                return {"status": "no_active_page", "message": str(exc)}
            except Exception as exc:
                return {"status": "observe_error", "message": str(exc)}

        target = (spec.watch_target or "").strip()
        if target:
            res = await driver.execute_action(
                StepAction(
                    tool_name="desktop",
                    action="inspect_window",
                    parameters={
                        "window_title": target,
                        "max_depth": 4,
                        "max_elements": 50,
                        "prioritize_tail": True,
                    },
                )
            )
            if res.success and isinstance(res.output, dict):
                return res.output

            lw_res = await driver.execute_action(
                StepAction(
                    tool_name="desktop",
                    action="list_windows",
                    parameters={"limit": 10},
                )
            )
            if lw_res.success and isinstance(lw_res.output, dict):
                return {
                    "inspect_error": res.error or "Target window not found.",
                    "windows": lw_res.output.get("windows", []),
                }
            return {"error": res.error or lw_res.error or "Desktop observation failed."}

        lw_res = await driver.execute_action(
            StepAction(
                tool_name="desktop",
                action="list_windows",
                parameters={"limit": 10},
            )
        )
        if lw_res.success and isinstance(lw_res.output, dict):
            return lw_res.output
        return {"error": lw_res.error or "Desktop list_windows failed."}

    async def run(
        self,
        task: Task,
        spec: ContinuousGoalSpec,
        resolved_model: str,
        conversation_id: str,
    ) -> AsyncGenerator[TaskStreamEvent, None]:
        """Executes initial steps, then runs the bounded observe-diff-decide-act loop."""
        final_status = TaskStatus.CANCELLED
        loop_summary: Optional[str] = None
        fatal_error = False

        try:
            begin_ev = await self._orchestrator.begin_task(task)
            yield self._to_stream_event(begin_ev, conversation_id)

            driver = self._orchestrator.get_execution_driver()
            step_outputs: Dict[int, Any] = {}
            had_initial_steps = bool(task.steps)
            initial_denied = False

            if had_initial_steps:
                while True:
                    if self._is_cancelled(task):
                        break
                    runnable = DependencyGraphBuilder.get_runnable_steps(task.steps)
                    if not runnable:
                        skipped_evs = await self._orchestrator.mark_blocked_steps_skipped(task)
                        for sk_ev in skipped_evs:
                            yield self._to_stream_event(sk_ev, conversation_id)
                        now = time.time()
                        for pending in task.steps:
                            if pending.status == StepStatus.PENDING:
                                pending.status = StepStatus.FAILED
                                pending.error = "Unresolvable step dependency or cycle."
                                pending.completed_at = now
                                await self._task_repo.update_step(pending)
                        break

                    for step in runnable:
                        if self._is_cancelled(task):
                            break
                        async for core_ev in self._orchestrator.append_and_execute_step(
                            task=task,
                            step=step,
                            step_outputs=step_outputs,
                        ):
                            yield self._to_stream_event(core_ev, conversation_id)
                        if step.status == StepStatus.FAILED and "User denied" in (step.error or ""):
                            initial_denied = True
                            break
                        if self._is_cancelled(task):
                            break

                    if initial_denied or self._is_cancelled(task):
                        break

            if self._is_cancelled(task):
                final_status = TaskStatus.CANCELLED
            elif initial_denied or (
                had_initial_steps and not any(s.status == StepStatus.COMPLETED for s in task.steps)
            ):
                fatal_error = True
            else:
                deadline = time.monotonic() + float(spec.duration_seconds)
                last_obs_hash: Optional[str] = None
                llm_turns = 0

                while (
                    time.monotonic() < deadline
                    and llm_turns < spec.max_iterations
                    and not self._is_cancelled(task)
                ):
                    observation = await self._observe(driver, spec)
                    if self._is_cancelled(task):
                        break

                    obs_hash = _hash_observation(observation)
                    if last_obs_hash is not None and obs_hash == last_obs_hash:
                        remaining_time = deadline - time.monotonic()
                        if remaining_time <= 0:
                            break
                        await self._cancellable_sleep(
                            task,
                            min(float(spec.poll_interval_seconds), remaining_time),
                        )
                        continue

                    last_obs_hash = obs_hash
                    llm_turns += 1
                    remaining_seconds = max(0, int(round(deadline - time.monotonic())))
                    recent_steps = [
                        {
                            "order": s.order,
                            "description": s.description,
                            "tool": f"{s.action.tool_name}.{s.action.action}",
                            "status": s.status.value,
                            "output": s.output if s.status == StepStatus.COMPLETED else None,
                            "error": s.error,
                        }
                        for s in task.steps[-4:]
                    ]

                    decision = await self._planner.decide_next_step(
                        loop_objective=spec.loop_objective,
                        watch_tool=spec.watch_tool,
                        remaining_seconds=remaining_seconds,
                        recent_steps=recent_steps,
                        observation=observation,
                        model_name=resolved_model,
                    )
                    if self._is_cancelled(task):
                        break

                    status_val = str(decision.get("status", "wait")).strip().lower()
                    if status_val == "done":
                        loop_summary = str(decision.get("summary") or "").strip() or None
                        break

                    if status_val == "wait":
                        remaining_time = deadline - time.monotonic()
                        if remaining_time <= 0:
                            break
                        await self._cancellable_sleep(
                            task,
                            min(float(spec.poll_interval_seconds), remaining_time),
                        )
                        continue

                    if status_val == "act":
                        raw_action = (
                            decision.get("action")
                            if isinstance(decision.get("action"), dict)
                            else {}
                        )
                        tool_name, action_name = _normalize_tool_and_action(
                            raw_action.get("tool_name") or spec.watch_tool,
                            raw_action.get("action"),
                        )
                        raw_params = raw_action.get("parameters")
                        step_action = StepAction(
                            tool_name=tool_name,
                            action=action_name,
                            parameters=raw_params if isinstance(raw_params, dict) else {},
                        )
                        description = str(
                            decision.get("description") or f"{tool_name}.{action_name}"
                        ).strip()
                        new_step = TaskStep(
                            task_id=task.task_id,
                            order=len(task.steps) + 1,
                            description=description,
                            action=step_action,
                            risk_level=CognitiveOrchestrator.evaluate_step_risk(
                                step_action, driver
                            ),
                        )
                        task.steps.append(new_step)
                        await self._task_repo.save_task(task)

                        async for core_ev in self._orchestrator.append_and_execute_step(
                            task=task,
                            step=new_step,
                            step_outputs=step_outputs,
                        ):
                            yield self._to_stream_event(core_ev, conversation_id)

                        if new_step.status == StepStatus.FAILED:
                            last_obs_hash = None
                            if "User denied" in (new_step.error or ""):
                                fatal_error = True
                                break
                        if self._is_cancelled(task):
                            break

            if self._is_cancelled(task):
                final_status = TaskStatus.CANCELLED
            elif not fatal_error and (
                any(s.status == StepStatus.COMPLETED for s in task.steps)
                or loop_summary is not None
                or not any(s.status == StepStatus.FAILED for s in task.steps)
            ):
                final_status = TaskStatus.COMPLETED
            else:
                final_status = TaskStatus.FAILED

            await self._orchestrator.finish_task(task, final_status)
            if final_status == TaskStatus.CANCELLED:
                task.result_summary = self._synthesizer.format_fallback_summary(
                    goal=task.user_goal,
                    status_label=final_status.value,
                    steps=task.steps,
                )
            elif task.steps:
                task.result_summary = await self._synthesizer.synthesize_task(
                    task, model_name=resolved_model
                )
                if loop_summary and loop_summary not in (task.result_summary or ""):
                    task.result_summary = f"{task.result_summary}\n\n{loop_summary}"
            elif loop_summary:
                task.result_summary = loop_summary
            else:
                task.result_summary = self._synthesizer.format_fallback_summary(
                    goal=task.user_goal,
                    status_label=final_status.value,
                    steps=task.steps,
                )

            await self._task_repo.save_task(task)
            yield TaskStreamEvent(
                event_type=EventType.TASK_STATUS_CHANGED.value,
                task_id=task.task_id,
                payload={
                    "conversation_id": conversation_id,
                    "status": task.status.value,
                    "summary": task.result_summary,
                    "task": task.model_dump(),
                },
            )
        except asyncio.CancelledError:
            final_status = TaskStatus.CANCELLED
            raise
        except Exception as exc:
            logger.error(f"ContinuousTaskController error for task '{task.task_id}': {exc}")
            final_status = TaskStatus.FAILED
            raise
        finally:
            try:
                await asyncio.shield(self._orchestrator.finish_task(task, final_status))
            except Exception:
                pass
