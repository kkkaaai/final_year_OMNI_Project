"""USB-CDC transport — parses the wire protocol from pyserial bytes.

This is a refactor of the inline parser that used to live in
`hardware/firmware/Jarvis/scripts/mic_check.py`. The framing rules are
documented in `hardware/PROTOCOL.md` §3.
"""

from __future__ import annotations

import logging
import time
from typing import Iterator, Optional

import serial
from serial.tools import list_ports

from pebble_sdk.events import (
    AudioClip,
    ButtonDown,
    ButtonUp,
    Event,
    Hello,
    MaxDuration,
    ProtocolError,
)
from pebble_sdk.transport.base import Transport

logger = logging.getLogger("pebble_sdk.transport.usb_serial")

DEFAULT_BAUD = 115200
POST_OPEN_SETTLE_S = 2.0   # ESP32 resets on port open; let it enumerate
READLINE_TIMEOUT_S = 2.0
BINARY_READ_MIN_DEADLINE_S = 5.0

# Firmware caps recordings at 10 s @ 16 kHz / 16-bit mono = 320_000 bytes.
# We allow 2x that (30 s of 16/16/1) as a future-proofing cushion while
# keeping a hard ceiling on how much a single AUDIO_START line can make us
# allocate — a corrupted or hostile device can't ask us to read 4 GB.
MAX_AUDIO_BYTES = 16_000 * 2 * 1 * 30   # 960_000

# After binary payload, firmware writes one blank line + "EVT AUDIO_END".
# 5 tolerates stray diagnostic lines (ERR ..., PSRAM banners) slipping in.
MAX_AUDIO_END_SCAN_LINES = 5


def find_esp32_port() -> Optional[str]:
    """Best-effort autodetect of the pebble's USB-CDC port on macOS/Linux."""
    for p in list_ports.comports():
        dev = p.device or ""
        desc = (p.description or "").lower()
        if "usbmodem" in dev.lower() or "usbserial" in dev.lower():
            return dev
        if "esp32" in desc or "cdc" in desc:
            return dev
    return None


class UsbSerialTransport(Transport):
    """Reads the pebble event stream from a USB-CDC serial port."""

    def __init__(
        self,
        port: Optional[str] = None,
        baud: int = DEFAULT_BAUD,
        timeout: float = READLINE_TIMEOUT_S,
    ) -> None:
        self._requested_port = port
        self._baud = baud
        self._timeout = timeout
        self._ser: Optional[serial.Serial] = None

    # --- Transport interface ---

    def connect(self) -> None:
        if self._ser is not None:
            return
        port = self._requested_port or find_esp32_port()
        if not port:
            raise ProtocolError(
                "No USB serial port found for pebble. Pass port=/dev/tty.usbmodem... "
                "or check the cable."
            )
        logger.info("Opening %s @ %d", port, self._baud)
        self._ser = serial.Serial(port, self._baud, timeout=self._timeout)
        time.sleep(POST_OPEN_SETTLE_S)
        self._ser.reset_input_buffer()

    def close(self) -> None:
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None

    def iter_events(self) -> Iterator[Event]:
        if self._ser is None:
            self.connect()
        assert self._ser is not None
        ser = self._ser

        while True:
            try:
                line = self._read_line(ser)
            except serial.SerialException as e:
                logger.info("Serial closed: %s", e)
                return
            if not line:
                continue

            event = self._parse_line(line, ser)
            if event is not None:
                yield event

    # --- Parsing ---

    def _parse_line(self, line: str, ser: serial.Serial) -> Optional[Event]:
        if line.startswith("EVT HELLO"):
            fields = _parse_kv(line.split()[2:])
            try:
                return Hello(
                    version=int(fields.get("version", 1)),
                    device=str(fields.get("device", "unknown")),
                    fw=str(fields.get("fw", "?")),
                )
            except ValueError as e:
                raise ProtocolError(f"Bad HELLO line: {line!r}") from e

        if line.startswith("EVT BUTTON_DOWN"):
            return ButtonDown()

        if line.startswith("EVT BUTTON_UP"):
            return ButtonUp()

        if line.startswith("EVT MAX_DURATION"):
            return MaxDuration()

        if line.startswith("EVT AUDIO_START"):
            fields = _parse_kv(line.split()[2:])
            try:
                nbytes = int(fields.get("bytes", 0))
                sr     = int(fields.get("sr", 16000))
                bits   = int(fields.get("bits", 16))
                ch     = int(fields.get("ch", 1))
            except ValueError as e:
                raise ProtocolError(f"Bad AUDIO_START line: {line!r}") from e

            if nbytes < 0 or nbytes > MAX_AUDIO_BYTES:
                raise ProtocolError(
                    f"AUDIO_START bytes={nbytes} exceeds cap of {MAX_AUDIO_BYTES}"
                )

            pcm = b"" if nbytes == 0 else _read_exact(ser, nbytes)

            for _ in range(MAX_AUDIO_END_SCAN_LINES):
                tail = self._read_line(ser)
                if tail.startswith("EVT AUDIO_END"):
                    break

            return AudioClip(pcm=pcm, sr=sr, bits=bits, ch=ch)

        # Free-form diagnostic lines (READY banner, stray prints, ERR): log and skip.
        if line.startswith("ERR "):
            logger.warning("pebble: %s", line)
        else:
            logger.debug("pebble dev: %s", line)
        return None

    def _read_line(self, ser: serial.Serial) -> str:
        raw = ser.readline()
        return raw.decode("utf-8", errors="replace").rstrip("\r\n")


# --- Helpers ---

def _parse_kv(tokens) -> dict:
    out: dict = {}
    for tok in tokens:
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k] = v
    return out


def _read_exact(ser: serial.Serial, n: int) -> bytes:
    buf = bytearray()
    deadline = time.time() + max(BINARY_READ_MIN_DEADLINE_S, n / 2000.0)
    while len(buf) < n and time.time() < deadline:
        chunk = ser.read(n - len(buf))
        if chunk:
            buf.extend(chunk)
    if len(buf) < n:
        raise ProtocolError(f"Short audio read: got {len(buf)} of {n} bytes")
    return bytes(buf)
