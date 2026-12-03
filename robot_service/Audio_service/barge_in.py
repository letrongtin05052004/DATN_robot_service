"""Pure-Python 2-stage Voice Barge-in state machine and pre-roll ring buffer.

Designed for Raspberry Pi 5 full-duplex AEC3 operation (ChatGPT Voice Mode style):
  IDLE -> SPEAKING -> PAUSED_CONFIRM -> CONFIRMED (or back to SPEAKING on false trigger)

All time checks use an injectable monotonic clock so every branch is 100%
deterministically unit-testable without hardware or sleeps.
"""

from __future__ import annotations

import base64
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
import io
import json
import time
from typing import Any, Callable, Optional
import wave


VALID_BARGE_IN_MODES = frozenset({"off", "free_vad", "keyword"})


class BargeInState(str, Enum):
    IDLE = "IDLE"
    SPEAKING = "SPEAKING"
    PAUSED_CONFIRM = "PAUSED_CONFIRM"
    CONFIRMED = "CONFIRMED"


class BargeInAction(str, Enum):
    PAUSE_PLAYBACK = "PAUSE_PLAYBACK"
    RESUME_PLAYBACK = "RESUME_PLAYBACK"
    STOP_AND_CANCEL_TURN = "STOP_AND_CANCEL_TURN"
    PUBLISH_BARGE_IN = "PUBLISH_BARGE_IN"
    START_CAPTURE = "START_CAPTURE"


@dataclass
class BargeInConfig:
    mode: str = "off"  # "off" | "free_vad" | "keyword"
    chunk_duration_s: float = 0.032  # 512 samples @ 16 kHz
    pre_roll_ms: int = 640  # >= 600 ms post-AEC pre-roll
    trigger_chunks: int = 4  # 128 ms speech -> Stage 1 pause (< 150 ms)
    blanking_s: float = 0.150  # 150 ms post-pause reverb blanking
    confirm_window_s: float = 0.450  # 450 ms confirm window after blanking
    confirm_speech_chunks: int = 5  # 160 ms speech while paused -> confirm
    resume_silence_chunks: int = 8  # 256 ms silence after blanking -> resume
    vad_ref_active_boost: float = 1.6  # higher VAD threshold while speaker active
    vad_nav_moving_boost: float = 1.35  # higher VAD threshold while robot moving

    def __post_init__(self) -> None:
        self.mode = str(self.mode or "off").strip().lower()
        if self.mode not in VALID_BARGE_IN_MODES:
            raise ValueError(f"Unsupported BARGE_IN_MODE: {self.mode!r}")
        if self.chunk_duration_s <= 0:
            raise ValueError("chunk_duration_s must be > 0")
        if self.pre_roll_ms < 600:
            raise ValueError("pre_roll_ms must be >= 600 ms")
        if self.trigger_chunks < 1:
            raise ValueError("trigger_chunks must be >= 1")
        if self.confirm_speech_chunks < 1:
            raise ValueError("confirm_speech_chunks must be >= 1")
        if self.resume_silence_chunks < 1:
            raise ValueError("resume_silence_chunks must be >= 1")


class PreRollBuffer:
    """Bounded ring buffer keeping at least `pre_roll_ms` of recent post-AEC PCM chunks."""

    def __init__(self, max_chunks: int, chunk_duration_s: float = 0.032) -> None:
        if max_chunks < 1:
            raise ValueError("max_chunks must be >= 1")
        self._max_chunks = int(max_chunks)
        self._chunk_duration_s = float(chunk_duration_s)
        self._buf: deque[bytes] = deque(maxlen=self._max_chunks)

    @classmethod
    def from_duration_ms(cls, pre_roll_ms: int, chunk_duration_s: float = 0.032) -> "PreRollBuffer":
        chunk_ms = chunk_duration_s * 1000.0
        max_chunks = max(1, int((pre_roll_ms + chunk_ms - 1e-6) // chunk_ms) + 1)
        return cls(max_chunks=max_chunks, chunk_duration_s=chunk_duration_s)

    def push(self, pcm_chunk: bytes) -> None:
        if pcm_chunk:
            self._buf.append(bytes(pcm_chunk))

    def snapshot(self) -> list[bytes]:
        return list(self._buf)

    def clear(self) -> None:
        self._buf.clear()

    def __len__(self) -> int:
        return len(self._buf)

    @property
    def duration_ms(self) -> float:
        return len(self._buf) * self._chunk_duration_s * 1000.0


class BargeInStateMachine:
    """Deterministic 2-stage barge-in state machine with injectable monotonic clock."""

    def __init__(
        self,
        cfg: Optional[BargeInConfig] = None,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.cfg = cfg or BargeInConfig()
        self._clock = clock
        self.state: BargeInState = BargeInState.IDLE
        self.pre_roll = PreRollBuffer.from_duration_ms(
            self.cfg.pre_roll_ms,
            chunk_duration_s=self.cfg.chunk_duration_s,
        )

        self._turn_id: str = ""
        self._message_id: str = ""
        self._speech_streak: int = 0
        self._paused_at: float = 0.0
        self._confirm_speech_count: int = 0
        self._confirm_silence_streak: int = 0
        self._pre_roll_snapshot: list[bytes] = []
        self._confirm_chunks: list[bytes] = []
        self._confirmed_turns: deque[str] = deque(maxlen=128)
        self._motor_busy: bool = False
        self._motor_busy_until: float = 0.0
        self._motor_busy_max_hold_s: float = 6.0

    def set_motor_busy(self, busy: bool, tail_s: float = 0.30, max_hold_s: float = 6.0) -> None:
        """Suppress Stage-1 barge-in while chassis wheels rotate plus post-stop acoustic tail (capped at max_hold_s)."""
        now = float(self._clock())
        cap_s = max(0.1, min(6.0, float(max_hold_s)))
        if busy:
            self._motor_busy = True
            self._motor_busy_until = max(self._motor_busy_until, now + cap_s)
            self._speech_streak = 0
        else:
            if self._motor_busy:
                self._motor_busy_until = now + max(0.0, float(tail_s))
            self._motor_busy = False

    def is_motor_busy(self) -> bool:
        now = float(self._clock())
        if self._motor_busy and now >= self._motor_busy_until:
            self._motor_busy = False
        return bool(now < self._motor_busy_until)

    @property
    def mode(self) -> str:
        return self.cfg.mode

    @property
    def active_turn_id(self) -> str:
        return self._turn_id

    @property
    def active_message_id(self) -> str:
        return self._message_id

    def set_mode(self, mode: str) -> None:
        norm = str(mode or "off").strip().lower()
        if norm not in VALID_BARGE_IN_MODES:
            raise ValueError(f"Unsupported BARGE_IN_MODE: {mode!r}")
        self.cfg.mode = norm
        if norm == "off" and self.state != BargeInState.IDLE:
            self.reset()

    def effective_vad_threshold(
        self,
        base_threshold: float,
        *,
        ref_active: bool = False,
        nav_moving: bool = False,
    ) -> float:
        thresh = float(base_threshold)
        if ref_active:
            thresh *= float(self.cfg.vad_ref_active_boost)
        if nav_moving:
            thresh *= float(self.cfg.vad_nav_moving_boost)
        return thresh

    def reset(self) -> None:
        self.state = BargeInState.IDLE
        self._turn_id = ""
        self._message_id = ""
        self._speech_streak = 0
        self._paused_at = 0.0
        self._confirm_speech_count = 0
        self._confirm_silence_streak = 0
        self._pre_roll_snapshot = []
        self._confirm_chunks = []

    def on_playback_start(self, turn_id: str = "", message_id: str = "") -> None:
        """Notify state machine that a TTS segment started playing."""
        if self.state in (BargeInState.PAUSED_CONFIRM, BargeInState.CONFIRMED):
            # Never clobber an active Stage-2 confirmation or already-confirmed barge-in.
            return
        tid = str(turn_id or "").strip()
        mid = str(message_id or "").strip()
        if tid and tid in self._confirmed_turns:
            # Already barge-in confirmed for this turn; never re-enter SPEAKING.
            return
        self._turn_id = tid
        self._message_id = mid
        self._speech_streak = 0
        self._confirm_speech_count = 0
        self._confirm_silence_streak = 0
        self._pre_roll_snapshot = []
        self._confirm_chunks = []
        if self.cfg.mode != "off":
            self.state = BargeInState.SPEAKING

    def on_playback_end(self) -> None:
        """Notify state machine that playback finished naturally (not barge-in)."""
        if self.state in (BargeInState.PAUSED_CONFIRM, BargeInState.CONFIRMED):
            # Never drop an active confirmation or confirmed capture state.
            return
        if self.state == BargeInState.SPEAKING:
            self.reset()

    def on_capture_complete(self) -> None:
        """Called after the post-barge-in user utterance has been captured and published."""
        if self.state == BargeInState.CONFIRMED:
            self.reset()

    def feed(
        self,
        pcm_chunk: bytes,
        is_speech: bool,
        *,
        ref_active: bool = False,
        keyword_hit: bool = False,
    ) -> list[dict[str, Any]]:
        """Process one post-AEC microphone chunk and return ordered side-effect actions."""
        if self.cfg.mode == "off":
            return []

        if self.state == BargeInState.IDLE:
            self.pre_roll.push(pcm_chunk)
            return []

        if self.state == BargeInState.CONFIRMED:
            # Already confirmed for this turn; ignore duplicate triggers until capture finishes.
            return []

        if self.state == BargeInState.SPEAKING:
            self.pre_roll.push(pcm_chunk)
            if self.is_motor_busy():
                self._speech_streak = 0
                return []
            triggered = False
            if self.cfg.mode == "keyword":
                triggered = bool(keyword_hit)
            elif self.cfg.mode == "free_vad":
                if is_speech:
                    self._speech_streak += 1
                else:
                    self._speech_streak = 0
                triggered = self._speech_streak >= self.cfg.trigger_chunks

            if not triggered:
                return []

            # Stage 1: immediately pause speaker (< 150 ms) and freeze pre-roll snapshot.
            self.state = BargeInState.PAUSED_CONFIRM
            self._paused_at = self._clock()
            self._speech_streak = 0
            self._confirm_speech_count = 0
            self._confirm_silence_streak = 0
            self._pre_roll_snapshot = self.pre_roll.snapshot()
            self._confirm_chunks = []
            return [{
                "action": BargeInAction.PAUSE_PLAYBACK.value,
                "turn_id": self._turn_id,
                "message_id": self._message_id,
                "ref_active": bool(ref_active),
            }]

        if self.state == BargeInState.PAUSED_CONFIRM:
            if pcm_chunk:
                self._confirm_chunks.append(bytes(pcm_chunk))
                self.pre_roll.push(pcm_chunk)

            elapsed = self._clock() - self._paused_at
            if elapsed < self.cfg.blanking_s:
                # Post-pause reverb blanking: do not count residual wall echo.
                return []

            if is_speech:
                self._confirm_speech_count += 1
                self._confirm_silence_streak = 0
            else:
                self._confirm_silence_streak += 1

            # Stage 2a: Confirmed real user speech while speaker is silent!
            if self._confirm_speech_count >= self.cfg.confirm_speech_chunks:
                turn_key = self._turn_id or self._message_id or f"anon_{int(self._clock() * 1000)}"
                already_published = turn_key in self._confirmed_turns
                if not already_published:
                    self._confirmed_turns.append(turn_key)
                self.state = BargeInState.CONFIRMED
                prefix_pcm = b"".join(self._pre_roll_snapshot) + b"".join(self._confirm_chunks)
                actions: list[dict[str, Any]] = [{
                    "action": BargeInAction.STOP_AND_CANCEL_TURN.value,
                    "turn_id": self._turn_id,
                    "message_id": self._message_id,
                }]
                if not already_published:
                    actions.append({
                        "action": BargeInAction.PUBLISH_BARGE_IN.value,
                        "turn_id": self._turn_id,
                        "message_id": self._message_id,
                        "mode": self.cfg.mode,
                    })
                actions.append({
                    "action": BargeInAction.START_CAPTURE.value,
                    "turn_id": self._turn_id,
                    "message_id": self._message_id,
                    "pre_roll_pcm": prefix_pcm,
                })
                return actions

            # Stage 2b: False alarm (silence or confirm window expired) -> resume seamlessly!
            post_blanking_elapsed = elapsed - self.cfg.blanking_s
            if (
                self._confirm_silence_streak >= self.cfg.resume_silence_chunks
                or post_blanking_elapsed >= self.cfg.confirm_window_s
            ):
                self.state = BargeInState.SPEAKING
                self._speech_streak = 0
                self._confirm_speech_count = 0
                self._confirm_silence_streak = 0
                self._pre_roll_snapshot = []
                self._confirm_chunks = []
                return [{
                    "action": BargeInAction.RESUME_PLAYBACK.value,
                    "turn_id": self._turn_id,
                    "message_id": self._message_id,
                }]

            return []

        return []


def build_wav_from_pcm(
    pcm_bytes: bytes,
    *,
    sample_rate: int = 16000,
    channels: int = 1,
    sample_width: int = 2,
) -> bytes:
    """Wrap raw PCM bytes into a valid RIFF/WAV payload."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(int(channels))
        wf.setsampwidth(int(sample_width))
        wf.setframerate(int(sample_rate))
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def build_audio_input_envelope(
    wav_bytes: bytes,
    *,
    turn_id: Optional[str] = None,
    barge_in_meta: Optional[dict[str, Any]] = None,
) -> bytes:
    """Build backward-compatible JSON envelope for robot/audio/input."""
    payload: dict[str, Any] = {
        "v": 1,
        "wav_b64": base64.b64encode(wav_bytes).decode("ascii"),
    }
    if turn_id:
        payload["turn_id"] = str(turn_id)
    if barge_in_meta:
        payload["barge_in"] = dict(barge_in_meta)
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")
