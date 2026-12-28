"""External Gmail MCP App Connector for EUNICE (stdio MCP over Google OAuth2)."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from eunice.core.schemas.contracts import RiskLevel
from eunice.execution.core.base import ActionSpec, DeclarativeConnector
from eunice.foundation.config import settings
from eunice.foundation.security.path_guard import validate_safe_path
from .auth import GmailMCPOAuthManager
from .client import GmailMCPClient
from .schemas import (
    CallGmailToolInput,
    EmailComposeInput,
    GetEmailInput,
    ListGmailToolsInput,
    ListUnreadInput,
    SearchEmailsInput,
)


def _split_recipients(raw: Optional[str]) -> List[str]:
    if not raw:
        return []
    return [part.strip() for part in re.split(r"[,;]+", raw) if part.strip()]


_NATURAL_INBOX_QUERIES = frozenset({
    "",
    "all",
    "inbox",
    "latest",
    "last",
    "recent",
    "email",
    "emails",
    "gmail",
    "gmails",
    "last email",
    "last gmail",
    "latest email",
    "latest gmail",
    "recent email",
    "recent emails",
    "my emails",
    "my gmails",
})
_NATURAL_UNREAD_QUERIES = frozenset({"unread", "unread email", "unread emails", "new", "new emails"})


def _normalize_search_query(raw_query: str) -> str:
    cleaned = " ".join((raw_query or "").strip().split())
    lowered = cleaned.lower()
    if lowered in _NATURAL_INBOX_QUERIES:
        return "in:inbox"
    if lowered in _NATURAL_UNREAD_QUERIES:
        return "is:unread"
    return re.sub(r"\b(from|to|subject|label|is|has|in):\s+", r"\1:", cleaned, flags=re.IGNORECASE)


def _parse_search_text(text: str) -> List[Dict[str, str]]:
    """Parses @gongrzhe/server-gmail-autoauth-mcp search_emails text blocks into structured dicts."""
    stripped = (text or "").strip()
    if not stripped:
        return []
    items: List[Dict[str, str]] = []
    for block in re.split(r"\n\s*\n", stripped):
        entry: Dict[str, str] = {}
        for line in block.splitlines():
            m = re.match(r"^(ID|Subject|From|Date)\s*:\s*(.*)$", line.strip(), re.IGNORECASE)
            if not m:
                continue
            key = m.group(1).lower()
            val = m.group(2).strip()
            entry[key] = val
        if entry.get("id"):
            entry["message_id"] = entry["id"]
            items.append(entry)
    return items


def _parse_read_email_text(text: str, message_id: str) -> Dict[str, Any]:
    """Parses @gongrzhe/server-gmail-autoauth-mcp read_email output into structured metadata + body."""
    raw = (text or "").replace("\r\n", "\n")
    parts = raw.split("\n\n", 1)
    header_block = parts[0] if parts else ""
    body_text = parts[1].strip() if len(parts) > 1 else ""
    parsed: Dict[str, Any] = {"id": message_id, "message_id": message_id}
    for line in header_block.splitlines():
        m = re.match(r"^(Thread ID|Subject|From|To|Date)\s*:\s*(.*)$", line.strip(), re.IGNORECASE)
        if m:
            key = m.group(1).lower().replace(" ", "_")
            parsed[key] = m.group(2).strip()
    parsed["body"] = body_text or raw
    return parsed


class GmailMCPConnector(DeclarativeConnector):
    """Connects EUNICE's 'gmail' tool to the external Gmail MCP server (@gongrzhe/server-gmail-autoauth-mcp)."""

    def __init__(
        self,
        auth: Optional[GmailMCPOAuthManager] = None,
        client: Optional[GmailMCPClient] = None,
    ):
        self.auth = auth or GmailMCPOAuthManager()
        self.client = client or GmailMCPClient(auth=self.auth)
        super().__init__({
            "list_unread": ActionSpec(
                schema=ListUnreadInput,
                handler=self._list_unread,
                risk_level=RiskLevel.SAFE,
                description="Lists latest unread emails as [{'id', 'message_id', 'subject', 'from', 'date'}].",
                is_async=True,
            ),
            "search": ActionSpec(
                schema=SearchEmailsInput,
                handler=self._search,
                risk_level=RiskLevel.SAFE,
                description=(
                    "Searches Gmail (use 'in:inbox' for latest/all emails, 'is:unread', or 'from:name'). "
                    "Returns [{'id', 'message_id', 'subject', 'from', 'date'}]."
                ),
                is_async=True,
            ),
            "get_email": ActionSpec(
                schema=GetEmailInput,
                handler=self._get_email,
                risk_level=RiskLevel.SAFE,
                description="Reads full email content by message_id (e.g., '{{step_1.output[0].id}}').",
                is_async=True,
            ),
            "create_draft": ActionSpec(
                schema=EmailComposeInput,
                handler=self._create_draft,
                risk_level=RiskLevel.SAFE,
                description="Creates a Gmail draft via external Gmail MCP without sending it.",
                is_async=True,
            ),
            "send_email": ActionSpec(
                schema=EmailComposeInput,
                handler=self._send_email,
                risk_level=RiskLevel.CRITICAL,
                description="Directly sends an email via external Gmail MCP (requires human confirmation).",
                is_async=True,
            ),
            "list_tools": ActionSpec(
                schema=ListGmailToolsInput,
                handler=self._list_tools,
                risk_level=RiskLevel.SAFE,
                description="Lists live tools exposed by the external Gmail MCP server.",
                is_async=True,
            ),
            "call_tool": ActionSpec(
                schema=CallGmailToolInput,
                handler=self._call_tool,
                risk_level=RiskLevel.ELEVATED,
                description="Calls any live Gmail MCP tool by exact name with JSON arguments.",
                is_async=True,
            ),
        })

    @property
    def name(self) -> str:
        return "gmail"

    @property
    def description(self) -> str:
        return "Manages Gmail via external Gmail MCP (search/list_unread -> get_email -> draft/send)."

    def pre_execute_check(self) -> Optional[str]:
        if not self.auth.is_configured():
            return (
                "Gmail OAuth credentials file is missing. Place your Google Desktop OAuth JSON at "
                f"'{self.auth.credentials_path}' or set GMAIL_CREDENTIALS_PATH in .env."
            )
        if not self.auth.has_token():
            return (
                "Gmail MCP account is not authorized yet. Click 'Connect Gmail MCP' in the sidebar "
                "or open http://127.0.0.1:8000/api/mcp/gmail/login to connect your Gmail account."
            )
        return None

    def format_error(self, exc: Exception) -> str:
        return f"Gmail MCP Error: {settings.mask_secret(str(exc))}"

    @staticmethod
    def _format_search_response(res: Dict[str, Any]) -> Any:
        if isinstance(res.get("result"), list):
            return res["result"]
        if isinstance(res.get("emails"), list):
            return res["emails"]
        if "text" in res:
            return _parse_search_text(str(res.get("text") or ""))
        return res

    async def _list_unread(self, params: ListUnreadInput) -> Any:
        res = await self.client.call_tool(
            "search_emails",
            {"query": "is:unread", "maxResults": params.limit},
        )
        return self._format_search_response(res)

    async def _search(self, params: SearchEmailsInput) -> Any:
        norm_query = _normalize_search_query(params.query)
        res = await self.client.call_tool(
            "search_emails",
            {"query": norm_query, "maxResults": params.limit},
        )
        return self._format_search_response(res)

    async def _get_email(self, params: GetEmailInput) -> Dict[str, Any]:
        raw_id = params.message_id
        if isinstance(raw_id, dict):
            msg_id = str(raw_id.get("id") or raw_id.get("message_id") or "").strip()
        elif isinstance(raw_id, list) and raw_id and isinstance(raw_id[0], dict):
            msg_id = str(raw_id[0].get("id") or raw_id[0].get("message_id") or "").strip()
        else:
            msg_id = str(raw_id or "").strip()
        if not msg_id:
            raise ValueError("No email message_id available to read (prior search returned 0 emails).")
        res = await self.client.call_tool("read_email", {"messageId": msg_id})
        if "text" in res:
            return _parse_read_email_text(str(res["text"]), msg_id)
        return res

    @staticmethod
    def _compose_args(params: EmailComposeInput) -> Dict[str, Any]:
        recipients = _split_recipients(params.to)
        if not recipients:
            raise ValueError("At least one valid recipient email address is required.")
        args: Dict[str, Any] = {
            "to": recipients,
            "subject": params.subject,
            "body": params.body,
        }
        cc_list = _split_recipients(params.cc)
        bcc_list = _split_recipients(params.bcc)
        if cc_list:
            args["cc"] = cc_list
        if bcc_list:
            args["bcc"] = bcc_list
        if params.thread_id:
            args["threadId"] = params.thread_id
        if params.attachments:
            args["attachments"] = [
                str(validate_safe_path(att, write_access=False))
                for att in params.attachments
            ]
        return args

    @staticmethod
    def _format_compose_response(res: Dict[str, Any], action_label: str) -> Dict[str, Any]:
        out = dict(res)
        text = str(res.get("text") or "")
        m = re.search(r"ID\s*:\s*([^\s]+)", text, re.IGNORECASE)
        if m:
            out["id"] = m.group(1).strip()
        out.setdefault("status", action_label)
        return out

    async def _create_draft(self, params: EmailComposeInput) -> Dict[str, Any]:
        res = await self.client.call_tool("draft_email", self._compose_args(params))
        return self._format_compose_response(res, "drafted")

    async def _send_email(self, params: EmailComposeInput) -> Dict[str, Any]:
        res = await self.client.call_tool("send_email", self._compose_args(params))
        return self._format_compose_response(res, "sent")

    async def _list_tools(self, params: ListGmailToolsInput) -> Dict[str, Any]:
        tools = await self.client.list_tools(force_refresh=params.refresh)
        return {
            "count": len(tools),
            "tools": [
                {
                    "name": t.get("name"),
                    "description": str(t.get("description") or "")[:180],
                }
                for t in tools
            ],
        }

    async def _call_tool(self, params: CallGmailToolInput) -> Dict[str, Any]:
        tool_name = params.tool_name.strip()
        args = dict(params.arguments or {})
        if tool_name in ("send_email", "draft_email"):
            for key in ("to", "cc", "bcc"):
                if key in args and isinstance(args[key], str):
                    args[key] = _split_recipients(args[key])
                elif key in ("cc", "bcc") and not args.get(key):
                    args.pop(key, None)
            if isinstance(args.get("attachments"), list):
                args["attachments"] = [
                    str(validate_safe_path(str(p), write_access=False))
                    for p in args["attachments"]
                    if str(p).strip()
                ]
        elif tool_name == "download_attachment" and args.get("savePath"):
            args["savePath"] = str(validate_safe_path(str(args["savePath"]), write_access=True))
        return await self.client.call_tool(tool_name, args)
