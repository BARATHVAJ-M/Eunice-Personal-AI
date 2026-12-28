"""Configurable security rules defining whether an action requires approval."""
import time
from typing import Dict, List, Optional

from eunice.core.schemas.contracts import RiskLevel, TaskApprovalLease, TaskStep


class PolicyEngine:
    """Enforces policy constraints and scoped task approval leases on proposed actions."""

    def __init__(self, strict_mode: bool = True):
        self.strict_mode = strict_mode
        self._active_leases: Dict[str, TaskApprovalLease] = {}

    @staticmethod
    def _dedupe_tools(tools: List[str]) -> List[str]:
        deduped: List[str] = []
        seen = set()
        for raw in tools:
            cleaned = str(raw or "").strip()
            norm = cleaned.lower()
            if norm and norm not in seen:
                seen.add(norm)
                deduped.append(cleaned)
        return deduped

    def grant_lease(self, lease: TaskApprovalLease) -> None:
        """Grants or extends a task-scoped approval lease for ELEVATED tool families."""
        existing = self.get_active_lease(lease.task_id)
        if existing is not None:
            merged_tools = self._dedupe_tools([*existing.allowed_tools, *lease.allowed_tools])
            self._active_leases[lease.task_id] = TaskApprovalLease(
                task_id=lease.task_id,
                allowed_tools=merged_tools,
                max_risk=RiskLevel.ELEVATED,
                expires_at=max(existing.expires_at, lease.expires_at),
                granted_at=existing.granted_at,
            )
            return

        deduped_tools = self._dedupe_tools(lease.allowed_tools)
        self._active_leases[lease.task_id] = lease.model_copy(
            update={"allowed_tools": deduped_tools, "max_risk": RiskLevel.ELEVATED}
        )

    def revoke_lease(self, task_id: str) -> None:
        """Immediately revokes any active approval lease for the given task."""
        self._active_leases.pop(task_id, None)

    def get_active_lease(
        self,
        task_id: str,
        now: Optional[float] = None,
    ) -> Optional[TaskApprovalLease]:
        """Returns the active unexpired lease for task_id, or revokes and returns None."""
        if not task_id:
            return None
        lease = self._active_leases.get(task_id)
        if lease is None:
            return None
        current_time = time.time() if now is None else now
        if lease.expires_at > current_time:
            return lease
        self.revoke_lease(task_id)
        return None

    def requires_user_confirmation(
        self,
        step: TaskStep,
        task_id: Optional[str] = None,
    ) -> bool:
        if step.risk_level == RiskLevel.CRITICAL:
            return True
        if step.risk_level == RiskLevel.SAFE:
            return False
        if not self.strict_mode:
            return False

        effective_task_id = task_id or step.task_id
        if effective_task_id:
            lease = self.get_active_lease(effective_task_id)
            if lease is not None:
                tool_name = step.action.tool_name.strip().lower()
                if tool_name in {t.strip().lower() for t in lease.allowed_tools}:
                    return False
        return True
