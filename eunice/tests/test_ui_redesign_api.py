"""Verification tests for the EUNICE UI redesign, unified MCP Hub API, and per-conversation actions."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from eunice.foundation.api.server import app
from eunice.foundation.bootstrap.lifecycle import SystemLifecycle

EUNICE_DIR = Path(__file__).resolve().parents[1]
FRONTEND_SRC = EUNICE_DIR / "frontend" / "src"


def test_health_supports_include_telemetry_false():
    with patch("eunice.foundation.api.routes_models._safe_telemetry", new_callable=AsyncMock) as mock_tel, patch(
        "eunice.foundation.api.routes_models._safe_model_info",
        new_callable=AsyncMock,
        return_value=(True, ["qwen3.5:4b"], "qwen3.5:4b"),
    ):
        client = TestClient(app)
        resp = client.get("/api/health?include_telemetry=false")
        assert resp.status_code == 200
        data = resp.json()
        assert data["ollama_online"] is True
        assert data["telemetry"] == {}
        mock_tel.assert_not_awaited()


def test_unified_mcp_servers_catalog_and_tools_routes():
    fake_canva_auth = MagicMock()
    fake_canva_auth.status.return_value = {
        "configured": True,
        "connected": True,
        "token_valid": True,
        "redirect_uri": "http://127.0.0.1:8000/api/mcp/canva/callback",
        "login_path": "/api/mcp/canva/login",
        "scopes": ["design:meta:read"],
    }
    fake_gmail_auth = MagicMock()
    fake_gmail_auth.status.return_value = {
        "configured": False,
        "connected": False,
        "token_valid": False,
        "redirect_uri": "http://127.0.0.1:8000/api/mcp/gmail/callback",
        "scopes": ["https://www.googleapis.com/auth/gmail.readonly"],
    }

    client = TestClient(app)
    with patch("eunice.foundation.api.routes_mcp._get_canva_auth", return_value=fake_canva_auth), patch(
        "eunice.foundation.api.routes_mcp._get_gmail_auth", return_value=fake_gmail_auth
    ):
        res = client.get("/api/mcp/servers")
        assert res.status_code == 200
        servers = res.json()["servers"]
        ids = [s["id"] for s in servers]
        assert ids == ["canva", "gmail"]
        canva = servers[0]
        gmail = servers[1]
        assert canva["connected"] is True
        assert canva["login_path"] == "/api/mcp/canva/login"
        assert gmail["configured"] is False
        assert gmail["disconnect_path"] == "/api/mcp/gmail/disconnect"

        unknown_tools = client.get("/api/mcp/servers/unknown/tools")
        assert unknown_tools.status_code == 404

        unknown_disc = client.post("/api/mcp/servers/unknown/disconnect")
        assert unknown_disc.status_code == 404


def test_inactive_conversation_rename_save_unpin_and_delete(tmp_path):
    db_file = tmp_path / "ui_redesign_conv.db"
    env_overrides = {
        "DATABASE_URL": f"sqlite:///{db_file.as_posix()}",
        "EUNICE_DB_FILE": db_file.as_posix(),
    }

    async def _run():
        with patch.dict("os.environ", env_overrides):
            lifecycle = SystemLifecycle()
            await lifecycle.boot()
            try:
                from eunice.core.schemas.contracts import Message
                from eunice.foundation.bootstrap.runtime import app_runtime

                chat = app_runtime.chat_service
                memory = app_runtime.memory_service
                assert chat is not None
                assert memory is not None
                conv_a = await chat.create_conversation(title="First Chat")
                conv_b = await chat.create_conversation(title="Second Inactive Chat")
                await memory.short_term.record_message(
                    Message(conversation_id=conv_b["conversation_id"], role="user", content="Remember alpha")
                )
                await memory.short_term.record_message(
                    Message(conversation_id=conv_b["conversation_id"], role="assistant", content="Saved alpha")
                )

                client = TestClient(app)

                # Rename inactive conversation B
                r_ren = client.patch(
                    f"/api/conversations/{conv_b['conversation_id']}",
                    json={"title": "Renamed Inactive Chat"},
                )
                assert r_ren.status_code == 200
                assert r_ren.json()["title"] == "Renamed Inactive Chat"

                # Save inactive conversation B to long-term memory
                with patch.object(
                    memory.long_term._embedder,
                    "get_embedding",
                    new=AsyncMock(return_value=[0.1, 0.2, 0.3]),
                ):
                    r_save = client.post(
                        f"/api/conversations/{conv_b['conversation_id']}/save",
                        json={"title": "Renamed Inactive Chat"},
                    )
                    assert r_save.status_code == 200
                    assert r_save.json()["status"] == "saved"

                convs_after_save = client.get("/api/conversations").json()
                b_row = next(c for c in convs_after_save if c["conversation_id"] == conv_b["conversation_id"])
                assert bool(b_row["is_pinned"]) is True

                # Unpin inactive conversation B
                r_unpin = client.post(f"/api/conversations/{conv_b['conversation_id']}/unpin")
                assert r_unpin.status_code == 200
                assert r_unpin.json()["status"] == "unpinned"

                convs_after_unpin = client.get("/api/conversations").json()
                b_row2 = next(c for c in convs_after_unpin if c["conversation_id"] == conv_b["conversation_id"])
                assert bool(b_row2["is_pinned"]) is False

                # Delete inactive conversation A without affecting B
                r_del = client.delete(f"/api/conversations/{conv_a['conversation_id']}")
                assert r_del.status_code == 200
                remaining_ids = {c["conversation_id"] for c in client.get("/api/conversations").json()}
                assert conv_a["conversation_id"] not in remaining_ids
                assert conv_b["conversation_id"] in remaining_ids
            finally:
                await lifecycle.shutdown()

    import asyncio

    asyncio.run(_run())


def test_frontend_ui_redesign_structure_and_lightweight_css():
    header_tsx = (FRONTEND_SRC / "components" / "Header.tsx").read_text(encoding="utf-8")
    sidebar_tsx = (FRONTEND_SRC / "components" / "Sidebar.tsx").read_text(encoding="utf-8")
    layout_css = (FRONTEND_SRC / "styles" / "layout.css").read_text(encoding="utf-8")
    components_css = (FRONTEND_SRC / "styles" / "components.css").read_text(encoding="utf-8")

    # CPU / RAM telemetry UI removed from Header
    assert "system-status" not in header_tsx
    assert "ram_percent" not in header_tsx
    assert "battery_percent" not in header_tsx

    # Categorized sidebar + unified MCP button + per-conversation Rename/Save/Delete
    assert "Workspace" in sidebar_tsx
    assert "Knowledge" in sidebar_tsx
    assert "Connect &amp; AI" in sidebar_tsx
    assert "open-mcp-btn" in sidebar_tsx
    assert "Save to Long Memory" in sidebar_tsx
    assert "Rename" in sidebar_tsx
    assert "Delete" in sidebar_tsx
    assert "history-item-row" in sidebar_tsx
    assert "history-menu-popover" in sidebar_tsx

    # Lightweight CSS: zero backdrop-filter blur, zero scroll-behavior smooth lag
    assert "backdrop-filter" not in layout_css
    assert "backdrop-filter" not in components_css
    assert "scroll-behavior: smooth" not in layout_css
