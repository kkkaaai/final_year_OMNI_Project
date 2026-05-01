"""Health check endpoint."""

from fastapi import APIRouter

from config import settings
from core.dependencies import get_executor_router
from models.schemas import HealthResponse
from services.relay.relay_manager import relay_manager

router = APIRouter()

_executor_router = get_executor_router()


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Return system status: workspace, memory, browser, and Peekaboo."""
    workspace = settings.workspace_path
    chrome_ok = relay_manager.is_connected and relay_manager.has_attached_tab
    safari_ok = await _executor_router.safari.is_connected()
    peekaboo_ok = await _executor_router.peekaboo.is_available()

    return HealthResponse(
        status="ok",
        version="1.0.0",
        workspace_exists=workspace.exists(),
        memory_file_exists=(workspace / "MEMORY.md").exists(),
        browser_connected=chrome_ok or safari_ok,
        peekaboo_available=peekaboo_ok,
    )
