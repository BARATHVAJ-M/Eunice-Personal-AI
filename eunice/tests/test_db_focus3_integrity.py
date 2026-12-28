"""Focus #3 TDD tests: Media URL reload parity, JSON task output round-trip, atomic scheduler transition, and DI media injection."""
from __future__ import annotations

import base64
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from eunice.core.chat.service import ChatService
from eunice.core.memory import MemoryPolicyConfig, UnifiedMemoryService
from eunice.core.scheduler.contracts import ScheduledJob, ScheduledJobStatus
from eunice.core.scheduler.service import SchedulerService
from eunice.core.schemas.contracts import (
    ExecutionResult,
    RiskLevel,
    StepAction,
    StepStatus,
    Task,
    TaskStatus,
    TaskStep,
)
from eunice.storage.drivers.sqlite_driver import SQLiteDriver
from eunice.storage.engines.media_store import LocalMediaStore
from eunice.storage.engines.sqlite.conversation_repo import SQLiteConversationRepository
from eunice.storage.engines.sqlite.schedule_repo import SQLiteScheduleRepository
from eunice.storage.engines.sqlite.task_repo import SQLiteTaskRepository
from eunice.storage.engines.vector.vector_store import SQLiteVectorRepository
from eunice.storage.migrations.migrator import DatabaseMigrator


@pytest.mark.asyncio
async def test_reloaded_conversation_preserves_media_urls_as_images(tmp_path):
    driver = SQLiteDriver(str(tmp_path / "media_reload.db"))
    try:
        DatabaseMigrator.run_migrations(driver)
        conv_repo = SQLiteConversationRepository(driver)
        vec_repo = SQLiteVectorRepository(driver)
        media_store = LocalMediaStore(tmp_path / "media")
        memory = UnifiedMemoryService(
            short_term_store=conv_repo,
            long_term_store=vec_repo,
            embedder=SimpleNamespace(get_embedding=AsyncMock(return_value=[1.0])),
            policy=MemoryPolicyConfig(),
        )
        chat_svc = ChatService(
            memory_service=memory,
            conv_repo=conv_repo,
            ollama_client=SimpleNamespace(resolve_chat_model=AsyncMock(return_value="qwen3.5:4b")),
            media_store=media_store,
        )

        # Tiny valid 1x1 PNG base64
        png_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode("ascii")
        await chat_svc._prepare_user_turn(
            conversation_id="conv-img-reload",
            user_text="What is in this image?",
            model="qwen3.5:4b",
            images=[png_b64],
        )

        reloaded = await conv_repo.get_messages("conv-img-reload", limit=10)
        assert len(reloaded) == 1
        assert len(reloaded[0].images) == 1
        assert reloaded[0].images[0].startswith("/api/media/conv-img-reload/")
    finally:
        driver.disconnect()


@pytest.mark.asyncio
async def test_task_step_structured_output_roundtrips_as_json(tmp_path):
    driver = SQLiteDriver(str(tmp_path / "task_json.db"))
    try:
        DatabaseMigrator.run_migrations(driver)
        repo = SQLiteTaskRepository(driver)

        structured_out = {"vault_id": "v1", "matches": [{"filename": "notes.pdf", "page_num": 3}]}
        task = Task(
            task_id="task-json-1",
            conversation_id="conv-1",
            user_goal="Query vault",
            model_name="qwen3.5:4b",
            status=TaskStatus.COMPLETED,
            result_summary="Done",
            steps=[
                TaskStep(
                    step_id="step-1",
                    task_id="task-json-1",
                    order=1,
                    description="Query study vault",
                    action=StepAction(tool_name="study_vault", action="query", parameters={"query": "deadlock"}),
                    risk_level=RiskLevel.SAFE,
                    status=StepStatus.COMPLETED,
                    output=structured_out,
                ),
                TaskStep(
                    step_id="step-2",
                    task_id="task-json-1",
                    order=2,
                    description="Plain text step",
                    action=StepAction(tool_name="os", action="get_telemetry", parameters={}),
                    risk_level=RiskLevel.SAFE,
                    status=StepStatus.COMPLETED,
                    output="plain telemetry string",
                ),
            ],
        )
        await repo.save_task(task)

        loaded = await repo.get_task("task-json-1")
        assert loaded is not None
        assert isinstance(loaded.steps[0].output, dict)
        assert loaded.steps[0].output == structured_out
        assert loaded.steps[1].output == "plain telemetry string"

        recent = await repo.list_recent_tasks(limit=5)
        assert len(recent) == 1
        assert isinstance(recent[0].steps[0].output, dict)
        assert recent[0].steps[0].output == structured_out
    finally:
        driver.disconnect()


@pytest.mark.asyncio
async def test_scheduler_does_not_overwrite_cancelled_or_deleted_job(tmp_path):
    driver = SQLiteDriver(str(tmp_path / "sched_race.db"))
    try:
        DatabaseMigrator.run_migrations(driver)
        sched_repo = SQLiteScheduleRepository(driver)

        now = time.time()
        job_cancel = ScheduledJob(
            job_id="job-race-cancel",
            conversation_id="conv-1",
            title="Cancel race",
            goal_text="Check telemetry",
            model_name="qwen3.5:4b",
            steps=[
                TaskStep(
                    step_id="s-c",
                    task_id="job-race-cancel",
                    order=1,
                    description="Check telemetry",
                    action=StepAction(tool_name="os", action="get_telemetry", parameters={}),
                    risk_level=RiskLevel.SAFE,
                )
            ],
            run_at=now - 5.0,
            status=ScheduledJobStatus.PENDING,
            pre_approved=True,
        )
        job_delete = ScheduledJob(
            job_id="job-race-delete",
            conversation_id="conv-1",
            title="Delete race",
            goal_text="Check telemetry 2",
            model_name="qwen3.5:4b",
            steps=[
                TaskStep(
                    step_id="s-d",
                    task_id="job-race-delete",
                    order=1,
                    description="Check telemetry",
                    action=StepAction(tool_name="os", action="get_telemetry", parameters={}),
                    risk_level=RiskLevel.SAFE,
                )
            ],
            run_at=now - 4.0,
            status=ScheduledJobStatus.PENDING,
            pre_approved=True,
        )
        await sched_repo.save_job(job_cancel)
        await sched_repo.save_job(job_delete)

        class RacingDriver:
            async def execute_action(self, action):
                # User cancels first job while it is executing, and deletes the second job mid-flight!
                existing_c = await sched_repo.get_job("job-race-cancel")
                if existing_c and existing_c.status == ScheduledJobStatus.RUNNING:
                    await sched_repo.update_job_status("job-race-cancel", ScheduledJobStatus.CANCELLED)
                existing_d = await sched_repo.get_job("job-race-delete")
                if existing_d and existing_d.status == ScheduledJobStatus.RUNNING:
                    await sched_repo.delete_job("job-race-delete")
                return ExecutionResult(success=True, output={"ok": True})

            @staticmethod
            def get_action_risk(*_a, **_kw):
                return RiskLevel.SAFE

            @staticmethod
            def get_action_risk_tier(*_a, **_kw):
                return RiskLevel.SAFE

        fake_llm = SimpleNamespace(resolve_chat_model=AsyncMock(return_value="qwen3.5:4b"))
        svc = SchedulerService(
            schedule_repo=sched_repo,
            execution_driver=RacingDriver(),
            llm_client=fake_llm,
        )
        await svc.run_due_jobs()

        reloaded_cancel = await sched_repo.get_job("job-race-cancel")
        assert reloaded_cancel is not None
        assert reloaded_cancel.status == ScheduledJobStatus.CANCELLED

        reloaded_delete = await sched_repo.get_job("job-race-delete")
        assert reloaded_delete is None
    finally:
        driver.disconnect()


def test_lifecycle_wires_media_store_explicitly_on_chat_service():
    from pathlib import Path

    lifecycle_src = (
        Path(__file__).resolve().parents[1] / "foundation" / "bootstrap" / "lifecycle.py"
    ).read_text(encoding="utf-8")
    assert "media_store=db_factory.get_media_store()" in lifecycle_src
