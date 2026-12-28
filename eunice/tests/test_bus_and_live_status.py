"""Focus #5 TDD tests: Live chat status/thinking SSE events and Backend->Frontend data bus alignment."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from eunice.core.chat.service import ChatService
from eunice.core.memory import MemoryPolicyConfig, UnifiedMemoryService
from eunice.models.ollama_client import OllamaClient
from eunice.storage.factory import DatabaseFactory

EUNICE_DIR = Path(__file__).resolve().parents[1]
FRONTEND_SRC = EUNICE_DIR / "frontend" / "src"


@pytest.mark.asyncio
async def test_ollama_client_chat_stream_events_separates_thinking_and_content(monkeypatch):
    lines = [
        json.dumps({"message": {"thinking": "Checking memory...", "content": ""}, "done": False}),
        json.dumps({"message": {"content": "Final answer."}, "done": False}),
        json.dumps({"message": {"content": ""}, "done": True}),
    ]

    class _FakeResp:
        status_code = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_a):
            return False

        async def aiter_lines(self):
            for ln in lines:
                yield ln

    class _FakeClient:
        def __init__(self, **_kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_a):
            return False

        def stream(self, *_a, **_kw):
            return _FakeResp()

    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)
    client = OllamaClient(base_url="http://127.0.0.1:11434")

    events = [ev async for ev in client.chat_stream_events([{"role": "user", "content": "hi"}], model="qwen3.5:4b")]
    assert {"type": "thinking", "content": "Checking memory..."} in events
    assert {"type": "content", "content": "Final answer."} in events


@pytest.mark.asyncio
async def test_chat_turn_emits_live_status_updates_before_tokens():
    db = DatabaseFactory("sqlite:///:memory:", auto_init=True)
    try:
        class _FakeLLM:
            async def resolve_chat_model(self, requested_model=None):
                return requested_model or "qwen3.5:4b"

            async def chat_stream_events(self, messages, model=None, **kwargs):
                yield {"type": "thinking", "content": "Analyzing question..."}
                yield {"type": "content", "content": "Here is the reply."}

        memory = UnifiedMemoryService(
            short_term_store=db.get_conversation_repository(),
            long_term_store=db.get_vector_repository(),
            embedder=SimpleNamespace(get_embedding=AsyncMock(return_value=[1.0])),
            policy=MemoryPolicyConfig(),
        )
        chat_svc = ChatService(
            memory_service=memory,
            conv_repo=db.get_conversation_repository(),
            ollama_client=_FakeLLM(),
            task_service=None,
        )

        frames = [
            frame
            async for frame in chat_svc.stream_turn(
                conversation_id="conv-status-1",
                user_text="Explain virtual memory",
            )
        ]

        status_stages = [
            f["payload"]["stage"]
            for f in frames
            if f.get("event_type") == "STATUS_UPDATE" and isinstance(f.get("payload"), dict)
        ]
        assert "memory_recall" in status_stages
        assert "thinking" in status_stages

        tokens = [f["content"] for f in frames if f.get("type") == "token"]
        assert "".join(tokens) == "Here is the reply."

        first_token_idx = next(i for i, f in enumerate(frames) if f.get("type") == "token")
        first_status_idx = next(i for i, f in enumerate(frames) if f.get("event_type") == "STATUS_UPDATE")
        assert first_status_idx < first_token_idx
    finally:
        db.disconnect_all()


def test_frontend_data_bus_matches_canonical_backend_contract_keys():
    store_tsx = (FRONTEND_SRC / "state" / "useEuniceStore.tsx").read_text(encoding="utf-8")
    approval_tsx = (FRONTEND_SRC / "components" / "ApprovalModal.tsx").read_text(encoding="utf-8")
    task_panel_tsx = (FRONTEND_SRC / "components" / "TaskPanel.tsx").read_text(encoding="utf-8")
    tasks_page_tsx = (FRONTEND_SRC / "components" / "TasksPage.tsx").read_text(encoding="utf-8")
    chat_thread_tsx = (FRONTEND_SRC / "components" / "ChatThread.tsx").read_text(encoding="utf-8")

    # Approval payload alignment (ConfirmationRequest sends action_summary, risk_level, command_details)
    assert "action_summary" in store_tsx
    assert "risk_level" in store_tsx
    assert "command_details" in store_tsx
    assert "action_summary" in approval_tsx
    assert "risk_level" in approval_tsx

    # Step & Task field alignment (Task sends user_goal; TaskStep sends description + risk_level)
    assert "payload.description" in store_tsx
    assert "user_goal" in task_panel_tsx
    assert "description" in task_panel_tsx
    assert "risk_level" in task_panel_tsx
    assert "user_goal" in tasks_page_tsx

    # Message reloaded timestamp alignment (Message sends timestamp)
    assert "msg.timestamp" in chat_thread_tsx
    assert "live-thinking-panel" in chat_thread_tsx
