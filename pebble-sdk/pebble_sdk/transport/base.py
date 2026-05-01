"""Transport abstract base — yields a stream of typed pebble events."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Iterator

from pebble_sdk.events import Event


class Transport(ABC):
    """A connection to a pebble that produces a stream of Events.

    Implementations: UsbSerialTransport, BleTransport.
    """

    @abstractmethod
    def connect(self) -> None:
        """Open the underlying connection. Safe to call multiple times."""

    @abstractmethod
    def close(self) -> None:
        """Close the connection. Safe to call multiple times."""

    @abstractmethod
    def iter_events(self) -> Iterator[Event]:
        """Yield events until the connection closes or an unrecoverable error."""
