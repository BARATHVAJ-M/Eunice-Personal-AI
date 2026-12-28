"""FastAPI Application Setup, Lifespan & Static UI Mounting."""
from contextlib import asynccontextmanager
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from eunice.foundation.api.routes_chat import router as chat_router
from eunice.foundation.api.routes_mcp import router as mcp_router
from eunice.foundation.api.routes_models import router as models_router
from eunice.foundation.api.routes_schedule import router as schedule_router
from eunice.foundation.api.routes_soul import router as soul_router
from eunice.foundation.api.routes_tasks import router as tasks_router
from eunice.foundation.api.routes_vaults import router as vaults_router
from eunice.foundation.api.routes_voice import router as voice_router
from eunice.foundation.bootstrap.lifecycle import SystemLifecycle
from eunice.foundation.config import settings
from eunice.foundation.utils.logger import logger


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await SystemLifecycle.boot()
    try:
        yield
    finally:
        await SystemLifecycle.shutdown()


app = FastAPI(title="EUNICE Sovereign AI Kernel", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.server.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

app.include_router(chat_router, prefix="/api")
app.include_router(tasks_router, prefix="/api")
app.include_router(models_router, prefix="/api")
app.include_router(schedule_router, prefix="/api")
app.include_router(soul_router, prefix="/api")
app.include_router(vaults_router, prefix="/api")
app.include_router(mcp_router, prefix="/api")
app.include_router(voice_router, prefix="/api")

# Mount compiled React+Vite Static UI
_eunice_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ui_dist_dir = os.path.join(_eunice_root, "ui-dist")
if os.path.exists(ui_dist_dir):
    app.mount("/", StaticFiles(directory=ui_dist_dir, html=True), name="ui")
