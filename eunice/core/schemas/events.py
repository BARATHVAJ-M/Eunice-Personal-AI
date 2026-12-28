"""Event models for EUNICE async pub/sub bus."""
from enum import Enum
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
import time


class EventType(str, Enum):
    TOKEN_STREAM = "TOKEN_STREAM"
    STATUS_UPDATE = "STATUS_UPDATE"
    TASK_CREATED = "TASK_CREATED"
    TASK_STATUS_CHANGED = "TASK_STATUS_CHANGED"
    STEP_STARTED = "STEP_STARTED"
    STEP_COMPLETED = "STEP_COMPLETED"
    STEP_FAILED = "STEP_FAILED"
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED"
    APPROVAL_RESOLVED = "APPROVAL_RESOLVED"
    CLARIFICATION_NEEDED = "CLARIFICATION_NEEDED"
    ERROR = "ERROR"


class CoreEvent(BaseModel):
    event_type: EventType
    conversation_id: Optional[str] = None
    task_id: Optional[str] = None
    step_id: Optional[str] = None
    payload: Dict[str, Any] = Field(default_factory=dict)
    timestamp: float = Field(default_factory=time.time)
