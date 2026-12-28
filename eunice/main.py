"""EUNICE: Sovereign AI Operating System Master Runner."""
import os
import sys

# Ensure parent directory is in sys.path so 'import eunice.xxx' always resolves cleanly
parent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

import uvicorn
from eunice.foundation.config import settings
from eunice.foundation.api.server import app
from eunice.foundation.utils.logger import logger


def main():
    """Master entrypoint: launches FastAPI + Uvicorn (which boots SystemLifecycle in lifespan)."""
    logger.info(f"Starting EUNICE Web Interface at http://{settings.server.host}:{settings.server.port}")
    uvicorn.run(
        app,
        host=settings.server.host,
        port=settings.server.port,
        log_level="warning"
    )


if __name__ == "__main__":
    main()
