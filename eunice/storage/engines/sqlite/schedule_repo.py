"""Scheduled Jobs Repository via IDatabaseDriver."""
import asyncio
import json
import time
from typing import Any, Dict, List, Optional

from eunice.core.schemas.contracts import (
    RiskLevel,
    ScheduledJob,
    ScheduledJobStatus,
    TaskStep,
)
from eunice.storage.contracts.base_driver import IDatabaseDriver
from eunice.storage.contracts.schedule_repo import IScheduleRepository
from .common import parse_enum, safe_json_loads


class SQLiteScheduleRepository(IScheduleRepository):
    """Manages scheduled jobs via IDatabaseDriver."""

    def __init__(self, driver: IDatabaseDriver):
        self.driver = driver

    @staticmethod
    def _row_to_job(row: Dict[str, Any]) -> ScheduledJob:
        raw_steps = safe_json_loads(row.get("steps_json"), [])
        steps = [TaskStep(**s) for s in raw_steps if isinstance(s, dict)]
        highest_risk = parse_enum(RiskLevel, row.get("highest_risk"), RiskLevel.SAFE)
        status = parse_enum(ScheduledJobStatus, row.get("status"), ScheduledJobStatus.FAILED)
        return ScheduledJob(
            job_id=row["job_id"],
            conversation_id=row["conversation_id"],
            title=row["title"],
            goal_text=row["goal_text"],
            model_name=row["model_name"],
            steps=steps,
            run_at=float(row["run_at"]),
            status=status,
            pre_approved=bool(row.get("pre_approved")),
            highest_risk=highest_risk,
            result_summary=row.get("result_summary"),
            error_text=row.get("error_text"),
            created_at=float(row["created_at"]),
            updated_at=float(row["updated_at"]),
            executed_at=float(row["executed_at"]) if row.get("executed_at") is not None else None,
        )

    async def save_job(self, job: ScheduledJob) -> None:
        query = """
        INSERT INTO scheduled_jobs
        (job_id, conversation_id, title, goal_text, model_name, steps_json, run_at, status,
         pre_approved, highest_risk, result_summary, error_text, created_at, updated_at, executed_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (job_id) DO UPDATE SET
            title = EXCLUDED.title,
            steps_json = EXCLUDED.steps_json,
            run_at = EXCLUDED.run_at,
            status = EXCLUDED.status,
            pre_approved = EXCLUDED.pre_approved,
            highest_risk = EXCLUDED.highest_risk,
            result_summary = EXCLUDED.result_summary,
            error_text = EXCLUDED.error_text,
            updated_at = EXCLUDED.updated_at,
            executed_at = EXCLUDED.executed_at
        """
        steps_payload = json.dumps([s.model_dump() for s in job.steps])
        await asyncio.to_thread(
            self.driver.execute,
            query,
            (
                job.job_id,
                job.conversation_id,
                job.title,
                job.goal_text,
                job.model_name,
                steps_payload,
                job.run_at,
                job.status.value,
                1 if job.pre_approved else 0,
                job.highest_risk.value,
                job.result_summary,
                job.error_text,
                job.created_at,
                job.updated_at,
                job.executed_at,
            ),
        )

    async def get_job(self, job_id: str) -> Optional[ScheduledJob]:
        row = await asyncio.to_thread(
            self.driver.fetch_one,
            "SELECT * FROM scheduled_jobs WHERE job_id = ?",
            (job_id,),
        )
        return self._row_to_job(row) if row else None

    async def list_jobs(
        self,
        status: Optional[ScheduledJobStatus] = None,
        limit: int = 50,
    ) -> List[ScheduledJob]:
        if status is not None:
            rows = await asyncio.to_thread(
                self.driver.fetch_all,
                "SELECT * FROM scheduled_jobs WHERE status = ? ORDER BY run_at ASC LIMIT ?",
                (status.value, limit),
            )
        else:
            rows = await asyncio.to_thread(
                self.driver.fetch_all,
                "SELECT * FROM scheduled_jobs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            )
        return [self._row_to_job(r) for r in rows]

    async def fetch_due_jobs(self, current_time: float, min_time: float = 0.0) -> List[ScheduledJob]:
        rows = await asyncio.to_thread(
            self.driver.fetch_all,
            """
            SELECT * FROM scheduled_jobs
            WHERE status = ? AND run_at <= ? AND run_at >= ?
            ORDER BY run_at ASC
            """,
            (ScheduledJobStatus.PENDING.value, current_time, min_time),
        )
        return [self._row_to_job(r) for r in rows]

    async def update_job_status(
        self,
        job_id: str,
        status: ScheduledJobStatus,
        result_summary: Optional[str] = None,
        error_text: Optional[str] = None,
        executed_at: Optional[float] = None,
    ) -> None:
        await asyncio.to_thread(
            self.driver.execute,
            """
            UPDATE scheduled_jobs
            SET status = ?,
                result_summary = COALESCE(?, result_summary),
                error_text = COALESCE(?, error_text),
                executed_at = COALESCE(?, executed_at),
                updated_at = ?
            WHERE job_id = ?
            """,
            (status.value, result_summary, error_text, executed_at, time.time(), job_id),
        )

    async def claim_job_if_pending(self, job_id: str) -> bool:
        count = await asyncio.to_thread(
            self.driver.execute,
            """
            UPDATE scheduled_jobs
            SET status = ?, updated_at = ?
            WHERE job_id = ? AND status = ?
            """,
            (ScheduledJobStatus.RUNNING.value, time.time(), job_id, ScheduledJobStatus.PENDING.value),
        )
        return bool(count and count > 0)

    async def delete_job(self, job_id: str) -> bool:
        count = await asyncio.to_thread(
            self.driver.execute,
            "DELETE FROM scheduled_jobs WHERE job_id = ?",
            (job_id,),
        )
        return count > 0

    async def recover_stale_running_jobs(self, error_text: str) -> int:
        now = time.time()
        return await asyncio.to_thread(
            self.driver.execute,
            """
            UPDATE scheduled_jobs
            SET status = ?,
                error_text = ?,
                result_summary = COALESCE(result_summary, ?),
                updated_at = ?
            WHERE status = ?
            """,
            (
                ScheduledJobStatus.FAILED.value,
                error_text,
                f"Scheduled Task [FAILED]: {error_text}",
                now,
                ScheduledJobStatus.RUNNING.value,
            ),
        )

    async def complete_job_if_running(self, job: ScheduledJob) -> bool:
        """Atomically persists final job output ONLY if status is still RUNNING (blocks cancel/delete race)."""
        steps_payload = json.dumps([s.model_dump() for s in job.steps])
        count = await asyncio.to_thread(
            self.driver.execute,
            """
            UPDATE scheduled_jobs
            SET steps_json = ?,
                status = ?,
                result_summary = ?,
                error_text = ?,
                executed_at = ?,
                updated_at = ?
            WHERE job_id = ? AND status = ?
            """,
            (
                steps_payload,
                job.status.value,
                job.result_summary,
                job.error_text,
                job.executed_at,
                job.updated_at,
                job.job_id,
                ScheduledJobStatus.RUNNING.value,
            ),
        )
        return count > 0
