"""AI ADAM :8008 client (1 Hz status/cost poller + /internal/* authenticated proxy)."""

from __future__ import annotations

from typing import Any
import httpx

from .state import StateStore


class AiUpstreamError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class AiStatusPoller:
    """Polls AI ADAM :8008/status & /internal/ai/cost and proxies /internal/* requests."""

    def __init__(
        self,
        base_url: str,
        state: StateStore,
        *,
        internal_token: str = "",
        timeout_s: float = 2.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.state = state
        self.internal_token = internal_token.strip()
        self.timeout_s = timeout_s
        self._client = httpx.AsyncClient(timeout=timeout_s)
        self._poll_tick = 0

    def _headers(self) -> dict[str, str]:
        return {"X-CDT14-Token": self.internal_token} if self.internal_token else {}

    async def poll_once(self) -> bool:
        self._poll_tick += 1
        ok = False
        try:
            res = await self._client.get(f"{self.base_url}/status")
            if res.status_code == 200:
                data = res.json()
                if isinstance(data, dict):
                    self.state.mark_rx("ai")
                    if "ws_clients" in data:
                        self.state.update_section("health", {"clients": int(data["ws_clients"])}, subsection="tablet")
                    if "face_orient_enabled" in data:
                        self.state.update_section("vision", {"face_orient_enabled": bool(data["face_orient_enabled"])})
                    ok = True
        except Exception:
            pass

        # Every 5 seconds sync cost summary into StateStore so 10 Hz telemetry stays live
        if ok and self.internal_token and (self._poll_tick % 5 == 1):
            try:
                cr = await self._client.get(f"{self.base_url}/internal/ai/cost", headers=self._headers(), timeout=2.0)
                if cr.status_code == 200:
                    cd = cr.json()
                    cap = float(cd.get("cap_usd") or 0.5)
                    today = float(cd.get("today_usd") or 0.0)
                    self.state.update_section("cost", {
                        "today_usd": round(today, 6),
                        "cap_usd": round(cap, 4),
                        "pct": round(today / max(cap, 1e-6), 4),
                        "locked": bool(cd.get("locked")),
                        "mode": str(cd.get("mode") or "local_first"),
                    })
            except Exception:
                pass
        return ok

    async def _req_json(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        timeout: float = 5.0,
    ) -> dict[str, Any]:
        if not self.internal_token:
            raise AiUpstreamError(503, "UPSTREAM_UNAVAILABLE", "Chưa cấu hình CDT14_INTERNAL_TOKEN cho AI ADAM")
        try:
            r = await self._client.request(
                method,
                f"{self.base_url}{path}",
                params=params,
                json=json_body,
                headers=self._headers(),
                timeout=timeout,
            )
            if r.status_code == 200:
                return r.json()
            if r.status_code == 401:
                raise AiUpstreamError(502, "UPSTREAM_AUTH_ERROR", "Sai CDT14_INTERNAL_TOKEN với AI ADAM :8008")
            try:
                err_msg = r.json().get("error") or f"HTTP {r.status_code}"
            except Exception:
                err_msg = f"HTTP {r.status_code}"
            raise AiUpstreamError(503 if r.status_code >= 500 else 400, "UPSTREAM_ERROR", f"AI ADAM: {err_msg}")
        except AiUpstreamError:
            raise
        except Exception as exc:
            raise AiUpstreamError(503, "UPSTREAM_UNAVAILABLE", f"Không kết nối được AI ADAM ({self.base_url}): {exc}") from None

    async def get_turns(self, since_id: int = 0) -> dict[str, Any]:
        return await self._req_json("GET", "/internal/ai/turns", params={"since_id": since_id})

    async def inject_text(self, text: str) -> dict[str, Any]:
        return await self._req_json("POST", "/internal/ai/inject", json_body={"text": text})

    async def get_routing(self) -> dict[str, Any]:
        return await self._req_json("GET", "/internal/ai/routing")

    async def set_routing(self, mode: str) -> dict[str, Any]:
        res = await self._req_json("POST", "/internal/ai/routing", json_body={"mode": mode})
        self.state.update_section("cost", {"mode": res.get("mode", mode), "locked": bool(res.get("locked"))})
        return res

    async def get_cost(self) -> dict[str, Any]:
        return await self._req_json("GET", "/internal/ai/cost")

    async def set_budget(self, daily_budget_usd: float, auto_fallback_local_only: bool) -> dict[str, Any]:
        return await self._req_json(
            "POST",
            "/internal/ai/cost/budget",
            json_body={"daily_budget_usd": daily_budget_usd, "auto_fallback_local_only": auto_fallback_local_only},
        )

    async def reset_day_cost(self) -> dict[str, Any]:
        return await self._req_json("POST", "/internal/ai/cost/reset_day", json_body={"confirm": True})

    async def refresh_balance(self) -> dict[str, Any]:
        return await self._req_json("POST", "/internal/ai/balance/refresh", timeout=7.0)

    async def get_face_orient(self) -> dict[str, Any]:
        res = await self._req_json("GET", "/internal/ai/face_orient", timeout=3.0)
        if "enabled" in res:
            self.state.update_section("vision", {"face_orient_enabled": bool(res["enabled"])})
        return res

    async def set_face_orient(self, enabled: bool) -> dict[str, Any]:
        res = await self._req_json("POST", "/internal/ai/face_orient", json_body={"enabled": bool(enabled)}, timeout=3.0)
        if "enabled" in res:
            self.state.update_section("vision", {"face_orient_enabled": bool(res["enabled"])})
        return res

    async def send_tts(self, text: str) -> dict[str, Any]:
        return await self._req_json("POST", "/internal/tts", json_body={"text": text}, timeout=10.0)

    async def export_cost_csv(self) -> str:
        if not self.internal_token:
            raise AiUpstreamError(503, "UPSTREAM_UNAVAILABLE", "Chưa cấu hình CDT14_INTERNAL_TOKEN cho AI ADAM")
        try:
            r = await self._client.get(
                f"{self.base_url}/internal/ai/cost/ledger.csv",
                headers=self._headers(),
                timeout=5.0,
            )
            if r.status_code == 200:
                return r.text
            raise AiUpstreamError(503, "UPSTREAM_UNAVAILABLE", f"AI ADAM CSV HTTP {r.status_code}")
        except AiUpstreamError:
            raise
        except Exception as exc:
            raise AiUpstreamError(503, "UPSTREAM_UNAVAILABLE", f"Không kết nối được AI ADAM CSV: {exc}") from None

    async def close(self) -> None:
        await self._client.aclose()
