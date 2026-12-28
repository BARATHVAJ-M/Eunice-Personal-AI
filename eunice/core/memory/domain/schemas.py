"""Pure Domain Schemas for Unified Memory System (Inner Layer - Zero External Dependencies)."""
import time
from enum import Enum
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field, field_validator


class MemoryCategory(str, Enum):
    FACT = "fact"
    SKILL = "skill"
    SAVED_CHAT = "saved_chat"
    STUDY_SUMMARY = "study_summary"
    STUDY_CHUNK = "study_chunk"


class MemoryPolicyConfig(BaseModel):
    """Runtime policy values injected from outer configuration (never hardcoded)."""
    short_term_ttl_days: int = Field(default=30, ge=1)
    short_term_max_messages: int = Field(default=50, ge=2)
    long_term_recall_limit: int = Field(default=3, ge=1, le=20)
    min_relevance_score: float = Field(default=0.35, ge=0.0, le=1.0)
    embedding_model_name: str = Field(default="nomic-embed-text")


class MemoryRecord(BaseModel):
    """Represents a single user-saved long-term memory entry."""
    doc_id: str
    category: MemoryCategory
    content: str
    relevance_score: Optional[float] = None
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("content")
    @classmethod
    def validate_content_not_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Memory content must not be empty.")
        return cleaned
