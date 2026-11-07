import os
import sys
import unittest
from unittest.mock import patch, MagicMock
import tempfile
import subprocess
import threading
import time

# Ensure Audio_service is in sys.path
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

try:
    import paho.mqtt.client
except ImportError:
    paho_mock = MagicMock()
    sys.modules["paho"] = paho_mock
    sys.modules["paho.mqtt"] = paho_mock.mqtt
    sys.modules["paho.mqtt.client"] = paho_mock.mqtt.client

import config
import audio_hardware
from audio_hardware import I2SSpeakerPlayer
import main


class TestSpeakerPlayback(unittest.TestCase):
    def setUp(self):
        import queue
        main.playback_queue = queue.Queue(maxsize=50)
        main.playback_active.clear()
        main.running = True
        self.player = I2SSpeakerPlayer()
        self.player.retry_delay = 0.001  # speed up test retries
        self.valid_wav = b"RIFF" + (36).to_bytes(4, "little") + b"WAVEfmt " + b"\x00" * 20
        self.valid_mp3_id3 = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x64" + b"\x00" * 30
        self.valid_mp3_sync = b"\xff\xfb\x90\x64" + b"\x00" * 40
        self.corrupt_bytes = b"NOT_AUDIO_DATA_AT_ALL_1234567890"

    def tearDown(self):
        main.running = False
        main.playback_active.clear()


    def test_probe_audio_format(self):
        self.assertEqual(I2SSpeakerPlayer.probe_audio_format(self.valid_wav), "wav")
        self.assertEqual(I2SSpeakerPlayer.probe_audio_format(self.valid_mp3_id3), "mp3")
        self.assertEqual(I2SSpeakerPlayer.probe_audio_format(self.valid_mp3_sync), "mp3")
        self.assertEqual(I2SSpeakerPlayer.probe_audio_format(self.corrupt_bytes), "unknown")
        self.assertEqual(I2SSpeakerPlayer.probe_audio_format(b""), "unknown")
        self.assertEqual(I2SSpeakerPlayer.probe_audio_format(b"RIF"), "unknown")

    def test_native_cancel_terminates_and_reaps_child(self):
        cancel = threading.Event()
        timer = threading.Timer(0.15, cancel.set)
        timer.start()
        started = time.monotonic()
        result = self.player._run_cancellable_aplay(
            [sys.executable, '-c', 'import time; time.sleep(10)'], cancel)
        timer.join(timeout=1)
        self.assertLess(time.monotonic()-started, 2)
        self.assertIsNotNone(result.returncode)
        self.assertNotEqual(result.returncode, 0)

    def test_cancel_before_decode_never_spawns_process(self):
        self.player.cancel_event = threading.Event()
        self.player.cancel_event.set()
        with patch('subprocess.run') as run, patch('subprocess.Popen') as popen:
            self.assertFalse(self.player.play_audio_bytes(self.valid_wav))
        run.assert_not_called()
        popen.assert_not_called()

    @patch("subprocess.run")
    def test_play_valid_wav_success(self, mock_run):
        def side_effect(cmd, *args, **kwargs):
            if cmd[0] == "ffmpeg":
                out_path = cmd[-1]
                with open(out_path, "wb") as f:
                    f.write(b"RIFF" + b"\x00" * 100)
                return subprocess.CompletedProcess(args=cmd, returncode=0, stdout=b"", stderr=b"")
            elif cmd[0] == "aplay":
                return subprocess.CompletedProcess(args=cmd, returncode=0, stdout=b"", stderr=b"")
            raise ValueError(f"Unexpected command: {cmd}")

        mock_run.side_effect = side_effect
        result = self.player.play_audio_bytes(self.valid_wav)

        self.assertTrue(result)
        self.assertEqual(mock_run.call_count, 2)
        # First call is ffmpeg, second is aplay
        self.assertEqual(mock_run.call_args_list[0][0][0][0], "ffmpeg")
        self.assertEqual(mock_run.call_args_list[1][0][0][0], "aplay")

    @patch("subprocess.run")
    def test_play_valid_mp3_success(self, mock_run):
        def side_effect(cmd, *args, **kwargs):
            if cmd[0] == "ffmpeg":
                out_path = cmd[-1]
                with open(out_path, "wb") as f:
                    f.write(b"RIFF" + b"\x00" * 100)
                return subprocess.CompletedProcess(args=cmd, returncode=0, stdout=b"", stderr=b"")
            elif cmd[0] == "aplay":
                return subprocess.CompletedProcess(args=cmd, returncode=0, stdout=b"", stderr=b"")
            raise ValueError(f"Unexpected command: {cmd}")

        mock_run.side_effect = side_effect
        result = self.player.play_audio_bytes(self.valid_mp3_id3)

        self.assertTrue(result)
        self.assertEqual(mock_run.call_count, 2)
        self.assertEqual(mock_run.call_args_list[0][0][0][0], "ffmpeg")
        self.assertEqual(mock_run.call_args_list[1][0][0][0], "aplay")

    @patch("subprocess.run")
    def test_corrupt_payload_rejected_without_subprocess(self, mock_run):
        result = self.player.play_audio_bytes(self.corrupt_bytes)
        self.assertFalse(result)
        mock_run.assert_not_called()

        result_empty = self.player.play_audio_bytes(b"")
        self.assertFalse(result_empty)
        mock_run.assert_not_called()

    @patch("subprocess.run")
    def test_playback_start_callback_called_once_before_aplay(self, mock_run):
        import wave as _wave

        def side_effect(cmd, *args, **kwargs):
            if cmd[0] == "ffmpeg":
                out_path = cmd[-1]
                with _wave.open(out_path, "wb") as wf:
                    wf.setnchannels(2)
                    wf.setsampwidth(2)
                    wf.setframerate(48000)
                    wf.writeframes(b"\x00\x00\x00\x00" * 48000)
                return subprocess.CompletedProcess(args=cmd, returncode=0, stdout=b"", stderr=b"")
            elif cmd[0] == "aplay":
                return subprocess.CompletedProcess(args=cmd, returncode=0, stdout=b"", stderr=b"")
            raise ValueError(f"Unexpected command: {cmd}")

        mock_run.side_effect = side_effect
        calls = []
        result = self.player.play_audio_bytes(
            self.valid_wav, on_playback_start=lambda d: calls.append(d)
        )

        self.assertTrue(result)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0], 1000)
        # callback must fire before aplay
        self.assertEqual(mock_run.call_args_list[0][0][0][0], "ffmpeg")
        self.assertEqual(mock_run.call_args_list[1][0][0][0], "aplay")

    @patch("subprocess.run")
    def test_playback_start_callback_not_called_on_decode_failure(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=["ffmpeg"], returncode=1, stdout=b"", stderr=b"Invalid data"
        )
        calls = []
        result = self.player.play_audio_bytes(
            self.valid_mp3_id3, on_playback_start=lambda d: calls.append(d)
        )

        self.assertFalse(result)
        self.assertEqual(calls, [])
        self.assertEqual(mock_run.call_count, 1)

    @patch("subprocess.run")
    def test_decode_failure_blocks_aplay(self, mock_run):
        # ffmpeg returns non-zero code
        mock_run.return_value = subprocess.CompletedProcess(
            args=["ffmpeg"], returncode=1, stdout=b"", stderr=b"Invalid data found when processing input"
        )
        result = self.player.play_audio_bytes(self.valid_mp3_id3)

        self.assertFalse(result)
        self.assertEqual(mock_run.call_count, 1)
        self.assertEqual(mock_run.call_args[0][0][0], "ffmpeg")

    @patch("subprocess.run")
    def test_transient_alsa_failure_retries_and_succeeds(self, mock_run):
        calls = []

        def side_effect(cmd, *args, **kwargs):
            calls.append(cmd[0])
            if cmd[0] == "ffmpeg":
                out_path = cmd[-1]
                with open(out_path, "wb") as f:
                    f.write(b"RIFF" + b"\x00" * 100)
                return subprocess.CompletedProcess(args=cmd, returncode=0, stdout=b"", stderr=b"")
            elif cmd[0] == "aplay":
                # First attempt fails with busy, second succeeds
                if calls.count("aplay") == 1:
                    return subprocess.CompletedProcess(
                        args=cmd, returncode=1, stdout=b"", stderr=b"Device or resource busy"
                    )
                return subprocess.CompletedProcess(args=cmd, returncode=0, stdout=b"", stderr=b"")
            raise ValueError(f"Unexpected command: {cmd}")

        mock_run.side_effect = side_effect
        result = self.player.play_audio_bytes(self.valid_wav)

        self.assertTrue(result)
        self.assertEqual(calls.count("ffmpeg"), 1)
        self.assertEqual(calls.count("aplay"), 2)

    @patch("subprocess.run")
    def test_persistent_alsa_failure_stops_after_max_retries(self, mock_run):
        calls = []

        def side_effect(cmd, *args, **kwargs):
            calls.append(cmd[0])
            if cmd[0] == "ffmpeg":
                out_path = cmd[-1]
                with open(out_path, "wb") as f:
                    f.write(b"RIFF" + b"\x00" * 100)
                return subprocess.CompletedProcess(args=cmd, returncode=0, stdout=b"", stderr=b"")
            elif cmd[0] == "aplay":
                return subprocess.CompletedProcess(
                    args=cmd, returncode=1, stdout=b"", stderr=b"Audio open error: -16,Device or resource busy"
                )
            raise ValueError(f"Unexpected command: {cmd}")

        mock_run.side_effect = side_effect
        result = self.player.play_audio_bytes(self.valid_wav)

        self.assertFalse(result)
        self.assertEqual(calls.count("ffmpeg"), 1)
        self.assertEqual(calls.count("aplay"), self.player.retries + 1)

    @patch("subprocess.run")
    def test_temp_directory_cleaned_up(self, mock_run):
        created_temp_dirs = []
        original_tempdir = tempfile.TemporaryDirectory

        class MonitoredTempDir(original_tempdir):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                created_temp_dirs.append(self.name)

        def side_effect(cmd, *args, **kwargs):
            if cmd[0] == "ffmpeg":
                out_path = cmd[-1]
                with open(out_path, "wb") as f:
                    f.write(b"RIFF" + b"\x00" * 100)
                return subprocess.CompletedProcess(args=cmd, returncode=0, stdout=b"", stderr=b"")
            elif cmd[0] == "aplay":
                return subprocess.CompletedProcess(args=cmd, returncode=0, stdout=b"", stderr=b"")
            raise ValueError(f"Unexpected command: {cmd}")

        mock_run.side_effect = side_effect

        with patch("tempfile.TemporaryDirectory", side_effect=MonitoredTempDir):
            res = self.player.play_audio_bytes(self.valid_wav)
            self.assertTrue(res)

        self.assertTrue(len(created_temp_dirs) >= 1)
        for d in created_temp_dirs:
            self.assertFalse(os.path.exists(d), f"Temp dir {d} was not cleaned up!")

    def test_mqtt_callback_enqueues_and_returns_immediately(self):
        msg = MagicMock()
        msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        msg.payload = self.valid_wav

        client = MagicMock()
        main.on_message(client, None, msg)

        self.assertEqual(main.playback_queue.qsize(), 1)
        item = main.playback_queue.get_nowait()
        main.playback_queue.task_done()
        self.assertEqual(item, self.valid_wav)

    def test_playback_worker_preserves_packet_order(self):
        import threading
        pkt1 = self.valid_wav + b"_pkt1"
        pkt2 = self.valid_wav + b"_pkt2"
        pkt3 = self.valid_wav + b"_pkt3"

        main.playback_queue.put(pkt1)
        main.playback_queue.put(pkt2)
        main.playback_queue.put(pkt3)

        played_packets = []
        mock_player = MagicMock()
        mock_player.play_audio_bytes.side_effect = lambda b: (played_packets.append(b), True)[1]

        main.running = True
        with patch.object(main, "speaker_player", mock_player):
            t = threading.Thread(target=main.playback_worker, daemon=True)
            t.start()
            main.playback_queue.join()
            main.running = False
            t.join(timeout=1.0)

        self.assertEqual(played_packets, [pkt1, pkt2, pkt3])
        self.assertFalse(main.playback_active.is_set())

    def test_playback_worker_exception_handling(self):
        import threading
        main.playback_queue.put(self.valid_wav)

        mock_player_err = MagicMock()
        mock_player_err.play_audio_bytes.side_effect = RuntimeError("Hardware unplugged")

        main.running = True
        with patch.object(main, "speaker_player", mock_player_err):
            t = threading.Thread(target=main.playback_worker, daemon=True)
            t.start()
            main.playback_queue.join()
            main.running = False
            t.join(timeout=1.0)

        self.assertFalse(main.playback_active.is_set())

    def test_main_lifecycle_starts_mqtt_loop_before_workers(self):
        """Lifecycle test xác nhận client.loop_start() được gọi đúng 1 lần sau connect và dừng khi thoát."""
        mock_client = MagicMock()
        mock_client.connect.return_value = 0

        # Giả lập khi sleep(1.0) trong main loop thì raise KeyboardInterrupt để thoát ngay
        def fake_sleep(duration):
            if duration == 1.0:
                raise KeyboardInterrupt
            return None

        # fcntl is unavailable on Windows, so _acquire_singleton_lock returns None.
        # Provide an open-handle-like mock so the lifecycle test can exercise the
        # MQTT connect/loop_start/loop_stop/disconnect path on all platforms.
        mock_lock_handle = MagicMock()
        mock_lock_handle.closed = False

        with patch("paho.mqtt.client.Client", return_value=mock_client), \
             patch("main.I2SSpeakerPlayer", return_value=MagicMock()), \
             patch("main.I2SMicrophoneRecorder", return_value=MagicMock()), \
             patch("main.microphone_worker", return_value=None), \
             patch("main._acquire_singleton_lock", return_value=mock_lock_handle), \
             patch("time.sleep", side_effect=fake_sleep):

            main.main()

            mock_client.connect.assert_called_once()
            mock_client.loop_start.assert_called_once()
            mock_client.loop_stop.assert_called_once()
            mock_client.disconnect.assert_called_once()

    def test_microphone_resumes_when_idle_arrives_during_playback(self):
        """Regression test: khi status 'idle' đến trong lúc đang phát, worker khi drain queue phải resume mic."""
        import json
        import threading
        import time

        original_cooldown = getattr(config, "MIC_RESUME_COOLDOWN", 1.0)
        config.MIC_RESUME_COOLDOWN = 0.05  # Rút ngắn cooldown để test chạy nhanh

        try:
            main.remote_idle = False
            main.pause_microphone("remote status=speaking")
            self.assertFalse(main.microphone_enabled.is_set())

            def mock_play(payload):
                # Lúc này đang phát dở (playback_active is set)
                self.assertTrue(main.playback_active.is_set())
                # Remote gửi status 'idle' đến giữa chừng
                msg = MagicMock()
                msg.topic = config.MQTT_AUDIO_STATUS_TOPIC
                msg.payload = json.dumps({"status": "idle"}).encode("utf-8")
                main.on_message(MagicMock(), None, msg)
                # Microphone vẫn chưa được bật ngay vì đang phát
                self.assertFalse(main.microphone_enabled.is_set())
                return True

            mock_player = MagicMock()
            mock_player.play_audio_bytes.side_effect = mock_play

            main.playback_queue.put(self.valid_wav)
            main.running = True

            with patch.object(main, "speaker_player", mock_player):
                t = threading.Thread(target=main.playback_worker, daemon=True)
                t.start()
                main.playback_queue.join()
                main.running = False
                t.join(timeout=1.0)

            # Chờ một chút vượt quá cooldown để thread resume hoàn tất
            time.sleep(0.1)

            # Xác nhận microphone đã được resume thành công, không bị mute vĩnh viễn
            self.assertTrue(main.microphone_enabled.is_set())
            self.assertTrue(main.remote_idle)
            self.assertFalse(main.playback_active.is_set())

        finally:
            config.MIC_RESUME_COOLDOWN = original_cooldown
            main.running = False


if __name__ == "__main__":
    unittest.main()
