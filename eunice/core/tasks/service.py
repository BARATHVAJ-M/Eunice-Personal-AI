"""Task Manager Facade (Single Entrypoint for Task Execution, Approval & Kill Switch)."""
from typing import AsyncGenerator, List, Optional

from eunice.core.memory import UnifiedMemoryService
from eunice.core.orchestrator import CognitiveOrchestrator
from eunice.core.schemas.contracts import ConfirmationResponse, Task
from eunice.models import OllamaClient
from eunice.storage.contracts.task_repo import ITaskRepository
from .runner import TaskRunner
from .schemas import TaskStreamEvent


class TaskManagerService:
    """Clean facade connecting API routes to TaskRunner, ApprovalGate, and TaskRepository."""

    def __init__(
        self,
        orchestrator: CognitiveOrchestrator,
        task_repo: ITaskRepository,
        llm_client: OllamaClient,
        memory_service: Optional[UnifiedMemoryService] = None,
    ):
        self._orchestrator = orchestrator
        self._task_repo = task_repo
        self._runner = TaskRunner(
            orchestrator=orchestrator,
            task_repo=task_repo,
            llm_client=llm_client,
            memory_service=memory_service,
        )

    async def execute_goal(
        self,
        goal: str,
        conversation_id: str,
        model_name: str,
    ) -> AsyncGenerator[TaskStreamEvent, None]:
        async for event in self._runner.run_goal(goal, conversation_id, model_name):
            yield event

    def resolve_approval(
        self,
        request_id: str,
        approved: bool,
        rejection_reason: Optional[str] = None,
        grant_task_lease: bool = False,
        lease_duration_seconds: Optional[float] = None,
    ) -> bool:
        return self._orchestrator.approval_gate.resolve(
            ConfirmationResponse(
                request_id=request_id,
                approved=approved,
                rejection_reason=rejection_reason,
                grant_task_lease=grant_task_lease,
                lease_duration_seconds=lease_duration_seconds,
            )
        )

    async def cancel_task(self, task_id: str) -> None:
        await self._orchestrator.cancel_task(task_id)

    async def list_recent_tasks(self, limit: int = 10) -> List[Task]:
        return await self._task_repo.list_recent_tasks(limit=limit)
