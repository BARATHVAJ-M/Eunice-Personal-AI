"""Abstract Repository for Tasks, Steps, and Audit Logs."""
from abc import ABC, abstractmethod
from typing import List, Optional
from eunice.core.schemas.contracts import Task, TaskStep, TaskStatus, StepStatus


class ITaskRepository(ABC):
    """Contract for task execution graph and audit log persistence."""

    @abstractmethod
    async def save_task(self, task: Task) -> None:
        pass

    @abstractmethod
    async def get_task(self, task_id: str) -> Optional[Task]:
        pass

    @abstractmethod
    async def update_task_status(self, task_id: str, status: TaskStatus) -> None:
        pass

    @abstractmethod
    async def update_step(self, step: TaskStep) -> None:
        pass

    @abstractmethod
    async def list_recent_tasks(self, limit: int = 20) -> List[Task]:
        pass

    async def recover_stale_tasks(self, error_text: str = "Interrupted by process restart.") -> int:
        """Marks tasks/steps left in active states from a prior process crash as FAILED."""
        return 0
