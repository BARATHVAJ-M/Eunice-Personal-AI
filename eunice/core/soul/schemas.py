"""Typed Pydantic contracts for THE SOUL (Identity, Personality Dials, User Profile)."""
from typing import List
from pydantic import BaseModel, ConfigDict, Field, field_validator


class PersonalityDials(BaseModel):
    """TARS-style adjustable personality sliders (0 to 100)."""
    model_config = ConfigDict(extra="forbid")

    humor: int = Field(default=75, ge=0, le=100, description="Dry wit level (0-100).")
    honesty: int = Field(default=95, ge=0, le=100, description="Direct truth level (0-100).")
    bluntness: int = Field(default=80, ge=0, le=100, description="Conciseness/directness level (0-100).")
    proactivity: int = Field(default=70, ge=0, le=100, description="Initiative to suggest next steps (0-100).")


class UserProfile(BaseModel):
    """Human profile describing who EUNICE assists."""
    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="User", description="User's preferred name.")
    role: str = Field(default="Developer", description="User's primary role.")
    routine: str = Field(default="", description="Typical daily workflow or environment.")
    ongoing_projects: List[str] = Field(default_factory=list, description="Active projects.")
    preferred_answer_format: str = Field(
        default="Plain English, concise bullet points.",
        description="Preferred response formatting.",
    )

    @field_validator("name")
    @classmethod
    def validate_name_not_empty(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("'name' must not be empty.")
        return cleaned


class SoulSnapshot(BaseModel):
    """Complete snapshot of identity text, personality dials, and user profile."""
    identity_text: str
    dials: PersonalityDials
    user_profile: UserProfile
