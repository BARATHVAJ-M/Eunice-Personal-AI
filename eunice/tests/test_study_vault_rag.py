"""Comprehensive tests for Permission-Gated Study Vault & Two-Tier Local Document RAG."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
import pytest

from eunice.core.context.token_budget import TokenBudgetManager
from eunice.core.documents import StudyVaultService, extract_document, wrap_untrusted_study_context
from eunice.core.memory import MemoryCategory, MemoryPolicyConfig, UnifiedMemoryService
from eunice.core.memory.domain.ports import IEmbeddingProvider
from eunice.core.orchestrator import CognitiveOrchestrator
from eunice.core.planning.goal_planner import GoalPlanner
from eunice.core.safety.policy_engine import PolicyEngine
from eunice.core.safety.risk_evaluator import RiskEvaluator
from eunice.core.schemas.contracts import (
    ConfirmationResponse,
    RiskLevel,
    StepAction,
    Task,
    TaskApprovalLease,
    TaskStatus,
    TaskStep,
)
from eunice.core.schemas.events import EventType
from eunice.core.tasks.synthesizer import TaskResponseSynthesizer
from eunice.driver import DriverContainer
from eunice.execution import ExecutionDriver
from eunice.execution.core import ConnectorRegistry, load_default_connectors
from eunice.execution.modules.os import OSConnector
from eunice.execution.modules.os.path_guard import (
    PathSecurityError,
    validate_study_vault_root,
    validate_vault_child,
)
from eunice.foundation.config import Settings
from eunice.models import OllamaClient, PromptBuilder, RouteIntent, TrafficCopRouter
from eunice.storage.factory import DatabaseFactory

EUNICE_DIR = Path(__file__).resolve().parents[1]


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _write_searchable_pdf(dest: Path, pages_text: list[str]) -> None:
    """Writes a minimal valid multi-page PDF 1.4 with extractable Helvetica text."""
    objects: list[bytes] = []
    # 1: Catalog, 2: Pages, 3: Font
    page_ids = []
    next_id = 4
    page_specs = []
    for txt in pages_text:
        page_id = next_id
        content_id = next_id + 1
        next_id += 2
        page_ids.append(page_id)
        stream = f"BT\n/F1 12 Tf\n72 720 Td\n({_pdf_escape(txt)}) Tj\nET\n".encode("latin-1", "replace")
        page_specs.append((page_id, content_id, stream))

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>\nendobj\n".encode("ascii"))
    objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")

    for pid, cid, stream in page_specs:
        objects.append(
            f"{pid} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {cid} 0 R >>\nendobj\n".encode("ascii")
        )
        objects.append(
            f"{cid} 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"\nendstream\nendobj\n"
        )

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    dest.write_bytes(bytes(out))


class _DeterministicEmbedder(IEmbeddingProvider):
    """Keyword-topic deterministic unit embedder for offline RAG tests without Ollama."""

    _TOPICS = (
        ("banker", "deadlock", "allocation", "safe", "sequence"),
        ("paging", "virtual", "memory", "tlb", "frame"),
        ("scheduler", "round", "robin", "cpu", "quantum"),
        ("semaphore", "mutex", "critical", "section", "lock"),
    )

    async def get_embedding(self, text: str) -> list[float]:
        lower = (text or "").lower()
        vec = [0.05] * len(self._TOPICS)
        for idx, words in enumerate(self._TOPICS):
            score = sum(1.0 for w in words if w in lower)
            vec[idx] += score
        return vec


def _make_memory_and_vault(db_factory: DatabaseFactory, llm_client=None):
    embedder = _DeterministicEmbedder()
    policy = MemoryPolicyConfig()
    memory = UnifiedMemoryService(
        short_term_store=db_factory.get_conversation_repository(),
        long_term_store=db_factory.get_vector_repository(),
        embedder=embedder,
        policy=policy,
    )
    vault_svc = StudyVaultService(
        vault_repo=db_factory.get_vault_repository(),
        vector_repo=db_factory.get_vector_repository(),
        embedder=embedder,
        llm_client=llm_client,
        audit_repo=db_factory.get_audit_repository(),
        max_files_per_vault=25,
    )
    return memory, vault_svc


# ---------------------------------------------------------------------------
# 1. Security & Permission Gates
# ---------------------------------------------------------------------------

def test_study_vault_path_guard_blocks_sensitive_directories(tmp_path):
    blocked_targets = [
        r"C:\\",
        r"D:\\",
        str(Path.home()),
        r"C:\Windows",
        str(EUNICE_DIR),
        str(EUNICE_DIR / "storage"),
    ]
    for raw in blocked_targets:
        with pytest.raises(PathSecurityError):
            validate_study_vault_root(raw)

    ssh_dir = tmp_path / ".ssh"
    ssh_dir.mkdir()
    with pytest.raises(PathSecurityError):
        validate_study_vault_root(str(ssh_dir))

    # Symlink / relative escape protection inside approved vault
    vault_dir = tmp_path / "study_ok"
    vault_dir.mkdir()
    outside_secret = tmp_path / "outside_secret.txt"
    outside_secret.write_text("SECRET_KEY=123", encoding="utf-8")

    with pytest.raises(PathSecurityError):
        validate_vault_child(vault_dir, outside_secret)

    # Normal child inside vault succeeds
    inside_pdf = vault_dir / "notes.pdf"
    inside_pdf.write_text("ok", encoding="utf-8")
    assert validate_vault_child(vault_dir, inside_pdf) == inside_pdf.resolve()


@pytest.mark.asyncio
async def test_index_study_folder_always_requires_human_permission_even_with_lease(tmp_path):
    study_dir = tmp_path / "os_notes"
    study_dir.mkdir()
    _write_searchable_pdf(study_dir / "unit1.pdf", ["Deadlock avoidance uses Banker algorithm."])

    db_factory = DatabaseFactory("sqlite:///:memory:", auto_init=True)
    _, vault_svc = _make_memory_and_vault(db_factory)
    os_conn = OSConnector(vault_service=vault_svc)
    reg = ConnectorRegistry()
    reg.register(os_conn)
    driver = ExecutionDriver(reg)

    # Risk is CRITICAL even if strict_mode=False or an ELEVATED lease exists
    action = StepAction(tool_name="os", action="index_study_folder", parameters={"path": str(study_dir)})
    assert driver.get_action_risk(action) == RiskLevel.CRITICAL
    assert RiskEvaluator.evaluate(action) == RiskLevel.CRITICAL

    policy = PolicyEngine(strict_mode=False)
    policy.grant_lease(TaskApprovalLease(task_id="t-1", allowed_tools=["os"], expires_at=9999999999.0))
    orch = CognitiveOrchestrator(
        execution_driver=driver,
        policy_engine=policy,
        task_repo=db_factory.get_task_repository(),
        audit_repo=db_factory.get_audit_repository(),
    )

    task = Task(
        task_id="t-1",
        conversation_id="c-1",
        user_goal="Index study folder",
        model_name="qwen3.5:4b",
        steps=[
            TaskStep(
                step_id="s-1",
                task_id="t-1",
                order=1,
                description="Approve & index study folder",
                action=action,
                risk_level=RiskLevel.CRITICAL,
            )
        ],
    )
    await db_factory.get_task_repository().save_task(task)

    seen_events = []
    async for ev in orch.execute_task_loop(task):
        seen_events.append(ev.event_type)
        if ev.event_type == EventType.APPROVAL_REQUIRED:
            # User denies folder access
            orch.approval_gate.resolve(
                ConfirmationResponse(request_id=ev.payload["request_id"], approved=False, rejection_reason="No access")
            )

    assert EventType.APPROVAL_REQUIRED in seen_events
    assert task.status == TaskStatus.FAILED
    assert await vault_svc.list_vaults() == []

    # Querying an unapproved folder must fail with PermissionError
    q_res = await os_conn.execute(
        "query_study_vault",
        {"vault_or_path": str(study_dir), "query": "Banker algorithm"},
    )
    assert q_res.success is False
    assert "not an approved study vault" in (q_res.error or "").lower()
    db_factory.disconnect_all()


# ---------------------------------------------------------------------------
# 2. Multi-PDF Extraction, Scanned Detection, Incremental Sync & Isolation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_5_pdf_incremental_sync_scanned_warning_and_two_tier_rag(tmp_path):
    notes_dir = tmp_path / "sem7_os"
    notes_dir.mkdir()

    _write_searchable_pdf(
        notes_dir / "01_Deadlocks.pdf",
        [
            "Unit 1: Deadlock characterization includes mutual exclusion and circular wait.",
            "Banker's Algorithm checks safe sequence before granting resource allocation requests.",
        ],
    )
    _write_searchable_pdf(
        notes_dir / "02_Memory_Paging.pdf",
        [
            "Unit 2: Virtual memory uses paging and Translation Lookaside Buffer (TLB) caching.",
            "Page frames map virtual pages to physical RAM frames without external fragmentation.",
        ],
    )
    _write_searchable_pdf(
        notes_dir / "03_CPU_Scheduling.pdf",
        [
            "Unit 3: CPU scheduling compares FCFS, SJF, and Round Robin time quantum.",
        ],
    )
    _write_searchable_pdf(
        notes_dir / "04_Synchronization.pdf",
        [
            "Unit 4: Mutex locks and counting semaphores protect critical section race conditions.",
        ],
    )
    # 5th PDF has a page with empty/no selectable text (simulates scanned image PDF)
    _write_searchable_pdf(notes_dir / "05_Scanned_Handout.pdf", [""])

    db_factory = DatabaseFactory("sqlite:///:memory:", auto_init=True)
    memory, vault_svc = _make_memory_and_vault(db_factory, llm_client=None)

    # Save a personal fact alongside the study vault to test isolation
    await memory.long_term.save_memory("User favorite exam drink is black coffee.", MemoryCategory.FACT)

    preview = await vault_svc.preview_folder(str(notes_dir))
    assert preview["eligible_count"] == 5

    vault = await vault_svc.register_vault(str(notes_dir), name="OS Sem7")
    sync1 = await vault_svc.sync_vault(vault["vault_id"], generate_summaries=False)
    assert sync1["total_discovered"] == 5
    assert sync1["indexed_files"] == 5
    assert sync1["chunks_written"] >= 5

    statuses = {f["relative_path"]: f for f in sync1["files"]}
    assert statuses["01_Deadlocks.pdf"]["status"] == "indexed"
    assert statuses["01_Deadlocks.pdf"]["page_count"] == 2
    assert statuses["05_Scanned_Handout.pdf"]["status"] == "scanned_warning"
    assert "scanned" in (statuses["05_Scanned_Handout.pdf"]["warning"] or "").lower()

    # Personal memory recall MUST NOT be polluted by study chunks
    personal_hits = await memory.long_term.recall_relevant("Banker algorithm TLB paging")
    assert all(h.category in (MemoryCategory.FACT, MemoryCategory.SKILL, MemoryCategory.SAVED_CHAT) for h in personal_hits)
    personal_list = await memory.long_term.list_memories()
    assert len(personal_list) == 1
    assert "coffee" in personal_list[0].content

    # Re-sync with no file changes -> 5 skipped_unchanged, 0 re-indexed
    sync2 = await vault_svc.sync_vault(vault["vault_id"], generate_summaries=False)
    assert sync2["skipped_unchanged"] == 5
    assert sync2["indexed_files"] == 0

    # Tier-2 pinpoint Q&A retrieval returns filename + exact page citation + passive framing
    qa = await vault_svc.query_vault(vault["vault_id"], "Explain Banker's Algorithm safe sequence", mode="qa", limit=3)
    assert qa["mode"] == "qa"
    assert qa["matches"]
    top = qa["matches"][0]
    assert top["filename"] == "01_Deadlocks.pdf"
    assert top["page_num"] == 2
    assert "Banker" in top["excerpt"]
    assert "<study_document" in qa["context_block"]
    assert qa["warnings"]  # includes scanned PDF warning

    # Tier-1 summary retrieval covers all 4 readable PDFs and flags scanned 5th PDF
    summary_res = await vault_svc.query_vault(vault["vault_id"], "Summarize all 5 PDFs for exam", mode="summary")
    assert summary_res["mode"] == "summary"
    assert len(summary_res["matches"]) == 4
    assert summary_res["warnings"]

    # Modify 1 PDF & delete 1 PDF -> incremental update + orphan purge
    _write_searchable_pdf(
        notes_dir / "04_Synchronization.pdf",
        ["Unit 4 Updated: Monitors and condition variables prevent busy waiting."],
    )
    (notes_dir / "03_CPU_Scheduling.pdf").unlink()
    sync3 = await vault_svc.sync_vault(vault["vault_id"])
    assert sync3["deleted_files"] == 1
    assert sync3["indexed_files"] == 1
    assert sync3["skipped_unchanged"] == 3

    # Removing vault deletes all study vectors cleanly while preserving personal memories
    assert await vault_svc.remove_vault(vault["vault_id"]) is True
    assert await vault_svc.list_vaults() == []
    assert len(await memory.long_term.list_memories()) == 1
    db_factory.disconnect_all()


# ---------------------------------------------------------------------------
# 3. Router, Synthesizer Preservation & API Endpoints
# ---------------------------------------------------------------------------

def test_router_recognizes_study_and_pdf_goals():
    for goal in (
        "Read the 5 PDFs in D:\\Study\\OS and summarize them",
        "Quiz me from my study notes",
        "Index folder D:\\College\\Syllabus",
    ):
        assert TrafficCopRouter.decide_route(goal).intent == RouteIntent.CHAT
        assert TrafficCopRouter.decide_route(f"task: {goal}").intent == RouteIntent.TASK


def test_synthesizer_preserves_study_excerpts_beyond_280_chars():
    long_excerpt = "Banker algorithm " + ("A" * 500) + " end_marker"
    step = TaskStep(
        task_id="t-1",
        order=1,
        description="Query study vault",
        action=StepAction(tool_name="os", action="query_study_vault", parameters={"vault_or_path": "v1", "query": "banker"}),
        output={"matches": [{"filename": "01.pdf", "page_num": 2, "excerpt": long_excerpt}]},
    )
    digest = TaskResponseSynthesizer._build_digest("Explain", "COMPLETED", [step], max_chars=4500)
    assert "end_marker" in digest


def test_api_vaults_lifecycle_and_403_protection(monkeypatch, tmp_path):
    from eunice.execution.core.registry import connector_registry
    from eunice.foundation.api.server import app
    from eunice.foundation.bootstrap.runtime import app_runtime
    from eunice.foundation.config import settings as global_settings
    from eunice.storage import db_factory

    study_dir = tmp_path / "exam_pdfs"
    study_dir.mkdir()
    _write_searchable_pdf(study_dir / "ch1.pdf", ["Chapter 1 Operating Systems process states."])

    saved_connectors = dict(connector_registry._connectors)
    saved_aliases = dict(connector_registry._aliases)
    saved_pending_url = db_factory._pending_url

    connector_registry._connectors.clear()
    connector_registry._aliases.clear()

    db_file = tmp_path / "api_vaults.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    db_factory.disconnect_all()
    db_factory._pending_url = db_url

    cfg = Settings()
    cfg.database.url = db_url
    cfg.scheduler.enabled = False
    monkeypatch.setattr(global_settings.database, "url", db_url)
    monkeypatch.setattr(global_settings.scheduler, "enabled", False)

    try:
        with (
            patch("eunice.foundation.bootstrap.lifecycle.settings", cfg),
            patch("eunice.foundation.bootstrap.preflight.PreflightChecker.check_ollama", AsyncMock(return_value=True)),
            patch("eunice.models.ollama_client.OllamaClient.is_healthy", AsyncMock(return_value=False)),
        ):
            with TestClient(app) as client:
                # Blocked sensitive path -> 403
                bad_res = client.post("/api/vaults/preview", json={"path": str(EUNICE_DIR)})
                assert bad_res.status_code == 403

                # Preview eligible folder -> 200
                prev_res = client.post("/api/vaults/preview", json={"path": str(study_dir)})
                assert prev_res.status_code == 200
                assert prev_res.json()["eligible_count"] == 1

                # Approve & index (with deterministic offline embedder patched in)
                app_runtime.study_vault_service._embedder = _DeterministicEmbedder()
                add_res = client.post("/api/vaults", json={"path": str(study_dir), "name": "Exam PDFs"})
                assert add_res.status_code == 200
                vault_id = add_res.json()["vault"]["vault_id"]

                # List files & query
                files_res = client.get(f"/api/vaults/{vault_id}/files")
                assert files_res.status_code == 200
                assert files_res.json()[0]["relative_path"] == "ch1.pdf"

                q_res = client.post(f"/api/vaults/{vault_id}/query", json={"query": "process states", "mode": "qa"})
                assert q_res.status_code == 200
                assert q_res.json()["matches"][0]["filename"] == "ch1.pdf"

                # Revoke/Delete
                del_res = client.delete(f"/api/vaults/{vault_id}")
                assert del_res.status_code == 200
                assert client.get("/api/vaults").json() == []
    finally:
        db_factory.disconnect_all()
        db_factory._pending_url = saved_pending_url
        connector_registry._connectors = saved_connectors
        connector_registry._aliases = saved_aliases


# ---------------------------------------------------------------------------
# 4. Live Local Ollama (nomic-embed-text + qwen3.5:4b) Study RAG Verification
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_live_ollama_batch_embed_and_study_rag(tmp_path):
    ollama = OllamaClient()
    if not await ollama.is_healthy():
        pytest.skip("Local Ollama service is not running right now.")

    study_dir = tmp_path / "live_study"
    study_dir.mkdir()
    _write_searchable_pdf(
        study_dir / "Module1_Networks.pdf",
        ["TCP provides reliable ordered byte-stream delivery using three-way handshake SYN, SYN-ACK, ACK."],
    )
    _write_searchable_pdf(
        study_dir / "Module2_DNS.pdf",
        ["DNS translates domain names to IP addresses using recursive and authoritative resolvers over UDP port 53."],
    )

    db_factory = DatabaseFactory("sqlite:///:memory:", auto_init=True)
    embedder = db_factory.get_embedding_provider(
        ollama_url=ollama.base_url,
        model="nomic-embed-text",
        keep_alive="5m",
    )
    vault_svc = StudyVaultService(
        vault_repo=db_factory.get_vault_repository(),
        vector_repo=db_factory.get_vector_repository(),
        embedder=embedder,
        llm_client=ollama,
        audit_repo=db_factory.get_audit_repository(),
    )

    vault = await vault_svc.register_vault(str(study_dir), name="Networking")
    sync_res = await vault_svc.sync_vault(vault["vault_id"], generate_summaries=True, model_name="qwen3.5:4b")
    assert sync_res["indexed_files"] == 2
    assert sync_res["chunks_written"] == 2

    qa_res = await vault_svc.query_vault(
        vault["vault_id"],
        "How does TCP establish a connection?",
        mode="qa",
        limit=2,
    )
    assert qa_res["matches"]
    assert qa_res["matches"][0]["filename"] == "Module1_Networks.pdf"

    sum_res = await vault_svc.query_vault(
        vault["vault_id"],
        "Summarize all modules",
        mode="summary",
        model_name="qwen3.5:4b",
    )
    assert len(sum_res["matches"]) == 2
    assert all(m.get("summary") for m in sum_res["matches"])
    db_factory.disconnect_all()


# ---------------------------------------------------------------------------
# 5. R1 Regression: OSConnector ActionSpecs, Summaries & PromptBuilder Context
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_os_connector_action_specs_and_index_summaries(tmp_path):
    study_dir = tmp_path / "study_r1"
    study_dir.mkdir()
    _write_searchable_pdf(study_dir / "lec1.pdf", ["Deadlocks require mutual exclusion and circular wait."])

    db_factory = DatabaseFactory("sqlite:///:memory:", auto_init=True)
    _, vault_svc = _make_memory_and_vault(db_factory, llm_client=None)
    os_conn = OSConnector(vault_service=vault_svc)

    caps = {c["action"]: c for c in os_conn.get_capabilities()}
    assert caps["query_study_vault"]["risk_level"] == RiskLevel.SAFE
    assert caps["index_study_folder"]["risk_level"] == RiskLevel.CRITICAL

    q_desc = caps["query_study_vault"]["description"].lower()
    i_desc = caps["index_study_folder"]["description"].lower()
    assert "approved" in q_desc
    assert any(tok in q_desc for tok in ("summariz", "explain", "read", "quiz"))
    assert any(tok in i_desc for tok in ("new", "unapproved", "first time"))
    assert "already-indexed" in i_desc or "already indexed" in i_desc or "not" in i_desc

    # generate_summaries=False does not invoke summarize_vault
    with patch.object(vault_svc, "summarize_vault", wraps=vault_svc.summarize_vault) as spy_sum:
        res_no_sum = await os_conn.execute(
            "index_study_folder",
            {"path": str(study_dir), "name": "R1 Notes", "generate_summaries": False},
        )
        assert res_no_sum.success is True
        assert spy_sum.call_count == 0
        assert "summaries" not in res_no_sum.output

    # generate_summaries=True returns "summaries" list from summarize_vault
    res_with_sum = await os_conn.execute(
        "index_study_folder",
        {"path": str(study_dir), "name": "R1 Notes", "generate_summaries": True},
    )
    assert res_with_sum.success is True
    assert isinstance(res_with_sum.output.get("summaries"), list)
    assert len(res_with_sum.output["summaries"]) == 1
    assert res_with_sum.output["summaries"][0]["filename"] == "lec1.pdf"
    assert res_with_sum.output["summaries"][0]["summary"]
    db_factory.disconnect_all()


@pytest.mark.asyncio
async def test_prompt_builder_study_vault_rule_injection_and_4096_budget():
    from eunice.foundation.bootstrap.runtime import app_runtime

    reg = ConnectorRegistry()
    cfg = Settings()
    cfg.features.enable_gmail = True
    cfg.features.enable_os = True
    cfg.features.enable_desktop = True
    cfg.features.enable_web_search = True
    cfg.features.enable_browser = True
    load_default_connectors(reg, cfg)
    custom_container = DriverContainer(reg)

    vaults_payload = [
        {
            "vault_id": "vault-abc123",
            "name": "OS\nSem7\r\n" + ("X" * 90),
            "root_path": "E:\\Study Material\\" + ("NestedFolder\\" * 16),
            "approved_by_user": True,
        },
        {
            "vault_id": "vault-unapproved",
            "name": "BlockedVault",
            "root_path": "E:\\Unapproved",
            "approved_by_user": False,
        },
    ]

    with patch("eunice.models.prompt_builder.driver_container", custom_container):
        # 1. Explicit study_vaults parameter + budget check
        msgs = PromptBuilder.build_planning_messages(
            user_goal="Summarize the PDFs in my study vault",
            memory_context="Relevant fact: User prefers bullet points.",
            recent_history=[
                {"role": "user", "content": "Hi Eunice"},
                {"role": "assistant", "content": "Hello!"},
            ],
            study_vaults=vaults_payload,
        )
        assert len(msgs) == 2
        sys_msg = msgs[0]["content"]
        assert "os.query_study_vault" in sys_msg
        assert "os.index_study_folder" in sys_msg
        assert "vault-abc123" in sys_msg
        assert "OS Sem7" in sys_msg
        assert "BlockedVault" not in sys_msg
        assert "vault-unapproved" not in sys_msg

        total_tokens = sum(TokenBudgetManager.estimate_tokens(m["content"]) for m in msgs)
        assert total_tokens <= int(4096 * 0.75)

        # 2. Empty/unapproved study_vaults omits active vaults section cleanly
        msgs_empty = PromptBuilder.build_planning_messages(
            user_goal="Check CPU telemetry",
            study_vaults=[{"vault_id": "v-no", "name": "Unapproved", "root_path": "E:\\No", "approved_by_user": False}],
        )
        assert "Active Approved Study Vaults" not in msgs_empty[0]["content"]

        # 3. Async context fallback loading from app_runtime.study_vault_service
        saved_svc = app_runtime.study_vault_service
        try:
            app_runtime.study_vault_service = SimpleNamespace(
                list_vaults=AsyncMock(
                    return_value=[
                        {
                            "vault_id": "vault-live01",
                            "name": "Exam Prep",
                            "root_path": "D:\\College\\ExamPrep",
                            "approved_by_user": True,
                        }
                    ]
                )
            )
            msgs_async = PromptBuilder.build_planning_messages(user_goal="Explain deadlocks from my study vault")
            assert "vault-live01" in msgs_async[0]["content"]
            assert "Exam Prep" in msgs_async[0]["content"]
        finally:
            app_runtime.study_vault_service = saved_svc


# ---------------------------------------------------------------------------
# 6. R2 Regression: Vault Lookup Hardening, Filename Filter & Short Docs
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_vault_quotes_windows_casing_id_and_name(tmp_path):
    notes_dir = tmp_path / "Study Material"
    notes_dir.mkdir()
    _write_searchable_pdf(notes_dir / "intro.pdf", ["Operating systems intro text."])

    db_factory = DatabaseFactory("sqlite:///:memory:", auto_init=True)
    _, vault_svc = _make_memory_and_vault(db_factory)
    vault = await vault_svc.register_vault(str(notes_dir), name="My Study Material")
    vault_id = vault["vault_id"]
    resolved_str = str(notes_dir.resolve())

    # Empty / whitespace / quote-only inputs return None
    for empty_val in ("", "   ", '""', "''", "  \"'  "):
        assert await vault_svc.get_vault(empty_val) is None

    # Exact vault_id and trimmed/case-variant vault_id
    assert (await vault_svc.get_vault(vault_id))["vault_id"] == vault_id
    assert (await vault_svc.get_vault(f'  "{vault_id.upper()}"  '))["vault_id"] == vault_id

    # Surrounding double and single quotes on path
    assert (await vault_svc.get_vault(f'"{resolved_str}"'))["vault_id"] == vault_id
    assert (await vault_svc.get_vault(f"'{resolved_str}'"))["vault_id"] == vault_id

    # Windows normcase variant (e.g. lowercased drive letter & swapped folder casing)
    normcase_variant = os.path.normcase(resolved_str)
    swapped_variant = resolved_str[0].swapcase() + resolved_str[1:].swapcase()
    for variant in (normcase_variant, swapped_variant, f'"{swapped_variant}"'):
        got = await vault_svc.get_vault(variant)
        assert got is not None, f"get_vault failed for path casing variant: {variant!r}"
        assert got["vault_id"] == vault_id

    # Vault name (case-insensitive, quoted)
    assert (await vault_svc.get_vault("my study material"))["vault_id"] == vault_id
    assert (await vault_svc.get_vault("'MY STUDY MATERIAL'"))["vault_id"] == vault_id
    db_factory.disconnect_all()


@pytest.mark.asyncio
async def test_query_vault_contract_filename_filtering_and_short_doc_fallback(tmp_path):
    notes_dir = tmp_path / "vault_main"
    notes_dir.mkdir()

    short_report_text = (
        "BARATHVAJ M report on Distributed Consensus and Raft leader election. "
        + ("Raft maintains strong leader invariants across heartbeats and term elections. " * 15)
        + "SHORT_DOC_TAIL_MARKER."
    )
    assert len(short_report_text) > 1050  # >900 chars so old truncation would cut TAIL_MARKER, yet <= 3 chunks

    _write_searchable_pdf(notes_dir / "BARATHVAJ M report.pdf", [short_report_text])
    _write_searchable_pdf(
        notes_dir / "01_Deadlocks.pdf",
        ["Deadlock requires mutual exclusion, hold and wait, no preemption, circular wait."],
    )
    _write_searchable_pdf(
        notes_dir / "02_Paging.pdf",
        ["Virtual memory paging maps virtual addresses using page tables and TLB entries."],
    )
    _write_searchable_pdf(
        notes_dir / "03_Scheduling.pdf",
        ["Round robin scheduling allocates fixed CPU time quanta to ready processes."],
    )
    _write_searchable_pdf(
        notes_dir / "04_Semaphores.pdf",
        ["Counting semaphores coordinate producer consumer buffer slots cleanly."],
    )

    # Create a second unrelated vault with >110 chunks to verify deterministic doc_id backfill
    other_dir = tmp_path / "vault_noise"
    other_dir.mkdir()
    noise_pages = [f"Noise page {i}: Banker deadlock allocation safe sequence." for i in range(1, 115)]
    _write_searchable_pdf(other_dir / "BigNoise.pdf", noise_pages)

    db_factory = DatabaseFactory("sqlite:///:memory:", auto_init=True)
    _, vault_svc = _make_memory_and_vault(db_factory, llm_client=None)

    # Empty vault contract check
    empty_dir = tmp_path / "vault_empty"
    empty_dir.mkdir()
    empty_vault = await vault_svc.register_vault(str(empty_dir), name="Empty Vault")
    empty_res = await vault_svc.query_vault(empty_vault["vault_id"], "Anything")
    assert empty_res["vault_name"] == "Empty Vault"
    assert empty_res["document_count"] == 0
    assert empty_res["summaries"] == []
    assert empty_res["matches"] == []
    assert "mode" in empty_res

    # Sync noise vault then main vault
    noise_vault = await vault_svc.register_vault(str(other_dir), name="Noise")
    await vault_svc.sync_vault(noise_vault["vault_id"], generate_summaries=False)

    vault = await vault_svc.register_vault(str(notes_dir), name="Main Study")
    sync_res = await vault_svc.sync_vault(vault["vault_id"], generate_summaries=False)
    assert sync_res["indexed_files"] == 5

    # 1. Filename-specific filtering in summary mode + short doc (<=3 chunks) uncached full-text fallback
    sum_single = await vault_svc.query_vault(
        vault["vault_id"],
        "Summarize BARATHVAJ M report.pdf",
        mode="summary",
    )
    assert sum_single["vault_name"] == "Main Study"
    assert sum_single["mode"] == "summary"
    assert sum_single["document_count"] == 5
    assert len(sum_single["summaries"]) == 1
    assert sum_single["summaries"][0]["filename"] == "BARATHVAJ M report.pdf"
    assert "SHORT_DOC_TAIL_MARKER" in sum_single["summaries"][0]["summary"]
    assert len(sum_single["matches"]) == 1
    assert sum_single["matches"][0]["filename"] == "BARATHVAJ M report.pdf"
    assert "SHORT_DOC_TAIL_MARKER" in (
        sum_single["matches"][0].get("excerpt") or sum_single["matches"][0].get("summary") or ""
    )

    # 2. Filename-specific filtering in auto->qa mode ("explain BARATHVAJ M report.pdf")
    # Even with low keyword overlap & >110 noise vectors, deterministic backfill isolates target PDF
    qa_single = await vault_svc.query_vault(
        vault["vault_id"],
        "explain BARATHVAJ M report.pdf",
        mode="auto",
        limit=3,
    )
    assert qa_single["vault_name"] == "Main Study"
    assert qa_single["mode"] == "qa"
    assert qa_single["document_count"] == 5
    assert qa_single["summaries"] == []
    assert qa_single["matches"], "Expected deterministic backfill chunks for BARATHVAJ M report.pdf"
    assert all(m["filename"] == "BARATHVAJ M report.pdf" for m in qa_single["matches"])
    assert any("Raft" in m["excerpt"] for m in qa_single["matches"])

    # 3. Multi-file query must NOT be narrowed by filename filter
    sum_all = await vault_svc.query_vault(
        vault["vault_id"],
        "Summarize all 5 PDFs for exam",
        mode="summary",
    )
    assert sum_all["mode"] == "summary"
    assert sum_all["document_count"] == 5
    assert len(sum_all["summaries"]) == 5
    assert len(sum_all["matches"]) == 5

    # 4. OllamaClient chat_once fallback on short doc (<=3 chunks) preserves concise full text
    failing_llm = SimpleNamespace(chat_once=AsyncMock(side_effect=RuntimeError("Ollama offline")))
    vault_svc._llm = failing_llm  # type: ignore[assignment]
    files = await vault_svc.list_vault_files(vault["vault_id"])
    target_file = next(f for f in files if f["relative_path"] == "BARATHVAJ M report.pdf")
    await db_factory.get_vector_repository().delete_vector(f"study_summary:{vault['vault_id']}:{target_file['file_id']}")

    sum_fallback = await vault_svc.query_vault(
        vault["vault_id"],
        "Summarize BARATHVAJ M report.pdf",
        mode="summary",
    )
    assert len(sum_fallback["summaries"]) == 1
    assert "SHORT_DOC_TAIL_MARKER" in sum_fallback["summaries"][0]["summary"]
    db_factory.disconnect_all()


@pytest.mark.asyncio
async def test_query_vault_filename_span_and_subdirectory_collision(tmp_path):
    notes_dir = tmp_path / "vault_collisions"
    (notes_dir / "unit1").mkdir(parents=True)
    (notes_dir / "unit2").mkdir(parents=True)

    _write_searchable_pdf(notes_dir / "report.pdf", ["General system report overview and metrics."])
    _write_searchable_pdf(notes_dir / "BARATHVAJ M report.pdf", ["Raft consensus protocol by Barathvaj M."])
    _write_searchable_pdf(notes_dir / "unit1" / "notes.pdf", ["Unit 1 covers virtual memory paging and TLB."])
    _write_searchable_pdf(notes_dir / "unit2" / "notes.pdf", ["Unit 2 covers disk scheduling and I/O queues."])

    db_factory = DatabaseFactory("sqlite:///:memory:", auto_init=True)
    _, vault_svc = _make_memory_and_vault(db_factory, llm_client=None)
    vault = await vault_svc.register_vault(str(notes_dir), name="Collision Vault")
    sync_res = await vault_svc.sync_vault(vault["vault_id"], generate_summaries=False)
    assert sync_res["indexed_files"] == 4

    # Superset filename must not also match contained 'report.pdf'
    only_superset = await vault_svc.query_vault(
        vault["vault_id"],
        "Summarize BARATHVAJ M report.pdf",
        mode="summary",
    )
    assert [s["relative_path"] for s in only_superset["summaries"]] == ["BARATHVAJ M report.pdf"]

    # Independent mentions of both filenames must match both
    both_reports = await vault_svc.query_vault(
        vault["vault_id"],
        "Compare report.pdf and BARATHVAJ M report.pdf",
        mode="summary",
    )
    assert {s["relative_path"] for s in both_reports["summaries"]} == {
        "report.pdf",
        "BARATHVAJ M report.pdf",
    }

    # Subdirectory-qualified path must isolate unit1/notes.pdf from unit2/notes.pdf
    unit1_only = await vault_svc.query_vault(
        vault["vault_id"],
        "Summarize unit1/notes.pdf",
        mode="summary",
    )
    assert [s["relative_path"] for s in unit1_only["summaries"]] == ["unit1/notes.pdf"]

    unit1_qa = await vault_svc.query_vault(
        vault["vault_id"],
        "Explain unit1/notes.pdf",
        mode="auto",
        limit=3,
    )
    assert unit1_qa["mode"] == "qa"
    assert unit1_qa["matches"]
    assert {m["relative_path"] for m in unit1_qa["matches"]} == {"unit1/notes.pdf"}
    db_factory.disconnect_all()


@pytest.mark.asyncio
async def test_query_vault_qa_mode_no_cross_vault_vector_starvation(tmp_path):
    decoy_dir = tmp_path / "vault_decoy"
    target_dir = tmp_path / "vault_target"
    decoy_dir.mkdir()
    target_dir.mkdir()

    decoy_pages = [
        f"Decoy page {i}: Raft algorithm state machine replication and log entries."
        for i in range(1, 46)
    ]
    _write_searchable_pdf(decoy_dir / "decoy_raft.pdf", decoy_pages)
    _write_searchable_pdf(
        target_dir / "target_raft.pdf",
        ["Target document: Raft consensus achieves safety via majority quorum."],
    )

    db_factory = DatabaseFactory("sqlite:///:memory:", auto_init=True)
    _, vault_svc = _make_memory_and_vault(db_factory, llm_client=None)

    decoy_vault = await vault_svc.register_vault(str(decoy_dir), name="Decoy")
    decoy_sync = await vault_svc.sync_vault(decoy_vault["vault_id"], generate_summaries=False)
    assert decoy_sync["chunks_written"] >= 40

    target_vault = await vault_svc.register_vault(str(target_dir), name="Target")
    target_sync = await vault_svc.sync_vault(target_vault["vault_id"], generate_summaries=False)
    assert target_sync["chunks_written"] == 1

    # Query without filename in qa mode: decoy chunks must NOT starve target vault
    qa_res = await vault_svc.query_vault(
        target_vault["vault_id"],
        "Explain Raft algorithm",
        mode="qa",
        limit=3,
    )
    assert qa_res["mode"] == "qa"
    assert len(qa_res["matches"]) == 1
    assert qa_res["matches"][0]["filename"] == "target_raft.pdf"
    assert "Raft consensus" in qa_res["matches"][0]["excerpt"]
    db_factory.disconnect_all()


# ---------------------------------------------------------------------------
# 7. R3 Regression: UI Step Output Formatting & buildTaskSignature (Node.js)
# ---------------------------------------------------------------------------

def test_ui_step_output_formatting_and_task_signature_node():
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("Node.js binary is not available on PATH.")

    formatter_ts = (EUNICE_DIR / "frontend" / "src" / "utils" / "formatStepOutput.ts").as_posix()
    ts_pkg = (EUNICE_DIR / "frontend" / "node_modules" / "typescript").as_posix()
    task_panel_tsx = (EUNICE_DIR / "frontend" / "src" / "components" / "TaskPanel.tsx").read_text(encoding="utf-8")
    tasks_page_tsx = (EUNICE_DIR / "frontend" / "src" / "components" / "TasksPage.tsx").read_text(encoding="utf-8")
    assert "formatStepOutput" in task_panel_tsx
    assert "formatStepOutput" in tasks_page_tsx

    script = f"""
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const ts = require({json.dumps(ts_pkg)});

const tsSource = fs.readFileSync({json.dumps(formatter_ts)}, 'utf8');
const compiled = ts.transpileModule(tsSource, {{
  compilerOptions: {{ module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 }}
}});
const mod = {{ exports: {{}} }};
vm.runInNewContext(compiled.outputText, {{ module: mod, exports: mod.exports, console }});
const formatStepOutput = mod.exports.formatStepOutput;
assert.strictEqual(typeof formatStepOutput, 'function', 'formatStepOutput missing');

const queryOut = {{
  vault_id: 'v1',
  vault_name: 'OS Notes',
  mode: 'summary',
  document_count: 2,
  summaries: [
    {{ filename: '01_Deadlocks.pdf', page_count: 3, summary: 'Banker algorithm avoids deadlock.' }},
    {{ filename: 'BARATHVAJ M report.pdf', page_count: 1, summary: 'Raft consensus overview.' }}
  ],
  matches: [
    {{ filename: '01_Deadlocks.pdf', page_num: 2, summary: 'Banker algorithm avoids deadlock.' }}
  ],
  context_block: '<study_document>ignored noisy block</study_document>'
}};
const indexOut = {{
  vault_id: 'v1',
  name: 'OS Notes',
  indexed_files: 2,
  chunks_written: 10,
  summaries: [{{ filename: '01_Deadlocks.pdf', summary: 'Indexed summary.' }}]
}};
const telemetryOut = {{
  cpu_percent: 24.5,
  memory: {{ used_gb: 8.2, total_gb: 16.0, percent: 51 }},
  battery: {{ percent: 90, plugged: true }},
  tags: [{{ name: 'fast' }}, {{ name: 'local' }}]
}};

assert.strictEqual(formatStepOutput(null), '');
assert.strictEqual(formatStepOutput(undefined), '');
assert.strictEqual(formatStepOutput('Plain text output'), 'Plain text output');
assert.strictEqual(formatStepOutput(42), '42');

for (const sample of [queryOut, indexOut, telemetryOut, [{{ a: {{ b: 1 }} }}, {{ c: [1, {{ d: 2 }}] }}]]) {{
  const formatted = formatStepOutput(sample);
  assert.ok(formatted.length > 0, 'Expected non-empty formatted output');
  assert.ok(!formatted.includes('[object Object]'), 'Found [object Object] in: ' + formatted);
}}
console.log('UI_JS_TESTS_OK');
"""

    proc = subprocess.run(
        [node_bin, "-e", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    assert proc.returncode == 0, f"Node UI test failed:\nSTDOUT:{proc.stdout}\nSTDERR:{proc.stderr}"
    assert "UI_JS_TESTS_OK" in proc.stdout


# ---------------------------------------------------------------------------
# 8. Live qwen3.5:4b Study Vault Planner Routing Test
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_live_ollama_study_vault_planner_routes_to_query_not_index(tmp_path):
    from eunice.foundation.bootstrap.runtime import app_runtime

    client = OllamaClient()
    if not await client.is_healthy():
        pytest.skip("Local Ollama daemon is not running right now.")

    models = await client.list_models()
    target_model = "qwen3.5:4b"
    if target_model not in models:
        pytest.skip(f"Local Ollama model '{target_model}' not installed (installed: {models})")

    study_dir = tmp_path / "Approved OS Notes"
    study_dir.mkdir()
    _write_searchable_pdf(study_dir / "BARATHVAJ M report.pdf", ["Raft consensus protocol leader election."])

    db_factory = DatabaseFactory("sqlite:///:memory:", auto_init=True)
    _, vault_svc = _make_memory_and_vault(db_factory, llm_client=None)
    vault = await vault_svc.register_vault(str(study_dir), name="Approved OS Notes")
    await vault_svc.sync_vault(vault["vault_id"], generate_summaries=False)

    saved_svc = app_runtime.study_vault_service
    app_runtime.study_vault_service = vault_svc
    try:
        planner = GoalPlanner(llm_client=client)
        outcome = await planner.plan_goal(
            goal=f"Explain BARATHVAJ M report.pdf from my approved study vault '{vault['name']}'",
            conversation_id="live-study-routing",
            model_name=target_model,
            include_history=False,
        )
        assert outcome.error_message is None, f"Planner error: {outcome.error_message}"
        assert outcome.task is not None, f"Expected executable task, got clarification: {outcome.clarification_message}"
        actions = [(s.action.tool_name, s.action.action) for s in outcome.task.steps]
        assert ("os", "query_study_vault") in actions, f"Expected os.query_study_vault in {actions}"
        assert ("os", "index_study_folder") not in actions, f"Must NOT route to os.index_study_folder: {actions}"
    finally:
        app_runtime.study_vault_service = saved_svc
        db_factory.disconnect_all()
