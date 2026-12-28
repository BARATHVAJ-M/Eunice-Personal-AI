"""Shared FastAPI Server-Sent Events (SSE) Streaming Adapter."""
import json
from typing import Any, AsyncIterable, Union
from fastapi.responses import StreamingResponse


def format_sse_frame(event: Union[str, dict, Any]) -> str:
    """Formats a stream payload (dict, Pydantic model, or raw frame) into an SSE line."""
    if isinstance(event, str):
        return event if event.startswith("data:") else f"data: {event}\n\n"
    if hasattr(event, "model_dump_json"):
        return f"data: {event.model_dump_json()}\n\n"
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def sse_response(events: AsyncIterable[Any]) -> StreamingResponse:
    """Wraps an async event generator in an SSE StreamingResponse ending with [DONE]."""

    async def _generator():
        sent_done = False
        async for ev in events:
            frame = format_sse_frame(ev)
            if frame.strip() == "data: [DONE]":
                sent_done = True
            yield frame
        if not sent_done:
            yield "data: [DONE]\n\n"

    return StreamingResponse(_generator(), media_type="text/event-stream")
