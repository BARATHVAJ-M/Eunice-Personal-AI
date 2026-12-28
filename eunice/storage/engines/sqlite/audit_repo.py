"""Audit Log Repository via IDatabaseDriver."""
import asyncio
import time
from typing import Optional

from eunice.storage.contracts.audit_repo import IAuditRepository
from eunice.storage.contracts.base_driver import IDatabaseDriver


class SQLiteAuditRepository(IAuditRepository):
    """Dedicated repository for human-approval and safety audit trail persistence."""

    def __init__(self, driver: IDatabaseDriver):
        self.driver = driver

    async def log_audit(
        self,
        task_id: Optional[str],
        step_id: Optional[str],
        action_type: str,
        command_details: str,
        risk_level: str,
        user_approved: bool,
    ) -> None:
        await asyncio.to_thread(
            self.driver.execute,
            """
            INSERT INTO audit_logs (task_id, step_id, action_type, command_details, risk_level, user_approved, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (task_id, step_id, action_type, command_details, risk_level, 1 if user_approved else 0, time.time()),
        )
