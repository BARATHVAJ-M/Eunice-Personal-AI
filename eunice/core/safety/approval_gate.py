"""Async single-event-loop approval gate for human confirmation."""
import asyncio
from typing import Dict
from eunice.core.schemas.contracts import ConfirmationRequest, ConfirmationResponse


class ApprovalGate:
    """Freezes step execution until the user clicks Approve or Deny on the UI."""

    def __init__(self):
        self._pending_requests: Dict[str, ConfirmationRequest] = {}
        self._response_events: Dict[str, asyncio.Event] = {}
        self._responses: Dict[str, ConfirmationResponse] = {}

    def register_request(self, request: ConfirmationRequest) -> None:
        self._pending_requests[request.request_id] = request
        self._response_events[request.request_id] = asyncio.Event()

    async def wait_for_approval(self, request_id: str, timeout: float = 300.0) -> ConfirmationResponse:
        event = self._response_events.get(request_id)
        if not event:
            return ConfirmationResponse(request_id=request_id, approved=False, rejection_reason="No request found")

        try:
            await asyncio.wait_for(event.wait(), timeout=timeout)
            return self._responses.get(request_id, ConfirmationResponse(request_id=request_id, approved=False))
        except asyncio.TimeoutError:
            self._cleanup(request_id)
            return ConfirmationResponse(request_id=request_id, approved=False, rejection_reason="Approval timed out")
        finally:
            self._cleanup(request_id)

    def resolve(self, response: ConfirmationResponse) -> bool:
        """Resolves a pending request; returns False if the request is unknown or expired."""
        request_id = response.request_id
        if request_id not in self._pending_requests:
            return False
        event = self._response_events.get(request_id)
        if event is None:
            return False
        self._responses[request_id] = response
        event.set()
        return True

    def cancel_task(self, task_id: str) -> None:
        """Immediately unblocks any pending approval waiters for a cancelled task."""
        matching_ids = [
            req_id
            for req_id, req in list(self._pending_requests.items())
            if req.task_id == task_id
        ]
        for req_id in matching_ids:
            self.resolve(
                ConfirmationResponse(
                    request_id=req_id,
                    approved=False,
                    rejection_reason="Task cancelled by user.",
                )
            )

    def cleanup_task(self, task_id: str) -> None:
        """Purges any unawaited requests belonging to a finished or abandoned task."""
        matching_ids = [
            req_id
            for req_id, req in list(self._pending_requests.items())
            if req.task_id == task_id
        ]
        for req_id in matching_ids:
            self._cleanup(req_id)

    def _cleanup(self, request_id: str) -> None:
        self._pending_requests.pop(request_id, None)
        self._response_events.pop(request_id, None)
        self._responses.pop(request_id, None)
