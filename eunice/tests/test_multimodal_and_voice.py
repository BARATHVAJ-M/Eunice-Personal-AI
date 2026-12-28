"""Tests for SpatialOS removal, explicit-task routing, multimodal image chat, and offline voice STT."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
import pytest

from eunice.core.chat.service import ChatService
from eunice.core.memory import MemoryPolicyConfig, UnifiedMemoryService
from eunice.core.schemas.contracts import Message
from eunice.foundation.api.server import app
from eunice.foundation.bootstrap.runtime import app_runtime
from eunice.models import RouteIntent, TrafficCopRouter
from eunice.storage.factory import DatabaseFactory

EUNICE_DIR = Path(__file__).resolve().parents[1]


def test_spatialos_completely_removed():
    assert not (EUNICE_DIR / "spatialos").exists()
    assert not (EUNICE_DIR / "tests" / "test_spatialos.py").exists()
    ui_dist_html = (EUNICE_DIR / "ui-dist" / "index.html").read_text(encoding="utf-8")
    assert "spatialos" not in ui_dist_html.lower()
    assert not hasattr(app_runtime, "spatialos_active")


def test_explicit_task_routing_only():
    assert TrafficCopRouter.decide_route("Explain system memory and processes").intent == RouteIntent.CHAT
    assert TrafficCopRouter.decide_route("Open notepad").intent == RouteIntent.CHAT
    assert TrafficCopRouter.decide_route("What is a task in an OS?").intent == RouteIntent.CHAT
    assert TrafficCopRouter.decide_route("task: open notepad").intent == RouteIntent.TASK
    assert TrafficCopRouter.decide_route("Run this as a task: check cpu").intent == RouteIntent.TASK


@pytest.mark.asyncio
async def test_multimodal_image_chat_forwards_images_to_ollama(tmp_path):
    from eunice.storage.engines.media_store import LocalMediaStore

    db = DatabaseFactory("sqlite:///:memory:", auto_init=True)
    media_store = LocalMediaStore(tmp_path / "media")
    captured_messages = []

    class _FakeVisionLLM:
        async def resolve_chat_model(self, requested_model=None):
            return requested_model or "qwen3.5:4b"

        async def chat_stream(self, messages, model=None, **kwargs):
            captured_messages.extend(messages)
            yield "I see a red square."

    memory = UnifiedMemoryService(
        short_term_store=db.get_conversation_repository(),
        long_term_store=db.get_vector_repository(),
        embedder=SimpleNamespace(get_embedding=AsyncMock(return_value=[1.0])),
        policy=MemoryPolicyConfig(),
    )
    chat_svc = ChatService(
        memory_service=memory,
        conv_repo=db.get_conversation_repository(),
        ollama_client=_FakeVisionLLM(),
        task_service=None,
        media_store=media_store,
    )

    frames = []
    async for frame in chat_svc.stream_turn(
        conversation_id="conv-img-1",
        user_text="",
        images=["iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="],
    ):
        frames.append(frame)

    assert "".join(f["content"] for f in frames if f.get("type") == "token") == "I see a red square."
    user_payloads = [m for m in captured_messages if m.get("role") == "user"]
    assert len(user_payloads) == 1
    assert user_payloads[0]["images"][0].startswith("iVBORw0KGgo")

    saved = await chat_svc.get_messages("conv-img-1")
    assert len(saved) == 2
    media_urls = saved[0].metadata.get("media_urls") or []
    assert len(media_urls) == 1
    assert media_urls[0].startswith("/api/media/conv-img-1/")
    assert "images" not in saved[0].metadata
    db.disconnect_all()


def test_voice_transcribe_endpoint_local_mock():
    with TestClient(app) as client:
        with patch("eunice.foundation.api.routes_voice.voice_engine._transcribe_source_sync", return_value="hello eunice"):
            resp = client.post(
                "/api/voice/transcribe",
                content=b"fake-webm-bytes",
                headers={"Content-Type": "audio/webm"},
            )
            assert resp.status_code == 200
            assert resp.json() == {"text": "hello eunice"}

        empty_resp = client.post(
            "/api/voice/transcribe",
            content=b"",
            headers={"Content-Type": "audio/webm"},
        )
        assert empty_resp.status_code == 400
