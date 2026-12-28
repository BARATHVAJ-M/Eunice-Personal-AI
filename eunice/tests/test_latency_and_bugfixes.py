"""Regression tests for digest truncation, Canva/Gmail/OS fixes, vision latency, and UI streaming state."""
from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from eunice.core.chat.service import ChatService
from eunice.core.planning.param_resolver import resolve_step_parameters
from eunice.core.schemas.contracts import Message, RiskLevel, StepAction, StepStatus, TaskStep
from eunice.core.tasks.synthesizer import TaskResponseSynthesizer
from eunice.execution.mcp.canva.connector import CanvaMCPConnector
from eunice.execution.mcp.canva.schemas import SearchDesignsInput
from eunice.execution.mcp.gmail.connector import _normalize_search_query
from eunice.execution.modules.os.filesystem import read_text_file
from eunice.execution.modules.os.schemas import ReadFileInput
from eunice.models.prompt_builder import _PLANNER_RULES

EUNICE_DIR = Path(__file__).resolve().parents[1]
FRONTEND_SRC = EUNICE_DIR / "frontend" / "src"


def test_synthesizer_preserves_all_steps_despite_large_tool_list_and_designs():
    tools_payload = {
        "count": 41,
        "tools": [{"name": f"tool-{i}", "description": "Long description " * 8} for i in range(41)],
    }
    designs_payload = {
        "count": 5,
        "designs": [
            {
                "id": f"DAHe8_{i}",
                "title": f"Design {i}",
                "url": f"https://canva.com/design/{i}",
                "thumbnail": {"url": "https://cdn.canva.com/very-long-signed-thumb-" + ("x" * 300)},
            }
            for i in range(5)
        ],
    }
    step1 = TaskStep(
        step_id="s1",
        task_id="t1",
        order=1,
        description="List Canva tools",
        action=StepAction(tool_name="canva", action="list_tools", parameters={}),
        risk_level=RiskLevel.SAFE,
        status=StepStatus.COMPLETED,
        output=tools_payload,
    )
    step2 = TaskStep(
        step_id="s2",
        task_id="t1",
        order=2,
        description="Search designs",
        action=StepAction(tool_name="canva", action="search_designs", parameters={}),
        risk_level=RiskLevel.SAFE,
        status=StepStatus.COMPLETED,
        output=designs_payload,
    )
    step3 = TaskStep(
        step_id="s3",
        task_id="t1",
        order=3,
        description="Inspect target design",
        action=StepAction(tool_name="canva", action="get_design", parameters={"design_id": "DAHe8_0"}),
        risk_level=RiskLevel.SAFE,
        status=StepStatus.COMPLETED,
        output={"design_id": "DAHe8_0", "title": "Target Poster", "edit_url": "https://canva.com/edit/DAHe8_0"},
    )

    digest = TaskResponseSynthesizer._build_digest(
        "Test Canva MCP",
        "COMPLETED",
        [step1, step2, step3],
        max_chars=9500,
    )
    assert "Inspect target design" in digest
    assert "Target Poster" in digest
    assert "https://canva.com/edit/DAHe8_0" in digest
    assert "very-long-signed-thumb" not in digest


def test_param_resolver_unwraps_wrapped_lists_and_gives_clear_empty_error():
    outputs = {
        1: {"count": 2, "designs": [{"id": "DA111"}, {"id": "DA222"}]},
        2: [],
    }
    resolved = resolve_step_parameters({"design_id": "{{step_1.output[0].id}}"}, outputs)
    assert resolved == {"design_id": "DA111"}

    with pytest.raises(ValueError, match="returned 0 items"):
        resolve_step_parameters({"message_id": "{{step_2.output[0].id}}"}, outputs)


@pytest.mark.asyncio
async def test_canva_search_designs_compacts_output_without_duplicate_data_or_thumbnails():
    fake_auth = MagicMock()
    fake_client = MagicMock()
    fake_client.list_tools = AsyncMock(
        return_value=[{"name": "search-designs", "inputSchema": {"properties": {"query": {"type": "string"}}}}]
    )
    fake_client.call_tool = AsyncMock(
        return_value={
            "tool": "search-designs",
            "data": {
                "items": [
                    {
                        "id": "DAHe8Byew0M",
                        "title": "spatialos poster",
                        "url": "https://www.canva.com/design/DAHe8Byew0M/edit",
                        "thumbnail": {"url": "https://huge-thumbnail.example.com/thumb.png"},
                    }
                ],
                "continuation": "token123",
            },
        }
    )
    conn = CanvaMCPConnector(auth=fake_auth, client=fake_client)
    res = await conn._search_designs(SearchDesignsInput(query="spatialos", limit=5))
    assert res["count"] == 1
    assert "data" not in res
    assert res["designs"] == [
        {
            "id": "DAHe8Byew0M",
            "title": "spatialos poster",
            "url": "https://www.canva.com/design/DAHe8Byew0M/edit",
        }
    ]


def test_gmail_search_normalization_and_read_file_default_limit(tmp_path: Path):
    assert _normalize_search_query("from: Adobe") == "from:Adobe"
    assert _normalize_search_query("subject: Leave Application") == "subject:Leave Application"

    readme = tmp_path / "README.md"
    readme.write_text("A" * 7008, encoding="utf-8")
    out = read_text_file(ReadFileInput(path=str(readme)))
    assert out["size_bytes"] == 7008
    assert out["truncated"] is False
    assert len(out["content"]) == 7008


def test_planner_forbids_fake_desktop_summarize_step():
    assert "summarize" in _PLANNER_RULES.lower()
    assert "print" in _PLANNER_RULES.lower()


@pytest.mark.asyncio
async def test_vision_chat_turn_skips_memory_embedding_and_caps_ctx_to_4096():
    memory_svc = MagicMock()
    memory_svc.build_memory_context = AsyncMock(return_value="should not run")
    memory_svc.short_term = MagicMock()
    memory_svc.short_term.record_message = AsyncMock()
    memory_svc.short_term.get_recent_messages = AsyncMock(
        return_value=[Message(conversation_id="c1", role="user", content="what is in this image", images=["abc"])]
    )

    conv_repo = MagicMock()
    conv_repo.get_conversation = AsyncMock(
        return_value={"conversation_id": "c1", "title": "Image chat", "model_name": "qwen3.5:4b", "is_pinned": 0}
    )
    conv_repo.update_conversation = AsyncMock()

    seen_ctx = []

    async def fake_stream_events(messages, model=None, context_window=None, **_kwargs):
        seen_ctx.append(context_window)
        yield {"type": "content", "content": "It is a test image."}

    ollama = MagicMock()
    ollama.resolve_chat_model = AsyncMock(return_value="qwen3.5:4b")
    ollama.chat_stream_events = fake_stream_events

    soul = MagicMock()
    soul.build_chat_prompt = MagicMock(return_value="You are EUNICE.")

    svc = ChatService(
        memory_service=memory_svc,
        conv_repo=conv_repo,
        ollama_client=ollama,
        soul_svc=soul,
        history_limit=20,
    )

    frames = []
    async for f in svc.stream_turn("c1", "what is in this image", images=["base64data"]):
        frames.append(f)

    memory_svc.build_memory_context.assert_not_awaited()
    assert seen_ctx == [4096]
    assert any(f.get("type") == "token" for f in frames)


def test_frontend_preserves_streaming_state_and_uses_fast_vision_size():
    store_tsx = (FRONTEND_SRC / "state" / "useEuniceStore.tsx").read_text(encoding="utf-8")
    header_tsx = (FRONTEND_SRC / "components" / "Header.tsx").read_text(encoding="utf-8")
    image_ts = (FRONTEND_SRC / "utils" / "image.ts").read_text(encoding="utf-8")

    assert "conversationId === activeConversationId && (isStreaming || activeTask !== null)" in store_tsx
    assert "live-bg-status-btn" in header_tsx
    assert "maxDim = 768" in image_ts
