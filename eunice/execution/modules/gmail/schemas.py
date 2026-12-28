"""Typed Pydantic input contracts for Gmail actions."""
from pydantic import BaseModel, Field, field_validator


def _non_empty(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"'{field_name}' must not be empty.")
    return cleaned


class ListUnreadInput(BaseModel):
    """Input contract for listing unread emails."""
    limit: int = Field(default=5, ge=1, le=50, description="Maximum number of unread emails to return.")


class SearchEmailsInput(BaseModel):
    """Input contract for searching emails using Gmail query syntax."""
    query: str = Field(..., description="Gmail search query (e.g., 'from:amazon', 'is:unread').")
    limit: int = Field(default=5, ge=1, le=50, description="Maximum number of results to return.")

    @field_validator("query")
    @classmethod
    def validate_query(cls, v: str) -> str:
        return _non_empty(v, "query")


class GetEmailInput(BaseModel):
    """Input contract for retrieving full email details by ID."""
    message_id: str = Field(..., description="Unique Gmail message ID.")

    @field_validator("message_id")
    @classmethod
    def validate_id(cls, v: str) -> str:
        return _non_empty(v, "message_id")


class EmailComposeInput(BaseModel):
    """Shared contract for creating a draft or sending an email."""
    to: str = Field(..., description="Recipient email address.")
    subject: str = Field(..., description="Email subject line.")
    body: str = Field(..., description="Plain text email body.")

    @field_validator("to")
    @classmethod
    def validate_recipient(cls, v: str) -> str:
        cleaned = _non_empty(v, "to")
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Recipient 'to' must be a valid email address.")
        return cleaned

    @field_validator("subject", "body")
    @classmethod
    def validate_text_fields(cls, v: str, info) -> str:
        return _non_empty(v, info.field_name)
