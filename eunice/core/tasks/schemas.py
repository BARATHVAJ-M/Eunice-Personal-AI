"""Typed schemas for Task Manager & UI-ready SSE streaming."""
from enum import Enum
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class TaskRunMode(str, Enum):
    """Execution mode chosen by the user or hybrid router."""
    AUTO = "auto"   # Hybrid: TrafficCopRouter decides CHAT vs TASK
    CHAT = "chat"   # Force conversational chat
    TASK = "task"   # Force multi-step Task execution


class TaskStreamEvent(BaseModel):
    """Standardized SSE JSON event consumed by any frontend UI."""
    type: str = "task_event"
    event_type: str
    task_id: Optional[str] = None
    step_id: Optional[str] = None
    payload: Dict[str, Any] = Field(default_factory=dict)
