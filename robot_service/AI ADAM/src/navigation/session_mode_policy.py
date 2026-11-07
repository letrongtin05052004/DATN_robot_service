"""Single Authority for Session & Navigation Mode Timer Policy.

Prevents the 45-second conversational owner-absence timer from expiring while ADAM
is guiding a user down the corridor, enforces the 45-second arrival re-acquisition
window, and rate-limits `3B` queue confirmation TTS to at most 1 utterance per 3.0s.
"""

from __future__ import annotations

from enum import Enum
import math


class NavMode(str, Enum):
    IDLE = "IDLE"
    ENGAGED = "ENGAGED"
    GUIDING_DEPARTING = "GUIDING_DEPARTING"
    GUIDING_MOVING = "GUIDING_MOVING"
    GUIDING_PAUSED = "GUIDING_PAUSED"
    ARRIVED_REACQUIRE = "ARRIVED_REACQUIRE"
    HOMING_ANNOUNCE = "HOMING_ANNOUNCE"
    HOMING = "HOMING"
    HOMING_PAUSED = "HOMING_PAUSED"
    HOMING_STUCK = "HOMING_STUCK"


# Only active in-session guidance / arrival-reacquire modes freeze the 45s session timer.
# Post-session HOMING_* / HOMING_STUCK NEVER freeze any future conversation session!
CONVERSATION_TIMER_FROZEN_MODES = frozenset(
    {
        NavMode.GUIDING_DEPARTING,
        NavMode.GUIDING_MOVING,
        NavMode.GUIDING_PAUSED,
        NavMode.ARRIVED_REACQUIRE,
    }
)

NAVIGATION_ACTIVE_MODES = frozenset(
    {
        NavMode.GUIDING_DEPARTING,
        NavMode.GUIDING_MOVING,
        NavMode.GUIDING_PAUSED,
        NavMode.ARRIVED_REACQUIRE,
        NavMode.HOMING_ANNOUNCE,
        NavMode.HOMING,
        NavMode.HOMING_PAUSED,
    }
)


class SessionModePolicy:
    """Timeout constants and rate-limit helpers for navigation-dialogue coordination."""

    def __init__(
        self,
        *,
        reacquire_window_s: float = 45.0,
        guiding_pause_timeout_s: float = 60.0,
        homing_pause_timeout_s: float = 45.0,
        goal_deadline_s: float = 180.0,
        ack_tts_cooldown_s: float = 3.0,
        home_distance_threshold_m: float = 0.50,
    ) -> None:
        self.reacquire_window_s = float(reacquire_window_s)
        self.guiding_pause_timeout_s = float(guiding_pause_timeout_s)
        self.homing_pause_timeout_s = float(homing_pause_timeout_s)
        self.goal_deadline_s = float(goal_deadline_s)
        self.ack_tts_cooldown_s = float(ack_tts_cooldown_s)
        self.home_distance_threshold_m = float(home_distance_threshold_m)
        self._last_ack_tts_mono: float = -100.0

    @staticmethod
    def should_freeze_conversation_timer(mode: NavMode) -> bool:
        """True only while ADAM is guiding, paused mid-guide, or reacquiring at room."""
        return mode in CONVERSATION_TIMER_FROZEN_MODES

    @staticmethod
    def is_navigation_active(mode: NavMode) -> bool:
        return mode in NAVIGATION_ACTIVE_MODES

    def compute_goal_deadline(self, eta_s: float | None) -> float:
        """Dynamic deadline scaled from Nav2 ETA while enforcing a safe minimum bound."""
        if eta_s is not None and math.isfinite(float(eta_s)) and float(eta_s) > 0.0:
            return max(self.goal_deadline_s, float(eta_s) * 2.5 + 30.0)
        return self.goal_deadline_s

    def allow_spoken_queue_ack(self, now_mono: float) -> bool:
        """Option 3B rate-limiter: allow spoken TTS ack at most once per `3.0s`."""
        if (float(now_mono) - self._last_ack_tts_mono) >= self.ack_tts_cooldown_s:
            self._last_ack_tts_mono = float(now_mono)
            return True
        return False

    def is_away_from_home(
        self,
        current_xy: tuple[float, float] | None,
        home_xy: tuple[float, float],
        last_destination_id: str,
    ) -> bool:
        """Determine whether ADAM needs to navigate back to `home` after session ends.

        If `current_xy` is None (e.g., robot departed `home` and was paused/canceled/aborted
        mid-corridor without a fresh TF coordinate), fail safe to `True` unless confirmed at `home`.
        """
        if current_xy is not None:
            dist = math.hypot(
                float(current_xy[0]) - float(home_xy[0]),
                float(current_xy[1]) - float(home_xy[1]),
            )
            return dist > self.home_distance_threshold_m
        return last_destination_id != "home"
