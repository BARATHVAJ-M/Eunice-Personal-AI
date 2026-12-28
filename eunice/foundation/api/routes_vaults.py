"""Permission-Gated Study Vault & Document Indexing Endpoints."""
from typing import Literal, Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from eunice.core.documents import StudyVaultService
from eunice.execution.modules.os.path_guard import PathSecurityError
from eunice.foundation.bootstrap.runtime import app_runtime

router = APIRouter(tags=["Study Vaults"])


class VaultPathRequest(BaseModel):
    path: str
    name: Optional[str] = None
    max_files: int = Field(default=25, ge=1, le=100)
    sync_now: bool = True
    generate_summaries: bool = False


class SyncVaultRequest(BaseModel):
    generate_summaries: bool = False


class SummarizeVaultRequest(BaseModel):
    force: bool = False


class QueryVaultRequest(BaseModel):
    query: str
    mode: Literal["auto", "qa", "summary"] = "auto"
    limit: int = Field(default=5, ge=1, le=10)


def _require_vault_service() -> StudyVaultService:
    if app_runtime.study_vault_service is None:
        raise HTTPException(status_code=503, detail="Study vault service not initialized. Boot system first.")
    return app_runtime.study_vault_service


@router.get("/vaults")
async def list_study_vaults(limit: int = Query(default=50, ge=1, le=200)):
    svc = _require_vault_service()
    return await svc.list_vaults(limit=limit)


@router.post("/vaults/preview")
async def preview_study_folder(payload: VaultPathRequest):
    """Dry-run scan of eligible PDF/TXT/MD filenames & total MB without reading contents."""
    svc = _require_vault_service()
    try:
        return await svc.preview_folder(raw_path=payload.path, max_files=payload.max_files)
    except (PathSecurityError, PermissionError) as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except (ValueError, NotADirectoryError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/vaults")
async def approve_and_add_vault(payload: VaultPathRequest):
    """Explicit user action: approves a read-only study folder and optionally indexes it."""
    svc = _require_vault_service()
    try:
        vault = await svc.register_vault(
            raw_path=payload.path,
            name=payload.name,
            max_files=payload.max_files,
            source="api",
        )
        sync_result = None
        if payload.sync_now:
            sync_result = await svc.sync_vault(
                vault_id=vault["vault_id"],
                generate_summaries=payload.generate_summaries,
            )
            vault = await svc.get_vault(vault["vault_id"]) or vault
        return {"status": "approved", "vault": vault, "sync": sync_result}
    except (PathSecurityError, PermissionError) as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except (ValueError, NotADirectoryError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/vaults/{vault_id}/files")
async def list_vault_files(vault_id: str):
    svc = _require_vault_service()
    try:
        return await svc.list_vault_files(vault_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/vaults/{vault_id}/sync")
async def sync_study_vault(vault_id: str, payload: Optional[SyncVaultRequest] = None):
    svc = _require_vault_service()
    req = payload or SyncVaultRequest()
    try:
        return await svc.sync_vault(vault_id=vault_id, generate_summaries=req.generate_summaries)
    except (PathSecurityError, PermissionError) as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/vaults/{vault_id}/summarize")
async def summarize_study_vault(vault_id: str, payload: Optional[SummarizeVaultRequest] = None):
    svc = _require_vault_service()
    req = payload or SummarizeVaultRequest()
    try:
        return await svc.summarize_vault(vault_id=vault_id, force=req.force)
    except (PathSecurityError, PermissionError) as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.post("/vaults/{vault_id}/query")
async def query_study_vault(vault_id: str, payload: QueryVaultRequest):
    svc = _require_vault_service()
    try:
        return await svc.query_vault(
            vault_id_or_path=vault_id,
            query=payload.query,
            mode=payload.mode,
            limit=payload.limit,
        )
    except (PathSecurityError, PermissionError) as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/vaults/{vault_id}")
async def remove_study_vault(vault_id: str):
    svc = _require_vault_service()
    deleted = await svc.remove_vault(vault_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Study vault '{vault_id}' not found.")
    return {"status": "deleted", "vault_id": vault_id}
