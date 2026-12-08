"""Adaptive Environment Noise Tier Estimator & VAD Profile Composer for Audio_service.

Pure Python (no I/O, no numpy dependency) so it runs with negligible CPU on Raspberry Pi 5
and can be unit-tested deterministically offline via injectable monotonic clock.

Architecture:
- `NoiseTierEstimator`: tracks a sliding time window of idle ambient RMS samples,
  computes nearest-rank p20 (ambient floor), p50 (median), and p90 (variability), and
  classifies the environment into QUIET / NORMAL / LOUD with hysteresis, attack/release
  dwell, minimum switch interval, strict eligibility gating (no TTS, no motor/nav, no
  saturation, no active phrase), and a fast relocation path that starts on the first
  eligible sample after navigation stops (so arrival TTS does not consume the window).
- `VadProfileComposer`: holds a frozen baseline `VadProfile`, accepts thread-safe setter
  updates from MQTT/nav/estimator, composes the strictest profile via `max()`, and acts as
  the single writer to `AdaptiveVADTracker` / `I2SMicrophoneRecorder` (deferring writes
  while `phrase_active` is True). Threshold computation strictly preserves the invariant
  `effective_ceiling = max(ceiling, noise_floor + margin)`.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from enum import Enum
import math
import threading
import time
from typing import Callable, Mapping, Sequence


class NoiseTier(str, Enum):
    QUIET = "quiet"
    NORMAL = "normal"
    LOUD = "loud"


_TIER_RANK: dict[NoiseTier, int] = {
    NoiseTier.QUIET: 0,
    NoiseTier.NORMAL: 1,
    NoiseTier.LOUD: 2,
}


@dataclass(frozen=True)
class VadProfile:
    base_threshold: float
    multiplier: float
    margin: float
    ceiling: float
    speech_start_chunks: int
    min_speech_duration: float
    silero_idle_threshold: float = 0.50


@dataclass(frozen=True)
class NoiseTierProfile:
    multiplier: float
    margin: float
    ceiling: float
    speech_start_chunks: int
    min_speech_duration: float
    silero_threshold: float = 0.50


DEFAULT_TIER_PROFILES: dict[NoiseTier, NoiseTierProfile] = {
    NoiseTier.QUIET: NoiseTierProfile(
        multiplier=1.50,
        margin=40.0,
        ceiling=1200.0,
        speech_start_chunks=3,
        min_speech_duration=0.20,
        silero_threshold=0.45,
    ),
    NoiseTier.NORMAL: NoiseTierProfile(
        multiplier=1.85,
        margin=100.0,
        ceiling=1800.0,
        speech_start_chunks=3,
        min_speech_duration=0.20,
        silero_threshold=0.50,
    ),
    NoiseTier.LOUD: NoiseTierProfile(
        multiplier=2.00,
        margin=150.0,
        ceiling=3000.0,
        speech_start_chunks=5,
        min_speech_duration=0.40,
        silero_threshold=0.60,
    ),
}


def nearest_rank_percentile(values: Sequence[float], pct: float) -> float:
    """Compute nearest-rank percentile on a non-empty sequence of floats."""
    n = len(values)
    if n == 0:
        return 0.0
    ordered = sorted(values)
    p = max(0.0, min(100.0, float(pct)))
    if p <= 0.0:
        return float(ordered[0])
    idx = max(0, min(n - 1, math.ceil((p / 100.0) * n) - 1))
    return float(ordered[idx])


def compute_composed_threshold(
    noise_floor: float,
    *,
    base_threshold: float,
    multiplier: float,
    margin: float,
    ceiling: float | None,
) -> float:
    """Match `audio_hardware.compute_vad_threshold` exactly: preserve `floor + margin` invariant."""
    nf = max(0.0, float(noise_floor))
    dynamic = max(nf * float(multiplier), nf + float(margin))
    thr = max(float(base_threshold), dynamic)
    if ceiling is not None:
        effective_ceiling = max(float(ceiling), nf + float(margin))
        thr = min(thr, effective_ceiling)
    return float(thr)


def validate_tier_thresholds(
    *,
    normal_down_rms: float,
    normal_up_rms: float,
    loud_down_rms: float,
    loud_up_rms: float,
) -> bool:
    """Verify strict hysteresis ordering: N2Q < Q2N <= L2N < N2L and all > 0."""
    return (
        normal_down_rms > 0.0
        and normal_down_rms < normal_up_rms
        and normal_up_rms <= loud_down_rms
        and loud_down_rms < loud_up_rms
    )


class NoiseTierEstimator:
    """Online ambient noise tier classifier (QUIET / NORMAL / LOUD)."""

    def __init__(
        self,
        *,
        window_s: float = 6.0,
        normal_up_rms: float = 220.0,
        normal_down_rms: float = 170.0,
        loud_up_rms: float = 550.0,
        loud_down_rms: float = 420.0,
        attack_s: float = 2.0,
        release_s: float = 2.0,
        min_switch_s: float = 2.0,
        relocation_dwell_s: float = 0.8,
        relocation_min_samples: int = 15,
        relocation_window_s: float = 4.0,
        post_tts_cooldown_s: float = 1.0,
        post_reset_cooldown_s: float = 0.2,
        min_samples: int = 15,
        max_samples: int = 512,
        initial_tier: NoiseTier = NoiseTier.QUIET,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.window_s = max(1.0, float(window_s))
        self.normal_up_rms = float(normal_up_rms)
        self.normal_down_rms = float(normal_down_rms)
        self.loud_up_rms = float(loud_up_rms)
        self.loud_down_rms = float(loud_down_rms)
        self.thresholds_valid = validate_tier_thresholds(
            normal_down_rms=self.normal_down_rms,
            normal_up_rms=self.normal_up_rms,
            loud_down_rms=self.loud_down_rms,
            loud_up_rms=self.loud_up_rms,
        )
        self.attack_s = max(0.0, float(attack_s))
        self.release_s = max(0.0, float(release_s))
        self.min_switch_s = max(0.0, float(min_switch_s))
        self.relocation_dwell_s = max(0.0, float(relocation_dwell_s))
        self.relocation_min_samples = max(1, int(relocation_min_samples))
        self.relocation_window_s = max(0.5, float(relocation_window_s))
        self.post_tts_cooldown_s = max(0.0, float(post_tts_cooldown_s))
        self.post_reset_cooldown_s = max(0.0, float(post_reset_cooldown_s))
        self.min_samples = max(1, int(min_samples))
        self._clock = clock or time.monotonic

        self._samples: deque[tuple[float, float]] = deque(maxlen=max(64, int(max_samples)))
        self.tier: NoiseTier = initial_tier
        self._candidate_tier: NoiseTier | None = None
        self._candidate_since: float | None = None
        self._last_switch_ts: float | None = None
        self._last_playback_end_ts: float = -1e9
        self._last_capture_reset_ts: float = -1e9
        self._relocation_pending: bool = False
        self._relocation_until_ts: float = -1e9
        self.switch_count: int = 0
        self.last_p20: float = 0.0
        self.last_p50: float = 0.0
        self.last_p90: float = 0.0

    def _now(self, now: float | None = None) -> float:
        return float(self._clock() if now is None else now)

    def mark_playback_ended(self, now: float | None = None) -> None:
        self._last_playback_end_ts = self._now(now)

    def mark_capture_reset(self, now: float | None = None) -> None:
        self._last_capture_reset_ts = self._now(now)

    def on_nav_stopped(self, now: float | None = None) -> None:
        """Arm fast relocation path; window timer starts on the first eligible sample after stop."""
        self._samples.clear()
        self._candidate_tier = None
        self._candidate_since = None
        self._relocation_pending = True
        self._relocation_until_ts = -1e9

    def reset(self, *, tier: NoiseTier = NoiseTier.QUIET) -> None:
        self._samples.clear()
        self.tier = tier
        self._candidate_tier = None
        self._candidate_since = None
        self._last_switch_ts = None
        self._relocation_pending = False
        self._relocation_until_ts = -1e9
        self.switch_count = 0
        self.last_p20 = 0.0
        self.last_p50 = 0.0
        self.last_p90 = 0.0

    def is_eligible(
        self,
        *,
        now: float | None = None,
        phrase_active: bool = False,
        playback_active: bool = False,
        nav_moving: bool = False,
        motor_busy: bool = False,
        saturated: bool = False,
        loopback: bool = False,
    ) -> bool:
        if (
            phrase_active
            or playback_active
            or nav_moving
            or motor_busy
            or saturated
            or loopback
        ):
            return False
        ts = self._now(now)
        if (ts - self._last_playback_end_ts) < self.post_tts_cooldown_s:
            return False
        if (ts - self._last_capture_reset_ts) < self.post_reset_cooldown_s:
            return False
        return True

    def _classify_with_hysteresis(self, p20: float) -> NoiseTier:
        if self.tier == NoiseTier.QUIET:
            if p20 >= self.loud_up_rms:
                return NoiseTier.LOUD
            if p20 >= self.normal_up_rms:
                return NoiseTier.NORMAL
            return NoiseTier.QUIET
        if self.tier == NoiseTier.NORMAL:
            if p20 >= self.loud_up_rms:
                return NoiseTier.LOUD
            if p20 <= self.normal_down_rms:
                return NoiseTier.QUIET
            return NoiseTier.NORMAL
        # self.tier == NoiseTier.LOUD
        if p20 <= self.normal_down_rms:
            return NoiseTier.QUIET
        if p20 <= self.loud_down_rms:
            return NoiseTier.NORMAL
        return NoiseTier.LOUD

    def observe(
        self,
        rms: float,
        *,
        now: float | None = None,
        phrase_active: bool = False,
        playback_active: bool = False,
        nav_moving: bool = False,
        motor_busy: bool = False,
        saturated: bool = False,
        loopback: bool = False,
    ) -> tuple[NoiseTier, bool]:
        """Ingest one idle RMS sample and return `(current_tier, changed)`."""
        ts = self._now(now)
        if not self.is_eligible(
            now=ts,
            phrase_active=phrase_active,
            playback_active=playback_active,
            nav_moving=nav_moving,
            motor_busy=motor_busy,
            saturated=saturated,
            loopback=loopback,
        ):
            return self.tier, False

        val = float(rms)
        if not math.isfinite(val) or val < 0.0:
            return self.tier, False

        # Start relocation fast-path window on the FIRST eligible sample after nav stops,
        # so arrival TTS playback + cooldown cannot expire the relocation window.
        if self._relocation_pending:
            self._relocation_pending = False
            self._relocation_until_ts = ts + self.relocation_window_s

        self._samples.append((ts, val))
        cutoff = ts - self.window_s
        while self._samples and self._samples[0][0] < cutoff:
            self._samples.popleft()

        in_relocation = ts <= self._relocation_until_ts
        required_samples = self.relocation_min_samples if in_relocation else self.min_samples
        if len(self._samples) < required_samples:
            return self.tier, False

        vals = [s[1] for s in self._samples]
        p20 = nearest_rank_percentile(vals, 20.0)
        p50 = nearest_rank_percentile(vals, 50.0)
        p90 = nearest_rank_percentile(vals, 90.0)
        self.last_p20 = p20
        self.last_p50 = p50
        self.last_p90 = p90

        target = self._classify_with_hysteresis(p20)
        if target == self.tier:
            self._candidate_tier = None
            self._candidate_since = None
            return self.tier, False

        if self._candidate_tier != target:
            self._candidate_tier = target
            self._candidate_since = ts
            return self.tier, False

        assert self._candidate_since is not None
        is_up = _TIER_RANK[target] > _TIER_RANK[self.tier]
        if in_relocation:
            required_dwell = self.relocation_dwell_s
        else:
            required_dwell = self.attack_s if is_up else self.release_s

        if (ts - self._candidate_since) < required_dwell:
            return self.tier, False

        if (
            not in_relocation
            and self._last_switch_ts is not None
            and (ts - self._last_switch_ts) < self.min_switch_s
        ):
            return self.tier, False

        self.tier = target
        self._last_switch_ts = ts
        self._candidate_tier = None
        self._candidate_since = None
        self._relocation_until_ts = -1e9
        self.switch_count += 1
        return self.tier, True


class VadProfileComposer:
    """Thread-safe single writer composing baseline + user override + NoiseTier + NAV_LISTEN."""

    def __init__(
        self,
        baseline: VadProfile,
        *,
        tier_profiles: Mapping[NoiseTier, NoiseTierProfile] | None = None,
        nav_base_threshold: float = 280.0,
        nav_margin: float = 120.0,
        nav_min_speech_duration: float = 0.40,
        mode: str = "1",
        adaptive_motion_vad: bool = False,
        calib_floor: float = 0.0,
        compute_threshold_fn: Callable[..., float] = compute_composed_threshold,
    ) -> None:
        self._lock = threading.Lock()
        self.baseline = baseline
        self._tier_profiles: dict[NoiseTier, NoiseTierProfile] = dict(
            DEFAULT_TIER_PROFILES if tier_profiles is None else tier_profiles
        )
        self.nav_base_threshold = float(nav_base_threshold)
        self.nav_margin = float(nav_margin)
        self.nav_min_speech_duration = float(nav_min_speech_duration)
        self._mode = self._normalize_mode(mode)
        self._adaptive_motion_vad = bool(adaptive_motion_vad)
        self._calib_floor = max(0.0, float(calib_floor))
        self._compute_threshold_fn = compute_threshold_fn

        self._user_base_rms: float | None = None
        self._nav_active: bool = False
        self._tier: NoiseTier = NoiseTier.QUIET
        self._dirty: bool = True

    @staticmethod
    def _normalize_mode(mode: str) -> str:
        val = str(mode or "0").strip().lower()
        return val if val in ("0", "shadow", "1") else "0"

    @property
    def mode(self) -> str:
        with self._lock:
            return self._mode

    @property
    def tier(self) -> NoiseTier:
        with self._lock:
            return self._tier

    @property
    def nav_active(self) -> bool:
        with self._lock:
            return self._nav_active

    @property
    def dirty(self) -> bool:
        with self._lock:
            return self._dirty

    def set_user_base(self, rms: float | None) -> None:
        with self._lock:
            new_val = None if rms is None else float(rms)
            if self._user_base_rms != new_val:
                self._user_base_rms = new_val
                self._dirty = True

    def set_nav_active(self, active: bool) -> None:
        with self._lock:
            flag = bool(active)
            if self._nav_active != flag:
                self._nav_active = flag
                self._dirty = True

    def set_tier(self, tier: NoiseTier) -> None:
        with self._lock:
            if self._tier != tier:
                self._tier = tier
                self._dirty = True

    def set_mode(self, mode: str) -> None:
        with self._lock:
            norm = self._normalize_mode(mode)
            if self._mode != norm:
                self._mode = norm
                self._dirty = True

    def reset(self) -> None:
        """Restore composer state to exact frozen baseline."""
        with self._lock:
            self._user_base_rms = None
            self._nav_active = False
            self._tier = NoiseTier.QUIET
            self._dirty = True

    def compose(self) -> VadProfile:
        with self._lock:
            base_thr = (
                self._user_base_rms
                if self._user_base_rms is not None
                else self.baseline.base_threshold
            )
            multiplier = self.baseline.multiplier
            margin = self.baseline.margin
            ceiling = self.baseline.ceiling
            speech_start_chunks = self.baseline.speech_start_chunks
            min_speech_duration = self.baseline.min_speech_duration
            silero_idle = self.baseline.silero_idle_threshold

            if self._mode == "1":
                tp = self._tier_profiles.get(self._tier)
                if tp is not None:
                    multiplier = max(multiplier, tp.multiplier)
                    margin = max(margin, tp.margin)
                    ceiling = max(ceiling, tp.ceiling)
                    speech_start_chunks = max(speech_start_chunks, tp.speech_start_chunks)
                    min_speech_duration = max(min_speech_duration, tp.min_speech_duration)
                    silero_idle = max(silero_idle, tp.silero_threshold)

            if self._nav_active and not self._adaptive_motion_vad:
                base_thr = max(base_thr, self.nav_base_threshold)
                margin = max(margin, self.nav_margin)
                min_speech_duration = max(min_speech_duration, self.nav_min_speech_duration)

            base_thr = min(base_thr, ceiling)
            return VadProfile(
                base_threshold=float(base_thr),
                multiplier=float(multiplier),
                margin=float(margin),
                ceiling=float(ceiling),
                speech_start_chunks=int(speech_start_chunks),
                min_speech_duration=float(min_speech_duration),
                silero_idle_threshold=float(silero_idle),
            )

    def apply(
        self,
        tracker,
        recorder,
        *,
        phrase_active: bool = False,
        force: bool = False,
        ambient_p50: float | None = None,
    ) -> bool:
        """Apply composed profile to tracker/recorder. Deferred while `phrase_active` is True."""
        if phrase_active:
            return False
        if tracker is None or recorder is None:
            return False
        with self._lock:
            if not force and not self._dirty:
                return False
            self._dirty = False
            mode = self._mode
            nav_active = self._nav_active
        eff = self.compose()

        prev_start_chunks = int(getattr(tracker, "speech_start_chunks", eff.speech_start_chunks))
        tracker.base_threshold = eff.base_threshold
        tracker.multiplier = eff.multiplier
        tracker.margin = eff.margin
        tracker.ceiling = eff.ceiling
        tracker.speech_start_chunks = eff.speech_start_chunks
        if prev_start_chunks != eff.speech_start_chunks and hasattr(tracker, "reset_debounce"):
            tracker.reset_debounce()

        # Downwards-only anti-deafening floor clamp via ambient p50 (only in mode "1", stationary, idle).
        # Never clamps to ceiling and never raises noise_floor.
        cur_floor = float(getattr(tracker, "noise_floor", 0.0))
        if (
            mode == "1"
            and not nav_active
            and ambient_p50 is not None
            and ambient_p50 > 0.0
        ):
            max_allowed_floor = max(float(ambient_p50) * 1.5, self._calib_floor)
            if cur_floor > max_allowed_floor:
                cur_floor = max_allowed_floor
                tracker.noise_floor = cur_floor

        tracker.threshold = self._compute_threshold_fn(
            cur_floor,
            base_threshold=eff.base_threshold,
            multiplier=eff.multiplier,
            margin=eff.margin,
            ceiling=eff.ceiling,
        )
        recorder.noise_floor = cur_floor
        recorder.silence_threshold = tracker.threshold
        recorder.min_speech_duration = eff.min_speech_duration

        silero_gate = getattr(recorder, "silero_gate", None)
        if silero_gate is not None and hasattr(silero_gate, "idle_threshold"):
            # In mode "1": max(baseline, tier); in mode "0"/"shadow": restored to baseline.
            silero_gate.idle_threshold = eff.silero_idle_threshold
        return True
