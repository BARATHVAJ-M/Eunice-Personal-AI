"""Typed Pydantic input contracts for Web Search, Scraping, and Interactive Browsing."""
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator, model_validator

from .url_guard import validate_public_http_url


class WebSearchInput(BaseModel):
    """Input contract for searching the web."""
    query: str = Field(..., description="Search query string.")
    limit: int = Field(default=4, ge=1, le=15, description="Maximum number of search results.")

    @field_validator("query")
    @classmethod
    def validate_query(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("'query' must not be empty.")
        return cleaned


class ScrapeUrlInput(BaseModel):
    """Input contract for reading clean text from a public web URL."""
    url: str = Field(..., description="Public HTTP or HTTPS URL to fetch.")
    max_chars: int = Field(default=1500, ge=100, le=10000, description="Maximum characters to extract.")

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        return validate_public_http_url(v)


class BrowseOpenInput(BaseModel):
    """Input contract for opening a public URL in an interactive browser session."""
    url: str = Field(..., description="Public HTTP or HTTPS URL to open.")

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        return validate_public_http_url(v)


class BrowseActInput(BaseModel):
    """Input contract for interacting with an element or keyboard in the active browser page."""
    action: Literal["click", "fill", "press"] = Field(
        ...,
        description="Interaction type: 'click', 'fill', or 'press'.",
    )
    target: str = Field(
        ...,
        description="Element index (e.g. '0' or '[0]'), CSS selector, or key name when pressing directly.",
    )
    value: Optional[str] = Field(
        default=None,
        description="Text to type for 'fill', or key name for 'press' (e.g. 'Enter').",
    )

    @field_validator("target")
    @classmethod
    def validate_target(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("'target' must not be empty.")
        return cleaned

    @model_validator(mode="after")
    def validate_action_value(self) -> "BrowseActInput":
        if self.action == "fill" and self.value is None:
            raise ValueError("'value' is required when action is 'fill'.")
        return self


class BrowseCloseInput(BaseModel):
    """Input contract for closing the active interactive browser session."""
    pass
