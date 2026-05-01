"""Dev-mode WebSocket bridge between a USB-connected pebble and the companion app.

Lets us iterate on the phone app with real pebble audio without waiting for BLE
hardware bring-up. Wraps the existing `pebble-sdk` PebbleClient — we do not
re-parse the wire protocol here.

Wire protocol (app side):
    Mac -> App: JSON per event (see EVENT_SCHEMA below)
    App -> Mac: JSON per command (see COMMAND_SCHEMA below)
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import logging
import signal
import threading
from contextlib import suppress
from typing import Any

import websockets
from websockets.asyncio.server import ServerConnection, serve

from pebble_sdk import PebbleClient
from pebble_sdk.events import AudioClip, Hello

logger = logging.getLogger("bridge")


# ------------------------------------------------------------------ Pebble side

class PebbleHub:
    """Wraps a PebbleClient and fans events out to all connected WS clients.

    One pebble, many listening phones. Commands flow the other way: any phone
    can send a command; we forward to the pebble transport (haptic / led).
    """

    def __init__(self, loop: asyncio.AbstractEventLoop, pebble_port: str | None):
        self._loop = loop
        self._clients: set[ServerConnection] = set()
        self._clients_lock = threading.Lock()
        self._press_start_ms: float | None = None

        kwargs = {"port": pebble_port} if pebble_port else {}
        self._client = PebbleClient.auto(**kwargs)
        self._client.on_hello(self._on_hello)
        self._client.on_button_down(self._on_button_down)
        self._client.on_button_up(self._on_button_up)
        self._client.on_audio_clip(self._on_audio_clip)
        self._client.on_max_duration(self._on_max_duration)

        self._thread: threading.Thread | None = None

    # --- Client bookkeeping ---

    def register(self, ws: ServerConnection) -> None:
        with self._clients_lock:
            self._clients.add(ws)

    def unregister(self, ws: ServerConnection) -> None:
        with self._clients_lock:
            self._clients.discard(ws)

    def broadcast(self, payload: dict[str, Any]) -> None:
        """Called from the pebble thread. Schedules sends on the asyncio loop."""
        message = json.dumps(payload)
        with self._clients_lock:
            targets = list(self._clients)
        for ws in targets:
            asyncio.run_coroutine_threadsafe(_safe_send(ws, message), self._loop)

    # --- Pebble callbacks (run on pebble-sdk thread) ---

    def _on_hello(self, hello: Hello) -> None:
        logger.info("pebble hello: device=%s fw=%s version=%d",
                    hello.device, hello.fw, hello.version)
        self.broadcast({
            "type": "hello",
            "version": hello.version,
            "device": hello.device,
            "fw": hello.fw,
        })

    def _on_button_down(self) -> None:
        self._press_start_ms = _now_ms()
        self.broadcast({"type": "button_down"})

    def _on_button_up(self) -> None:
        self.broadcast({"type": "button_up"})

    def _on_audio_clip(self, clip: AudioClip) -> None:
        duration_ms = _press_duration_ms(self._press_start_ms, clip)
        self._press_start_ms = None
        self.broadcast({
            "type": "audio_clip",
            "clip": {
                "pcmB64": base64.b64encode(clip.pcm).decode("ascii"),
                "sampleRate": clip.sr,
                "bits": clip.bits,
                "channels": clip.ch,
            },
            "pressDurationMs": duration_ms,
        })

    def _on_max_duration(self) -> None:
        self.broadcast({"type": "max_duration"})

    # --- Command handling (run on asyncio thread) ---

    def handle_command(self, cmd: dict[str, Any]) -> None:
        # PebbleClient doesn't currently expose command sending; this is a
        # placeholder that logs. When the SDK adds send_command, wire it here.
        logger.info("command from app (not yet forwarded to pebble): %r", cmd)

    # --- Lifecycle ---

    def start(self) -> None:
        self._thread = self._client.run_in_thread()
        logger.info("pebble-sdk thread started")

    def stop(self) -> None:
        self._client.stop()
        if self._thread is not None:
            self._thread.join(timeout=2.0)


async def _safe_send(ws: ServerConnection, message: str) -> None:
    with suppress(websockets.ConnectionClosed):
        await ws.send(message)


def _now_ms() -> float:
    import time
    return time.monotonic() * 1000


def _press_duration_ms(started_ms: float | None, clip: AudioClip) -> int:
    if started_ms is not None:
        return max(0, int(_now_ms() - started_ms))
    # Fallback: use audio duration (current firmware folds button_up into
    # audio_clip, so we sometimes miss the button_down timestamp).
    return max(0, int(clip.duration_s * 1000))


# ------------------------------------------------------------------- WS side

async def _handle_client(hub: PebbleHub, ws: ServerConnection) -> None:
    peer = ws.remote_address
    logger.info("client connected: %s", peer)
    hub.register(ws)
    try:
        async for raw in ws:
            try:
                cmd = json.loads(raw if isinstance(raw, str) else raw.decode("utf-8"))
            except json.JSONDecodeError:
                logger.warning("dropping malformed JSON from %s", peer)
                continue
            hub.handle_command(cmd)
    finally:
        hub.unregister(ws)
        logger.info("client disconnected: %s", peer)


async def _amain(host: str, port: int, pebble_port: str | None) -> None:
    loop = asyncio.get_running_loop()
    hub = PebbleHub(loop, pebble_port)
    hub.start()

    shutdown = asyncio.Event()

    def _on_sigterm(*_: Any) -> None:
        shutdown.set()

    with suppress(NotImplementedError):
        loop.add_signal_handler(signal.SIGINT, _on_sigterm)
        loop.add_signal_handler(signal.SIGTERM, _on_sigterm)

    async with serve(lambda ws: _handle_client(hub, ws), host, port):
        logger.info("WebSocket bridge listening on ws://%s:%d", host, port)
        await shutdown.wait()

    hub.stop()
    logger.info("shutdown complete")


def main() -> None:
    parser = argparse.ArgumentParser(description="OMNI dev-mode WebSocket bridge")
    parser.add_argument("--host", default="0.0.0.0",
                        help="WebSocket bind address (default: 0.0.0.0 — LAN-reachable)")
    parser.add_argument("--port", type=int, default=8765,
                        help="WebSocket port (default: 8765)")
    parser.add_argument("--pebble-port", default=None,
                        help="Override pebble USB device (default: autodetect)")
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args()

    logging.basicConfig(
        level=args.log_level.upper(),
        format="%(asctime)s [%(name)s] %(message)s",
    )

    try:
        asyncio.run(_amain(args.host, args.port, args.pebble_port))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
