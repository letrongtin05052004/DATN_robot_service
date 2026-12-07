import io
import json
import os
import sys
import unittest
import wave
from unittest.mock import MagicMock, patch

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import audio_hardware
import config
import main as audio_main


def make_pcm_chunk(rms_target: float, n_samples: int = 512) -> bytes:
    t = np.arange(n_samples, dtype=np.float32)
    amp = rms_target * np.sqrt(2.0)
    wave_data = np.clip(amp * np.sin(2.0 * np.pi * 440.0 * t / 16000.0), -32767, 32767)
    return wave_data.astype(np.int16).tobytes()


class TestAudioServiceLatencyOptimizations(unittest.TestCase):
    @patch("audio_hardware.pyaudio.PyAudio")
    def test_idle_uses_shorter_silence_duration_than_active(self, mock_pyaudio):
        def run_with_conv_state(conv_state):
            recorder = audio_hardware.I2SMicrophoneRecorder()
            recorder.enable_noise_reduction = False
            recorder.silence_threshold = 130
            recorder.noise_floor = 20.0
            recorder.vad_tracker.noise_floor = 20.0
            recorder.vad_tracker.threshold = 130.0
            recorder.silence_duration = 2.2
            recorder.idle_silence_duration = 1.0
            recorder.min_speech_duration = 0.20
            recorder._conversation_active_provider = lambda: conv_state
            mock_stream = MagicMock()
            recorder.stream = mock_stream

            simulated_time = [100.0]
            chunk_duration = 512 / 16000.0
            bg = [make_pcm_chunk(40.0) for _ in range(5)]
            speech_levels = [450.0, 700.0, 950.0, 850.0] + [800.0, 900.0] * 10
            speech = [make_pcm_chunk(lvl) for lvl in speech_levels]
            silence = [make_pcm_chunk(40.0) for _ in range(90)]
            all_chunks = bg + speech + silence
            idx = [0]

            def mock_read(size, exception_on_overflow=False):
                simulated_time[0] += chunk_duration
                i = idx[0]
                idx[0] += 1
                return all_chunks[i] if i < len(all_chunks) else make_pcm_chunk(40.0)

            mock_stream.read.side_effect = mock_read
            with patch("audio_hardware.time.monotonic", side_effect=lambda: simulated_time[0]):
                wav_bytes = recorder.record_phrase(stop_checker=lambda: idx[0] < len(all_chunks) + 10)
            return wav_bytes, recorder.last_phrase_metrics

        idle_wav, idle_metrics = run_with_conv_state(False)
        active_wav, active_metrics = run_with_conv_state(True)

        self.assertIsNotNone(idle_wav)
        self.assertIsNotNone(active_wav)
        # IDLE stops ~1.0s after speech ends; ACTIVE waits ~2.2s
        self.assertLess(idle_metrics["duration"], 2.0)
        self.assertGreater(active_metrics["duration"], 2.7)
        self.assertGreater(active_metrics["trimmed_frames"], 0)

    def test_control_command_updates_conversation_active(self):
        audio_main._CONVERSATION_ACTIVE = None
        client = MagicMock()
        audio_main.handle_audio_control_command(
            client, json.dumps({"cmd": "conversation_active", "value": False}).encode("utf-8")
        )
        self.assertFalse(audio_main._CONVERSATION_ACTIVE)
        audio_main.handle_audio_control_command(
            client, json.dumps({"cmd": "conversation_active", "value": True}).encode("utf-8")
        )
        self.assertTrue(audio_main._CONVERSATION_ACTIVE)

    def test_speaker_player_caches_decoded_wav_and_skips_second_ffmpeg(self):
        player = audio_hardware.I2SSpeakerPlayer()
        # Minimal valid MP3 header (ID3) so probe_audio_format returns "mp3"
        fake_mp3 = b"ID3" + b"\x00" * 128

        # Build valid 48kHz stereo WAV bytes for fake ffmpeg output
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(48000)
            wf.writeframes(b"\x00\x00" * 480)
        fake_wav = buf.getvalue()

        ffmpeg_calls = []

        def fake_run(cmd, *args, **kwargs):
            if cmd and cmd[0] == "ffmpeg":
                ffmpeg_calls.append(cmd)
                out_path = cmd[-1]
                with open(out_path, "wb") as f:
                    f.write(fake_wav)
            res = MagicMock()
            res.returncode = 0
            res.stderr = b""
            return res

        with patch("audio_hardware.subprocess.run", side_effect=fake_run):
            ok1 = player.play_audio_bytes(fake_mp3)
            ok2 = player.play_audio_bytes(fake_mp3)

        self.assertTrue(ok1)
        self.assertTrue(ok2)
        self.assertEqual(len(ffmpeg_calls), 1, "Second play of identical audio must reuse decoded WAV cache")


if __name__ == "__main__":
    unittest.main()
