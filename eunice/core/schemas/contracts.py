"""Universal Data Contracts for EUNICE Cognitive Kernel."""
from enum import Enum
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
import time
import uuid


class RiskLevel(str, Enum):
    SAFE = "SAFE"                 # Read-only, calculation, informational
    ELEVATED = "ELEVATED"         # File write, non-destructive network request
    CRITICAL = "CRITICAL"         # Shell script, delete file, system settings change


class StepStatus(str, Enum):
    PENDING = "PENDING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class TaskStatus(str, Enum):
    PLANNING = "PLANNING"
    READY = "READY"
    IN_PROGRESS = "IN_PROGRESS"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class ExecutionMode(str, Enum):
    DAG = "dag"
    CONTINUOUS = "continuous"


class StepAction(BaseModel):
    tool_name: str = Field(..., description="Target tool or connector (e.g., 'os', 'desktop', 'web', 'gmail')")
    action: str = Field(..., description="Action method to call (e.g., 'execute_command', 'write_file')")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Parameters to pass to the tool")


class TaskStep(BaseModel):
    step_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    task_id: str
    order: int
    description: str
    action: StepAction
    risk_level: RiskLevel = RiskLevel.SAFE
    status: StepStatus = StepStatus.PENDING
    dependencies: List[str] = Field(default_factory=list, description="IDs of steps that must finish first")
    output: Optional[Any] = None
    error: Optional[str] = None
    started_at: Optional[float] = None
    completed_at: Optional[float] = None


class Task(BaseModel):
    task_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    conversation_id: str
    user_goal: str
    model_name: str
    steps: List[TaskStep] = Field(default_factory=list)
    status: TaskStatus = TaskStatus.PLANNING
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)
    result_summary: Optional[str] = None


class Message(BaseModel):
    message_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    conversation_id: str
    role: str = Field(..., description="'user', 'assistant', or 'system'")
    content: str
    images: List[str] = Field(default_factory=list, description="Optional base64-encoded images for vision")
    model_name: Optional[str] = None
    timestamp: float = Field(default_factory=time.time)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ConfirmationRequest(BaseModel):
    request_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    task_id: str
    step_id: str
    action_summary: str
    command_details: Dict[str, Any]
    risk_level: RiskLevel
    created_at: float = Field(default_factory=time.time)


class ConfirmationResponse(BaseModel):
    request_id: str
    approved: bool
    modified_parameters: Optional[Dict[str, Any]] = None
    rejection_reason: Optional[str] = None
    grant_task_lease: bool = False
    lease_duration_seconds: Optional[float] = None


class TaskApprovalLease(BaseModel):
    task_id: str
    allowed_tools: List[str] = Field(default_factory=list)
    max_risk: RiskLevel = RiskLevel.ELEVATED
    expires_at: float
    granted_at: float = Field(default_factory=time.time)


class ContinuousGoalSpec(BaseModel):
    mode: ExecutionMode = ExecutionMode.CONTINUOUS
    initial_steps: List[TaskStep] = Field(default_factory=list)
    loop_objective: str
    watch_tool: str = "desktop"
    watch_target: str = ""
    duration_seconds: float = 60.0
    poll_interval_seconds: float = 4.0
    max_iterations: int = 20


class ExecutionResult(BaseModel):
    success: bool
    output: Any = None
    error: Optional[str] = None
    exit_code: Optional[int] = 0
    duration_seconds: float = 0.0


class ScheduledJobStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class ScheduledJob(BaseModel):
    """Persisted unit of timed future work (immutable locked steps once pre-approved)."""
    job_id: str = Field(default_factory=lambda: f"job-{uuid.uuid4().hex[:10]}")
    conversation_id: str
    title: str
    goal_text: str
    model_name: str
    steps: List[TaskStep] = Field(default_factory=list)
    run_at: float
    status: ScheduledJobStatus = ScheduledJobStatus.PENDING
    pre_approved: bool = False
    highest_risk: RiskLevel = RiskLevel.SAFE
    result_summary: Optional[str] = None
    error_text: Optional[str] = None
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)
    executed_at: Optional[float] = None


class SchedulePreview(BaseModel):
    """Planned steps and optional Shield ConfirmationRequest returned before committing a schedule."""
    goal_text: str
    model_name: str
    run_at: float
    steps: List[TaskStep] = Field(default_factory=list)
    highest_risk: RiskLevel = RiskLevel.SAFE
    requires_approval: bool = False
    confirmation_request: Optional[ConfirmationRequest] = None
