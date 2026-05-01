"""High-level PebbleClient — registers callbacks, runs a transport event loop.

Keeps consumers transport-ignorant: the same code works for USB today and BLE
once the battery lands.
"""

from __future__ import annotations

import logging
import threading
from typing import Callable, Optional

from pebble_sdk.events import (
    AudioClip,
    ButtonDown,
    ButtonUp,
    Event,
    Hello,
    MaxDuration,
)
from pebble_sdk.transport.base import Transport

logger = logging.getLogger("pebble_sdk")

SUPPORTED_PROTOCOL_VERSION = 1


class PebbleClient:
    """Callback-based client over a pluggable transport."""

    def __init__(self, transport: Transport):
        self._transport = transport
        self._on_hello: Optional[Callable[[Hello], None]] = None
        self._on_button_down: Optional[Callable[[], None]] = None
        self._on_button_up: Optional[Callable[[], None]] = None
        self._on_audio_clip: Optional[Callable[[AudioClip], None]] = None
        self._on_max_duration: Optional[Callable[[], None]] = None
        self._stop = threading.Event()

    # --- Construction helpers ---

    @classmethod
    def auto(cls, **kwargs) -> "PebbleClient":
        """Pick a transport automatically.

        Today: returns USB. When BLE lands, this will prefer BLE-advertising
        devices and fall back to USB. `kwargs` are forwarded to the transport.
        """
        from pebble_sdk.transport.usb_serial import UsbSerialTransport
        return cls(UsbSerialTransport(**kwargs))

    # --- Callback registration ---

    def on_hello(self, fn: Callable[[Hello], None]) -> None:
        self._on_hello = fn

    def on_button_down(self, fn: Callable[[], None]) -> None:
        self._on_button_down = fn

    def on_button_up(self, fn: Callable[[], None]) -> None:
        self._on_button_up = fn

    def on_audio_clip(self, fn: Callable[[AudioClip], None]) -> None:
        self._on_audio_clip = fn

    def on_max_duration(self, fn: Callable[[], None]) -> None:
        self._on_max_duration = fn

    # --- Lifecycle ---

    def run(self) -> None:
        """Block, consuming events until stopped or the transport closes."""
        self._stop.clear()
        self._transport.connect()
        try:
            for event in self._transport.iter_events():
                if self._stop.is_set():
                    break
                self._dispatch(event)
        finally:
            self._transport.close()

    def run_in_thread(self) -> threading.Thread:
        """Run the event loop in a background daemon thread."""
        t = threading.Thread(target=self.run, name="pebble-sdk", daemon=True)
        t.start()
        return t

    def stop(self) -> None:
        """Request a graceful shutdown of the event loop."""
        self._stop.set()
        self._transport.close()

    # --- Internal ---

    def _dispatch(self, event: Event) -> None:
        if isinstance(event, Hello):
            if event.version > SUPPORTED_PROTOCOL_VERSION:
                logger.warning(
                    "pebble advertises protocol v%d but SDK supports v%d; "
                    "update pebble-sdk (see hardware/PROTOCOL.md)",
                    event.version, SUPPORTED_PROTOCOL_VERSION,
                )
            cb = self._on_hello
            if cb:
                cb(event)
        elif isinstance(event, ButtonDown):
            cb = self._on_button_down
            if cb:
                cb()
        elif isinstance(event, ButtonUp):
            cb = self._on_button_up
            if cb:
                cb()
        elif isinstance(event, AudioClip):
            cb = self._on_audio_clip
            if cb:
                cb(event)
        elif isinstance(event, MaxDuration):
            cb = self._on_max_duration
            if cb:
                cb()
