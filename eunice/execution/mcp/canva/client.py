"""Async Streamable HTTP JSON-RPC 2.0 Client for Canva's Remote MCP Server."""
import asyncio
import json
from typing import Any, Dict, List, Optional

import httpx

from eunice.foundation.config import settings
from .auth import CanvaOAuthManager

_MCP_PROTOCOL_VERSION = "2025-03-26"


class CanvaMCPClient:
    """Connects to Canva's official remote MCP server using per-user OAuth2 Bearer tokens."""

    def __init__(self, auth: Optional[CanvaOAuthManager] = None, timeout_seconds: float = 30.0):
        self.auth = auth or CanvaOAuthManager()
        self.mcp_url = self.auth.mcp_url
        self._timeout = float(timeout_seconds)
        self._session_id: Optional[str] = None
        self._initialized: bool = False
        self._tools_cache: Optional[List[Dict[str, Any]]] = None
        self._req_counter = 0
        self._lock = asyncio.Lock()

    def _next_id(self) -> int:
        self._req_counter += 1
        return self._req_counter

    @staticmethod
    def _parse_mcp_response(res: httpx.Response) -> Dict[str, Any]:
        ctype = (res.headers.get("content-type") or "").lower()
        if "text/event-stream" in ctype:
            last_obj: Optional[Dict[str, Any]] = None
            for raw_line in res.text.splitlines():
                line = raw_line.strip()
                if not line.startswith("data:"):
                    continue
                payload_str = line[5:].strip()
                if not payload_str or payload_str == "[DONE]":
                    continue
                try:
                    parsed = json.loads(payload_str)
                    if isinstance(parsed, dict):
                        last_obj = parsed
                except json.JSONDecodeError:
                    continue
            if last_obj is not None:
                return last_obj
            raise RuntimeError("Empty or invalid SSE payload returned by Canva MCP server.")

        try:
            data = res.json()
            if isinstance(data, dict):
                return data
            raise RuntimeError("Unexpected non-object JSON returned by Canva MCP server.")
        except ValueError as exc:
            raise RuntimeError(f"Invalid JSON from Canva MCP server: {exc}") from exc

    async def _send_rpc(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
        is_notification: bool = False,
        force_refresh: bool = False,
    ) -> Optional[Dict[str, Any]]:
        token = await self.auth.get_valid_access_token(force_refresh=force_refresh)
        headers: Dict[str, str] = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id

        body: Dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        if not is_notification:
            body["id"] = self._next_id()

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            res = await client.post(self.mcp_url, json=body, headers=headers)

        if res.status_code == 401 and not force_refresh:
            async with self._lock:
                self._session_id = None
                self._initialized = False
            return await self._send_rpc(method, params=params, is_notification=is_notification, force_refresh=True)

        if res.status_code == 404 and self._session_id and method != "initialize":
            # Session expired on server side; re-initialize once
            async with self._lock:
                self._session_id = None
                self._initialized = False
            await self.ensure_initialized()
            return await self._send_rpc(method, params=params, is_notification=is_notification, force_refresh=force_refresh)

        if "mcp-session-id" in res.headers:
            self._session_id = res.headers["mcp-session-id"]

        if is_notification and res.status_code in (200, 202, 204):
            return None

        if res.status_code >= 400:
            detail = settings.mask_secret(res.text[:300])
            raise RuntimeError(f"Canva MCP HTTP {res.status_code}: {detail}")

        parsed = self._parse_mcp_response(res)
        if "error" in parsed and parsed["error"]:
            err = parsed["error"]
            msg = err.get("message") if isinstance(err, dict) else str(err)
            raise RuntimeError(f"Canva MCP RPC error: {settings.mask_secret(str(msg))}")
        return parsed.get("result")

    async def ensure_initialized(self) -> None:
        if self._initialized:
            return
        async with self._lock:
            if self._initialized:
                return
            await self._send_rpc(
                "initialize",
                params={
                    "protocolVersion": _MCP_PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "EUNICE", "version": "1.0.0"},
                },
            )
            await self._send_rpc("notifications/initialized", params={}, is_notification=True)
            self._initialized = True

    async def list_tools(self, force_refresh: bool = False) -> List[Dict[str, Any]]:
        if self._tools_cache is not None and not force_refresh:
            return self._tools_cache
        await self.ensure_initialized()
        result = await self._send_rpc("tools/list", params={})
        tools = result.get("tools", []) if isinstance(result, dict) else []
        self._tools_cache = [t for t in tools if isinstance(t, dict)]
        return self._tools_cache

    async def call_tool(self, tool_name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        await self.ensure_initialized()
        result = await self._send_rpc(
            "tools/call",
            params={"name": tool_name, "arguments": arguments or {}},
        )
        if not isinstance(result, dict):
            return {"raw": result}

        is_error = bool(result.get("isError", False))
        contents = result.get("content") or []
        texts: List[str] = []
        for item in contents:
            if isinstance(item, dict) and item.get("type") == "text":
                texts.append(str(item.get("text") or ""))
        combined_text = "\n".join(t for t in texts if t).strip()
        if is_error:
            raise RuntimeError(combined_text or f"Canva MCP tool '{tool_name}' returned an error.")

        # Parse JSON text result if Canva returned structured JSON text
        if combined_text:
            try:
                parsed_inner = json.loads(combined_text)
                if isinstance(parsed_inner, (dict, list)):
                    return {"tool": tool_name, "data": parsed_inner}
            except json.JSONDecodeError:
                pass
            return {"tool": tool_name, "text": combined_text}
        return {"tool": tool_name, "result": result}
