"""
Per-user WebSocket registry. Lets the backend push messages out to every
socket a given user has open. S5 reuses this for proactive agent pings.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict
from uuid import UUID

from fastapi import WebSocket


class ConnectionHub:
    def __init__(self) -> None:
        self._by_user: dict[UUID, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def register(self, user_id: UUID, ws: WebSocket) -> None:
        async with self._lock:
            self._by_user[user_id].add(ws)

    async def unregister(self, user_id: UUID, ws: WebSocket) -> None:
        async with self._lock:
            conns = self._by_user.get(user_id)
            if not conns:
                return
            conns.discard(ws)
            if not conns:
                del self._by_user[user_id]

    async def broadcast(self, user_id: UUID, payload: dict) -> None:
        async with self._lock:
            targets = list(self._by_user.get(user_id, ()))
        for ws in targets:
            try:
                await ws.send_json(payload)
            except Exception:
                pass

    def has_connections(self, user_id: UUID) -> bool:
        return bool(self._by_user.get(user_id))


hub = ConnectionHub()
