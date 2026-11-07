import os
import sys
import unittest
from unittest.mock import MagicMock, patch
import json
import base64
import queue
import time
import threading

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
import main


class AudioAckProtocolTests(unittest.TestCase):
    def setUp(self):
        main.playback_queue = queue.Queue(maxsize=10)
        main.dedupe_cache.clear()
        main.running = True
        main.microphone_enabled.set()
        main.playback_active.clear()
        main.remote_idle = True
        main._active_playback = (None, None)
        self.mock_client = MagicMock()
        main._MQTT_CLIENT = self.mock_client

        # Tạo dummy MP3 payload
        self.sample_audio = b"ID3_dummy_mp3_frame_content_for_testing_" + b"\x00" * 80
        self.sample_b64 = base64.b64encode(self.sample_audio).decode("ascii")

    def tearDown(self):
        main.running = False
        main.dedupe_cache.clear()
        while not main.playback_queue.empty():
            try:
                main.playback_queue.get_nowait()
            except queue.Empty:
                break

    def _cancel(self, ids, retained=False):
        msg = MagicMock(topic=config.MQTT_AUDIO_STATUS_TOPIC, retain=retained)
        msg.payload = json.dumps({'status':'cancel', 'message_ids':ids}).encode()
        main.on_message(self.mock_client, None, msg)

    def _enqueue(self, message_id):
        msg = MagicMock(topic=config.MQTT_AUDIO_OUTPUT_TOPIC, retain=False)
        msg.payload = json.dumps({'message_id':message_id, 'format':'mp3',
                                  'audio_b64':self.sample_b64}).encode()
        main.on_message(self.mock_client, None, msg)

    def test_cancel_before_enqueue_and_redelivery_never_play(self):
        self._cancel(['before'])
        self._enqueue('before')
        self._enqueue('before')
        self.assertTrue(main.playback_queue.empty())
        self.assertEqual(main.dedupe_cache['before'], 'cancelled')
        self.assertTrue(all(json.loads(c.args[1])['status'] == 'cancelled'
                            for c in self.mock_client.publish.call_args_list))

    def test_queued_cancel_skips_worker_playback(self):
        self._enqueue('queued_cancel')
        self._cancel(['queued_cancel'])
        main.speaker_player = MagicMock()
        main.remote_idle = False
        main.running = False
        main.playback_worker(self.mock_client)
        main.speaker_player.play_audio_bytes.assert_not_called()
        self.assertEqual(main.dedupe_cache['queued_cancel'], 'cancelled')
        self.assertEqual(main.playback_queue.unfinished_tasks, 0)

    def test_active_cancel_ack_after_player_returns_and_no_replay(self):
        started = threading.Event()
        returned = threading.Event()
        main.speaker_player = MagicMock()
        main.remote_idle = False
        def play(payload, on_playback_start=None):
            on_playback_start(10000)
            started.set()
            self.assertTrue(main.speaker_player.cancel_event.wait(2))
            returned.set()
            return False
        main.speaker_player.play_audio_bytes.side_effect = play
        self._enqueue('active_cancel')
        worker = threading.Thread(target=main.playback_worker, args=(self.mock_client,))
        worker.start()
        try:
            self.assertTrue(started.wait(2))
            self._cancel(['active_cancel'])
            self.assertTrue(returned.wait(2))
        finally:
            main.running = False
            worker.join(timeout=3)
        self.assertFalse(worker.is_alive())
        statuses = [json.loads(c.args[1])['status'] for c in self.mock_client.publish.call_args_list]
        self.assertEqual(statuses, ['queued','playing','cancelled'])
        self._enqueue('active_cancel')
        self.assertTrue(main.playback_queue.empty())
        self.assertEqual(main.speaker_player.play_audio_bytes.call_count, 1)

    def test_invalid_and_retained_cancel_do_not_change_cache(self):
        for ids in ([], 'id', ['bad id'], ['x'*129], ['x']*501, ['é'], [None]):
            self._cancel(ids)
        self._cancel(['retained'], retained=True)
        self.assertFalse(main.dedupe_cache)
        self.mock_client.publish.assert_not_called()

    def test_late_cancel_preserves_completed_audio(self):
        main.dedupe_cache['finished'] = 'played'
        self._cancel(['finished'])
        self.assertEqual(main.dedupe_cache['finished'], 'played')
        self.assertEqual(json.loads(self.mock_client.publish.call_args.args[1])['status'], 'played')

    def test_on_message_parses_json_protocol_and_sends_queued_ack(self):
        """Packet JSON chứa message_id được giải mã đúng và gửi ACK 'queued' qua MQTT QoS 1."""
        message_id = "msg_test_001"
        packet = {
            "message_id": message_id,
            "format": "mp3",
            "audio_b64": self.sample_b64,
            "timestamp": time.time(),
        }
        msg = MagicMock()
        msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        msg.payload = json.dumps(packet).encode("utf-8")

        main.on_message(self.mock_client, None, msg)

        # 1. Packet được đưa vào queue đúng message_id và audio bytes
        self.assertFalse(main.playback_queue.empty())
        item = main.playback_queue.get_nowait()
        self.assertIsInstance(item, tuple)
        self.assertEqual(item[0], message_id)
        self.assertEqual(item[1], self.sample_audio)

        # 2. ACK 'queued' được gửi lên topic robot/audio/ack
        self.mock_client.publish.assert_called_once()
        topic, payload = self.mock_client.publish.call_args[0][:2]
        self.assertEqual(topic, getattr(config, "MQTT_AUDIO_ACK_TOPIC", "robot/audio/ack"))
        ack_data = json.loads(payload)
        self.assertEqual(ack_data["message_id"], message_id)
        self.assertEqual(ack_data["status"], "queued")

    def test_on_message_deduplicates_repeated_message_id_without_re_enqueue(self):
        """Khi nhận lại cùng message_id, Pi gửi lại ACK queued nhưng không đưa vào playback queue lần 2."""
        message_id = "msg_test_dedupe"
        packet = {
            "message_id": message_id,
            "format": "mp3",
            "audio_b64": self.sample_b64,
        }
        msg = MagicMock()
        msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        msg.payload = json.dumps(packet).encode("utf-8")

        # Lần 1: Nhận và enqueue
        main.on_message(self.mock_client, None, msg)
        self.assertEqual(main.playback_queue.qsize(), 1)
        self.assertEqual(self.mock_client.publish.call_count, 1)

        # Lần 2: Retry cùng message_id
        main.on_message(self.mock_client, None, msg)
        # Hàng đợi vẫn chỉ có 1 phần tử (không enqueue trùng)
        self.assertEqual(main.playback_queue.qsize(), 1)
        # Nhưng gửi ACK lại lần 2 để backend biết và dừng retry
        self.assertEqual(self.mock_client.publish.call_count, 2)
        last_ack = json.loads(self.mock_client.publish.call_args[0][1])
        self.assertEqual(last_ack["message_id"], message_id)
        self.assertEqual(last_ack["status"], "queued")

    def test_retained_output_packet_is_ignored_no_queue_no_ack(self):
        """msg.retain=True (retained MQTT) bị bỏ qua: không enqueue, không ACK."""
        message_id = "msg_retained_ignored"
        packet = {
            "message_id": message_id,
            "format": "mp3",
            "audio_b64": self.sample_b64,
        }
        msg = MagicMock()
        msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        msg.payload = json.dumps(packet).encode("utf-8")
        msg.retain = True

        main.on_message(self.mock_client, None, msg)

        self.assertTrue(main.playback_queue.empty())
        self.assertNotIn(message_id, main.dedupe_cache)
        self.mock_client.publish.assert_not_called()

    def test_duplicate_message_id_while_playing_re_acks_playing_without_enqueue(self):
        """Duplicate cùng ID khi cache='playing' -> re-ACK 'playing', không enqueue."""
        message_id = "msg_dup_playing"
        with main.dedupe_lock:
            main.dedupe_cache[message_id] = "playing"

        packet = {
            "message_id": message_id,
            "format": "mp3",
            "audio_b64": self.sample_b64,
        }
        msg = MagicMock()
        msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        msg.payload = json.dumps(packet).encode("utf-8")
        msg.retain = False

        main.on_message(self.mock_client, None, msg)

        self.assertTrue(main.playback_queue.empty())
        self.assertEqual(main.dedupe_cache.get(message_id), "playing")
        self.mock_client.publish.assert_called_once()
        ack = json.loads(self.mock_client.publish.call_args[0][1])
        self.assertEqual(ack["message_id"], message_id)
        self.assertEqual(ack["status"], "playing")

    def test_duplicate_message_id_after_failed_re_acks_failed_without_enqueue(self):
        """Duplicate cùng ID khi cache='failed' -> re-ACK 'failed', không enqueue."""
        message_id = "msg_dup_failed"
        with main.dedupe_lock:
            main.dedupe_cache[message_id] = "failed"

        packet = {
            "message_id": message_id,
            "format": "mp3",
            "audio_b64": self.sample_b64,
        }
        msg = MagicMock()
        msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        msg.payload = json.dumps(packet).encode("utf-8")
        msg.retain = False

        main.on_message(self.mock_client, None, msg)

        self.assertTrue(main.playback_queue.empty())
        self.assertEqual(main.dedupe_cache.get(message_id), "failed")
        self.mock_client.publish.assert_called_once()
        ack = json.loads(self.mock_client.publish.call_args[0][1])
        self.assertEqual(ack["message_id"], message_id)
        self.assertEqual(ack["status"], "failed")

    def test_concurrent_on_message_same_id_enqueues_only_once(self):
        """Nhiều on_message song song cùng ID -> chỉ 1 queue item, các lần sau re-ACK."""
        message_id = "msg_concurrent_same_id"
        packet = {
            "message_id": message_id,
            "format": "mp3",
            "audio_b64": self.sample_b64,
        }
        payload = json.dumps(packet).encode("utf-8")

        def make_msg():
            m = MagicMock()
            m.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
            m.payload = payload
            m.retain = False
            return m

        threads = [threading.Thread(target=main.on_message, args=(self.mock_client, None, make_msg())) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(main.playback_queue.qsize(), 1)
        item = main.playback_queue.get_nowait()
        self.assertEqual(item[0], message_id)
        self.assertEqual(main.dedupe_cache.get(message_id), "queued")
        # Mỗi lần gọi đều ACK (1 queued + 4 re-ACK queued)
        self.assertEqual(self.mock_client.publish.call_count, 5)
        for call in self.mock_client.publish.call_args_list:
            ack = json.loads(call[0][1])
            self.assertEqual(ack["message_id"], message_id)
            self.assertEqual(ack["status"], "queued")

    def test_microphone_worker_retries_open_then_calibrates_and_captures(self):
        """Worker retry open_stream khi lỗi, calibrate một lần khi mở được, rồi capture."""
        recorder = MagicMock()
        recorder.open_stream.side_effect = [False, False, True]
        recorder.record_phrase.return_value = b"wav-bytes"

        def stop_after_publish(*args, **kwargs):
            main.running = False
            return MagicMock()

        self.mock_client.publish.side_effect = stop_after_publish

        with patch.object(main, "I2SMicrophoneRecorder", return_value=recorder), \
             patch.object(main.time, "sleep") as mock_sleep:
            main.microphone_worker(self.mock_client)

        self.assertEqual(recorder.open_stream.call_count, 3)
        self.assertEqual(mock_sleep.call_count, 2)
        for call in mock_sleep.call_args_list:
            self.assertEqual(call[0][0], 3.0)
        recorder.calibrate_noise.assert_called_once_with()
        recorder.record_phrase.assert_called_once()
        self.mock_client.publish.assert_called_once()
        recorder.close.assert_called_once_with()

    def test_microphone_worker_stops_while_open_failing(self):
        """Khi running=False trong lúc open lỗi, worker thoát và đóng recorder."""
        recorder = MagicMock()
        recorder.open_stream.return_value = False

        def stop_on_sleep(_seconds):
            main.running = False

        with patch.object(main, "I2SMicrophoneRecorder", return_value=recorder), \
             patch.object(main.time, "sleep", side_effect=stop_on_sleep):
            main.microphone_worker(self.mock_client)

        self.assertEqual(recorder.open_stream.call_count, 1)
        recorder.calibrate_noise.assert_not_called()
        recorder.record_phrase.assert_not_called()
        self.mock_client.publish.assert_not_called()
        recorder.close.assert_called_once_with()

    def test_playback_worker_sends_played_ack_on_success(self):
        """Khi speaker phát thành công, playback_worker gửi ACK 'playing' (kèm duration_ms) rồi 'played'."""
        message_id = "msg_test_played"
        main.speaker_player = MagicMock()

        def fake_play(payload, on_playback_start=None):
            if on_playback_start is not None:
                on_playback_start(1234)
            return True

        main.speaker_player.play_audio_bytes.side_effect = fake_play
        main.speaker_player.play_audio_bytes.__name__ = "play_audio_bytes"

        main.playback_queue.put((message_id, self.sample_audio))

        import threading
        t = threading.Thread(target=main.playback_worker, args=(self.mock_client,), daemon=True)
        t.start()
        main.playback_queue.join()
        main.running = False
        t.join(timeout=1.0)

        # Xác nhận ACK 'playing' (kèm duration_ms) và 'played' được gửi
        self.assertEqual(self.mock_client.publish.call_count, 2)
        ack1 = json.loads(self.mock_client.publish.call_args_list[0][0][1])
        self.assertEqual(ack1["message_id"], message_id)
        self.assertEqual(ack1["status"], "playing")
        self.assertEqual(ack1["duration_ms"], 1234)

        ack2 = json.loads(self.mock_client.publish.call_args_list[1][0][1])
        self.assertEqual(ack2["message_id"], message_id)
        self.assertEqual(ack2["status"], "played")

    def test_playback_worker_sends_failed_ack_on_playback_error(self):
        """Khi speaker phát thất bại, playback_worker gửi ACK 'failed'."""
        message_id = "msg_test_failed"
        main.speaker_player = MagicMock()

        def fake_play(payload, on_playback_start=None):
            if on_playback_start is not None:
                on_playback_start(500)
            return False

        main.speaker_player.play_audio_bytes.side_effect = fake_play
        main.speaker_player.play_audio_bytes.__name__ = "play_audio_bytes"

        main.playback_queue.put((message_id, self.sample_audio))

        import threading
        t = threading.Thread(target=main.playback_worker, args=(self.mock_client,), daemon=True)
        t.start()
        main.playback_queue.join()
        main.running = False
        t.join(timeout=1.0)

        self.assertEqual(self.mock_client.publish.call_count, 2)
        ack1 = json.loads(self.mock_client.publish.call_args_list[0][0][1])
        self.assertEqual(ack1["message_id"], message_id)
        self.assertEqual(ack1["status"], "playing")
        self.assertEqual(ack1["duration_ms"], 500)

        ack2 = json.loads(self.mock_client.publish.call_args_list[1][0][1])
        self.assertEqual(ack2["message_id"], message_id)
        self.assertEqual(ack2["status"], "failed")

    def test_playback_worker_no_playing_ack_when_decode_fails(self):
        """Khi decode thất bại (callback không được gọi), chỉ gửi ACK 'failed', không gửi 'playing'."""
        message_id = "msg_test_decode_fail"
        main.speaker_player = MagicMock()

        def fake_play(payload, on_playback_start=None):
            # Decode fail: không gọi on_playback_start
            return False

        main.speaker_player.play_audio_bytes.side_effect = fake_play
        main.speaker_player.play_audio_bytes.__name__ = "play_audio_bytes"

        main.playback_queue.put((message_id, self.sample_audio))

        import threading
        t = threading.Thread(target=main.playback_worker, args=(self.mock_client,), daemon=True)
        t.start()
        main.playback_queue.join()
        main.running = False
        t.join(timeout=1.0)

        self.assertEqual(self.mock_client.publish.call_count, 1)
        ack1 = json.loads(self.mock_client.publish.call_args_list[0][0][1])
        self.assertEqual(ack1["message_id"], message_id)
        self.assertEqual(ack1["status"], "failed")
        self.assertNotIn("duration_ms", ack1)

    def test_legacy_raw_payload_enqueued_without_ack_crash(self):
        """Legacy raw MP3/WAV payload được xử lý bình thường mà không gây lỗi ACK hay crash."""
        raw_mp3 = b"ID3_raw_legacy_mp3_payload_content" + b"\x00" * 70
        msg = MagicMock()
        msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        msg.payload = raw_mp3

        main.on_message(self.mock_client, None, msg)

        self.assertFalse(main.playback_queue.empty())
        item = main.playback_queue.get_nowait()
        # Item là raw bytes
        self.assertEqual(item, raw_mp3)
        # Không gọi send_ack vì legacy không có message_id
        self.mock_client.publish.assert_not_called()

    def test_send_10_consecutive_packets_all_queued_and_played_in_order(self):
        """Gửi 10 packet MP3 hợp lệ liên tiếp qua protocol; nhận đủ 10 ACK queued, không trùng ID, Pi xử lý đủ 10 theo thứ tự."""
        main.speaker_player = MagicMock()
        played_order = []
        def fake_play(data, on_playback_start=None):
            if on_playback_start is not None:
                on_playback_start(1000)
            played_order.append(data)
            return True
        main.speaker_player.play_audio_bytes.side_effect = fake_play

        ack_messages = []
        def fake_publish(topic, payload, qos=1):
            if topic == getattr(config, "MQTT_AUDIO_ACK_TOPIC", "robot/audio/ack"):
                ack_messages.append(json.loads(payload))
            info = MagicMock()
            info.is_published.return_value = True
            return info
        self.mock_client.publish.side_effect = fake_publish

        num_packets = 10
        sent_ids = [f"packet_msg_id_{i:03d}" for i in range(num_packets)]
        sent_payloads = [f"ID3_audio_data_packet_{i:03d}".encode("utf-8") + b"\x00" * 80 for i in range(num_packets)]

        # Gửi 10 packet liên tiếp vào on_message
        for i in range(num_packets):
            packet = {
                "message_id": sent_ids[i],
                "format": "mp3",
                "audio_b64": base64.b64encode(sent_payloads[i]).decode("ascii"),
                "seq": i + 1,
            }
            msg = MagicMock()
            msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
            msg.payload = json.dumps(packet).encode("utf-8")
            main.on_message(self.mock_client, None, msg)

        # 1. Xác nhận hàng đợi có đủ 10 phần tử
        self.assertEqual(main.playback_queue.qsize(), num_packets)

        # 2. Xác nhận đã nhận đủ 10 ACK 'queued' ngay khi nhận message
        queued_acks = [ack for ack in ack_messages if ack["status"] == "queued"]
        self.assertEqual(len(queued_acks), num_packets)
        queued_ids = [ack["message_id"] for ack in queued_acks]
        self.assertEqual(queued_ids, sent_ids, "Thứ tự message_id trong ACK queued phải khớp chính xác thứ tự gửi")

        # 3. Chạy playback worker xử lý hết 10 packets
        import threading
        t = threading.Thread(target=main.playback_worker, args=(self.mock_client,), daemon=True)
        t.start()
        main.playback_queue.join()
        main.running = False
        t.join(timeout=2.0)

        # 4. Xác nhận playback worker đã phát đúng 10 packets theo đúng thứ tự
        self.assertEqual(len(played_order), num_packets)
        self.assertEqual(played_order, sent_payloads, "Playback worker phải phát đúng dữ liệu theo thứ tự")

        # 5. Xác nhận đã gửi đủ 10 ACK 'playing' và 10 'played' theo đúng thứ tự
        playing_acks = [ack for ack in ack_messages if ack["status"] == "playing"]
        self.assertEqual(len(playing_acks), num_packets)
        playing_ids = [ack["message_id"] for ack in playing_acks]
        self.assertEqual(playing_ids, sent_ids, "Thứ tự message_id trong ACK playing phải khớp chính xác")

        played_acks = [ack for ack in ack_messages if ack["status"] == "played"]
        self.assertEqual(len(played_acks), num_packets)
        played_ids = [ack["message_id"] for ack in played_acks]
        self.assertEqual(played_ids, sent_ids, "Thứ tự message_id trong ACK played phải khớp chính xác")


    def test_queue_full_sends_failed_ack_and_records_failed_in_cache(self):
        """Khi playback queue đầy, on_message gửi ACK 'failed' error='queue_full' và lưu failed vào cache."""
        main.playback_queue = queue.Queue(maxsize=1)
        main.playback_queue.put(("existing_msg", self.sample_audio))

        message_id = "msg_test_queue_full"
        packet = {
            "message_id": message_id,
            "format": "mp3",
            "audio_b64": self.sample_b64,
        }
        msg = MagicMock()
        msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        msg.payload = json.dumps(packet).encode("utf-8")

        main.on_message(self.mock_client, None, msg)

        # Hàng đợi vẫn đầy ở maxsize=1 (không push đè)
        self.assertEqual(main.playback_queue.qsize(), 1)
        self.mock_client.publish.assert_called_once()
        ack = json.loads(self.mock_client.publish.call_args[0][1])
        self.assertEqual(ack["message_id"], message_id)
        self.assertEqual(ack["status"], "failed")
        self.assertEqual(ack["error"], "queue_full")

        # Cache ghi nhận đúng trạng thái "failed" chứ không phải "queued"
        self.assertEqual(main.dedupe_cache.get(message_id), "failed")

    def test_failed_then_retry_same_id_re_acks_failed_without_enqueue(self):
        """Queue đầy -> failed là terminal cho message_id đó.

        Sau khi queue có chỗ, duplicate cùng message_id KHÔNG được enqueue lại
        và phải re-ACK failed. ID mới hoàn toàn vẫn enqueue bình thường.
        """
        main.playback_queue = queue.Queue(maxsize=1)
        main.playback_queue.put(("blocker_msg", self.sample_audio))

        message_id = "msg_retry_after_fail"
        packet = {
            "message_id": message_id,
            "format": "mp3",
            "audio_b64": self.sample_b64,
        }
        msg = MagicMock()
        msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        msg.payload = json.dumps(packet).encode("utf-8")

        # Lần 1: Queue đầy -> nhận failed (terminal)
        main.on_message(self.mock_client, None, msg)
        self.assertEqual(main.dedupe_cache.get(message_id), "failed")
        first_ack = json.loads(self.mock_client.publish.call_args[0][1])
        self.assertEqual(first_ack["message_id"], message_id)
        self.assertEqual(first_ack["status"], "failed")

        # Giải phóng queue
        main.playback_queue.get_nowait()
        self.assertTrue(main.playback_queue.empty())

        # Lần 2: Duplicate cùng message_id -> KHÔNG enqueue, re-ACK failed
        self.mock_client.publish.reset_mock()
        main.on_message(self.mock_client, None, msg)
        self.assertTrue(main.playback_queue.empty())
        self.assertEqual(main.dedupe_cache.get(message_id), "failed")
        self.assertTrue(self.mock_client.publish.called)
        dup_ack = json.loads(self.mock_client.publish.call_args[0][1])
        self.assertEqual(dup_ack["message_id"], message_id)
        self.assertEqual(dup_ack["status"], "failed")

        # Lần 3: ID mới hoàn toàn -> enqueue bình thường
        new_message_id = "msg_new_after_fail"
        new_packet = {
            "message_id": new_message_id,
            "format": "mp3",
            "audio_b64": self.sample_b64,
        }
        new_msg = MagicMock()
        new_msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        new_msg.payload = json.dumps(new_packet).encode("utf-8")

        self.mock_client.publish.reset_mock()
        main.on_message(self.mock_client, None, new_msg)
        self.assertEqual(main.playback_queue.qsize(), 1)
        enqueued_item = main.playback_queue.get_nowait()
        self.assertEqual(enqueued_item[0], new_message_id)
        self.assertEqual(main.dedupe_cache.get(new_message_id), "queued")
        new_ack = json.loads(self.mock_client.publish.call_args[0][1])
        self.assertEqual(new_ack["message_id"], new_message_id)
        self.assertEqual(new_ack["status"], "queued")

    def test_lost_ack_after_played_re_sends_played_ack_without_re_enqueue(self):
        """Khi gói đã phát xong (cache trạng thái 'played'), retry nhận lại ACK 'played' mà không phát lại."""
        message_id = "msg_already_played"
        with main.dedupe_lock:
            main.dedupe_cache[message_id] = "played"

        packet = {
            "message_id": message_id,
            "format": "mp3",
            "audio_b64": self.sample_b64,
        }
        msg = MagicMock()
        msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        msg.payload = json.dumps(packet).encode("utf-8")

        main.on_message(self.mock_client, None, msg)

        # Tuyệt đối không enqueue lại gói đã phát xong
        self.assertTrue(main.playback_queue.empty())
        self.mock_client.publish.assert_called_once()
        ack = json.loads(self.mock_client.publish.call_args[0][1])
        self.assertEqual(ack["message_id"], message_id)
        self.assertEqual(ack["status"], "played")

    def test_on_message_invalid_json_sends_failed_ack_if_message_id_extractable(self):
        """JSON syntax lỗi nhưng có message_id sẽ gửi ACK failed và không rơi xuống decoder audio."""
        bad_json = b'{"message_id": "corrupted_json_01", "format": "mp3", "incomplete": '
        msg = MagicMock()
        msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        msg.payload = bad_json

        main.on_message(self.mock_client, None, msg)

        self.assertTrue(main.playback_queue.empty())
        self.mock_client.publish.assert_called_once()
        ack = json.loads(self.mock_client.publish.call_args[0][1])
        self.assertEqual(ack["message_id"], "corrupted_json_01")
        self.assertEqual(ack["status"], "failed")
        self.assertEqual(ack["error"], "invalid_json")

    def test_on_message_invalid_base64_sends_failed_ack(self):
        """Packet có chuỗi base64 lỗi sẽ bị từ chối và gửi ACK failed (invalid_base64)."""
        packet = {
            "message_id": "bad_b64_msg",
            "format": "mp3",
            "audio_b64": "!!!not_valid_base64_symbols@@@",
        }
        msg = MagicMock()
        msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        msg.payload = json.dumps(packet).encode("utf-8")

        main.on_message(self.mock_client, None, msg)

        self.assertTrue(main.playback_queue.empty())
        self.mock_client.publish.assert_called_once()
        ack = json.loads(self.mock_client.publish.call_args[0][1])
        self.assertEqual(ack["message_id"], "bad_b64_msg")
        self.assertEqual(ack["status"], "failed")
        self.assertEqual(ack["error"], "invalid_base64")

    def test_on_message_unsupported_format_sends_failed_ack(self):
        """Format không phải mp3/wav sẽ gửi ACK failed (unsupported_format)."""
        packet = {
            "message_id": "unsupported_fmt_msg",
            "format": "ogg",
            "audio_b64": self.sample_b64,
        }
        msg = MagicMock()
        msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        msg.payload = json.dumps(packet).encode("utf-8")

        main.on_message(self.mock_client, None, msg)

        self.assertTrue(main.playback_queue.empty())
        self.mock_client.publish.assert_called_once()
        ack = json.loads(self.mock_client.publish.call_args[0][1])
        self.assertEqual(ack["message_id"], "unsupported_fmt_msg")
        self.assertEqual(ack["status"], "failed")
        self.assertEqual(ack["error"], "unsupported_format")

    def test_on_message_empty_audio_sends_failed_ack(self):
        """Payload audio b64 rỗng sẽ gửi ACK failed (empty_audio)."""
        packet = {
            "message_id": "empty_audio_msg",
            "format": "mp3",
            "audio_b64": "",
        }
        msg = MagicMock()
        msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        msg.payload = json.dumps(packet).encode("utf-8")

        main.on_message(self.mock_client, None, msg)

        self.assertTrue(main.playback_queue.empty())
        self.mock_client.publish.assert_called_once()
        ack = json.loads(self.mock_client.publish.call_args[0][1])
        self.assertEqual(ack["message_id"], "empty_audio_msg")
        self.assertEqual(ack["status"], "failed")
        self.assertEqual(ack["error"], "empty_audio")

    def test_on_message_non_blocking_publish_never_calls_wait_for_publish(self):
        """send_ack từ on_message không bao giờ gọi wait_for_publish, bảo đảm network loop không bị block."""
        mock_publish_info = MagicMock()
        mock_publish_info.wait_for_publish.side_effect = AssertionError("wait_for_publish không được gọi trong callback!")
        self.mock_client.publish.return_value = mock_publish_info

        message_id = "non_blocking_test_01"
        packet = {
            "message_id": message_id,
            "format": "mp3",
            "audio_b64": self.sample_b64,
        }
        msg = MagicMock()
        msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        msg.payload = json.dumps(packet).encode("utf-8")

        # on_message không được ném AssertionError từ wait_for_publish
        main.on_message(self.mock_client, None, msg)
        self.mock_client.publish.assert_called_once()
        mock_publish_info.wait_for_publish.assert_not_called()


    def test_on_message_strict_base64_validation_rejects_non_alphabet_chars(self):
        """base64 có ký tự ngoài bảng mã hợp lệ (như ?, !) phải bị từ chối với validate=True và báo invalid_base64."""
        packet = {
            "message_id": "strict_b64_msg_01",
            "format": "mp3",
            "audio_b64": "YWJj?def_invalid_non_alphabet_padding",
        }
        msg = MagicMock()
        msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        msg.payload = json.dumps(packet).encode("utf-8")

        main.on_message(self.mock_client, None, msg)

        self.assertTrue(main.playback_queue.empty())
        self.mock_client.publish.assert_called_once()
        ack = json.loads(self.mock_client.publish.call_args[0][1])
        self.assertEqual(ack["message_id"], "strict_b64_msg_01")
        self.assertEqual(ack["status"], "failed")
        self.assertEqual(ack["error"], "invalid_base64")

    def test_three_segments_queued_segment2_fails_retried_and_all_played_in_exact_order(self):
        """
        Compact regression: 3 unique IDs enqueued; worker speaker returns False for segment 2
        before invoking on_playback_start (decode failure). Assert exactly one play_audio_bytes
        call per payload in order, ACK lifecycle queued/playing/played for 1 and 3, and
        queued/failed for 2 (no playing ACK when decode fails before playback starts).
        Redeliver failed ID: assert re-ACK failed and no re-enqueue/play.
        """
        played_audio_list = []

        def mock_play(payload, on_playback_start=None):
            if b"content_seg_02" in payload:
                return False
            if on_playback_start is not None:
                on_playback_start(1000)
            played_audio_list.append(payload)
            return True

        mock_play.__name__ = "play_audio_bytes"

        main.speaker_player = MagicMock()
        main.speaker_player.play_audio_bytes.side_effect = mock_play

        ack_list = []

        def fake_publish(topic, payload, qos=1):
            if topic == getattr(config, "MQTT_AUDIO_ACK_TOPIC", "robot/audio/ack"):
                ack_list.append(json.loads(payload))
            info = MagicMock()
            info.is_published.return_value = True
            return info

        self.mock_client.publish.side_effect = fake_publish

        seg_ids = ["seg_01", "seg_02", "seg_03"]
        seg_payloads = [
            b"content_seg_01_data" + b"\x00" * 40,
            b"content_seg_02_data" + b"\x00" * 40,
            b"content_seg_03_data" + b"\x00" * 40,
        ]

        def send_segment(sid, spayload):
            pkt = {
                "message_id": sid,
                "format": "mp3",
                "audio_b64": base64.b64encode(spayload).decode("ascii"),
            }
            msg = MagicMock()
            msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
            msg.payload = json.dumps(pkt).encode("utf-8")
            main.on_message(self.mock_client, None, msg)

        for sid, spayload in zip(seg_ids, seg_payloads):
            send_segment(sid, spayload)

        self.assertEqual(main.playback_queue.qsize(), 3)

        t = threading.Thread(target=main.playback_worker, args=(self.mock_client,), daemon=True)
        t.start()
        main.playback_queue.join()
        time.sleep(0.3)
        main.running = False
        t.join(timeout=2.0)

        ack_tuples = [(a["message_id"], a["status"]) for a in ack_list]
        expected_ack_sequence = [
            ("seg_01", "queued"),
            ("seg_02", "queued"),
            ("seg_03", "queued"),
            ("seg_01", "playing"),
            ("seg_01", "played"),
            ("seg_02", "failed"),
            ("seg_03", "playing"),
            ("seg_03", "played"),
        ]
        self.assertEqual(ack_tuples, expected_ack_sequence, "Trình tự ACK phải khớp chính xác")

        self.assertEqual(len(played_audio_list), 2)
        self.assertEqual(played_audio_list[0], seg_payloads[0], "Segment 1 phải phát đầu tiên")
        self.assertEqual(played_audio_list[1], seg_payloads[2], "Segment 3 phải phát sau segment 1")

        play_calls_before = main.speaker_player.play_audio_bytes.call_count
        ack_count_before = len(ack_list)
        queue_size_before = main.playback_queue.qsize()

        send_segment("seg_02", seg_payloads[1])

        self.assertEqual(main.playback_queue.qsize(), queue_size_before, "Redelivery không được enqueue lại")
        self.assertEqual(
            main.speaker_player.play_audio_bytes.call_count,
            play_calls_before,
            "Redelivery của ID failed không được phát lại",
        )
        new_acks = ack_list[ack_count_before:]
        self.assertTrue(new_acks, "Redelivery phải được re-ACK")
        self.assertEqual(new_acks[-1]["message_id"], "seg_02")
        self.assertEqual(new_acks[-1]["status"], "failed")

    def test_immediate_retry_with_finalization_delayed_more_than_inplace_timeout(self):
        """
        Delayed redelivery (simulate reconnect) of the same message_id after a
        failed ACK must NOT trigger a second playback. Pi marks the ID as
        attempted before calling the player, so the redelivered packet only
        re-ACKs the terminal state and the queue stays empty.
        """
        msg_id = "delayed_redelivery_seg_01"
        payload = b"delayed_redelivery_content" + b"\x00" * 40

        play_calls = []

        def mock_play(audio_bytes):
            play_calls.append(audio_bytes)
            return False  # first attempt fails -> terminal failed ACK

        main.speaker_player = MagicMock()
        main.speaker_player.play_audio_bytes.side_effect = mock_play

        ack_list = []

        def fake_publish(topic, payload_bytes, qos=1):
            if topic == getattr(config, "MQTT_AUDIO_ACK_TOPIC", "robot/audio/ack"):
                ack_list.append(json.loads(payload_bytes))
            info = MagicMock()
            info.is_published.return_value = True
            return info

        self.mock_client.publish.side_effect = fake_publish

        pkt = {
            "message_id": msg_id,
            "format": "mp3",
            "audio_b64": base64.b64encode(payload).decode("ascii"),
        }
        msg = MagicMock()
        msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        msg.payload = json.dumps(pkt).encode("utf-8")
        main.on_message(self.mock_client, None, msg)

        t = threading.Thread(target=main.playback_worker, args=(self.mock_client,), daemon=True)
        t.start()

        # Wait for the failed ACK to be emitted for this message_id.
        deadline = time.time() + 3.0
        failed_ack = None
        while time.time() < deadline:
            for ack in ack_list:
                if ack.get("message_id") == msg_id and ack.get("status") == "failed":
                    failed_ack = ack
                    break
            if failed_ack is not None:
                break
            time.sleep(0.02)
        self.assertIsNotNone(failed_ack, "expected failed ACK for message_id")

        # Simulate reconnect: delay then redeliver the exact same packet.
        time.sleep(2.0)
        redeliver_msg = MagicMock()
        redeliver_msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        redeliver_msg.payload = json.dumps(pkt).encode("utf-8")
        main.on_message(self.mock_client, None, redeliver_msg)

        # Give the worker a chance to (incorrectly) enqueue a replay.
        time.sleep(0.3)

        main.playback_queue.join()
        main.running = False
        t.join(timeout=2.0)

        # Exactly one play_audio_bytes invocation for this message_id.
        self.assertEqual(len(play_calls), 1)
        self.assertEqual(play_calls[0], payload)

        # Queue must be empty (no replay enqueued).
        self.assertTrue(main.playback_queue.empty())

        # Failed ACK must have been re-sent for the redelivered packet.
        failed_acks = [
            a for a in ack_list
            if a.get("message_id") == msg_id and a.get("status") == "failed"
        ]
        self.assertGreaterEqual(len(failed_acks), 2)

        # No replay: still exactly one playback attempt.
        self.assertEqual(len(play_calls), 1)

    def test_lost_terminal_ack_mid_segment_dedupe_returns_played_without_duplicate(self):
        """
        Trường hợp ACK terminal played của segment giữa bị mất trên đường mạng:
        Khi backend timeout và retry cùng message_id, Pi dedupe nhận diện đã played,
        gửi lại ngay ACK played mà không đưa vào queue hay phát lặp lại.
        """
        message_id = "mid_seg_lost_ack_02"
        with main.dedupe_lock:
            main.dedupe_cache[message_id] = "played"

        packet = {
            "message_id": message_id,
            "format": "mp3",
            "audio_b64": self.sample_b64,
        }
        msg = MagicMock()
        msg.topic = config.MQTT_AUDIO_OUTPUT_TOPIC
        msg.payload = json.dumps(packet).encode("utf-8")

        main.on_message(self.mock_client, None, msg)

        # Không đưa vào queue để phát lại
        self.assertTrue(main.playback_queue.empty())
        # Trả lại ngay ACK played
        self.mock_client.publish.assert_called_once()
        ack = json.loads(self.mock_client.publish.call_args[0][1])
        self.assertEqual(ack["message_id"], message_id)
        self.assertEqual(ack["status"], "played")


if __name__ == "__main__":
    unittest.main()
