"""
WebSocket endpoint for real-time agentic loop.

Protocol:
  Client -> Server: start_task, cancel_task, heartbeat, user_reply, observation
  Server -> Client: heartbeat_ack, task_started, step_update, ask_user, done, failed, error
"""

import asyncio
import json
import logging
import uuid

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from core.constants import MAX_SCREENSHOT_B64_LEN, MAX_BROWSER_URL_LEN
from core.dependencies import get_orchestrator, get_executor_router, get_memory_search
from core.input_sources import prefix_screen_context
from services.executor.router import BROWSER_APPS
from core.snapshot_helpers import (
    get_page_snapshot,
    observe_after as _shared_observe_after,
)

router = APIRouter()
logger = logging.getLogger("omnift.ws_agent")

orchestrator = get_orchestrator()
executor_router = get_executor_router()
memory_search = get_memory_search()


async def _send_json(ws: WebSocket, msg: dict) -> bool:
    """Send a JSON message to the WebSocket client. Returns False on failure."""
    try:
        await ws.send_text(json.dumps(msg))
        return True
    except Exception:
        return False


async def _execute_action(action) -> dict:
    return await executor_router.execute_single(action)


async def _observe_after(action, result: dict) -> str | None:
    """Delegate to shared observation builder in snapshot_helpers."""
    return await _shared_observe_after(executor_router, action, result)




# ---------------------------------------------------------------------------
# WebSocket endpoint
# ---------------------------------------------------------------------------

@router.websocket("/ws/agent")
async def agent_websocket(ws: WebSocket):
    await ws.accept()
    logger.info("Agent WebSocket connected")

    # Auth token: prefer first-message handshake, fall back to query param (dev mode)
    auth_token = ws.query_params.get("token")

    # Connection-scoped state (not global — safe for multiple clients)
    active_tasks: dict[str, asyncio.Event] = {}  # task_id -> cancel event
    pending_replies: dict[str, asyncio.Future] = {}  # task_id -> ask_user future
    running_task: asyncio.Task | None = None

    try:
        while True:
            raw_text = await ws.receive_text()
            try:
                raw = json.loads(raw_text)
            except json.JSONDecodeError:
                continue

            msg_type = raw.get("type", "")

            # --- Auth handshake (preferred over query param) ---
            if msg_type == "auth":
                auth_token = str(raw.get("token", ""))[:4096] or None
                logger.info("Auth token received via handshake")
                continue

            # --- Heartbeat ---
            if msg_type == "heartbeat":
                await _send_json(ws, {"type": "heartbeat_ack"})
                continue

            # --- Cancel task ---
            if msg_type == "cancel_task":
                task_id = raw.get("task_id", "")
                cancel_ev = active_tasks.get(task_id)
                if cancel_ev:
                    cancel_ev.set()
                    logger.info("Task %s cancelled", task_id[:8])
                # Resolve any pending ask_user so the loop can exit
                fut = pending_replies.pop(task_id, None)
                if fut and not fut.done():
                    fut.set_result("Cancel")
                continue

            # --- User reply (for ask_user) ---
            if msg_type == "user_reply":
                task_id = raw.get("task_id", "")
                answer = str(raw.get("answer", ""))[:500]
                fut = pending_replies.pop(task_id, None)
                if fut and not fut.done():
                    fut.set_result(answer)
                    logger.info("User replied to %s: %s", task_id[:8], answer[:50])
                continue

            # --- Start task ---
            if msg_type == "start_task":
                # Cancel any existing task first
                if running_task and not running_task.done():
                    running_task.cancel()

                # Accept fresh auth token per-task (JWT may have been refreshed)
                task_token = raw.get("auth_token")
                if task_token and isinstance(task_token, str):
                    auth_token = task_token[:4096]

                transcript = str(raw.get("transcript", ""))[:500]
                context = raw.get("context", {})
                active_app = str(context.get("active_app", "Finder"))
                # Raw value is only accepted if it appears in the canonical
                # set; core.input_sources.normalize() drops anything else to
                # keep untrusted strings out of the LLM context.
                input_source = raw.get("input_source") or context.get("input_source")
                if input_source is not None:
                    input_source = str(input_source)[:64]

                # Validate and cap inputs
                browser_url = context.get("browser_url")
                if browser_url and isinstance(browser_url, str):
                    browser_url = browser_url[:MAX_BROWSER_URL_LEN]
                else:
                    browser_url = None

                screenshot_b64 = context.get("screenshot_b64")
                if screenshot_b64 and isinstance(screenshot_b64, str):
                    if len(screenshot_b64) > MAX_SCREENSHOT_B64_LEN:
                        screenshot_b64 = None
                        logger.warning("Screenshot too large, skipping")
                else:
                    screenshot_b64 = None

                task_id = str(uuid.uuid4())
                cancel_event = asyncio.Event()
                active_tasks[task_id] = cancel_event

                await _send_json(ws, {
                    "type": "task_started",
                    "task_id": task_id,
                })

                running_task = asyncio.create_task(
                    _run_task(
                        ws=ws,
                        task_id=task_id,
                        transcript=transcript,
                        active_app=active_app,
                        browser_url=browser_url,
                        screenshot_b64=screenshot_b64,
                        cancel_event=cancel_event,
                        active_tasks=active_tasks,
                        pending_replies=pending_replies,
                        auth_token=auth_token,
                        input_source=input_source,
                    )
                )
                continue

    except WebSocketDisconnect:
        logger.info("Agent WebSocket disconnected")
    except Exception as e:
        logger.error("Agent WebSocket error: %s", e)
    finally:
        # Clean up only this connection's tasks
        if running_task and not running_task.done():
            running_task.cancel()
        for cancel_ev in active_tasks.values():
            cancel_ev.set()
        active_tasks.clear()
        for fut in pending_replies.values():
            if not fut.done():
                fut.set_result("Cancel")
        pending_replies.clear()


async def _run_task(
    ws: WebSocket,
    task_id: str,
    transcript: str,
    active_app: str,
    browser_url: str | None,
    screenshot_b64: str | None,
    cancel_event: asyncio.Event,
    active_tasks: dict[str, asyncio.Event],
    pending_replies: dict[str, asyncio.Future],
    auth_token: str | None = None,
    input_source: str | None = None,
):
    """Run the orchestrator agentic loop and stream results back via WebSocket."""
    try:
        # Re-index memory
        memory_search.index_all()

        # Build screen context (input_source tag is normalized against the
        # canonical set — untrusted client values never reach the LLM prompt).
        screen_context = prefix_screen_context(None, input_source)
        if browser_url:
            line = f"Browser URL: {browser_url}"
            screen_context = f"{screen_context}\n{line}" if screen_context else line
        if active_app in BROWSER_APPS:
            snapshot = await get_page_snapshot(executor_router, active_app)
            if snapshot:
                screen_context = f"{screen_context}\n\n{snapshot}" if screen_context else snapshot

        # ask_user callback: sends question to Mac, waits for reply
        async def ask_user_fn(question: str, options: list[str] | None) -> str:
            await _send_json(ws, {
                "type": "ask_user",
                "task_id": task_id,
                "question": question,
                "options": options,
            })
            loop = asyncio.get_running_loop()
            fut: asyncio.Future[str] = loop.create_future()
            pending_replies[task_id] = fut
            try:
                return await asyncio.wait_for(fut, timeout=300.0)
            except asyncio.TimeoutError:
                return "No response received."

        # step_update callback: sends progress to Mac
        async def step_update_fn(step: int, description: str):
            # Conversation mode: orchestrator prefixes with "conversation:"
            if description.startswith("conversation:"):
                conv_message = description[len("conversation:"):]
                await _send_json(ws, {
                    "type": "conversation",
                    "task_id": task_id,
                    "message": conv_message,
                })
                return
            await _send_json(ws, {
                "type": "step_update",
                "task_id": task_id,
                "step": step,
                "description": description,
            })

        # narration callback: sends spoken text to Mac for TTS accessibility
        async def narration_fn(text: str):
            await _send_json(ws, {
                "type": "narration",
                "task_id": task_id,
                "text": text,
            })

        # Run the agentic loop
        results, memories_recalled, summary, _execution_id = await orchestrator.run(
            transcript=transcript,
            frontmost_app=active_app,
            execute_fn=_execute_action,
            screen_context=screen_context or None,
            screenshot_b64=screenshot_b64,
            observe_fn=_observe_after,
            cancel_event=cancel_event,
            ask_user_fn=ask_user_fn,
            step_update_fn=step_update_fn,
            narration_fn=narration_fn,
            auth_token=auth_token,
        )

        if cancel_event.is_set():
            await _send_json(ws, {
                "type": "failed",
                "task_id": task_id,
                "reason": "Task cancelled.",
            })
        else:
            all_success = (
                all(r.success for r in results) if results
                else (summary != "" and not summary.startswith("Model error"))
            )
            await _send_json(ws, {
                "type": "done",
                "task_id": task_id,
                "message": summary,
                "success": all_success,
                "actions_executed": len(results),
            })

    except asyncio.CancelledError:
        logger.info("Task %s cancelled (asyncio)", task_id[:8])
        await _send_json(ws, {
            "type": "failed",
            "task_id": task_id,
            "reason": "Task cancelled.",
        })
    except Exception as e:
        reason = str(e)[:500]
        # Scrub auth token from error messages to prevent leaking JWTs in logs
        if auth_token:
            reason = reason.replace(auth_token, "[REDACTED]")
        logger.error("Task %s failed: %s", task_id[:8], reason)
        await _send_json(ws, {
            "type": "failed",
            "task_id": task_id,
            "reason": reason,
        })
    finally:
        active_tasks.pop(task_id, None)
        pending_replies.pop(task_id, None)
