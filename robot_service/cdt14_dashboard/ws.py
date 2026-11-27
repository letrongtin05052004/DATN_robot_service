"""WebSocket Hub for 10 Hz telemetry broadcast, batched logs, events, and teleop/E-STOP."""

from __future__ import annotations

import asyncio
from datetime import datetime
import time
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import WebSocket

from .auth import Session

TZ_VN = ZoneInfo("Asia/Ho_Chi_Minh")


class WebSocketHub:
    """Tracks authenticated WebSocket clients and broadcasts JSON frames."""

    def __init__(self) -> None:
        self._clients: dict[WebSocket, Session] = {}
        self._last_toast_at: dict[str, float] = {}

    @property
    def client_count(self) -> int:
        return len(self._clients)

    def register(self, ws: WebSocket, session: Session) -> None:
        self._clients[ws] = session

    def unregister(self, ws: WebSocket) -> Session | None:
        return self._clients.pop(ws, None)

    def should_send_lease_toast(self, sid: str) -> bool:
        now = time.monotonic()
        if now - self._last_toast_at.get(sid, -10.0) >= 2.0:
            self._last_toast_at[sid] = now
            return True
        return False

    async def broadcast(self, payload: dict[str, Any]) -> None:
        if not self._clients:
            return
        dead: list[WebSocket] = []
        for ws in list(self._clients.keys()):
            try:
                await asyncio.wait_for(ws.send_json(payload), timeout=0.4)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._clients.pop(ws, None)

    async def broadcast_event(self, kind: str, data: dict[str, Any]) -> None:
        await self.broadcast({
            "t": "event",
            "kind": kind,
            "ts": datetime.now(TZ_VN).isoformat(timespec="milliseconds"),
            "data": data,
        })
