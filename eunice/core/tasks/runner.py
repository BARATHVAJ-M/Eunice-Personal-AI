"""Task Runner: Plans goals via shared GoalPlanner, drives Orchestrator, and synthesizes replies."""
import asyncio
import inspect
from typing import AsyncGenerator, Optional

from eunice.core.memory import UnifiedMemoryService
from eunice.core.orchestrator import CognitiveOrchestrator
from eunice.core.planning.goal_planner import GoalPlanner, PlanOutcome
from eunice.core.schemas.contracts import Task, TaskStatus
from eunice.core.schemas.events import EventType
from eunice.models import OllamaClient
from eunice.storage.contracts.task_repo import ITaskRepository
from .continuous_runner import ContinuousTaskController
from .schemas import TaskStreamEvent
from .synthesizer import TaskResponseSynthesizer


class TaskRunner:
    """Executes the Plan -> Persist -> Safety Gate -> Execute -> Verify -> Synthesize pipeline."""

    def __init__(
        self,
        orchestrator: CognitiveOrchestrator,
        task_repo: ITaskRepository,
        llm_client: OllamaClient,
        memory_service: Optional[UnifiedMemoryService] = None,
        synthesizer: Optional[TaskResponseSynthesizer] = None,
        planner: Optional[GoalPlanner] = None,
        continuous_controller: Optional[ContinuousTaskController] = None,
    ):
        self._orchestrator = orchestrator
        self._task_repo = task_repo
        self._llm = llm_client
        self._memory = memory_service
        self._planner = planner or GoalPlanner(llm_client=llm_client, memory_service=memory_service)
        self._synthesizer = synthesizer or TaskResponseSynthesizer(llm_client=llm_client)
        self._continuous_controller = continuous_controller or ContinuousTaskController(
            orchestrator=orchestrator,
            task_repo=task_repo,
            planner=self._planner,
            synthesizer=self._synthesizer,
        )

    @staticmethod
    def _build_task_created_event(task: Task, conversation_id: str) -> TaskStreamEvent:
        return TaskStreamEvent(
            event_type=EventType.TASK_CREATED.value,
            task_id=task.task_id,
            payload={
                "conversation_id": conversation_id,
                "goal": task.user_goal,
                "task": task.model_dump(),
                "steps": [
                    {
                        "step_id": s.step_id,
                        "order": s.order,
                        "description": s.description,
                        "risk_level": s.risk_level.value,
                        "status": s.status.value,
                    }
                    for s in task.steps
                ],
            },
        )

    @staticmethod
    def _build_task_status_event(
        task: Task,
        conversation_id: str,
        streamed: bool = False,
    ) -> TaskStreamEvent:
        return TaskStreamEvent(
            event_type=EventType.TASK_STATUS_CHANGED.value,
            task_id=task.task_id,
            payload={
                "conversation_id": conversation_id,
                "status": task.status.value,
                "summary": task.result_summary,
                "streamed": streamed,
                "task": task.model_dump(),
            },
        )

    @staticmethod
    def _build_status_event(conversation_id: str, stage: str, message: str, task_id: Optional[str] = None) -> TaskStreamEvent:
        return TaskStreamEvent(
            event_type=EventType.STATUS_UPDATE.value,
            task_id=task_id,
            payload={
                "conversation_id": conversation_id,
                "stage": stage,
                "message": message,
            },
        )

    async def _plan_with_live_status(
        self,
        goal: str,
        conversation_id: str,
        model_name: str,
    ) -> AsyncGenerator[TaskStreamEvent | PlanOutcome, None]:
        """Runs GoalPlanner while forwarding live streaming progress ticks as STATUS_UPDATE events."""
        queue: asyncio.Queue[Optional[str]] = asyncio.Queue()

        def _on_status(msg: str) -> None:
            queue.put_nowait(msg)

        supports_cb = False
        try:
            sig = inspect.signature(self._planner.plan_goal)
            supports_cb = "status_callback" in sig.parameters
        except Exception:
            supports_cb = False

        if not supports_cb:
            outcome = await self._planner.plan_goal(
                goal=goal,
                conversation_id=conversation_id,
                model_name=model_name,
                include_history=True,
            )
            yield outcome
            return

        async def _run_plan() -> PlanOutcome:
            try:
                return await self._planner.plan_goal(
                    goal=goal,
                    conversation_id=conversation_id,
                    model_name=model_name,
                    include_history=True,
                    status_callback=_on_status,
                )
            finally:
                queue.put_nowait(None)

        yield self._build_status_event(conversation_id, "planning", f"Planning steps with {model_name}...")
        plan_task = asyncio.create_task(_run_plan())
        try:
            while True:
                msg = await queue.get()
                if msg is None:
                    break
                yield self._build_status_event(conversation_id, "planning", msg)
            outcome = await plan_task
            yield outcome
        finally:
            if not plan_task.done():
                plan_task.cancel()
                try:
                    await plan_task
                except BaseException:
                    pass

    async def run_goal(
        self,
        goal: str,
        conversation_id: str,
        model_name: str,
    ) -> AsyncGenerator[TaskStreamEvent, None]:
        """Plans a goal into steps, executes through Shield & Driver, and yields UI-ready events."""
        resolved_model = model_name or await self._llm.resolve_chat_model(model_name)
        outcome: Optional[PlanOutcome] = None
        async for item in self._plan_with_live_status(goal, conversation_id, resolved_model):
            if isinstance(item, PlanOutcome):
                outcome = item
            else:
                yield item

        if outcome is None:
            outcome = PlanOutcome(error_message="Planning terminated unexpectedly.")

        if outcome.error_message:
            yield TaskStreamEvent(
                event_type=EventType.ERROR.value,
                payload={"conversation_id": conversation_id, "message": outcome.error_message},
            )
            return

        if outcome.clarification_message:
            yield TaskStreamEvent(
                event_type=EventType.CLARIFICATION_NEEDED.value,
                payload={"conversation_id": conversation_id, "message": outcome.clarification_message},
            )
            return

        task = outcome.task
        await self._task_repo.save_task(task)
        yield self._build_task_created_event(task, conversation_id)

        if outcome.continuous_spec is not None:
            async for event in self._continuous_controller.run(
                task=task,
                spec=outcome.continuous_spec,
                resolved_model=resolved_model,
                conversation_id=conversation_id,
            ):
                yield event
            return

        try:
            async for core_ev in self._orchestrator.execute_task_loop(task):
                ev_payload = dict(core_ev.payload or {})
                ev_payload.setdefault("conversation_id", conversation_id)
                yield TaskStreamEvent(
                    event_type=core_ev.event_type.value,
                    task_id=core_ev.task_id,
                    step_id=core_ev.step_id,
                    payload=ev_payload,
                )

            if task.status == TaskStatus.CANCELLED:
                task.result_summary = task.result_summary or self._synthesizer.format_fallback_summary(
                    goal=task.user_goal,
                    status_label=task.status.value,
                    steps=task.steps,
                )
                await self._task_repo.save_task(task)
                yield self._build_task_status_event(
                    task,
                    conversation_id,
                    streamed=False,
                )
                return

            fast_preview = self._synthesizer.try_fast_path_summary(
                goal=task.user_goal,
                status_label=task.status.value,
                steps=task.steps,
            )
            if fast_preview is None:
                yield self._build_status_event(
                    conversation_id,
                    "synthesizing",
                    f"Summarizing results with {resolved_model}...",
                    task_id=task.task_id,
                )

            streamed_parts: list[str] = []
            if hasattr(self._synthesizer, "stream_synthesize_task"):
                async for chunk in self._synthesizer.stream_synthesize_task(task, model_name=resolved_model):
                    if chunk:
                        streamed_parts.append(chunk)
                        yield TaskStreamEvent(
                            event_type=EventType.TOKEN_STREAM.value,
                            task_id=task.task_id,
                            payload={"conversation_id": conversation_id, "content": chunk},
                        )
            else:
                text = await self._synthesizer.synthesize_task(task, model_name=resolved_model)
                if text:
                    streamed_parts.append(text)
                    yield TaskStreamEvent(
                        event_type=EventType.TOKEN_STREAM.value,
                        task_id=task.task_id,
                        payload={"conversation_id": conversation_id, "content": text},
                    )

            task.result_summary = "".join(streamed_parts).strip()
            await self._task_repo.save_task(task)
            yield self._build_task_status_event(
                task,
                conversation_id,
                streamed=bool(task.result_summary),
            )
        finally:
            if task.status not in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED):
                task.status = TaskStatus.CANCELLED
                task.result_summary = task.result_summary or self._synthesizer.format_fallback_summary(
                    goal=task.user_goal,
                    status_label=task.status.value,
                    steps=task.steps,
                )
                try:
                    await asyncio.shield(self._task_repo.save_task(task))
                except Exception:
                    pass
