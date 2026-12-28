"""Shared Goal Planner: Turns user goals into validated Task DAGs, continuous specs, or clarification prompts."""
import asyncio
from dataclasses import dataclass
import inspect
import json
from typing import Any, Callable, Dict, List, Optional

from eunice.core.memory import UnifiedMemoryService
from eunice.core.planning.decomposer import GoalDecomposer
from eunice.core.schemas.contracts import ContinuousGoalSpec, Task
from eunice.foundation.config import settings
from eunice.foundation.utils.logger import logger
from eunice.models import OllamaClient, OllamaConnectionError, PromptBuilder

_VALID_NEXT_STATUSES = frozenset({"act", "wait", "done"})

_PLAN_STEP_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "description": {"type": "string"},
        "action": {
            "type": "object",
            "properties": {
                "tool_name": {"type": "string"},
                "action": {"type": "string"},
                "parameters": {"type": "object"},
            },
            "required": ["tool_name", "action", "parameters"],
        },
        "risk_level": {"type": "string", "enum": ["SAFE", "ELEVATED", "CRITICAL"]},
        "dependencies": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["description", "action"],
}

_PLAN_OUTPUT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "mode": {"type": "string", "enum": ["dag", "continuous"]},
        "steps": {"type": "array", "items": _PLAN_STEP_SCHEMA},
        "initial_steps": {"type": "array", "items": _PLAN_STEP_SCHEMA},
        "loop_objective": {"type": "string"},
        "watch_tool": {"type": "string"},
        "watch_target": {"type": "string"},
        "duration_seconds": {"type": "number"},
        "poll_interval_seconds": {"type": "number"},
        "needs_clarification": {"type": "boolean"},
        "message": {"type": "string"},
    },
}


@dataclass(frozen=True)
class PlanOutcome:
    """Result of planning a goal: either an executable Task (DAG or continuous) or a clarification message."""
    task: Optional[Task] = None
    continuous_spec: Optional[ContinuousGoalSpec] = None
    clarification_message: Optional[str] = None
    error_message: Optional[str] = None


class GoalPlanner:
    """Single shared planner used by both interactive TaskRunner and SchedulerService."""

    def __init__(
        self,
        llm_client: OllamaClient,
        memory_service: Optional[UnifiedMemoryService] = None,
    ):
        self._llm = llm_client
        self._memory = memory_service

    async def _load_recent_history(
        self,
        conversation_id: str,
        current_goal: str,
        limit: int = 6,
    ) -> List[Dict[str, str]]:
        if self._memory is None or not conversation_id or conversation_id == "schedule-preview":
            return []
        try:
            recent = await self._memory.short_term.get_recent_messages(conversation_id, limit=limit)
        except Exception as exc:
            logger.warning(f"Failed to load recent history for planning: {exc}")
            return []

        trimmed = list(recent)
        if trimmed and trimmed[-1].role == "user" and trimmed[-1].content.strip() == current_goal.strip():
            trimmed.pop()
        return [{"role": m.role, "content": m.content} for m in trimmed[-4:]]

    async def plan_goal(
        self,
        goal: str,
        conversation_id: str,
        model_name: str,
        include_history: bool = True,
        allow_continuous: bool = True,
        status_callback: Optional[Callable[[str], Any]] = None,
    ) -> PlanOutcome:
        """Plans a goal via streaming Ollama JSON mode, retrying once only on malformed schema output."""
        async def _notify(msg: str) -> None:
            if status_callback is None:
                return
            try:
                res = status_callback(msg)
                if inspect.isawaitable(res):
                    await res
            except Exception:
                pass

        async def _load_memory() -> str:
            if self._memory is None:
                return ""
            return await self._memory.build_memory_context(goal, conversation_id=conversation_id)

        async def _load_history() -> List[Any]:
            if not include_history:
                return []
            return await self._load_recent_history(conversation_id, goal)

        async def _load_vaults() -> Optional[List[Dict[str, Any]]]:
            try:
                from eunice.foundation.bootstrap.runtime import app_runtime

                if app_runtime.study_vault_service is not None:
                    return await app_runtime.study_vault_service.list_vaults(limit=8)
            except Exception as exc:
                logger.warning(f"Failed to load study vaults for goal planning: {exc}")
            return None

        memory_context, recent_history, study_vaults = await asyncio.gather(
            _load_memory(),
            _load_history(),
            _load_vaults(),
        )

        plan_messages = PromptBuilder.build_planning_messages(
            user_goal=goal,
            memory_context=memory_context or None,
            recent_history=recent_history or None,
            study_vaults=study_vaults,
        )

        supports_progress = False
        supports_schema = False
        try:
            sig = inspect.signature(self._llm.generate_json)
            supports_progress = "on_progress" in sig.parameters
            supports_schema = "response_schema" in sig.parameters
        except Exception:
            supports_progress = False
            supports_schema = False

        last_err: Optional[str] = None
        for attempt in (0, 1):
            await _notify(
                f"Planning steps with {model_name}..."
                if attempt == 0
                else f"Refining plan with {model_name}..."
            )
            try:
                gen_kwargs: Dict[str, Any] = {}
                if supports_schema:
                    gen_kwargs["response_schema"] = _PLAN_OUTPUT_SCHEMA
                if supports_progress and status_callback is not None:
                    async def _on_progress(tokens: int, elapsed: float) -> None:
                        await _notify(f"Planning steps with {model_name} ({tokens} tokens, {elapsed:.1f}s)...")

                    gen_kwargs["on_progress"] = _on_progress
                plan_dict = await self._llm.generate_json(plan_messages, model=model_name, **gen_kwargs)
                if isinstance(plan_dict, dict):
                    clarification = GoalDecomposer.extract_clarification(plan_dict)
                    if clarification:
                        return PlanOutcome(clarification_message=clarification)

                    mode = str(plan_dict.get("mode", "dag")).strip().lower()
                    if allow_continuous and mode == "continuous":
                        raw_initial = plan_dict.get("initial_steps")
                        if not isinstance(raw_initial, list) or not raw_initial:
                            raw_initial = plan_dict.get("steps")
                        has_initial = isinstance(raw_initial, list) and len(raw_initial) > 0
                        has_objective = bool(str(plan_dict.get("loop_objective") or "").strip())
                        has_target = bool(str(plan_dict.get("watch_target") or "").strip())
                        if has_initial or has_objective or has_target:
                            task, spec = GoalDecomposer.parse_continuous_spec(
                                plan_data=plan_dict,
                                conversation_id=conversation_id,
                                user_goal=goal,
                                model_name=model_name,
                                max_duration=int(getattr(settings.safety, "max_continuous_seconds", 300)),
                                default_poll=int(getattr(settings.safety, "default_poll_interval_seconds", 4)),
                                max_iterations=int(getattr(settings.safety, "max_continuous_iterations", 20)),
                            )
                            return PlanOutcome(task=task, continuous_spec=spec)
                        last_err = "Continuous plan returned no initial steps, loop_objective, or watch_target."
                    elif not allow_continuous:
                        steps = plan_dict.get("steps")
                        if not (isinstance(steps, list) and steps):
                            steps = plan_dict.get("initial_steps")
                        if isinstance(steps, list) and steps:
                            dag_dict = dict(plan_dict)
                            dag_dict["steps"] = steps
                            task = GoalDecomposer.parse_plan_dict(
                                plan_data=dag_dict,
                                conversation_id=conversation_id,
                                user_goal=goal,
                                model_name=model_name,
                            )
                            return PlanOutcome(task=task)
                        last_err = "Scheduled DAG plan returned no executable steps."
                    else:
                        steps = plan_dict.get("steps")
                        if isinstance(steps, list) and steps:
                            task = GoalDecomposer.parse_plan_dict(
                                plan_data=plan_dict,
                                conversation_id=conversation_id,
                                user_goal=goal,
                                model_name=model_name,
                            )
                            return PlanOutcome(task=task)
                        last_err = "Planner returned no executable steps."
                else:
                    last_err = "Planner returned non-object JSON."
            except OllamaConnectionError as exc:
                logger.warning(f"Task planning aborted due to Ollama connection/timeout: {exc}")
                return PlanOutcome(error_message=str(exc))
            except (json.JSONDecodeError, Exception) as exc:
                last_err = str(exc)

            if attempt == 0:
                logger.warning(f"Task planning attempt 1 failed ({last_err}); retrying once...")
                retry_hint = (
                    f"Previous output was invalid ({last_err}). "
                    'Return ONLY valid JSON: {"steps": [{"description": "...", '
                    '"action": {"tool_name": "...", "action": "...", "parameters": {}}, '
                    '"risk_level": "SAFE", "dependencies": []}]} '
                    'or {"steps": [], "needs_clarification": true, "message": "..."}'
                )
                if allow_continuous:
                    retry_hint += (
                        ' or {"mode": "continuous", "duration_seconds": 60, "poll_interval_seconds": 4, '
                        '"loop_objective": "...", "watch_tool": "desktop|web", "watch_target": "...", '
                        '"initial_steps": [...]}'
                    )
                plan_messages = list(plan_messages) + [{"role": "user", "content": retry_hint}]

        logger.warning(f"Task planning failed after retry: {last_err}")
        return PlanOutcome(error_message="Could not generate a valid executable plan for this task.")

    async def decide_next_step(
        self,
        loop_objective: str,
        watch_tool: str,
        remaining_seconds: int,
        recent_steps: List[Dict[str, Any]],
        observation: Dict[str, Any],
        model_name: str,
    ) -> Dict[str, Any]:
        """Decides the next continuous loop step via local Ollama JSON mode (1 retry on bad output)."""
        messages = PromptBuilder.build_next_step_messages(
            loop_objective=loop_objective,
            watch_tool=watch_tool,
            remaining_seconds=remaining_seconds,
            recent_steps=recent_steps,
            observation=observation,
        )

        last_err: Optional[str] = None
        for attempt in (0, 1):
            try:
                decision = await self._llm.generate_json(messages, model=model_name)
                if isinstance(decision, dict):
                    status = str(decision.get("status", "")).strip().lower()
                    if status in _VALID_NEXT_STATUSES:
                        if status == "act":
                            action = decision.get("action")
                            if isinstance(action, dict) and str(action.get("action") or "").strip():
                                normalized = dict(decision)
                                normalized["status"] = "act"
                                return normalized
                            last_err = "Decision with status 'act' lacked a valid action object."
                        else:
                            normalized = dict(decision)
                            normalized["status"] = status
                            return normalized
                    else:
                        last_err = f"Invalid status '{decision.get('status')}'."
                else:
                    last_err = "Decision output was not a JSON object."
            except OllamaConnectionError as exc:
                logger.warning(f"Continuous decision paused due to Ollama connection error: {exc}")
                return {
                    "status": "wait",
                    "reason": f"Local Ollama unavailable: {exc}",
                    "error": str(exc),
                }
            except (json.JSONDecodeError, Exception) as exc:
                last_err = str(exc)

            if attempt == 0:
                logger.warning(f"Continuous next-step decision attempt 1 failed ({last_err}); retrying once...")
                messages = list(messages) + [
                    {
                        "role": "user",
                        "content": (
                            f"Invalid JSON ({last_err}). Return ONLY one JSON object with status in "
                            '"act", "wait", or "done": '
                            '{"status":"act","description":"...","action":{"tool_name":"...","action":"...","parameters":{}}} '
                            'or {"status":"wait","reason":"..."} or {"status":"done","summary":"..."}'
                        ),
                    }
                ]

        logger.warning(f"Continuous next-step decision failed after retry: {last_err}")
        return {
            "status": "wait",
            "reason": f"Invalid decision output after retry ({last_err}); waiting.",
        }
