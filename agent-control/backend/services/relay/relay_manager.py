"""
Relay Manager -- WebSocket bridge to the Chrome Extension.
Manages connection lifecycle, command routing, and response correlation.
"""

import asyncio
import json
import logging
import uuid
from typing import Optional

from fastapi import WebSocket

logger = logging.getLogger("omnift.relay")


class RelayManager:
    """Manages the WebSocket connection to the Chrome extension."""

    def __init__(self):
        self._ws: Optional[WebSocket] = None
        self._pending: dict[str, asyncio.Future] = {}
        self._attached_tab: Optional[dict] = None
        self._extension_version: Optional[str] = None
        self._lock = asyncio.Lock()

    # -- Connection state --

    @property
    def is_connected(self) -> bool:
        return self._ws is not None

    @property
    def has_attached_tab(self) -> bool:
        return self._attached_tab is not None

    @property
    def attached_tab_info(self) -> Optional[dict]:
        return self._attached_tab

    # -- WebSocket lifecycle --

    async def register(self, ws: WebSocket):
        """Register a new extension WebSocket connection."""
        async with self._lock:
            if self._ws is not None:
                try:
                    await self._ws.close(code=1000, reason="Replaced by new connection")
                except Exception:
                    pass
                self._cancel_all_pending("Extension reconnected")
            self._ws = ws
            self._attached_tab = None
            logger.info("Chrome extension connected via WebSocket")

    async def unregister(self):
        """Handle extension disconnection."""
        async with self._lock:
            self._ws = None
            self._attached_tab = None
            self._extension_version = None
            self._cancel_all_pending("Extension disconnected")
            logger.info("Chrome extension disconnected")

    def _cancel_all_pending(self, reason: str):
        """Cancel all pending command futures."""
        for cmd_id, future in self._pending.items():
            if not future.done():
                future.set_result({
                    "id": cmd_id,
                    "success": False,
                    "error": reason,
                })
        self._pending.clear()

    # -- Message handling --

    async def handle_message(self, data: dict):
        """Process a message from the extension."""
        if "event" in data:
            await self._handle_event(data)
        elif "id" in data:
            await self._handle_response(data)
        else:
            logger.warning(f"Unknown message from extension: {data}")

    async def _handle_event(self, data: dict):
        """Handle extension events (connected, tab_attached, tab_detached)."""
        async with self._lock:
            event = data.get("event")
            if event == "connected":
                self._extension_version = data.get("version")
                logger.info(f"Extension identified: v{self._extension_version}")
            elif event == "tab_attached":
                self._attached_tab = {
                    "tabId": data.get("tabId"),
                    "url": data.get("url", ""),
                    "title": data.get("title", ""),
                }
                logger.info(f"Tab attached: {self._attached_tab['url']}")
            elif event == "tab_detached":
                self._attached_tab = None
                logger.info("Tab detached")
            elif event == "tab_updated":
                if self._attached_tab:
                    self._attached_tab["url"] = data.get("url", self._attached_tab["url"])
                    self._attached_tab["title"] = data.get("title", self._attached_tab.get("title", ""))

    async def _handle_response(self, data: dict):
        """Correlate a response to its pending command."""
        async with self._lock:
            cmd_id = data.get("id")
            future = self._pending.pop(cmd_id, None)
            if future and not future.done():
                future.set_result(data)
            elif future is None:
                logger.warning(f"Response for unknown command ID: {cmd_id}")

    # -- Command sending --

    async def send_command(
        self,
        action: str,
        params: dict | None = None,
        timeout: float = 15.0,
    ) -> dict:
        """Send a command to the extension and await the response."""
        if not self._ws:
            return {"success": False, "error": "Extension not connected"}

        if not self._attached_tab and action != "ping":
            return {"success": False, "error": "No tab attached in extension"}

        cmd_id = str(uuid.uuid4())
        message = {
            "id": cmd_id,
            "action": action,
            "params": params or {},
        }

        loop = asyncio.get_event_loop()
        future = loop.create_future()
        self._pending[cmd_id] = future

        try:
            await self._ws.send_json(message)
        except Exception as e:
            self._pending.pop(cmd_id, None)
            return {"success": False, "error": f"Failed to send command: {e}"}

        try:
            result = await asyncio.wait_for(future, timeout=timeout)
            return result
        except asyncio.TimeoutError:
            self._pending.pop(cmd_id, None)
            return {"success": False, "error": f"Command timed out after {timeout}s"}


# Singleton instance used by WebSocket route and BrowserExecutor
relay_manager = RelayManager()
