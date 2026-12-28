"""Domain Service Contracts for EUNICE Task Scheduler."""
from abc import ABC, abstractmethod
from typing import List, Optional

from eunice.core.schemas.contracts import (
    SchedulePreview,
    ScheduledJob,
    ScheduledJobStatus,
    TaskStep,
)


class ISchedulerService(ABC):
    """Contract defining preview, creation, execution, and cancellation of scheduled jobs."""

    @abstractmethod
    async def preview_schedule(
        self,
        goal: str,
        run_at: float,
        model_name: Optional[str] = None,
    ) -> SchedulePreview:
        pass

    @abstractmethod
    async def create_job(
        self,
        goal: str,
        run_at: float,
        conversation_id: Optional[str] = None,
        model_name: Optional[str] = None,
        steps: Optional[List[TaskStep]] = None,
        pre_approved: bool = False,
    ) -> ScheduledJob:
        pass

    @abstractmethod
    async def list_jobs(
        self,
        status: Optional[ScheduledJobStatus] = None,
        limit: int = 50,
    ) -> List[ScheduledJob]:
        pass

    @abstractmethod
    async def cancel_job(self, job_id: str) -> ScheduledJob:
        pass

    @abstractmethod
    async def delete_job(self, job_id: str) -> bool:
        pass

    @abstractmethod
    async def run_due_jobs(self) -> int:
        pass

    async def recover_stale_jobs(self) -> int:
        return 0


__all__ = [
    "ISchedulerService",
    "SchedulePreview",
    "ScheduledJob",
    "ScheduledJobStatus",
]
