"""Phase 1 TDD verification: Uvicorn lifespan boot, crash recovery, cancel/timeout races, parallel context & hash-before-extract."""
from __future__ import annotations

import asyncio
from pathlib import Path
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from eunice.core.chat.service import ChatService
from eunice.core.documents.extractor import compute_file_sha256
from eunice.core.documents.service import StudyVaultService
from eunice.core.orchestrator import CognitiveOrchestrator
from eunice.core.planning.goal_planner import PlanOutcome
from eunice.core.safety.approval_gate import ApprovalGate
from eunice.core.scheduler.service import SchedulerService
from eunice.core.schemas.contracts import (
    ConfirmationRequest,
    ConfirmationResponse,
    Message,
    RiskLevel,
    ScheduledJob,
    ScheduledJobStatus,
    StepAction,
    StepStatus,
    Task,
    TaskStatus,
    TaskStep,
)
from eunice.core.tasks.runner import TaskRunner
from eunice.storage.drivers.sqlite_driver import SQLiteDriver
from eunice.storage.engines.sqlite.conversation_repo import SQLiteConversationRepository
from eunice.storage.engines.sqlite.schedule_repo import SQLiteScheduleRepository
from eunice.storage.engines.sqlite.task_repo import SQLiteTaskRepository
from eunice.storage.engines.sqlite.vault_repo import SQLiteVaultRepository
from eunice.storage.engines.vector.vector_store import SQLiteVectorRepository
from eunice.storage.migrations.migrator import DatabaseMigrator

EUNICE_DIR = Path(__file__).resolve().parents[1]


def _setup_sqlite_driver(tmp_path: Path) -> SQLiteDriver:
    driver = SQLiteDriver(str(tmp_path / "phase_a.db"))
    driver.connect()
    DatabaseMigrator.run_migrations(driver)
    return driver


def test_entrypoints_defer_boot_to_uvicorn_lifespan_and_cleanup():
    main_src = (EUNICE_DIR / "main.py").read_text(encoding="utf-8")
    desktop_src = (EUNICE_DIR / "desktop_app.py").read_text(encoding="utf-8")

    assert "asyncio.run(SystemLifecycle.boot())" not in main_src
    assert "asyncio.run(SystemLifecycle.boot())" not in desktop_src
    assert "server.should_exit = True" in desktop_src
    # Should ensure server_thread exit cleanup covers GUI returns too
    assert "finally:" in desktop_src


@pytest.mark.asyncio
async def test_recover_stale_tasks_marks_interrupted_tasks_and_steps_failed(tmp_path: Path):
    driver = _setup_sqlite_driver(tmp_path)
    try:
        repo = SQLiteTaskRepository(driver)
        now = time.time()
        stale_task = Task(
            task_id="task-stale-1",
            conversation_id="conv-1",
            user_goal="Run something",
            model_name="qwen3.5:4b",
            status=TaskStatus.IN_PROGRESS,
            created_at=now,
            updated_at=now,
            steps=[
                TaskStep(
                    step_id="step-1",
                    task_id="task-stale-1",
                    order=1,
                    description="Done step",
                    action=StepAction(tool_name="os", action="get_telemetry"),
                    status=StepStatus.COMPLETED,
                ),
                TaskStep(
                    step_id="step-2",
                    task_id="task-stale-1",
                    order=2,
                    description="Running step",
                    action=StepAction(tool_name="os", action="run_command"),
                    status=StepStatus.RUNNING,
                ),
                TaskStep(
                    step_id="step-3",
                    task_id="task-stale-1",
                    order=3,
                    description="Awaiting approval",
                    action=StepAction(tool_name="os", action="delete_file"),
                    status=StepStatus.AWAITING_APPROVAL,
                ),
            ],
        )
        await repo.save_task(stale_task)

        recovered = await repo.recover_stale_tasks()
        assert recovered == 1

        loaded = await repo.get_task("task-stale-1")
        assert loaded is not None
        assert loaded.status == TaskStatus.FAILED
        assert loaded.steps[0].status == StepStatus.COMPLETED
        assert loaded.steps[1].status == StepStatus.FAILED
        assert loaded.steps[2].status == StepStatus.FAILED
    finally:
        driver.disconnect()


@pytest.mark.asyncio
async def test_claim_job_if_pending_prevents_cancel_race(tmp_path: Path):
    driver = _setup_sqlite_driver(tmp_path)
    try:
        conv_repo = SQLiteConversationRepository(driver)
        await conv_repo.create_conversation("conv-sched", title="Sched", model_name="qwen3.5:4b")
        sched_repo = SQLiteScheduleRepository(driver)
        now = time.time()
        job = ScheduledJob(
            job_id="job-race-1",
            conversation_id="conv-sched",
            title="Check telemetry",
            goal_text="Check telemetry",
            model_name="qwen3.5:4b",
            run_at=now - 10,
            status=ScheduledJobStatus.PENDING,
            pre_approved=True,
            steps=[],
            created_at=now - 20,
            updated_at=now - 20,
        )
        await sched_repo.save_job(job)

        # Simulate cancel winning before worker claims
        await sched_repo.update_job_status("job-race-1", ScheduledJobStatus.CANCELLED)
        claimed_cancelled = await sched_repo.claim_job_if_pending("job-race-1")
        assert claimed_cancelled is False

        # Fresh pending job can be claimed atomically only once
        job2 = job.model_copy(update={"job_id": "job-race-2"})
        await sched_repo.save_job(job2)
        assert await sched_repo.claim_job_if_pending("job-race-2") is True
        assert await sched_repo.claim_job_if_pending("job-race-2") is False
    finally:
        driver.disconnect()


@pytest.mark.asyncio
async def test_approval_gate_timeout_prevents_late_resolve():
    gate = ApprovalGate()
    req = ConfirmationRequest(
        request_id="req-timeout-1",
        task_id="task-1",
        step_id="step-1",
        action_summary="Run command",
        command_details={"tool": "os", "action": "run_command"},
        risk_level=RiskLevel.CRITICAL,
    )
    gate.register_request(req)
    resp = await gate.wait_for_approval("req-timeout-1", timeout=0.02)
    assert resp.approved is False
    assert "timed out" in (resp.rejection_reason or "").lower()
    assert gate.resolve(ConfirmationResponse(request_id="req-timeout-1", approved=True)) is False


@pytest.mark.asyncio
async def test_cancelled_task_aborts_active_step_and_skips_llm_synthesis(tmp_path: Path):
    driver = _setup_sqlite_driver(tmp_path)
    try:
        task_repo = SQLiteTaskRepository(driver)
        orchestrator = CognitiveOrchestrator(task_repo=task_repo)

        step_started = asyncio.Event()

        async def slow_dispatch(_action):
            step_started.set()
            await asyncio.sleep(5.0)
            return SimpleNamespace(success=True, output="too late", error=None)

        task = Task(
            task_id="task-cancel-1",
            conversation_id="conv-1",
            user_goal="Slow task",
            model_name="qwen3.5:4b",
            steps=[
                TaskStep(
                    step_id="step-1",
                    task_id="task-cancel-1",
                    order=1,
                    description="Slow step",
                    action=StepAction(tool_name="os", action="get_telemetry"),
                    risk_level=RiskLevel.SAFE,
                )
            ],
        )
        fake_outcome = PlanOutcome(task=task)
        planner = MagicMock()
        planner.plan_goal = AsyncMock(return_value=fake_outcome)

        synthesizer = MagicMock()
        synthesizer.try_fast_path_summary = MagicMock(return_value=None)
        synthesizer.format_fallback_summary = MagicMock(return_value="Task cancelled.")
        synthesizer.synthesize_task = AsyncMock(return_value="SHOULD NOT RUN")

        async def _should_not_stream(*_args, **_kwargs):
            raise AssertionError("stream_synthesize_task must not run for cancelled tasks")
            yield ""  # pragma: no cover

        synthesizer.stream_synthesize_task = _should_not_stream

        llm = MagicMock()
        llm.resolve_chat_model = AsyncMock(return_value="qwen3.5:4b")

        runner = TaskRunner(
            orchestrator=orchestrator,
            task_repo=task_repo,
            llm_client=llm,
            planner=planner,
            synthesizer=synthesizer,
        )

        # Patch orchestrator driver execution cleanly via _execution_driver
        driver_mock = MagicMock()
        driver_mock.execute_action = slow_dispatch
        driver_mock.get_action_risk = MagicMock(return_value=RiskLevel.SAFE)
        orchestrator._execution_driver = driver_mock

        async def cancel_after_start():
            await step_started.wait()
            await orchestrator.cancel_task("task-cancel-1")

        cancel_bg = asyncio.create_task(cancel_after_start())
        events = []
        try:
            async for ev in runner.run_goal("Slow task", "conv-1", model_name="qwen3.5:4b"):
                events.append(ev)
            await asyncio.wait_for(cancel_bg, timeout=3.0)
        finally:
            if not cancel_bg.done():
                cancel_bg.cancel()
                await asyncio.gather(cancel_bg, return_exceptions=True)

        synthesizer.synthesize_task.assert_not_called()
        loaded = await task_repo.get_task("task-cancel-1")
        assert loaded is not None
        assert loaded.status == TaskStatus.CANCELLED
        assert any(
            ev.event_type == "TASK_STATUS_CHANGED" and ev.payload.get("status") == "CANCELLED"
            for ev in events
        )
    finally:
        driver.disconnect()


@pytest.mark.asyncio
async def test_sync_vault_skips_extract_document_on_unchanged_sha256(tmp_path: Path):
    driver = _setup_sqlite_driver(tmp_path)
    try:
        vault_dir = tmp_path / "study_docs"
        vault_dir.mkdir()
        note_path = vault_dir / "notes.txt"
        note_path.write_text("Distributed systems and event buses cleanly explained.", encoding="utf-8")

        vault_repo = SQLiteVaultRepository(driver)
        vec_repo = SQLiteVectorRepository(driver)
        embedder = MagicMock()
        embedder.get_embeddings_batch = AsyncMock(return_value=[[0.1, 0.2, 0.3]])

        svc = StudyVaultService(
            vault_repo=vault_repo,
            vector_repo=vec_repo,
            embedder=embedder,
        )
        with patch("eunice.core.documents.service.validate_study_vault_root", return_value=vault_dir):
            reg = await svc.register_vault(str(vault_dir), name="Study")
            vault_id = reg["vault_id"]
            sync1 = await svc.sync_vault(vault_id)
            assert sync1["indexed_files"] == 1

            with patch("eunice.core.documents.service.extract_document") as spy_extract:
                res2 = await svc.sync_vault(vault_id)
                assert res2["skipped_unchanged"] == 1
                assert res2["indexed_files"] == 0
                assert spy_extract.call_count == 0
    finally:
        driver.disconnect()


@pytest.mark.asyncio
async def test_chat_context_reads_run_concurrently():
    async def slow_memory(*_args, **_kwargs):
        await asyncio.sleep(0.06)
        return "Remember user likes clean code."

    async def slow_history(*_args, **_kwargs):
        await asyncio.sleep(0.06)
        return [Message(conversation_id="c1", role="user", content="Hi")]

    memory = MagicMock()
    memory.build_memory_context = slow_memory
    memory.short_term = MagicMock()
    memory.short_term.get_recent_messages = slow_history

    soul = MagicMock()
    soul.build_chat_prompt = MagicMock(return_value="You are EUNICE.")

    svc = ChatService(
        memory_service=memory,
        conv_repo=MagicMock(),
        ollama_client=MagicMock(),
        task_service=MagicMock(),
        soul_svc=soul,
    )

    t0 = time.monotonic()
    msgs = await svc._build_ollama_messages("c1", "Hi")
    elapsed = time.monotonic() - t0

    assert len(msgs) >= 2
    assert elapsed < 0.10, f"Expected concurrent asyncio.gather (<0.10s), took {elapsed:.3f}s"
