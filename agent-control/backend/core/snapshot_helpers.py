"""
Shared snapshot helpers for page observation enrichment.

Used by routes/orchestrate.py and routes/ws_agent.py to build
DOM/AX snapshot strings for the orchestrator's tool results.
"""

import asyncio
import json
import logging

from core.constants import (
    MAX_SNAPSHOT_CHARS,
    MAX_INPUT_ELEMENTS,
    POST_ACTION_DELAY_SYSTEM,
    POST_ACTION_DELAY_NAVIGATION,
    POST_ACTION_DELAY_INTERACTION,
)
from models.schemas import ActionType, PlannedAction
from services.executor.router import ExecutorRouter

logger = logging.getLogger("omnift.core.snapshot")

# Navigation actions that should trigger a page snapshot observation
NAV_ACTIONS = {ActionType.BROWSER_NAVIGATE, ActionType.SYSTEM_OPEN_URL}

# Interaction actions that also return a page snapshot for grounding
INTERACTION_ACTIONS = {
    ActionType.BROWSER_CLICK,
    ActionType.BROWSER_FILL,
    ActionType.AX_CLICK,
    ActionType.AX_FOCUS,
}

# System actions that trigger an AX tree snapshot for native app grounding
# Note: SYSTEM_OPEN excluded — opening an app doesn't need AX validation
SYSTEM_ACTIONS = {
    ActionType.SYSTEM_TYPE,
    ActionType.SYSTEM_KEY,
    ActionType.SYSTEM_SWITCH,
}


def truncate_snapshot(snapshot: list | dict, max_chars: int = MAX_SNAPSHOT_CHARS) -> str:
    """Serialize snapshot elements to JSON, trimming element count to fit budget."""
    if not isinstance(snapshot, list):
        return json.dumps(snapshot, ensure_ascii=False)[:max_chars]

    total = len(snapshot)
    if total > MAX_INPUT_ELEMENTS:
        snapshot = snapshot[:MAX_INPUT_ELEMENTS]

    count = len(snapshot)
    while count > 0:
        result = json.dumps(snapshot[:count], ensure_ascii=False)
        if len(result) <= max_chars:
            if count < total:
                result += f"\n({count}/{total} elements shown)"
            return result
        count = min(count - 1, count * 3 // 4)

    return json.dumps(snapshot[:1], ensure_ascii=False)[:max_chars]


def prioritize_elements(elements: list) -> list:
    """Sort elements so content links come before nav chrome."""
    _CONTENT_PATH_PATTERNS = ("/watch", "/playlist", "/dp/", "/article", "/p/", "/status/")

    content = []
    other = []
    for el in elements:
        if not isinstance(el, dict):
            other.append(el)
            continue
        href = el.get("href", "")
        if any(p in href for p in _CONTENT_PATH_PATTERNS):
            content.append(el)
        elif el.get("role") in ("button", "input", "textarea", "select", "textbox", "searchbox"):
            content.append(el)
        else:
            other.append(el)
    return content + other


async def get_ax_snapshot(
    executor_router: ExecutorRouter,
    frontmost_app: str = "",
) -> str | None:
    """Get accessibility tree snapshot for native Mac apps via Peekaboo."""
    try:
        if not await executor_router.peekaboo.is_available():
            return None
        result = await executor_router.peekaboo.see(app=frontmost_app or None)
        if not result.get("success"):
            return None
        data = result.get("data") or {}
        elements = data.get("ui_elements", [])
        if not elements:
            return None
        snapshot_str = truncate_snapshot(elements)
        return (
            f"<app_name>{frontmost_app}</app_name>\n"
            f"Accessibility elements:\n{snapshot_str}"
        )
    except Exception as e:
        logger.debug("AX snapshot failed (non-critical): %s", e)
        return None


async def get_page_snapshot(
    executor_router: ExecutorRouter,
    frontmost_app: str = "",
) -> str | None:
    """Get a DOM snapshot of the current browser page.

    Returns a formatted string with URL, title, and interactive elements,
    or None if no snapshot is available.
    """
    try:
        result = await executor_router.get_page_snapshot(frontmost_app)
        if not result:
            return None
        snapshot = result.get("snapshot")
        if not snapshot:
            return None
        url = result.get("url", "")[:2000]
        title = result.get("title", "")[:500]
        if isinstance(snapshot, list):
            snapshot = prioritize_elements(snapshot)
        snapshot_str = truncate_snapshot(snapshot)
        return (
            f"<page_url>{url}</page_url>\n"
            f"<page_title>{title}</page_title>\n"
            f"Interactive elements on page:\n{snapshot_str}"
        )
    except Exception as e:
        logger.debug("Page snapshot failed (non-critical): %s", e)
        return None


# ---------------------------------------------------------------------------
# Post-action observation builder (shared by orchestrate.py and ws_agent.py)
# ---------------------------------------------------------------------------

def blind_fallback_message(success: bool, result: dict) -> str:
    """Return a helpful message when no screen observation is available."""
    message = result.get("message", "")
    if success:
        return (
            f"Action completed: {message}\n"
            "No screen elements available. Use observe_only to capture "
            "current screen state before your next interaction."
        )
    return (
        f"Action failed: {message}\n"
        "No screen elements available. Try observe_only to see what is "
        "currently on screen, then choose a different approach."
    )


async def get_best_available_snapshot(executor_router: ExecutorRouter) -> str:
    """Try all observation sources and return the best available."""
    active = executor_router.active_browser or "Safari"
    snapshot = await get_page_snapshot(executor_router, active)
    if snapshot:
        return f"Current page:\n{snapshot}"
    ax = await get_ax_snapshot(executor_router, active)
    if ax:
        return f"Current screen (accessibility):\n{ax}"
    return "No screen observation available. The browser extension or Peekaboo may not be connected."


async def observe_after(
    executor_router: ExecutorRouter,
    action: PlannedAction | None,
    result: dict,
) -> str | None:
    """After actions, return a snapshot for grounding.

    Uses a cascading fallback so the model is never blind:
    DOM snapshot -> AX tree -> text fallback message.
    """
    if action is None:
        return await get_best_available_snapshot(executor_router)

    is_nav = action.type in NAV_ACTIONS
    is_interaction = action.type in INTERACTION_ACTIONS
    is_system = action.type in SYSTEM_ACTIONS

    if not (is_nav or is_interaction or is_system):
        return None

    success = result.get("success", False)

    # System actions on native apps -> AX tree snapshot
    if is_system:
        await asyncio.sleep(POST_ACTION_DELAY_SYSTEM)
        app = action.app or ""
        snapshot = await get_ax_snapshot(executor_router, app)
        if snapshot:
            prefix = "Action failed. Current screen state:" if not success else "Screen state after action:"
            return f"{prefix}\n{snapshot}"
        return blind_fallback_message(success, result)

    # Browser actions -> DOM snapshot with AX fallback
    await asyncio.sleep(POST_ACTION_DELAY_NAVIGATION if is_nav else POST_ACTION_DELAY_INTERACTION)
    active = executor_router.active_browser or "Safari"
    snapshot = await get_page_snapshot(executor_router, active)
    if snapshot:
        if not success:
            return f"Action failed. Current page state:\n{snapshot}"
        return f"{'Page loaded' if is_nav else 'Page state after action'}:\n{snapshot}"

    ax_snapshot = await get_ax_snapshot(executor_router, active)
    if ax_snapshot:
        prefix = "Action failed." if not success else "After action:"
        return f"{prefix} (DOM snapshot unavailable, showing accessibility tree)\n{ax_snapshot}"

    return blind_fallback_message(success, result)
