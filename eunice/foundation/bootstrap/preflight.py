"""Pre-flight environment and dependency checks."""
import os
import sys
import httpx
from eunice.foundation.config import settings
from eunice.foundation.utils.logger import logger


class PreflightChecker:
    """Verifies system health before application boot."""

    @staticmethod
    def check_python_version():
        if sys.version_info < (3, 11):
            raise RuntimeError(f"Python 3.11+ required. Found: {sys.version}")

    @staticmethod
    def ensure_directories():
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        targets = [
            settings.paths.secrets_dir,
            os.path.dirname(settings.paths.logs_file),
        ]
        db_url = (settings.database.url or "").strip().lower()
        if (not db_url or db_url.startswith("sqlite:///")) and ":memory:" not in db_url:
            targets.append(os.path.dirname(settings.paths.database_file))

        for rel in targets:
            if not rel:
                continue
            full = rel if os.path.isabs(rel) else os.path.join(base_dir, rel)
            os.makedirs(full, exist_ok=True)

    @staticmethod
    async def check_ollama() -> bool:
        url = f"{settings.secrets.ollama_base_url.rstrip('/')}/api/tags"
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                res = await client.get(url)
                if res.status_code == 200:
                    models = [m.get("name") for m in res.json().get("models", [])]
                    logger.info(f"Ollama is ONLINE. Installed models: {', '.join(models) if models else 'None'}")
                    return True
                logger.warning(f"Ollama returned HTTP {res.status_code} at {url}.")
        except Exception as exc:
            logger.warning(f"Ollama unreachable at {settings.secrets.ollama_base_url}: {exc}")

        logger.warning("Running in degraded/offline LLM fallback mode.")
        return False
