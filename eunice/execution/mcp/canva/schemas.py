"""Typed Pydantic input contracts for Canva MCP actions."""
import re
from typing import Any, Dict, Literal, Optional
from pydantic import BaseModel, Field, field_validator

_CANVA_ID_RE = re.compile(r"\b(D[A-Za-z0-9_-]{10})\b")


def extract_canva_design_ref(raw: Any) -> str:
    """Extracts a Canva design ID or string reference from a string or dict output."""
    if isinstance(raw, dict):
        for key in ("design_id", "id", "edit_url", "url", "title"):
            val = raw.get(key)
            if val:
                raw = val
                break
    text = str(raw or "").strip()
    if "canva.com/" in text.lower():
        m = _CANVA_ID_RE.search(text)
        if m:
            return m.group(1)
    return text


class ListCanvaToolsInput(BaseModel):
    """Input contract for listing live tools on the remote Canva MCP server."""
    refresh: bool = Field(default=False, description="Force refresh of cached Canva MCP tool list.")


class SearchDesignsInput(BaseModel):
    """Input contract for searching Canva designs."""
    query: str = Field(default="", description="Optional search text or design title.")
    limit: int = Field(default=10, ge=1, le=50, description="Maximum designs to return.")

    @field_validator("query", mode="before")
    @classmethod
    def _coerce_query(cls, v: Any) -> str:
        return "" if v is None else str(v).strip()


class GetDesignInput(BaseModel):
    """Input contract for fetching metadata and edit URL of a Canva design."""
    design_id: str = Field(..., description="Canva design ID (or search title/URL fallback).")

    @field_validator("design_id", mode="before")
    @classmethod
    def validate_design_id(cls, v: Any) -> str:
        cleaned = extract_canva_design_ref(v)
        if not cleaned:
            raise ValueError("'design_id' must not be empty.")
        return cleaned


class GenerateDesignInput(BaseModel):
    """Input contract for generating or creating a design in Canva."""
    prompt: str = Field(..., description="Prompt describing the poster, flyer, or design.")
    design_type: Optional[str] = Field(default="poster", description="Design preset (e.g., poster, presentation, flyer).")

    @field_validator("prompt", mode="before")
    @classmethod
    def validate_prompt(cls, v: Any) -> str:
        cleaned = "" if v is None else str(v).strip()
        if not cleaned:
            raise ValueError("'prompt' must not be empty.")
        return cleaned

    @field_validator("design_type", mode="before")
    @classmethod
    def _coerce_design_type(cls, v: Any) -> Optional[str]:
        if v is None:
            return "poster"
        s = str(v).strip()
        return s or "poster"


class ExportDesignInput(BaseModel):
    """Input contract for exporting a Canva design to PNG, PDF, or JPG."""
    design_id: str = Field(..., description="Canva design ID to export.")
    format: Literal["png", "pdf", "jpg"] = Field(default="png", description="Export file format.")

    @field_validator("design_id", mode="before")
    @classmethod
    def validate_export_id(cls, v: Any) -> str:
        cleaned = extract_canva_design_ref(v)
        if not cleaned:
            raise ValueError("'design_id' must not be empty.")
        return cleaned

    @field_validator("format", mode="before")
    @classmethod
    def _coerce_format(cls, v: Any) -> str:
        s = str(v or "png").strip().lower()
        if s == "jpeg":
            return "jpg"
        return s


class CallCanvaToolInput(BaseModel):
    """Generic input contract to invoke any live Canva MCP tool discovered via list_tools."""
    tool_name: str = Field(..., description="Exact Canva MCP tool name (from list_tools).")
    arguments: Dict[str, Any] = Field(default_factory=dict, description="JSON arguments for the MCP tool.")

    @field_validator("tool_name", mode="before")
    @classmethod
    def validate_tool_name(cls, v: Any) -> str:
        cleaned = "" if v is None else str(v).strip()
        if not cleaned:
            raise ValueError("'tool_name' must not be empty.")
        return cleaned

    @field_validator("arguments", mode="before")
    @classmethod
    def _coerce_arguments(cls, v: Any) -> Dict[str, Any]:
        return v if isinstance(v, dict) else {}
