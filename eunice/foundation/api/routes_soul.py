"""Soul Settings API Endpoints (Personality Dials & User Profile)."""
from typing import List, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from eunice.core.soul import soul_service

router = APIRouter(tags=["Soul"])


class UpdateDialsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    humor: Optional[int] = Field(default=None, ge=0, le=100)
    honesty: Optional[int] = Field(default=None, ge=0, le=100)
    bluntness: Optional[int] = Field(default=None, ge=0, le=100)
    proactivity: Optional[int] = Field(default=None, ge=0, le=100)


class UpdateProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = None
    role: Optional[str] = None
    routine: Optional[str] = None
    ongoing_projects: Optional[List[str]] = None
    preferred_answer_format: Optional[str] = None


def _build_soul_payload() -> dict:
    dials = soul_service.get_dials()
    profile = soul_service.get_profile()
    return {
        "dials": dials.model_dump(),
        "user_profile": profile.model_dump(),
    }


@router.get("/soul")
async def get_soul_settings():
    return _build_soul_payload()


@router.patch("/soul/dials")
async def update_soul_dials(payload: UpdateDialsRequest):
    updates = payload.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(status_code=400, detail="Provide at least one dial value to update.")
    try:
        soul_service.update_dials(**updates)
        return _build_soul_payload()
    except (ValidationError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.patch("/soul/profile")
async def update_soul_profile(payload: UpdateProfileRequest):
    updates = payload.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(status_code=400, detail="Provide at least one profile field to update.")
    try:
        soul_service.update_profile(**updates)
        return _build_soul_payload()
    except (ValidationError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))
