"""Scheduled Task & Timed Action API Endpoints."""
from typing import List, Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from eunice.core.scheduler import ISchedulerService, ScheduledJobStatus
from eunice.core.schemas.contracts import TaskStep
from eunice.foundation.bootstrap.runtime import app_runtime

router = APIRouter(tags=["Scheduler"])


class PreviewScheduleRequest(BaseModel):
    goal: str
    run_at: float
    model: Optional[str] = None


class CreateScheduleRequest(BaseModel):
    goal: str
    run_at: float
    conversation_id: Optional[str] = None
    model: Optional[str] = None
    steps: Optional[List[TaskStep]] = None
    pre_approved: bool = False


def _require_scheduler() -> ISchedulerService:
    if app_runtime.scheduler_service is None:
        raise HTTPException(status_code=503, detail="Scheduler service not initialized. Boot system first.")
    return app_runtime.scheduler_service


@router.get("/schedules")
async def list_schedules(status: Optional[ScheduledJobStatus] = None, limit: int = Query(default=50, ge=1, le=200)):
    scheduler = _require_scheduler()
    jobs = await scheduler.list_jobs(status=status, limit=limit)
    return [j.model_dump() for j in jobs]


@router.post("/schedules/preview")
async def preview_schedule(payload: PreviewScheduleRequest):
    scheduler = _require_scheduler()
    try:
        preview = await scheduler.preview_schedule(
            goal=payload.goal,
            run_at=payload.run_at,
            model_name=payload.model,
        )
        return preview.model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/schedules")
async def create_schedule(payload: CreateScheduleRequest):
    scheduler = _require_scheduler()
    try:
        job = await scheduler.create_job(
            goal=payload.goal,
            run_at=payload.run_at,
            conversation_id=payload.conversation_id,
            model_name=payload.model,
            steps=payload.steps,
            pre_approved=payload.pre_approved,
        )
        return job.model_dump()
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/schedules/{job_id}/cancel")
async def cancel_schedule(job_id: str):
    scheduler = _require_scheduler()
    try:
        job = await scheduler.cancel_job(job_id)
        return job.model_dump()
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.delete("/schedules/{job_id}")
async def delete_schedule(job_id: str):
    scheduler = _require_scheduler()
    deleted = await scheduler.delete_job(job_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Scheduled job '{job_id}' not found.")
    return {"status": "deleted", "job_id": job_id}
