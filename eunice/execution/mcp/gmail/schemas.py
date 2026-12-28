"""Pydantic input schemas for EUNICE's External Gmail MCP Connector."""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator


class ListUnreadInput(BaseModel):
    limit: int = Field(default=5, ge=1, le=25, description="Maximum unread emails to retrieve.")


class SearchEmailsInput(BaseModel):
    query: str = Field(
        default="in:inbox",
        description="Gmail search syntax ('in:inbox' for latest inbox emails, 'is:unread', 'from:alice').",
    )
    limit: int = Field(default=5, ge=1, le=25, description="Maximum matching emails to retrieve.")

    @field_validator("query", mode="before")
    @classmethod
    def _coerce_query(cls, v: Any) -> str:
        s = "" if v is None else str(v).strip()
        return s or "in:inbox"


class GetEmailInput(BaseModel):
    message_id: Any = Field(..., description="Gmail message ID string (or dict containing 'id'/'message_id').")


class EmailComposeInput(BaseModel):
    to: str = Field(..., min_length=3, description="Recipient email address (comma-separated for multiple).")
    subject: str = Field(..., min_length=1, description="Email subject line.")
    body: str = Field(..., min_length=1, description="Plain-text email body.")
    cc: Optional[str] = Field(default=None, description="Optional comma-separated CC recipients.")
    bcc: Optional[str] = Field(default=None, description="Optional comma-separated BCC recipients.")
    thread_id: Optional[str] = Field(default=None, description="Optional Gmail thread ID when replying.")
    attachments: Optional[List[str]] = Field(default=None, description="Optional list of local file paths to attach.")

    @field_validator("to", mode="before")
    @classmethod
    def _coerce_to(cls, v: Any) -> str:
        if isinstance(v, (list, tuple)):
            return ", ".join(str(x).strip() for x in v if str(x).strip())
        return str(v or "").strip()

    @field_validator("cc", "bcc", "thread_id", mode="before")
    @classmethod
    def _coerce_optional_str(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        if isinstance(v, (list, tuple)):
            joined = ", ".join(str(x).strip() for x in v if str(x).strip())
            return joined or None
        s = str(v).strip()
        return s or None

    @field_validator("attachments", mode="before")
    @classmethod
    def _coerce_attachments(cls, v: Any) -> Optional[List[str]]:
        if not v:
            return None
        if isinstance(v, str):
            s = v.strip()
            return [s] if s else None
        if isinstance(v, (list, tuple)):
            items = [str(x).strip() for x in v if str(x).strip()]
            return items or None
        return None


class ListGmailToolsInput(BaseModel):
    refresh: bool = Field(default=False, description="Force refresh tool schema cache from external Gmail MCP server.")


class CallGmailToolInput(BaseModel):
    tool_name: str = Field(..., min_length=1, description="Exact tool name on the external Gmail MCP server.")
    arguments: Dict[str, Any] = Field(default_factory=dict, description="JSON argument object for the tool.")

    @field_validator("tool_name", mode="before")
    @classmethod
    def _coerce_tool_name(cls, v: Any) -> str:
        s = "" if v is None else str(v).strip()
        if not s:
            raise ValueError("'tool_name' must not be empty.")
        return s

    @field_validator("arguments", mode="before")
    @classmethod
    def _coerce_arguments(cls, v: Any) -> Dict[str, Any]:
        return v if isinstance(v, dict) else {}
