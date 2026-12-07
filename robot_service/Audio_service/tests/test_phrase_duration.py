# Focused phrase duration tests: speech > 15s + tail captured in single WAV, capped at 30s

import io
import os
import sys
import unittest
import wave
from unittest.mock import MagicMock, patch

TEST_DIR = os.path.dirname(os.path.abspath(__file__))
SERVICE_DIR = os.path.dirname(TEST_DIR)
if SERVICE_DIR not in sys.path:
    sys.path.insert(0, SERVICE_DIR)

from audio_hardware import I2SMicrophoneRecorder
from tests.test_adaptive_vad import make_pcm_chunk


class TestPhraseDurationCeiling(unittest.TestCase):
    def _create_recorder(self):
        with patch("audio_hardware.pyaudio.PyAudio"):
            recorder = I2SMicrophoneRecorder()
        mock_stream = MagicMock()
        recorder.stream = mock_stream
        recorder.silence_threshold = 180.0
        recorder.silence_duration = 2.2
        recorder.min_speech_duration = 0.3
        return recorder, mock_stream

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_speech_over_15s_and_tail_captured_as_single_wav(self, mock_pyaudio):
        """Speech lasting 18s (> 15s) is captured as a single WAV, not split into 15s + tail."""
        recorder, mock_stream = self._create_recorder()

        simulated_time = [100.0]
        chunk_duration = 512 / 16000.0  # 0.032s per chunk

        bg = [make_pcm_chunk(40.0) for _ in range(5)]
        # 564 speech chunks = 18.048s (> 15s)
        speech_levels = [450.0, 700.0, 950.0, 850.0] + [800.0, 900.0] * 280
        speech = [make_pcm_chunk(lvl) for lvl in speech_levels]
        # 75 silence chunks = 2.4s (> 2.2s silence_duration)
        silence = [make_pcm_chunk(40.0) for _ in range(75)]
        chunks = bg + speech + silence
        chunk_iter = iter(chunks)

        def mock_read(size, exception_on_overflow=False):
            simulated_time[0] += chunk_duration
            return next(chunk_iter, make_pcm_chunk(40.0))

        mock_stream.read.side_effect = mock_read

        with patch("audio_hardware.time.monotonic", side_effect=lambda: simulated_time[0]):
            wav_bytes = recorder.record_phrase(stop_checker=lambda: True)

        self.assertIsNotNone(wav_bytes)
        self.assertEqual(wav_bytes[:4], b"RIFF")

        # Decode actual WAV to verify genuine audio content and length
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            decoded_duration = wf.getnframes() / float(wf.getframerate())

        metrics = recorder.last_phrase_metrics
        # Full speech (18.0s) + silence (2.2s) captured in single WAV
        self.assertGreaterEqual(metrics["active_speech_duration"], 17.8)
        self.assertGreaterEqual(decoded_duration, 18.0)
        self.assertLessEqual(decoded_duration, 25.0)

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_speech_over_30s_still_capped_at_30s(self, mock_pyaudio):
        """Continuous speech exceeding 30s is bounded and capped at MAX_SPEECH_DURATION = 30s."""
        recorder, mock_stream = self._create_recorder()

        simulated_time = [100.0]
        chunk_duration = 512 / 16000.0

        bg = [make_pcm_chunk(40.0) for _ in range(5)]
        # 1050 speech chunks = ~33.6s (> 30s)
        speech_levels = [450.0, 700.0, 950.0, 850.0] + [800.0, 900.0] * 523
        speech = [make_pcm_chunk(lvl) for lvl in speech_levels]
        chunks = bg + speech
        chunk_iter = iter(chunks)

        def mock_read(size, exception_on_overflow=False):
            simulated_time[0] += chunk_duration
            return next(chunk_iter, make_pcm_chunk(800.0))

        mock_stream.read.side_effect = mock_read

        with patch("audio_hardware.time.monotonic", side_effect=lambda: simulated_time[0]):
            wav_bytes = recorder.record_phrase(stop_checker=lambda: True)

        self.assertIsNotNone(wav_bytes)

        # Decode actual WAV to verify duration capped at ~30s
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            decoded_duration = wf.getnframes() / float(wf.getframerate())

        metrics = recorder.last_phrase_metrics
        self.assertEqual(metrics["duration"], 30.0)
        self.assertGreaterEqual(metrics["active_speech_duration"], 29.8)
        self.assertLessEqual(decoded_duration, 30.6)

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_short_silence_duration_behavior_unchanged(self, mock_pyaudio):
        """Standard silence after speech stops phrase normally without waiting for 30s."""
        recorder, mock_stream = self._create_recorder()

        simulated_time = [100.0]
        chunk_duration = 512 / 16000.0

        bg = [make_pcm_chunk(40.0) for _ in range(5)]
        # 100 speech chunks = 3.2s
        speech_levels = [450.0, 700.0, 950.0, 850.0] + [800.0, 900.0] * 48
        speech = [make_pcm_chunk(lvl) for lvl in speech_levels]
        # 75 silence chunks = 2.4s (> 2.2s silence_duration)
        silence = [make_pcm_chunk(40.0) for _ in range(75)]
        chunks = bg + speech + silence
        chunk_iter = iter(chunks)

        def mock_read(size, exception_on_overflow=False):
            simulated_time[0] += chunk_duration
            return next(chunk_iter, make_pcm_chunk(40.0))

        mock_stream.read.side_effect = mock_read

        with patch("audio_hardware.time.monotonic", side_effect=lambda: simulated_time[0]):
            wav_bytes = recorder.record_phrase(stop_checker=lambda: True)

        self.assertIsNotNone(wav_bytes)

        # Decode actual WAV to verify short duration
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            decoded_duration = wf.getnframes() / float(wf.getframerate())

        metrics = recorder.last_phrase_metrics
        self.assertLess(metrics["active_speech_duration"], 4.0)
        self.assertGreaterEqual(metrics["duration"], 5.0)
        self.assertLessEqual(metrics["duration"], 6.5)
        # Trailing silence is trimmed to ~0.3s while all active speech is preserved.
        self.assertGreaterEqual(decoded_duration, metrics["active_speech_duration"])
        self.assertLess(decoded_duration, metrics["duration"])

    @patch("audio_hardware.pyaudio.PyAudio")
    def test_stop_checker_cancels_cleanly(self, mock_pyaudio):
        """stop_checker returning False aborts recording cleanly and returns None."""
        recorder, _ = self._create_recorder()
        result = recorder.record_phrase(stop_checker=lambda: False)
        self.assertIsNone(result)
