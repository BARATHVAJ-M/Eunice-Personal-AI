"""Enforces Ephemeral Inference ('Think & Flush') to maximize battery life."""
import httpx
from eunice.foundation.config import settings
from eunice.foundation.utils.logger import logger


class LifecycleManager:
    """Flushes models from VRAM after planning to preserve laptop battery."""

    @staticmethod
    async def flush_model(model_name: str):
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(
                    f"{settings.secrets.ollama_base_url}/api/generate",
                    json={"model": model_name, "prompt": "", "keep_alive": 0}
                )
                logger.info(f"[Think & Flush] Model '{model_name}' successfully purged from VRAM.")
        except Exception as e:
            logger.debug(f"Flush notice: {e}")
