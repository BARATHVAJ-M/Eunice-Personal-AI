"""Phase 1 Foundation Tests: Pooled HTTP clients, JSON-Schema planning, and clean DI."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from eunice.core.planning.goal_planner import _PLAN_OUTPUT_SCHEMA, GoalPlanner
from eunice.models.ollama_client import OllamaClient
from eunice.storage.engines.vector.embeddings import LocalEmbeddingClient
from eunice.storage.factory import DatabaseFactory

EUNICE_DIR = Path(__file__).resolve().parents[1]


@pytest.mark.asyncio
async def test_ollama_client_pools_http_client_and_closes_cleanly():
    client = OllamaClient(base_url="http://127.0.0.1:11434")
    async with client._acquire_client(3.0) as c1:
        async with client._acquire_client(5.0) as c2:
            assert c1 is c2
            assert c1.is_closed is False

    await client.aclose()
    assert client._client is None


@pytest.mark.asyncio
async def test_ollama_generate_json_sends_response_schema_and_falls_back_on_400():
    seen_formats = []

    class _FakeResp:
        def __init__(self, status_code: int, lines: list[str], body: bytes = b""):
            self.status_code = status_code
            self._lines = lines
            self._body = body

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def aread(self):
            return self._body

        async def aiter_lines(self):
            for ln in self._lines:
                yield ln

    class _FakeClient:
        def __init__(self, timeout=None):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        def stream(self, method, url, json=None, timeout=None):
            seen_formats.append(json.get("format"))
            if isinstance(json.get("format"), dict):
                return _FakeResp(400, [], b"invalid format schema")
            return _FakeResp(200, ['{"message":{"content":"{\\"mode\\":\\"dag\\",\\"steps\\":[]}"}}'])

    client = OllamaClient(base_url="http://127.0.0.1:11434")
    with patch("eunice.models.ollama_client.httpx.AsyncClient", _FakeClient):
        out = await client.generate_json(
            [{"role": "user", "content": "Goal: test"}],
            model="qwen3.5:4b",
            response_schema=_PLAN_OUTPUT_SCHEMA,
        )

    assert isinstance(seen_formats[0], dict)
    assert seen_formats[1] == "json"
    assert out["mode"] == "dag"


def test_embedding_provider_and_packaging_files():
    provider = DatabaseFactory.get_embedding_provider("http://127.0.0.1:11434", "nomic-embed-text")
    assert isinstance(provider, LocalEmbeddingClient)
    assert (EUNICE_DIR / "pyproject.toml").is_file()
    assert (EUNICE_DIR / "docs" / "TECH_STACK_AND_SETUP.md").is_file()
    assert (EUNICE_DIR / "docs" / "GOAL.md").is_file()
    assert (EUNICE_DIR / "docs" / "changes.md").is_file()
