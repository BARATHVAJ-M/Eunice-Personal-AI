"""Regression & verification tests for the 5 EUNICE latency and streaming optimizations."""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from eunice.core.chat.service import ChatService
from eunice.core.context.token_budget import TokenBudgetManager
from eunice.core.memory import MemoryCategory, MemoryPolicyConfig, UnifiedMemoryService
from eunice.core.memory.domain.ports import IEmbeddingProvider
from eunice.core.orchestrator import CognitiveOrchestrator
from eunice.core.planning.goal_planner import GoalPlanner
from eunice.core.schemas.contracts import (
    RiskLevel,
    StepAction,
    StepStatus,
    Task,
    TaskStatus,
    TaskStep,
)
from eunice.core.schemas.events import EventType
from eunice.core.tasks.runner import TaskRunner
from eunice.core.tasks.service import TaskManagerService
from eunice.core.tasks.synthesizer import TaskResponseSynthesizer
from eunice.driver import DriverContainer
from eunice.execution.core import ConnectorRegistry, load_default_connectors
from eunice.foundation.config import Settings, settings as global_settings
from eunice.models import OllamaClient, PromptBuilder, TrafficCopRouter
from eunice.storage.factory import DatabaseFactory


def _build_registry() -> ConnectorRegistry:
    reg = ConnectorRegistry()
    cfg = Settings()
    cfg.features.enable_gmail = True
    cfg.features.enable_os = True
    cfg.features.enable_desktop = True
    cfg.features.enable_web_search = True
    cfg.features.enable_browser = True
    load_default_connectors(reg, cfg)
    return reg


# ---------------------------------------------------------------------------
# 1. Tool-Menu Pre-Filtering
# ---------------------------------------------------------------------------

def test_tool_menu_prefiltering_reduces_prompt_size():
    reg = _build_registry()
    custom_container = DriverContainer(reg)

    full_prompt = custom_container.contract_menu.get_menu_prompt()
    gmail_only = custom_container.contract_menu.get_menu_prompt(tool_names=["gmail"])
    assert "[gmail]" in gmail_only
    assert "[desktop]" not in gmail_only
    assert "[web]" not in gmail_only
    assert TokenBudgetManager.estimate_tokens(gmail_only) < TokenBudgetManager.estimate_tokens(full_prompt)

    with patch("eunice.models.prompt_builder.driver_container", custom_container):
        email_msgs = PromptBuilder.build_planning_messages(user_goal="Read my latest unread email")
        assert "[gmail]" in email_msgs[0]["content"]
        assert "[desktop]" not in email_msgs[0]["content"]
        assert "[web]" not in email_msgs[0]["content"]

        os_msgs = PromptBuilder.build_planning_messages(user_goal="Check my laptop CPU and RAM usage")
        assert "[os]" in os_msgs[0]["content"]
        assert "[gmail]" not in os_msgs[0]["content"]
        assert "[desktop]" not in os_msgs[0]["content"]

        ambiguous_msgs = PromptBuilder.build_planning_messages(user_goal="Help me finish my work")
        for mod in ("os", "gmail", "desktop", "web"):
            assert f"[{mod}]" in ambiguous_msgs[0]["content"]


# ---------------------------------------------------------------------------
# 2. Skip nomic-embed-text When vector_documents Is Empty / Study-Only
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_skip_embedder_when_no_memories_exist():
    db = DatabaseFactory("sqlite:///:memory:", auto_init=True)
    embed_calls = 0

    class _SpyEmbedder(IEmbeddingProvider):
        async def get_embedding(self, text: str) -> list[float]:
            nonlocal embed_calls
            embed_calls += 1
            return [1.0, 0.0, 0.0]

    vec_repo = db.get_vector_repository()
    memory = UnifiedMemoryService(
        short_term_store=db.get_conversation_repository(),
        long_term_store=vec_repo,
        embedder=_SpyEmbedder(),
        policy=MemoryPolicyConfig(min_relevance_score=0.2),
    )

    # Empty store -> 0 embed calls
    assert await memory.long_term.recall_relevant("hello how are you") == []
    assert embed_calls == 0

    # Study-only vectors present -> include_study=False still skips embedder!
    await vec_repo.upsert_vector(
        doc_id="study_chunk:v1:f1:0",
        text="Banker's algorithm prevents deadlock",
        embedding=[1.0, 0.0, 0.0],
        metadata={"category": MemoryCategory.STUDY_CHUNK.value},
    )
    assert await memory.long_term.recall_relevant("deadlock") == []
    assert embed_calls == 0

    # Saving a real FACT triggers embedding once on recall
    await memory.long_term.save_memory("User prefers dark theme UI", category=MemoryCategory.FACT)
    calls_before_recall = embed_calls
    recalled = await memory.long_term.recall_relevant("dark theme UI")
    assert len(recalled) == 1
    assert embed_calls == calls_before_recall + 1
    db.disconnect_all()


# ---------------------------------------------------------------------------
# 3. Fast-Path Summary Without LLM Call #2
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fast_path_summary_skips_llm_call_2_for_clean_outputs():
    llm_spy = SimpleNamespace(
        chat_once=AsyncMock(side_effect=AssertionError("LLM Call #2 should be skipped")),
        chat_stream=AsyncMock(side_effect=AssertionError("LLM stream should be skipped")),
    )
    synth = TaskResponseSynthesizer(llm_client=llm_spy)

    step = TaskStep(
        task_id="t1",
        order=1,
        description="Check system telemetry",
        action=StepAction(tool_name="os", action="get_telemetry", parameters={}),
        risk_level=RiskLevel.SAFE,
        status=StepStatus.COMPLETED,
        output={
            "cpu_percent": 14.5,
            "memory": {"used_gb": 3.8, "total_gb": 7.3, "percent": 52.0},
            "battery": {"percent": 88, "power_plugged": True},
        },
    )
    task = Task(
        task_id="t1",
        conversation_id="c1",
        user_goal="Check CPU usage",
        model_name="qwen3.5:4b",
        status=TaskStatus.COMPLETED,
        steps=[step],
    )

    summary = await synth.synthesize_task(task)
    assert "14.5%" in summary
    assert "3.8 GB / 7.3 GB" in summary
    assert "88%" in summary
    assert llm_spy.chat_once.await_count == 0


# ---------------------------------------------------------------------------
# 4. Streaming generate_json, Live Status Events & Streamed Synthesis
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_ollama_generate_json_streams_and_reports_progress():
    captured_payloads = []
    progress_updates = []

    class _FakeStreamResponse:
        status_code = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def aiter_lines(self):
            yield json.dumps({"message": {"content": '{"mode": "dag", '}})
            yield json.dumps({"message": {"content": '"steps": [{"description": "Check CPU"}]}'}})

    class _FakeAsyncClient:
        def __init__(self, timeout=None):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        def stream(self, method, url, json=None):
            captured_payloads.append(json)
            return _FakeStreamResponse()

    client = OllamaClient(base_url="http://127.0.0.1:11434")
    with patch("eunice.models.ollama_client.httpx.AsyncClient", _FakeAsyncClient):
        result = await client.generate_json(
            [{"role": "user", "content": "Goal: check cpu"}],
            model="qwen3.5:4b",
            on_progress=lambda t, s: progress_updates.append((t, s)),
        )

    assert captured_payloads[0]["stream"] is True
    assert captured_payloads[0]["think"] is False
    assert captured_payloads[0]["keep_alive"] == global_settings.models.keep_alive
    assert captured_payloads[0]["options"]["num_ctx"] == global_settings.models.planning_context_window
    assert captured_payloads[0]["options"]["num_predict"] == global_settings.models.planning_max_tokens
    assert result["mode"] == "dag"
    assert len(result["steps"]) == 1


@pytest.mark.asyncio
async def test_task_runner_and_chat_service_stream_status_and_tokens():
    db = DatabaseFactory("sqlite:///:memory:", auto_init=True)
    reg = _build_registry()
    from eunice.execution import ExecutionDriver

    driver = ExecutionDriver(reg)
    orchestrator = CognitiveOrchestrator(
        execution_driver=driver,
        task_repo=db.get_task_repository(),
        audit_repo=db.get_audit_repository(),
    )

    class _FakeStreamingLLM:
        async def resolve_chat_model(self, requested_model=None, needs_vision=False):
            return requested_model or "qwen2.5:1.5b"

        async def generate_json(self, messages, model=None, on_progress=None, **kwargs):
            if on_progress:
                res = on_progress(12, 0.5)
                if hasattr(res, "__await__"):
                    await res
            return {
                "mode": "dag",
                "steps": [
                    {
                        "description": "Search unread emails",
                        "action": {"tool_name": "gmail", "action": "list_unread", "parameters": {"limit": 1}},
                        "risk_level": "SAFE",
                        "dependencies": [],
                    }
                ],
            }

        async def chat_stream(self, messages, model=None, **kwargs):
            yield "Latest email "
            yield "is from GitHub."

    fake_llm = _FakeStreamingLLM()
    with patch.object(
        driver,
        "execute_action",
        AsyncMock(
            return_value=SimpleNamespace(
                success=True,
                output=[{"subject": "Login alert", "sender": "GitHub", "snippet": "New sign in"}],
                error=None,
            )
        ),
    ):
        task_mgr = TaskManagerService(
            orchestrator=orchestrator,
            task_repo=db.get_task_repository(),
            llm_client=fake_llm,
        )
        memory = UnifiedMemoryService(
            short_term_store=db.get_conversation_repository(),
            long_term_store=db.get_vector_repository(),
            embedder=SimpleNamespace(get_embedding=AsyncMock(return_value=[1.0])),
            policy=MemoryPolicyConfig(),
        )
        chat_svc = ChatService(
            memory_service=memory,
            conv_repo=db.get_conversation_repository(),
            ollama_client=fake_llm,
            task_service=task_mgr,
        )

        frames = []
        async for frame in chat_svc.stream_turn("conv-stream-1", "task: read my unread email"):
            frames.append(frame)

    event_types = [f.get("event_type") or f.get("type") for f in frames]
    assert EventType.STATUS_UPDATE.value in event_types
    assert EventType.TASK_CREATED.value in event_types
    token_texts = [f["content"] for f in frames if f.get("type") == "token"]
    assert "".join(token_texts) == "Latest email is from GitHub."
    db.disconnect_all()


# ---------------------------------------------------------------------------
# 5. qwen3.5:4b Pinned (No Downgrade) + Compact Planning Budgets
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_qwen35_4b_stays_pinned_and_uses_compact_planning_budget():
    client = OllamaClient()
    with patch.object(
        client,
        "list_chat_models",
        AsyncMock(return_value=["qwen3.5:4b", "qwen2.5:1.5b"]),
    ):
        # Keeps qwen3.5:4b without downgrading to smaller models
        assert await client.resolve_chat_model() == "qwen3.5:4b"
        assert TrafficCopRouter.decide_route("Explain how TCP works").selected_model == "qwen3.5:4b"
        assert TrafficCopRouter.decide_route("Read my latest email").selected_model == "qwen3.5:4b"

    assert global_settings.models.planning_context_window >= 4096
    assert global_settings.models.planning_max_tokens == 512
    assert global_settings.models.task_planning_thinking is False
    assert bool(global_settings.models.keep_alive)
