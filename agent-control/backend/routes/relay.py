"""
WebSocket relay endpoint for the Chrome Extension.
The extension connects here and forwards CDP commands to/from Chrome tabs.
"""

import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from services.relay.relay_manager import relay_manager

router = APIRouter()
logger = logging.getLogger("omnift.routes.relay")


@router.websocket("/ws/browser-relay")
async def browser_relay_ws(ws: WebSocket):
    """
    WebSocket endpoint for the Chrome Extension.

    Protocol:
    - Extension sends events: {"event": "connected", "version": "1.0"}
    - Extension sends events: {"event": "tab_attached", "tabId": 123, "url": "..."}
    - Backend sends commands: {"id": "uuid", "action": "navigate", "params": {...}}
    - Extension sends responses: {"id": "uuid", "success": true, "data": {...}}
    """
    await ws.accept()
    await relay_manager.register(ws)
    logger.info("Extension WebSocket accepted")

    try:
        while True:
            raw = await ws.receive_text()
            try:
                data = json.loads(raw)
                await relay_manager.handle_message(data)
            except json.JSONDecodeError:
                logger.warning(f"Non-JSON message from extension: {raw[:100]}")
    except WebSocketDisconnect:
        logger.info("Extension WebSocket disconnected")
    except Exception as e:
        logger.error(f"Extension WebSocket error: {e}")
    finally:
        await relay_manager.unregister()
