"""Opt-in MJPEG HTTP server for Computer_vision_1/emotion_detection.py (Spec §6.1).

- Activated ONLY when env `VISION_MJPEG_PORT` is set (e.g. 8090).
- Never opens a second camera stream and never touches picam2.stop()/close().
- Uses stdlib ThreadingHTTPServer + OpenCV cv2.imencode (zero extra dependencies).
- All endpoints require header `X-CDT14-Token == os.getenv("CDT14_INTERNAL_TOKEN")`.
"""

from __future__ import annotations

import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import threading
import time
from typing import Any

try:
    import cv2  # type: ignore
except Exception:  # pragma: no cover
    cv2 = None


class VisionMjpegServer:
    """Thread-safe 1-slot frame holder + stdlib MJPEG HTTP server."""

    def __init__(
        self,
        port: int,
        bind: str = "0.0.0.0",
        *,
        max_fps: float = 15.0,
        jpeg_quality: int = 72,
        token: str | None = None,
    ) -> None:
        self.port = int(port)
        self.bind = bind
        self.max_fps = max(1.0, min(30.0, float(max_fps)))
        self.jpeg_quality = max(30, min(95, int(jpeg_quality)))
        self._token = (token if token is not None else os.getenv("CDT14_INTERNAL_TOKEN", "")).strip()

        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._latest_frame: Any = None
        self._latest_ts: float = 0.0
        self._latest_seq: int = 0
        self._latest_jpeg: bytes = b""
        self._jpeg_seq: int = 0
        self._stream_enabled: bool = True
        self._clients: int = 0
        self._skipped_frames: int = 0
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def stream_enabled(self) -> bool:
        with self._lock:
            return self._stream_enabled

    def has_clients(self) -> bool:
        with self._lock:
            return self._stream_enabled and self._clients > 0

    def set_stream_enabled(self, enabled: bool) -> bool:
        with self._cond:
            self._stream_enabled = bool(enabled)
            self._cond.notify_all()
            return self._stream_enabled

    MAX_CLIENTS = 4

    def update_frame(self, frame: Any) -> None:
        """Non-blocking 1-slot overwrite from the main vision loop with instant Condition wake-up."""
        if frame is None:
            return
        with self._lock:
            if not self._stream_enabled:
                return
            need_copy = (self._clients > 0) or (self._latest_frame is None)
        copied = frame.copy() if (need_copy and hasattr(frame, "copy")) else frame
        with self._cond:
            self._latest_frame = copied
            self._latest_ts = time.monotonic()
            self._latest_seq += 1
            self._cond.notify_all()

    def encode_latest_jpeg(self) -> bytes:
        """Encode the latest frame to 640x480 JPEG, cached per frame seq."""
        if cv2 is None:
            return b""
        with self._lock:
            if not self._stream_enabled or self._latest_frame is None:
                return b""
            if self._jpeg_seq == self._latest_seq and self._latest_jpeg:
                return self._latest_jpeg
            frame = self._latest_frame
            seq = self._latest_seq

        try:
            h, w = frame.shape[:2]
            if w != 640 or h != 480:
                frame = cv2.resize(frame, (640, 480), interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), self.jpeg_quality])
            if not ok:
                return b""
            data = buf.tobytes()
            with self._lock:
                self._latest_jpeg = data
                self._jpeg_seq = seq
            return data
        except Exception:
            return b""

    def check_token(self, got: str) -> bool:
        expected = self._token or os.getenv("CDT14_INTERNAL_TOKEN", "").strip()
        if not expected:
            return False
        return hmac.compare_digest((got or "").strip(), expected)

    def start(self) -> None:
        if self._httpd is not None:
            return
        srv = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                pass

            def _send_json(self, code: int, obj: dict[str, Any]) -> None:
                raw = json.dumps(obj).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _auth(self) -> bool:
                if not srv.check_token(self.headers.get("X-CDT14-Token") or ""):
                    self._send_json(401, {"ok": False, "error": "unauthorized"})
                    return False
                return True

            def do_GET(self) -> None:
                if not self._auth():
                    return
                if self.path == "/healthz":
                    with srv._lock:
                        has_frame = srv._latest_frame is not None
                        age_ms = int((time.monotonic() - srv._latest_ts) * 1000) if has_frame else None
                        payload = {
                            "ok": True,
                            "stream": srv._stream_enabled,
                            "has_frame": has_frame,
                            "frame_age_ms": age_ms,
                            "clients": srv._clients,
                            "skipped_frames": srv._skipped_frames,
                            "max_fps": srv.max_fps,
                        }
                    self._send_json(200, payload)
                elif self.path == "/snapshot.jpg":
                    jpg = srv.encode_latest_jpeg()
                    if not jpg:
                        self._send_json(503, {"ok": False, "error": "no_frame_or_disabled"})
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(jpg)))
                    self.end_headers()
                    self.wfile.write(jpg)
                elif self.path == "/stream.mjpg":
                    with srv._lock:
                        if srv._clients >= srv.MAX_CLIENTS:
                            self._send_json(429, {"ok": False, "error": "too_many_clients"})
                            return
                        srv._clients += 1
                    try:
                        import socket as _sock
                        self.connection.setsockopt(_sock.SOL_SOCKET, _sock.SO_SNDBUF, 64 * 1024)
                        self.connection.setsockopt(_sock.IPPROTO_TCP, getattr(_sock, "TCP_NOTSENT_LOWAT", 25), 16 * 1024)
                        self.connection.setsockopt(_sock.IPPROTO_TCP, _sock.TCP_NODELAY, 1)
                    except Exception:
                        pass
                    self.send_response(200)
                    self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                    self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
                    self.end_headers()
                    import select as _select
                    period = 1.0 / srv.max_fps
                    last_sent_seq = -1
                    try:
                        while True:
                            with srv._cond:
                                srv._cond.wait_for(
                                    lambda: srv._stream_enabled and srv._latest_seq != last_sent_seq,
                                    timeout=0.5,
                                )
                                cur_seq = srv._latest_seq
                            if not srv.stream_enabled or cur_seq == last_sent_seq:
                                continue
                            # Backpressure drop-at-source (Claude Option A): only send when TCP unsent < 16 KB
                            _, writable, _ = _select.select([], [self.connection], [], 0)
                            if not writable:
                                last_sent_seq = cur_seq
                                with srv._lock:
                                    srv._skipped_frames += 1
                                time.sleep(0.01)
                                continue
                            t0 = time.monotonic()
                            jpg = srv.encode_latest_jpeg()
                            if jpg:
                                last_sent_seq = cur_seq
                                part = (
                                    b"--frame\r\n"
                                    b"Content-Type: image/jpeg\r\n"
                                    + f"Content-Length: {len(jpg)}\r\n\r\n".encode("ascii")
                                    + jpg
                                    + b"\r\n"
                                )
                                self.wfile.write(part)
                                self.wfile.flush()
                            dt = time.monotonic() - t0
                            if period > dt:
                                time.sleep(period - dt)
                    except (BrokenPipeError, ConnectionResetError, OSError):
                        pass
                    finally:
                        with srv._lock:
                            srv._clients = max(0, srv._clients - 1)
                else:
                    self._send_json(404, {"ok": False, "error": "not_found"})

            def do_POST(self) -> None:
                if not self._auth():
                    return
                if self.path != "/control":
                    self._send_json(404, {"ok": False, "error": "not_found"})
                    return
                length = int(self.headers.get("Content-Length", "0") or "0")
                raw = self.rfile.read(min(length, 4096)) if length > 0 else b"{}"
                try:
                    body = json.loads(raw.decode("utf-8"))
                    if not isinstance(body, dict) or "stream" not in body:
                        raise ValueError("missing stream bool")
                    en = srv.set_stream_enabled(bool(body["stream"]))
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                    return
                self._send_json(200, {"ok": True, "stream": en})

        self._httpd = ThreadingHTTPServer((self.bind, self.port), _Handler)
        self._httpd.daemon_threads = True
        self._thread = threading.Thread(target=self._httpd.serve_forever, name="vision-mjpeg", daemon=True)
        self._thread.start()
        print(f"[Vision MJPEG] Listening on http://{self.bind}:{self.port} (max {self.max_fps:.0f} fps)")

    def stop(self) -> None:
        if self._httpd is not None:
            try:
                self._httpd.shutdown()
                self._httpd.server_close()
            except Exception:
                pass
            self._httpd = None


def maybe_start_from_env() -> VisionMjpegServer | None:
    """Start MJPEG server iff env VISION_MJPEG_PORT is set to a positive integer."""
    raw_port = os.getenv("VISION_MJPEG_PORT", "").strip()
    if not raw_port:
        return None
    try:
        port = int(raw_port)
        if port <= 0:
            return None
    except ValueError:
        return None
    bind = os.getenv("VISION_MJPEG_BIND", "0.0.0.0").strip() or "0.0.0.0"
    fps = float(os.getenv("VISION_MJPEG_FPS", "10"))
    srv = VisionMjpegServer(port=port, bind=bind, max_fps=fps)
    srv.start()
    return srv
