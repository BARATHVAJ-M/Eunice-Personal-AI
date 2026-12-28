"""Master System Lifecycle Coordinator (Composition Root)."""
import inspect

from eunice.core.chat import ChatService
from eunice.core.documents import StudyVaultService
from eunice.core.memory import MemoryPolicyConfig, UnifiedMemoryService
from eunice.core.orchestrator import CognitiveOrchestrator
from eunice.core.safety.policy_engine import PolicyEngine
from eunice.core.scheduler import SchedulerService, SchedulerWorker
from eunice.core.tasks import TaskManagerService
from eunice.core.voice import voice_engine
from eunice.driver import driver_container
from eunice.execution.core import connector_registry, load_default_connectors
from eunice.foundation.bootstrap.preflight import PreflightChecker
from eunice.foundation.bootstrap.runtime import app_runtime
from eunice.foundation.config import settings
from eunice.foundation.utils.logger import logger
from eunice.models import LifecycleManager, OllamaClient
from eunice.storage import db_factory
from eunice.storage.seeds.seeder import DatabaseSeeder


class SystemLifecycle:
    """Coordinates ordered startup, DI wiring, and graceful shutdown."""

    @classmethod
    async def boot(cls):
        if app_runtime.booted:
            return

        logger.info("==================================================")
        logger.info("  EUNICE: Sovereign Edge-Native AI System Booting ")
        logger.info("==================================================")

        # 1. Preflight checks
        PreflightChecker.check_python_version()
        PreflightChecker.ensure_directories()
        await PreflightChecker.check_ollama()

        # 2. Database & Seeding (configured via .env DATABASE_URL)
        db_factory.ensure_initialized()
        conv_repo = db_factory.get_conversation_repository()
        task_repo = db_factory.get_task_repository()
        sched_repo = db_factory.get_schedule_repository()
        audit_repo = db_factory.get_audit_repository()
        vec_repo = db_factory.get_vector_repository()
        vault_repo = db_factory.get_vault_repository()
        app_runtime.db_dialect = db_factory.get_driver().dialect
        logger.info(f"Database Ready (dialect={app_runtime.db_dialect}).")
        await DatabaseSeeder.seed_if_empty(conv_repo, task_repo)

        # 3. Wire Unified Memory Service via DI (using settings & .env)
        keep_alive = "0s" if settings.models.think_and_flush else settings.models.keep_alive
        embedder = db_factory.get_embedding_provider(
            ollama_url=settings.secrets.ollama_base_url,
            model=settings.models.embedding_model,
            keep_alive=keep_alive,
        )
        app_runtime.embedder = embedder
        memory_policy = MemoryPolicyConfig(
            short_term_ttl_days=settings.memory.short_term_ttl_days,
            short_term_max_messages=settings.memory.short_term_max_messages,
            long_term_recall_limit=settings.memory.long_term_recall_limit,
            min_relevance_score=settings.memory.min_relevance_score,
            embedding_model_name=settings.models.embedding_model,
        )
        app_runtime.memory_service = UnifiedMemoryService(
            short_term_store=conv_repo,
            long_term_store=vec_repo,
            embedder=embedder,
            policy=memory_policy,
        )
        expired_count = await app_runtime.memory_service.short_term.cleanup_expired()
        logger.info(
            f"Memory System Ready (TTL={memory_policy.short_term_ttl_days}d, "
            f"cleaned {expired_count} expired chats)."
        )

        # 4. Register Connectors via feature-aware loader
        loaded_count = load_default_connectors(connector_registry, settings)
        logger.info(f"App Connectors Loaded: {loaded_count}")

        # 5. Wire Ollama Client, Study Vaults, Orchestrator, Task Service & Chat Service via DI
        ollama_client = OllamaClient()
        app_runtime.ollama_client = ollama_client

        app_runtime.study_vault_service = StudyVaultService(
            vault_repo=vault_repo,
            vector_repo=vec_repo,
            embedder=embedder,
            llm_client=ollama_client,
            audit_repo=audit_repo,
            embedding_model_name=settings.models.embedding_model,
        )

        policy_engine = PolicyEngine(strict_mode=settings.safety.strict_mode)
        orchestrator = CognitiveOrchestrator(
            execution_driver=driver_container.execution_driver,
            policy_engine=policy_engine,
            task_repo=task_repo,
            audit_repo=audit_repo,
        )
        app_runtime.orchestrator = orchestrator
        app_runtime.task_service = TaskManagerService(
            orchestrator=orchestrator,
            task_repo=task_repo,
            llm_client=ollama_client,
            memory_service=app_runtime.memory_service,
        )
        if hasattr(task_repo, "recover_stale_tasks"):
            recovered_tasks = await task_repo.recover_stale_tasks()
            if recovered_tasks:
                logger.warning(f"Recovered {recovered_tasks} interrupted task(s) from prior run.")
        app_runtime.chat_service = ChatService(
            memory_service=app_runtime.memory_service,
            conv_repo=conv_repo,
            ollama_client=ollama_client,
            task_service=app_runtime.task_service,
            history_limit=min(20, settings.memory.short_term_max_messages),
            media_store=db_factory.get_media_store(),
        )
        app_runtime.scheduler_service = SchedulerService(
            schedule_repo=sched_repo,
            audit_repo=audit_repo,
            execution_driver=driver_container.execution_driver,
            llm_client=ollama_client,
            policy_engine=policy_engine,
            conv_repo=conv_repo,
            memory_service=app_runtime.memory_service,
            max_catchup_seconds=settings.scheduler.max_catchup_seconds,
        )
        if hasattr(app_runtime.scheduler_service, "recover_stale_jobs"):
            recovered = await app_runtime.scheduler_service.recover_stale_jobs()
            if recovered:
                logger.warning(f"Recovered {recovered} interrupted scheduled job(s) from prior run.")

        app_runtime.scheduler_worker = SchedulerWorker(
            scheduler=app_runtime.scheduler_service,
            poll_interval_seconds=settings.scheduler.poll_interval_seconds,
        )
        if settings.scheduler.enabled:
            app_runtime.scheduler_worker.start()

        if settings.features.enable_voice:
            voice_engine.schedule_warmup()

        app_runtime.booted = True
        logger.info("System Boot Complete. Core services (Chat, Memory, Tasks, Scheduler) ready.")

    @classmethod
    async def shutdown(cls):
        logger.info("EUNICE shutting down gracefully. Stopping scheduler & flushing model...")
        try:
            if app_runtime.scheduler_worker is not None:
                try:
                    await app_runtime.scheduler_worker.stop()
                except Exception as exc:
                    logger.warning(f"Scheduler shutdown warning: {exc}")

            if app_runtime.chat_service is not None and hasattr(app_runtime.chat_service, "shutdown"):
                try:
                    await app_runtime.chat_service.shutdown()
                except Exception as exc:
                    logger.warning(f"ChatService shutdown warning: {exc}")

            if app_runtime.orchestrator is not None and hasattr(app_runtime.orchestrator.event_bus, "shutdown"):
                try:
                    await app_runtime.orchestrator.event_bus.shutdown()
                except Exception as exc:
                    logger.warning(f"EventBus shutdown warning: {exc}")

            if hasattr(voice_engine, "shutdown"):
                try:
                    await voice_engine.shutdown()
                except Exception as exc:
                    logger.warning(f"VoiceEngine shutdown warning: {exc}")

            if app_runtime.ollama_client is not None:
                try:
                    resolved = await app_runtime.ollama_client.resolve_chat_model()
                    await LifecycleManager.flush_model(resolved)
                except Exception as exc:
                    logger.warning(f"Model flush skipped during shutdown: {exc}")
                try:
                    if hasattr(app_runtime.ollama_client, "aclose"):
                        await app_runtime.ollama_client.aclose()
                except Exception:
                    pass

            if app_runtime.embedder is not None and hasattr(app_runtime.embedder, "aclose"):
                try:
                    await app_runtime.embedder.aclose()
                except Exception:
                    pass

            try:
                await connector_registry.shutdown_all()
            except Exception as exc:
                logger.warning(f"Connector shutdown warning: {exc}")
        finally:
            try:
                db_factory.disconnect_all()
            except Exception as exc:
                logger.warning(f"Database disconnect warning: {exc}")
            app_runtime.reset()
