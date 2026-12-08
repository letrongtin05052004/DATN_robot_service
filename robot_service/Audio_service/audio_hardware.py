import os
import io
import time
import math
import wave
import hashlib
import threading
import subprocess
import tempfile
import struct
import statistics
from collections import OrderedDict, deque
try:
    import numpy as np
except ImportError:
    np = None
try:
    import pyaudio
except ImportError:
    pyaudio = None
import config
try:
    from silero_vad_gate import SileroVadGate
except ImportError:
    SileroVadGate = None


def compute_robust_noise_floor(rms_values, percentile=50.0):
    """
    Compute a robust estimate of noise floor from a sequence of RMS values.
    Uses median (default 50th percentile) to reject startup transients and bursts.
    """
    if not rms_values:
        return 0.0

    cleaned = []
    for x in rms_values:
        try:
            val = float(x)
            if math.isfinite(val) and val >= 0:
                cleaned.append(val)
        except (ValueError, TypeError):
            continue

    if not cleaned:
        return 0.0

    cleaned.sort()
    n = len(cleaned)
    if percentile == 50.0:
        return float(statistics.median(cleaned))

    idx = (percentile / 100.0) * (n - 1)
    low = int(math.floor(idx))
    high = int(math.ceil(idx))
    if low == high:
        return float(cleaned[low])
    weight = idx - low
    return float(cleaned[low] * (1.0 - weight) + cleaned[high] * weight)


def compute_vad_threshold(
    noise_floor: float,
    base_threshold: float = None,
    multiplier: float = None,
    margin: float = None,
    ceiling: float = None,
) -> float:
    """
    Compute safe VAD threshold from estimated noise floor.
    Guarantees:
      threshold >= noise_floor + margin
      threshold >= base_threshold
      ceiling never pulls threshold below noise_floor + margin.
    """
    base = float(base_threshold if base_threshold is not None else getattr(config, 'SILENCE_THRESHOLD', 180))
    mult = float(multiplier if multiplier is not None else getattr(config, 'VAD_NOISE_MULTIPLIER', 3.0))
    marg = float(margin if margin is not None else getattr(config, 'VAD_NOISE_MARGIN', 80))
    ceil = getattr(config, 'VAD_THRESHOLD_CEILING', 1200) if ceiling is None else ceiling

    nf = max(0.0, float(noise_floor))
    calc_thresh = max(nf * mult, nf + marg, base)

    if ceil is not None and ceil > 0:
        effective_ceiling = max(float(ceil), nf + marg)
        calc_thresh = min(calc_thresh, effective_ceiling)

    return max(calc_thresh, nf + marg)


def update_adaptive_noise_floor(
    current_noise_floor: float,
    new_rms: float,
    alpha_up: float = None,
    alpha_down: float = None,
) -> float:
    """
    Smoothly adapt noise floor with asymmetric attack/release.
    When new_rms > current: slow attack to prevent absorbing speech into noise.
    When new_rms < current: controlled release to track recovering quiet floor.
    """
    a_up = float(alpha_up if alpha_up is not None else getattr(config, 'VAD_ADAPT_ALPHA_UP', 0.02))
    a_down = float(alpha_down if alpha_down is not None else getattr(config, 'VAD_ADAPT_ALPHA_DOWN', 0.05))

    c_nf = max(0.0, float(current_noise_floor))
    n_rms = max(0.0, float(new_rms))

    if n_rms > c_nf:
        return c_nf + a_up * (n_rms - c_nf)
    else:
        return c_nf - a_down * (c_nf - n_rms)


def is_speech_candidate_rms(
    candidate_rms,
    min_variation: float = None,
    min_spread: float = None,
) -> bool:
    """
    Classify whether a candidate sequence of RMS values exhibits the dynamic energy
    variation characteristic of speech (phonemes/syllables), as opposed to steady
    unvarying background noise (such as fans, motors, or electrical hum).
    """
    if not candidate_rms or len(candidate_rms) < 2:
        return False

    min_var = float(
        min_variation if min_variation is not None
        else getattr(config, 'VAD_MIN_SPEECH_VARIATION', 0.05)
    )
    min_spr = float(
        min_spread if min_spread is not None
        else getattr(config, 'VAD_MIN_SPEECH_SPREAD', 10.0)
    )

    vals = [float(x) for x in candidate_rms]
    spread = max(vals) - min(vals)
    mean_val = sum(vals) / len(vals)
    rel_spread = spread / max(mean_val, 1.0)

    return (spread >= min_spr) and (rel_spread >= min_var)


class BiquadHighPassFilter:
    """2nd-order Butterworth high-pass filter (pure Python/math, no scipy) for VAD RMS only."""

    def __init__(self, cutoff_hz: float = 250.0, sample_rate: int = 16000) -> None:
        self.cutoff_hz = max(10.0, float(cutoff_hz))
        self.sample_rate = max(1000, int(sample_rate))
        w0 = 2.0 * math.pi * self.cutoff_hz / float(self.sample_rate)
        cos_w0 = math.cos(w0)
        sin_w0 = math.sin(w0)
        alpha = sin_w0 / math.sqrt(2.0)  # Q = 1/sqrt(2) (Butterworth)
        a0 = 1.0 + alpha
        self.b0 = ((1.0 + cos_w0) * 0.5) / a0
        self.b1 = (-(1.0 + cos_w0)) / a0
        self.b2 = ((1.0 + cos_w0) * 0.5) / a0
        self.a1 = (-2.0 * cos_w0) / a0
        self.a2 = (1.0 - alpha) / a0
        self._z1 = 0.0
        self._z2 = 0.0
        self._primed = False

    def reset(self) -> None:
        self._z1 = 0.0
        self._z2 = 0.0
        self._primed = False

    def process_pcm16_rms(self, pcm_bytes: bytes) -> float:
        """Filter int16 mono PCM in-memory and return filtered RMS without altering pcm_bytes."""
        n_samples = len(pcm_bytes) // 2
        if n_samples <= 0:
            return 0.0
        samples = struct.unpack(f"<{n_samples}h", pcm_bytes[: n_samples * 2])
        b0, b1, b2, a1, a2 = self.b0, self.b1, self.b2, self.a1, self.a2
        if not self._primed:
            x0 = float(samples[0])
            self._z1 = -b0 * x0
            self._z2 = b2 * x0
            self._primed = True
        z1, z2 = self._z1, self._z2
        acc = 0.0
        for x in samples:
            y = b0 * x + z1
            z1 = b1 * x - a1 * y + z2
            z2 = b2 * x - a2 * y
            acc += y * y
        self._z1, self._z2 = z1, z2
        return math.sqrt(acc / n_samples)


class AdaptiveVADTracker:
    """
    Maintains background noise floor and threshold tracking during idle periods,
    and manages speech candidate window and debouncing across consecutive chunks.
    """
    def __init__(
        self,
        base_threshold=None,
        multiplier=None,
        margin=None,
        ceiling=None,
        alpha_up=None,
        alpha_down=None,
        speech_start_chunks=None,
        min_speech_variation=None,
        min_speech_spread=None,
        initial_noise_floor=0.0,
        loopback_mode=None,
        adaptive_motion_vad=None,
    ):
        self.loopback_mode = (
            getattr(config, 'ENABLE_LOOPBACK_TEST', False)
            if loopback_mode is None
            else bool(loopback_mode)
        )
        if self.loopback_mode:
            default_base = getattr(config, 'LOOPBACK_SILENCE_THRESHOLD', 40)
            default_mult = getattr(config, 'LOOPBACK_VAD_NOISE_MULTIPLIER', 1.2)
            default_marg = getattr(config, 'LOOPBACK_VAD_NOISE_MARGIN', 10.0)
            default_chunks = getattr(config, 'LOOPBACK_SPEECH_START_CHUNKS', 3)
            default_var = getattr(config, 'LOOPBACK_MIN_SPEECH_VARIATION', 0.05)
            default_spread = getattr(config, 'LOOPBACK_MIN_SPEECH_SPREAD', 10.0)
        else:
            default_base = getattr(config, 'SILENCE_THRESHOLD', 180)
            default_mult = getattr(config, 'VAD_NOISE_MULTIPLIER', 3.0)
            default_marg = getattr(config, 'VAD_NOISE_MARGIN', 80)
            default_chunks = getattr(config, 'VAD_SPEECH_START_CHUNKS', 3)
            default_var = getattr(config, 'VAD_MIN_SPEECH_VARIATION', 0.05)
            default_spread = getattr(config, 'VAD_MIN_SPEECH_SPREAD', 10.0)

        self.base_threshold = float(base_threshold if base_threshold is not None else default_base)
        self.multiplier = float(multiplier if multiplier is not None else default_mult)
        self.margin = float(margin if margin is not None else default_marg)
        self.ceiling = ceiling
        self.alpha_up = alpha_up
        self.alpha_down = alpha_down
        self.speech_start_chunks = int(
            speech_start_chunks if speech_start_chunks is not None else default_chunks
        )
        self.min_speech_variation = float(
            min_speech_variation if min_speech_variation is not None else default_var
        )
        self.min_speech_spread = float(
            min_speech_spread if min_speech_spread is not None else default_spread
        )
        self.noise_floor = max(0.0, float(initial_noise_floor))
        # Snapshot of the last known-clean baseline. Updated only while the
        # tracker is fed ordinary idle chunks (no saturation guard active),
        # so a quality fault can restore it instead of inheriting a poisoned
        # noise floor/threshold from corrupt frames.
        self.clean_noise_floor = self.noise_floor
        self.clean_threshold = None
        self.threshold = compute_vad_threshold(
            self.noise_floor,
            base_threshold=self.base_threshold,
            multiplier=self.multiplier,
            margin=self.margin,
            ceiling=self.ceiling,
        )
        self.consecutive_speech_chunks = 0
        self.candidate_chunks = []
        self.last_candidate_metrics = None
        self.adaptive_motion_vad = (
            bool(getattr(config, "ADAPTIVE_MOTION_VAD", False))
            if adaptive_motion_vad is None
            else bool(adaptive_motion_vad)
        )
        self.motion_state: str = "idle"
        self._state_floors: dict[str, float | None] = {
            "idle": self.noise_floor,
            "moving": None,
        }
        self._moving_rms_window: deque[float] = deque(maxlen=32)
        self._motion_pending_state: str | None = None
        self._motion_pending_since: float | None = None

    def set_motion_state(
        self,
        moving: bool,
        *,
        now: float | None = None,
        hysteresis_s: float | None = None,
    ) -> bool:
        """Switch between 'idle' and 'moving' noise-floor profiles with hysteresis."""
        target = "moving" if bool(moving) else "idle"
        if target == self.motion_state:
            self._motion_pending_state = None
            self._motion_pending_since = None
            return False

        t_now = time.monotonic() if now is None else float(now)
        hyst = (
            float(getattr(config, "MOVING_VAD_HYSTERESIS_S", 0.5))
            if hysteresis_s is None
            else max(0.0, float(hysteresis_s))
        )
        if hyst > 0.0:
            if self._motion_pending_state != target:
                self._motion_pending_state = target
                self._motion_pending_since = t_now
                return False
            if self._motion_pending_since is None or (t_now - self._motion_pending_since) < hyst:
                return False

        self._motion_pending_state = None
        self._motion_pending_since = None

        # Save outgoing state's learned floor
        self._state_floors[self.motion_state] = float(self.noise_floor)
        self.motion_state = target

        if target == "moving":
            self._moving_rms_window.clear()
            prev_moving = self._state_floors.get("moving")
            if prev_moving is not None and prev_moving > 0.0:
                self.noise_floor = float(prev_moving)
        else:
            prev_idle = self._state_floors.get("idle")
            if prev_idle is not None:
                self.noise_floor = float(prev_idle)

        self.threshold = compute_vad_threshold(
            self.noise_floor,
            base_threshold=self.base_threshold,
            multiplier=self.multiplier,
            margin=self.margin,
            ceiling=self.ceiling,
        )
        self.reset_debounce()
        return True

    def adapt_to_stationary_noise(self, recent_rms) -> tuple[float, float]:
        """Raise noise floor to a robust low-percentile estimate of steady elevated noise."""
        if not recent_rms:
            return self.noise_floor, self.threshold
        est = compute_robust_noise_floor(recent_rms, percentile=20.0)
        self.noise_floor = max(float(self.noise_floor), float(est))
        self._state_floors[self.motion_state] = float(self.noise_floor)
        self.threshold = compute_vad_threshold(
            self.noise_floor,
            base_threshold=self.base_threshold,
            multiplier=self.multiplier,
            margin=self.margin,
            ceiling=self.ceiling,
        )
        self.reset_debounce()
        return self.noise_floor, self.threshold

    def calibrate(self, rms_samples, percentile=None):
        """Calibrate noise floor and threshold from initial ambient samples."""
        pct = 50.0 if percentile is None else float(percentile)
        self.noise_floor = compute_robust_noise_floor(rms_samples, percentile=pct)
        self.threshold = compute_vad_threshold(
            self.noise_floor,
            base_threshold=self.base_threshold,
            multiplier=self.multiplier,
            margin=self.margin,
            ceiling=self.ceiling,
        )
        self.reset_debounce()
        return self.noise_floor, self.threshold

    def mark_clean_baseline(self):
        """Snapshot the current noise floor/threshold as the last clean state."""
        self.clean_noise_floor = self.noise_floor
        self.clean_threshold = self.threshold

    def restore_clean_baseline(self):
        """Restore the last known-clean noise floor/threshold.

        Used when a quality fault contaminates recalibration frames so the
        tracker does not inherit an elevated threshold from corrupt audio.
        """
        self.noise_floor = self.clean_noise_floor
        if self.clean_threshold is not None:
            self.threshold = self.clean_threshold
        else:
            self.threshold = compute_vad_threshold(self.noise_floor)

    def reset_debounce(self):
        """Reset consecutive speech debounce counter and candidate window."""
        self.consecutive_speech_chunks = 0
        self.candidate_chunks = []

    def feed_idle_chunk(self, rms: float) -> bool:
        """
        Process a single audio chunk during idle state (before phrase starts).
        Returns True if speech candidate window satisfies duration and dynamic variation.
        Returns False if remaining in idle state.
        """
        admission_threshold = self.threshold
        if self.loopback_mode:
            # Speaker-to-mic loopback decays within a phrase; adaptive
            # threshold can exceed its first valid chunk. Keep explicit test
            # admission bounded by the configured floor, never production.
            admission_threshold = max(self.base_threshold, self.noise_floor + 10.0)

        if rms > admission_threshold:
            self.candidate_chunks.append(float(rms))
            self.consecutive_speech_chunks = len(self.candidate_chunks)

            if self.consecutive_speech_chunks >= self.speech_start_chunks:
                eval_window = self.candidate_chunks[-self.speech_start_chunks:]
                vals = [float(x) for x in eval_window]
                spread = max(vals) - min(vals)
                mean_val = sum(vals) / len(vals)
                rel_spread = spread / max(mean_val, 1.0)
                is_candidate = is_speech_candidate_rms(
                    eval_window,
                    min_variation=self.min_speech_variation,
                    min_spread=self.min_speech_spread,
                )
                if self.loopback_mode:
                    is_candidate = is_candidate and mean_val >= (self.noise_floor + 30.0)
                self.last_candidate_metrics = {
                    "eval_window": list(eval_window),
                    "spread": spread,
                    "rel_spread": rel_spread,
                    "threshold": admission_threshold,
                    "noise_floor": self.noise_floor,
                    "admitted": is_candidate,
                    "loopback_mode": self.loopback_mode,
                }
                if is_candidate:
                    if self.loopback_mode:
                        print(
                            f"[Audio Hardware] [LOOPBACK TEST] Weak speech candidate admitted: "
                            f"window={[round(x, 1) for x in eval_window]}, "
                            f"spread={spread:.1f}>={self.min_speech_spread}, "
                            f"rel_var={rel_spread:.3f}>={self.min_speech_variation}, "
                            f"threshold={admission_threshold:.1f}, noise_floor={self.noise_floor:.1f}"
                        )
                    return True
                else:
                    # Steady elevated noise detected: classify as background noise and update threshold
                    if self.adaptive_motion_vad and self.motion_state == "moving":
                        for c in self.candidate_chunks:
                            self._moving_rms_window.append(float(c))
                        self.noise_floor = compute_robust_noise_floor(
                            self._moving_rms_window, percentile=15.0
                        )
                        self._state_floors["moving"] = float(self.noise_floor)
                    else:
                        for c in self.candidate_chunks:
                            self.noise_floor = update_adaptive_noise_floor(
                                self.noise_floor,
                                c,
                                alpha_up=self.alpha_up,
                                alpha_down=self.alpha_down,
                            )
                        self._state_floors[self.motion_state] = float(self.noise_floor)
                    self.threshold = compute_vad_threshold(
                        self.noise_floor,
                        base_threshold=self.base_threshold,
                        multiplier=self.multiplier,
                        margin=self.margin,
                        ceiling=self.ceiling,
                    )
                    self.reset_debounce()
                    return False
            return False
        else:
            self.reset_debounce()
            if self.adaptive_motion_vad and self.motion_state == "moving":
                self._moving_rms_window.append(float(rms))
                self.noise_floor = compute_robust_noise_floor(
                    self._moving_rms_window, percentile=15.0
                )
                self._state_floors["moving"] = float(self.noise_floor)
            else:
                self.noise_floor = update_adaptive_noise_floor(
                    self.noise_floor,
                    rms,
                    alpha_up=self.alpha_up,
                    alpha_down=self.alpha_down,
                )
                self._state_floors[self.motion_state] = float(self.noise_floor)
            self.threshold = compute_vad_threshold(
                self.noise_floor,
                base_threshold=self.base_threshold,
                multiplier=self.multiplier,
                margin=self.margin,
                ceiling=self.ceiling,
            )
            return False


class I2SMicrophoneRecorder:
    """
    Capture 16 kHz mono PCM from the ALSA ``boosted_mic`` device.

    ALSA owns physical channel selection and sample-rate conversion. Python only
    applies optional software gain, VAD, WAV packaging, and optional SoX noise
    reduction.
    """
    def __init__(self):
        self.p = pyaudio.PyAudio()
        self.stream = None
        self.input_device_index = None
        self.hw_sample_rate = getattr(config, 'HW_SAMPLE_RATE', 16000)
        self.hw_channels = getattr(config, 'HW_CHANNELS', 1)
        self.target_sample_rate = getattr(config, 'SAMPLE_RATE', 16000)
        self.target_channels = getattr(config, 'CHANNELS', 1)
        self.chunk_size = getattr(config, 'CHUNK_SIZE', 512)
        
        self.pop_trim_duration = getattr(config, 'POP_TRIM_DURATION', 0.2)
        self.enable_noise_reduction = getattr(config, 'ENABLE_NOISE_REDUCTION', False)
        self.noise_prof_path = getattr(config, 'NOISE_PROF_PATH', "noise.prof")
        self.sox_noise_factor = getattr(config, 'SOX_NOISE_FACTOR', 0.2)

        # Private dynamic SoX noise profile. The legacy static
        # config.NOISE_PROF_PATH was generated from 48 kHz stereo audio and
        # makes SoX segfault on 16 kHz mono WAV, so it is never used here.
        # A TemporaryDirectory is owned per recorder and removed on close().
        self._noise_profile_dir = None
        self._noise_profile_path = None
        self._noise_profile_ready = False
        self._noise_profile_last_refresh = 0.0
        self._noise_profile_min_interval = 30.0
        # Target is a PCM16 BYTE count for ~1 second of audio (2 bytes per
        # sample), matching the bytearray lengths used below. Previously this
        # was a sample count, so the buffer was effectively half a second.
        self._noise_profile_sample_target = max(
            1, int(self.target_sample_rate * 2)
        )
        # Minimum clean PCM bytes required before a profile seed is accepted
        # (~0.5 second of PCM16 audio). Below this the calibration window is
        # too short to trust and the profile is skipped instead of learning
        # speech-like frames.
        self._noise_profile_min_seed_bytes = max(
            1, int(self.target_sample_rate * 2 * 0.5)
        )
        self._noise_profile_samples = bytearray()
        self._noise_profile_sox_timeout = 10.0
        # Pending idle PCM that has not yet been committed to a profile.
        # Committed before filtering a completed phrase so the freshest
        # trusted idle window is used without extra mic reads.
        self._noise_profile_pending = bytearray()
        
        self.loopback_test = getattr(config, 'ENABLE_LOOPBACK_TEST', False)
        if self.loopback_test:
            self.silence_threshold = getattr(config, 'LOOPBACK_SILENCE_THRESHOLD', 40)
            print("[Audio Hardware] *** EXPLICIT ACOUSTIC LOOPBACK TEST MODE ACTIVE (ADAM_AUDIO_LOOPBACK_TEST=1) ***")
            print(
                f"[Audio Hardware] [LOOPBACK TEST] Config: base_threshold={self.silence_threshold}, "
                f"multiplier={getattr(config, 'LOOPBACK_VAD_NOISE_MULTIPLIER', 1.2)}, "
                f"margin={getattr(config, 'LOOPBACK_VAD_NOISE_MARGIN', 10.0)}, "
                f"speech_start_chunks={getattr(config, 'LOOPBACK_SPEECH_START_CHUNKS', 3)}"
            )
        else:
            self.silence_threshold = getattr(config, 'SILENCE_THRESHOLD', 180)

        self.silence_duration = getattr(config, 'SILENCE_DURATION', 2.2)
        self.idle_silence_duration = float(getattr(config, 'IDLE_SILENCE_DURATION', 1.0))
        self.trailing_silence_keep_s = float(getattr(config, 'TRAILING_SILENCE_KEEP_S', 0.30))
        self.min_speech_duration = getattr(config, 'MIN_SPEECH_DURATION', 0.3)
        self.noise_floor = 0.0
        self.vad_tracker = AdaptiveVADTracker(
            base_threshold=self.silence_threshold,
            initial_noise_floor=self.noise_floor,
            loopback_mode=self.loopback_test,
        )
        self._motion_state_provider = None
        self._conversation_active_provider = None
        self.phrase_active = False
        self.on_idle_rms_sample = None
        self.on_capture_reset = None
        self._vad_hpf = BiquadHighPassFilter(
            cutoff_hz=float(getattr(config, "MOVING_VAD_HPF_HZ", 250.0)),
            sample_rate=self.target_sample_rate,
        )
        if SileroVadGate is not None and not self.loopback_test:
            self.silero_gate = SileroVadGate(
                mode=getattr(config, "SILERO_VAD_MODE", "0"),
                model_path=getattr(config, "SILERO_VAD_MODEL_PATH", ""),
                idle_threshold=float(getattr(config, "SILERO_VAD_IDLE_THRESHOLD", 0.50)),
                moving_threshold=float(getattr(config, "SILERO_VAD_MOVING_THRESHOLD", 0.38)),
                pre_stt_prob_threshold=float(getattr(config, "SILERO_VAD_PRE_STT_PROB", 0.45)),
                pre_stt_min_speech_s=float(getattr(config, "SILERO_VAD_PRE_STT_MIN_SPEECH_S", 0.25)),
            )
        else:
            self.silero_gate = None
        self.last_phrase_metrics = None
        
    def _find_input_device_index(self):
        """Find the PyAudio index for the configured ALSA/PipeWire AEC capture device."""
        barge_mode = str(getattr(config, 'BARGE_IN_MODE', 'off') or 'off').strip().lower()
        aec_in = str(getattr(config, 'AEC_INPUT_DEVICE', '') or '').strip()
        target_name = aec_in.lower() if (barge_mode in ('free_vad', 'keyword') and aec_in) else getattr(config, 'ALSA_INPUT_DEVICE', 'boosted_mic').lower()
        try:
            info = self.p.get_host_api_info_by_index(0)
            numdevices = info.get('deviceCount', 0)
            for i in range(numdevices):
                dev_info = self.p.get_device_info_by_host_api_device_index(0, i)
                if dev_info.get('maxInputChannels', 0) > 0:
                    name = dev_info.get('name', '').lower()
                    if target_name in name:
                        print(f"[Audio Hardware] Found matching ALSA input device '{dev_info.get('name')}' at index {i}")
                        return i
        except Exception as err:
            print(f"[Audio Hardware] Warning listing ALSA devices: {err}")

        return None

    def open_stream(self):
        """Open the exact 16 kHz mono capture format required by STT."""
        dev_idx = self._find_input_device_index()
        if dev_idx is None:
            print(
                f"[Audio Hardware] Error: ALSA device "
                f"'{getattr(config, 'ALSA_INPUT_DEVICE', 'boosted_mic')}' was not found."
            )
            return False
        
        # Do not silently fall back to 44.1/48 kHz. A fallback would make the WAV
        # header disagree with the actual PCM stream and degrade recognition.
        candidate_rates = [self.hw_sample_rate]
        candidate_channels = [self.hw_channels]

        last_error = None
        for rate in candidate_rates:
            for ch in candidate_channels:
                try:
                    kwargs = {
                        "format": pyaudio.paInt16,
                        "channels": ch,
                        "rate": rate,
                        "input": True,
                        "frames_per_buffer": self.chunk_size
                    }
                    if dev_idx is not None:
                        kwargs["input_device_index"] = dev_idx
                        
                    self.stream = self.p.open(**kwargs)
                    self.input_device_index = dev_idx
                    self.hw_sample_rate = rate
                    self.hw_channels = ch
                    print(f"[Audio Hardware] Successfully opened I2S Stream! (Device Index: {dev_idx}, Rate: {rate}Hz, Channels: {ch})")
                    
                    # Discard the initial I2S clock transient.
                    self._flush_pop_noise()
                    return True
                except Exception as error:
                    last_error = error

        print(f"[Audio Hardware] Error: Could not open the capture stream: {last_error}")
        return False

    def _flush_pop_noise(self):
        """Discard buffered capture data during initial clock stabilization."""
        if not self.stream or self.pop_trim_duration <= 0:
            return
        try:
            print(f"[Audio Hardware] Flushing {self.pop_trim_duration}s of initial I2S clock pop noise...")
            pop_bytes_to_read = int(self.hw_sample_rate * self.hw_channels * 2 * self.pop_trim_duration)
            bytes_read = 0
            start_flush = time.monotonic()
            while bytes_read < pop_bytes_to_read and (time.monotonic() - start_flush < 1.0):
                data = self.stream.read(self.chunk_size, exception_on_overflow=False)
                if data:
                    bytes_read += len(data)
            print("[Audio Hardware] Pop noise flushed successfully.")
        except Exception as err:
            print(f"[Audio Hardware] Warning flushing pop noise: {err}")

    # Sustained saturation guard.
    # ponytail: ceiling = rolling-window saturation detector; upgrade path =
    # validate raw I2S capture directly from ALSA before conversion if the
    # observed ~1.9% saturated window ever escapes this heuristic.
    # Evidence: /home/pi5/Audio_service/test_record.wav (10s bad capture) has
    # ~1.9% of int16 samples at |x|>=32000 overall. In 312 chunks of 512 samples,
    # 121 chunks exceed 1% saturation but the longest consecutive streak is only
    # 12, so a consecutive-streak guard misses it. A 32-chunk sliding window with
    # a >=16-chunk bad-count threshold catches the interleaved bad pattern while
    # short speech peaks that clip 1-3 chunks still pass. Not proven that the
    # physical cause of the corruption is I2S; guard reports Pcm quality only.
    SATURATION_SAMPLE_LEVEL = 32000
    SATURATION_FRACTION = 0.01
    SATURATION_WINDOW_CHUNKS = 32  # ~1.0s at 16 kHz / 512 samples
    SATURATION_WINDOW_BAD_THRESHOLD = 16

    def _saturated_fraction(self, pcm_bytes):
        """Fraction of int16 samples at or above the clip threshold."""
        if not pcm_bytes:
            return 0.0
        try:
            if hasattr(np, 'frombuffer') and not getattr(np, '_is_mock', False) and not str(type(np.frombuffer)).startswith("<class 'unittest.mock."):
                samples = np.frombuffer(pcm_bytes, dtype=np.int16)
                if samples.size == 0:
                    return 0.0
                level = self.SATURATION_SAMPLE_LEVEL
                clipped = np.count_nonzero((samples >= level) | (samples <= -level))
                return float(clipped) / float(samples.size)
            count = len(pcm_bytes) // 2
            if count == 0:
                return 0.0
            shorts = struct.unpack(f"<{count}h", pcm_bytes[:count * 2])
            level = self.SATURATION_SAMPLE_LEVEL
            clipped = sum(1 for s in shorts if s >= level or s <= -level)
            return float(clipped) / float(count)
        except Exception:
            return 0.0

    def process_input_pcm(self, raw_pcm_bytes):
        """
        Validate the ALSA-converted 16 kHz mono stream and apply software gain.

        The method name is retained for compatibility with the existing callers.
        No Python-side decimation is performed because ALSA performs proper
        sample-rate conversion before delivering this stream.
        """
        if not raw_pcm_bytes:
            return b""
            
        try:
            if hasattr(np, 'frombuffer') and not getattr(np, '_is_mock', False) and not str(type(np.frombuffer)).startswith("<class 'unittest.mock."):
                samples = np.frombuffer(raw_pcm_bytes, dtype=np.int16)

                if self.hw_channels != 1 or self.hw_sample_rate != self.target_sample_rate:
                    raise ValueError(
                        "Capture stream must be 16 kHz mono; check the boosted_mic ALSA configuration"
                    )

                audio_float = samples.astype(np.float32)
                gain = getattr(config, 'MIC_GAIN', 1.0)
                if gain != 1.0:
                    audio_float = audio_float * gain

                samples = np.clip(audio_float, -32768, 32767).astype(np.int16)
                return samples.tobytes()
            else:
                if self.hw_channels != 1 or self.hw_sample_rate != self.target_sample_rate:
                    raise ValueError(
                        "Capture stream must be 16 kHz mono; check the boosted_mic ALSA configuration"
                    )
                gain = getattr(config, 'MIC_GAIN', 1.0)
                if gain == 1.0:
                    return bytes(raw_pcm_bytes)
                count = len(raw_pcm_bytes) // 2
                shorts = struct.unpack(f"<{count}h", raw_pcm_bytes[:count * 2])
                clipped = [max(-32768, min(32767, int(s * gain))) for s in shorts]
                return struct.pack(f"<{count}h", *clipped)
        except Exception as e:
            print(f"[Audio Hardware] Input processing error: {e}")
            return b""

    def get_rms(self, pcm_16k_mono_data):
        """Return DC-independent RMS for one 16-bit mono PCM chunk."""
        try:
            if not isinstance(pcm_16k_mono_data, (bytes, bytearray, memoryview)):
                return 0
            count = len(pcm_16k_mono_data) // 2
            if count == 0:
                return 0
            if hasattr(np, 'frombuffer') and not getattr(np, '_is_mock', False) and not str(type(np.frombuffer)).startswith("<class 'unittest.mock."):
                shorts = np.frombuffer(pcm_16k_mono_data, dtype=np.int16).astype(np.float32)
                # Remove the mean for level measurement only; do not alter PCM output.
                shorts = shorts - np.mean(shorts)
                sum_squares = np.sum(shorts ** 2)
                rms = math.sqrt(sum_squares / count) if count > 0 else 0
                return rms
            else:
                shorts = struct.unpack(f"<{count}h", pcm_16k_mono_data[:count * 2])
                mean = sum(shorts) / count
                sum_sq = sum((x - mean) ** 2 for x in shorts)
                return math.sqrt(sum_sq / count) if count > 0 else 0
        except Exception:
            return 0

    def rms_to_db(self, rms):
        """Convert 16-bit PCM RMS to dBFS."""
        if rms <= 0:
            return -96.0
        try:
            dbfs = 20 * math.log10(rms / 32768.0)
            return round(dbfs, 1)
        except (ValueError, OverflowError):
            return -96.0

    def calibrate_noise(self, reject_contaminated=False):
        """Measure ambient noise and set the VAD threshold.

        When ``reject_contaminated`` is True (post quality-fault recalibration),
        calibration frames are screened for saturation. If the fault persists
        through the calibration window, the previous clean noise floor and
        threshold are preserved instead of being poisoned by corrupt frames.
        Normal initial calibration is unchanged.
        """
        if self.stream is None:
            return

        # Settle/drain initial I2S clock transient
        time.sleep(0.05)
        settle_chunks = getattr(config, 'VAD_CALIBRATION_SETTLE_CHUNKS', 15)
        for _ in range(settle_chunks):
            try:
                self.stream.read(self.chunk_size, exception_on_overflow=False)
            except Exception:
                pass

        calib_chunks = getattr(config, 'VAD_CALIBRATION_CHUNKS', 30)
        rms_list = []
        clean_pcm = bytearray()
        contaminated_chunks = 0
        # Retain (proc_data, rms) pairs already read so the profile seed can
        # later select only nonsaturated chunks near the robust floor without
        # any extra stream reads.
        calib_pairs = []
        for _ in range(calib_chunks):
            try:
                data = self.stream.read(self.chunk_size, exception_on_overflow=False)
                proc_data = self.process_input_pcm(data)
                chunk_rms = self.get_rms(proc_data)
                if reject_contaminated and self._saturated_fraction(proc_data) >= self.SATURATION_FRACTION:
                    contaminated_chunks += 1
                else:
                    clean_pcm.extend(proc_data)
                calib_pairs.append((proc_data, chunk_rms))
                rms_list.append(chunk_rms)
            except Exception:
                pass

        if reject_contaminated and contaminated_chunks > 0:
            # Fault persisted through calibration: do not accept corrupt
            # frames as the noise baseline. Restore the last known-clean
            # baseline captured before saturation could poison the tracker,
            # so a later clean window can recalibrate without an elevated
            # threshold swallowing valid speech.
            if hasattr(self, 'vad_tracker') and self.vad_tracker:
                self.vad_tracker.restore_clean_baseline()
                self.noise_floor = self.vad_tracker.noise_floor
                self.silence_threshold = self.vad_tracker.threshold
            else:
                self.noise_floor = compute_robust_noise_floor(rms_list)
                self.silence_threshold = compute_vad_threshold(self.noise_floor)
            print(
                "[Audio Hardware] Rejected contaminated calibration after "
                f"quality fault: {contaminated_chunks}/{calib_chunks} chunks "
                "saturated; preserving previous clean noise floor "
                f"({int(self.noise_floor)} RMS) and threshold "
                f"({int(self.silence_threshold)} RMS)."
            )
            return

        base_thresh = (
            getattr(self.vad_tracker, 'base_threshold', getattr(config, 'SILENCE_THRESHOLD', 180))
            if hasattr(self, 'vad_tracker') and self.vad_tracker
            else getattr(config, 'SILENCE_THRESHOLD', 180)
        )
        if hasattr(self, 'vad_tracker') and self.vad_tracker:
            self.noise_floor, self.silence_threshold = self.vad_tracker.calibrate(rms_list)
            self.vad_tracker.mark_clean_baseline()
        else:
            self.noise_floor = compute_robust_noise_floor(rms_list)
            self.silence_threshold = compute_vad_threshold(self.noise_floor)

        thresh_float = self.silence_threshold / 32768.0
        thresh_db = self.rms_to_db(self.silence_threshold)
        noise_float = self.noise_floor / 32768.0
        noise_db = self.rms_to_db(self.noise_floor)
        thresh_desc = (
            f"base production threshold: {int(base_thresh)} RMS"
            if self.silence_threshold <= base_thresh
            else f"adaptive threshold calculated from ambient noise floor: {int(self.silence_threshold)} RMS"
        )
        print(
            f"[Audio Hardware] Calibrated Noise Floor: Ambient Noise = {int(self.noise_floor)} RMS "
            f"({noise_float:.3f} float, {noise_db} dBFS) | VAD Threshold = {int(self.silence_threshold)} RMS "
            f"({thresh_float:.3f} float, {thresh_db} dBFS) [{thresh_desc}]"
        )

        # Seed the private dynamic noise profile from the clean calibration
        # window. Gated on enable_noise_reduction so local tests never invoke
        # SoX or mutate the stream. Reuses the PCM already read during
        # calibration; no extra stream reads are performed.
        if self.enable_noise_reduction:
            try:
                self._seed_noise_profile_from_calibration(calib_pairs)
            except Exception as prof_err:
                print(f"[Audio Hardware] Noise profile seed skipped: {prof_err}")

    def _validate_wav_bytes(self, wav_bytes, expected_rate, expected_channels):
        """Validate a WAV payload is 16 kHz mono PCM16 with nonempty frames.

        Returns (ok, duration_seconds). Never raises.
        """
        if not wav_bytes:
            return False, 0.0
        try:
            with wave.open(io.BytesIO(wav_bytes), 'rb') as wf:
                if wf.getnchannels() != expected_channels:
                    return False, 0.0
                if wf.getsampwidth() != 2:
                    return False, 0.0
                if wf.getframerate() != expected_rate:
                    return False, 0.0
                n_frames = wf.getnframes()
                if n_frames <= 0:
                    return False, 0.0
                # Read every claimed frame so a truncated physical PCM payload
                # (header says N frames but fewer bytes exist) is rejected
                # instead of being trusted from the header alone.
                expected_bytes = n_frames * wf.getnchannels() * wf.getsampwidth()
                data = wf.readframes(n_frames)
                if len(data) != expected_bytes:
                    return False, 0.0
                duration = n_frames / float(wf.getframerate())
                return True, duration
        except Exception:
            return False, 0.0

    def apply_sox_noise_reduction(self, wav_bytes):
        """Apply SoX noise reduction using the per-recorder dynamic profile.

        Uses a unique TemporaryDirectory per invocation for input/output WAV
        files (never stdout, since SoX cannot seek a piped WAV header).
        Falls back to the original WAV on any error, timeout, segfault, or
        invalid output. Never returns an empty or corrupt payload.
        """
        if not self.enable_noise_reduction:
            return wav_bytes
        if not self._noise_profile_ready or not self._noise_profile_path:
            return wav_bytes
        if not os.path.exists(self._noise_profile_path):
            return wav_bytes

        # Validate the input before handing it to SoX.
        in_ok, in_duration = self._validate_wav_bytes(
            wav_bytes, self.target_sample_rate, self.target_channels
        )
        if not in_ok:
            return wav_bytes

        try:
            with tempfile.TemporaryDirectory(prefix="audio_denoise_") as tmpdir:
                temp_in = os.path.join(tmpdir, "raw_mic_input.wav")
                temp_out = os.path.join(tmpdir, "denoised_mic_input.wav")
                with open(temp_in, "wb") as f:
                    f.write(wav_bytes)

                sox_cmd = [
                    "sox", temp_in, temp_out,
                    "noisered", self._noise_profile_path,
                    str(self.sox_noise_factor),
                ]
                try:
                    res = subprocess.run(
                        sox_cmd,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        timeout=5.0,
                    )
                except subprocess.TimeoutExpired:
                    print("[Audio Hardware] SoX noisered timed out; using raw WAV")
                    return wav_bytes
                except Exception as sox_err:
                    print(f"[Audio Hardware] SoX noisered failed: {sox_err}")
                    return wav_bytes

                if res.returncode != 0:
                    stderr = res.stderr.decode(errors='replace').strip()
                    print(
                        "[Audio Hardware] SoX noisered nonzero exit "
                        f"({res.returncode}); using raw WAV: {stderr}"
                    )
                    return wav_bytes
                if not os.path.exists(temp_out):
                    print("[Audio Hardware] SoX noisered produced no output; using raw WAV")
                    return wav_bytes
                with open(temp_out, "rb") as f:
                    denoised_bytes = f.read()

                out_ok, out_duration = self._validate_wav_bytes(
                    denoised_bytes, self.target_sample_rate, self.target_channels
                )
                if not out_ok:
                    print("[Audio Hardware] SoX noisered output invalid; using raw WAV")
                    return wav_bytes
                if abs(out_duration - in_duration) > 0.1:
                    print(
                        "[Audio Hardware] SoX noisered duration mismatch "
                        f"({in_duration:.3f}s -> {out_duration:.3f}s); using raw WAV"
                    )
                    return wav_bytes
                return denoised_bytes
        except Exception as e:
            print(f"[Audio Hardware] Noise reduction error: {e}")
            return wav_bytes

    def _ensure_noise_profile_dir(self):
        """Create the per-recorder TemporaryDirectory for the SoX profile."""
        if self._noise_profile_dir is None:
            self._noise_profile_dir = tempfile.TemporaryDirectory(
                prefix="audio_noise_prof_"
            )
            self._noise_profile_path = os.path.join(
                self._noise_profile_dir.name, "noise.prof"
            )
        return self._noise_profile_path

    def _seed_noise_profile_from_calibration(self, calib_pairs):
        """Package clean calibration PCM into a private SoX noise profile.

        ``calib_pairs`` is a list of (proc_data, rms) tuples already captured
        by calibrate_noise from the accepted clean window. No extra stream
        reads are performed here. After the robust floor is known, only
        nonsaturated chunks whose rms is near that floor are selected, so
        speech-like or clipped frames are not learned into the profile. If
        fewer than ~0.5 second of clean PCM remains after selection, the
        profile is skipped rather than learning speech-like frames.
        fewer than ~0.5 s of clean PCM remain, the profile is skipped rather
        than learning speech. The profile is written atomically; on any
        failure the previous valid profile (or None) is preserved.
        """
        if not calib_pairs:
            return
        floor = self.noise_floor
        # Accept chunks close to the calibrated floor; reject anything that
        # looks like speech or is well above the ambient baseline.
        rms_limit = max(1.5 * floor, floor + 80.0)
        clean_pcm = bytearray()
        for proc_data, chunk_rms in calib_pairs:
            if self._saturated_fraction(proc_data) >= self.SATURATION_FRACTION:
                continue
            if chunk_rms > rms_limit:
                continue
            clean_pcm.extend(proc_data)
        target = self._noise_profile_sample_target
        # Require at least ~0.5 s of clean PCM before learning a profile.
        min_bytes = max(1, target // 2)
        if len(clean_pcm) < min_bytes:
            return
        pcm = bytes(clean_pcm[:target])
        self._write_noise_profile(pcm)

    def _write_noise_profile(self, pcm_bytes):
        """Run SoX noiseprof on PCM16 16 kHz mono and atomically install it."""
        if not pcm_bytes:
            return False
        prof_path = self._ensure_noise_profile_dir()
        tmp_wav = os.path.join(self._noise_profile_dir.name, "noise_sample.wav")
        tmp_prof = prof_path + ".tmp"
        try:
            with wave.open(tmp_wav, 'wb') as wf:
                wf.setnchannels(self.target_channels)
                wf.setsampwidth(getattr(config, 'FORMAT_SAMPLE_WIDTH', 2))
                wf.setframerate(self.target_sample_rate)
                wf.writeframes(pcm_bytes)
            with open(tmp_wav, 'rb') as wav_fp:
                result = subprocess.run(
                    ["sox", "-", "-n", "noiseprof", tmp_prof],
                    input=wav_fp.read(),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=self._noise_profile_sox_timeout,
                )
            if result.returncode != 0:
                print(
                    "[Audio Hardware] sox noiseprof failed: "
                    f"{result.stderr.decode(errors='replace').strip()}"
                )
                return False
            if not os.path.exists(tmp_prof) or os.path.getsize(tmp_prof) == 0:
                print("[Audio Hardware] sox noiseprof produced empty profile")
                return False
            os.replace(tmp_prof, prof_path)
            self._noise_profile_ready = True
            self._noise_profile_last_refresh = time.monotonic()
            return True
        except Exception as err:
            print(f"[Audio Hardware] Noise profile refresh failed: {err}")
            return False
        finally:
            for path in (tmp_wav, tmp_prof):
                try:
                    if os.path.exists(path):
                        os.remove(path)
                except Exception:
                    pass

    def _maybe_refresh_noise_profile(self, proc_data, rms, is_bad_chunk):
        """Buffer trusted idle ambient PCM for a later profile refresh.

        Called only from the idle (non-speaking) branch of record_phrase. It
        never performs extra mic reads, never calls SoX, and never blocks
        capture while record_phrase waits for speech. Only the most recent
        ~1 second of trusted idle PCM is retained; the actual SoX noiseprof
        run is deferred to _commit_pending_noise_profile, which is invoked
        before filtering a completed phrase.

        A chunk is only buffered when there is no pending VAD speech
        candidate, the chunk is not clipped/corrupt, and its RMS is near the
        current noise floor. Any bad or speech-like candidate clears the
        pending buffer so speech cannot be learned into the profile.
        """
        if not self.enable_noise_reduction:
            return
        if is_bad_chunk:
            # Clipped/corrupt frame: drop any pending idle PCM so it cannot
            # be committed into the profile later.
            self._noise_profile_pending = bytearray()
            return
        # Do not learn while a VAD speech candidate is pending. The tracker
        # stores candidate_chunks/consecutive_speech_chunks; a non-empty
        # candidate window means the current chunk may already be speech.
        tracker = getattr(self, 'vad_tracker', None)
        if tracker is not None:
            if getattr(tracker, 'candidate_chunks', None):
                self._noise_profile_pending = bytearray()
                return
            if getattr(tracker, 'consecutive_speech_chunks', 0):
                self._noise_profile_pending = bytearray()
                return
        # record_phrase calls this BEFORE feed_idle_chunk, so the tracker
        # threshold still reflects the pre-feed state. Reject the current
        # chunk if its RMS already exceeds that threshold: it may be the
        # first speech chunk and must never enter the noise profile.
        pre_feed_threshold = getattr(tracker, 'threshold', None) if tracker is not None else None
        if pre_feed_threshold is not None and rms > pre_feed_threshold:
            self._noise_profile_pending = bytearray()
            return
        # Require the chunk to be near the current noise floor, not merely
        # below the (higher) VAD threshold, so speech is never learned.
        floor = getattr(self, 'noise_floor', 0.0) or 0.0
        rms_limit = max(1.5 * floor, floor + 80.0)
        if rms > rms_limit:
            self._noise_profile_pending = bytearray()
            return
        self._noise_profile_pending.extend(proc_data)
        target = self._noise_profile_sample_target
        if len(self._noise_profile_pending) > target:
            del self._noise_profile_pending[: len(self._noise_profile_pending) - target]

    def _commit_pending_noise_profile(self):
        """Commit buffered idle PCM into the SoX profile if due.

        Runs SoX noiseprof only when a full ~1 second idle window is buffered
        and the minimum refresh interval has elapsed. Called before filtering
        a completed phrase, never while record_phrase is waiting for speech.
        """
        if not self.enable_noise_reduction:
            return
        target = self._noise_profile_sample_target
        if len(self._noise_profile_pending) < target:
            return
        now = time.monotonic()
        if now - self._noise_profile_last_refresh < self._noise_profile_min_interval:
            return
        pcm = bytes(self._noise_profile_pending)
        self._noise_profile_pending = bytearray()
        self._write_noise_profile(pcm)

    def read_chunk(self) -> bytes:
        """Read one raw PCM chunk from the open PyAudio capture stream (for full-duplex barge-in)."""
        if self.stream is None:
            if not self.open_stream():
                return b""
        if self.stream is None:
            return b""
        try:
            data = self.stream.read(self.chunk_size, exception_on_overflow=False)
            return bytes(data) if data else b""
        except Exception:
            return b""

    def compute_rms(self, pcm_bytes: bytes) -> float:
        """Compute S16_LE PCM root-mean-square amplitude."""
        if not pcm_bytes or len(pcm_bytes) < 2:
            return 0.0
        samples = np.frombuffer(pcm_bytes[: (len(pcm_bytes) // 2) * 2], dtype=np.int16).astype(np.float32)
        if samples.size == 0:
            return 0.0
        return float(np.sqrt(np.mean(samples * samples)))

    def capture_utterance_tail(self, stop_checker=None) -> bytes:
        """Continue capturing post-barge-in speech on the same mic stream until VAD silence.

        Ensures pre-roll + confirm + utterance tail are packaged into ONE complete WAV.
        """
        if self.stream is None:
            return b""
        chunk_dur = float(self.chunk_size) / float(self.target_sample_rate or 16000)
        max_silence_chunks = max(1, int(round(float(self.silence_duration) / chunk_dur)))
        max_total_chunks = max(
            max_silence_chunks + 1,
            int(round(float(getattr(config, "MAX_SPEECH_DURATION", 30.0)) / chunk_dur)),
        )
        tail_chunks: list[bytes] = []
        silence_streak = 0
        for _ in range(max_total_chunks):
            if callable(stop_checker) and not stop_checker():
                break
            chunk = self.read_chunk()
            if not chunk:
                break
            tail_chunks.append(chunk)
            if self.compute_rms(chunk) >= float(self.silence_threshold):
                silence_streak = 0
            else:
                silence_streak += 1
                if silence_streak >= max_silence_chunks:
                    break
        return b"".join(tail_chunks)

    def record_phrase(self, stop_checker=None, on_vad_change=None):
        """
        Wait for speech, collect PCM chunks, and return a 16 kHz mono WAV.
        """
        self.phrase_active = False
        try:
            return self._record_phrase_impl(
                stop_checker=stop_checker,
                on_vad_change=on_vad_change,
            )
        finally:
            self.phrase_active = False

    def _record_phrase_impl(self, stop_checker=None, on_vad_change=None):
        if self.stream is None:
            if not self.open_stream():
                time.sleep(1.5)
                return None
            # open_stream() already flushed pop noise; recalibrate the noise
            # floor so VAD thresholds match the freshly opened stream.
            self.calibrate_noise()

        frames_16k = []
        consecutive_read_errors = 0
        max_consecutive_read_errors = 5
        pre_roll_duration = getattr(config, 'PRE_ROLL_DURATION', 0.3)
        pre_roll_chunks = max(
            1,
            int(pre_roll_duration * self.target_sample_rate / self.chunk_size),
        )
        pre_roll = deque(maxlen=pre_roll_chunks)
        silero_preroll = deque(maxlen=pre_roll_chunks)
        silero_pending_chunks = 0
        silero_max_pending_chunks = 5  # ~320ms confirmation window before resetting debounce
        is_speaking = False
        silence_start_time = None
        speech_start_time = None
        active_speech_chunks = 0
        resume_speech_chunks = 0
        last_speech_frame_idx = -1
        chunk_duration = self.chunk_size / float(self.target_sample_rate)
        max_duration = getattr(config, 'MAX_SPEECH_DURATION', 15.0)
        adaptive_motion_on = (
            bool(getattr(config, 'ADAPTIVE_MOTION_VAD', False))
            and not getattr(self, 'loopback_test', False)
        )
        escape_window_chunks = max(
            4, int(getattr(config, 'VAD_STATIONARY_WINDOW_CHUNKS', 25))
        )
        escape_min_s = float(getattr(config, 'VAD_STATIONARY_ESCAPE_S', 2.5))
        recent_speaking_rms = deque(maxlen=escape_window_chunks)
        speech_chunk_indices = []
        has_dynamic_speech = False
        silero_phrase_speech_s = 0.0
        silero_phrase_probs = []
        prev_motion_state = "idle"
        if hasattr(self, 'vad_tracker') and self.vad_tracker:
            self.vad_tracker.reset_debounce()
            prev_motion_state = getattr(self.vad_tracker, 'motion_state', 'idle')

        window_size = self.SATURATION_WINDOW_CHUNKS
        bad_threshold = self.SATURATION_WINDOW_BAD_THRESHOLD
        sat_fraction = self.SATURATION_FRACTION
        sat_level = self.SATURATION_SAMPLE_LEVEL
        # Bounded rolling window of per-chunk saturation flags. deques is
        # already imported at module top for pre_roll.
        sat_flags = deque(maxlen=window_size)
        sat_bad_count = 0

        while True:
            self.phrase_active = bool(is_speaking)
            if stop_checker and not stop_checker():
                break

            try:
                raw_data = self.stream.read(self.chunk_size, exception_on_overflow=False)
                proc_data = self.process_input_pcm(raw_data)
                consecutive_read_errors = 0
            except Exception as read_err:
                consecutive_read_errors += 1
                print(
                    f"[Audio Hardware] Micro read error "
                    f"({consecutive_read_errors}/{max_consecutive_read_errors}): {read_err}"
                )
                if consecutive_read_errors >= max_consecutive_read_errors:
                    print(
                        "[Audio Hardware] Too many consecutive read errors; "
                        "dropping partial phrase and closing faulty stream."
                    )
                    faulty_stream = self.stream
                    self.stream = None
                    if faulty_stream is not None:
                        try:
                            faulty_stream.stop_stream()
                        except Exception:
                            pass
                        try:
                            faulty_stream.close()
                        except Exception:
                            pass
                    return None
                time.sleep(0.05)
                continue

            is_bad_chunk = self._saturated_fraction(proc_data) >= sat_fraction
            if len(sat_flags) == window_size:
                sat_bad_count -= 1 if sat_flags[0] else 0
            sat_flags.append(is_bad_chunk)
            if is_bad_chunk:
                sat_bad_count += 1

            if len(sat_flags) == window_size and sat_bad_count >= bad_threshold:
                # Aggregate raw/post-gain RMS and clipping statistics for
                # diagnosis. No PCM is stored.
                try:
                    raw_rms = self.get_rms(raw_data)
                    proc_rms = self.get_rms(proc_data)
                    raw_clip = self._saturated_fraction(raw_data)
                    proc_clip = self._saturated_fraction(proc_data)
                    print(
                        "[Audio Hardware] Quality fault stats: "
                        f"raw_rms={int(raw_rms)} ({self.rms_to_db(raw_rms)} dBFS) "
                        f"raw_clip={raw_clip * 100.0:.2f}% "
                        f"proc_rms={int(proc_rms)} ({self.rms_to_db(proc_rms)} dBFS) "
                        f"proc_clip={proc_clip * 100.0:.2f}%"
                    )
                except Exception as stat_err:
                    print(f"[Audio Hardware] Quality fault stats unavailable: {stat_err}")
                print(
                    "[Audio Hardware] Audio quality fault: window of "
                    f"{window_size} chunks has {sat_bad_count} chunks with "
                    f">= {sat_fraction * 100.0:.1f}% samples at |x| >= "
                    f"{sat_level}; dropping in-progress phrase and "
                    "resetting capture."
                )
                if hasattr(self, 'vad_tracker') and self.vad_tracker:
                    self.vad_tracker.reset_debounce()
                self.reset_capture_buffer()
                # Reset only clears debounce; bad frames already poisoned
                # AdaptiveVADTracker.noise_floor. Re-seed noise floor from
                # clean post-reset frames so next clean speech can trigger.
                # If the fault persists through calibration, reject the
                # contaminated frames and keep the last clean baseline.
                try:
                    self.calibrate_noise(reject_contaminated=True)
                    if hasattr(self, 'vad_tracker') and self.vad_tracker:
                        self.noise_floor = self.vad_tracker.noise_floor
                        self.silence_threshold = self.vad_tracker.threshold
                except Exception as cal_err:
                    print(f"[Audio Hardware] VAD recalibration after quality fault failed: {cal_err}")
                return None

            rms = self.get_rms(proc_data)
            vad_rms = rms
            is_moving_vad = False
            silero_gate = getattr(self, "silero_gate", None)
            silero_res = (
                silero_gate.process_pcm16_chunk(proc_data)
                if (silero_gate is not None and getattr(silero_gate, "active", False))
                else {"active": False, "probs": [], "max_recent": 1.0, "speech_s": 0.0}
            )
            if adaptive_motion_on and hasattr(self, 'vad_tracker') and self.vad_tracker:
                _mprov = getattr(self, '_motion_state_provider', None)
                if callable(_mprov):
                    try:
                        self.vad_tracker.set_motion_state(bool(_mprov()), now=time.monotonic())
                    except Exception:
                        pass
                cur_mstate = getattr(self.vad_tracker, 'motion_state', 'idle')
                if cur_mstate != prev_motion_state:
                    prev_motion_state = cur_mstate
                    if hasattr(self, '_vad_hpf') and self._vad_hpf is not None:
                        self._vad_hpf.reset()
                    self.noise_floor = self.vad_tracker.noise_floor
                    self.silence_threshold = self.vad_tracker.threshold
                is_moving_vad = (cur_mstate == 'moving')
                if is_moving_vad and hasattr(self, '_vad_hpf') and self._vad_hpf is not None:
                    vad_rms = self._vad_hpf.process_pcm16_rms(proc_data)
            db = self.rms_to_db(vad_rms)
            _lvl_cb = getattr(self, "on_level_sample", None)
            if callable(_lvl_cb):
                try:
                    _lvl_cb(rms, getattr(self, "noise_floor", 0.0), is_speaking)
                except Exception:
                    pass

            if not is_speaking:
                _idle_cb = getattr(self, "on_idle_rms_sample", None)
                if callable(_idle_cb):
                    try:
                        _idle_cb(rms, is_bad_chunk)
                    except Exception:
                        pass
                pre_roll.append(proc_data)
                if silero_res.get("active"):
                    silero_preroll.append((float(silero_res.get("speech_s", 0.0)), list(silero_res.get("probs", []))))
                if self.enable_noise_reduction:
                    try:
                        self._maybe_refresh_noise_profile(proc_data, rms, is_bad_chunk)
                    except Exception as prof_err:
                        print(f"[Audio Hardware] Noise profile idle refresh skipped: {prof_err}")
                triggered = False
                if silero_pending_chunks > 0:
                    if vad_rms > self.silence_threshold:
                        if silero_gate is None or not getattr(silero_gate, "active", False):
                            admitted = True
                        else:
                            admitted, max_prob, silero_tag = silero_gate.admit_speech(moving=is_moving_vad)
                        if admitted:
                            triggered = True
                            silero_pending_chunks = 0
                        else:
                            silero_pending_chunks += 1
                            if silero_pending_chunks > silero_max_pending_chunks:
                                silero_pending_chunks = 0
                                if hasattr(self, 'vad_tracker') and self.vad_tracker:
                                    self.vad_tracker.reset_debounce()
                    else:
                        silero_pending_chunks = 0
                        if hasattr(self, 'vad_tracker') and self.vad_tracker:
                            self.vad_tracker.reset_debounce()
                else:
                    if hasattr(self, 'vad_tracker') and self.vad_tracker:
                        triggered = self.vad_tracker.feed_idle_chunk(vad_rms)
                        self.noise_floor = self.vad_tracker.noise_floor
                        self.silence_threshold = self.vad_tracker.threshold
                        # Only snapshot the clean baseline once the FULL rolling
                        # window is free of saturated chunks. A single clean chunk
                        # between saturated ones can still carry a poisoned noise
                        # floor from feed_idle_chunk on the preceding bad chunk, so
                        # snapshotting per-chunk would persist that contamination.
                        if not is_bad_chunk and sat_bad_count == 0 and len(sat_flags) == window_size:
                            self.vad_tracker.mark_clean_baseline()
                    else:
                        triggered = (vad_rms > self.silence_threshold)

                    if triggered and silero_gate is not None and getattr(silero_gate, "active", False):
                        admitted, max_prob, silero_tag = silero_gate.admit_speech(moving=is_moving_vad)
                        if silero_tag == "shadow_would_block":
                            print(
                                f"[Audio Hardware] [SILERO SHADOW] Would block admission "
                                f"(max_prob={max_prob:.2f}, moving={is_moving_vad})."
                            )
                        elif not admitted:
                            # Hold confirmation window (~320ms) instead of resetting debounce immediately
                            triggered = False
                            silero_pending_chunks = 1

                if triggered:
                    is_speaking = True
                    self.phrase_active = True
                    silero_pending_chunks = 0
                    recent_speaking_rms.clear()
                    speech_chunk_indices.clear()
                    has_dynamic_speech = False
                    silero_phrase_speech_s = sum(item[0] for item in silero_preroll)
                    silero_phrase_probs = [p for item in silero_preroll for p in item[1]]
                    silero_preroll.clear()
                    if callable(on_vad_change):
                        try:
                            on_vad_change(True)
                        except Exception:
                            pass
                    debounce_chunks = (
                        len(self.vad_tracker.candidate_chunks)
                        if hasattr(self, 'vad_tracker') and self.vad_tracker and self.vad_tracker.candidate_chunks
                        else 1
                    )
                    speech_start_time = time.monotonic() - (debounce_chunks * chunk_duration)
                    active_speech_chunks = debounce_chunks
                    if hasattr(self, 'vad_tracker') and self.vad_tracker:
                        self.vad_tracker.reset_debounce()
                    peak_phrase_rms = float(rms)
                    frames_16k.extend(pre_roll)
                    pre_roll.clear()
                    last_speech_frame_idx = len(frames_16k) - 1
                    float_rms = rms / 32768.0
                    prefix = "[LOOPBACK TEST] " if getattr(self, 'loopback_test', False) else ""
                    print(
                        f"[Audio Hardware] {prefix}Voice detected! Level = {int(rms)} RMS "
                        f"({float_rms:.3f} float, {db} dBFS) > Threshold {int(self.silence_threshold)} RMS. "
                        f"Noise floor = {int(self.noise_floor)} RMS. Recording..."
                    )
            else:
                frames_16k.append(proc_data)
                if silero_res.get("active"):
                    silero_phrase_speech_s += float(silero_res.get("speech_s", 0.0))
                    silero_phrase_probs.extend(silero_res.get("probs", []))
                peak_phrase_rms = max(peak_phrase_rms if 'peak_phrase_rms' in locals() else float(vad_rms), float(vad_rms))
                conv_provider = getattr(self, "_conversation_active_provider", None)
                conv_state = None
                if callable(conv_provider):
                    try:
                        conv_state = conv_provider()
                    except Exception:
                        conv_state = None
                if conv_state is False and not getattr(self, 'loopback_test', False):
                    base_silence_duration = min(
                        self.silence_duration,
                        max(0.8, float(getattr(self, 'idle_silence_duration', getattr(config, 'IDLE_SILENCE_DURATION', 1.0)))),
                    )
                else:
                    base_silence_duration = self.silence_duration
                eff_silence_duration = (
                    min(base_silence_duration, float(getattr(config, 'MOVING_SILENCE_DURATION', 1.0)))
                    if (adaptive_motion_on and is_moving_vad)
                    else base_silence_duration
                )
                if adaptive_motion_on and is_moving_vad:
                    recent_speaking_rms.append(float(vad_rms))
                    if len(recent_speaking_rms) >= 4:
                        tail4 = list(recent_speaking_rms)[-4:]
                        margin_val = float(
                            getattr(self.vad_tracker, 'margin', getattr(config, 'VAD_NOISE_MARGIN', 40))
                            if hasattr(self, 'vad_tracker') and self.vad_tracker
                            else getattr(config, 'VAD_NOISE_MARGIN', 40)
                        )
                        if is_speech_candidate_rms(tail4) and (max(tail4) - self.noise_floor) >= margin_val:
                            has_dynamic_speech = True
                            speech_chunk_indices.append(len(frames_16k) - 1)
                    if (
                        speech_start_time is not None
                        and (time.monotonic() - speech_start_time) >= escape_min_s
                        and len(recent_speaking_rms) >= escape_window_chunks
                        and not is_speech_candidate_rms(recent_speaking_rms)
                    ):
                        if hasattr(self, 'vad_tracker') and self.vad_tracker:
                            self.vad_tracker.adapt_to_stationary_noise(recent_speaking_rms)
                            self.noise_floor = self.vad_tracker.noise_floor
                            self.silence_threshold = self.vad_tracker.threshold
                        active_speech_duration = active_speech_chunks * chunk_duration
                        if has_dynamic_speech and speech_chunk_indices and active_speech_duration >= self.min_speech_duration:
                            if silero_gate is not None and getattr(silero_gate, "active", False):
                                ok_sil, _ = silero_gate.check_pre_stt_gate(
                                    speech_s=silero_phrase_speech_s,
                                    probs=silero_phrase_probs,
                                )
                                if not ok_sil:
                                    is_speaking = False
                                    frames_16k = []
                                    silence_start_time = None
                                    speech_start_time = None
                                    active_speech_chunks = 0
                                    recent_speaking_rms.clear()
                                    speech_chunk_indices.clear()
                                    has_dynamic_speech = False
                                    silero_phrase_speech_s = 0.0
                                    silero_phrase_probs = []
                                    if callable(on_vad_change):
                                        try:
                                            on_vad_change(False)
                                        except Exception:
                                            pass
                                    continue
                            pad_chunks = max(1, int(0.3 / max(chunk_duration, 1e-3)))
                            lo = max(0, speech_chunk_indices[0] - pad_chunks)
                            hi = min(len(frames_16k), speech_chunk_indices[-1] + pad_chunks + 1)
                            sliced = frames_16k[lo:hi]
                            print(
                                f"[Audio Hardware] Stationary noise escape with speech preserved "
                                f"({len(sliced)}/{len(frames_16k)} frames, new_floor={int(self.noise_floor)}). Packaging WAV..."
                            )
                            self.last_phrase_metrics = {
                                "duration": len(sliced) * chunk_duration,
                                "active_speech_duration": active_speech_duration,
                                "frames": len(sliced),
                                "peak_rms": peak_phrase_rms,
                                "noise_floor": self.noise_floor,
                                "threshold": self.silence_threshold,
                                "loopback_mode": getattr(self, 'loopback_test', False),
                                "stationary_escape_preserved": True,
                            }
                            raw_wav = self._package_wav(sliced)
                            return self.apply_sox_noise_reduction(raw_wav)
                        print(
                            f"[Audio Hardware] Stationary noise escape (flat motor/wheel noise, "
                            f"new_floor={int(self.noise_floor)}, new_thresh={int(self.silence_threshold)}). Resetting capture."
                        )
                        is_speaking = False
                        frames_16k = []
                        silence_start_time = None
                        speech_start_time = None
                        active_speech_chunks = 0
                        recent_speaking_rms.clear()
                        speech_chunk_indices.clear()
                        has_dynamic_speech = False
                        if callable(on_vad_change):
                            try:
                                on_vad_change(False)
                            except Exception:
                                pass
                        continue

                eff_max_duration = (
                    min(
                        max_duration,
                        float(
                            getattr(config, 'MOVING_MAX_RECORD_SPEECH_S', 10.0)
                            if has_dynamic_speech
                            else getattr(config, 'MOVING_MAX_RECORD_UNCONFIRMED_S', 6.0)
                        ),
                    )
                    if (adaptive_motion_on and is_moving_vad)
                    else max_duration
                )
                chunk_is_speech = vad_rms > self.silence_threshold
                if chunk_is_speech and silero_res.get("active"):
                    _s_probs = silero_res.get("probs") or []
                    if _s_probs:
                        _cont_prob = float(getattr(config, "SILERO_VAD_CONTINUE_PROB", 0.30))
                        if max(_s_probs) < _cont_prob:
                            chunk_is_speech = False

                if chunk_is_speech:
                    active_speech_chunks += 1
                    last_speech_frame_idx = len(frames_16k) - 1
                    if silence_start_time is not None:
                        # Require 2 consecutive speech chunks (~64ms) to break an active
                        # trailing silence timer so isolated ambient bumps cannot keep
                        # the phrase open indefinitely in noisy rooms.
                        resume_speech_chunks += 1
                        if resume_speech_chunks >= 2:
                            silence_start_time = None
                            resume_speech_chunks = 0
                    else:
                        resume_speech_chunks = 0
                    if speech_start_time and (time.monotonic() - speech_start_time > eff_max_duration):
                        if silero_gate is not None and getattr(silero_gate, "active", False):
                            ok_sil, _ = silero_gate.check_pre_stt_gate(
                                speech_s=silero_phrase_speech_s,
                                probs=silero_phrase_probs,
                            )
                            if not ok_sil:
                                is_speaking = False
                                frames_16k = []
                                silence_start_time = None
                                speech_start_time = None
                                active_speech_chunks = 0
                                recent_speaking_rms.clear()
                                speech_chunk_indices.clear()
                                has_dynamic_speech = False
                                silero_phrase_speech_s = 0.0
                                silero_phrase_probs = []
                                if hasattr(self, 'vad_tracker') and self.vad_tracker:
                                    self.vad_tracker.reset_debounce()
                                if callable(on_vad_change):
                                    try:
                                        on_vad_change(False)
                                    except Exception:
                                        pass
                                continue
                        prefix = "[LOOPBACK TEST] " if getattr(self, 'loopback_test', False) else ""
                        print(f"[Audio Hardware] {prefix}Max speech duration reached ({eff_max_duration}s). Packaging WAV...")
                        active_speech_duration = active_speech_chunks * chunk_duration
                        self.last_phrase_metrics = {
                            "duration": eff_max_duration,
                            "active_speech_duration": active_speech_duration,
                            "frames": len(frames_16k),
                            "peak_rms": peak_phrase_rms,
                            "noise_floor": self.noise_floor,
                            "threshold": self.silence_threshold,
                            "loopback_mode": getattr(self, 'loopback_test', False),
                        }
                        # Commit any buffered idle PCM into the dynamic profile
                        # before filtering, matching the normal completion branch.
                        try:
                            self._commit_pending_noise_profile()
                        except Exception as prof_err:
                            print(f"[Audio Hardware] Pending profile commit skipped: {prof_err}")
                        raw_wav = self._package_wav(frames_16k)
                        return self.apply_sox_noise_reduction(raw_wav)
                else:
                    resume_speech_chunks = 0
                    if silence_start_time is None:
                        silence_start_time = time.monotonic()
                    elif time.monotonic() - silence_start_time > eff_silence_duration:
                        active_speech_duration = active_speech_chunks * chunk_duration
                        if active_speech_duration >= self.min_speech_duration:
                            if silero_gate is not None and getattr(silero_gate, "active", False):
                                ok_sil, _ = silero_gate.check_pre_stt_gate(
                                    speech_s=silero_phrase_speech_s,
                                    probs=silero_phrase_probs,
                                )
                                if not ok_sil:
                                    is_speaking = False
                                    frames_16k = []
                                    silence_start_time = None
                                    speech_start_time = None
                                    active_speech_chunks = 0
                                    recent_speaking_rms.clear()
                                    speech_chunk_indices.clear()
                                    has_dynamic_speech = False
                                    silero_phrase_speech_s = 0.0
                                    silero_phrase_probs = []
                                    if hasattr(self, 'vad_tracker') and self.vad_tracker:
                                        self.vad_tracker.reset_debounce()
                                    if callable(on_vad_change):
                                        try:
                                            on_vad_change(False)
                                        except Exception:
                                            pass
                                    continue
                            speech_duration = time.monotonic() - speech_start_time
                            prefix = "[LOOPBACK TEST] " if getattr(self, 'loopback_test', False) else ""
                            print(
                                f"[Audio Hardware] {prefix}Phrase finished "
                                f"({speech_duration:.1f}s, active_speech={active_speech_duration:.1f}s, "
                                f"peak_rms={int(peak_phrase_rms)}). "
                                f"Processing noise reduction & packaging WAV..."
                            )
                            self.last_phrase_metrics = {
                                "duration": speech_duration,
                                "active_speech_duration": active_speech_duration,
                                "frames": len(frames_16k),
                                "peak_rms": peak_phrase_rms,
                                "noise_floor": self.noise_floor,
                                "threshold": self.silence_threshold,
                                "loopback_mode": getattr(self, 'loopback_test', False),
                            }
                            # Commit any buffered idle PCM into the dynamic
                            # profile before filtering this phrase, so the
                            # freshest ambient sample is used when due.
                            try:
                                self._commit_pending_noise_profile()
                            except Exception as prof_err:
                                print(f"[Audio Hardware] Pending profile commit skipped: {prof_err}")
                            packaged_frames = self._trim_trailing_silence(
                                frames_16k, last_speech_frame_idx, chunk_duration
                            )
                            self.last_phrase_metrics["trimmed_frames"] = len(frames_16k) - len(packaged_frames)
                            raw_wav = self._package_wav(packaged_frames)
                            return self.apply_sox_noise_reduction(raw_wav)
                        else:
                            prefix = "[LOOPBACK TEST] " if getattr(self, 'loopback_test', False) else ""
                            print(
                                f"[Audio Hardware] {prefix}Ignored noise burst "
                                f"(too short: active speech {active_speech_duration:.2f}s < {self.min_speech_duration:.2f}s)."
                            )
                            is_speaking = False
                            frames_16k = []
                            silence_start_time = None
                            speech_start_time = None
                            active_speech_chunks = 0
                            if hasattr(self, 'vad_tracker') and self.vad_tracker:
                                self.vad_tracker.reset_debounce()

        return None

    def reset_capture_buffer(self):
        """Drop samples accumulated while capture was muted during playback."""
        _reset_cb = getattr(self, "on_capture_reset", None)
        if callable(_reset_cb):
            try:
                _reset_cb()
            except Exception:
                pass
        silero_gate = getattr(self, "silero_gate", None)
        if silero_gate is not None:
            try:
                silero_gate.reset_state()
            except Exception:
                pass
        if self.stream is None:
            return

        try:
            # This runs in the microphone worker, never concurrently with
            # ``record_phrase``.
            if self.stream.is_active():
                self.stream.stop_stream()
            self.stream.start_stream()

            # Some ALSA backends retain a small readable tail after restart.
            for _ in range(64):
                available = self.stream.get_read_available()
                if available <= 0:
                    break
                self.stream.read(
                    min(available, self.chunk_size),
                    exception_on_overflow=False,
                )

            # Restart re-arms the I2S clock and produces a short startup pop
            # (~0.1s on Pi) that must not reach VAD. Reuse the same bounded
            # flush used on initial open_stream.
            self._flush_pop_noise()

            # Discard VAD state accumulated before the mute so a stale speech
            # trigger cannot leak across the restart.
            if getattr(self, 'vad_tracker', None):
                self.vad_tracker.reset_debounce()

            print("[Audio Hardware] Cleared buffered microphone samples after playback.")
        except Exception as err:
            print(f"[Audio Hardware] Warning clearing microphone buffer: {err}")

    def _trim_trailing_silence(self, frames, last_speech_frame_idx: int, chunk_duration: float):
        """Trim excess trailing silence frames while retaining a short natural tail."""
        if not frames or last_speech_frame_idx < 0 or chunk_duration <= 0:
            return frames
        keep_s = max(0.0, float(getattr(self, 'trailing_silence_keep_s', getattr(config, 'TRAILING_SILENCE_KEEP_S', 0.30))))
        keep_chunks = max(1, int(round(keep_s / chunk_duration)))
        cutoff = last_speech_frame_idx + 1 + keep_chunks
        if cutoff < len(frames):
            return frames[:cutoff]
        return frames

    def _package_wav(self, frames):
        """Package 16-bit, 16 kHz mono PCM chunks as a WAV file."""
        wav_buffer = io.BytesIO()
        with wave.open(wav_buffer, 'wb') as wf:
            wf.setnchannels(self.target_channels)
            wf.setsampwidth(getattr(config, 'FORMAT_SAMPLE_WIDTH', 2))
            wf.setframerate(self.target_sample_rate)
            wf.writeframes(b''.join(frames))
        return wav_buffer.getvalue()

    def close(self):
        if self.stream:
            try:
                self.stream.stop_stream()
                self.stream.close()
            except Exception:
                pass
        if self._noise_profile_dir is not None:
            try:
                self._noise_profile_dir.cleanup()
            except Exception:
                pass
            self._noise_profile_dir = None
            self._noise_profile_path = None
            self._noise_profile_ready = False
        self.p.terminate()


class I2SSpeakerPlayer:
    """Play AI audio through the MAX98357A I2S amplifier."""

    def __init__(self):
        self.output_device = getattr(config, 'ALSA_OUTPUT_DEVICE', 'plughw:2,0')
        self.retries = getattr(config, 'ALSA_PLAYBACK_RETRIES', 2)
        self.retry_delay = getattr(config, 'ALSA_PLAYBACK_RETRY_DELAY', 0.2)
        self.cancel_event = None
        self.aplay_timeout = getattr(config, 'ALSA_PLAYBACK_TIMEOUT', 120)
        self.ffmpeg_timeout = getattr(config, 'FFMPEG_TIMEOUT', 60)
        self._decoded_wav_cache = OrderedDict()
        self._decoded_wav_cache_lock = threading.Lock()
        self._decoded_wav_cache_max_items = max(
            0, int(getattr(config, 'DECODED_AUDIO_CACHE_MAX_ITEMS', 16))
        )
        self._decoded_wav_cache_max_bytes = max(
            0, int(getattr(config, 'DECODED_AUDIO_CACHE_MAX_BYTES', 512 * 1024))
        )

    @staticmethod
    def probe_audio_format(audio_bytes: bytes) -> str:
        """
        Probe format from raw audio bytes.
        Returns 'wav', 'mp3', or 'unknown'.
        """
        if not audio_bytes or len(audio_bytes) < 4:
            return "unknown"

        # RIFF ... WAVE
        if len(audio_bytes) >= 12 and audio_bytes[:4] == b"RIFF" and audio_bytes[8:12] == b"WAVE":
            return "wav"

        # ID3 header for MP3
        if audio_bytes[:3] == b"ID3":
            return "mp3"

        # MPEG audio frame sync (11 bits set: 0xFF + 3 bits of next byte)
        if audio_bytes[0] == 0xFF and (audio_bytes[1] & 0xE0) == 0xE0:
            layer = (audio_bytes[1] >> 1) & 0x03
            if layer != 0:
                return "mp3"

        return "unknown"

    def _measure_wav_duration_ms(self, wav_path: str):
        """Return duration in ms from a WAV file using wave stdlib, or None on failure."""
        try:
            import wave
            with wave.open(wav_path, "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                if not rate or rate <= 0:
                    return None
                return int(round(frames * 1000.0 / rate))
        except Exception:
            return None

    def _run_cancellable_aplay(self, command, cancel_event):
        # Native child only; drain stderr to a file so ALSA errors cannot fill a pipe.
        with tempfile.TemporaryFile() as errors:
            process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=errors)
            deadline = time.monotonic() + self.aplay_timeout
            try:
                while process.poll() is None:
                    if cancel_event.wait(0.05) or time.monotonic() >= deadline:
                        process.terminate()
                        try:
                            process.wait(timeout=1)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait(timeout=2)
                        if not cancel_event.is_set():
                            raise subprocess.TimeoutExpired(command, self.aplay_timeout)
                        break
                errors.seek(0)
                return subprocess.CompletedProcess(command, process.returncode,
                                                   stdout=b'', stderr=errors.read(300))
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=2)

    def play_audio_bytes(self, audio_bytes: bytes, on_playback_start=None) -> bool:
        """
        Play WAV or MP3 bytes through ALSA with format validation, conversion, and retry.
        Returns True if playback succeeded, False otherwise.

        on_playback_start: optional callable(duration_ms) invoked once, immediately
        before the first aplay subprocess, after ffmpeg decode succeeds. duration_ms
        is measured from the decoded WAV via wave stdlib, or None if unavailable.
        """
        cancel_event = self.cancel_event
        if cancel_event is not None and cancel_event.is_set():
            return False
        if not audio_bytes:
            print("[Audio Hardware] [probe] Empty audio payload received; skipping.")
            return False

        fmt = self.probe_audio_format(audio_bytes)
        if fmt == "unknown":
            head_hex = audio_bytes[:16].hex()
            print(
                f"[Audio Hardware] [probe] Unsupported or corrupt audio data: "
                f"size={len(audio_bytes)} bytes, header=0x{head_hex}"
            )
            return False

        boost_factor = float(getattr(config, 'SPEAKER_VOLUME_BOOST', 1.5))
        af_filter = (
            f"volume={boost_factor:.2f},alimiter=limit=0.95:attack=5:release=50:level=false"
            if boost_factor > 1.0
            else f"volume={boost_factor:.2f}"
        )

        cache_enabled = (
            self._decoded_wav_cache_max_items > 0
            and len(audio_bytes) <= self._decoded_wav_cache_max_bytes
        )
        cache_key = (
            (hashlib.sha256(audio_bytes).hexdigest(), round(boost_factor, 2))
            if cache_enabled
            else None
        )
        cached_wav_bytes = None
        if cache_key is not None:
            with self._decoded_wav_cache_lock:
                cached_wav_bytes = self._decoded_wav_cache.get(cache_key)
                if cached_wav_bytes is not None:
                    self._decoded_wav_cache.move_to_end(cache_key)

        with tempfile.TemporaryDirectory(prefix="audio_playback_") as temp_dir:
            input_file = os.path.join(temp_dir, f"input.{fmt}")
            output_file = os.path.join(temp_dir, "output.wav")

            if cached_wav_bytes is not None:
                try:
                    with open(output_file, "wb") as f:
                        f.write(cached_wav_bytes)
                except Exception as io_err:
                    print(f"[Audio Hardware] [cache] Failed to write cached WAV: {io_err}")
                    cached_wav_bytes = None

            if cached_wav_bytes is None:
                try:
                    with open(input_file, "wb") as f:
                        f.write(audio_bytes)
                except Exception as io_err:
                    print(f"[Audio Hardware] [write] Failed to write temporary audio file: {io_err}")
                    return False

                cmd_ffmpeg = [
                    "ffmpeg", "-y", "-v", "warning",
                    "-i", input_file,
                    "-af", af_filter,
                    "-ar", "48000", "-ac", "2",
                    "-f", "wav", output_file
                ]

                try:
                    res_ffmpeg = subprocess.run(
                        cmd_ffmpeg,
                        capture_output=True,
                        timeout=self.ffmpeg_timeout,
                    )
                except subprocess.TimeoutExpired:
                    print(f"[Audio Hardware] [decode] ffmpeg conversion timed out after {self.ffmpeg_timeout}s.")
                    return False
                except Exception as conv_err:
                    print(f"[Audio Hardware] [decode] ffmpeg execution error: {conv_err}")
                    return False

                if res_ffmpeg.returncode != 0:
                    err_snippet = res_ffmpeg.stderr.decode("utf-8", errors="replace").strip()[:300]
                    print(
                        f"[Audio Hardware] [decode] ffmpeg conversion failed (code {res_ffmpeg.returncode}): "
                        f"{err_snippet}"
                    )
                    return False

                if not os.path.exists(output_file) or os.path.getsize(output_file) <= 44:
                    print("[Audio Hardware] [decode] ffmpeg produced empty or invalid WAV output.")
                    return False

                if cache_key is not None:
                    try:
                        with open(output_file, "rb") as f:
                            decoded_bytes = f.read()
                        if len(decoded_bytes) <= 4 * 1024 * 1024:
                            with self._decoded_wav_cache_lock:
                                self._decoded_wav_cache[cache_key] = decoded_bytes
                                self._decoded_wav_cache.move_to_end(cache_key)
                                while len(self._decoded_wav_cache) > self._decoded_wav_cache_max_items:
                                    self._decoded_wav_cache.popitem(last=False)
                    except Exception:
                        pass

            cmd_aplay = ["aplay", "-q", "-D", self.output_device, output_file]

            if cancel_event is not None and cancel_event.is_set():
                return False

            # Build 100ms RMS envelope of decoded WAV so dashboard speaker VU meter tracks real audio output
            _spk_level_cb = getattr(self, "on_playback_level", None)
            _meter_envelope = []
            if callable(_spk_level_cb):
                try:
                    with wave.open(output_file, "rb") as _wf:
                        _sr = _wf.getframerate() or 48000
                        _ch = _wf.getnchannels() or 1
                        _sw = _wf.getsampwidth()
                        if _sw == 2:
                            _step_frames = max(1, int(_sr * 0.10))
                            while True:
                                _raw = _wf.readframes(_step_frames)
                                if not _raw:
                                    break
                                if hasattr(np, "frombuffer") and not getattr(np, "_is_mock", False):
                                    _arr = np.frombuffer(_raw, dtype=np.int16).astype(np.float32)
                                    _val = float(np.sqrt(np.mean(_arr * _arr))) if _arr.size else 0.0
                                else:
                                    _val = 0.0
                                _meter_envelope.append(_val)
                except Exception:
                    _meter_envelope = []

            if on_playback_start is not None:
                try:
                    duration_ms = self._measure_wav_duration_ms(output_file)
                except Exception:
                    duration_ms = None
                try:
                    on_playback_start(duration_ms)
                except Exception as cb_err:
                    print(f"[Audio Hardware] [callback] on_playback_start raised: {cb_err}")

            for attempt in range(self.retries + 1):
                if cancel_event is not None and cancel_event.is_set():
                    return False
                _stop_meter = None
                if callable(_spk_level_cb) and _meter_envelope:
                    import threading as _threading
                    _stop_meter = _threading.Event()
                    def _run_spk_meter(env=_meter_envelope, stop_ev=_stop_meter, cb=_spk_level_cb):
                        try:
                            for _rms_val in env:
                                if stop_ev.is_set() or (cancel_event is not None and cancel_event.is_set()):
                                    break
                                try:
                                    cb(_rms_val)
                                except Exception:
                                    pass
                                if stop_ev.wait(0.10):
                                    break
                        finally:
                            try:
                                cb(0.0)
                            except Exception:
                                pass
                    _threading.Thread(target=_run_spk_meter, daemon=True).start()
                try:
                    res_aplay = (self._run_cancellable_aplay(cmd_aplay, cancel_event)
                                 if cancel_event is not None else subprocess.run(
                                     cmd_aplay, capture_output=True, timeout=self.aplay_timeout))
                finally:
                    if _stop_meter is not None:
                        _stop_meter.set()
                    if callable(_spk_level_cb):
                        try:
                            _spk_level_cb(0.0)
                        except Exception:
                            pass
                try:
                    if cancel_event is not None and cancel_event.is_set():
                        return False
                    if res_aplay.returncode == 0:
                        if attempt > 0:
                            print(
                                f"[Audio Hardware] [aplay] Playback succeeded on attempt "
                                f"{attempt + 1}/{self.retries + 1}."
                            )
                        else:
                            print(
                                f"[Audio Hardware] [aplay] Played {fmt.upper()} audio "
                                f"({len(audio_bytes)} bytes) through ALSA."
                            )
                        return True

                    err_msg = res_aplay.stderr.decode("utf-8", errors="replace").strip()[:300]
                    print(
                        f"[Audio Hardware] [aplay] Attempt {attempt + 1}/{self.retries + 1} failed "
                        f"(code {res_aplay.returncode}): {err_msg}"
                    )
                except subprocess.TimeoutExpired:
                    print(
                        f"[Audio Hardware] [aplay] Attempt {attempt + 1}/{self.retries + 1} timed out "
                        f"after {self.aplay_timeout}s."
                    )
                except Exception as exc:
                    print(
                        f"[Audio Hardware] [aplay] Attempt {attempt + 1}/{self.retries + 1} exception: {exc}"
                    )

                if attempt < self.retries:
                    time.sleep(self.retry_delay)

            print(f"[Audio Hardware] [aplay] Playback failed after {self.retries + 1} attempts.")
            return False

    def close(self):
        return
