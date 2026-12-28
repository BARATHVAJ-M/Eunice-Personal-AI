"""Runtime Service Container populated by SystemLifecycle.boot()."""
from typing import Any, Optional
from eunice.core.chat import IChatService
from eunice.core.documents import StudyVaultService
from eunice.core.memory import UnifiedMemoryService
from eunice.core.orchestrator import CognitiveOrchestrator
from eunice.core.scheduler import ISchedulerService, SchedulerWorker
from eunice.core.tasks import TaskManagerService
from eunice.models import OllamaClient


class AppRuntime:
    """Holds initialized core services wired at boot via Dependency Injection."""

    def __init__(self):
        self.reset()

    def reset(self) -> None:
        self.booted: bool = False
        self.db_dialect: str = "sqlite"
        self.memory_service: Optional[UnifiedMemoryService] = None
        self.study_vault_service: Optional[StudyVaultService] = None
        self.orchestrator: Optional[CognitiveOrchestrator] = None
        self.task_service: Optional[TaskManagerService] = None
        self.chat_service: Optional[IChatService] = None
        self.scheduler_service: Optional[ISchedulerService] = None
        self.scheduler_worker: Optional[SchedulerWorker] = None
        self.ollama_client: Optional[OllamaClient] = None
        self.embedder: Optional[Any] = None


app_runtime = AppRuntime()
