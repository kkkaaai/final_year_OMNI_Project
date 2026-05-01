"""Memory management endpoints: view, search, update, reset."""

import logging

from fastapi import APIRouter, HTTPException

from config import settings
from models.schemas import MemoryResponse, MemoryUpdateRequest
from services.memory.memory_files import MemoryFiles, MEMORY_TEMPLATE, COMMANDS_TEMPLATE
from services.memory.memory_search import MemorySearch
from utils import validate_date_format

router = APIRouter()
logger = logging.getLogger("omnift.routes.memory")
memory_files = MemoryFiles()
memory_search = MemorySearch()


@router.get("/", response_model=MemoryResponse)
async def get_memory():
    """View current memory state."""
    return MemoryResponse(
        memory_content=memory_files.read_memory(),
        today_session=memory_files.read_today_session() or None,
        total_sessions=len(memory_files.list_session_files()),
    )


@router.get("/search")
async def search_memory(q: str, limit: int = 5):
    """Search across all memory files."""
    results = memory_search.search(q, limit=limit)
    return {"query": q, "results": results}


@router.get("/sessions")
async def list_sessions():
    """List all session log dates."""
    return {"sessions": memory_files.list_session_files()}


@router.get("/sessions/{date}")
async def get_session(date: str):
    """Get a specific session log by date (YYYY-MM-DD)."""
    if not validate_date_format(date):
        raise HTTPException(status_code=400, detail="Date must be YYYY-MM-DD format")

    sessions_dir = settings.workspace_path / "sessions"
    path = (sessions_dir / f"{date}.md").resolve()

    # Prevent path traversal
    if not path.is_relative_to(sessions_dir.resolve()):
        raise HTTPException(status_code=400, detail="Invalid date")

    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Session not found: {date}")
    return {"date": date, "content": path.read_text()}


@router.post("/update")
async def update_memory(request: MemoryUpdateRequest):
    """Manually add a fact to memory."""
    from services.memory.memory_extractor import MemoryExtractor

    extractor = MemoryExtractor()
    current = memory_files.read_memory()
    updated = extractor.add_to_section(current, request.section, request.content)
    memory_files.write_memory(updated)
    memory_search.index_file(settings.workspace_path / "MEMORY.md")
    return {"status": "updated", "content": request.content}


@router.delete("/reset")
async def reset_memory():
    """Reset memory to defaults. USE WITH CAUTION."""
    memory_files.write_memory(MEMORY_TEMPLATE)
    commands_path = settings.workspace_path / "COMMANDS.md"
    commands_path.write_text(COMMANDS_TEMPLATE)
    memory_search.index_all()
    return {"status": "reset"}
