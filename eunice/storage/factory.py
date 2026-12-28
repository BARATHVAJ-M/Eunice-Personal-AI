"""Dependency Injection (DI) Container & Lazy Factory for EUNICE Storage."""
import os
from typing import Optional
from urllib.parse import unquote

from eunice.core.memory.domain.ports import IEmbeddingProvider
from eunice.foundation.config import settings
from eunice.storage.contracts.audit_repo import IAuditRepository
from eunice.storage.contracts.base_driver import IDatabaseDriver
from eunice.storage.contracts.conversation_repo import IConversationRepository
from eunice.storage.contracts.schedule_repo import IScheduleRepository
from eunice.storage.contracts.task_repo import ITaskRepository
from eunice.storage.contracts.vault_repo import IVaultRepository
from eunice.storage.contracts.vector_repo import IVectorRepository
from eunice.storage.drivers.postgres_driver import PostgresDriver
from eunice.storage.drivers.sqlite_driver import SQLiteDriver
from eunice.storage.engines.sqlite.repositories import (
    SQLiteAuditRepository,
    SQLiteConversationRepository,
    SQLiteScheduleRepository,
    SQLiteTaskRepository,
    SQLiteVaultRepository,
)
from eunice.storage.engines.media_store import LocalMediaStore
from eunice.storage.engines.vector.embeddings import LocalEmbeddingClient
from eunice.storage.engines.vector.vector_store import SQLiteVectorRepository
from eunice.storage.migrations.migrator import DatabaseMigrator


def build_driver_from_url(db_url: str, base_dir: str) -> IDatabaseDriver:
    """Builds the configured IDatabaseDriver from DATABASE_URL (.env)."""
    url = (db_url or "").strip()
    lower = url.lower()

    if lower.startswith("postgresql://") or lower.startswith("postgres://"):
        return PostgresDriver(url)

    if lower.startswith("sqlite:///"):
        raw_path = unquote(url[len("sqlite:///"):]).strip()
        if raw_path.lower() == ":memory:":
            return SQLiteDriver(":memory:")
        db_path = raw_path if os.path.isabs(raw_path) else os.path.join(base_dir, raw_path)
        return SQLiteDriver(db_path)

    if not url:
        fallback = os.path.join(base_dir, settings.paths.database_file)
        return SQLiteDriver(fallback)

    raise ValueError(
        f"Unsupported DATABASE_URL scheme: '{url}'. Supported schemes: 'sqlite:///' or 'postgresql://'."
    )


class DatabaseFactory:
    """Factory reading .env DATABASE_URL and injecting configured driver & repositories lazily."""

    def __init__(self, database_url: Optional[str] = None, auto_init: bool = True):
        self._base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        self._pending_url: Optional[str] = database_url
        self.driver: Optional[IDatabaseDriver] = None
        self.conversation_repo: Optional[IConversationRepository] = None
        self.task_repo: Optional[ITaskRepository] = None
        self.schedule_repo: Optional[IScheduleRepository] = None
        self.audit_repo: Optional[IAuditRepository] = None
        self.vector_repo: Optional[IVectorRepository] = None
        self.vault_repo: Optional[IVaultRepository] = None
        self.media_store: Optional[LocalMediaStore] = None
        if auto_init:
            self.reconfigure(database_url or settings.database.url)

    def ensure_initialized(self) -> None:
        if self.driver is None:
            self.reconfigure(self._pending_url or settings.database.url)

    def reconfigure(self, database_url: str) -> None:
        """Initializes (or swaps) the underlying IDatabaseDriver and runs migrations cleanly."""
        self.disconnect_all()
        self._pending_url = database_url
        self.driver = build_driver_from_url(database_url, self._base_dir)
        DatabaseMigrator.run_migrations(self.driver)
        self.conversation_repo = SQLiteConversationRepository(self.driver)
        self.task_repo = SQLiteTaskRepository(self.driver)
        self.schedule_repo = SQLiteScheduleRepository(self.driver)
        self.audit_repo = SQLiteAuditRepository(self.driver)
        self.vector_repo = SQLiteVectorRepository(self.driver)
        self.vault_repo = SQLiteVaultRepository(self.driver)

    def disconnect_all(self) -> None:
        if self.driver is not None:
            try:
                self.driver.disconnect()
            except Exception:
                pass
            self.driver = None

    def get_driver(self) -> IDatabaseDriver:
        self.ensure_initialized()
        return self.driver

    def get_conversation_repository(self) -> IConversationRepository:
        self.ensure_initialized()
        return self.conversation_repo

    def get_task_repository(self) -> ITaskRepository:
        self.ensure_initialized()
        return self.task_repo

    def get_schedule_repository(self) -> IScheduleRepository:
        self.ensure_initialized()
        return self.schedule_repo

    def get_audit_repository(self) -> IAuditRepository:
        self.ensure_initialized()
        return self.audit_repo

    def get_vector_repository(self) -> IVectorRepository:
        self.ensure_initialized()
        return self.vector_repo

    def get_vault_repository(self) -> IVaultRepository:
        self.ensure_initialized()
        return self.vault_repo

    def get_media_store(self) -> LocalMediaStore:
        if self.media_store is None:
            self.media_store = LocalMediaStore(os.path.join(self._base_dir, "storage", "media"))
        return self.media_store

    @staticmethod
    def get_embedding_provider(ollama_url: str, model: str, keep_alive: str = "5m") -> IEmbeddingProvider:
        return LocalEmbeddingClient(ollama_url=ollama_url, model=model, keep_alive=keep_alive)


# Lazy global DI singleton (zero import-time disk/DB side effects)
db_factory = DatabaseFactory(auto_init=False)
