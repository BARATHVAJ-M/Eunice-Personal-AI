"""Tests for Canva MCP Integration (OAuth2 PKCE, Streamable HTTP Client, Connector & API)."""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
import httpx
import pytest

from eunice.core.context.token_budget import TokenBudgetManager
from eunice.core.orchestrator import CognitiveOrchestrator
from eunice.core.safety.risk_evaluator import RiskEvaluator
from eunice.core.schemas.contracts import RiskLevel, StepAction
from eunice.driver import DriverContainer
from eunice.execution import ExecutionDriver
from eunice.execution.core import ConnectorRegistry, load_default_connectors
from eunice.execution.mcp.canva import CanvaMCPClient, CanvaMCPConnector, CanvaOAuthManager
from eunice.execution.mcp.canva.auth import generate_pkce_pair
from eunice.foundation.config import Settings, settings as global_settings
from eunice.models import PromptBuilder, RouteIntent, TrafficCopRouter


def test_pkce_s256_pair_and_authorize_url(tmp_path):
    verifier, challenge = generate_pkce_pair()
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    assert challenge == expected

    auth = CanvaOAuthManager(
        client_id="cid-123",
        client_secret="super-secret-xyz",
        redirect_uri="http://127.0.0.1:8000/api/mcp/canva/callback",
        token_path=str(tmp_path / "canva_token.json"),
    )
    assert auth.is_configured() is True
    assert auth.has_token() is False


@pytest.mark.asyncio
async def test_canva_oauth_authorize_exchange_and_csrf_protection(tmp_path):
    token_path = tmp_path / "canva_token.json"
    auth = CanvaOAuthManager(
        client_id="cid-abc",
        client_secret="secret-xyz",
        redirect_uri="http://127.0.0.1:8000/api/mcp/canva/callback",
        token_path=str(token_path),
    )
    auth._endpoints_cache = (
        "https://www.canva.com/api/oauth/authorize",
        "https://api.canva.com/auth/v1/oauth/token",
    )

    url = await auth.build_authorize_url()
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    assert parsed.netloc == "www.canva.com"
    assert qs["client_id"] == ["cid-abc"]
    assert qs["redirect_uri"] == ["http://127.0.0.1:8000/api/mcp/canva/callback"]
    assert qs["code_challenge_method"] == ["S256"]
    state = qs["state"][0]

    # Invalid CSRF state is rejected cleanly
    with pytest.raises(PermissionError):
        await auth.exchange_code(code="bad", state="wrong-state")

    captured = {}

    async def _fake_post_form(token_url, form_data):
        captured["token_url"] = token_url
        captured["form_data"] = dict(form_data)
        return {
            "access_token": "tok-access-1",
            "refresh_token": "tok-refresh-1",
            "expires_in": 3600,
            "token_type": "Bearer",
        }

    with patch.object(auth, "_post_token_form", side_effect=_fake_post_form):
        saved = await auth.exchange_code(code="auth-code-99", state=state)

    assert saved["access_token"] == "tok-access-1"
    assert captured["token_url"] == "https://api.canva.com/auth/v1/oauth/token"
    assert captured["form_data"]["grant_type"] == "authorization_code"
    assert captured["form_data"]["code"] == "auth-code-99"
    assert len(captured["form_data"]["code_verifier"]) > 20
    assert auth.has_token() is True
    assert await auth.get_valid_access_token() == "tok-access-1"
    assert auth.disconnect() is True
    assert auth.has_token() is False


@pytest.mark.asyncio
async def test_canva_mcp_client_streamable_http_and_sse_parsing(tmp_path):
    token_path = tmp_path / "canva_token.json"
    token_path.write_text(
        json.dumps({"access_token": "valid-token", "refresh_token": "ref", "expires_at": 9999999999.0}),
        encoding="utf-8",
    )
    auth = CanvaOAuthManager(
        client_id="cid",
        client_secret="csec",
        token_path=str(token_path),
    )
    client = CanvaMCPClient(auth=auth)

    calls = []

    class _FakeAsyncClient:
        def __init__(self, timeout=30.0):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, json=None, headers=None):
            method = json.get("method")
            calls.append((method, dict(headers or {}), json))
            if method == "initialize":
                return httpx.Response(
                    200,
                    json={"jsonrpc": "2.0", "id": json["id"], "result": {"protocolVersion": "2025-03-26"}},
                    headers={"mcp-session-id": "sess-canva-1", "content-type": "application/json"},
                )
            if method == "notifications/initialized":
                return httpx.Response(202, headers={"content-type": "application/json"})
            if method == "tools/list":
                return httpx.Response(
                    200,
                    json={
                        "jsonrpc": "2.0",
                        "id": json["id"],
                        "result": {
                            "tools": [
                                {
                                    "name": "create-design",
                                    "description": "Generates a design",
                                    "inputSchema": {
                                        "properties": {
                                            "brief": {"type": "string"},
                                            "format": {"type": "string"},
                                            "user_intent": {"type": "string"},
                                        },
                                        "required": ["brief"],
                                    },
                                },
                                {
                                    "name": "export-design",
                                    "description": "Exports a design",
                                    "inputSchema": {
                                        "properties": {
                                            "design_id": {"type": "string"},
                                            "format": {"type": "object", "properties": {"type": {"type": "string"}}},
                                            "user_intent": {"type": "string"},
                                        },
                                        "required": ["design_id", "format"],
                                    },
                                },
                                {
                                    "name": "search-designs",
                                    "description": "Searches designs",
                                    "inputSchema": {
                                        "properties": {
                                            "query": {"type": "string"},
                                            "sort_by": {"type": "string"},
                                            "limit": {"type": "number"},
                                        }
                                    },
                                },
                            ]
                        },
                    },
                    headers={"content-type": "application/json"},
                )
            if method == "tools/call":
                sse_body = (
                    'event: message\n'
                    'data: {"jsonrpc":"2.0","id":' + str(json["id"]) + ',"result":{"content":[{"type":"text","text":"{\\"edit_url\\":\\"https://www.canva.com/design/D123/edit\\"}"}]}}\n\n'
                )
                return httpx.Response(200, text=sse_body, headers={"content-type": "text/event-stream"})
            return httpx.Response(404)

    with patch("eunice.execution.mcp.canva.client.httpx.AsyncClient", _FakeAsyncClient):
        conn = CanvaMCPConnector(auth=auth, client=client)
        assert conn.pre_execute_check() is None
        tools_res = await conn.execute("list_tools", {})
        assert tools_res.success is True
        assert tools_res.output["count"] == 3

        gen_res = await conn.execute("generate_design", {"prompt": "Science fair poster"})
        assert gen_res.success is True
        assert gen_res.output["data"]["edit_url"] == "https://www.canva.com/design/D123/edit"

        exp_res = await conn.execute("export_design", {"design_id": "D1234567890", "format": "png"})
        assert exp_res.success is True

    assert [c[0] for c in calls] == ["initialize", "notifications/initialized", "tools/list", "tools/call", "tools/call"]
    assert calls[2][1]["Mcp-Session-Id"] == "sess-canva-1"
    assert calls[3][2]["params"]["arguments"]["brief"] == "Science fair poster"
    assert calls[4][2]["params"]["arguments"]["format"] == {"type": "png"}


def test_canva_loader_risk_levels_router_and_4096_budget(tmp_path):
    reg = ConnectorRegistry()
    cfg = Settings()
    cfg.features.enable_gmail = True
    cfg.features.enable_os = True
    cfg.features.enable_desktop = True
    cfg.features.enable_web_search = True
    cfg.features.enable_browser = True
    cfg.features.enable_canva_mcp = True

    count = load_default_connectors(reg, cfg)
    assert count == 5
    canva = reg.get("canva")
    assert canva is not None

    driver = ExecutionDriver(reg)
    for action_name, expected in (
        ("list_tools", RiskLevel.SAFE),
        ("search_designs", RiskLevel.SAFE),
        ("get_design", RiskLevel.SAFE),
        ("generate_design", RiskLevel.ELEVATED),
        ("export_design", RiskLevel.ELEVATED),
        ("call_tool", RiskLevel.ELEVATED),
    ):
        step = StepAction(tool_name="canva", action=action_name, parameters={})
        assert driver.get_action_risk(step) == expected
        assert RiskEvaluator.evaluate(step) == expected
        assert CognitiveOrchestrator.evaluate_step_risk(step, driver) == expected

    # Prompt stays comfortably inside 4096 num_ctx with Canva loaded
    custom_container = DriverContainer(reg)
    with patch("eunice.models.prompt_builder.driver_container", custom_container):
        msgs = PromptBuilder.build_planning_messages("Create a poster in Canva")
    total_tokens = sum(TokenBudgetManager.estimate_tokens(m["content"]) for m in msgs)
    assert "[canva]" in msgs[0]["content"]
    assert total_tokens <= int(4096 * 0.75)

    assert TrafficCopRouter.decide_route("Create a poster using Canva").intent == RouteIntent.CHAT
    assert TrafficCopRouter.decide_route("Task: Create a poster using Canva").intent == RouteIntent.TASK


def test_api_canva_mcp_oauth_routes(monkeypatch, tmp_path):
    from eunice.execution.core.registry import connector_registry
    from eunice.foundation.api.server import app
    from eunice.storage import db_factory

    saved_connectors = dict(connector_registry._connectors)
    saved_aliases = dict(connector_registry._aliases)
    saved_pending_url = db_factory._pending_url
    connector_registry._connectors.clear()
    connector_registry._aliases.clear()

    db_file = tmp_path / "canva_api_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    db_factory.disconnect_all()
    db_factory._pending_url = db_url

    token_path = tmp_path / "canva_token.json"
    monkeypatch.setattr(global_settings.database, "url", db_url)
    monkeypatch.setattr(global_settings.scheduler, "enabled", False)
    monkeypatch.setattr(global_settings.features, "enable_canva_mcp", True)
    monkeypatch.setattr(global_settings.secrets, "canva_client_id", "cid-live-test")
    monkeypatch.setattr(global_settings.secrets, "canva_client_secret", "csec-live-test")
    monkeypatch.setattr(global_settings.secrets, "canva_token_path", str(token_path))
    monkeypatch.setattr(
        global_settings.secrets,
        "canva_redirect_uri",
        "http://127.0.0.1:8000/api/mcp/canva/callback",
    )

    try:
        with (
            patch("eunice.foundation.bootstrap.preflight.PreflightChecker.check_ollama", AsyncMock(return_value=False)),
            patch("eunice.models.ollama_client.OllamaClient.is_healthy", AsyncMock(return_value=False)),
        ):
            with TestClient(app) as client:
                canva = connector_registry.get("canva")
                assert isinstance(canva, CanvaMCPConnector)
                canva.auth._endpoints_cache = (
                    "https://www.canva.com/api/oauth/authorize",
                    "https://api.canva.com/auth/v1/oauth/token",
                )

                st = client.get("/api/mcp/canva/status").json()
                assert st["configured"] is True
                assert st["connected"] is False
                assert st["enabled_in_registry"] is True

                login_res = client.get("/api/mcp/canva/login", follow_redirects=False)
                assert login_res.status_code == 302
                loc = login_res.headers["location"]
                state = parse_qs(urlparse(loc).query)["state"][0]

                with patch.object(
                    canva.auth,
                    "_post_token_form",
                    AsyncMock(return_value={"access_token": "acc-1", "refresh_token": "ref-1", "expires_in": 3600}),
                ):
                    cb_res = client.get(f"/api/mcp/canva/callback?code=code-1&state={state}")
                    assert cb_res.status_code == 200
                    assert "Canva MCP Connected" in cb_res.text

                st2 = client.get("/api/mcp/canva/status").json()
                assert st2["connected"] is True
                assert st2["token_valid"] is True

                disc = client.post("/api/mcp/canva/disconnect").json()
                assert disc["token_removed"] is True
                assert client.get("/api/mcp/canva/status").json()["connected"] is False
    finally:
        db_factory.disconnect_all()
        db_factory._pending_url = saved_pending_url
        connector_registry._connectors = saved_connectors
        connector_registry._aliases = saved_aliases
