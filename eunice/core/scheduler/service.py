"""Scheduler Service: Pre-Authorized Timed Tasks & Execution (DI-driven)."""
import asyncio
from datetime import datetime
import json
import time
from typing import Any, Dict, List, Optional, Tuple
import uuid

from eunice.core.memory import UnifiedMemoryService
from eunice.core.orchestrator import CognitiveOrchestrator
from eunice.core.planning.dependency_graph import DependencyGraphBuilder
from eunice.core.planning.goal_planner import GoalPlanner
from eunice.core.planning.param_resolver import resolve_step_parameters
from eunice.core.safety.policy_engine import PolicyEngine
from eunice.core.schemas.contracts import (
    ConfirmationRequest,
    ExecutionResult,
    Message,
    RiskLevel,
    StepStatus,
    TaskStep,
)
from eunice.core.tasks.synthesizer import TaskResponseSynthesizer
from eunice.core.verification.action_verifier import ActionVerifier
from eunice.execution.driver import ExecutionDriver
from eunice.foundation.utils.logger import logger
from eunice.models import OllamaClient
from eunice.storage.contracts.audit_repo import IAuditRepository
from eunice.storage.contracts.conversation_repo import IConversationRepository
from eunice.storage.contracts.schedule_repo import IScheduleRepository
from .contracts import (
    ISchedulerService,
    SchedulePreview,
    ScheduledJob,
    ScheduledJobStatus,
)

_RISK_RANK = {RiskLevel.SAFE: 0, RiskLevel.ELEVATED: 1, RiskLevel.CRITICAL: 2}


class SchedulerService(ISchedulerService):
    """Plans, pre-authorizes via Shield, persists, and executes scheduled jobs on time."""

    def __init__(
        self,
        schedule_repo: IScheduleRepository,
        execution_driver: ExecutionDriver,
        llm_client: OllamaClient,
        audit_repo: Optional[IAuditRepository] = None,
        policy_engine: Optional[PolicyEngine] = None,
        conv_repo: Optional[IConversationRepository] = None,
        memory_service: Optional[UnifiedMemoryService] = None,
        max_catchup_seconds: int = 86400,
    ):
        self._repo = schedule_repo
        self._audit_repo = audit_repo
        self._driver = execution_driver
        self._llm = llm_client
        self._policy = policy_engine or PolicyEngine(strict_mode=True)
        self._conv_repo = conv_repo
        self._memory = memory_service
        self._max_catchup_seconds = max_catchup_seconds
        self._planner = GoalPlanner(llm_client=llm_client, memory_service=memory_service)
        self._synthesizer = TaskResponseSynthesizer(llm_client=llm_client)
        self._tick_lock = asyncio.Lock()

    def _evaluate_steps_risk(
        self, steps: List[TaskStep]
    ) -> Tuple[List[TaskStep], RiskLevel, List[TaskStep]]:
        highest = RiskLevel.SAFE
        protected: List[TaskStep] = []
        for step in steps:
            step.risk_level = CognitiveOrchestrator.evaluate_step_risk(step.action, self._driver)
            if _RISK_RANK[step.risk_level] > _RISK_RANK[highest]:
                highest = step.risk_level
            if self._policy.requires_user_confirmation(step):
                protected.append(step)
        return steps, highest, protected

    async def _record_audit(
        self,
        job_id: str,
        step_id: str,
        action_type: str,
        details: str,
        risk: RiskLevel,
        approved: bool,
    ) -> None:
        if self._audit_repo is None:
            return
        try:
            await self._audit_repo.log_audit(
                task_id=job_id,
                step_id=step_id,
                action_type=action_type,
                command_details=details,
                risk_level=risk.value,
                user_approved=approved,
            )
        except Exception as exc:
            logger.warning(f"Scheduler audit write skipped: {exc}")

    async def _plan_steps(
        self,
        goal: str,
        model_name: str,
        conversation_id: str,
    ) -> List[TaskStep]:
        outcome = await self._planner.plan_goal(
            goal=goal,
            conversation_id=conversation_id,
            model_name=model_name,
            include_history=False,
            allow_continuous=False,
        )
        if outcome.task and outcome.task.steps:
            return outcome.task.steps
        if outcome.clarification_message:
            raise ValueError(outcome.clarification_message)
        raise ValueError(outcome.error_message or "Could not plan a valid schedule for this goal.")

    @staticmethod
    def _build_confirmation_request(
        goal: str,
        run_at: float,
        highest_risk: RiskLevel,
        protected_steps: List[TaskStep],
    ) -> ConfirmationRequest:
        when_label = datetime.fromtimestamp(run_at).strftime("%Y-%m-%d %H:%M")
        first = protected_steps[0]
        details = first.action.model_dump() if len(protected_steps) == 1 else {
            "scheduled_for": when_label,
            "protected_actions": [s.action.model_dump() for s in protected_steps],
        }
        return ConfirmationRequest(
            task_id=f"sched-preview-{uuid.uuid4().hex[:8]}",
            step_id=first.step_id,
            action_summary=f"Pre-authorize scheduled execution ({when_label}): {goal}",
            command_details=details,
            risk_level=highest_risk,
        )

    async def preview_schedule(
        self,
        goal: str,
        run_at: float,
        model_name: Optional[str] = None,
    ) -> SchedulePreview:
        clean_goal = (goal or "").strip()
        if not clean_goal:
            raise ValueError("Scheduled task goal cannot be empty.")

        resolved_model = await self._llm.resolve_chat_model(model_name)
        steps = await self._plan_steps(clean_goal, resolved_model, conversation_id="schedule-preview")
        steps, highest_risk, protected = self._evaluate_steps_risk(steps)

        conf_req = (
            self._build_confirmation_request(clean_goal, run_at, highest_risk, protected)
            if protected
            else None
        )
        return SchedulePreview(
            goal_text=clean_goal,
            model_name=resolved_model,
            run_at=run_at,
            steps=steps,
            highest_risk=highest_risk,
            requires_approval=bool(protected),
            confirmation_request=conf_req,
        )

    async def create_job(
        self,
        goal: str,
        run_at: float,
        conversation_id: Optional[str] = None,
        model_name: Optional[str] = None,
        steps: Optional[List[TaskStep]] = None,
        pre_approved: bool = False,
    ) -> ScheduledJob:
        clean_goal = (goal or "").strip()
        if not clean_goal:
            raise ValueError("Scheduled task goal cannot be empty.")

        conv_id = (conversation_id or "").strip() or f"conv-sched-{uuid.uuid4().hex[:8]}"
        resolved_model = await self._llm.resolve_chat_model(model_name)
        planned_steps = list(steps) if steps else await self._plan_steps(clean_goal, resolved_model, conv_id)
        evaluated_steps, highest_risk, protected = self._evaluate_steps_risk(planned_steps)

        if protected and not pre_approved:
            raise PermissionError(
                f"Cannot schedule {highest_risk.value} action(s) without explicit Human Approval confirmation."
            )

        now = time.time()
        title = clean_goal[:36] + ("..." if len(clean_goal) > 36 else "")
        job = ScheduledJob(
            conversation_id=conv_id,
            title=title,
            goal_text=clean_goal,
            model_name=resolved_model,
            steps=evaluated_steps,
            run_at=float(run_at),
            status=ScheduledJobStatus.PENDING,
            pre_approved=bool(pre_approved),
            highest_risk=highest_risk,
            created_at=now,
            updated_at=now,
        )

        if self._conv_repo is not None:
            existing_conv = await self._conv_repo.get_conversation(conv_id)
            if not existing_conv:
                await self._conv_repo.create_conversation(
                    conversation_id=conv_id,
                    title=f"Scheduled: {title}",
                    model_name=resolved_model,
                )

        await self._repo.save_job(job)

        if protected and pre_approved:
            await self._record_audit(
                job_id=job.job_id,
                step_id=protected[0].step_id,
                action_type="SCHEDULED_PRE_APPROVAL",
                details=json.dumps([s.action.model_dump() for s in protected]),
                risk=highest_risk,
                approved=True,
            )

        return job

    async def list_jobs(
        self,
        status: Optional[ScheduledJobStatus] = None,
        limit: int = 50,
    ) -> List[ScheduledJob]:
        return await self._repo.list_jobs(status=status, limit=limit)

    async def cancel_job(self, job_id: str) -> ScheduledJob:
        job = await self._repo.get_job(job_id)
        if not job:
            raise LookupError(f"Scheduled job '{job_id}' not found.")
        if job.status in (ScheduledJobStatus.COMPLETED, ScheduledJobStatus.CANCELLED):
            return job
        await self._repo.update_job_status(job_id, ScheduledJobStatus.CANCELLED)
        updated = await self._repo.get_job(job_id)
        return updated or job.model_copy(update={"status": ScheduledJobStatus.CANCELLED})

    async def delete_job(self, job_id: str) -> bool:
        return await self._repo.delete_job(job_id)

    async def recover_stale_jobs(self) -> int:
        return await self._repo.recover_stale_running_jobs(
            "Interrupted while running (process restarted)."
        )

    async def _execute_locked_steps(self, job: ScheduledJob) -> Tuple[ScheduledJobStatus, str, Optional[str]]:
        """Executes immutable steps in dependency order through Driver & Verifier."""
        steps = list(job.steps)
        _, _, protected = self._evaluate_steps_risk(steps)
        if protected and not job.pre_approved:
            await self._record_audit(
                job_id=job.job_id,
                step_id=protected[0].step_id,
                action_type="SCHEDULED_BLOCKED",
                details=json.dumps([s.action.model_dump() for s in protected]),
                risk=job.highest_risk,
                approved=False,
            )
            return (
                ScheduledJobStatus.FAILED,
                f"Blocked scheduled job [{job.job_id}]: missing Human Approval Shield authorization.",
                "Missing pre-approval for protected action",
            )

        step_outputs: Dict[int, Any] = {}
        while True:
            runnable = DependencyGraphBuilder.get_runnable_steps(steps)
            if not runnable:
                for pending in steps:
                    if pending.status == StepStatus.PENDING:
                        pending.status = StepStatus.FAILED
                        pending.error = "Unresolvable dependency or cycle."
                break
            for step in runnable:
                step.status = StepStatus.RUNNING
                step.started_at = time.time()
                try:
                    resolved_params = resolve_step_parameters(step.action.parameters, step_outputs)
                    exec_action = step.action.model_copy(update={"parameters": resolved_params})
                    exec_result = await self._driver.execute_action(exec_action)
                except Exception as exc:
                    exec_result = ExecutionResult(success=False, error=str(exc))

                step.completed_at = time.time()
                if exec_result.success and ActionVerifier.verify_step(step.action, exec_result):
                    step.status = StepStatus.COMPLETED
                    step.output = exec_result.output
                    step_outputs[step.order] = exec_result.output
                else:
                    step.status = StepStatus.FAILED
                    step.error = exec_result.error or "Verification failed"

            if any(s.status == StepStatus.FAILED for s in steps):
                for pending in steps:
                    if pending.status == StepStatus.PENDING:
                        pending.status = StepStatus.SKIPPED
                break

        all_done = bool(steps) and all(s.status == StepStatus.COMPLETED for s in steps)
        final_status = ScheduledJobStatus.COMPLETED if all_done else ScheduledJobStatus.FAILED
        last_err: Optional[str] = next(
            (s.error for s in steps if s.status == StepStatus.FAILED and s.error),
            None,
        )
        summary = await self._synthesizer.synthesize_steps(
            goal=job.goal_text,
            status_label=final_status.value,
            steps=steps,
            model_name=job.model_name,
            header_prefix="Scheduled Task",
        )
        job.steps = steps
        return final_status, summary, last_err

    async def run_due_jobs(self) -> int:
        if self._tick_lock.locked():
            return 0

        async with self._tick_lock:
            now = time.time()
            min_time = now - self._max_catchup_seconds
            due_jobs = await self._repo.fetch_due_jobs(current_time=now, min_time=min_time)
            executed_count = 0

            for job in due_jobs:
                try:
                    claimed = await self._repo.claim_job_if_pending(job.job_id)
                    if not claimed:
                        logger.info(f"Scheduler skipped job '{job.job_id}' (no longer PENDING).")
                        continue
                    final_status, summary, err_text = await self._execute_locked_steps(job)
                except Exception as exc:
                    logger.error(f"Scheduled job '{job.job_id}' crashed during execution: {exc}")
                    final_status = ScheduledJobStatus.FAILED
                    err_text = str(exc)
                    summary = f"Scheduled Task [FAILED]: {job.goal_text}\n- Error: {err_text}"

                job.status = final_status
                job.result_summary = summary
                job.error_text = err_text
                job.executed_at = time.time()
                job.updated_at = job.executed_at

                persisted = False
                try:
                    persisted = await self._repo.complete_job_if_running(job)
                except Exception as save_exc:
                    logger.error(f"Failed saving scheduled job '{job.job_id}' status: {save_exc}")

                if persisted and self._conv_repo is not None:
                    try:
                        msg = Message(
                            conversation_id=job.conversation_id,
                            role="assistant",
                            content=summary,
                            model_name=job.model_name,
                            metadata={"scheduled_job_id": job.job_id, "status": final_status.value},
                        )
                        await self._conv_repo.save_message(msg)
                    except Exception as msg_exc:
                        logger.warning(f"Failed posting scheduled result to conversation: {msg_exc}")

                logger.info(
                    f"Scheduler executed job '{job.job_id}' -> {final_status.value}"
                    + ("" if persisted else " (skipped final save: cancelled or deleted)")
                )
                executed_count += 1

            return executed_count
