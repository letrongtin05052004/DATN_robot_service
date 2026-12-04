"""Pi 5 local offline WAV alert publisher matching `Audio_service` `audio_b64` JSON contract.

Used when Laptop TCP link is lost > 30 s so Pi 5 can announce a pre-recorded Vietnamese
WAV directly to local Mosquitto `127.0.0.1:1883` topic `robot/audio/output` (QoS 1),
waiting for `robot/audio/ack` `status == "queued"` and retrying with the SAME `message_id`.
Zero changes to `Audio_service`.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
import threading
import time
from typing import Any, Callable
import uuid


def build_audio_output_packet(
    wav_bytes: bytes,
    *,
    seq: int = 1,
    message_id: str | None = None,
    turn_id: str | None = None,
    fmt: str = "wav",
    timestamp: float | None = None,
) -> tuple[str, bytes]:
    """Build exact JSON envelope matching `AI ADAM/src/camera_server.py:publish_audio_to_pi`."""
    if not wav_bytes:
        raise ValueError("wav_bytes must be non-empty")
    ts = time.time() if timestamp is None else float(timestamp)
    msg_id = message_id or f"adam_offline_{int(ts * 1000)}_{int(seq)}_{uuid.uuid4().hex[:6]}"
    packet: dict[str, Any] = {
        "message_id": msg_id,
        "format": str(fmt),
        "audio_b64": base64.b64encode(wav_bytes).decode("ascii"),
        "timestamp": ts,
        "seq": int(seq),
    }
    if turn_id:
        packet["turn_id"] = str(turn_id)
    return msg_id, json.dumps(packet, separators=(",", ":")).encode("utf-8")


class OfflineWavAlertSender:
    """Rate-limited sender publishing pre-recorded WAV bytes with ACK `queued` retry."""

    def __init__(
        self,
        publish_fn: Callable[[str, bytes], bool],
        *,
        topic: str = "robot/audio/output",
        clock: Callable[[], float] = time.monotonic,
        min_interval_s: float = 60.0,
        ack_timeout_s: float = 2.0,
        max_retries: int = 3,
    ) -> None:
        self._publish_fn = publish_fn
        self.topic = topic
        self._clock = clock
        self._min_interval_s = float(min_interval_s)
        self._ack_timeout_s = float(ack_timeout_s)
        self._max_retries = max(1, int(max_retries))

        self._seq: int = 0
        self._last_sent_mono: float = -1e9
        self._lock = threading.Lock()
        self._waiters: dict[str, threading.Event] = {}

    def on_ack_message(self, payload_bytes: bytes) -> bool:
        """Process `robot/audio/ack` JSON message; wakes waiter when status == 'queued'."""
        try:
            data = json.loads(payload_bytes.decode("utf-8", errors="replace"))
        except Exception:
            return False
        if not isinstance(data, dict):
            return False
        msg_id = str(data.get("message_id", "")).strip()
        status = str(data.get("status", "")).strip().lower()
        if not msg_id or status != "queued":
            return False
        with self._lock:
            ev = self._waiters.get(msg_id)
        if ev is not None:
            ev.set()
            return True
        return False

    def send_wav_bytes(self, wav_bytes: bytes, *, turn_id: str | None = None) -> tuple[bool, str, str]:
        """Publish WAV with retry using the SAME message_id until ACK 'queued'. Returns (ok, code, msg_id)."""
        now = float(self._clock())
        if (now - self._last_sent_mono) < self._min_interval_s:
            return False, "RATE_LIMITED", ""
        if not wav_bytes:
            return False, "EMPTY_WAV", ""

        self._seq += 1
        msg_id, payload = build_audio_output_packet(
            wav_bytes,
            seq=self._seq,
            turn_id=turn_id,
        )
        ev = threading.Event()
        with self._lock:
            self._waiters[msg_id] = ev
        try:
            for _ in range(self._max_retries):
                if not self._publish_fn(self.topic, payload):
                    continue
                if ev.wait(timeout=self._ack_timeout_s):
                    self._last_sent_mono = float(self._clock())
                    return True, "QUEUED", msg_id
            return False, "ACK_TIMEOUT", msg_id
        finally:
            with self._lock:
                self._waiters.pop(msg_id, None)

    def send_wav_file(self, wav_path: str | Path) -> tuple[bool, str, str]:
        p = Path(wav_path)
        if not p.is_file():
            return False, "WAV_NOT_FOUND", ""
        try:
            return self.send_wav_bytes(p.read_bytes())
        except Exception:
            return False, "WAV_READ_ERROR", ""
