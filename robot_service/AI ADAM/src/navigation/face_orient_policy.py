"""Pure-Python FSM policy for conversation-scoped, one-shot face-centering wheel rotation.

Default feature flag (`ADAM_FACE_ORIENT_ENABLED`) is OFF so existing ADAM behavior is
100% unchanged unless explicitly enabled.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import time
from typing import Any, Optional


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        v = float(raw)
        return v if math.isfinite(v) else default
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def face_x_to_delta_yaw_rad(face_x: float, hfov_deg: float = 62.0, sign: float = -1.0) -> float:
    """Convert normalized horizontal face offset `face_x` in [-1, 1] to delta yaw (rad).

    Verified by closed-loop floor rotation on real ADAM IMX500 hardware (2026-12-04):
      - Turning +7.24 deg CCW shifted `raw_face_x` from +0.3302 to +0.5401 (+0.2099),
        confirming `sign = -1.0` (positive `face_x` requires CW negative yaw) and
        real effective `HFOV ≈ 62.4 deg`.
    """
    clamped_x = max(-1.0, min(1.0, float(face_x)))
    half_fov_rad = math.radians(max(10.0, min(150.0, float(hfov_deg))) * 0.5)
    return float(sign) * math.atan(clamped_x * math.tan(half_fov_rad))


@dataclass(frozen=True)
class FaceOrientAction:
    kind: str  # "TURN" | "CANCEL"
    req_id: str = ""
    delta_yaw_rad: float = 0.0
    ts_ms: int = 0
    reason: str = ""


class FaceOrientPolicy:
    """Deterministic FSM arbitrating conversation-only in-place face alignment."""

    def __init__(
        self,
        *,
        enabled: bool = False,
        hfov_deg: float = 62.0,
        sign: float = -1.0,
        deadzone_deg: float = 8.0,
        hold_s: float = 0.15,
        cooldown_s: float = 0.30,
        vad_quiet_s: float = 0.8,
        vad_interrupt_confirm_s: float = 0.40,
        max_frame_age_s: float = 0.30,
        max_step_deg: float = 45.0,
        max_turns_per_min: int = 30,
        allow_during_tts: bool = True,
        in_flight_timeout_s: float = 5.0,
        cancel_pending_timeout_s: float = 1.0,
        return_home_enabled: bool = True,
        return_home_delay_s: float = 1.5,
        return_home_min_deg: float = 5.0,
        log_path: Optional[str] = None,
    ) -> None:
        self.enabled = bool(enabled)
        self.hfov_deg = float(hfov_deg)
        self.sign = float(sign)
        self.deadzone_rad = math.radians(float(deadzone_deg))
        self.hold_s = float(hold_s)
        self.cooldown_s = float(cooldown_s)
        self.vad_quiet_s = float(vad_quiet_s)
        self.vad_interrupt_confirm_s = float(vad_interrupt_confirm_s)
        self.max_frame_age_s = float(max_frame_age_s)
        self.max_step_rad = math.radians(float(max_step_deg))
        self.max_turns_per_min = int(max_turns_per_min)
        self.allow_during_tts = bool(allow_during_tts)
        self.in_flight_timeout_s = float(in_flight_timeout_s)
        self.cancel_pending_timeout_s = float(cancel_pending_timeout_s)
        self.return_home_enabled = bool(return_home_enabled)
        self.return_home_delay_s = float(return_home_delay_s)
        self.return_home_min_rad = math.radians(float(return_home_min_deg))
        self.log_path = log_path

        self.state: str = "IDLE"  # IDLE | SESSION_ACTIVE | ROTATING | COOLDOWN | PENDING_RETURN | RETURNING_HOME
        self.session_id: Optional[str] = None
        self.accumulated_yaw_rad: float = 0.0
        self.motor_busy: bool = False
        self.gaze_center_hold: bool = False

        self._hold_since_mono: Optional[float] = None
        self._vad_interrupt_since_mono: Optional[float] = None
        self._cooldown_until_mono: float = 0.0
        self._pending_return_at_mono: Optional[float] = None
        self._return_steps_remaining: int = 0
        self._in_flight_req_id: Optional[str] = None
        self._in_flight_started_mono: float = 0.0
        self._in_flight_cmd_delta_rad: float = 0.0
        self._cancel_pending_req_id: Optional[str] = None
        self._cancel_pending_until_mono: float = 0.0
        self._cancel_ignore_accum: bool = False
        self._req_counter: int = 0
        self._turn_timestamps: deque[float] = deque()
        self.last_reject_reason: str = ""

    @classmethod
    def from_env(cls) -> "FaceOrientPolicy":
        return cls(
            enabled=_env_bool("ADAM_FACE_ORIENT_ENABLED", False),
            hfov_deg=_env_float("ADAM_FACE_ORIENT_HFOV_DEG", 62.0),
            sign=_env_float("ADAM_FACE_ORIENT_SIGN", -1.0),
            deadzone_deg=_env_float("ADAM_FACE_ORIENT_DEADZONE_DEG", 8.0),
            hold_s=_env_float("ADAM_FACE_ORIENT_HOLD_S", 0.15),
            cooldown_s=_env_float("ADAM_FACE_ORIENT_COOLDOWN_S", 0.30),
            vad_quiet_s=_env_float("ADAM_FACE_ORIENT_VAD_QUIET_S", 0.8),
            vad_interrupt_confirm_s=_env_float("ADAM_FACE_ORIENT_VAD_INTERRUPT_CONFIRM_S", 0.40),
            max_frame_age_s=_env_float("ADAM_FACE_ORIENT_MAX_FRAME_AGE_S", 0.30),
            max_step_deg=_env_float("ADAM_FACE_ORIENT_MAX_STEP_DEG", 45.0),
            max_turns_per_min=_env_int("ADAM_FACE_ORIENT_MAX_TURNS_PER_MIN", 30),
            allow_during_tts=_env_bool("ADAM_FACE_ORIENT_ALLOW_DURING_TTS", True),
            return_home_enabled=_env_bool("ADAM_FACE_ORIENT_RETURN_HOME", True),
            return_home_delay_s=_env_float("ADAM_FACE_ORIENT_RETURN_DELAY_S", 1.5),
            log_path=os.getenv("ADAM_FACE_ORIENT_LOG_PATH") or None,
        )

    def _next_req_id(self, prefix: str = "ft") -> str:
        self._req_counter += 1
        return f"{prefix}-{self._req_counter}"

    def _append_log(self, record: dict[str, Any]) -> None:
        if not self.log_path:
            return
        try:
            p = Path(self.log_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            with p.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        except Exception:
            pass

    def _prune_turn_rate(self, now_mono: float) -> None:
        cutoff = now_mono - 60.0
        while self._turn_timestamps and self._turn_timestamps[0] < cutoff:
            self._turn_timestamps.popleft()

    def _expire_cancel_pending(self, now_mono: float) -> None:
        if self._cancel_pending_req_id is not None and float(now_mono) >= self._cancel_pending_until_mono:
            self._cancel_pending_req_id = None
            self._cancel_ignore_accum = False
            if self.state not in ("ROTATING", "RETURNING_HOME"):
                self.motor_busy = False
                self.gaze_center_hold = False

    def _begin_cancel_pending(self, now_mono: float, *, ignore_accum: bool = False) -> None:
        if self._in_flight_req_id is not None:
            self._cancel_pending_req_id = self._in_flight_req_id
            self._cancel_pending_until_mono = float(now_mono) + self.cancel_pending_timeout_s
            self._cancel_ignore_accum = bool(ignore_accum)
            self._in_flight_req_id = None
            # Keep motor_busy & gaze_center_hold active until terminal status or timeout (1s max)
            self.motor_busy = True
            self.gaze_center_hold = True
        self._vad_interrupt_since_mono = None

    def _issue_turn(
        self,
        *,
        delta_yaw_rad: float,
        ts_ms: int,
        now_mono: float,
        target_state: str,
        reason: str,
        count_rate: bool = True,
    ) -> FaceOrientAction:
        clamped = max(-self.max_step_rad, min(self.max_step_rad, float(delta_yaw_rad)))
        req_id = self._next_req_id("ret" if target_state == "RETURNING_HOME" else "ft")
        self.state = target_state
        self._in_flight_req_id = req_id
        self._in_flight_started_mono = float(now_mono)
        self._in_flight_cmd_delta_rad = clamped
        self._hold_since_mono = None
        self._vad_interrupt_since_mono = None
        # Engage motor_busy & gaze_center_hold immediately on TURN dispatch (P2 #4)
        self.motor_busy = True
        self.gaze_center_hold = True
        if count_rate:
            self._turn_timestamps.append(float(now_mono))
        self.last_reject_reason = ""
        return FaceOrientAction(
            kind="TURN",
            req_id=req_id,
            delta_yaw_rad=clamped,
            ts_ms=int(ts_ms),
            reason=reason,
        )

    def on_session_start(self, session_id: Optional[str]) -> None:
        if not self.enabled:
            return
        self.session_id = session_id
        self._hold_since_mono = None
        self._pending_return_at_mono = None
        self._return_steps_remaining = 0
        if self.state == "IDLE":
            self.accumulated_yaw_rad = 0.0
            self.state = "SESSION_ACTIVE"
        elif self.state == "PENDING_RETURN":
            # Preserve accumulated_yaw_rad across back-to-back sessions before home return ran (P2 #3)
            self.state = "SESSION_ACTIVE"

    def on_session_end(
        self,
        *,
        ended_by_nav: bool,
        now_mono: float,
        now_ms: int,
        nav_busy: bool = False,
    ) -> Optional[FaceOrientAction]:
        if not self.enabled:
            return None
        was_rotating = self.state in ("ROTATING", "RETURNING_HOME")
        self.session_id = None
        self._hold_since_mono = None

        if ended_by_nav or nav_busy:
            self.accumulated_yaw_rad = 0.0
            self._pending_return_at_mono = None
            self._return_steps_remaining = 0
            self.state = "IDLE"
            if was_rotating:
                self._begin_cancel_pending(now_mono, ignore_accum=True)
                return FaceOrientAction(kind="CANCEL", ts_ms=int(now_ms), reason="nav_takeover")
            self.motor_busy = False
            self.gaze_center_hold = False
            return None

        if was_rotating:
            self._begin_cancel_pending(now_mono, ignore_accum=False)
            if self.return_home_enabled:
                self.state = "PENDING_RETURN"
                self._pending_return_at_mono = float(now_mono) + self.return_home_delay_s
                self._return_steps_remaining = 2
            else:
                self.state = "IDLE"
            return FaceOrientAction(kind="CANCEL", ts_ms=int(now_ms), reason="session_end")

        if self.return_home_enabled and abs(self.accumulated_yaw_rad) > self.return_home_min_rad:
            self.state = "PENDING_RETURN"
            self._pending_return_at_mono = float(now_mono) + self.return_home_delay_s
            self._return_steps_remaining = 2
            return None

        self.accumulated_yaw_rad = 0.0
        self.state = "IDLE"
        return None

    def on_turn_status(self, payload: dict[str, Any], now_mono: float) -> None:
        if not self.enabled or not isinstance(payload, dict):
            return
        status = str(payload.get("status") or "").upper()
        req_id = str(payload.get("req_id") or "")

        # 1. Handle terminal status for a canceled in-flight turn in ANY state (P1-2)
        if (
            self._cancel_pending_req_id is not None
            and status in ("DONE", "FAIL")
            and (not req_id or req_id == self._cancel_pending_req_id)
        ):
            actual_delta = self._parse_actual_delta(payload)
            if not self._cancel_ignore_accum:
                self.accumulated_yaw_rad += actual_delta
            self._append_log(
                {
                    "ts": time.time(),
                    "req_id": self._cancel_pending_req_id,
                    "phase": "CANCELED_PENDING",
                    "status": status,
                    "reason": str(payload.get("reason") or ""),
                    "actual_delta_deg": round(math.degrees(actual_delta), 2),
                    "accumulated_yaw_deg": round(math.degrees(self.accumulated_yaw_rad), 2),
                }
            )
            self._cancel_pending_req_id = None
            self._cancel_ignore_accum = False
            if self.state not in ("ROTATING", "RETURNING_HOME"):
                self.motor_busy = False
                self.gaze_center_hold = False
                if self.state == "PENDING_RETURN" and abs(self.accumulated_yaw_rad) <= self.return_home_min_rad:
                    self.accumulated_yaw_rad = 0.0
                    self._pending_return_at_mono = None
                    self._return_steps_remaining = 0
                    self.state = "IDLE"
            return

        if self._in_flight_req_id and req_id and req_id != self._in_flight_req_id:
            return

        if status == "ACTIVE":
            if self.state in ("ROTATING", "RETURNING_HOME"):
                self.motor_busy = True
                self.gaze_center_hold = True
            return

        if status in ("DONE", "FAIL"):
            if self.state not in ("ROTATING", "RETURNING_HOME"):
                return
            actual_delta = self._parse_actual_delta(payload)
            self.accumulated_yaw_rad += actual_delta
            was_returning = self.state == "RETURNING_HOME"
            cmd_deg = math.degrees(self._in_flight_cmd_delta_rad)
            self._append_log(
                {
                    "ts": time.time(),
                    "req_id": self._in_flight_req_id,
                    "phase": self.state,
                    "status": status,
                    "reason": str(payload.get("reason") or ""),
                    "cmd_delta_deg": round(cmd_deg, 2),
                    "actual_delta_deg": round(math.degrees(actual_delta), 2),
                    "yaw_err_deg": payload.get("yaw_err_deg"),
                    "accumulated_yaw_deg": round(math.degrees(self.accumulated_yaw_rad), 2),
                }
            )
            self._in_flight_req_id = None
            self._vad_interrupt_since_mono = None
            self.motor_busy = False
            self.gaze_center_hold = False

            if was_returning:
                if (
                    status == "DONE"
                    and self._return_steps_remaining > 0
                    and abs(self.accumulated_yaw_rad) > self.return_home_min_rad
                ):
                    self.state = "PENDING_RETURN"
                    self._pending_return_at_mono = float(now_mono) + 0.35
                else:
                    self.accumulated_yaw_rad = 0.0
                    self._pending_return_at_mono = None
                    self._return_steps_remaining = 0
                    self.state = "IDLE"
            else:
                self.state = "COOLDOWN"
                self._cooldown_until_mono = float(now_mono) + self.cooldown_s

    @staticmethod
    def _parse_actual_delta(payload: dict[str, Any]) -> float:
        raw_actual = payload.get("actual_delta_rad")
        if raw_actual is None:
            return 0.0
        try:
            v = float(raw_actual)
            return v if math.isfinite(v) else 0.0
        except (TypeError, ValueError):
            return 0.0

    def step_vision(
        self,
        *,
        now_mono: float,
        now_ms: int,
        frame_rx_mono: Optional[float],
        face_detected: bool,
        face_x: float,
        session_active: bool,
        session_id: Optional[str],
        owner_present: bool,
        nav_busy: bool,
        tts_speaking: bool,
        vad_active: bool,
        last_vad_mono: float,
    ) -> Optional[FaceOrientAction]:
        if not self.enabled:
            return None

        self._expire_cancel_pending(now_mono)

        # 0. P1-3: Nav2 active in ANY non-IDLE state wipes accumulated home yaw & cancels pending return
        if nav_busy and self.state != "IDLE":
            self.accumulated_yaw_rad = 0.0
            self._pending_return_at_mono = None
            self._return_steps_remaining = 0
            self._hold_since_mono = None
            self.last_reject_reason = "nav_busy"
            if self.state in ("ROTATING", "RETURNING_HOME"):
                self._begin_cancel_pending(now_mono, ignore_accum=True)
                self.state = "IDLE"
                return FaceOrientAction(kind="CANCEL", ts_ms=int(now_ms), reason="nav_busy")
            if self.state == "PENDING_RETURN":
                self.state = "IDLE"
            return None

        # 1. In-flight rotation handling (VAD confirmed interrupt + 5s watchdog)
        if self.state in ("ROTATING", "RETURNING_HOME"):
            if vad_active:
                if self._vad_interrupt_since_mono is None:
                    self._vad_interrupt_since_mono = float(now_mono)
                elif (float(now_mono) - self._vad_interrupt_since_mono) >= self.vad_interrupt_confirm_s:
                    self._begin_cancel_pending(now_mono, ignore_accum=False)
                    self.state = "COOLDOWN" if session_active else "IDLE"
                    self._cooldown_until_mono = float(now_mono) + self.cooldown_s
                    self.last_reject_reason = "vad_active"
                    return FaceOrientAction(kind="CANCEL", ts_ms=int(now_ms), reason="vad_interrupt")
            else:
                self._vad_interrupt_since_mono = None

            if (float(now_mono) - self._in_flight_started_mono) >= self.in_flight_timeout_s:
                self._begin_cancel_pending(now_mono, ignore_accum=False)
                self.state = "COOLDOWN" if session_active else "IDLE"
                self._cooldown_until_mono = float(now_mono) + self.cooldown_s
                self.last_reject_reason = "in_flight_timeout"
            return None

        # 2. Session lifecycle transitions
        if session_active and self.state in ("IDLE", "PENDING_RETURN"):
            self.on_session_start(session_id)
        elif not session_active and self.state in ("SESSION_ACTIVE", "COOLDOWN"):
            return self.on_session_end(
                ended_by_nav=nav_busy, now_mono=now_mono, now_ms=now_ms, nav_busy=nav_busy
            )

        # 3. Pending return-to-home-yaw after normal session end
        if self.state == "PENDING_RETURN":
            if self._cancel_pending_req_id is not None:
                return None
            if tts_speaking or vad_active or (float(now_mono) - float(last_vad_mono)) < self.vad_quiet_s:
                self.last_reject_reason = "audio_busy"
                return None
            if (
                self._pending_return_at_mono is not None
                and float(now_mono) >= self._pending_return_at_mono
                and abs(self.accumulated_yaw_rad) > self.return_home_min_rad
                and self._return_steps_remaining > 0
            ):
                self._return_steps_remaining -= 1
                self._pending_return_at_mono = None
                return self._issue_turn(
                    delta_yaw_rad=-self.accumulated_yaw_rad,
                    ts_ms=int(now_ms),
                    now_mono=now_mono,
                    target_state="RETURNING_HOME",
                    reason="return_home_yaw",
                    count_rate=False,
                )
            return None

        # 4. IDLE never rotates
        if self.state == "IDLE":
            self.last_reject_reason = "idle"
            return None

        # 5. COOLDOWN expiry
        if self.state == "COOLDOWN":
            if float(now_mono) < self._cooldown_until_mono:
                self.last_reject_reason = "cooldown"
                return None
            self.state = "SESSION_ACTIVE"

        # 6. SESSION_ACTIVE gates (each gate resets hold timer and records reject reason)
        if self._cancel_pending_req_id is not None:
            self.last_reject_reason = "cancel_pending"
            return None
        if nav_busy:
            self._hold_since_mono = None
            self.last_reject_reason = "nav_busy"
            return None
        if tts_speaking and not self.allow_during_tts:
            self._hold_since_mono = None
            self.last_reject_reason = "tts_speaking"
            return None
        if not (tts_speaking and self.allow_during_tts):
            if vad_active or (float(now_mono) - float(last_vad_mono)) < self.vad_quiet_s:
                self._hold_since_mono = None
                self.last_reject_reason = "vad_recent"
                return None
        if not owner_present:
            self._hold_since_mono = None
            self.last_reject_reason = "owner_absent"
            return None
        if not face_detected:
            self._hold_since_mono = None
            self.last_reject_reason = "no_face"
            return None
        if frame_rx_mono is None or (float(now_mono) - float(frame_rx_mono)) > self.max_frame_age_s:
            self._hold_since_mono = None
            self.last_reject_reason = "frame_stale"
            return None

        delta_yaw = face_x_to_delta_yaw_rad(face_x, hfov_deg=self.hfov_deg, sign=self.sign)
        if abs(delta_yaw) < self.deadzone_rad:
            self._hold_since_mono = None
            self.last_reject_reason = "within_deadzone"
            return None

        if self._hold_since_mono is None:
            self._hold_since_mono = float(now_mono)
            self.last_reject_reason = "holding"
            return None
        if (float(now_mono) - self._hold_since_mono) < self.hold_s:
            self.last_reject_reason = "holding"
            return None

        self._prune_turn_rate(float(now_mono))
        if len(self._turn_timestamps) >= self.max_turns_per_min:
            self.last_reject_reason = "rate_limited"
            return None

        # Always stamp with laptop wall-clock `now_ms` matching adam_nav_bridge (P2 #1)
        return self._issue_turn(
            delta_yaw_rad=delta_yaw,
            ts_ms=int(now_ms),
            now_mono=now_mono,
            target_state="ROTATING",
            reason="face_align",
            count_rate=True,
        )
