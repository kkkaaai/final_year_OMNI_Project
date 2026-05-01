"""
OMNI Memory Backend — FastAPI entry point.
Personal knowledge wiki powered by Anthropic Claude.

Input channels feed raw content -> Claude organizes into wiki pages ->
queryable via search, chat, and graph visualization.
"""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from config import settings

logging.basicConfig(level=settings.log_level)
logger = logging.getLogger("omnimemory")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize wiki store on startup."""
    from services.wiki.ingest import get_wiki_store
    wiki = get_wiki_store()
    logger.info(f"OMNI Wiki ready at {wiki.root}")
    yield


app = FastAPI(
    title="OMNI Memory",
    version="0.2.0",
    description="Personal knowledge wiki — your memory agent",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:8100",
        "http://localhost:8100",
        "http://localhost:6274",
        "http://127.0.0.1:6274",
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routes
from routes import health, transcribe
from routes.wiki import router as wiki_router
from routes.tasks import router as tasks_router
from routes.mcp_server import mcp as omni_mcp

app.include_router(health.router, tags=["health"])
app.include_router(transcribe.router, tags=["transcribe"])
app.include_router(wiki_router, tags=["wiki"])
app.include_router(tasks_router, tags=["tasks"])

# MCP server — SSE transport at /mcp
app.mount("/mcp", omni_mcp.sse_app())

# Serve dashboard
_dashboard_path = Path(__file__).resolve().parent.parent / "dashboard"
if _dashboard_path.exists():
    app.mount("/dashboard", StaticFiles(directory=str(_dashboard_path), html=True), name="dashboard")
