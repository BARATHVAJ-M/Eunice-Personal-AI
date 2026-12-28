"""Model Listing, System Telemetry, Health & Selection API endpoints."""
import asyncio
from fastapi import APIRouter

from eunice.core.schemas.contracts import StepAction
from eunice.driver import driver_container
from eunice.foundation.bootstrap.runtime import app_runtime
from eunice.foundation.config import settings
from eunice.foundation.utils.logger import logger
from eunice.models import OllamaClient

router = APIRouter(tags=["Models & Health"])


def _get_ollama() -> OllamaClient:
    return app_runtime.ollama_client or OllamaClient()


async def _safe_telemetry() -> dict:
    try:
        res = await driver_container.execution_driver.execute_action(
            StepAction(tool_name="os", action="get_telemetry", parameters={"include_disk": False})
        )
        return res.output if res.success and isinstance(res.output, dict) else {}
    except Exception:
        return {}


async def _safe_model_info(ollama: OllamaClient) -> tuple[bool, list[str], str]:
    try:
        ollama_ok = await ollama.is_healthy()
        models = await ollama.list_chat_models() if ollama_ok else []
        resolved_default = await ollama.resolve_chat_model() if ollama_ok else settings.models.default_model
        return ollama_ok, models, resolved_default
    except Exception as exc:
        logger.warning(f"Health/models Ollama check error: {exc}")
        return False, [], settings.models.default_model


@router.get("/models")
async def get_models():
    ollama = _get_ollama()
    _ok, models, resolved_default = await _safe_model_info(ollama)
    return {
        "installed_models": models or [resolved_default],
        "default_model": resolved_default,
    }


@router.get("/health")
async def get_health(include_telemetry: bool = True):
    ollama = _get_ollama()
    if include_telemetry:
        (ollama_ok, models, resolved_default), telemetry = await asyncio.gather(
            _safe_model_info(ollama),
            _safe_telemetry(),
        )
    else:
        ollama_ok, models, resolved_default = await _safe_model_info(ollama)
        telemetry = {}
    return {
        "status": "ok" if app_runtime.booted else "initializing",
        "db_dialect": app_runtime.db_dialect,
        "ollama_online": ollama_ok,
        "default_model": resolved_default,
        "installed_models": models,
        "embedding_model": settings.models.embedding_model,
        "telemetry": telemetry,
    }
