"""
Main orchestration endpoint.
Receives voice transcript + screen context -> runs agentic loop -> returns results.
"""

import logging
from datetime import datetime

from fastapi import APIRouter, Request

from core.dependencies import get_orchestrator, get_executor_router, get_memory_files, get_memory_search
from core.input_sources import prefix_screen_context
from models.schemas import OrchestrateRequest, OrchestrateResponse, PlannedAction
from services.executor.router import BROWSER_APPS
from core.snapshot_helpers import (
    get_page_snapshot,
    observe_after as _shared_observe_after,
)

router = APIRouter()
logger = logging.getLogger("omnift.routes.orchestrate")

orchestrator = get_orchestrator()
executor_router = get_executor_router()
memory_files = get_memory_files()
memory_search = get_memory_search()


# ---------------------------------------------------------------------------
# Agentic loop callbacks
# ---------------------------------------------------------------------------

async def _execute_action(action: PlannedAction) -> dict:
    """Execute a single action via the executor router."""
    return await executor_router.execute_single(action)


async def _observe_after(action: PlannedAction | None, result: dict) -> str | None:
    """Delegate to shared observation builder in snapshot_helpers."""
    return await _shared_observe_after(executor_router, action, result)


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------

def _extract_auth_token(raw_request: Request) -> str | None:
    """Extract Bearer token from Authorization header (passthrough to proxy)."""
    auth = raw_request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[7:]
    return None


@router.post("/orchestrate/", response_model=OrchestrateResponse)
async def orchestrate(request: OrchestrateRequest, raw_request: Request):
    """Main command endpoint: capture snapshot, run agentic loop, log session."""
    logger.info(
        "Command: %s | App: %s | Source: %s",
        request.transcript, request.frontmost_app, request.input_source or "-",
    )

    # Re-index memory (fast -- skips unchanged files)
    memory_search.index_all()

    # Enrich screen_context with page snapshot if user is in a browser
    screen_context = prefix_screen_context(request.screen_context, request.input_source)
    if request.frontmost_app in BROWSER_APPS:
        logger.info("User is in browser, attempting page snapshot...")
        snapshot = await get_page_snapshot(executor_router, request.frontmost_app)
        if snapshot:
            screen_context = f"{screen_context}\n\n{snapshot}" if screen_context else snapshot
            logger.info("Enriched context with page snapshot (%d chars)", len(snapshot))
        else:
            logger.info("Page snapshot not available (browser executor not connected)")

    # Run agentic loop
    auth_token = _extract_auth_token(raw_request)
    results, memories_recalled, summary, execution_id = await orchestrator.run(
        transcript=request.transcript,
        frontmost_app=request.frontmost_app,
        execute_fn=_execute_action,
        screen_context=screen_context or None,
        screenshot_b64=request.screenshot_b64,
        observe_fn=_observe_after,
        auth_token=auth_token,
    )

    all_success = (
        all(r.success for r in results) if results
        else (summary != "" and not summary.startswith("Model error") and "maximum" not in summary.lower())
    )

    # Log to session
    time_str = datetime.now().strftime("%H:%M")
    status_label = "Success" if all_success else "Failed"
    session_entry = (
        f"## {time_str} -- \"{request.transcript}\"\n"
        f"- App: {request.frontmost_app}\n"
        f"- Actions: {len(results)} executed\n"
        f"- Result: {status_label}\n"
        f"- Steps:\n"
    )
    for r in results:
        step_status = "OK" if r.success else "FAIL"
        session_entry += f"  - [{step_status}] {r.message}\n"
    memory_files.append_session(session_entry)

    # Build response
    message = summary
    if not all_success and results:
        failed = next((r for r in results if not r.success), None)
        if failed:
            message = f"Partially completed. Failed: {failed.message}"

    return OrchestrateResponse(
        transcript=request.transcript,
        actions_planned=len(results),
        actions_executed=len(results),
        success=all_success,
        message=message,
        results=results,
        memories_recalled=memories_recalled,
        execution_id=execution_id,
    )
