"""Task Lifecycle, Explicit Run, Human Approval & Kill Switch Endpoints."""
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from eunice.core.tasks import TaskManagerService, TaskRunMode
from eunice.foundation.api.sse import sse_response
from eunice.foundation.bootstrap.runtime import app_runtime

router = APIRouter(tags=["Tasks"])


class RunTaskRequest(BaseModel):
    goal: str
    conversation_id: str = "default-task-session"
    model: Optional[str] = None


class ApprovalPayload(BaseModel):
    request_id: str
    approved: bool
    rejection_reason: Optional[str] = None
    grant_task_lease: bool = False
    lease_duration_seconds: Optional[float] = None


def _require_task_service() -> TaskManagerService:
    if app_runtime.task_service is None:
        raise HTTPException(status_code=503, detail="Task service not initialized. Boot system first.")
    return app_runtime.task_service


@router.get("/tasks")
async def list_tasks(limit: int = Query(default=25, ge=1, le=200)):
    task_service = _require_task_service()
    tasks = await task_service.list_recent_tasks(limit=limit)
    return [t.model_dump() for t in tasks]


@router.post("/tasks/run")
async def run_task_explicitly(payload: RunTaskRequest):
    """Direct Task execution endpoint (records goal & summary into conversation history)."""
    if app_runtime.chat_service is not None:
        return sse_response(
            app_runtime.chat_service.stream_turn(
                conversation_id=payload.conversation_id,
                user_text=payload.goal,
                model=payload.model,
                mode=TaskRunMode.TASK,
            )
        )

    task_service = _require_task_service()
    return sse_response(
        task_service.execute_goal(
            goal=payload.goal,
            conversation_id=payload.conversation_id,
            model_name=payload.model or "",
        )
    )


@router.post("/tasks/approval")
async def resolve_approval(payload: ApprovalPayload):
    """Resolves the Shield ApprovalGate for a pending ELEVATED/CRITICAL step."""
    task_service = _require_task_service()
    resolved = task_service.resolve_approval(
        request_id=payload.request_id,
        approved=payload.approved,
        rejection_reason=payload.rejection_reason,
        grant_task_lease=payload.grant_task_lease,
        lease_duration_seconds=payload.lease_duration_seconds,
    )
    if not resolved:
        raise HTTPException(
            status_code=404,
            detail=f"Approval request '{payload.request_id}' not found or already resolved.",
        )
    return {"status": "resolved", "request_id": payload.request_id, "approved": payload.approved}


@router.post("/tasks/{task_id}/cancel")
async def cancel_running_task(task_id: str):
    """Instant Kill Switch to halt a running or approval-paused task."""
    task_service = _require_task_service()
    await task_service.cancel_task(task_id)
    return {"status": "cancelled", "task_id": task_id}
