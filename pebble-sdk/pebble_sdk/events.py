"""Typed events yielded by pebble transports.

See hardware/PROTOCOL.md for the wire format. Events are transport-agnostic:
the same types come out of USB-CDC and BLE transports.
"""

from dataclasses import dataclass
from typing import Union


@dataclass(frozen=True)
class Hello:
    """Boot banner. Emitted once per connection."""
    version: int
    device: str
    fw: str


@dataclass(frozen=True)
class ButtonDown:
    """User pressed the record button."""


@dataclass(frozen=True)
class ButtonUp:
    """User released the record button. Optional — current firmware folds this into AudioClip."""


@dataclass(frozen=True)
class AudioClip:
    """A completed audio recording (button-down to button-up)."""
    pcm: bytes
    sr: int
    bits: int
    ch: int

    @property
    def duration_s(self) -> float:
        bytes_per_sample = max(1, self.bits // 8)
        frame_bytes = bytes_per_sample * max(1, self.ch)
        return len(self.pcm) / (self.sr * frame_bytes)


@dataclass(frozen=True)
class MaxDuration:
    """Firmware auto-stopped a recording that hit the duration cap."""


class ProtocolError(Exception):
    """Raised when a transport sees malformed or unsupported protocol data."""


Event = Union[Hello, ButtonDown, ButtonUp, AudioClip, MaxDuration]
