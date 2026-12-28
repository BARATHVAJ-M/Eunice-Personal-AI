"""Stdio MCP Client for External Gmail MCP Server (@gongrzhe/server-gmail-autoauth-mcp)."""
from __future__ import annotations

import asyncio
import json
import os
import shutil
from typing import Any, Callable, Dict, List, Optional

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from eunice.foundation.config import settings
from .auth import GmailMCPOAuthManager

_DEFAULT_GMAIL_MCP_ARGS = ["-y", "@gongrzhe/server-gmail-autoauth-mcp"]


class GmailMCPClient:
    """Connects EUNICE to the external Gmail MCP server over official MCP stdio transport."""

    def __init__(
        self,
        auth: Optional[GmailMCPOAuthManager] = None,
        command: Optional[str] = None,
        args: Optional[List[str]] = None,
        timeout_seconds: float = 35.0,
        custom_runner: Optional[Callable[[str, Optional[Dict[str, Any]]], Any]] = None,
    ):
        self.auth = auth or GmailMCPOAuthManager()
        self.command = command or shutil.which("npx") or shutil.which("npx.cmd") or "npx"
        self.args = list(args or _DEFAULT_GMAIL_MCP_ARGS)
        self._timeout = float(timeout_seconds)
        self._custom_runner = custom_runner
        self._tools_cache: Optional[List[Dict[str, Any]]] = None
        self._lock = asyncio.Lock()

    def _build_server_params(self) -> StdioServerParameters:
        env = dict(os.environ)
        env["GMAIL_OAUTH_PATH"] = self.auth.credentials_path
        env["GMAIL_CREDENTIALS_PATH"] = self.auth.token_path
        return StdioServerParameters(
            command=self.command,
            args=self.args,
            env=env,
        )

    @staticmethod
    def _normalize_tool(tool_obj: Any) -> Dict[str, Any]:
        schema = getattr(tool_obj, "input_schema", None)
        if schema is None:
            schema = getattr(tool_obj, "inputSchema", None)
        return {
            "name": str(getattr(tool_obj, "name", "")),
            "description": str(getattr(tool_obj, "description", "") or ""),
            "inputSchema": schema if isinstance(schema, dict) else {},
        }

    @staticmethod
    def _extract_call_result(result: Any, tool_name: str) -> Dict[str, Any]:
        is_error = bool(getattr(result, "isError", False))
        contents = getattr(result, "content", None) or []
        texts: List[str] = []
        has_text_item = False
        for item in contents:
            item_type = getattr(item, "type", None) or (item.get("type") if isinstance(item, dict) else None)
            item_text = getattr(item, "text", None)
            if item_text is None and isinstance(item, dict):
                item_text = item.get("text")
            if item_type == "text" and item_text is not None:
                has_text_item = True
                if str(item_text):
                    texts.append(str(item_text))
        combined_text = "\n".join(texts).strip()
        if is_error:
            raise RuntimeError(combined_text or f"Gmail MCP tool '{tool_name}' returned an error.")

        if combined_text:
            if combined_text.startswith("Error:"):
                raise RuntimeError(combined_text)
            try:
                parsed = json.loads(combined_text)
                if isinstance(parsed, dict):
                    return parsed
                return {"result": parsed}
            except json.JSONDecodeError:
                return {"text": combined_text}
        if has_text_item:
            return {"text": ""}
        return {"raw": str(result)}

    async def list_tools(self, force_refresh: bool = False) -> List[Dict[str, Any]]:
        if self._tools_cache is not None and not force_refresh:
            return self._tools_cache

        if self._custom_runner is not None:
            res = await self._custom_runner("__list_tools__", None)
            tools = list(res) if isinstance(res, list) else []
            self._tools_cache = tools
            return tools

        async with self._lock:
            if self._tools_cache is not None and not force_refresh:
                return self._tools_cache
            # Ensure fresh token file on disk if user is already authorized
            if self.auth.has_token():
                await self.auth.refresh_if_needed()

            async def _fetch() -> List[Dict[str, Any]]:
                params = self._build_server_params()
                async with stdio_client(params) as (read_stream, write_stream):
                    async with ClientSession(read_stream, write_stream) as session:
                        await session.initialize()
                        res = await session.list_tools()
                        return [self._normalize_tool(t) for t in getattr(res, "tools", [])]

            tools = await asyncio.wait_for(_fetch(), timeout=self._timeout)
            self._tools_cache = tools
            return tools

    async def call_tool(self, tool_name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if self._custom_runner is not None:
            res = await self._custom_runner(tool_name, arguments or {})
            return res if isinstance(res, dict) else {"result": res}

        async with self._lock:
            await self.auth.refresh_if_needed()

            async def _invoke() -> Dict[str, Any]:
                params = self._build_server_params()
                async with stdio_client(params) as (read_stream, write_stream):
                    async with ClientSession(read_stream, write_stream) as session:
                        await session.initialize()
                        result = await session.call_tool(tool_name, arguments or {})
                        return self._extract_call_result(result, tool_name)

            try:
                return await asyncio.wait_for(_invoke(), timeout=self._timeout)
            except Exception as exc:
                msg = str(exc)
                if "invalid_grant" in msg.lower() or "unauthorized" in msg.lower():
                    await self.auth.refresh_if_needed(force=True)
                    return await asyncio.wait_for(_invoke(), timeout=self._timeout)
                raise RuntimeError(settings.mask_secret(msg)) from exc
