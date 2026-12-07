from __future__ import annotations

import math
import struct
import sys
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest

if "pyaudio" not in sys.modules:
    _mock_pa = MagicMock()
    _mock_pa.paInt16 = 8
    sys.modules["pyaudio"] = _mock_pa

AUDIO_DIR = Path(__file__).resolve().parent.parent
if str(AUDIO_DIR) not in sys.path:
    sys.path.insert(0, str(AUDIO_DIR))

import audio_hardware  # noqa: E402
import config  # noqa: E402


def _make_sine_pcm16(freq_hz: float, amp: float, n_samples: int = 1024, sr: int = 16000) -> bytes:
    samples = [
        max(-32767, min(32767, int(round(amp * math.sin(2.0 * math.pi * freq_hz * i / sr)))))
        for i in range(n_samples)
    ]
    return struct.pack(f"<{n_samples}h", *samples)


def test_biquad_hpf_attenuates_motor_rumble_and_preserves_speech():
    hpf = audio_hardware.BiquadHighPassFilter(cutoff_hz=250.0, sample_rate=16000)
    motor_pcm = _make_sine_pcm16(freq_hz=80.0, amp=2000.0, n_samples=2048)
    speech_pcm = _make_sine_pcm16(freq_hz=800.0, amp=2000.0, n_samples=2048)

    motor_orig = bytes(motor_pcm)
    # Warm up filter on motor rumble then measure steady-state attenuation
    hpf.process_pcm16_rms(motor_pcm)
    motor_rms = hpf.process_pcm16_rms(motor_pcm)
    assert motor_pcm == motor_orig  # input PCM bytes untouched

    hpf.reset()
    hpf.process_pcm16_rms(speech_pcm)
    speech_rms = hpf.process_pcm16_rms(speech_pcm)

    # 80Hz motor rumble must be heavily attenuated (< 20% of 800Hz speech RMS)
    assert motor_rms < 0.20 * speech_rms
    assert speech_rms > 1200.0


def test_tracker_dual_noise_floor_with_hysteresis_and_min_statistics():
    tr = audio_hardware.AdaptiveVADTracker(
        base_threshold=130,
        multiplier=1.65,
        margin=40,
        initial_noise_floor=60.0,
        adaptive_motion_vad=True,
    )
    assert tr.motion_state == "idle"

    # Hysteresis blocks premature switch (< 0.5s)
    assert tr.set_motion_state(True, now=10.0, hysteresis_s=0.5) is False
    assert tr.motion_state == "idle"
    assert tr.set_motion_state(True, now=10.3, hysteresis_s=0.5) is False
    assert tr.motion_state == "idle"
    # After >= 0.5s -> switches to moving
    assert tr.set_motion_state(True, now=10.6, hysteresis_s=0.5) is True
    assert tr.motion_state == "moving"

    # Feed mostly motor rumble (~220 RMS) plus brief speech-like spikes (~1200 RMS);
    # min-statistics (15th percentile) must track motor floor (~220), NOT get pulled to 1200.
    for _ in range(10):
        tr.feed_idle_chunk(220.0)
    # Feed flat elevated chunks that reject as non-speech
    tr.feed_idle_chunk(260.0)
    tr.feed_idle_chunk(260.0)
    tr.feed_idle_chunk(260.0)
    assert 200.0 <= tr.noise_floor <= 270.0

    # Switch back to idle after hysteresis -> restores original quiet idle floor (60.0)
    assert tr.set_motion_state(False, now=20.0, hysteresis_s=0.5) is False
    assert tr.set_motion_state(False, now=20.6, hysteresis_s=0.5) is True
    assert tr.motion_state == "idle"
    assert tr.noise_floor == pytest.approx(60.0, abs=1.0)


class _FakeStream:
    def __init__(self, chunks: list[bytes]) -> None:
        self._chunks = list(chunks)
        self._idx = 0

    def read(self, _n, exception_on_overflow=False):
        if self._idx >= len(self._chunks):
            raise StopIteration
        out = self._chunks[self._idx]
        self._idx += 1
        return out

    def is_active(self):
        return True

    def stop_stream(self):
        pass

    def start_stream(self):
        pass


def _make_recorder_for_chunks(chunks: list[bytes], monkeypatch, *, moving: bool):
    monkeypatch.setattr(config, "ADAPTIVE_MOTION_VAD", True)
    monkeypatch.setattr(config, "VAD_STATIONARY_ESCAPE_S", 0.4)
    monkeypatch.setattr(config, "VAD_STATIONARY_WINDOW_CHUNKS", 6)
    monkeypatch.setattr(config, "MOVING_SILENCE_DURATION", 0.5)
    monkeypatch.setattr(config, "MOVING_MAX_RECORD_UNCONFIRMED_S", 6.0)
    monkeypatch.setattr(config, "MOVING_MAX_RECORD_SPEECH_S", 10.0)

    rec = audio_hardware.I2SMicrophoneRecorder.__new__(audio_hardware.I2SMicrophoneRecorder)
    rec.target_sample_rate = 16000
    rec.device_sample_rate = 16000
    rec.hw_sample_rate = 16000
    rec.sample_rate = 16000
    rec.chunk_size = 1024
    rec.channels = 1
    rec.target_channels = 1
    rec.hw_channels = 1
    rec.gain = 1.0
    rec.software_gain = 1.0
    rec.enable_noise_reduction = False
    rec.loopback_test = False
    rec.silence_threshold = 130.0
    rec.silence_duration = 2.2
    rec.min_speech_duration = 0.15
    rec.noise_floor = 50.0
    rec.vad_tracker = audio_hardware.AdaptiveVADTracker(
        base_threshold=130.0,
        multiplier=1.65,
        margin=40.0,
        initial_noise_floor=50.0,
        speech_start_chunks=3,
        adaptive_motion_vad=True,
    )
    if moving:
        rec.vad_tracker.set_motion_state(True, now=0.0, hysteresis_s=0.0)
    rec._motion_state_provider = lambda: moving
    rec._vad_hpf = audio_hardware.BiquadHighPassFilter(cutoff_hz=250.0, sample_rate=16000)
    rec.last_phrase_metrics = None
    rec.on_level_sample = None
    rec.stream = _FakeStream(chunks)
    rec._resample_48k_to_16k = lambda b: b
    rec.apply_gain = lambda b: b
    rec._saturated_fraction = lambda b: 0.0
    rec.apply_sox_noise_reduction = lambda b: b
    rec._commit_pending_noise_profile = lambda: None
    return rec


def test_stationary_noise_escape_preserves_speech_and_never_hangs(monkeypatch):
    # Speech burst (varying 800Hz amplitude) followed by steady flat 500Hz tone above old threshold
    speech_chunks = [
        _make_sine_pcm16(800.0, amp)
        for amp in (400, 1400, 600, 1800, 500, 1600, 700, 1500)
    ]
    flat_noise = [_make_sine_pcm16(500.0, 500.0) for _ in range(16)]
    chunks = speech_chunks + flat_noise
    rec = _make_recorder_for_chunks(chunks, monkeypatch, moving=True)

    # Advance fake monotonic clock by 0.064s per read
    t = [100.0]
    orig_read = rec.stream.read

    def _timed_read(n, exception_on_overflow=False):
        t[0] += 0.064
        return orig_read(n, exception_on_overflow=exception_on_overflow)

    rec.stream.read = _timed_read
    monkeypatch.setattr(time, "monotonic", lambda: t[0])

    wav = rec.record_phrase(stop_checker=lambda: rec.stream._idx < len(chunks))
    assert wav is not None and len(wav) > 44
    assert rec.last_phrase_metrics is not None
    assert rec.last_phrase_metrics.get("stationary_escape_preserved") is True
    assert rec.noise_floor > 250.0


def test_stationary_noise_escape_resets_when_no_speech_present(monkeypatch):
    # Brief initial transient triggers speaking, then pure flat steady noise -> must escape & reset (no WAV)
    transient = [_make_sine_pcm16(500.0, amp) for amp in (300, 520, 410)]
    flat_noise = [_make_sine_pcm16(500.0, 450.0) for _ in range(16)]
    chunks = transient + flat_noise
    rec = _make_recorder_for_chunks(chunks, monkeypatch, moving=True)
    vad_events = []

    t = [100.0]
    orig_read = rec.stream.read

    def _timed_read(n, exception_on_overflow=False):
        t[0] += 0.064
        return orig_read(n, exception_on_overflow=exception_on_overflow)

    rec.stream.read = _timed_read
    monkeypatch.setattr(time, "monotonic", lambda: t[0])

    wav = rec.record_phrase(
        stop_checker=lambda: rec.stream._idx < len(chunks),
        on_vad_change=lambda v: vad_events.append(v),
    )
    assert wav is None
    assert False in vad_events
    assert rec.noise_floor > 250.0
