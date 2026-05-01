"""Plug-and-play client SDK for the OMNI pebble.

Public API:
    from pebble_sdk import PebbleClient
    from pebble_sdk.events import Hello, ButtonDown, ButtonUp, AudioClip, MaxDuration

Wire protocol: hardware/PROTOCOL.md (version 1).
"""

from pebble_sdk.client import PebbleClient
from pebble_sdk.events import (
    AudioClip,
    ButtonDown,
    ButtonUp,
    Event,
    Hello,
    MaxDuration,
    ProtocolError,
)

__all__ = [
    "PebbleClient",
    "Event",
    "Hello",
    "ButtonDown",
    "ButtonUp",
    "AudioClip",
    "MaxDuration",
    "ProtocolError",
]

PROTOCOL_VERSION = 1
