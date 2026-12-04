"""Rate-limited Vietnamese Announcer calling existing AI ADAM `POST /internal/tts`."""

from __future__ import annotations

import time
from typing import Callable

from .messages_vi import get_fault_messages

# Spec §7 per-code intervals: immediate (0s), +60s, +180s, then every 600s
_PER_CODE_OFFSETS_S: tuple[float, ...] = (0.0, 60.0, 180.0)
_REPEAT_INTERVAL_S: float = 600.0
_GLOBAL_MIN_INTERVAL_S: float = 20.0


class Announcer:
    """Anti-spam TTS announcer respecting speaking state, global 20s cap, and silent SOFT."""

    def __init__(
        self,
        tts_sender: Callable[[str], bool],
        *,
        clock: Callable[[], float] = time.monotonic,
        enabled: bool = False,
    ) -> None:
        self._tts_sender = tts_sender
        self._clock = clock
        self.enabled = bool(enabled)
        self._last_global_tts: float = -1e9
        # key -> (first_ts, count_sent, last_sent_ts)
        self._key_state: dict[str, tuple[float, int, float]] = {}

    def clear_key(self, key: str) -> None:
        self._key_state.pop(key, None)

    def notify(
        self,
        key: str,
        fault_class: str,
        *,
        moving: bool = False,
        audio_speaking: bool = False,
    ) -> tuple[bool, str]:
        """Attempt to announce a fault via TTS. Returns (sent, reason_code)."""
        if not self.enabled:
            return False, "ANNOUNCE_DISABLED"
        if fault_class == "SOFT":
            return False, "SILENT_SOFT"
        if audio_speaking and not (fault_class == "HARD" and moving):
            return False, "DEFERRED_SPEAKING"

        now = float(self._clock())
        if (now - self._last_global_tts) < _GLOBAL_MIN_INTERVAL_S:
            return False, "RATE_LIMITED_GLOBAL"

        st = self._key_state.get(key)
        if st is not None:
            first_ts, count, last_ts = st
            if count < len(_PER_CODE_OFFSETS_S):
                needed = first_ts + _PER_CODE_OFFSETS_S[count]
                if now < needed:
                    return False, "RATE_LIMITED_KEY"
            else:
                if (now - last_ts) < _REPEAT_INTERVAL_S:
                    return False, "RATE_LIMITED_KEY"
        else:
            first_ts, count = now, 0

        guest_tts, _ = get_fault_messages(key, fault_class)
        try:
            ok = bool(self._tts_sender(guest_tts[:200]))
        except Exception:
            return False, "TTS_SEND_FAILED"
        if not ok:
            return False, "TTS_SEND_FAILED"

        self._last_global_tts = now
        self._key_state[key] = (first_ts, count + 1, now)
        return True, "SENT"
