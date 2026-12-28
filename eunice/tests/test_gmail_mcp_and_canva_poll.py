"""Tests for External Gmail MCP integration (auth, connector, routes, loader) and Canva async-job polling."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from eunice.core.planning.param_resolver import resolve_step_parameters
from eunice.core.safety.risk_evaluator import RiskEvaluator
from eunice.core.schemas.contracts import RiskLevel, StepAction
from eunice.execution.core.loader import load_default_connectors
from eunice.execution.core.registry import ConnectorRegistry
from eunice.execution.mcp.canva import CanvaMCPConnector
from eunice.execution.mcp.gmail import GmailMCPClient, GmailMCPConnector, GmailMCPOAuthManager
from eunice.foundation.api.server import app
from eunice.foundation.config.manager import FeatureSettings, Settings


def _write_fake_google_keys(path: Path) -> None:
    path.write_text(
        json.dumps(
            {
                "installed": {
                    "client_id": "test-client-id.apps.googleusercontent.com",
                    "client_secret": "test-secret",
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "redirect_uris": ["http://localhost"],
                }
            }
        ),
        encoding="utf-8",
    )


@pytest.mark.asyncio
async def test_gmail_mcp_oauth_manager_flow_and_status(tmp_path: Path):
    creds_file = tmp_path / "gmail_credentials.json"
    token_file = tmp_path / "gmail_mcp_credentials.json"
    _write_fake_google_keys(creds_file)

    mgr = GmailMCPOAuthManager(
        credentials_path=str(creds_file),
        token_path=str(token_file),
        redirect_uri="http://127.0.0.1:8000/api/mcp/gmail/callback",
    )
    assert mgr.is_configured() is True
    assert mgr.has_token() is False

    auth_url = await mgr.build_authorize_url()
    assert "accounts.google.com/o/oauth2/auth" in auth_url
    state_data = json.loads(Path(mgr.state_path).read_text(encoding="utf-8"))
    state = next(iter(state_data.keys()))

    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.json.return_value = {
        "access_token": "ya29.fake-access",
        "refresh_token": "1//fake-refresh",
        "expires_in": 3600,
        "scope": "https://www.googleapis.com/auth/gmail.modify",
        "token_type": "Bearer",
    }

    with patch("httpx.AsyncClient.post", AsyncMock(return_value=fake_resp)):
        tok = await mgr.exchange_code(code="auth-code-123", state=state)

    assert tok["access_token"] == "ya29.fake-access"
    assert tok["refresh_token"] == "1//fake-refresh"
    assert mgr.has_token() is True
    status = mgr.status()
    assert status["connected"] is True
    assert status["token_valid"] is True
    assert mgr.disconnect() is True
    assert mgr.has_token() is False


@pytest.mark.asyncio
async def test_gmail_mcp_connector_actions_and_critical_send(tmp_path: Path):
    creds_file = tmp_path / "gmail_credentials.json"
    token_file = tmp_path / "gmail_mcp_credentials.json"
    _write_fake_google_keys(creds_file)

    auth = GmailMCPOAuthManager(credentials_path=str(creds_file), token_path=str(token_file))
    calls = []

    async def fake_runner(tool_name, arguments):
        calls.append((tool_name, arguments))
        if tool_name == "__list_tools__":
            return [{"name": "search_emails", "description": "Search", "inputSchema": {}}]
        return {"ok": True, "tool": tool_name, "args": arguments}

    client = GmailMCPClient(auth=auth, custom_runner=fake_runner)
    connector = GmailMCPConnector(auth=auth, client=client)

    # Without token, pre_execute_check blocks gracefully
    assert "not authorized" in (connector.pre_execute_check() or "").lower()

    # Write fake token and verify actions
    token_file.write_text(json.dumps({"access_token": "tok", "refresh_token": "ref", "expiry_date": 9999999999999}), encoding="utf-8")
    assert connector.pre_execute_check() is None
    caps = {c["action"]: c for c in connector.get_capabilities()}
    assert caps["send_email"]["risk_level"] == RiskLevel.CRITICAL
    assert caps["list_unread"]["risk_level"] == RiskLevel.SAFE

    res_unread = await connector.execute(action="list_unread", parameters={"limit": 3})
    assert res_unread.success is True
    assert calls[-1] == ("search_emails", {"query": "is:unread", "maxResults": 3})

    res_send = await connector.execute(
        action="send_email",
        parameters={
            "to": "a@example.com, b@example.com",
            "subject": "Hello",
            "body": "World",
            "cc": [],
            "bcc": [],
            "attachments": [],
        },
    )
    assert res_send.success is True
    assert calls[-1][0] == "send_email"
    assert calls[-1][1]["to"] == ["a@example.com", "b@example.com"]
    assert "cc" not in calls[-1][1]
    assert "bcc" not in calls[-1][1]


@pytest.mark.asyncio
async def test_gmail_mcp_parses_text_blocks_empty_results_and_chaining(tmp_path: Path):
    creds_file = tmp_path / "gmail_credentials.json"
    token_file = tmp_path / "gmail_mcp_credentials.json"
    _write_fake_google_keys(creds_file)
    token_file.write_text(json.dumps({"access_token": "tok", "refresh_token": "ref", "expiry_date": 9999999999999}), encoding="utf-8")

    auth = GmailMCPOAuthManager(credentials_path=str(creds_file), token_path=str(token_file))

    async def fake_runner(tool_name, arguments):
        if tool_name == "search_emails" and arguments.get("query") == "in:inbox":
            return {
                "text": (
                    "ID: 1a296e515121bb1d\n"
                    "Subject: Test Email\n"
                    "From: Alice <alice@example.com>\n"
                    "Date: Sun, 20 Dec 2026 20:37:06 -0800\n"
                )
            }
        if tool_name == "search_emails":
            return {"text": ""}
        if tool_name == "read_email":
            return {"text": "Thread ID: 1a296e515121bb1d\nSubject: Test Email\n\nHello body text."}
        return {}

    connector = GmailMCPConnector(auth=auth, client=GmailMCPClient(auth=auth, custom_runner=fake_runner))

    # Empty text content extracts cleanly as {"text": ""} -> []
    empty_extracted = GmailMCPClient._extract_call_result(
        SimpleNamespace(isError=False, content=[SimpleNamespace(type="text", text="")]),
        "search_emails",
    )
    assert empty_extracted == {"text": ""}

    # Natural phrase normalizes to in:inbox and returns structured list for {{step_1.output[0].id}}
    res_search = await connector.execute(action="search", parameters={"query": "last email", "limit": 2})
    assert res_search.success is True
    assert isinstance(res_search.output, list) and res_search.output[0]["id"] == "1a296e515121bb1d"

    resolved = resolve_step_parameters({"message_id": "{{step_1.output[0].id}}"}, {1: res_search.output})
    res_read = await connector.execute(action="get_email", parameters=resolved)
    assert res_read.success is True
    assert res_read.output["subject"] == "Test Email"
    assert "Hello body text." in res_read.output["body"]


@pytest.mark.asyncio
async def test_gmail_audit_error_detection_security_guards_and_refresh_cleanup(tmp_path: Path):
    creds_file = tmp_path / "gmail_credentials.json"
    token_file = tmp_path / "gmail_mcp_credentials.json"
    _write_fake_google_keys(creds_file)
    token_file.write_text(
        json.dumps({"access_token": "expired", "refresh_token": "bad-ref", "expiry_date": 1}),
        encoding="utf-8",
    )

    auth = GmailMCPOAuthManager(credentials_path=str(creds_file), token_path=str(token_file))

    # 1. invalid_grant on refresh purges stale token so status reflects disconnection
    bad_resp = MagicMock()
    bad_resp.status_code = 400
    bad_resp.text = '{"error":"invalid_grant"}'
    with patch("httpx.AsyncClient.post", AsyncMock(return_value=bad_resp)):
        with pytest.raises(RuntimeError, match="re-authorize"):
            await auth.refresh_if_needed()
    assert auth.has_token() is False

    # 2. TextContent starting with "Error:" must raise instead of returning success=True
    with pytest.raises(RuntimeError, match="Recipient address required"):
        GmailMCPClient._extract_call_result(
            SimpleNamespace(isError=False, content=[SimpleNamespace(type="text", text="Error: Recipient address required")]),
            "send_email",
        )

    # 3. RiskEvaluator escalates gmail.call_tool for send_email/delete_email/batch_delete_emails to CRITICAL
    assert RiskEvaluator.evaluate(
        StepAction(tool_name="gmail", action="call_tool", parameters={"tool_name": "send_email"})
    ) == RiskLevel.CRITICAL
    assert RiskEvaluator.evaluate(
        StepAction(tool_name="gmail", action="call_tool", parameters={"tool_name": "delete_email"})
    ) == RiskLevel.CRITICAL
    assert RiskEvaluator.evaluate(
        StepAction(tool_name="gmail", action="call_tool", parameters={"tool_name": "list_email_labels"})
    ) == RiskLevel.ELEVATED

    # 4. Path guard blocks sensitive attachment read (.env) & unsafe download savePath, while normalizing call_tool recipients
    token_file.write_text(
        json.dumps({"access_token": "tok", "refresh_token": "ref", "expiry_date": 9999999999999}),
        encoding="utf-8",
    )
    calls = []

    async def fake_runner(tool_name, arguments):
        calls.append((tool_name, arguments))
        return {"text": "Email draft created successfully with ID: r-12345"}

    conn = GmailMCPConnector(auth=auth, client=GmailMCPClient(auth=auth, custom_runner=fake_runner))
    eunice_env = Path(__file__).resolve().parents[1] / ".env"
    if eunice_env.exists():
        blocked_att = await conn.execute(
            "create_draft",
            {"to": "a@example.com", "subject": "Secret", "body": "Hi", "attachments": [str(eunice_env)]},
        )
        assert blocked_att.success is False

    blocked_dl = await conn.execute(
        "call_tool",
        {"tool_name": "download_attachment", "arguments": {"messageId": "m1", "attachmentId": "a1", "savePath": "C:\\"}},
    )
    assert blocked_dl.success is False

    # Normal draft extracts ID + status cleanly and call_tool normalizes string recipients
    ok_draft = await conn.execute("call_tool", {"tool_name": "draft_email", "arguments": {"to": "a@b.com, c@d.com", "subject": "Hi", "body": "Body"}})
    assert ok_draft.success is True
    assert calls[-1][1]["to"] == ["a@b.com", "c@d.com"]
    ok_direct = await conn.execute("create_draft", {"to": "a@b.com", "subject": "Hi", "body": "Body"})
    assert ok_direct.success is True
    assert ok_direct.output["id"] == "r-12345"
    assert ok_direct.output["status"] == "drafted"


def test_loader_registers_external_gmail_mcp_by_default():
    reg = ConnectorRegistry()
    cfg = Settings(features=FeatureSettings(enable_gmail=True, enable_gmail_mcp=True))
    load_default_connectors(reg, cfg)
    gmail = reg.get("gmail")
    assert isinstance(gmail, GmailMCPConnector)


def test_gmail_mcp_routes_status_and_disconnect(tmp_path: Path):
    creds_file = tmp_path / "gmail_credentials.json"
    token_file = tmp_path / "gmail_mcp_credentials.json"
    _write_fake_google_keys(creds_file)
    auth = GmailMCPOAuthManager(credentials_path=str(creds_file), token_path=str(token_file))

    client = TestClient(app)
    with patch("eunice.foundation.api.routes_mcp._get_gmail_auth", return_value=auth):
        resp = client.get("/api/mcp/gmail/status")
        assert resp.status_code == 200
        body = resp.json()
        assert body["configured"] is True
        assert body["connected"] is False

        disc = client.post("/api/mcp/gmail/disconnect")
        assert disc.status_code == 200
        assert disc.json()["status"] == "disconnected"


@pytest.mark.asyncio
async def test_canva_generate_design_polls_async_job():
    fake_auth = MagicMock()
    fake_auth.is_configured.return_value = True
    fake_auth.has_token.return_value = True

    call_log = []

    class FakeCanvaClient:
        async def list_tools(self, force_refresh: bool = False):
            return [
                {
                    "name": "create-design",
                    "inputSchema": {"properties": {"brief": {"type": "string"}, "user_intent": {"type": "string"}}},
                },
                {
                    "name": "get-create-design-async-job",
                    "inputSchema": {
                        "properties": {
                            "job_id": {"type": "string"},
                            "continuation_token": {"type": "string"},
                            "user_intent": {"type": "string"},
                        }
                    },
                },
            ]

        async def call_tool(self, tool_name: str, arguments: dict):
            call_log.append((tool_name, arguments))
            if tool_name == "create-design":
                return {"tool": "create-design", "data": {"status": "in_progress", "job_id": "job-1", "continuation_token": "tok-1"}}
            return {
                "tool": "get-create-design-async-job",
                "data": {"status": "success", "designs": [{"design_id": "D1234567890", "edit_url": "https://canva.com/design/D1234567890"}]},
            }

    conn = CanvaMCPConnector(auth=fake_auth, client=FakeCanvaClient())  # type: ignore[arg-type]
    with patch("eunice.execution.mcp.canva.connector.asyncio.sleep", AsyncMock()):
        res = await conn.execute(action="generate_design", parameters={"prompt": "SPATIALOS poster"})

    assert res.success is True
    assert call_log[0][0] == "create-design"
    assert call_log[1][0] == "get-create-design-async-job"
    assert res.output["status"] == "success"
    assert res.output["designs"][0]["design_id"] == "D1234567890"


@pytest.mark.asyncio
async def test_canva_get_design_falls_back_to_search_on_title():
    fake_auth = MagicMock()
    fake_auth.is_configured.return_value = True
    fake_auth.has_token.return_value = True

    class FakeCanvaClient:
        async def list_tools(self, force_refresh: bool = False):
            return [
                {"name": "search-designs", "inputSchema": {"properties": {"query": {"type": "string"}, "user_intent": {"type": "string"}}}},
                {"name": "read-design", "inputSchema": {"properties": {"design_id": {"type": "string"}}}},
            ]

        async def call_tool(self, tool_name: str, arguments: dict):
            assert tool_name == "search-designs"
            return {"tool": "search-designs", "data": {"items": [{"design_id": "DAHe8Byew0M", "title": "spatialos poster"}]}}

    conn = CanvaMCPConnector(auth=fake_auth, client=FakeCanvaClient())  # type: ignore[arg-type]
    res = await conn.execute(action="get_design", parameters={"design_id": "spatialos"})
    assert res.success is True
    assert res.output["designs"][0]["design_id"] == "DAHe8Byew0M"
