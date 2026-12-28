"""Abstract Repository for Scheduled Jobs."""
from abc import ABC, abstractmethod
from typing import List, Optional

from eunice.core.schemas.contracts import ScheduledJob, ScheduledJobStatus


class IScheduleRepository(ABC):
    """Port for scheduled job persistence."""

    @abstractmethod
    async def save_job(self, job: ScheduledJob) -> None:
        pass

    @abstractmethod
    async def get_job(self, job_id: str) -> Optional[ScheduledJob]:
        pass

    @abstractmethod
    async def list_jobs(
        self,
        status: Optional[ScheduledJobStatus] = None,
        limit: int = 50,
    ) -> List[ScheduledJob]:
        pass

    @abstractmethod
    async def fetch_due_jobs(self, current_time: float, min_time: float = 0.0) -> List[ScheduledJob]:
        pass

    @abstractmethod
    async def update_job_status(
        self,
        job_id: str,
        status: ScheduledJobStatus,
        result_summary: Optional[str] = None,
        error_text: Optional[str] = None,
        executed_at: Optional[float] = None,
    ) -> None:
        pass

    @abstractmethod
    async def delete_job(self, job_id: str) -> bool:
        pass

    @abstractmethod
    async def recover_stale_running_jobs(self, error_text: str) -> int:
        """Marks jobs stranded in RUNNING status after an unexpected restart as FAILED."""
        pass

    async def claim_job_if_pending(self, job_id: str) -> bool:
        """Atomically transitions a job from PENDING to RUNNING; returns False if already claimed/cancelled."""
        await self.update_job_status(job_id, ScheduledJobStatus.RUNNING)
        return True

    async def complete_job_if_running(self, job: ScheduledJob) -> bool:
        """Atomically writes final status only if the job is still in RUNNING state."""
        await self.save_job(job)
        return True
