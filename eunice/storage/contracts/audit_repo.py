"""Abstract Repository for Safety & Execution Audit Logs."""
from abc import ABC, abstractmethod
from typing import Optional


class IAuditRepository(ABC):
    """Port for recording human-approval and safety audit trails."""

    @abstractmethod
    async def log_audit(
        self,
        task_id: Optional[str],
        step_id: Optional[str],
        action_type: str,
        command_details: str,
        risk_level: str,
        user_approved: bool,
    ) -> None:
        pass
