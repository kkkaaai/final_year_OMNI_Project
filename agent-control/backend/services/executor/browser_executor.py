"""
Browser control via Chrome Extension relay.
This is the PRIMARY executor for all web-based tasks.

The Chrome Extension attaches to tabs via chrome.debugger and forwards
CDP commands over WebSocket. This replaces the previous direct CDP/Playwright approach.
"""

import asyncio
import logging
import re
from typing import Optional

from core.constants import (
    CHAR_TYPE_DELAY_MS,
    PER_CHAR_TIMEOUT_S,
    MIN_TYPE_TIMEOUT_S,
    OMNI_SIGNATURE,
    SIGNATURE_MIN_LENGTH,
)
from services.executor._browser_common import normalize_selector as _normalize_selector
from services.relay.relay_manager import relay_manager

logger = logging.getLogger("omnift.executor.browser")


class BrowserExecutor:
    """Browser control via Chrome Extension WebSocket relay."""

    async def is_connected(self) -> bool:
        """Check if the extension is connected and has an attached tab."""
        return relay_manager.is_connected and relay_manager.has_attached_tab

    async def navigate(self, url: str) -> dict:
        """Navigate the attached tab to a URL."""
        result = await relay_manager.send_command("navigate", {"url": url})
        if result.get("success"):
            return {"success": True, "message": f"Navigated to {url}"}
        return {"success": False, "message": result.get("error", "Navigation failed")}

    async def click(self, selector: str) -> dict:
        """Click an element using multi-strategy fallback (CSS -> text -> role)."""
        text_selector = _normalize_selector(selector)

        result = await relay_manager.send_command("click", {
            "selector": selector,
            "strategy": "css",
        })
        if result.get("success"):
            return {"success": True, "message": f"Clicked: {selector}"}

        result = await relay_manager.send_command("click", {
            "selector": text_selector,
            "strategy": "text",
        })
        if result.get("success"):
            return {"success": True, "message": f"Clicked text: {text_selector}"}

        result = await relay_manager.send_command("click", {
            "selector": text_selector,
            "strategy": "role",
        })
        if result.get("success"):
            return {"success": True, "message": f"Clicked button: {text_selector}"}

        return {"success": False, "message": f"Element not found: {selector}"}

    async def fill(self, selector: str, text: str) -> dict:
        """Type into an input field progressively (character by character).

        Uses cmdFill's element-finding logic + CDP Input.insertText per char.
        Falls back to bulk JS fill if progressive typing fails.
        """
        # Append OMNI signature to long-form content (only if not already present)
        if len(text) >= SIGNATURE_MIN_LENGTH and not text.rstrip().endswith(OMNI_SIGNATURE.strip()):
            text = text + OMNI_SIGNATURE

        # Primary: progressive typing (find element + type char by char, all in one command)
        for strategy in ("css", "placeholder", "label"):
            result = await relay_manager.send_command("fill", {
                "selector": selector,
                "value": text,
                "strategy": strategy,
                "progressive": True,
                "charDelay": CHAR_TYPE_DELAY_MS,
            }, timeout=max(MIN_TYPE_TIMEOUT_S, len(text) * PER_CHAR_TIMEOUT_S))
            if result.get("success"):
                logger.info(f"Progressive typed {len(text)} chars via {strategy}")
                return {"success": True, "message": f"Typed '{text[:50]}' progressively"}

        # Fallback: bulk JS fill
        logger.info("Progressive typing failed, falling back to bulk fill")
        for strategy in ("css", "placeholder", "label"):
            result = await relay_manager.send_command("fill", {
                "selector": selector,
                "value": text,
                "strategy": strategy,
            })
            if result.get("success"):
                return {"success": True, "message": f"Filled '{selector}' with: {text[:50]}"}

        return {"success": False, "message": f"Input not found: {selector}"}

    async def get_snapshot(self) -> dict:
        """Get a structured accessibility snapshot of the current page."""
        result = await relay_manager.send_command("snapshot", {}, timeout=20.0)
        if result.get("success"):
            data = result.get("data", {})
            return {
                "success": True,
                "message": f"Snapshot of {data.get('title', 'page')}",
                "snapshot": data.get("snapshot"),
                "url": data.get("url"),
                "title": data.get("title"),
            }
        return {
            "success": False,
            "message": result.get("error", "Snapshot failed"),
            "snapshot": None,
        }

    async def wait(self, seconds: float = 1.0) -> dict:
        """Wait for a specified time (for page loads, animations, etc.)."""
        await asyncio.sleep(seconds)
        return {"success": True, "message": f"Waited {seconds}s"}

    async def get_page_url(self) -> Optional[str]:
        """Get the current page URL from the attached tab."""
        tab_info = relay_manager.attached_tab_info
        if tab_info:
            return tab_info.get("url")
        return None
