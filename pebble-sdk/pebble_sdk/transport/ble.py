"""BLE transport — stub pending the battery / power-delivery fix.

The wire-protocol contract is defined in `hardware/PROTOCOL.md` §4. When the
battery lands, implement this against `bleak` using the UUIDs in
`hardware/firmware/Jarvis/test_02_ble_mic/config.h`. No consumer code needs to
change — `PebbleClient` will just prefer BLE when a device is advertising.
"""

from __future__ import annotations

from typing import Iterator, Optional

from pebble_sdk.events import Event
from pebble_sdk.transport.base import Transport

DEVICE_NAME = "JarvisMic"
SERVICE_UUID = "4fafc201-1fb5-459e-8fcc-c5c9c331914b"
AUDIO_NOTIFY_CHAR_UUID = "beb5483e-36e1-4688-b7f5-ea07361b26a8"
COMMAND_WRITE_CHAR_UUID = "8d8218b6-97bc-4527-a8db-13094ac06b1d"

_NOT_READY = (
    "BLE transport is awaiting the battery / power-delivery fix — see "
    "hardware/PROTOCOL.md §4 and hardware/README.md. Use UsbSerialTransport "
    "for now; no consumer code needs to change when BLE lands."
)


class BleTransport(Transport):
    """Placeholder. Emits the same Event stream as USB once implemented."""

    def __init__(self, device_name: Optional[str] = DEVICE_NAME) -> None:
        self._device_name = device_name

    def connect(self) -> None:
        raise NotImplementedError(_NOT_READY)

    def close(self) -> None:
        # Safe no-op so higher-level cleanup paths don't crash.
        return

    def iter_events(self) -> Iterator[Event]:
        raise NotImplementedError(_NOT_READY)
