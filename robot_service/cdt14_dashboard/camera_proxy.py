"""Async HTTP proxy for Pi 5 Vision MJPEG server (:8090) with X-CDT14-Token auth."""

from __future__ import annotations

from typing import Any, AsyncIterator
import httpx


class CameraProxyError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class PiCameraProxy:
    """Proxies /stream.mjpg, /snapshot.jpg, and /control from Pi 5 :8090."""

    MAX_CLIENTS = 4

    def __init__(self, base_url: str, internal_token: str = "") -> None:
        self.base_url = base_url.rstrip("/")
        self.internal_token = internal_token.strip()
        self._client: httpx.AsyncClient | None = None
        self._active_streams: int = 0

    def _headers(self) -> dict[str, str]:
        return {"X-CDT14-Token": self.internal_token} if self.internal_token else {}

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(connect=3.0, read=10.0, write=3.0, pool=3.0))
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def set_stream(self, enabled: bool) -> dict[str, Any]:
        try:
            r = await self._get_client().post(
                f"{self.base_url}/control",
                json={"stream": bool(enabled)},
                headers=self._headers(),
                timeout=3.0,
            )
            if r.status_code == 200:
                return r.json()
            raise CameraProxyError(502, "UPSTREAM_ERROR", f"Pi camera trả về HTTP {r.status_code}")
        except CameraProxyError:
            raise
        except Exception as exc:
            raise CameraProxyError(503, "UPSTREAM_UNAVAILABLE", f"Không kết nối được camera Pi 5 ({self.base_url}): {exc}") from None

    async def get_snapshot(self) -> bytes:
        try:
            r = await self._get_client().get(
                f"{self.base_url}/snapshot.jpg",
                headers=self._headers(),
                timeout=3.0,
            )
            if r.status_code == 200 and r.content:
                return r.content
            raise CameraProxyError(503, "UPSTREAM_UNAVAILABLE", f"Snapshot chưa sẵn sàng (HTTP {r.status_code})")
        except CameraProxyError:
            raise
        except Exception as exc:
            raise CameraProxyError(503, "UPSTREAM_UNAVAILABLE", f"Không kết nối được camera Pi 5: {exc}") from None

    async def open_mjpeg_stream(self) -> tuple[AsyncIterator[bytes], Any]:
        """Connect to Pi :8090 BEFORE returning StreamingResponse so failures yield 503.
        Returns (byte_iterator, idempotent_close_coro) so BackgroundTask prevents counter leaks.
        """
        if self._active_streams >= self.MAX_CLIENTS:
            raise CameraProxyError(429, "TOO_MANY_CLIENTS", "Đạt giới hạn 4 luồng camera đồng thời")
        client = httpx.AsyncClient(timeout=httpx.Timeout(connect=3.0, read=15.0, write=3.0, pool=3.0))
        try:
            req = client.build_request("GET", f"{self.base_url}/stream.mjpg", headers=self._headers())
            resp = await client.send(req, stream=True)
            if resp.status_code != 200:
                code = resp.status_code
                await resp.aclose()
                await client.aclose()
                raise CameraProxyError(503, "UPSTREAM_UNAVAILABLE", f"MJPEG stream HTTP {code}")
        except CameraProxyError:
            raise
        except Exception as exc:
            await client.aclose()
            raise CameraProxyError(503, "UPSTREAM_UNAVAILABLE", f"Không kết nối được MJPEG Pi 5: {exc}") from None

        self._active_streams += 1
        closed = {"done": False}

        async def _close() -> None:
            if closed["done"]:
                return
            closed["done"] = True
            self._active_streams = max(0, self._active_streams - 1)
            try:
                await resp.aclose()
            finally:
                await client.aclose()

        async def _gen() -> AsyncIterator[bytes]:
            try:
                async for chunk in resp.aiter_bytes(chunk_size=4096):
                    if chunk:
                        yield chunk
            finally:
                await _close()

        return _gen(), _close
