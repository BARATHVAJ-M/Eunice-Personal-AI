"""MCP Server OAuth2 PKCE & Connection Endpoints (Canva MCP)."""
from html import escape
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import HTMLResponse, RedirectResponse

from eunice.execution.core.registry import connector_registry
from eunice.execution.mcp.canva import CanvaMCPConnector, CanvaOAuthManager
from eunice.execution.mcp.gmail import GmailMCPConnector, GmailMCPOAuthManager
from eunice.foundation.config import settings

router = APIRouter(tags=["MCP Integrations"])


def _get_canva_auth() -> CanvaOAuthManager:
    existing = connector_registry.get("canva")
    if isinstance(existing, CanvaMCPConnector):
        return existing.auth
    return CanvaOAuthManager()


def _get_gmail_auth() -> GmailMCPOAuthManager:
    existing = connector_registry.get("gmail")
    if isinstance(existing, GmailMCPConnector):
        return existing.auth
    return GmailMCPOAuthManager()


def _oauth_html_page(title: str, message: str, is_error: bool = False) -> HTMLResponse:
    accent = "#f87171" if is_error else "#22c55e"
    safe_title = escape(title)
    safe_msg = escape(message)
    body = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>{safe_title}</title>
  <style>
    body {{
      margin: 0; font-family: system-ui, -apple-system, sans-serif;
      background: #050a07; color: #e5f5ec; display: grid; place-items: center; min-height: 100vh;
    }}
    .card {{
      max-width: 460px; padding: 28px; border-radius: 14px;
      background: #0c1711; border: 1px solid {accent}; text-align: center;
    }}
    h1 {{ margin: 0 0 12px; font-size: 20px; color: {accent}; }}
    p {{ margin: 0 0 18px; line-height: 1.5; color: #b7d5c3; font-size: 14px; }}
    a {{
      display: inline-block; padding: 9px 18px; border-radius: 8px;
      background: #22c55e; color: #05130a; text-decoration: none; font-weight: 700; font-size: 14px;
    }}
  </style>
</head>
<body>
  <div class="card">
    <h1>{safe_title}</h1>
    <p>{safe_msg}</p>
    <a href="/">Return to EUNICE</a>
  </div>
</body>
</html>"""
    return HTMLResponse(content=body, status_code=400 if is_error else 200)


@router.get("/mcp/canva/status")
async def canva_mcp_status():
    """Returns Canva MCP configuration and OAuth connection readiness (never exposes secrets)."""
    auth = _get_canva_auth()
    data = auth.status()
    data["enabled_in_registry"] = connector_registry.get("canva") is not None
    return data


@router.get("/mcp/canva/login")
async def canva_mcp_login():
    """Redirects user browser to Canva's OAuth 2.0 PKCE consent screen."""
    auth = _get_canva_auth()
    try:
        url = await auth.build_authorize_url()
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return RedirectResponse(url=url, status_code=302)


@router.get("/mcp/canva/callback")
async def canva_mcp_callback(
    code: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    error: Optional[str] = Query(default=None),
    error_description: Optional[str] = Query(default=None),
):
    """Handles OAuth 2.0 PKCE callback from Canva and stores the user token locally."""
    if error:
        desc = error_description or error
        return _oauth_html_page("Canva Connection Cancelled", f"Canva authorization returned: {desc}", is_error=True)

    if not code or not state:
        return _oauth_html_page(
            "Invalid Canva Callback",
            "Missing authorization code or state parameter. Start login again from EUNICE.",
            is_error=True,
        )

    auth = _get_canva_auth()
    try:
        await auth.exchange_code(code=code, state=state)
        existing = connector_registry.get("canva")
        if isinstance(existing, CanvaMCPConnector):
            existing.client._tools_cache = None
    except Exception as exc:
        return _oauth_html_page(
            "Canva Authorization Failed",
            settings.mask_secret(str(exc)),
            is_error=True,
        )

    return _oauth_html_page(
        "Canva MCP Connected",
        "Your Canva account is now authorized for EUNICE. You can close this tab or return to EUNICE.",
        is_error=False,
    )


@router.post("/mcp/canva/disconnect")
async def canva_mcp_disconnect():
    """Clears stored local Canva OAuth tokens."""
    auth = _get_canva_auth()
    removed = auth.disconnect()
    existing = connector_registry.get("canva")
    if isinstance(existing, CanvaMCPConnector):
        existing.client._session_id = None
        existing.client._initialized = False
        existing.client._tools_cache = None
    return {"status": "disconnected", "token_removed": removed}


@router.get("/mcp/gmail/status")
async def gmail_mcp_status():
    """Returns External Gmail MCP configuration and OAuth connection readiness."""
    auth = _get_gmail_auth()
    data = auth.status()
    existing = connector_registry.get("gmail")
    data["enabled_in_registry"] = existing is not None
    data["mcp_mode"] = isinstance(existing, GmailMCPConnector)
    return data


@router.get("/mcp/gmail/login")
async def gmail_mcp_login():
    """Redirects user browser to Google's OAuth 2.0 consent screen for External Gmail MCP."""
    auth = _get_gmail_auth()
    try:
        url = await auth.build_authorize_url()
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return RedirectResponse(url=url, status_code=302)


@router.get("/mcp/gmail/callback")
async def gmail_mcp_callback(
    code: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    error: Optional[str] = Query(default=None),
    error_description: Optional[str] = Query(default=None),
):
    """Handles OAuth 2.0 callback from Google and saves the External Gmail MCP token."""
    if error:
        desc = error_description or error
        return _oauth_html_page("Gmail Connection Cancelled", f"Google authorization returned: {desc}", is_error=True)

    if not code or not state:
        return _oauth_html_page(
            "Invalid Gmail Callback",
            "Missing authorization code or state parameter. Start login again from EUNICE.",
            is_error=True,
        )

    auth = _get_gmail_auth()
    try:
        await auth.exchange_code(code=code, state=state)
        existing = connector_registry.get("gmail")
        if isinstance(existing, GmailMCPConnector):
            existing.client._tools_cache = None
    except Exception as exc:
        return _oauth_html_page(
            "Gmail Authorization Failed",
            settings.mask_secret(str(exc)),
            is_error=True,
        )

    return _oauth_html_page(
        "Gmail MCP Connected",
        "Your Gmail account is now authorized for EUNICE's external Gmail MCP server. You can close this tab or return to EUNICE.",
        is_error=False,
    )


@router.post("/mcp/gmail/disconnect")
async def gmail_mcp_disconnect():
    """Clears stored local External Gmail MCP OAuth tokens."""
    auth = _get_gmail_auth()
    removed = auth.disconnect()
    existing = connector_registry.get("gmail")
    if isinstance(existing, GmailMCPConnector):
        existing.client._tools_cache = None
    return {"status": "disconnected", "token_removed": removed}


def _build_canva_catalog_entry() -> dict:
    auth = _get_canva_auth()
    st = auth.status()
    existing = connector_registry.get("canva")
    tools_cache = existing.client._tools_cache if isinstance(existing, CanvaMCPConnector) else None
    return {
        "id": "canva",
        "name": "Canva MCP",
        "category": "Design & Content",
        "description": "Search designs, generate posters/layouts, and export files in Canva.",
        "transport": "remote_http",
        "auth_type": "oauth2_pkce",
        "configured": bool(st.get("configured")),
        "connected": bool(st.get("connected")),
        "token_valid": bool(st.get("token_valid")),
        "enabled_in_registry": existing is not None,
        "login_path": st.get("login_path") or "/api/mcp/canva/login",
        "disconnect_path": "/api/mcp/canva/disconnect",
        "redirect_uri": st.get("redirect_uri") or "",
        "scopes": list(st.get("scopes") or []),
        "tools_count": len(tools_cache) if isinstance(tools_cache, list) else None,
        "setup_hint": (
            "Set CANVA_CLIENT_ID, CANVA_CLIENT_SECRET, and CANVA_REDIRECT_URI "
            "in eunice/.env and restart EUNICE."
        ),
    }


def _build_gmail_catalog_entry() -> dict:
    auth = _get_gmail_auth()
    st = auth.status()
    existing = connector_registry.get("gmail")
    tools_cache = existing.client._tools_cache if isinstance(existing, GmailMCPConnector) else None
    return {
        "id": "gmail",
        "name": "Gmail MCP",
        "category": "Communication",
        "description": "Read inbox messages, search threads, create drafts, and send emails.",
        "transport": "stdio",
        "auth_type": "oauth2",
        "configured": bool(st.get("configured")),
        "connected": bool(st.get("connected")),
        "token_valid": bool(st.get("token_valid")),
        "enabled_in_registry": existing is not None,
        "login_path": "/api/mcp/gmail/login",
        "disconnect_path": "/api/mcp/gmail/disconnect",
        "redirect_uri": st.get("redirect_uri") or "",
        "scopes": list(st.get("scopes") or []),
        "tools_count": len(tools_cache) if isinstance(tools_cache, list) else None,
        "setup_hint": (
            "Save Google Cloud Desktop OAuth credentials JSON at "
            "eunice/storage/secrets/gmail_credentials.json."
        ),
    }


@router.get("/mcp/servers")
async def list_mcp_servers():
    """Returns a unified catalog of all MCP integrations and their live connection state."""
    return {
        "servers": [
            _build_canva_catalog_entry(),
            _build_gmail_catalog_entry(),
        ]
    }


@router.get("/mcp/servers/{server_id}/tools")
async def list_mcp_server_tools(server_id: str, refresh: bool = Query(default=False)):
    """Lists exposed tools for a connected MCP server."""
    sid = server_id.strip().lower()
    if sid not in {"canva", "gmail"}:
        raise HTTPException(status_code=404, detail=f"Unknown MCP server '{server_id}'.")

    connector = connector_registry.get(sid)
    if connector is None:
        return {"server_id": sid, "tools": [], "detail": f"{sid} connector is disabled in registry."}

    err = connector.pre_execute_check()
    if err:
        raise HTTPException(status_code=400, detail=err)

    client = getattr(connector, "client", None)
    if client is None:
        return {"server_id": sid, "tools": []}
    if refresh and hasattr(client, "_tools_cache"):
        client._tools_cache = None

    try:
        raw_tools = await client.list_tools()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=settings.mask_secret(str(exc)))

    normalized = [
        {
            "name": str(t.get("name", "")),
            "description": str(t.get("description", "")),
        }
        for t in (raw_tools or [])
        if isinstance(t, dict) and t.get("name")
    ]
    return {"server_id": sid, "tools": normalized, "count": len(normalized)}


@router.post("/mcp/servers/{server_id}/disconnect")
async def disconnect_mcp_server(server_id: str):
    """Unified disconnect endpoint for any registered MCP integration."""
    sid = server_id.strip().lower()
    if sid == "canva":
        return await canva_mcp_disconnect()
    if sid == "gmail":
        return await gmail_mcp_disconnect()
    raise HTTPException(status_code=404, detail=f"Unknown MCP server '{server_id}'.")
