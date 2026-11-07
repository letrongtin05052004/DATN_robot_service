import unittest
from unittest.mock import MagicMock, patch
import threading
import time

from src.emotion_policy import AdamEmotion, EmotionCatalog, EmotionPolicy
from src.gaze_bridge import GazeBridge
import src.camera_server as camera_server
import robot_backend


class TestMouthSyncAndGestureE2E(unittest.TestCase):
    def setUp(self):
        self.patchers = [
            patch("robot_backend._ensure_project_python"),
            patch("robot_backend._ensure_ollama_running"),
            patch("robot_backend.get_server"),
            patch("robot_backend.GazeBridge"),
            patch("robot_backend.AdmissionAssistant"),
            patch("robot_backend.WakeWordListener"),
        ]
        for p in self.patchers:
            p.start()

        self.service = robot_backend.RobotBackendService()
        self.service.ws_server = MagicMock()
        self.service.camera_server = MagicMock()
        self.service.camera_server.STATE_LOCK = threading.Lock()
        self.service.camera_server.STATE = {
            "user_emotion": "neutral",
            "face_detected": False,
            "speaking": False,
            "thinking": False,
        }
        self.service.camera_server.get_turn_segments.return_value = []
        self.service.camera_server.wait_for_turn_audio_playback.return_value = True
        robot_backend._CURRENT_INTERRUPT.clear()
        robot_backend._RUNNING = True

    def tearDown(self):
        robot_backend._CURRENT_INTERRUPT.clear()
        robot_backend._RUNNING = True
        for p in self.patchers:
            p.stop()

    def test_audio_ack_controls_mouth_envelope(self):
        """Mouth sync theo ACK: playing mở, played/failed đóng khi hết segment active."""
        # 1. Ban đầu miệng đóng
        self.assertEqual(len(self.service._playing_segments), 0)

        # 2. Nhận ACK playing cho seg_1 -> miệng mở
        self.service.camera_server.get_turn_segments.return_value = [
            {"message_id": "seg_1"},
            {"message_id": "seg_2"},
        ]
        self.service._on_audio_ack("seg_1", "playing")
        self.assertIn("seg_1", self.service._playing_segments)
        self.service.ws_server.send_mouth_active.assert_called_with(True, message_id="seg_1")

        # 3. Nhận ACK playing cho seg_2 -> miệng vẫn mở
        self.service._on_audio_ack("seg_2", "playing")
        self.assertEqual(len(self.service._playing_segments), 2)
        self.service.ws_server.send_mouth_active.assert_called_with(True, message_id="seg_2")

        # 4. seg_1 kết thúc (played) -> vẫn còn seg_2 nên miệng chưa đóng
        self.service.ws_server.send_mouth_active.reset_mock()
        self.service._on_audio_ack("seg_1", "played")
        self.assertNotIn("seg_1", self.service._playing_segments)
        self.assertIn("seg_2", self.service._playing_segments)
        self.service.ws_server.send_mouth_active.assert_not_called()

        # 5. seg_2 kết thúc (played) -> hết segment active -> miệng đóng
        self.service._on_audio_ack("seg_2", "played")
        self.assertEqual(len(self.service._playing_segments), 0)
        self.service.ws_server.send_mouth_active.assert_called_with(False, message_id="seg_2")

    def test_audio_ack_failed_closes_mouth_when_last_segment(self):
        """Segment bị failed cũng đóng miệng nếu không còn segment nào khác."""
        self.service.camera_server.get_turn_segments.return_value = [
            {"message_id": "seg_err"},
        ]
        self.service._on_audio_ack("seg_err", "playing")
        self.assertEqual(len(self.service._playing_segments), 1)

        self.service._on_audio_ack("seg_err", "failed")
        self.assertEqual(len(self.service._playing_segments), 0)
        self.service.ws_server.send_mouth_active.assert_called_with(False, message_id="seg_err")

    def test_greeting_speak_text_ack_same_id_opens_mouth(self):
        """speak_text greeting: publish gọi ACK playing cùng message_id mở miệng,
        ACK played đến trước khi speak_text return đóng miệng; không giả ACK sau turn đã đóng.
        """
        greeting_id = "greet_msg_1"
        self.service.camera_server.get_turn_segments.return_value = [
            {"message_id": greeting_id},
        ]
        self.service.camera_server.reserve_message_id.return_value = greeting_id
        self.service.camera_server.wait_for_turn_audio_playback.return_value = True

        mouth_calls = []
        self.service.ws_server.send_mouth_active.side_effect = (
            lambda active, message_id=None: mouth_calls.append((active, message_id))
        )

        def publish_side_effect(*args, **kwargs):
            # Loa thực sự phát: ACK playing cùng ID đến trong lúc publish.
            self.service._on_audio_ack(greeting_id, "playing")
            # ACK played đến trước khi speak_text return.
            self.service._on_audio_ack(greeting_id, "played")
            return True

        self.service.camera_server.publish_audio_to_pi.side_effect = publish_side_effect

        with patch("robot_backend.download_tts", return_value=b"\x00" * 8000):
            self.service.speak_text("Xin chào, em là Adam.")

        # Mouth mở khi ACK playing cùng ID, đóng khi ACK played cùng ID.
        self.assertIn((True, greeting_id), mouth_calls)
        self.assertIn((False, greeting_id), mouth_calls)
        self.assertNotIn(greeting_id, self.service._playing_segments)

    def test_camera_server_reserve_message_id_is_unique(self):
        """Module camera_server thật phải có reserve_message_id và trả ID unique."""
        self.assertTrue(hasattr(camera_server, "reserve_message_id"))
        ids = {camera_server.reserve_message_id() for _ in range(50)}
        self.assertEqual(len(ids), 50)
        for mid in ids:
            self.assertTrue(mid.startswith("adam_msg_"))

    def test_camera_server_publish_uses_reserved_id_for_subtitle_and_ack(self):
        """Regression với camera_server thật: subtitle tagged cùng ID với audio publish/ACK.

        Không dùng MagicMock cho reserve_message_id. Xác nhận:
        - reserve_message_id trả ID duy nhất.
        - publish_audio_to_pi dùng đúng ID đã reserve (không tự sinh ID khác).
        - ACK playing cùng ID mở miệng, ACK played cùng ID đóng miệng.
        """
        # Dùng module camera_server thật cho reserve + publish, chỉ mock MQTT client.
        real_camera = camera_server
        original_mqtt_client = getattr(real_camera, "_MQTT_CLIENT", None)
        original_state = getattr(real_camera, "STATE", None)
        original_state_lock = getattr(real_camera, "STATE_LOCK", None)
        original_publish = real_camera.publish_audio_to_pi
        original_get_turn_segments = getattr(real_camera, "get_turn_segments", None)
        original_wait_for_turn_audio_playback = getattr(
            real_camera, "wait_for_turn_audio_playback", None
        )

        real_camera._MQTT_CLIENT = MagicMock()
        real_camera._MQTT_CLIENT.publish.return_value = MagicMock()
        real_camera._MQTT_CLIENT.publish.return_value.wait_for_publish.return_value = None
        real_camera._ACK_RESULTS.clear()
        real_camera.clear_active_playing()
        real_camera.begin_turn()

        # Gắn camera_server thật vào service để speak_text dùng reserve + publish thật.
        self.service.camera_server = real_camera
        real_camera.STATE_LOCK = threading.Lock()
        real_camera.STATE = {
            "user_emotion": "neutral",
            "face_detected": False,
            "speaking": False,
            "thinking": False,
        }

        mouth_calls = []
        self.service.ws_server.send_mouth_active.side_effect = (
            lambda active, message_id=None: mouth_calls.append((active, message_id))
        )

        published_ids = []

        def publish_capture(audio_bytes, timeout=4.0, max_retries=3, message_id=None, raw_payload=False):
            published_ids.append(message_id)
            # Đăng ký segment trước khi giả ACK để _on_audio_ack không bỏ qua.
            real_camera.track_turn_segment(message_id, audio_bytes)
            # Mô phỏng Pi ACK playing rồi played cùng ID trong lúc publish.
            real_camera._on_audio_ack_status(message_id, "playing")
            real_camera._on_audio_ack_status(message_id, "played")
            return True

        real_camera.publish_audio_to_pi = publish_capture
        try:
            with patch("robot_backend.download_tts", return_value=b"\x00" * 8000):
                self.service.speak_text("Xin chào, em là Adam.")
        finally:
            real_camera.publish_audio_to_pi = original_publish
            if original_get_turn_segments is not None:
                real_camera.get_turn_segments = original_get_turn_segments
            if original_wait_for_turn_audio_playback is not None:
                real_camera.wait_for_turn_audio_playback = original_wait_for_turn_audio_playback
            real_camera._MQTT_CLIENT = original_mqtt_client
            if original_state is not None:
                real_camera.STATE = original_state
            if original_state_lock is not None:
                real_camera.STATE_LOCK = original_state_lock
            real_camera._ACK_RESULTS.clear()
            real_camera.clear_active_playing()

        # Audio publish phải dùng đúng ID đã reserve (không tự sinh ID khác).
        self.assertTrue(published_ids)
        reserved_id = published_ids[0]
        self.assertIsNotNone(reserved_id)
        self.assertTrue(reserved_id.startswith("adam_msg_"))
        # Subtitle tagged phải dùng cùng ID với audio publish.
        subtitle_calls = [
            call for call in self.service.ws_server.send_subtitle.call_args_list
            if call.kwargs.get("message_id") == reserved_id
        ]
        self.assertTrue(subtitle_calls, "Subtitle phải được tag cùng message_id với audio publish")

        # ACK playing/played cùng ID phải mở rồi đóng miệng.
        self.assertIn((True, reserved_id), mouth_calls)
        self.assertIn((False, reserved_id), mouth_calls)
        self.assertNotIn(reserved_id, self.service._playing_segments)

    def test_stale_ack_after_begin_turn_does_not_open_mouth(self):
        """ACK cũ sau begin_turn (không thuộc turn segments) không mở miệng."""
        # Turn hiện hành chỉ có new_seg
        self.service.camera_server.get_turn_segments.return_value = [
            {"message_id": "new_seg"},
        ]
        self.service.ws_server.send_mouth_active.reset_mock()

        # ACK cũ cho seg cũ không thuộc turn hiện hành -> bỏ qua
        self.service._on_audio_ack("old_seg", "playing")
        self.assertNotIn("old_seg", self.service._playing_segments)
        self.service.ws_server.send_mouth_active.assert_not_called()

        # ACK cũ played/failed cũng không đóng/mở miệng sai
        self.service._on_audio_ack("old_seg", "played")
        self.service._on_audio_ack("old_seg", "failed")
        self.service.ws_server.send_mouth_active.assert_not_called()

        # ACK cho segment hiện hành vẫn hoạt động bình thường
        self.service._on_audio_ack("new_seg", "playing")
        self.assertIn("new_seg", self.service._playing_segments)
        self.service.ws_server.send_mouth_active.assert_called_with(True, message_id="new_seg")

    def test_terminal_segment_ack_playing_does_not_reopen_mouth(self):
        """Segment đã terminal (played/failed) không mở lại miệng khi ACK playing đến muộn."""
        self.service.camera_server.get_turn_segments.return_value = [
            {"message_id": "seg_done", "status": "played"},
        ]
        self.service.ws_server.send_mouth_active.reset_mock()

        self.service._on_audio_ack("seg_done", "playing")
        self.assertNotIn("seg_done", self.service._playing_segments)
        self.service.ws_server.send_mouth_active.assert_not_called()

    def test_playing_played_failed_sequence_same_id(self):
        """Chuỗi ACK playing -> played -> failed cùng ID đóng/mở miệng đúng."""
        seg_id = "seg_seq"
        self.service.camera_server.get_turn_segments.return_value = [
            {"message_id": seg_id},
        ]
        self.service.ws_server.send_mouth_active.reset_mock()

        self.service._on_audio_ack(seg_id, "playing")
        self.assertIn(seg_id, self.service._playing_segments)
        self.service.ws_server.send_mouth_active.assert_called_with(True, message_id=seg_id)

        self.service.ws_server.send_mouth_active.reset_mock()
        self.service._on_audio_ack(seg_id, "played")
        self.assertNotIn(seg_id, self.service._playing_segments)
        self.service.ws_server.send_mouth_active.assert_called_with(False, message_id=seg_id)

        # failed sau played không mở lại miệng
        self.service.ws_server.send_mouth_active.reset_mock()
        self.service._on_audio_ack(seg_id, "failed")
        self.assertNotIn(seg_id, self.service._playing_segments)
        self.service.ws_server.send_mouth_active.assert_not_called()

    def test_playing_played_failed_sequence_for_current_turn(self):
        """Chuỗi playing/played/failed cho ID thuộc turn hiện hành xử lý đúng."""
        self.service.camera_server.get_turn_segments.return_value = [
            {"message_id": "seg_a"},
            {"message_id": "seg_b"},
        ]

        # playing seg_a -> mở
        self.service._on_audio_ack("seg_a", "playing")
        self.assertIn("seg_a", self.service._playing_segments)

        # playing seg_b -> vẫn mở
        self.service._on_audio_ack("seg_b", "playing")
        self.assertEqual(len(self.service._playing_segments), 2)

        # played seg_a -> còn seg_b, chưa đóng
        self.service.ws_server.send_mouth_active.reset_mock()
        self.service._on_audio_ack("seg_a", "played")
        self.service.ws_server.send_mouth_active.assert_not_called()

        # failed seg_b -> hết segment, đóng miệng
        self.service.ws_server.send_mouth_active.reset_mock()
        self.service._on_audio_ack("seg_b", "failed")
        self.assertEqual(len(self.service._playing_segments), 0)
        self.service.ws_server.send_mouth_active.assert_called_with(False, message_id="seg_b")

    def test_force_close_mouth_clears_active_set(self):
        """Force close mouth xóa sạch active set và gửi send_mouth_active(False)."""
        self.service._playing_segments.add("seg_orphan_1")
        self.service._playing_segments.add("seg_orphan_2")

        self.service._force_close_mouth()
        self.assertEqual(len(self.service._playing_segments), 0)
        self.service.ws_server.send_mouth_active.assert_called_with(False)

    def test_stop_speaking_action_forces_mouth_closed(self):
        """Khi nhận action stop_speaking từ Tablet, miệng bị ép đóng ngay lập tức."""
        self.service._playing_segments.add("seg_live")
        self.service.handle_tablet_action("stop_speaking", {})

        self.assertEqual(len(self.service._playing_segments), 0)
        self.service.ws_server.send_mouth_active.assert_called_with(False)
        self.service.ws_server.send_speaking.assert_called_with(False)

    def test_cancel_current_audio_closes_caption_without_error_or_late_reopen(self):
        self.service.camera_server.get_turn_segments.return_value = [
            {'message_id':'current', 'status':'playing'}]
        self.service._playing_segments.add('current')
        self.service._record_system_error = MagicMock()
        self.service._on_audio_ack('current', 'cancelled')
        self.service.ws_server.send_subtitle.assert_called_with('', message_id='current')
        self.assertFalse(self.service._playing_segments)
        self.service._record_system_error.assert_not_called()
        self.service.camera_server.get_turn_segments.return_value = [
            {'message_id':'current', 'cancel_requested':True}]
        self.service.ws_server.send_mouth_active.reset_mock()
        self.service._on_audio_ack('current', 'playing')
        self.service.ws_server.send_mouth_active.assert_not_called()
        self.service._on_audio_ack('old_turn', 'cancelled')
        self.service.ws_server.send_mouth_active.assert_not_called()

    def test_tablet_stop_requests_current_pi_audio_cancellation(self):
        self.service.camera_server.cancel_turn_audio.return_value = ['current']
        self.service.handle_tablet_action('stop_speaking', {})
        self.service.camera_server.cancel_turn_audio.assert_called_once_with()
        self.service.ws_server.send_subtitle.assert_called_with('', message_id='current')
        self.assertTrue(robot_backend._CURRENT_INTERRUPT.is_set())

    def test_demo_request_triggers_explicit_restricted_emotion(self):
        """Câu hỏi yêu cầu demo biểu cảm restricted kích hoạt đúng emotion demo và cue."""
        demo_q = "Adam hãy biểu cảm rất tức giận"
        self.service.assistant.stream_answer.return_value = ["Dạ em đang thể hiện đây ạ."]

        with patch("robot_backend.download_tts", return_value=None):
            self.service.process_question(demo_q)

        # Kiểm tra send_emotion nhận SUPER_ANGRY
        sent_emotions = [call.args[0] for call in self.service.ws_server.send_emotion.call_args_list if call.args]
        self.assertIn(AdamEmotion.SUPER_ANGRY, sent_emotions)
        # Kiểm tra emotion_cue nhận SUPER_ANGRY với source explicit_demo
        calls = [
            call for call in self.service.ws_server.send_emotion_cue.call_args_list
            if call.args and call.args[0] == AdamEmotion.SUPER_ANGRY
        ]
        self.assertGreater(len(calls), 0)
        self.assertEqual(calls[0].kwargs.get("source"), "explicit_demo")

        # Kiểm tra runtime count và unused_emotions telemetry phản ánh đúng demo
        counts = self.service.get_emotion_runtime_counts()
        self.assertGreaterEqual(counts.get(AdamEmotion.SUPER_ANGRY, 0), 1)
        unused = self.service.emotion_policy.get_unused_emotions()
        self.assertNotIn(AdamEmotion.SUPER_ANGRY, unused)

    def test_gaze_bridge_gesture_bypass_and_dedup(self):
        """GazeBridge forward gesture ngay lập tức và dedup qua sequence number."""
        ws_mock = MagicMock()
        bridge = GazeBridge(ws_mock, send_hz=10.0)

        # 1. Payload có gesture mới seq=1 -> bypass rate limit và forward
        p1 = {
            "face_detected": True,
            "face_x": 0.2,
            "face_y": -0.1,
            "face_quality": 0.9,
            "gesture": "smile",
            "gesture_seq": 1,
            "gesture_session_id": "sess_1",
        }
        res1 = bridge.handle(p1)
        self.assertTrue(res1)
        ws_mock.send_gaze.assert_called_once()
        _, kwargs1 = ws_mock.send_gaze.call_args
        self.assertEqual(kwargs1.get("gesture"), "smile")
        self.assertEqual(kwargs1.get("gesture_seq"), 1)
        self.assertEqual(kwargs1.get("gesture_session_id"), "sess_1")

        # 2. Payload tiếp theo cùng gesture_seq=1 trong khoảng thời gian ngắn -> không lặp lại gesture
        ws_mock.send_gaze.reset_mock()
        p2 = dict(p1)
        # Clock chưa đủ thời gian interval và gesture_seq không tăng -> bị chặn
        res2 = bridge.handle(p2)
        self.assertFalse(res2)
        ws_mock.send_gaze.assert_not_called()

        # 3. Payload với gesture_seq=2 mới -> forward ngay lập tức
        p3 = {
            "face_detected": True,
            "face_x": 0.2,
            "face_y": -0.1,
            "face_quality": 0.9,
            "gesture": "wink",
            "gesture_seq": 2,
            "gesture_session_id": "sess_1",
        }
        res3 = bridge.handle(p3)
        self.assertTrue(res3)
        ws_mock.send_gaze.assert_called_once()
        _, kwargs3 = ws_mock.send_gaze.call_args
        self.assertEqual(kwargs3.get("gesture"), "wink")
        self.assertEqual(kwargs3.get("gesture_seq"), 2)

        # 4. Camera restart với session mới: seq quay về 1 -> forward ngay lập tức
        ws_mock.send_gaze.reset_mock()
        p4 = {
            "face_detected": True,
            "face_x": 0.2,
            "face_y": -0.1,
            "face_quality": 0.9,
            "gesture": "blink",
            "gesture_seq": 1,
            "gesture_session_id": "sess_restart_2",
        }
        res4 = bridge.handle(p4)
        self.assertTrue(res4)
        ws_mock.send_gaze.assert_called_once()
        _, kwargs4 = ws_mock.send_gaze.call_args
        self.assertEqual(kwargs4.get("gesture"), "blink")
        self.assertEqual(kwargs4.get("gesture_seq"), 1)
        self.assertEqual(kwargs4.get("gesture_session_id"), "sess_restart_2")


if __name__ == "__main__":
    unittest.main()
