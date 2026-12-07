"""Hybrid Silero v5 ONNX VAD gate for Pi 5 Audio_service.

Runs continuously on raw 16 kHz mono PCM (BEFORE any 250 Hz HPF or sox denoise)
to keep the LSTM state warm, while leaving phrase end-pointing and distance
gating to the existing Adaptive Energy VAD.

Modes (ADAM_AUDIO_SILERO_VAD):
  - "0" (default): completely disabled, zero overhead, 100% baseline behavior.
  - "shadow": runs inference and logs what would have been blocked/dropped,
              never blocks or drops audio.
  - "1": enforces admission gate + pre-STT speech-duration gate.

Any missing model, SHA256 mismatch, import/runtime error, or sustained slow
inference (> max_latency_ms per frame) falls back cleanly to Energy VAD once.
"""

from __future__ import annotations

import hashlib
import os
import struct
import time
from collections import deque
from typing import Any, Callable

EXPECTED_MODEL_SHA256 = "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31"
SILERO_FRAME_SAMPLES = 512
SILERO_CONTEXT_SAMPLES = 64
SILERO_SAMPLE_RATE = 16000
SILERO_FRAME_DURATION_S = SILERO_FRAME_SAMPLES / float(SILERO_SAMPLE_RATE)  # 0.032s


def parse_silero_mode(raw: Any) -> str:
    val = str(raw if raw is not None else "0").strip().lower()
    if val in ("1", "true", "yes", "on", "enforce"):
        return "1"
    if val == "shadow":
        return "shadow"
    return "0"


def _compute_file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


class SileroVadGate:
    """Stateful Silero v5 ONNX speech-probability gate with automatic fallback."""

    def __init__(
        self,
        *,
        mode: str = "0",
        model_path: str = "",
        expected_sha256: str | None = EXPECTED_MODEL_SHA256,
        idle_threshold: float = 0.50,
        moving_threshold: float = 0.38,
        pre_stt_prob_threshold: float = 0.45,
        pre_stt_min_speech_s: float = 0.25,
        recent_frames: int = 6,
        max_latency_ms: float = 10.0,
        max_slow_frames: int = 5,
        session_factory: Callable[[str], Any] | None = None,
    ) -> None:
        self.mode = parse_silero_mode(mode)
        self.model_path = str(model_path or "")
        self.expected_sha256 = expected_sha256
        self.idle_threshold = float(idle_threshold)
        self.moving_threshold = float(moving_threshold)
        self.pre_stt_prob_threshold = float(pre_stt_prob_threshold)
        self.pre_stt_min_speech_s = float(pre_stt_min_speech_s)
        self.max_latency_ms = float(max_latency_ms)
        self.max_slow_frames = max(1, int(max_slow_frames))

        self.active: bool = False
        self.fallback_reason: str | None = None
        self._fallback_logged: bool = False
        self._slow_streak: int = 0

        self._np: Any = None
        self._sess: Any = None
        self._state: Any = None
        self._ctx: Any = None
        self._sr: Any = None
        self._recent_probs: deque[float] = deque(maxlen=max(1, int(recent_frames)))
        self._pcm_remainder: bytes = b""
        self._last_call_mono: float | None = None

        if self.mode in ("shadow", "1"):
            self._init_runtime(session_factory=session_factory)

    def _trigger_fallback(self, reason: str) -> None:
        self.active = False
        self.fallback_reason = reason
        self._sess = None
        if not self._fallback_logged:
            self._fallback_logged = True
            print(
                f"[Audio Hardware] Silero VAD disabled ({reason}) — "
                "falling back cleanly to Energy VAD."
            )

    def _init_runtime(self, *, session_factory: Callable[[str], Any] | None) -> None:
        try:
            import numpy as np  # type: ignore

            self._np = np
        except Exception as exc:
            self._trigger_fallback(f"numpy_unavailable: {exc}")
            return

        if session_factory is not None:
            try:
                self._sess = session_factory(self.model_path)
            except Exception as exc:
                self._trigger_fallback(f"session_factory_error: {exc}")
                return
        else:
            if not self.model_path or not os.path.isfile(self.model_path):
                self._trigger_fallback(f"model_missing: {self.model_path}")
                return
            if self.expected_sha256:
                try:
                    actual = _compute_file_sha256(self.model_path)
                except Exception as exc:
                    self._trigger_fallback(f"model_read_error: {exc}")
                    return
                if actual != self.expected_sha256:
                    self._trigger_fallback(f"sha256_mismatch: {actual[:12]}")
                    return
            try:
                import onnxruntime as ort  # type: ignore

                opts = ort.SessionOptions()
                opts.intra_op_num_threads = 1
                opts.inter_op_num_threads = 1
                self._sess = ort.InferenceSession(
                    self.model_path,
                    sess_options=opts,
                    providers=["CPUExecutionProvider"],
                )
            except Exception as exc:
                self._trigger_fallback(f"ort_init_error: {exc}")
                return

        self._sr = self._np.array(SILERO_SAMPLE_RATE, dtype=self._np.int64)
        self.reset_state()
        self.active = True
        print(
            f"[Audio Hardware] Silero VAD active (mode={self.mode}, "
            f"idle_thr={self.idle_threshold:.2f}, moving_thr={self.moving_threshold:.2f}, "
            f"pre_stt_min={self.pre_stt_min_speech_s:.2f}s)."
        )

    def reset_state(self) -> None:
        """Reset LSTM hidden state, context tail, and recent-probability window."""
        self._recent_probs.clear()
        self._pcm_remainder = b""
        if self._np is not None:
            self._state = self._np.zeros((2, 1, 128), dtype=self._np.float32)
            self._ctx = self._np.zeros((1, SILERO_CONTEXT_SAMPLES), dtype=self._np.float32)

    def process_pcm16_chunk(self, pcm_bytes: bytes) -> dict[str, Any]:
        """Run Silero continuously on raw 16 kHz mono int16 PCM (512-sample frames)."""
        if not self.active or self._sess is None or self._np is None:
            return {
                "active": False,
                "probs": [],
                "max_recent": 1.0,
                "speech_s": 0.0,
            }

        now_mono = time.monotonic()
        if self._last_call_mono is not None and (now_mono - self._last_call_mono) > 0.3:
            self.reset_state()
        self._last_call_mono = now_mono

        data = self._pcm_remainder + pcm_bytes
        frame_bytes = SILERO_FRAME_SAMPLES * 2
        n_frames = len(data) // frame_bytes
        self._pcm_remainder = data[n_frames * frame_bytes :]
        if n_frames <= 0:
            max_recent = max(self._recent_probs) if self._recent_probs else 0.0
            return {
                "active": True,
                "probs": [],
                "max_recent": max_recent,
                "speech_s": 0.0,
            }

        np = self._np
        probs: list[float] = []
        speech_s = 0.0
        for i in range(n_frames):
            fb = data[i * frame_bytes : (i + 1) * frame_bytes]
            samples = np.frombuffer(fb, dtype="<i2").astype(np.float32) / 32768.0
            frame = samples.reshape(1, SILERO_FRAME_SAMPLES)
            x = np.concatenate([self._ctx, frame], axis=1)
            t0 = time.perf_counter()
            try:
                out, new_state = self._sess.run(
                    None, {"input": x, "state": self._state, "sr": self._sr}
                )
            except Exception as exc:
                self._trigger_fallback(f"inference_error: {exc}")
                return {
                    "active": False,
                    "probs": [],
                    "max_recent": 1.0,
                    "speech_s": 0.0,
                }
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if elapsed_ms > self.max_latency_ms:
                self._slow_streak += 1
                if self._slow_streak >= self.max_slow_frames:
                    self._trigger_fallback(
                        f"slow_inference ({elapsed_ms:.1f}ms > {self.max_latency_ms:.1f}ms x{self.max_slow_frames})"
                    )
                    return {
                        "active": False,
                        "probs": [],
                        "max_recent": 1.0,
                        "speech_s": 0.0,
                    }
            else:
                self._slow_streak = 0

            self._state = new_state
            self._ctx = x[:, -SILERO_CONTEXT_SAMPLES:]
            prob = float(out[0][0])
            probs.append(prob)
            self._recent_probs.append(prob)
            if prob >= self.pre_stt_prob_threshold:
                speech_s += SILERO_FRAME_DURATION_S

        max_recent = max(self._recent_probs) if self._recent_probs else 0.0
        return {
            "active": True,
            "probs": probs,
            "max_recent": max_recent,
            "speech_s": speech_s,
        }

    def admit_speech(self, *, moving: bool = False) -> tuple[bool, float, str]:
        """Check whether recent Silero probability confirms human speech for admission."""
        if not self.active:
            return True, 1.0, "disabled"
        max_recent = max(self._recent_probs) if self._recent_probs else 0.0
        thr = self.moving_threshold if moving else self.idle_threshold
        passed = max_recent >= thr
        if self.mode == "shadow":
            tag = "shadow_admit" if passed else "shadow_would_block"
            return True, max_recent, tag
        return passed, max_recent, ("admit" if passed else "blocked")

    def check_pre_stt_gate(
        self,
        *,
        speech_s: float,
        probs: list[float],
    ) -> tuple[bool, str]:
        """Pre-STT speech-duration gate. Never drops in 'shadow' or '0' modes."""
        if not self.active:
            return True, "disabled"
        max_p = max(probs) if probs else 0.0
        mean_p = (sum(probs) / len(probs)) if probs else 0.0
        passed = speech_s >= self.pre_stt_min_speech_s
        if self.mode == "shadow":
            if not passed:
                print(
                    f"[Audio Hardware] [SILERO SHADOW] Would drop packet "
                    f"(speech_s={speech_s:.2f}s < {self.pre_stt_min_speech_s:.2f}s, "
                    f"max_p={max_p:.2f}, mean_p={mean_p:.2f})."
                )
                return True, "shadow_would_drop"
            return True, "shadow_pass"
        if not passed:
            print(
                f"[Audio Hardware] [SILERO] Dropped non-speech packet before STT "
                f"(speech_s={speech_s:.2f}s < {self.pre_stt_min_speech_s:.2f}s, "
                f"max_p={max_p:.2f}, mean_p={mean_p:.2f})."
            )
            return False, "dropped_non_speech"
        return True, "pass"
