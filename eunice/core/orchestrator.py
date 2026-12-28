"""Master Cognitive Coordinator for EUNICE."""
import asyncio
import json
import math
import time
from typing import Any, AsyncGenerator, Dict, List, Optional, Set

from eunice.core.planning.dependency_graph import DependencyGraphBuilder
from eunice.core.planning.param_resolver import resolve_step_parameters
from eunice.core.safety.approval_gate import ApprovalGate
from eunice.core.safety.policy_engine import PolicyEngine
from eunice.core.safety.risk_evaluator import RiskEvaluator
from eunice.core.schemas.contracts import (
    ConfirmationRequest,
    ExecutionResult,
    RiskLevel,
    StepAction,
    StepStatus,
    Task,
    TaskApprovalLease,
    TaskStatus,
    TaskStep,
)
from eunice.core.schemas.events import CoreEvent, EventType
from eunice.core.state.event_bus import InternalEventBus
from eunice.core.state.task_graph import TaskGraphRegistry
from eunice.core.verification.action_verifier import ActionVerifier
from eunice.foundation.config import settings
from eunice.foundation.utils.logger import logger
from eunice.storage.contracts.audit_repo import IAuditRepository
from eunice.storage.contracts.task_repo import ITaskRepository

_RISK_ORDER = {
    RiskLevel.SAFE: 0,
    RiskLevel.ELEVATED: 1,
    RiskLevel.CRITICAL: 2,
}

_TERMINAL_TASK_STATUSES = (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED)


class CognitiveOrchestrator:
    """Coordinates safety verification, execution loops, persistence, and cancellation."""

    def __init__(
        self,
        execution_driver=None,
        policy_engine: Optional[PolicyEngine] = None,
        task_repo: Optional[ITaskRepository] = None,
        audit_repo: Optional[IAuditRepository] = None,
    ):
        self.policy_engine = policy_engine or PolicyEngine()
        self.approval_gate = ApprovalGate()
        self.task_registry = TaskGraphRegistry()
        self.event_bus = InternalEventBus()
        self._execution_driver = execution_driver
        self._task_repo = task_repo
        self._audit_repo = audit_repo
        self._cancelled_tasks: Set[str] = set()
        self._active_step_tasks: Dict[str, asyncio.Task] = {}

    @staticmethod
    def evaluate_step_risk(step_action: StepAction, execution_driver=None) -> RiskLevel:
        """Computes the strictest RiskLevel between static scanner and connector capability contract."""
        eval_risk = RiskEvaluator.evaluate(step_action)
        declared_risk = execution_driver.get_action_risk(step_action) if execution_driver else None
        if declared_risk and _RISK_ORDER[declared_risk] > _RISK_ORDER[eval_risk]:
            return declared_risk
        return eval_risk

    def _resolve_driver(self):
        if self._execution_driver is None:
            from eunice.driver import driver_container
            self._execution_driver = driver_container.execution_driver
        return self._execution_driver

    def get_execution_driver(self):
        """Returns the active ExecutionDriver instance."""
        return self._resolve_driver()

    def is_task_cancelled(self, task_id: str) -> bool:
        """Returns True if task_id has been flagged by the Kill Switch."""
        return task_id in self._cancelled_tasks

    def _get_executor(self, executor_fn=None):
        if executor_fn is not None:
            return executor_fn
        return self._resolve_driver().execute_action

    async def _emit(self, event: CoreEvent) -> CoreEvent:
        await self.event_bus.publish(event)
        return event

    async def _record_audit(
        self,
        task_id: str,
        step_id: str,
        action_type: str,
        step_action: StepAction,
        risk_level: RiskLevel,
        approved: bool,
    ) -> None:
        if self._audit_repo is None:
            return
        try:
            await self._audit_repo.log_audit(
                task_id=task_id,
                step_id=step_id,
                action_type=action_type,
                command_details=json.dumps(step_action.model_dump()),
                risk_level=risk_level.value,
                user_approved=approved,
            )
        except Exception as exc:
            logger.warning(f"Audit log write skipped: {exc}")

    async def cancel_task(self, task_id: str) -> None:
        """Kill Switch: marks a task as cancelled, cancels active step, revokes leases, unblocks approvals, and persists status."""
        self._cancelled_tasks.add(task_id)
        active_task = self._active_step_tasks.pop(task_id, None)
        if active_task is not None and not active_task.done():
            active_task.cancel()
        self.policy_engine.revoke_lease(task_id)
        self.approval_gate.cancel_task(task_id)
        self.task_registry.update_task_status(task_id, TaskStatus.CANCELLED)
        if self._task_repo is not None:
            await self._task_repo.update_task_status(task_id, TaskStatus.CANCELLED)

    async def _persist_step(self, task: Task, step) -> None:
        task.updated_at = time.time()
        if self._task_repo is not None:
            await self._task_repo.update_step(step)

    async def _persist_task_status(self, task: Task, status: TaskStatus) -> None:
        task.status = status
        task.updated_at = time.time()
        self.task_registry.update_task_status(task.task_id, status)
        if self._task_repo is not None:
            await self._task_repo.update_task_status(task.task_id, status)

    async def begin_task(self, task: Task) -> CoreEvent:
        """Registers task, persists IN_PROGRESS status, and emits TASK_STATUS_CHANGED."""
        self.task_registry.register_task(task)
        await self._persist_task_status(task, TaskStatus.IN_PROGRESS)
        return await self._emit(
            CoreEvent(
                event_type=EventType.TASK_STATUS_CHANGED,
                conversation_id=task.conversation_id,
                task_id=task.task_id,
                payload={
                    "conversation_id": task.conversation_id,
                    "status": task.status.value,
                    "task": task.model_dump(),
                },
            )
        )

    async def _mark_blocked_steps_skipped(self, task: Task) -> List[TaskStep]:
        """Marks pending steps whose prerequisites failed or were skipped as SKIPPED."""
        failed_or_skipped = {
            s.step_id
            for s in task.steps
            if s.status in (StepStatus.FAILED, StepStatus.SKIPPED)
        }
        newly_skipped: List[TaskStep] = []
        changed = True
        while changed:
            changed = False
            for s in task.steps:
                if s.status == StepStatus.PENDING and any(dep in failed_or_skipped for dep in s.dependencies):
                    s.status = StepStatus.SKIPPED
                    s.completed_at = time.time()
                    await self._persist_step(task, s)
                    failed_or_skipped.add(s.step_id)
                    newly_skipped.append(s)
                    changed = True
        return newly_skipped

    async def mark_blocked_steps_skipped(self, task: Task) -> List[CoreEvent]:
        """Marks dependency-blocked steps as SKIPPED and emits STEP_FAILED events."""
        skipped_steps = await self._mark_blocked_steps_skipped(task)
        events: List[CoreEvent] = []
        for s in skipped_steps:
            ev = await self._emit(
                CoreEvent(
                    event_type=EventType.STEP_FAILED,
                    conversation_id=task.conversation_id,
                    task_id=task.task_id,
                    step_id=s.step_id,
                    payload={
                        "error": s.error or "Skipped due to failed prerequisite step.",
                        "skipped": True,
                        "conversation_id": task.conversation_id,
                        "task": task.model_dump(),
                    },
                )
            )
            events.append(ev)
        return events

    async def finish_task(self, task: Task, final_status: TaskStatus) -> None:
        """Persists terminal status if not already terminal and cleans up leases/gates."""
        try:
            if task.status not in _TERMINAL_TASK_STATUSES:
                now = time.time()
                for step in task.steps:
                    if step.status in (StepStatus.RUNNING, StepStatus.AWAITING_APPROVAL):
                        step.status = StepStatus.FAILED
                        step.error = step.error or "Task interrupted."
                        step.completed_at = now
                        try:
                            await self._persist_step(task, step)
                        except Exception:
                            pass
                await self._persist_task_status(task, final_status)
        finally:
            self.policy_engine.revoke_lease(task.task_id)
            self.approval_gate.cleanup_task(task.task_id)
            self._cancelled_tasks.discard(task.task_id)

    async def _fail_deadlocked_steps(self, task: Task) -> None:
        """If cyclic/missing deps prevent execution, marks leftover PENDING steps FAILED."""
        now = time.time()
        for s in task.steps:
            if s.status == StepStatus.PENDING:
                s.status = StepStatus.FAILED
                s.error = "Unresolvable step dependency or cycle."
                s.completed_at = now
                await self._persist_step(task, s)

    async def append_and_execute_step(
        self,
        task: Task,
        step: TaskStep,
        step_outputs: Dict[int, Any],
        executor_fn=None,
    ) -> AsyncGenerator[CoreEvent, None]:
        """Executes a single step (appending if dynamic) through risk, policy/lease, and verification."""
        dispatch_fn = self._get_executor(executor_fn)
        risk_driver = self._execution_driver

        if step not in task.steps and all(s.step_id != step.step_id for s in task.steps):
            step.task_id = task.task_id
            step.order = len(task.steps) + 1
            task.steps.append(step)

        if task.task_id in self._cancelled_tasks:
            return

        # 1. Evaluate Risk
        step.risk_level = self.evaluate_step_risk(step.action, risk_driver)

        # 2. Check Policy Gate (Human-in-the-Loop Shield + Scoped Task Leases)
        requires_conf = self.policy_engine.requires_user_confirmation(step, task_id=task.task_id)
        if not requires_conf:
            if (
                step.risk_level == RiskLevel.ELEVATED
                and self.policy_engine.get_active_lease(task.task_id) is not None
            ):
                await self._record_audit(
                    task_id=task.task_id,
                    step_id=step.step_id,
                    action_type="SCOPED_LEASE",
                    step_action=step.action,
                    risk_level=step.risk_level,
                    approved=True,
                )
        else:
            step.status = StepStatus.AWAITING_APPROVAL
            await self._persist_step(task, step)
            await self._persist_task_status(task, TaskStatus.AWAITING_APPROVAL)

            conf_req = ConfirmationRequest(
                task_id=task.task_id,
                step_id=step.step_id,
                action_summary=step.description,
                command_details=step.action.model_dump(),
                risk_level=step.risk_level,
            )
            self.approval_gate.register_request(conf_req)

            yield await self._emit(
                CoreEvent(
                    event_type=EventType.APPROVAL_REQUIRED,
                    conversation_id=task.conversation_id,
                    task_id=task.task_id,
                    step_id=step.step_id,
                    payload={
                        **conf_req.model_dump(),
                        "conversation_id": task.conversation_id,
                        "task": task.model_dump(),
                    },
                )
            )

            approval_res = await self.approval_gate.wait_for_approval(conf_req.request_id)
            if task.task_id in self._cancelled_tasks:
                step.status = StepStatus.FAILED
                step.error = "Cancelled by user via Kill Switch"
                step.completed_at = time.time()
                await self._persist_step(task, step)
                await self._persist_task_status(task, TaskStatus.CANCELLED)
                return

            await self._record_audit(
                task_id=task.task_id,
                step_id=step.step_id,
                action_type="LIVE_APPROVAL",
                step_action=step.action,
                risk_level=step.risk_level,
                approved=approval_res.approved,
            )

            if not approval_res.approved:
                step.status = StepStatus.FAILED
                step.error = f"User denied: {approval_res.rejection_reason or 'Rejected'}"
                step.completed_at = time.time()
                await self._persist_step(task, step)
                await self._persist_task_status(task, TaskStatus.IN_PROGRESS)
                yield await self._emit(
                    CoreEvent(
                        event_type=EventType.APPROVAL_RESOLVED,
                        conversation_id=task.conversation_id,
                        task_id=task.task_id,
                        step_id=step.step_id,
                        payload={
                            "conversation_id": task.conversation_id,
                            "request_id": conf_req.request_id,
                            "approved": False,
                            "rejection_reason": approval_res.rejection_reason,
                        },
                    )
                )
                yield await self._emit(
                    CoreEvent(
                        event_type=EventType.STEP_FAILED,
                        conversation_id=task.conversation_id,
                        task_id=task.task_id,
                        step_id=step.step_id,
                        payload={
                            "error": step.error,
                            "conversation_id": task.conversation_id,
                            "task": task.model_dump(),
                        },
                    )
                )
                return

            if approval_res.grant_task_lease and step.risk_level == RiskLevel.ELEVATED:
                max_lease = float(getattr(settings.safety, "max_lease_seconds", 300))
                requested_ttl = approval_res.lease_duration_seconds
                if (
                    isinstance(requested_ttl, (int, float))
                    and not isinstance(requested_ttl, bool)
                    and math.isfinite(requested_ttl)
                    and requested_ttl > 0
                ):
                    ttl = max(1.0, min(float(requested_ttl), max_lease))
                else:
                    ttl = max_lease

                lease = TaskApprovalLease(
                    task_id=task.task_id,
                    allowed_tools=[step.action.tool_name],
                    max_risk=RiskLevel.ELEVATED,
                    expires_at=time.time() + ttl,
                )
                self.policy_engine.grant_lease(lease)
                await self._record_audit(
                    task_id=task.task_id,
                    step_id=step.step_id,
                    action_type="LEASE_GRANTED",
                    step_action=step.action,
                    risk_level=step.risk_level,
                    approved=True,
                )

            if approval_res.modified_parameters:
                step.action.parameters = dict(approval_res.modified_parameters)

            await self._persist_task_status(task, TaskStatus.IN_PROGRESS)
            yield await self._emit(
                CoreEvent(
                    event_type=EventType.APPROVAL_RESOLVED,
                    conversation_id=task.conversation_id,
                    task_id=task.task_id,
                    step_id=step.step_id,
                    payload={
                        "conversation_id": task.conversation_id,
                        "request_id": conf_req.request_id,
                        "approved": True,
                    },
                )
            )

        # 3. Execute Step
        step.status = StepStatus.RUNNING
        step.started_at = time.time()
        await self._persist_step(task, step)
        yield await self._emit(
            CoreEvent(
                event_type=EventType.STEP_STARTED,
                conversation_id=task.conversation_id,
                task_id=task.task_id,
                step_id=step.step_id,
                payload={
                    "description": step.description,
                    "conversation_id": task.conversation_id,
                    "task": task.model_dump(),
                },
            )
        )

        step_task = None
        try:
            resolved_params = resolve_step_parameters(step.action.parameters, step_outputs)
            exec_action = step.action.model_copy(update={"parameters": resolved_params})
            step_task = asyncio.create_task(dispatch_fn(exec_action))
            self._active_step_tasks[task.task_id] = step_task
            exec_result = await step_task
        except asyncio.CancelledError:
            if task.task_id not in self._cancelled_tasks:
                raise
            exec_result = ExecutionResult(success=False, error="Task cancelled by user.")
        except Exception as exc:
            exec_result = ExecutionResult(success=False, error=str(exc))
        finally:
            if step_task is not None and self._active_step_tasks.get(task.task_id) is step_task:
                self._active_step_tasks.pop(task.task_id, None)

        # 4. Verify Outcome
        step.completed_at = time.time()
        verified = ActionVerifier.verify_step(step.action, exec_result)
        if verified and exec_result.success:
            step.status = StepStatus.COMPLETED
            step.output = exec_result.output
            step_outputs[step.order] = exec_result.output
            await self._persist_step(task, step)
            yield await self._emit(
                CoreEvent(
                    event_type=EventType.STEP_COMPLETED,
                    conversation_id=task.conversation_id,
                    task_id=task.task_id,
                    step_id=step.step_id,
                    payload={
                        "output": exec_result.output,
                        "conversation_id": task.conversation_id,
                        "task": task.model_dump(),
                    },
                )
            )
        else:
            step.status = StepStatus.FAILED
            step.error = exec_result.error or "Verification failed"
            await self._persist_step(task, step)
            yield await self._emit(
                CoreEvent(
                    event_type=EventType.STEP_FAILED,
                    conversation_id=task.conversation_id,
                    task_id=task.task_id,
                    step_id=step.step_id,
                    payload={
                        "error": step.error,
                        "conversation_id": task.conversation_id,
                        "task": task.model_dump(),
                    },
                )
            )

    async def execute_task_loop(self, task: Task, executor_fn=None) -> AsyncGenerator[CoreEvent, None]:
        """Executes a task graph step-by-step with safety gates, persistence, and verification."""
        step_outputs: Dict[int, Any] = {}
        yield await self.begin_task(task)

        try:
            while True:
                if task.task_id in self._cancelled_tasks:
                    await self._persist_task_status(task, TaskStatus.CANCELLED)
                    break

                runnable_steps = DependencyGraphBuilder.get_runnable_steps(task.steps)
                if not runnable_steps:
                    await self._mark_blocked_steps_skipped(task)
                    if any(s.status == StepStatus.PENDING for s in task.steps):
                        await self._fail_deadlocked_steps(task)

                    all_done = bool(task.steps) and all(s.status == StepStatus.COMPLETED for s in task.steps)
                    final_status = TaskStatus.COMPLETED if all_done else TaskStatus.FAILED
                    await self._persist_task_status(task, final_status)
                    break

                for step in runnable_steps:
                    if task.task_id in self._cancelled_tasks:
                        break
                    async for ev in self.append_and_execute_step(
                        task=task,
                        step=step,
                        step_outputs=step_outputs,
                        executor_fn=executor_fn,
                    ):
                        yield ev
                    if task.task_id in self._cancelled_tasks:
                        break
        except asyncio.CancelledError:
            self._cancelled_tasks.add(task.task_id)
            raise
        finally:
            step_outputs.clear()
            self.policy_engine.revoke_lease(task.task_id)
            self.approval_gate.cleanup_task(task.task_id)
            self._cancelled_tasks.discard(task.task_id)
            if task.status not in _TERMINAL_TASK_STATUSES:
                for step in task.steps:
                    if step.status in (StepStatus.RUNNING, StepStatus.AWAITING_APPROVAL):
                        step.status = StepStatus.FAILED
                        step.error = step.error or "Task interrupted."
                        step.completed_at = time.time()
                        try:
                            await asyncio.shield(self._persist_step(task, step))
                        except Exception:
                            pass
                try:
                    await asyncio.shield(self._persist_task_status(task, TaskStatus.CANCELLED))
                except Exception:
                    pass
