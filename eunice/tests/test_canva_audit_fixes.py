"""Canva MCP full audit regression tests: schemas, format folding, URL/title resolution, and user_intent injection."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from eunice.execution.mcp.canva import CanvaMCPConnector
from eunice.execution.mcp.canva.schemas import ExportDesignInput, GenerateDesignInput, GetDesignInput, SearchDesignsInput


def _make_fake_canva_tools():
    return [
        {
            "name": "search-designs",
            "inputSchema": {"properties": {"query": {"type": "string"}, "sort_by": {"type": "string"}, "limit": {"type": "integer"}, "user_intent": {"type": "string"}}},
        },
        {
            "name": "read-design",
            "inputSchema": {"properties": {"design_id": {"type": "string"}, "user_intent": {"type": "string"}}},
        },
        {
            "name": "create-design",
            "inputSchema": {"properties": {"brief": {"type": "string"}, "format": {"type": "string"}, "user_intent": {"type": "string"}}},
        },
        {
            "name": "get-create-design-async-job",
            "inputSchema": {"properties": {"job_id": {"type": "string"}, "continuation_token": {"type": "string"}, "user_intent": {"type": "string"}}},
        },
        {
            "name": "export-design",
            "inputSchema": {"properties": {"design_id": {"type": "string"}, "format": {"type": "object"}, "user_intent": {"type": "string"}}},
        },
        {
            "name": "get-export-formats",
            "inputSchema": {"properties": {"design_id": {"type": "string"}, "user_intent": {"type": "string"}}},
        },
    ]


def test_canva_schema_coercions():
    assert SearchDesignsInput(query=None).query == ""
    assert GetDesignInput(design_id={"design_id": "DAHe8Byew0M"}).design_id == "DAHe8Byew0M"
    assert GetDesignInput(design_id="https://www.canva.com/design/DAHe8Byew0M/edit").design_id == "DAHe8Byew0M"
    exp = ExportDesignInput(design_id="https://www.canva.com/design/DAHe8Byew0M/edit", format="JPEG")
    assert exp.design_id == "DAHe8Byew0M"
    assert exp.format == "jpg"
    assert GenerateDesignInput(prompt="Poster", design_type=None).design_type == "poster"


@pytest.mark.asyncio
async def test_canva_generate_folds_unmapped_design_type_and_read_promotes_metadata():
    fake_auth = MagicMock()
    fake_auth.is_configured.return_value = True
    fake_auth.has_token.return_value = True

    calls = []

    class FakeClient:
        async def list_tools(self, force_refresh: bool = False):
            return _make_fake_canva_tools()

        async def call_tool(self, tool_name: str, arguments: dict):
            calls.append((tool_name, arguments))
            if tool_name == "create-design":
                return {"tool": "create-design", "data": {"status": "completed", "design": {"id": "DAHe8GvUvMs", "url": "https://canva.com/design/DAHe8GvUvMs/edit"}}}
            if tool_name == "read-design":
                return {"tool": "read-design", "data": {"design_metadata": {"design_id": "DAHe8GvUvMs", "title": "spatialos", "url": "https://canva.com/design/DAHe8GvUvMs/edit"}}}
            if tool_name == "search-designs":
                return {"tool": "search-designs", "data": {"items": [{"design_id": "DAHe8GvUvMs", "title": "spatialos"}]}}
            return {"tool": tool_name, "data": {"ok": True}}

    conn = CanvaMCPConnector(auth=fake_auth, client=FakeClient())  # type: ignore[arg-type]

    # Non-exact design_type ("A4 poster") goes into brief instead of raw invalid format field
    res_gen = await conn.execute("generate_design", {"prompt": "Create SPATIALOS", "design_type": "A4 poster"})
    assert res_gen.success is True
    assert "format" not in calls[-1][1]
    assert "A4 poster" in calls[-1][1]["brief"]
    assert res_gen.output["design_id"] == "DAHe8GvUvMs"

    # read-design promotes design_id and edit_url to top-level output
    res_get = await conn.execute("get_design", {"design_id": "DAHe8GvUvMs"})
    assert res_get.success is True
    assert res_get.output["design_id"] == "DAHe8GvUvMs"
    assert res_get.output["edit_url"] == "https://canva.com/design/DAHe8GvUvMs/edit"

    # export_design resolves non-ID title via search_designs
    res_exp = await conn.execute("export_design", {"design_id": "spatialos", "format": "PNG"})
    assert res_exp.success is True
    assert calls[-1][0] == "export-design"
    assert calls[-1][1]["design_id"] == "DAHe8GvUvMs"
    assert calls[-1][1]["format"] == {"type": "png"}

    # call_tool auto-populates user_intent if omitted
    res_call = await conn.execute("call_tool", {"tool_name": "get-export-formats", "arguments": {"design_id": "DAHe8GvUvMs"}})
    assert res_call.success is True
    assert calls[-1][1]["user_intent"]
