"""Regression tests for plural Gmail routing, Ollama HTTP 400 context escalation, and sidebar modal CSS."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from eunice.models.ollama_client import OllamaClient
from eunice.models.router import TrafficCopRouter

EUNICE_DIR = Path(__file__).resolve().parents[1]


def test_router_matches_plural_gmails_and_emails():
    available = ["gmail", "os", "desktop", "web", "canva"]
    assert TrafficCopRouter.select_candidate_tools("hey can you check my gmails", available) == ["gmail"]
    assert TrafficCopRouter.select_candidate_tools("check unread emails", available) == ["gmail"]


@pytest.mark.asyncio
async def test_ollama_escalates_num_ctx_on_context_length_400():
    client = OllamaClient(base_url="http://127.0.0.1:11434")
    seen_ctxs = []

    class _FakeResp:
        def __init__(self, status_code: int, body: bytes = b"", lines=None):
            self.status_code = status_code
            self._body = body
            self._lines = lines or []

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def aread(self) -> bytes:
            return self._body

        async def aiter_lines(self):
            for line in self._lines:
                yield line

    class _FakeAsyncClient:
        def stream(self, method, url, json=None, **_kwargs):
            seen_ctxs.append((json or {}).get("options", {}).get("num_ctx"))
            if len(seen_ctxs) == 1:
                return _FakeResp(
                    400,
                    b'{"error":"the prompt is longer than the context length currently available to the model"}',
                )
            ok_line = (
                '{"message":{"content":"{\\"mode\\":\\"dag\\",\\"steps\\":[]}"},"done":true}'
            )
            return _FakeResp(200, lines=[ok_line])

    with patch.object(client, "_acquire_client") as mock_acq:
        mock_acq.return_value.__aenter__.return_value = _FakeAsyncClient()
        res = await client.generate_json(
            [{"role": "user", "content": "Goal: check gmails"}],
            model="qwen3.5:4b",
            context_window=2048,
        )

    assert res == {"mode": "dag", "steps": []}
    assert seen_ctxs == [2048, 8192]


def test_components_css_displays_canva_gmail_and_soul_modals():
    css = (EUNICE_DIR / "frontend" / "src" / "styles" / "components.css").read_text(encoding="utf-8")
    sidebar_tsx = (EUNICE_DIR / "frontend" / "src" / "components" / "Sidebar.tsx").read_text(encoding="utf-8")
    integrations_tsx = (
        EUNICE_DIR / "frontend" / "src" / "components" / "IntegrationsView.tsx"
    ).read_text(encoding="utf-8")
    personality_tsx = (
        EUNICE_DIR / "frontend" / "src" / "components" / "PersonalityView.tsx"
    ).read_text(encoding="utf-8")

    assert "open-mcp-btn" in sidebar_tsx
    assert "open-soul-btn" in sidebar_tsx
    assert "integrations-view" in integrations_tsx
    assert "personality-view" in personality_tsx
    assert ".modal-overlay" in css
    assert ".mcp-grid" in css
    assert ".soul-dials-grid" in css
