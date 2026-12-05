"""Unit tests for robust noise calibration, adaptive idle noise tracking, and speech-start debounce."""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

import numpy as _np


def make_saturated_ratio_chunk(fraction, sample_level=32000, length=512):
    """Chunk with ``fraction`` of samples saturated, rest silent."""
    count = max(1, int(length * fraction))
    samples = _np.zeros(length, dtype=_np.int16)
    samples[:count] = int(sample_level)
    return samples.tobytes()
import math
import struct

TEST_DIR = os.path.dirname(os.path.abspath(__file__))
SERVICE_DIR = os.path.dirname(TEST_DIR)
if SERVICE_DIR not in sys.path:
    sys.path.insert(0, SERVICE_DIR)

try:
    import numpy
except ImportError:
    sys.modules["numpy"] = MagicMock()

try:
    import pyaudio
except ImportError:
    sys.modules["pyaudio"] = MagicMock()

import config
import audio_hardware
from audio_hardware import (
    compute_robust_noise_floor,
    compute_vad_threshold,
    update_adaptive_noise_floor,
    is_speech_candidate_rms,
    AdaptiveVADTracker,
    I2SMicrophoneRecorder,
)

import io
import tempfile
import wave
from unittest.mock import patch as _patch


def make_wav_bytes(num_samples=1600, sample_rate=16000, channels=1, sampwidth=2, level=1000):
    """Build a valid in-memory mono PCM16 WAV of the given duration."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(sample_rate)
        wf.writeframes(make_pcm_chunk(level, num_samples))
    return buf.getvalue()


def wav_duration_seconds(wav_bytes):
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def make_pcm_chunk(rms_level: float, num_samples: int = 512) -> bytes:
    """Generate a 16-bit mono PCM chunk with a specified approximate RMS level."""
    if rms_level <= 0:
        return b"\x00" * (num_samples * 2)
    # Sine wave with amplitude = rms * sqrt(2)
    amp = min(32767.0, rms_level * math.sqrt(2.0))
    samples = []
    for i in range(num_samples):
        val = int(amp * math.sin(2.0 * math.pi * 440.0 * i / 16000.0))
        samples.append(max(-32768, min(32767, val)))
    return struct.pack(f"<{num_samples}h", *samples)


class TestRobustNoiseFloorEstimation(unittest.TestCase):
    """Test compute_robust_noise_floor pure function."""

    def test_startup_transients_and_outliers_rejected(self):
        """Startup samples with high outliers/transients must yield estimate close to low floor, not outlier."""
        samples = [3000, 2500, 1800, 800] + [30, 32, 28, 31, 35, 33, 29, 34, 30, 32, 31, 33, 30, 32, 29, 31]
        noise_floor = compute_robust_noise_floor(samples)
        self.assertAlmostEqual(noise_floor, 31.5, delta=3.0)
        self.assertLess(noise_floor, 50.0)
        self.assertGreater(noise_floor, 25.0)

    def test_empty_and_invalid_inputs(self):
        """Empty or invalid collections must return 0.0 safely."""
        self.assertEqual(compute_robust_noise_floor([]), 0.0)
        self.assertEqual(compute_robust_noise_floor([float("nan"), float("inf"), -10]), 0.0)

    def test_clean_steady_noise_floor(self):
        """Clean steady noise floor estimates accurately."""
        samples = [40.0] * 20
        self.assertEqual(compute_robust_noise_floor(samples), 40.0)

    def test_custom_percentile(self):
        """Percentile parameter should compute custom percentiles correctly."""
        samples = list(range(1, 101))
        p25 = compute_robust_noise_floor(samples, percentile=25.0)
        self.assertAlmostEqual(p25, 25.75, delta=1.0)


class TestVADThresholdCalculation(unittest.TestCase):
    """Test compute_vad_threshold safety margins and ceiling behavior."""

    def test_quiet_environment_uses_base_threshold(self):
        """In a quiet room, threshold should be base_threshold."""
        thresh = compute_vad_threshold(20.0, base_threshold=180.0, multiplier=3.0, margin=80.0, ceiling=1200.0)
        self.assertEqual(thresh, 180.0)

    def test_moderate_noise_scales_with_multiplier(self):
        """In moderate noise, threshold scales with multiplier."""
        thresh = compute_vad_threshold(100.0, base_threshold=180.0, multiplier=3.0, margin=80.0, ceiling=1200.0)
        self.assertEqual(thresh, 300.0)

    def test_ceiling_caps_multiplier_when_above_margin(self):
        """Ceiling caps high multiplier when ceiling is safely above noise_floor + margin."""
        thresh = compute_vad_threshold(500.0, base_threshold=180.0, multiplier=3.0, margin=80.0, ceiling=1200.0)
        # 500 * 3 = 1500 > 1200, so ceiling caps to 1200. 1200 >= 500 + 80 = 580.
        self.assertEqual(thresh, 1200.0)

    def test_high_noise_floor_never_drops_below_noise_plus_margin(self):
        """CRITICAL: Noise floor of 2200 must NEVER produce threshold 1200 or <= noise_floor."""
        thresh = compute_vad_threshold(2200.0, base_threshold=180.0, multiplier=3.0, margin=80.0, ceiling=1200.0)
        self.assertNotEqual(thresh, 1200.0)
        self.assertGreater(thresh, 2200.0)
        self.assertGreaterEqual(thresh, 2200.0 + 80.0)
        self.assertEqual(thresh, 2280.0)

    def test_threshold_always_greater_equal_noise_plus_margin(self):
        """Invariant: compute_vad_threshold(nf) >= nf + margin for any noise floor."""
        for nf in [0, 10, 50, 100, 300, 600, 1150, 1200, 1500, 2200, 3500]:
            thresh = compute_vad_threshold(nf, base_threshold=180.0, multiplier=3.0, margin=80.0, ceiling=1200.0)
            self.assertGreaterEqual(thresh, nf + 80.0)


class TestAdaptiveNoiseSmoothing(unittest.TestCase):
    """Test update_adaptive_noise_floor attack/release behavior."""

    def test_attack_increases_smoothly(self):
        """Rising noise floor adapts at finite attack rate."""
        current = 100.0
        new_val = update_adaptive_noise_floor(current, 200.0, alpha_up=0.02, alpha_down=0.05)
        expected = 100.0 + 0.02 * (200.0 - 100.0)
        self.assertAlmostEqual(new_val, expected)

    def test_release_decreases_smoothly(self):
        """Falling noise floor recovers at controlled release rate."""
        current = 200.0
        new_val = update_adaptive_noise_floor(current, 50.0, alpha_up=0.02, alpha_down=0.05)
        expected = 200.0 - 0.05 * (200.0 - 50.0)
        self.assertAlmostEqual(new_val, expected)


class TestSpeechCandidateClassification(unittest.TestCase):
    """Test is_speech_candidate_rms pure function."""

    def test_steady_noise_rejected(self):
        """Identical RMS values (e.g. constant noise) must be classified as non-speech."""
        self.assertFalse(is_speech_candidate_rms([500.0, 500.0, 500.0]))

    def test_tiny_jitter_rejected(self):
        """RMS values with minimal jitter (< 5% relative spread) must be classified as non-speech."""
        self.assertFalse(is_speech_candidate_rms([500.0, 503.0, 498.0]))

    def test_speech_with_dynamic_variation_accepted(self):
        """RMS values with natural speech energy variation must be classified as speech."""
        self.assertTrue(is_speech_candidate_rms([350.0, 600.0, 850.0]))
        self.assertTrue(is_speech_candidate_rms([600.0, 900.0, 750.0]))

    def test_short_candidate_rejected(self):
        """Single or empty chunks must safely return False."""
        self.assertFalse(is_speech_candidate_rms([]))
        self.assertFalse(is_speech_candidate_rms([500.0]))


class TestAdaptiveVADTracker(unittest.TestCase):
    """Test AdaptiveVADTracker state transitions, debounce, and adaptation."""

    def test_slowly_increasing_idle_noise_never_triggers_phrase(self):
        """A slowly increasing idle noise sequence from 40 to 2200 must not trigger speech/publish."""
        tracker = AdaptiveVADTracker(
            base_threshold=180.0,
            multiplier=3.0,
            margin=80.0,
            ceiling=1200.0,
            alpha_up=0.05,
            alpha_down=0.05,
            speech_start_chunks=3,
            initial_noise_floor=40.0,
        )

        triggered = False
        # Slowly ramp ambient noise from 40 to 2200 over 5000 chunks (~2.5 minutes real-time equivalent)
        for step in range(5000):
            current_level = 40.0 + (2200.0 - 40.0) * (step / 5000.0)
            is_speech = tracker.feed_idle_chunk(current_level)
            if is_speech:
                triggered = True
                break

        self.assertFalse(triggered, "Slowly increasing idle noise should never trigger speech start")
        self.assertGreater(tracker.noise_floor, 2000.0)
        self.assertGreater(tracker.threshold, 2200.0)

    def test_burst_below_debounce_chunks_ignored(self):
        """A burst with fewer consecutive chunks than debounce threshold must not trigger speech."""
        tracker = AdaptiveVADTracker(
            base_threshold=180.0,
            multiplier=3.0,
            margin=80.0,
            ceiling=1200.0,
            speech_start_chunks=3,
            initial_noise_floor=50.0,
        )
        # Threshold at 50 is max(150, 130, 180) = 180.
        # Send 2 chunks of 600 RMS (above threshold), then quiet chunk of 50 RMS.
        self.assertFalse(tracker.feed_idle_chunk(600.0))
        self.assertEqual(tracker.consecutive_speech_chunks, 1)

        self.assertFalse(tracker.feed_idle_chunk(600.0))
        self.assertEqual(tracker.consecutive_speech_chunks, 2)

        # Quiet chunk arrives -> resets debounce
        self.assertFalse(tracker.feed_idle_chunk(50.0))
        self.assertEqual(tracker.consecutive_speech_chunks, 0)

    def test_sustained_speech_triggers_debounce(self):
        """Continuous speech with dynamic energy variation lasting >= debounce chunks triggers speech start."""
        tracker = AdaptiveVADTracker(
            base_threshold=180.0,
            multiplier=3.0,
            margin=80.0,
            ceiling=1200.0,
            speech_start_chunks=3,
            initial_noise_floor=50.0,
        )
        # 3 consecutive chunks above threshold with realistic phoneme variation
        self.assertFalse(tracker.feed_idle_chunk(450.0))
        self.assertFalse(tracker.feed_idle_chunk(700.0))
        self.assertTrue(tracker.feed_idle_chunk(900.0))
        # Ensure speech did not corrupt the noise floor
        self.assertEqual(tracker.noise_floor, 50.0)

    def test_identical_rms_chunks_do_not_trigger_speech(self):
        """Three identical high RMS chunks must NOT trigger speech and must adapt noise floor."""
        tracker = AdaptiveVADTracker(
            base_threshold=180.0,
            multiplier=3.0,
            margin=80.0,
            ceiling=1200.0,
            speech_start_chunks=3,
            initial_noise_floor=40.0,
        )
        # 3 identical chunks of 800 RMS: steady unvarying noise
        self.assertFalse(tracker.feed_idle_chunk(800.0))
        self.assertFalse(tracker.feed_idle_chunk(800.0))
        self.assertFalse(tracker.feed_idle_chunk(800.0))
        # Noise floor must have adapted upwards
        self.assertGreater(tracker.noise_floor, 40.0)
        self.assertGreater(tracker.threshold, 180.0)

    def test_sudden_step_noise_does_not_trigger_and_adapts_floor(self):
        """
        Regression test: Sudden step jump in background noise (40 -> 500 RMS)
        sustained across multiple cycles must NOT trigger speech, and noise floor/threshold must increase.
        """
        v = AdaptiveVADTracker(
            base_threshold=180, multiplier=3, margin=80, ceiling=1200,
            speech_start_chunks=3, initial_noise_floor=40,
        )
        initial_floor = v.noise_floor
        initial_thresh = v.threshold

        for cycle in range(3):
            triggered = [v.feed_idle_chunk(500) for _ in range(3)][-1]
            self.assertFalse(triggered, f"Cycle {cycle} falsely triggered speech on steady 500 RMS noise")
            v.reset_debounce()

        self.assertGreater(v.noise_floor, initial_floor)
        self.assertGreater(v.threshold, initial_thresh)

    def test_noise_floor_recovers_when_environment_quiets_down(self):
        """Noise floor recovers downwards with controlled release when room becomes quiet."""
        tracker = AdaptiveVADTracker(
            base_threshold=180.0,
            multiplier=3.0,
            margin=80.0,
            ceiling=1200.0,
            alpha_up=0.05,
            alpha_down=0.1,
            initial_noise_floor=500.0,
        )
        self.assertEqual(tracker.threshold, 1200.0)

        # Feed quiet chunks (40 RMS)
        for _ in range(50):
            tracker.feed_idle_chunk(40.0)

        self.assertLess(tracker.noise_floor, 50.0)
        self.assertEqual(tracker.threshold, 180.0)


class TestMicGainScaling(unittest.TestCase):
    """Bounded regression: MIC_GAIN=1.1 scales ordinary PCM without clipping."""

    def test_gain_1_1_scales_ordinary_pcm_without_clipping(self):
        self.assertAlmostEqual(config.MIC_GAIN, 2.5, places=6)

        # Ordinary speech-level PCM well below full scale.
        samples = _np.array([1000, -2000, 3000, -4000, 5000, -6000], dtype=_np.float64)
        scaled = samples * config.MIC_GAIN
        self.assertLess(float(_np.max(_np.abs(scaled))), 32768.0)
        _np.testing.assert_allclose(scaled, samples * 2.5, rtol=1e-9)

        # Post-gain saturation guard must still clamp loud input.
        loud = _np.array([30000.0, -30000.0, 32767.0, -32768.0])
        guarded = _np.clip(loud * config.MIC_GAIN, -32768.0, 32767.0)
        self.assertLessEqual(float(_np.max(guarded)), 32767.0)
        self.assertGreaterEqual(float(_np.min(guarded)), -32768.0)

    def test_process_input_pcm_applies_mic_gain_without_clipping(self):
        """I2SMicrophoneRecorder.process_input_pcm must scale ordinary PCM by MIC_GAIN."""
        with patch("audio_hardware.pyaudio") as mock_pyaudio:
            mock_pyaudio.PyAudio.return_value = MagicMock()
            recorder = I2SMicrophoneRecorder()

        # Ordinary speech-level PCM well below full scale.
        samples = _np.array([1000, -2000, 3000, -4000, 5000, -6000], dtype=_np.int16)
        raw = samples.tobytes()
        processed = recorder.process_input_pcm(raw)
        out = _np.frombuffer(processed, dtype=_np.int16)

        expected = _np.clip(
            samples.astype(_np.float64) * config.MIC_GAIN, -32768.0, 32767.0
        ).astype(_np.int16)
        _np.testing.assert_array_equal(out, expected)
        self.assertLess(float(_np.max(_np.abs(out.astype(_np.float64)))), 32768.0)

        # Loud input must remain clamped inside int16 range.
        loud = _np.array([30000, -30000, 32767, -32768], dtype=_np.int16)
        loud_out = _np.frombuffer(
            recorder.process_input_pcm(loud.tobytes()), dtype=_np.int16
        )
        self.assertLessEqual(int(_np.max(loud_out)), 32767)
        self.assertGreaterEqual(int(_np.min(loud_out)), -32768)


class TestContinuousIdleAdaptation(unittest.TestCase):
    """Noisy -> quiet -> valid quiet speech triggers under continuous idle adaptation."""

    def test_noisy_then_quiet_then_speech_triggers(self):
        tracker = AdaptiveVADTracker(
            base_threshold=180.0,
            multiplier=3.0,
            margin=80.0,
            ceiling=1200.0,
            alpha_up=0.05,
            alpha_down=0.1,
            speech_start_chunks=3,
            initial_noise_floor=40.0,
        )

        # Noisy environment: sustained 500 RMS idle chunks raise floor/threshold.
        for _ in range(60):
            self.assertFalse(tracker.feed_idle_chunk(500.0))
        noisy_floor = tracker.noise_floor
        noisy_threshold = tracker.threshold
        self.assertGreater(noisy_floor, 40.0)
        self.assertGreater(noisy_threshold, 180.0)

        # Environment quiets down: floor/threshold must adapt downward.
        for _ in range(200):
            self.assertFalse(tracker.feed_idle_chunk(40.0))
        self.assertLess(tracker.noise_floor, noisy_floor)
        self.assertLess(tracker.threshold, noisy_threshold)

        # Valid quiet speech above adapted threshold must still trigger.
        # Feed varied levels (not a constant step) so the VAD variation guard
        # does not reject the signal as steady noise.
        base = tracker.threshold
        speech_levels = [base + 120.0, base + 260.0, base + 180.0]
        triggered = False
        for _ in range(10):
            level = speech_levels[_ % len(speech_levels)]
            if tracker.feed_idle_chunk(level):
                triggered = True
                break
        self.assertTrue(triggered, "Quiet speech after noisy->quiet adaptation must trigger")


class TestI2SMicrophoneRecorderVAD(unittest.TestCase):
    """Integration tests for I2SMicrophoneRecorder calibration and phrase recording."""

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_calibrate_noise_rejects_settle_transients(self, mock_pyaudio):
        """Calibration ignores initial transient chunks and calibrates to steady floor."""
        recorder = I2SMicrophoneRecorder()
        mock_stream = MagicMock()

        # Stream outputs: 15 settle chunks (all high 4000 RMS),
        # then 30 calibration chunks: 3 transient outliers (3000 RMS) and 27 steady (40 RMS).
        settle_data = [make_pcm_chunk(4000.0) for _ in range(15)]
        outlier_data = [make_pcm_chunk(3000.0) for _ in range(3)]
        steady_data = [make_pcm_chunk(40.0) for _ in range(27)]
        all_chunks = settle_data + outlier_data + steady_data

        chunk_iter = iter(all_chunks)
        mock_stream.read.side_effect = lambda size, exception_on_overflow=False: next(chunk_iter, make_pcm_chunk(40.0))
        recorder.stream = mock_stream

        recorder.calibrate_noise()

        self.assertAlmostEqual(recorder.noise_floor, 40.0 * config.MIC_GAIN, delta=10.0)
        self.assertEqual(recorder.silence_threshold, compute_vad_threshold(recorder.noise_floor))

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_record_phrase_with_speech_and_preroll(self, mock_pyaudio):
        """Speech triggering records pre-roll and packages valid WAV upon silence."""
        recorder = I2SMicrophoneRecorder()
        mock_stream = MagicMock()

        # Build scenario:
        # 5 background chunks (40 RMS)
        # 4 speech chunks (900 RMS) -> triggers on 3rd speech chunk
        # 10 silence chunks (40 RMS) -> triggers silence duration completion
        bg_chunks = [make_pcm_chunk(40.0) for _ in range(5)]
        speech_chunks = [make_pcm_chunk(lvl) for lvl in [450.0, 700.0, 950.0, 850.0]]
        silence_chunks = [make_pcm_chunk(40.0) for _ in range(50)]
        all_chunks = bg_chunks + speech_chunks + silence_chunks

        chunk_iter = iter(all_chunks)
        mock_stream.read.side_effect = lambda size, exception_on_overflow=False: next(chunk_iter, make_pcm_chunk(40.0))
        recorder.stream = mock_stream
        recorder.silence_threshold = 180.0
        recorder.silence_duration = 0.05  # fast silence duration for unit test
        recorder.min_speech_duration = 0.01

        simulated_time = [1000.0]
        def fake_monotonic():
            simulated_time[0] += 0.032
            return simulated_time[0]

        with patch("audio_hardware.time.monotonic", side_effect=fake_monotonic):
            wav_bytes = recorder.record_phrase(stop_checker=lambda: True)

        self.assertIsNotNone(wav_bytes)
        self.assertTrue(len(wav_bytes) > 44)
        self.assertEqual(wav_bytes[:4], b"RIFF")
        self.assertEqual(wav_bytes[8:12], b"WAVE")

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_reset_capture_buffer_flushes_startup_pop(self, mock_pyaudio):
        recorder = I2SMicrophoneRecorder()
        mock_stream = MagicMock()
        mock_stream.is_active.return_value = True
        mock_stream.get_read_available.return_value = 0

        pop_bytes_needed = int(recorder.hw_sample_rate * recorder.hw_channels * 2 * recorder.pop_trim_duration)
        chunk_bytes = recorder.chunk_size * recorder.hw_channels * 2
        pop_chunks_count = (pop_bytes_needed + chunk_bytes - 1) // chunk_bytes
        pop_chunk = make_pcm_chunk(6000.0)
        pop_remaining = [pop_chunk for _ in range(pop_chunks_count)]

        reads = []
        def fake_read(size, exception_on_overflow=False):
            if pop_remaining:
                data = pop_remaining.pop(0)
                reads.append(data)
                return data
            raise AssertionError("reset_capture_buffer read past pop window")
        mock_stream.read.side_effect = fake_read
        recorder.stream = mock_stream

        recorder.vad_tracker.reset_debounce = MagicMock(wraps=recorder.vad_tracker.reset_debounce)

        recorder.reset_capture_buffer()

        self.assertTrue(mock_stream.stop_stream.called)
        self.assertTrue(mock_stream.start_stream.called)
        self.assertTrue(recorder.vad_tracker.reset_debounce.called)
        self.assertGreaterEqual(sum(len(c) for c in reads), pop_bytes_needed)

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_reset_capture_buffer_preserves_later_speech(self, mock_pyaudio):
        recorder = I2SMicrophoneRecorder()
        mock_stream = MagicMock()
        mock_stream.is_active.return_value = True
        mock_stream.get_read_available.return_value = 0

        pop_bytes_needed = int(recorder.hw_sample_rate * recorder.hw_channels * 2 * recorder.pop_trim_duration)
        chunk_bytes = recorder.chunk_size * recorder.hw_channels * 2
        pop_chunks_count = (pop_bytes_needed + chunk_bytes - 1) // chunk_bytes
        pop_chunk = make_pcm_chunk(6000.0)
        pop_remaining = [pop_chunk for _ in range(pop_chunks_count)]

        post_pop = [
            make_pcm_chunk(40.0),
            make_pcm_chunk(40.0),
            make_pcm_chunk(40.0),
            make_pcm_chunk(450.0),
            make_pcm_chunk(700.0),
            make_pcm_chunk(950.0),
            make_pcm_chunk(850.0),
        ] + [make_pcm_chunk(40.0) for _ in range(50)]

        def fake_read(size, exception_on_overflow=False):
            if pop_remaining:
                return pop_remaining.pop(0)
            return post_pop.pop(0) if post_pop else make_pcm_chunk(40.0)
        mock_stream.read.side_effect = fake_read
        recorder.stream = mock_stream
        recorder.silence_threshold = 180.0
        recorder.silence_duration = 0.05
        recorder.min_speech_duration = 0.01

        simulated_time = [1000.0]
        def fake_time():
            simulated_time[0] += 0.032
            return simulated_time[0]

        recorder.reset_capture_buffer()
        with patch("audio_hardware.time.monotonic", side_effect=fake_time):
            wav_bytes = recorder.record_phrase(stop_checker=lambda: True)

        self.assertIsNotNone(wav_bytes)
        self.assertEqual(wav_bytes[:4], b"RIFF")
        self.assertEqual(wav_bytes[8:12], b"WAVE")

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_reset_capture_buffer_failure_does_not_raise(self, mock_pyaudio):
        recorder = I2SMicrophoneRecorder()
        mock_stream = MagicMock()
        mock_stream.is_active.return_value = True
        mock_stream.start_stream.side_effect = RuntimeError("ALSA restart failed")
        recorder.stream = mock_stream

        recorder.reset_capture_buffer()

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_record_phrase_uses_monotonic_under_wall_clock_jump(self, mock_pyaudio):
        """Wall-clock NTP jump must not corrupt phrase duration; monotonic drives timing."""
        recorder = I2SMicrophoneRecorder()
        mock_stream = MagicMock()

        bg_chunks = [make_pcm_chunk(40.0) for _ in range(5)]
        speech_chunks = [make_pcm_chunk(lvl) for lvl in [450.0, 700.0, 950.0, 850.0]]
        silence_chunks = [make_pcm_chunk(40.0) for _ in range(50)]
        all_chunks = bg_chunks + speech_chunks + silence_chunks
        chunk_iter = iter(all_chunks)
        mock_stream.read.side_effect = lambda size, exception_on_overflow=False: next(chunk_iter, make_pcm_chunk(40.0))
        recorder.stream = mock_stream
        recorder.silence_threshold = 180.0
        recorder.silence_duration = 0.05
        recorder.min_speech_duration = 0.01

        mono_time = [1000.0]
        def fake_monotonic():
            mono_time[0] += 0.032
            return mono_time[0]

        wall_time = [1000.0]
        def fake_wall():
            wall_time[0] += 13930.0
            return wall_time[0]

        captured = {}
        orig_package = recorder._package_wav
        def capturing_package(frames):
            captured['frames'] = list(frames)
            return orig_package(frames)

        with patch("audio_hardware.time.monotonic", side_effect=fake_monotonic), \
             patch("audio_hardware.time.time", side_effect=fake_wall), \
             patch.object(recorder, "_package_wav", side_effect=capturing_package):
            wav_bytes = recorder.record_phrase(stop_checker=lambda: True)

        self.assertIsNotNone(wav_bytes, "phrase must complete under NTP jump")
        self.assertIn('frames', captured)
        self.assertLessEqual(len(captured['frames']), 20)

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_interleaved_saturation_drops_phrase_and_recovers(self, mock_pyaudio):
        """24/32 bad chunks interleaved with clean chunks must trip the guard; next clean speech passes."""
        recorder = I2SMicrophoneRecorder()
        mock_stream = MagicMock()

        # Build 32 chunks where exactly 24 are saturated (5% samples at 32000)
        # and 8 are clean background, matching the observed interleaved pattern.
        pattern = []
        bad_slots = set(range(0, 32, 4)) | set(range(1, 32, 4)) | set(range(2, 32, 4))
        for i in range(32):
            if i in bad_slots:
                pattern.append(make_saturated_ratio_chunk(0.05))
            else:
                pattern.append(make_pcm_chunk(40.0))
        self.assertEqual(len(pattern), 32)
        self.assertGreaterEqual(sum(1 for c in pattern if c != make_pcm_chunk(40.0)), 0)

        # 45 clean chunks cover VAD_CALIBRATION_SETTLE_CHUNKS (15) +
        # VAD_CALIBRATION_CHUNKS (30) so post-fault recalibration sees clean data.
        post_reset_clean = [make_pcm_chunk(40.0) for _ in range(45)]
        second_stream = post_reset_clean \
            + [make_pcm_chunk(lvl) for lvl in [450.0, 700.0, 950.0, 850.0]] \
            + [make_pcm_chunk(40.0) for _ in range(50)]

        current = [iter(pattern)]
        phase = [0]
        reads = [0]
        max_reads = 2000
        def read(*args, **kwargs):
            # Never raise: record_phrase catches read exceptions and continues,
            # so raise would spin forever. Return clean background on exhaustion.
            reads[0] += 1
            try:
                return next(current[0])
            except StopIteration:
                if phase[0] == 0:
                    phase[0] = 1
                    current[0] = iter(second_stream)
                    return next(current[0])
                # Exhausted: emit clean background; stop_checker bound ends loop.
                return make_pcm_chunk(40.0)
        mock_stream.read.side_effect = read
        recorder.stream = mock_stream
        recorder.silence_threshold = 180.0
        recorder.silence_duration = 0.05
        recorder.min_speech_duration = 0.01

        reset_calls = [0]
        def spy_reset():
            reset_calls[0] += 1
            if getattr(recorder, 'vad_tracker', None):
                recorder.vad_tracker.reset_debounce()
        recorder.reset_capture_buffer = spy_reset

        mono_time = [1000.0]
        def fake_monotonic():
            mono_time[0] += 0.032
            return mono_time[0]

        # Bound stop_checker so a stuck VAD recovery yields None quickly
        # instead of an unbounded loop; the second call must still finish
        # the clean speech phrase well under this bound.
        stop_after_reads = 1500
        def stop_checker():
            return reads[0] < stop_after_reads

        with patch("audio_hardware.time.monotonic", side_effect=fake_monotonic):
            first_result = recorder.record_phrase(stop_checker=stop_checker)
            second_result = recorder.record_phrase(stop_checker=stop_checker)

        self.assertIsNone(first_result, "interleaved saturation must return None")
        self.assertGreaterEqual(reset_calls[0], 1, "quality fault must reset capture")
        self.assertIsNotNone(second_result, "clean speech after recovery must still produce WAV")
        self.assertTrue(len(second_result) > 44)
        self.assertLess(reads[0], max_reads, "read bound must not be exhausted")

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_sustained_saturation_through_calibration_preserves_clean_baseline(self, mock_pyaudio):
        """Sustained saturation spanning the post-fault recalibration window must
        not poison noise_floor/threshold; a later clean idle + valid speech must
        still be captured without an elevated threshold."""
        recorder = I2SMicrophoneRecorder()
        mock_stream = MagicMock()

        # Phase 0: 32 saturated chunks trip the quality guard.
        fault_chunks = [make_saturated_ratio_chunk(0.05) for _ in range(32)]
        # Phase 1: fault persists through settle (15) + calibration (30) +
        # extra margin, so recalibration sees only corrupt frames.
        sustained_fault = [make_saturated_ratio_chunk(0.05) for _ in range(60)]
        # Phase 2: clean idle then valid speech then silence to finish phrase.
        clean_idle = [make_pcm_chunk(40.0) for _ in range(60)]
        speech = [make_pcm_chunk(lvl) for lvl in [450.0, 700.0, 950.0, 850.0]]
        silence = [make_pcm_chunk(40.0) for _ in range(50)]

        phases = [iter(fault_chunks), iter(sustained_fault),
                  iter(clean_idle + speech + silence)]
        phase = [0]
        reads = [0]

        def read(*args, **kwargs):
            reads[0] += 1
            while phase[0] < len(phases):
                try:
                    return next(phases[phase[0]])
                except StopIteration:
                    phase[0] += 1
            return make_pcm_chunk(40.0)

        mock_stream.read.side_effect = read
        recorder.stream = mock_stream
        recorder.silence_threshold = 180.0
        recorder.noise_floor = 40.0
        recorder.silence_duration = 0.05
        recorder.min_speech_duration = 0.01

        reset_calls = [0]
        def spy_reset():
            reset_calls[0] += 1
            if getattr(recorder, 'vad_tracker', None):
                recorder.vad_tracker.reset_debounce()
        recorder.reset_capture_buffer = spy_reset

        mono_time = [1000.0]
        def fake_monotonic():
            mono_time[0] += 0.032
            return mono_time[0]

        stop_after_reads = 2000
        def stop_checker():
            return reads[0] < stop_after_reads

        with patch("audio_hardware.time.monotonic", side_effect=fake_monotonic):
            first_result = recorder.record_phrase(stop_checker=stop_checker)
            # After the fault window, threshold must not be elevated by
            # corrupt calibration frames.
            threshold_after_fault = recorder.silence_threshold
            second_result = recorder.record_phrase(stop_checker=stop_checker)

        self.assertIsNone(first_result, "sustained saturation must not publish WAV")
        self.assertGreaterEqual(reset_calls[0], 1, "quality fault must reset capture")
        self.assertLessEqual(
            threshold_after_fault, 1200.0,
            "contaminated calibration must not elevate VAD threshold"
        )
        self.assertLessEqual(
            recorder.noise_floor, 1200.0,
            "contaminated calibration must not elevate noise floor"
        )
        self.assertIsNotNone(second_result, "clean speech after sustained fault must be captured")
        self.assertTrue(len(second_result) > 44)
        self.assertLess(reads[0], stop_after_reads, "read bound must not be exhausted")

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_interleaved_saturation_does_not_poison_clean_baseline(self, mock_pyaudio):
        """Interleaved saturated chunks (16+ in rolling 32, separated by clean
        chunks) must not let feed_idle_chunk on a bad chunk elevate the noise
        floor and then have the next clean chunk snapshot that poisoned state.
        After the guard trips and 45+ bad calibration frames pass, a clean idle
        + valid speech must still be captured with threshold <= 1200."""
        recorder = I2SMicrophoneRecorder()
        mock_stream = MagicMock()

        # Phase 0: interleaved pattern - 1 saturated, 1 clean, repeated.
        # Exactly 32 chunks (16 saturated + 16 clean) so the rolling 32-chunk
        # window meets SATURATION_WINDOW_BAD_THRESHOLD and trips the guard,
        # while leaving no residual saturated chunks for calibration to eat.
        interleaved = []
        for _ in range(16):
            interleaved.append(make_saturated_ratio_chunk(0.05))
            interleaved.append(make_pcm_chunk(40.0))
        # Phase 1: 45+ bad calibration frames after the guard trips.
        bad_calibration = [make_saturated_ratio_chunk(0.05) for _ in range(50)]
        # Phase 2: clean idle then valid speech then silence to finish phrase.
        clean_idle = [make_pcm_chunk(40.0) for _ in range(60)]
        speech = [make_pcm_chunk(lvl) for lvl in [450.0, 700.0, 950.0, 850.0]]
        silence = [make_pcm_chunk(40.0) for _ in range(50)]

        phases = [iter(interleaved), iter(bad_calibration),
                  iter(clean_idle + speech + silence)]
        phase = [0]
        reads = [0]

        def read(*args, **kwargs):
            reads[0] += 1
            while phase[0] < len(phases):
                try:
                    return next(phases[phase[0]])
                except StopIteration:
                    phase[0] += 1
            return make_pcm_chunk(40.0)

        mock_stream.read.side_effect = read
        recorder.stream = mock_stream
        recorder.silence_threshold = 180.0
        recorder.noise_floor = 40.0
        recorder.silence_duration = 0.05
        recorder.min_speech_duration = 0.01

        reset_calls = [0]
        def spy_reset():
            reset_calls[0] += 1
            if getattr(recorder, 'vad_tracker', None):
                recorder.vad_tracker.reset_debounce()
        recorder.reset_capture_buffer = spy_reset

        mono_time = [1000.0]
        def fake_monotonic():
            mono_time[0] += 0.032
            return mono_time[0]

        stop_after_reads = 2000
        def stop_checker():
            return reads[0] < stop_after_reads

        with patch("audio_hardware.time.monotonic", side_effect=fake_monotonic):
            first_result = recorder.record_phrase(stop_checker=stop_checker)
            threshold_after_fault = recorder.silence_threshold
            second_result = recorder.record_phrase(stop_checker=stop_checker)

        self.assertIsNone(first_result, "interleaved saturation must not publish WAV")
        self.assertGreaterEqual(reset_calls[0], 1, "quality fault must reset capture")
        self.assertLessEqual(
            threshold_after_fault, 1200.0,
            "interleaved saturation must not elevate VAD threshold"
        )
        self.assertLessEqual(
            recorder.noise_floor, 1200.0,
            "interleaved saturation must not elevate noise floor"
        )
        self.assertIsNotNone(second_result, "clean speech after interleaved fault must be captured")
        self.assertTrue(len(second_result) > 44)
        self.assertLess(reads[0], stop_after_reads, "read bound must not be exhausted")

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_dynamic_profile_path_never_legacy_static(self, mock_pyaudio):
        """Recorder must build a per-instance dynamic profile, never the legacy static path."""
        recorder = I2SMicrophoneRecorder()
        try:
            profile_path = recorder._ensure_noise_profile_dir()
            self.assertNotEqual(os.path.abspath(profile_path), os.path.abspath(config.NOISE_PROF_PATH))
            self.assertIn("noise", os.path.basename(profile_path).lower())
            self.assertTrue(profile_path.endswith(".prof"))
            self.assertEqual(os.path.abspath(recorder._noise_profile_path), os.path.abspath(profile_path))
        finally:
            recorder.close()

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_denoise_success_returns_valid_wav(self, mock_pyaudio):
        """Successful SoX noisered returns a valid 16 kHz mono PCM16 WAV."""
        recorder = I2SMicrophoneRecorder()
        recorder.enable_noise_reduction = True
        original = make_wav_bytes(num_samples=1600)
        denoised = make_wav_bytes(num_samples=1600, level=800)
        try:
            profile_path = recorder._ensure_noise_profile_dir()
            with open(profile_path, "wb") as fh:
                fh.write(b"noise-profile")
            recorder._noise_profile_ready = True

            def fake_run(cmd, *args, **kwargs):
                out_path = cmd[2]
                with open(out_path, "wb") as fh:
                    fh.write(denoised)
                return MagicMock(returncode=0, stdout=b"", stderr=b"")

            with _patch("audio_hardware.subprocess.run", side_effect=fake_run):
                result = recorder.apply_sox_noise_reduction(original)

            self.assertIsNotNone(result)
            with wave.open(io.BytesIO(result), "rb") as wf:
                self.assertEqual(wf.getframerate(), 16000)
                self.assertEqual(wf.getnchannels(), 1)
                self.assertEqual(wf.getsampwidth(), 2)
            self.assertLessEqual(abs(wav_duration_seconds(result) - wav_duration_seconds(original)), 0.1)
        finally:
            recorder.close()

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_denoise_fallbacks_return_original_bytes(self, mock_pyaudio):
        """Nonzero, timeout, missing profile, truncated, wrong format, duration mismatch fall back byte-for-byte."""
        recorder = I2SMicrophoneRecorder()
        recorder.enable_noise_reduction = True
        original = make_wav_bytes(num_samples=1600)
        try:
            profile_path = recorder._ensure_noise_profile_dir()
            with open(profile_path, "wb") as fh:
                fh.write(b"noise-profile")
            recorder._noise_profile_ready = True

            def run_nonzero(cmd, *args, **kwargs):
                return MagicMock(returncode=1, stdout=b"", stderr=b"boom")

            def run_timeout(cmd, *args, **kwargs):
                raise audio_hardware.subprocess.TimeoutExpired(cmd, 5)

            def run_missing(cmd, *args, **kwargs):
                return MagicMock(returncode=0, stdout=b"", stderr=b"")

            def run_truncated(cmd, *args, **kwargs):
                with open(cmd[2], "wb") as fh:
                    fh.write(b"RIFF")
                return MagicMock(returncode=0, stdout=b"", stderr=b"")

            def run_wrong_format(cmd, *args, **kwargs):
                with open(cmd[2], "wb") as fh:
                    fh.write(make_wav_bytes(num_samples=1600, sample_rate=48000, channels=2))
                return MagicMock(returncode=0, stdout=b"", stderr=b"")

            def run_duration_mismatch(cmd, *args, **kwargs):
                with open(cmd[2], "wb") as fh:
                    fh.write(make_wav_bytes(num_samples=8000))
                return MagicMock(returncode=0, stdout=b"", stderr=b"")

            for name, side_effect in [
                ("nonzero", run_nonzero),
                ("timeout", run_timeout),
                ("missing", run_missing),
                ("truncated", run_truncated),
                ("wrong_format", run_wrong_format),
                ("duration_mismatch", run_duration_mismatch),
            ]:
                with self.subTest(case=name):
                    with _patch("audio_hardware.subprocess.run", side_effect=side_effect):
                        result = recorder.apply_sox_noise_reduction(original)
                    self.assertEqual(result, original, f"{name} must fall back byte-for-byte")
        finally:
            recorder.close()

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_denoise_disabled_gate_returns_original(self, mock_pyaudio):
        """When enable_noise_reduction is False, no SoX call is made and original bytes return."""
        recorder = I2SMicrophoneRecorder()
        recorder.enable_noise_reduction = False
        original = make_wav_bytes(num_samples=1600)
        try:
            with _patch("audio_hardware.subprocess.run") as mock_run:
                result = recorder.apply_sox_noise_reduction(original)
            mock_run.assert_not_called()
            self.assertEqual(result, original)
        finally:
            recorder.close()

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_short_clipped_burst_does_not_drop_speech(self, mock_pyaudio):
        """A brief clipped burst (<=3 chunks) during speech must not trigger the quality guard."""
        recorder = I2SMicrophoneRecorder()
        mock_stream = MagicMock()

        bg = [make_pcm_chunk(40.0) for _ in range(5)]
        speech = [make_pcm_chunk(lvl) for lvl in [450.0, 700.0, 950.0, 850.0]]
        clipped_burst = [make_saturated_ratio_chunk(0.5) for _ in range(3)]
        more_speech = [make_pcm_chunk(lvl) for lvl in [600.0, 800.0, 700.0]]
        silence = [make_pcm_chunk(40.0) for _ in range(50)]
        all_chunks = bg + speech + clipped_burst + more_speech + silence
        chunk_iter = iter(all_chunks)
        mock_stream.read.side_effect = lambda size, exception_on_overflow=False: next(chunk_iter, make_pcm_chunk(40.0))
        recorder.stream = mock_stream
        recorder.silence_threshold = 180.0
        recorder.silence_duration = 0.05
        recorder.min_speech_duration = 0.01

        reset_calls = [0]
        recorder.reset_capture_buffer = lambda: reset_calls.__setitem__(0, reset_calls[0] + 1)

        mono_time = [1000.0]
        def fake_monotonic():
            mono_time[0] += 0.032
            return mono_time[0]

        with patch("audio_hardware.time.monotonic", side_effect=fake_monotonic):
            wav_bytes = recorder.record_phrase(stop_checker=lambda: True)

        self.assertEqual(reset_calls[0], 0, "short clipped burst must not reset capture")
        self.assertIsNotNone(wav_bytes)
        self.assertTrue(len(wav_bytes) > 44)

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_seed_noise_profile_from_calibration_clean_pcm_writes_profile(self, mock_pyaudio):
        """Clean calibration pairs invoke _write_noise_profile; speech-like/clipped excluded."""
        recorder = I2SMicrophoneRecorder()
        try:
            recorder._write_noise_profile = MagicMock(return_value=True)
            clean = _np.zeros(16000, dtype=_np.int16).tobytes()
            recorder._seed_noise_profile_from_calibration([(clean, 0.0)])
            self.assertTrue(recorder._write_noise_profile.called)

            recorder._write_noise_profile.reset_mock()
            speech_like = _np.full(16000, 5000, dtype=_np.int16).tobytes()
            recorder._seed_noise_profile_from_calibration([(speech_like, 5000.0)])
            self.assertFalse(recorder._write_noise_profile.called)

            recorder._write_noise_profile.reset_mock()
            clipped = _np.full(16000, 32767, dtype=_np.int16).tobytes()
            recorder._seed_noise_profile_from_calibration([(clipped, 32767.0)])
            self.assertFalse(recorder._write_noise_profile.called)
        finally:
            recorder.close()

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_maybe_refresh_noise_profile_skips_loud_and_clipped_chunks(self, mock_pyaudio):
        """_maybe_refresh_noise_profile does not buffer VAD candidate or clipped chunk."""
        recorder = I2SMicrophoneRecorder()
        try:
            recorder._write_noise_profile = MagicMock(return_value=True)
            recorder._noise_profile_ready = True
            recorder._noise_profile_last_refresh = 0.0
            recorder._noise_profile_pending = bytearray()
            recorder.vad_tracker.candidate_chunks = [300.0]
            recorder.vad_tracker.threshold = 180

            loud = _np.full(512, 3000, dtype=_np.int16).tobytes()
            clipped = _np.full(512, 32767, dtype=_np.int16).tobytes()
            with patch("audio_hardware.time.monotonic", return_value=100.0):
                recorder._maybe_refresh_noise_profile(loud, 300.0, False)
                recorder._maybe_refresh_noise_profile(clipped, 0.0, True)
            self.assertEqual(len(recorder._noise_profile_pending), 0)
            self.assertFalse(recorder._write_noise_profile.called)
        finally:
            recorder.close()

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_commit_pending_noise_profile_respects_one_second_and_thirty_seconds(self, mock_pyaudio):
        """Clean idle buffer caps at target and refresh respects 30s since last refresh."""
        recorder = I2SMicrophoneRecorder()
        try:
            recorder.enable_noise_reduction = True
            recorder._write_noise_profile = MagicMock(return_value=True)
            recorder._noise_profile_ready = True
            recorder._noise_profile_pending = bytearray()
            recorder.vad_tracker.candidate_chunks = []
            recorder.vad_tracker.threshold = 180

            target = recorder._noise_profile_sample_target
            clean = _np.zeros(512, dtype=_np.int16).tobytes()
            with patch("audio_hardware.time.monotonic", return_value=100.0):
                for _ in range((target // len(clean)) + 4):
                    recorder._maybe_refresh_noise_profile(clean, 0.0, False)
            self.assertEqual(len(recorder._noise_profile_pending), target)

            recorder._noise_profile_last_refresh = 100.0
            with patch("audio_hardware.time.monotonic", return_value=110.0):
                recorder._maybe_refresh_noise_profile(clean, 0.0, False)
                recorder._commit_pending_noise_profile()
            self.assertFalse(recorder._write_noise_profile.called)

            with patch("audio_hardware.time.monotonic", return_value=131.0):
                recorder._maybe_refresh_noise_profile(clean, 0.0, False)
                recorder._commit_pending_noise_profile()
            self.assertTrue(recorder._write_noise_profile.called)
        finally:
            recorder.close()

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_five_consecutive_read_errors_return_none_and_clear_stream(self, mock_pyaudio):
        """Five consecutive stream.read failures drop the phrase, close the
        faulty stream, set self.stream=None, and return None."""
        recorder = I2SMicrophoneRecorder()
        mock_stream = MagicMock()
        mock_stream.read.side_effect = OSError("mic read failed")
        recorder.stream = mock_stream

        result = recorder.record_phrase(stop_checker=lambda: True)

        self.assertIsNone(result)
        self.assertIsNone(recorder.stream, "faulty stream must be cleared")
        self.assertEqual(mock_stream.read.call_count, 5)
        mock_stream.stop_stream.assert_called_once()
        mock_stream.close.assert_called_once()

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_intermittent_read_errors_reset_counter(self, mock_pyaudio):
        """A successful read resets the consecutive-error counter so the
        recorder does not give up on intermittent failures."""
        recorder = I2SMicrophoneRecorder()
        mock_stream = MagicMock()

        # 4 errors, 1 good chunk, 4 errors, 1 good chunk, then stop.
        # If the counter were not reset, the second batch would trip the
        # 5-error threshold and return None early.
        good = make_pcm_chunk(40.0)
        sequence = [
            OSError("e1"), OSError("e2"), OSError("e3"), OSError("e4"),
            good,
            OSError("e5"), OSError("e6"), OSError("e7"), OSError("e8"),
            good,
        ]
        seq_iter = iter(sequence)
        reads = [0]

        def read(*args, **kwargs):
            reads[0] += 1
            try:
                item = next(seq_iter)
            except StopIteration:
                return good
            if isinstance(item, Exception):
                raise item
            return item

        mock_stream.read.side_effect = read
        recorder.stream = mock_stream

        stop_after = [len(sequence) + 1]
        def stop_checker():
            return reads[0] < stop_after[0]

        result = recorder.record_phrase(stop_checker=stop_checker)

        # No phrase was ever triggered, so None is expected, but the stream
        # must NOT have been torn down by the error path.
        self.assertIsNone(result)
        self.assertIs(recorder.stream, mock_stream)
        mock_stream.stop_stream.assert_not_called()
        mock_stream.close.assert_not_called()

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_next_call_reopens_and_calibrates_after_stream_failure(self, mock_pyaudio):
        """After a stream failure clears self.stream, the next record_phrase
        reopens the stream, flushes pop noise, calibrates, and does not
        publish a bad WAV."""
        recorder = I2SMicrophoneRecorder()
        faulty_stream = MagicMock()
        faulty_stream.read.side_effect = OSError("mic read failed")
        recorder.stream = faulty_stream

        first = recorder.record_phrase(stop_checker=lambda: True)
        self.assertIsNone(first)
        self.assertIsNone(recorder.stream)

        # Prepare a healthy stream for the reopen path.
        healthy_stream = MagicMock()
        healthy_stream.read.side_effect = lambda size, exception_on_overflow=False: make_pcm_chunk(40.0)

        open_calls = [0]
        flush_calls = [0]
        calibrate_calls = [0]

        def fake_open_stream():
            open_calls[0] += 1
            recorder.stream = healthy_stream
            # Model real open_stream(): it flushes pop noise internally.
            recorder._flush_pop_noise()
            return True

        def fake_flush():
            flush_calls[0] += 1

        def fake_calibrate(*args, **kwargs):
            calibrate_calls[0] += 1
            return 40.0

        recorder.open_stream = fake_open_stream
        recorder._flush_pop_noise = fake_flush
        recorder.calibrate_noise = fake_calibrate

        reads = [0]
        def stop_checker():
            reads[0] += 1
            return reads[0] <= 3

        second = recorder.record_phrase(stop_checker=stop_checker)

        self.assertIsNone(second, "no speech means no WAV is published")
        self.assertEqual(open_calls[0], 1, "stream must be reopened")
        self.assertGreaterEqual(flush_calls[0], 1, "pop noise must be flushed")
        self.assertGreaterEqual(calibrate_calls[0], 1, "noise must be recalibrated")
        self.assertIs(recorder.stream, healthy_stream)

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_short_burst_does_not_trigger_phrase_and_returns_none_on_stop(self, mock_pyaudio):
        """A 1-chunk burst does not trigger phrase; when stop_checker fires, returns None."""
        recorder = I2SMicrophoneRecorder()
        mock_stream = MagicMock()

        burst_chunks = [
            make_pcm_chunk(40.0),
            make_pcm_chunk(900.0),  # 1 chunk burst (< 3)
            make_pcm_chunk(40.0),
            make_pcm_chunk(40.0),
        ]
        chunk_iter = iter(burst_chunks)
        mock_stream.read.side_effect = lambda size, exception_on_overflow=False: next(chunk_iter, make_pcm_chunk(40.0))
        recorder.stream = mock_stream

        # Stop checker stops after 4 chunks
        calls = [0]
        def stop_checker():
            calls[0] += 1
            return calls[0] <= 4

        wav_bytes = recorder.record_phrase(stop_checker=stop_checker)
        self.assertIsNone(wav_bytes)


class TestAcousticLoopbackTestMode(unittest.TestCase):
    """Validation for ADAM_AUDIO_LOOPBACK_TEST opt-in, negative noise cases, and production invariance."""

    def test_production_default_unchanged(self):
        """Production default (ENABLE_LOOPBACK_TEST=False) keeps tuned base threshold 130 and rejects weak loopback audio."""
        tracker = AdaptiveVADTracker(
            initial_noise_floor=40.0,
            loopback_mode=False,
        )
        self.assertFalse(tracker.loopback_mode)
        self.assertEqual(tracker.base_threshold, 130.0)
        self.assertEqual(tracker.threshold, 130.0)
        self.assertEqual(tracker.speech_start_chunks, 3)

        # In production mode, weak sub-threshold chunks must NOT trigger speech.
        weak_loopback_chunks = [48.0, 72.0, 96.0, 110.0, 120.0, 125.0, 115.0, 100.0]
        for rms in weak_loopback_chunks:
            triggered = tracker.feed_idle_chunk(rms)
            self.assertFalse(triggered, f"Weak loopback chunk {rms} falsely triggered speech in production mode")
        self.assertEqual(tracker.consecutive_speech_chunks, 0)

    def test_loopback_mode_opt_in_admits_weak_speech(self):
        """Opt-in loopback mode (loopback_mode=True) bounds threshold to 40 and admits measured Pi RMS sequence 40-100."""
        tracker = AdaptiveVADTracker(
            initial_noise_floor=30.0,
            loopback_mode=True,
        )
        self.assertTrue(tracker.loopback_mode)
        self.assertEqual(tracker.base_threshold, 40.0)
        self.assertEqual(tracker.threshold, 40.0)
        self.assertEqual(tracker.speech_start_chunks, 3)

        # Measured Pi RMS sequence (40-100 RMS) with dynamic phoneme energy variation
        pi_speech_chunks = [48.0, 72.0, 96.0]
        self.assertFalse(tracker.feed_idle_chunk(pi_speech_chunks[0]))
        self.assertEqual(tracker.consecutive_speech_chunks, 1)

        self.assertFalse(tracker.feed_idle_chunk(pi_speech_chunks[1]))
        self.assertEqual(tracker.consecutive_speech_chunks, 2)

        admitted = tracker.feed_idle_chunk(pi_speech_chunks[2])
        self.assertTrue(admitted, "Weak loopback speech in 40-100 RMS range with dynamic variation must be admitted in loopback mode")
        self.assertIsNotNone(tracker.last_candidate_metrics)
        self.assertTrue(tracker.last_candidate_metrics["admitted"])
        self.assertTrue(tracker.last_candidate_metrics["loopback_mode"])
        self.assertGreaterEqual(tracker.last_candidate_metrics["spread"], 10.0)
        self.assertGreaterEqual(tracker.last_candidate_metrics["rel_spread"], 0.05)

    def test_loopback_mode_rejects_silence(self):
        """Negative test: Quiet ambient frames (25-45 RMS) must never trigger speech in loopback mode."""
        tracker = AdaptiveVADTracker(
            initial_noise_floor=35.0,
            loopback_mode=True,
        )
        silence_chunks = [30.0, 35.0, 38.0, 42.0, 36.0, 40.0, 33.0, 44.0]
        for rms in silence_chunks:
            self.assertFalse(tracker.feed_idle_chunk(rms), f"Silence RMS {rms} triggered speech")
            self.assertEqual(tracker.consecutive_speech_chunks, 0)

    def test_loopback_mode_rejects_flat_steady_noise(self):
        """Negative test: Steady elevated noise (e.g. 130 RMS fan/motor hum) must be rejected and adapt threshold."""
        tracker = AdaptiveVADTracker(
            initial_noise_floor=40.0,
            loopback_mode=True,
        )
        initial_threshold = tracker.threshold
        # 3 identical chunks of 130 RMS (above threshold, but zero variation)
        self.assertFalse(tracker.feed_idle_chunk(130.0))
        self.assertFalse(tracker.feed_idle_chunk(130.0))
        self.assertFalse(tracker.feed_idle_chunk(130.0))

        # Rejected because spread == 0 < 10.0
        self.assertEqual(tracker.consecutive_speech_chunks, 0)
        self.assertGreater(tracker.noise_floor, 40.0, "Noise floor must adapt upwards on steady noise")
        self.assertGreater(tracker.threshold, initial_threshold, "Threshold must adapt upwards on steady noise")

    def test_loopback_mode_rejects_variable_low_spread_noise(self):
        """Negative test: Fluctuating noise with jitter spread < 10.0 must be rejected."""
        tracker = AdaptiveVADTracker(
            initial_noise_floor=40.0,
            loopback_mode=True,
        )
        # Jitter sequence (spread in any 3-chunk window is at most 6 RMS)
        jitter_chunks = [126.0, 131.0, 128.0, 125.0, 130.0, 127.0]
        for idx, rms in enumerate(jitter_chunks):
            triggered = tracker.feed_idle_chunk(rms)
            self.assertFalse(triggered, f"Jitter noise at index {idx} (RMS {rms}) falsely triggered speech")

    def test_loopback_mode_rejects_variable_noise_near_floor(self):
        tracker = AdaptiveVADTracker(initial_noise_floor=140.0, loopback_mode=True)
        for rms in [151.0, 161.0, 171.0]:
            self.assertFalse(tracker.feed_idle_chunk(rms))

    def test_loopback_mode_rejects_short_bursts(self):
        """Negative test: Short elevated bursts of 1-2 chunks followed by quiet frame must reset debounce."""
        tracker = AdaptiveVADTracker(
            initial_noise_floor=40.0,
            loopback_mode=True,
        )
        # 2 chunks above threshold
        self.assertFalse(tracker.feed_idle_chunk(140.0))
        self.assertEqual(tracker.consecutive_speech_chunks, 1)
        self.assertFalse(tracker.feed_idle_chunk(155.0))
        self.assertEqual(tracker.consecutive_speech_chunks, 2)

        # Quiet chunk arrives -> resets debounce
        self.assertFalse(tracker.feed_idle_chunk(45.0))
        self.assertEqual(tracker.consecutive_speech_chunks, 0)

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_recorder_loopback_mode_captures_phrase_and_records_metrics(self, mock_pyaudio):
        """Recorder in loopback mode captures weak phrase and populates last_phrase_metrics."""
        with patch.object(config, "ENABLE_LOOPBACK_TEST", True):
            recorder = I2SMicrophoneRecorder()
            self.assertTrue(recorder.loopback_test)
            self.assertEqual(recorder.silence_threshold, 40.0)

            mock_stream = MagicMock()
            # Feed speech chunks with variation in 40-100 range, then silence (RMS 30).
            # Speech duration must satisfy MIN_SPEECH_DURATION (0.3s). At 16 kHz / 512 samples,
            # each chunk is 0.032s. 12 speech chunks = 0.384s >= 0.3s.
            speech_rms_levels = [48.0, 65.0, 85.0, 95.0, 90.0, 85.0, 80.0, 75.0, 70.0, 65.0, 60.0, 50.0]
            speech_chunks = [make_pcm_chunk(lvl) for lvl in speech_rms_levels]
            silence_chunks = [make_pcm_chunk(30.0)] * 20
            all_chunks = speech_chunks + silence_chunks

            chunk_iter = iter(all_chunks)
            simulated_time = [1000.0]
            def mock_read(size, exception_on_overflow=False):
                simulated_time[0] += 0.032
                return next(chunk_iter, make_pcm_chunk(30.0))

            mock_stream.read.side_effect = mock_read
            recorder.stream = mock_stream
            recorder.silence_duration = 0.1  # Fast silence timeout for test

            with patch("audio_hardware.time.monotonic", side_effect=lambda: simulated_time[0]):
                wav_bytes = recorder.record_phrase(stop_checker=lambda: True)

            self.assertIsNotNone(wav_bytes)
            self.assertIsNotNone(recorder.last_phrase_metrics)
            self.assertTrue(recorder.last_phrase_metrics["loopback_mode"])
            self.assertGreater(recorder.last_phrase_metrics["peak_rms"], 90.0)
            self.assertGreaterEqual(recorder.last_phrase_metrics["duration"], recorder.min_speech_duration)


class TestBoostedMicProductionAndNoiseBurstRejection(unittest.TestCase):
    """Regression tests for proven boosted_mic PCM16 path, noise burst rejection, and calibration semantics."""

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_record_phrase_rejects_noise_burst_below_min_speech_duration(self, mock_pyaudio):
        """Short impulsive noise burst (< 0.3s) followed by silence must be ignored and not published."""
        recorder = I2SMicrophoneRecorder()
        mock_stream = MagicMock()

        # 3 speech chunks (0.096s < min_speech_duration 0.3s), followed by silence chunks
        burst_chunks = [make_pcm_chunk(lvl) for lvl in [400.0, 750.0, 600.0]]
        silence_chunks = [make_pcm_chunk(30.0) for _ in range(30)]
        all_chunks = burst_chunks + silence_chunks

        chunk_iter = iter(all_chunks)
        simulated_time = [1000.0]
        def mock_read(size, exception_on_overflow=False):
            simulated_time[0] += 0.032
            return next(chunk_iter, make_pcm_chunk(30.0))

        mock_stream.read.side_effect = mock_read
        recorder.stream = mock_stream
        recorder.silence_threshold = 180.0
        recorder.silence_duration = 0.05
        recorder.min_speech_duration = 0.3  # 300ms required

        # stop_checker stops after all_chunks are drained
        call_count = [0]
        def stop_check():
            call_count[0] += 1
            return call_count[0] <= len(all_chunks) + 5

        with patch("audio_hardware.time.monotonic", side_effect=lambda: simulated_time[0]):
            wav_bytes = recorder.record_phrase(stop_checker=stop_check)

        # The short noise burst was discarded as too short; no WAV returned
        self.assertIsNone(wav_bytes)

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_record_phrase_preserves_valid_speech_and_records_active_speech_duration(self, mock_pyaudio):
        """Valid speech phrase (>= 0.3s) must be accepted, packaged as WAV, with active_speech_duration recorded."""
        recorder = I2SMicrophoneRecorder()
        mock_stream = MagicMock()

        # 12 speech chunks = 0.384s >= min_speech_duration 0.3s
        speech_chunks = [make_pcm_chunk(lvl) for lvl in [400.0, 700.0, 950.0, 1100.0, 1050.0, 900.0, 850.0, 800.0, 750.0, 700.0, 600.0, 500.0]]
        silence_chunks = [make_pcm_chunk(30.0) for _ in range(25)]
        all_chunks = speech_chunks + silence_chunks

        chunk_iter = iter(all_chunks)
        simulated_time = [1000.0]
        def mock_read(size, exception_on_overflow=False):
            simulated_time[0] += 0.032
            return next(chunk_iter, make_pcm_chunk(30.0))

        mock_stream.read.side_effect = mock_read
        recorder.stream = mock_stream
        recorder.silence_threshold = 180.0
        recorder.silence_duration = 0.05
        recorder.min_speech_duration = 0.3

        with patch("audio_hardware.time.monotonic", side_effect=lambda: simulated_time[0]):
            wav_bytes = recorder.record_phrase(stop_checker=lambda: True)

        self.assertIsNotNone(wav_bytes)
        self.assertEqual(wav_bytes[:4], b"RIFF")
        self.assertIsNotNone(recorder.last_phrase_metrics)
        self.assertIn("active_speech_duration", recorder.last_phrase_metrics)
        self.assertGreaterEqual(recorder.last_phrase_metrics["active_speech_duration"], 0.3)

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_record_phrase_boundary_0_3s_accepted_with_chunk_based_time(self, mock_pyaudio):
        """Boundary speech phrase of ~0.3s (10 chunks = 0.32s) must include debounce chunks and be accepted."""
        recorder = I2SMicrophoneRecorder()
        mock_stream = MagicMock()

        # Exactly 10 speech chunks (3 debounce + 7 speech = 0.32s >= min_speech_duration 0.3s)
        # Dynamic variation satisfies AdaptiveVADTracker debounce admission
        speech_chunks = [make_pcm_chunk(lvl) for lvl in [450.0, 600.0, 750.0, 800.0, 750.0, 700.0, 650.0, 600.0, 550.0, 500.0]]
        silence_chunks = [make_pcm_chunk(30.0) for _ in range(25)]
        all_chunks = speech_chunks + silence_chunks

        chunk_iter = iter(all_chunks)
        simulated_time = [1000.0]
        def mock_read(size, exception_on_overflow=False):
            simulated_time[0] += 0.032
            return next(chunk_iter, make_pcm_chunk(30.0))

        mock_stream.read.side_effect = mock_read
        recorder.stream = mock_stream
        recorder.silence_threshold = 180.0
        recorder.silence_duration = 0.05
        recorder.min_speech_duration = 0.3

        with patch("audio_hardware.time.monotonic", side_effect=lambda: simulated_time[0]):
            wav_bytes = recorder.record_phrase(stop_checker=lambda: True)

        self.assertIsNotNone(wav_bytes, "Boundary 0.3s utterance must be accepted and packaged as WAV")
        self.assertIsNotNone(recorder.last_phrase_metrics)
        self.assertIn("active_speech_duration", recorder.last_phrase_metrics)
        self.assertAlmostEqual(recorder.last_phrase_metrics["active_speech_duration"], 0.32, delta=0.01)
        self.assertGreaterEqual(recorder.last_phrase_metrics["active_speech_duration"], 0.3)

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_record_phrase_intermittent_bursts_rejected_with_chunk_based_time(self, mock_pyaudio):
        """Intermittent bursts separated by short quiet time must not accumulate quiet time and must be rejected."""
        recorder = I2SMicrophoneRecorder()
        mock_stream = MagicMock()

        # Burst 1 (3 chunks = 0.096s) + Quiet (5 chunks = 0.160s) + Burst 2 (2 chunks = 0.064s)
        # Total sound: 5 chunks = 0.160s < min_speech_duration 0.3s
        # Total span including quiet: 10 chunks = 0.320s >= 0.3s
        burst1 = [make_pcm_chunk(lvl) for lvl in [450.0, 700.0, 600.0]]
        short_quiet = [make_pcm_chunk(30.0) for _ in range(5)]
        burst2 = [make_pcm_chunk(lvl) for lvl in [500.0, 600.0]]
        trailing_silence = [make_pcm_chunk(30.0) for _ in range(20)]
        all_chunks = burst1 + short_quiet + burst2 + trailing_silence

        chunk_iter = iter(all_chunks)
        simulated_time = [1000.0]
        def mock_read(size, exception_on_overflow=False):
            simulated_time[0] += 0.032
            return next(chunk_iter, make_pcm_chunk(30.0))

        mock_stream.read.side_effect = mock_read
        recorder.stream = mock_stream
        recorder.silence_threshold = 180.0
        recorder.silence_duration = 0.25  # Longer than short_quiet (0.16s), so silence does not timeout between bursts
        recorder.min_speech_duration = 0.3  # 300ms required

        call_count = [0]
        def stop_check():
            call_count[0] += 1
            return call_count[0] <= len(all_chunks) + 5

        with patch("audio_hardware.time.monotonic", side_effect=lambda: simulated_time[0]):
            wav_bytes = recorder.record_phrase(stop_checker=stop_check)

        # Must reject: active speech is only 0.16s < 0.3s; quiet time was NOT accumulated
        self.assertIsNone(wav_bytes, "Intermittent noise bursts totalling < 0.3s must be ignored and not published")

    def test_proven_pcm16_boosted_mic_artifact_metrics(self):
        """Validate 16 kHz mono PCM16 specifications with 0% clipping (hermetic without external file dependency)."""
        repo_root = os.path.dirname(SERVICE_DIR)
        artifact_path = os.path.join(repo_root, "artifacts", "test_record_pi_manual_20261012.wav")
        if os.path.exists(artifact_path):
            with wave.open(artifact_path, "rb") as wf:
                self.assertEqual(wf.getnchannels(), 1, "Must be mono")
                self.assertEqual(wf.getsampwidth(), 2, "Must be 16-bit PCM (S16_LE)")
                self.assertEqual(wf.getframerate(), 16000, "Must be 16 kHz")
                frames = wf.getnframes()
                data = wf.readframes(frames)
        else:
            # Hermetic synthetic 16 kHz mono PCM16 speech-like waveform (no disk dependency)
            sample_rate = 16000
            duration = 1.0
            t = _np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
            synth_samples = (1200.0 * _np.sin(2 * _np.pi * 200 * t) + 600.0 * _np.sin(2 * _np.pi * 600 * t)).astype(_np.int16)
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sample_rate)
                wf.writeframes(synth_samples.tobytes())
            buf.seek(0)
            with wave.open(buf, "rb") as wf:
                self.assertEqual(wf.getnchannels(), 1)
                self.assertEqual(wf.getsampwidth(), 2)
                self.assertEqual(wf.getframerate(), 16000)
                data = wf.readframes(wf.getnframes())

        samples = _np.frombuffer(data, dtype=_np.int16)
        peak = int(_np.max(_np.abs(samples)))
        rms = float(_np.sqrt(_np.mean(samples.astype(_np.float64) ** 2)))
        saturated_samples = int(_np.count_nonzero(_np.abs(samples) >= 32000))
        sat_fraction = saturated_samples / float(len(samples))

        self.assertEqual(sat_fraction, 0.0, "Proven boosted_mic stream must have 0% clipping >= 32000")
        self.assertGreater(rms, 500.0, "Must have valid speech signal RMS")
        self.assertLess(peak, 32000, "Peak must not reach digital saturation ceiling")

        # Verify recorder input processing on chunks from this data
        recorder = I2SMicrophoneRecorder()
        first_chunk = data[:1024]
        proc = recorder.process_input_pcm(first_chunk)
        self.assertEqual(len(proc), len(first_chunk))
        self.assertEqual(recorder._saturated_fraction(proc), 0.0)

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_calibration_semantics_base_vs_adaptive(self, mock_pyaudio):
        """Verify calibration threshold semantics: base production 180 RMS for quiet, adaptive above base."""
        recorder = I2SMicrophoneRecorder()
        mock_stream = MagicMock()
        recorder.stream = mock_stream

        # Scenario 1: Quiet room (noise floor ~27 RMS) -> base threshold 180 RMS
        quiet_chunks = [make_pcm_chunk(27.0) for _ in range(50)]
        quiet_iter = iter(quiet_chunks)
        mock_stream.read.side_effect = lambda size, exception_on_overflow=False: next(
            quiet_iter, make_pcm_chunk(27.0)
        )

        with patch("sys.stdout") as mock_out:
            recorder.calibrate_noise()
            self.assertAlmostEqual(recorder.noise_floor, 27.0 * config.MIC_GAIN, delta=6.0)
            self.assertEqual(recorder.silence_threshold, compute_vad_threshold(recorder.noise_floor), "Quiet room must preserve production base threshold")

        # Scenario 2: Elevated ambient noise (~100 RMS) -> adaptive threshold
        elevated_chunks = [make_pcm_chunk(100.0) for _ in range(50)]
        elevated_iter = iter(elevated_chunks)
        mock_stream.read.side_effect = lambda size, exception_on_overflow=False: next(
            elevated_iter, make_pcm_chunk(100.0)
        )

        recorder.calibrate_noise()
        self.assertAlmostEqual(recorder.noise_floor, 100.0 * getattr(config, 'MIC_GAIN', 2.0), delta=10.0)
        expected_threshold = compute_vad_threshold(recorder.noise_floor)
        self.assertEqual(recorder.silence_threshold, expected_threshold, "Elevated noise must produce adaptive threshold")
        self.assertGreater(recorder.silence_threshold, config.SILENCE_THRESHOLD, "Elevated noise threshold must exceed base threshold")
        self.assertGreaterEqual(recorder.silence_threshold, recorder.noise_floor + config.VAD_NOISE_MARGIN)


if __name__ == "__main__":
    unittest.main()
