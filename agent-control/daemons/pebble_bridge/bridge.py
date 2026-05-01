"""pebble_bridge — glue daemon.

Pipeline:
    pebble (USB/BLE)
      -> pebble-sdk events
      -> whisper_transcribe()
      -> WebSocket /ws/agent  start_task  (with input_source tag)
      -> stdout: step_update / conversation / done / failed

Run (from repo root):
    ./agent-control/daemons/pebble_bridge/run.sh
    # or:
    python agent-control/daemons/pebble_bridge/bridge.py

Env:
    PEBBLE_BRIDGE_BACKEND_WS      default ws://localhost:8000/ws/agent
    PEBBLE_BRIDGE_SERIAL_PORT     pin a port (skips autodetect)
    PEBBLE_BRIDGE_AUTH_TOKEN      Bearer token forwarded as auth_token
    PEBBLE_BRIDGE_INPUT_SOURCE    tag sent to backend (default pebble_hw_usb)
    PEBBLE_BRIDGE_ACTIVE_APP      default Finder
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import signal
import sys
from pathlib import Path
from typing import Optional

# Force line-buffered stdout so prints show up immediately when the daemon is
# backgrounded (e.g. via run.sh > log).
try:
    sys.stdout.reconfigure(line_buffering=True)  # type: ignore[attr-defined]
except AttributeError:
    pass

# Make sibling `config.py` importable regardless of CWD or how bridge.py is invoked.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import websockets

from pebble_sdk import PebbleClient
from pebble_sdk.events import AudioClip
from pebble_sdk.transcribe import resolve_openai_key, whisper_transcribe
from pebble_sdk.transport.usb_serial import UsbSerialTransport

import config  # noqa: E402  (sibling module, not the backend one)

logger = logging.getLogger("pebble_bridge")


# --- SDK worker thread → asyncio bridge -------------------------------------
#
# The SDK runs its event loop in a plain daemon thread (PebbleClient.run_in_thread).
# Transcripts produced in that thread are handed to the asyncio loop via
# loop.call_soon_threadsafe(q.put_nowait, ...) — the asyncio.Queue itself is
# not thread-safe, but that call pattern is. A sentinel (None) pushed from a
# signal handler wakes up q.get() for a clean shutdown without leaking the
# SDK thread inside a blocking queue.get().

SHUTDOWN_SENTINEL: object = object()


def start_pebble_worker(
    transcripts: asyncio.Queue,
    loop: asyncio.AbstractEventLoop,
    api_key: str,
    port: Optional[str],
) -> PebbleClient:
    client = PebbleClient(UsbSerialTransport(port=port))

    client.on_hello(lambda h: print(f"[pebble] v{h.version} device={h.device} fw={h.fw}"))
    client.on_button_down(lambda: print("[pebble] recording..."))

    def handle_clip(clip: AudioClip) -> None:
        if not clip.pcm:
            print("[pebble] (empty clip, skipping)")
            return
        print(f"[pebble] transcribing {clip.duration_s:.1f}s...")
        try:
            text = whisper_transcribe(
                clip.pcm, sr=clip.sr, bits=clip.bits, ch=clip.ch, api_key=api_key,
            )
        except Exception as e:
            print(f"[pebble] whisper error: {e}")
            return
        if not text:
            print("[pebble] (empty transcript)")
            return
        print(f"[pebble] transcript: {text!r}")
        loop.call_soon_threadsafe(transcripts.put_nowait, text)

    client.on_audio_clip(handle_clip)
    client.run_in_thread()
    return client


# --- Backend WebSocket client -----------------------------------------------

async def run_agent_once(ws_url: str, transcript: str) -> None:
    """Open /ws/agent, send one start_task, stream updates until done/failed."""
    try:
        ws = await websockets.connect(ws_url, max_size=16 * 1024 * 1024)
    except Exception as e:
        print(f"[bridge] backend connect failed: {e}")
        return

    try:
        start_msg: dict = {
            "type": "start_task",
            "transcript": transcript,
            "input_source": config.INPUT_SOURCE_TAG,
            "context": {"active_app": config.DEFAULT_ACTIVE_APP},
        }
        if config.AUTH_TOKEN:
            start_msg["auth_token"] = config.AUTH_TOKEN

        await ws.send(json.dumps(start_msg))

        task_id: str | None = None
        async for raw in ws:
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue

            t = msg.get("type")
            if t == "task_started":
                task_id = msg.get("task_id")
            elif t == "step_update":
                print(f"  [{msg.get('step', '?')}] {msg.get('description', '')}")
            elif t == "conversation":
                print(f"  [chat] {msg.get('message', '')}")
            elif t == "ask_user":
                # Bridge has no stdin → auto-cancel so the backend doesn't hang.
                q = msg.get("question", "")
                opts = msg.get("options") or []
                print(f"  [ask_user] {q}  (options: {opts}) — auto-cancelling; "
                      f"rerun with a more specific transcript.")
                if task_id:
                    try:
                        await ws.send(json.dumps({"type": "cancel_task", "task_id": task_id}))
                    except Exception:
                        pass
            elif t == "narration":
                print(f"  [say] {msg.get('text', '')}")
            elif t == "done":
                print(f"[done] success={msg.get('success')} {msg.get('message', '')}")
                break
            elif t == "failed":
                print(f"[failed] {msg.get('reason', '')}")
                break
            elif t == "heartbeat_ack":
                pass
            else:
                logger.debug("unhandled ws msg: %s", msg)
    finally:
        try:
            await ws.close()
        except Exception:
            pass


# --- Main loop --------------------------------------------------------------

async def run(args) -> int:
    api_key = resolve_openai_key()
    if not api_key:
        print("OPENAI_API_KEY not found. Set env var or add it to .env.")
        return 1

    loop = asyncio.get_running_loop()
    transcripts: asyncio.Queue = asyncio.Queue()
    pebble = start_pebble_worker(
        transcripts, loop, api_key, port=args.port or config.PEBBLE_SERIAL_PORT,
    )

    print(f"[bridge] backend={args.ws_url}  source={config.INPUT_SOURCE_TAG}")
    print("[bridge] press SW4 on pebble to speak. Ctrl-C to exit.")

    def _on_signal() -> None:
        # Wake the main loop's get() so we exit cleanly instead of cancelling
        # a task wrapping a blocking thread-pool read.
        transcripts.put_nowait(SHUTDOWN_SENTINEL)

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _on_signal)
        except NotImplementedError:
            pass

    try:
        while True:
            item = await transcripts.get()
            if item is SHUTDOWN_SENTINEL:
                break
            await run_agent_once(args.ws_url, item)  # type: ignore[arg-type]
    finally:
        pebble.stop()

    print("[bridge] bye.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="OMNI pebble bridge daemon.")
    ap.add_argument("--port", default=None, help="Serial port (default: autodetect)")
    ap.add_argument("--ws-url", default=config.BACKEND_WS_URL, help="Backend WS URL")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        return asyncio.run(run(args))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
