"""Phase 2 Read-Only AI ADAM :8008/status poller (1 Hz, non-blocking httpx)."""

from __future__ import annotations

import httpx

from .state import StateStore


class AiStatusPoller:
    """Polls AI ADAM /status endpoint once per second to track AI & Tablet health."""

    def __init__(self, base_url: str, state: StateStore, timeout_s: float = 1.5) -> None:
        self.base_url = base_url.rstrip("/")
        self.state = state
        self.timeout_s = timeout_s
        self._client = httpx.AsyncClient(timeout=timeout_s)

    async def poll_once(self) -> bool:
        try:
            res = await self._client.get(f"{self.base_url}/status")
            if res.status_code != 200:
                return False
            data = res.json()
            if not isinstance(data, dict):
                return False
            self.state.mark_rx("ai")
            if "ws_clients" in data:
                self.state.health["tablet"]["clients"] = int(data["ws_clients"])
            return True
        except Exception:
            return False

    async def close(self) -> None:
        await self._client.aclose()
