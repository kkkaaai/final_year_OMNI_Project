"""
OMNI-FT Backend — FastAPI entry point.
Voice-controlled Mac automation powered by fine-tuned Ministral 8B.
"""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from config import settings
from core.dependencies import get_memory_files
from routes import orchestrate, memory, health, relay, ws_agent, feedback, stats, skills_api

logging.basicConfig(level=settings.log_level)
logger = logging.getLogger("omnift")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Ensure workspace exists on startup."""
    get_memory_files().ensure_workspace()
    logger.info(f"OMNI-FT workspace ready at {settings.workspace_path}")
    yield


app = FastAPI(
    title="OMNI-FT Backend",
    version="1.0.0",
    description="Voice-controlled Mac automation powered by fine-tuned Ministral 8B",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8000", "http://localhost:8000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, tags=["health"])
app.include_router(orchestrate.router, tags=["orchestrate"])
app.include_router(ws_agent.router, tags=["ws_agent"])
app.include_router(memory.router, prefix="/memory", tags=["memory"])
app.include_router(relay.router, tags=["relay"])
app.include_router(feedback.router)
app.include_router(stats.router)
app.include_router(skills_api.router)

# Serve demo dashboard as static files
# Bundled mode: OMNI_RESOURCES_DIR/dashboard (set by BackendProcessManager)
# Dev mode: walk up from backend/ to project-root/dashboard
import os as _os
_resources_dir = _os.environ.get("OMNI_RESOURCES_DIR")
if _resources_dir:
    _dashboard_path = Path(_resources_dir) / "dashboard"
else:
    _backend_dir = Path(__file__).resolve().parent
    _dashboard_path = _backend_dir.parent / "dashboard"
if _dashboard_path.exists():
    app.mount("/dashboard", StaticFiles(directory=str(_dashboard_path), html=True), name="dashboard")
