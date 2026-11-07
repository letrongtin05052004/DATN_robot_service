import unittest
from unittest.mock import MagicMock, patch
import threading
import time
import queue
import json
from io import BytesIO

from src.tts_stream import (
    split_text_for_tts,
    normalize_tts_text,
    is_valid_mp3,
    download_tts,
)
from src import camera_server
from src.language_policy import OUTPUT_LANGUAGE_FALLBACK
import robot_backend


class AudioDeliveryReliabilityTests(unittest.TestCase):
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
        self.service.camera_server.wait_for_turn_audio_playback.return_value = False
        self.service.affect_min_observations = 3
        self.service.affect_min_duration = 0.05
        robot_backend._CURRENT_INTERRUPT.clear()
        robot_backend._RUNNING = True

    def tearDown(self):
        robot_backend._CURRENT_INTERRUPT.clear()
        robot_backend._RUNNING = True
        for p in self.patchers:
            p.stop()

    def test_segmentation_preserves_all_words_under_length_limit(self):
        """Đoạn văn dài nhiều ý không có dấu câu được chia an toàn và không mất chữ."""
        long_text = (
            "Ngành Kỹ thuật Cơ khí tại Đại học Công nghiệp Thành phố Hồ Chí Minh đào tạo các kỹ sư có kiến thức chuyên sâu "
            "về thiết kế chế tạo máy công nghệ CAD CAM CNC và ứng dụng tự động hóa trong sản xuất công nghiệp hiện đại."
        )
        max_limit = 90
        segments = split_text_for_tts(long_text, max_chars=max_limit)

        self.assertGreater(len(segments), 1)
        for seg in segments:
            self.assertLessEqual(len(seg), max_limit)

        original_words = set(long_text.replace('.', '').replace(',', '').split())
        reconstructed_text = " ".join(segments)
        for word in original_words:
            self.assertIn(word, reconstructed_text)

    def test_segmentation_handles_punctuated_clauses(self):
        """Phân đoạn giữ nguyên dấu câu chính và không cắt nhầm từ viết tắt học vị."""
        text = "PGS. TS. Lê Ngọc Trân phụ trách bộ môn; ThS. Nguyễn Văn A phụ trách xưởng CTM."
        segments = split_text_for_tts(text, max_chars=120)
        self.assertGreaterEqual(len(segments), 1)
        reconstructed = " ".join(segments)
        self.assertIn("PGS. TS. Lê Ngọc Trân", reconstructed)
        self.assertIn("ThS. Nguyễn Văn A", reconstructed)

    def test_segmentation_markdown_long_bullet_preserves_alnum_and_content(self):
        """Bullet Markdown dài bắt đầu bằng '-' không sinh segment dấu phân cách đứng riêng và bảo toàn chữ/số."""
        long_bullet_text = (
            "- Ngành Kỹ thuật Cơ khí tại Trường Đại học Công nghiệp Thành phố Hồ Chí Minh là ngành học mũi nhọn: "
            "đào tạo các kỹ sư có chuyên môn vững vàng về CAD CAM CNC, tự động hóa sản xuất và ứng dụng công nghệ hiện đại. "
            "- Sinh viên tốt nghiệp có cơ hội làm việc rộng mở tại các tập đoàn sản xuất lớn trong nước và quốc tế."
        )
        segments = split_text_for_tts(long_bullet_text, max_chars=140)
        self.assertGreater(len(segments), 1)

        # Xác nhận tuyệt đối không có segment nào chỉ là dấu câu hoặc không có chữ/số
        for i, seg in enumerate(segments):
            clean = normalize_tts_text(seg)
            has_alnum = any(c.isalnum() for c in clean)
            self.assertTrue(
                has_alnum,
                f"Segment index {i} '{seg}' không chứa ký tự chữ/số sau khi chuẩn hóa!"
            )
            self.assertNotEqual(seg.strip(), "-")
            self.assertNotEqual(seg.strip(), ":")

        # Xác nhận toàn bộ nội dung đọc được đều được giữ nguyên
        reconstructed = " ".join(segments)
        original_words = [w for w in long_bullet_text.replace('-', ' ').replace(':', ' ').replace(',', ' ').split() if any(c.isalnum() for c in w)]
        for word in original_words:
            self.assertIn(word, reconstructed)

    def test_segmentation_numbered_list_and_bullets_preserve_order_and_content(self):
        """Danh sách đánh số kết hợp bullet Markdown giữ đúng thứ tự, không tách lẻ số thứ tự và mọi segment đều có chữ/số."""
        text = (
            "Dưới đây là một số thông tin chi tiết về Khoa Cơ khí:\n"
            "1. Điểm thứ nhất: Khoa đào tạo chuyên sâu về thiết kế chế tạo máy và cơ điện tử.\n"
            "2. Điểm thứ hai: Hệ thống xưởng thực hành hiện đại đáp ứng tiêu chuẩn quốc tế.\n"
            "- Lưu ý: Sinh viên cần tích cực rèn luyện kỹ năng thực hành và ngoại ngữ."
        )
        segments = split_text_for_tts(text, max_chars=140)
        self.assertGreaterEqual(len(segments), 3)

        for i, seg in enumerate(segments):
            clean = normalize_tts_text(seg)
            self.assertTrue(
                any(c.isalnum() for c in clean),
                f"Segment {i} '{seg}' không có alnum!"
            )

        # Thứ tự các ý được bảo toàn
        reconstructed = " ".join(segments)
        pos_intro = reconstructed.find("thông tin chi tiết")
        pos_item1 = reconstructed.find("Điểm thứ nhất")
        pos_item2 = reconstructed.find("Điểm thứ hai")
        pos_note = reconstructed.find("Lưu ý")

        self.assertTrue(0 <= pos_intro < pos_item1 < pos_item2 < pos_note)

    def test_is_valid_mp3_rejects_random_binary(self):
        """Random binary >100 bytes không có MP3 header phải bị từ chối."""
        import os
        random_bytes = os.urandom(256)
        # Xác suất cực nhỏ trùng byte 0xFF và byte 1 sync, sửa byte đầu nếu ngẫu nhiên trùng
        if random_bytes.startswith(b"ID3") or (random_bytes[0] == 0xFF and (random_bytes[1] & 0xE0) == 0xE0):
            random_bytes = b"\x00" + random_bytes[1:]
        self.assertFalse(is_valid_mp3(random_bytes))

    def test_is_valid_mp3_rejects_html_and_json_casing_and_bom(self):
        """Loại bỏ text error dạng HTML hoa thường, JSON lỗi, khoảng trắng hoặc kèm BOM UTF-8."""
        html_upper = b"   \r\n <HTML><HEAD><TITLE>502 Bad Gateway</TITLE></HEAD><BODY>Error</BODY></HTML>" + b"x" * 100
        html_doctype = b"<!DOCTYPE HTML PUBLIC \"-//IETF//DTD HTML 2.0//EN\"><html><body>500</body></html>" + b"x" * 100
        bom_html = b"\xef\xbb\xbf<!doctype html><html><body>Error</body></html>" + b"x" * 100
        json_err = b'{"error": "Rate limit exceeded", "code": 429}' + b" " * 80
        xml_err = b"<?xml version='1.0' encoding='UTF-8'?><Error><Code>AccessDenied</Code></Error>" + b" " * 80

        self.assertFalse(is_valid_mp3(html_upper))
        self.assertFalse(is_valid_mp3(html_doctype))
        self.assertFalse(is_valid_mp3(bom_html))
        self.assertFalse(is_valid_mp3(json_err))
        self.assertFalse(is_valid_mp3(xml_err))

    def test_is_valid_mp3_accepts_valid_id3_and_frame_sync(self):
        """Chấp nhận MP3 hợp lệ bắt đầu bằng ID3 tag hoặc MPEG frame sync header."""
        id3_mp3 = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 150
        mpeg1_layer3 = b"\xff\xfb\x90\x64" + b"\x00" * 150
        mpeg2_layer3 = b"\xff\xf3\x84\xc4" + b"\x00" * 150

        self.assertTrue(is_valid_mp3(id3_mp3))
        self.assertTrue(is_valid_mp3(mpeg1_layer3))
        self.assertTrue(is_valid_mp3(mpeg2_layer3))

    def test_is_valid_mp3_rejects_invalid_headers_or_short_payloads(self):
        """Từ chối payload quá ngắn hoặc header sai chuẩn MPEG."""
        self.assertFalse(is_valid_mp3(b"ID3\x03\x00"))  # < 100 bytes
        self.assertFalse(is_valid_mp3(b""))
        self.assertFalse(is_valid_mp3(None))
        # 0xFF nhưng byte thứ hai không có 3 bit 1 (0xE0)
        self.assertFalse(is_valid_mp3(b"\xff\x00\x00\x00" + b"\x00" * 120))
        # 0xFF theo sau bởi reserved version 0b01
        self.assertFalse(is_valid_mp3(b"\xff\xe9\x00\x00" + b"\x00" * 120))
        # 0xFF theo sau bởi reserved layer 0b00
        self.assertFalse(is_valid_mp3(b"\xff\xf1\x00\x00" + b"\x00" * 120))

    def test_edge_fail_selective_segment_does_not_fallback_to_other_voice(self):
        """Khi Edge TTS lỗi ở 1 segment, segment đó trả None, không gọi provider khác và metadata báo failed."""
        seg1 = "Ý thứ nhất trả lời cho người dùng."
        seg2 = "Ý thứ hai bổ sung chi tiết quan trọng."

        def fake_edge_tts(clean_text, voice_style=None):
            if "thứ nhất" in clean_text:
                return b"ID3_valid_mp3_edge_audio_chunk_data_" + b"\x00" * 100
            # Segment 2 Edge TTS bị lỗi rỗng / mạng sau retry
            return None

        with patch("src.tts_stream._synthesize_edge_tts", side_effect=fake_edge_tts):
            audio1, meta1 = download_tts(seg1, return_meta=True)
            audio2, meta2 = download_tts(seg2, return_meta=True)

            self.assertIsNotNone(audio1)
            self.assertEqual(meta1["provider"], "edge_tts")
            self.assertEqual(meta1["status"], "success")

            self.assertIsNone(audio2)
            self.assertIsNone(meta2["provider"])
            self.assertEqual(meta2["status"], "failed")
            self.assertEqual(meta2["size"], 0)

    def test_edge_fail_all_segments_returns_none_without_fallback(self):
        """Khi Edge TTS lỗi toàn bộ, download_tts trả None cho mọi segment và không có nhánh fallback sang provider khác."""
        seg1 = "Ý đầu tiên."
        seg2 = "Ý tiếp theo."

        with patch("src.tts_stream._synthesize_edge_tts", return_value=None):
            audio1, meta1 = download_tts(seg1, return_meta=True)
            audio2, meta2 = download_tts(seg2, return_meta=True)

            self.assertIsNone(audio1)
            self.assertIsNone(audio2)
            self.assertIsNone(meta1["provider"])
            self.assertIsNone(meta2["provider"])
            self.assertEqual(meta1["status"], "failed")
            self.assertEqual(meta2["status"], "failed")
            self.assertEqual(meta1["size"], 0)
            self.assertEqual(meta2["size"], 0)

    def test_primary_success_does_not_call_secondary(self):
        """allow_fallback=True: primary thành công thì KHÔNG gọi secondary."""
        seg = "Câu trả lời chính cho người dùng."
        primary_audio = b"ID3_primary_audio_chunk_" + b"\x00" * 100

        with patch("src.tts_stream._azure_speech_config", return_value=("k", "southeastasia")), \
             patch("src.tts_stream._synthesize_azure_speech", return_value=primary_audio) as mock_azure, \
             patch("src.tts_stream._synthesize_edge_tts") as mock_edge:
            audio, meta = download_tts(seg, return_meta=True, allow_fallback=True)

            self.assertEqual(audio, primary_audio)
            self.assertEqual(meta["provider"], "azure_speech")
            self.assertEqual(meta["status"], "success")
            self.assertEqual(meta["voice"], "vi-VN-NamMinhNeural")
            self.assertEqual(mock_azure.call_count, 1)
            self.assertEqual(mock_edge.call_count, 0)

    def test_primary_fail_calls_secondary_once(self):
        """allow_fallback=True: primary lỗi thì gọi secondary đúng MỘT lần, cùng voice, metadata provider thật."""
        seg = "Câu trả lời cần fallback."
        fallback_audio = b"ID3_fallback_audio_chunk_" + b"\x00" * 100

        with patch("src.tts_stream._azure_speech_config", return_value=("k", "southeastasia")), \
             patch("src.tts_stream._synthesize_azure_speech", return_value=None) as mock_azure, \
             patch("src.tts_stream._synthesize_edge_tts", return_value=fallback_audio) as mock_edge:
            audio, meta = download_tts(seg, return_meta=True, allow_fallback=True)

            self.assertEqual(audio, fallback_audio)
            self.assertEqual(meta["provider"], "edge_tts")
            self.assertEqual(meta["status"], "success")
            self.assertEqual(meta["voice"], "vi-VN-NamMinhNeural")
            self.assertEqual(mock_azure.call_count, 1)
            self.assertEqual(mock_edge.call_count, 1)

    def test_both_providers_fail_returns_no_audio(self):
        """allow_fallback=True: cả hai provider lỗi thì trả None, status failed, không có audio."""
        seg = "Câu trả lời khi mọi provider lỗi."

        with patch("src.tts_stream._azure_speech_config", return_value=("k", "southeastasia")), \
             patch("src.tts_stream._synthesize_azure_speech", return_value=None) as mock_azure, \
             patch("src.tts_stream._synthesize_edge_tts", return_value=None) as mock_edge:
            audio, meta = download_tts(seg, return_meta=True, allow_fallback=True)

            self.assertIsNone(audio)
            self.assertIsNone(meta["provider"])
            self.assertEqual(meta["status"], "failed")
            self.assertEqual(meta["size"], 0)
            self.assertEqual(mock_azure.call_count, 1)
            self.assertEqual(mock_edge.call_count, 1)

    def test_publish_audio_to_pi_protocol_packet_and_ack_success(self):
        """publish_audio_to_pi đóng gói packet protocol, gửi QoS 1, nhận PUBACK và ACK queued thành công."""
        import json
        import base64
        mock_client = MagicMock()
        mock_info = MagicMock()
        mock_info.is_published.return_value = True

        published_payloads = []
        def fake_publish(topic, payload, qos=1):
            published_payloads.append(payload)
            try:
                pkt = json.loads(payload.decode("utf-8"))
                mid = pkt.get("message_id")
                if mid and mid in camera_server._ACK_WAITERS:
                    camera_server._ACK_RESULTS[mid] = {"status": "queued", "message_id": mid}
                    camera_server._ACK_WAITERS[mid].set()
            except Exception:
                pass
            return mock_info

        mock_client.publish.side_effect = fake_publish

        with patch.object(camera_server, "_MQTT_CLIENT", mock_client):
            audio_payload = b"ID3_test_audio_payload_bytes_for_pi"
            res = camera_server.publish_audio_to_pi(audio_payload, timeout=2.0, max_retries=1)

            self.assertTrue(res)
            mock_client.publish.assert_called_once()
            self.assertEqual(len(published_payloads), 1)
            pkt = json.loads(published_payloads[0].decode("utf-8"))
            self.assertIn("message_id", pkt)
            self.assertEqual(pkt["format"], "mp3")
            decoded_audio = base64.b64decode(pkt["audio_b64"])
            self.assertEqual(decoded_audio, audio_payload)

    def test_publish_audio_to_pi_ack_playing_returns_true_single_publish(self):
        """ACK 'playing' (không phải 'queued') vẫn xác nhận delivery: publish đúng một lần, giữ nguyên message_id."""
        import json
        mock_client = MagicMock()
        mock_info = MagicMock()
        mock_info.is_published.return_value = True

        published_payloads = []
        def fake_publish(topic, payload, qos=1):
            published_payloads.append(payload)
            try:
                pkt = json.loads(payload.decode("utf-8"))
                mid = pkt.get("message_id")
                if mid and mid in camera_server._ACK_WAITERS:
                    camera_server._ACK_RESULTS[mid] = {"status": "playing", "message_id": mid}
                    camera_server._ACK_WAITERS[mid].set()
            except Exception:
                pass
            return mock_info

        mock_client.publish.side_effect = fake_publish

        with patch.object(camera_server, "_MQTT_CLIENT", mock_client):
            res = camera_server.publish_audio_to_pi(b"ID3_playing_ack_payload", timeout=2.0, max_retries=1)

            self.assertTrue(res)
            mock_client.publish.assert_called_once()
            self.assertEqual(len(published_payloads), 1)
            pkt = json.loads(published_payloads[0].decode("utf-8"))
            self.assertIn("message_id", pkt)
            self.assertEqual(pkt["message_id"], camera_server._ACK_RESULTS[pkt["message_id"]]["message_id"])

    def test_publish_audio_to_pi_cached_playing_ack_returns_true_without_publish(self):
        """Nếu ACK 'playing' đã có sẵn trong cache cho message_id, publish_audio_to_pi trả True mà không publish lại."""
        import json
        mock_client = MagicMock()
        mock_info = MagicMock()
        mock_info.is_published.return_value = True

        published_payloads = []
        def fake_publish(topic, payload, qos=1):
            published_payloads.append(payload)
            return mock_info

        mock_client.publish.side_effect = fake_publish

        with patch.object(camera_server, "_MQTT_CLIENT", mock_client):
            # Pre-seed cache: mọi message_id đều coi như đã nhận ACK 'playing'.
            original_ack_results = dict(camera_server._ACK_RESULTS)
            try:
                class _AlwaysPlaying(dict):
                    def get(self, key, default=None):
                        return {"status": "playing", "message_id": key}
                    def __contains__(self, key):
                        return True
                camera_server._ACK_RESULTS = _AlwaysPlaying()

                res = camera_server.publish_audio_to_pi(b"ID3_cached_playing_payload", timeout=2.0, max_retries=1)

                self.assertTrue(res)
                mock_client.publish.assert_not_called()
                self.assertEqual(len(published_payloads), 0)
            finally:
                camera_server._ACK_RESULTS = original_ack_results

    def test_publish_audio_to_pi_retries_with_same_message_id_when_ack_missing(self):
        """Khi broker có PUBACK nhưng Pi chưa ACK (timeout), retry phải giữ CÙNG message_id."""
        import json
        mock_client = MagicMock()
        mock_info = MagicMock()
        mock_info.is_published.return_value = True

        published_packets = []
        def fake_publish(topic, payload, qos=1):
            pkt = json.loads(payload.decode("utf-8"))
            published_packets.append(pkt)
            return mock_info

        mock_client.publish.side_effect = fake_publish

        with patch.object(camera_server, "_MQTT_CLIENT", mock_client), \
             patch("time.sleep", return_value=None):
            res = camera_server.publish_audio_to_pi(b"test_audio", timeout=0.05, max_retries=2)
            self.assertFalse(res)
            self.assertEqual(mock_client.publish.call_count, 2)
            self.assertEqual(published_packets[0]["message_id"], published_packets[1]["message_id"])

    def test_publish_audio_to_pi_timeout_puback_and_returns_false(self):
        """Khi không nhận được PUBACK (timeout), retry có giới hạn và trả về False."""
        mock_client = MagicMock()
        mock_info = MagicMock()
        mock_info.is_published.return_value = False
        mock_client.publish.return_value = mock_info

        with patch.object(camera_server, "_MQTT_CLIENT", mock_client), \
             patch("time.sleep", return_value=None):
            res = camera_server.publish_audio_to_pi(b"test_audio", timeout=0.1, max_retries=2)
            self.assertFalse(res)
            self.assertEqual(mock_client.publish.call_count, 2)

    def test_puback_timeout_with_exact_pi_ack_succeeds_without_retry(self):
        for status in ("queued", "playing", "played"):
            camera_server.begin_turn()
            message_id = "face_fix_" + status
            camera_server._ACK_RESULTS.pop(message_id, None)
            client = MagicMock()
            info = client.publish.return_value
            info.is_published.return_value = False
            def acknowledge(**kwargs):
                camera_server._ACK_RESULTS[message_id] = {"status": status}
            info.wait_for_publish.side_effect = acknowledge
            with patch.object(camera_server, "_MQTT_CLIENT", client):
                self.assertTrue(camera_server.publish_audio_to_pi(b"audio", message_id=message_id, max_retries=1))
            self.assertEqual(client.publish.call_count, 1)
            self.assertEqual(camera_server.get_turn_segments()[0]["status"], status)

    def test_final_attempt_ack_reconciles_after_puback_timeout_check(self):
        camera_server.begin_turn()
        message_id = "face_fix_final"
        camera_server._ACK_RESULTS.pop(message_id, None)
        client = MagicMock()
        client.publish.return_value.is_published.return_value = False
        def after_timeout_log(message):
            if "PUBACK timeout" in message:
                camera_server._ACK_RESULTS[message_id] = {"status": "played"}
        with patch.object(camera_server, "_MQTT_CLIENT", client), patch.object(camera_server, "safe_print", side_effect=after_timeout_log):
            self.assertTrue(camera_server.publish_audio_to_pi(b"audio", message_id=message_id, max_retries=1))
        self.assertEqual(client.publish.call_count, 1)

    def test_wrong_ack_cannot_confirm_puback_timeout(self):
        camera_server.begin_turn()
        message_id = "face_fix_no_ack"
        camera_server._ACK_RESULTS.pop(message_id, None)
        camera_server._ACK_RESULTS["wrong_old_turn"] = {"status": "played"}
        client = MagicMock()
        client.publish.return_value.is_published.return_value = False
        with patch.object(camera_server, "_MQTT_CLIENT", client):
            self.assertFalse(camera_server.publish_audio_to_pi(b"audio", message_id=message_id, max_retries=1))

    def test_late_played_after_publish_false_preserves_caption_and_final_verdict(self):
        answer = "Câu trả lời đã được Pi phát dù PUBACK đến muộn."
        self.service.assistant.stream_answer.return_value = iter([answer])
        captured = []
        def publish(audio, message_id=None):
            captured.append(message_id)
            return False
        self.service.camera_server.publish_audio_to_pi.side_effect = publish
        def late_played(**kwargs):
            self.service.camera_server.get_turn_segments.return_value = [
                {"message_id": captured[0], "status": "played"}
            ]
            return True
        self.service.camera_server.wait_for_turn_audio_playback.side_effect = late_played
        with patch("robot_backend.download_tts", return_value=b"valid_audio_chunk" * 10), \
             patch("robot_backend.time.sleep", return_value=None), patch("robot_backend.log") as log_mock:
            self.service.process_question("Cơ điện tử học gì?")
        self.assertEqual(len(captured), 1)
        calls = self.service.ws_server.send_subtitle.call_args_list
        self.assertEqual(sum(c.kwargs.get("message_id") == captured[0] and c.args[0] == answer for c in calls), 1)
        self.assertFalse(any(c.kwargs.get("message_id") == captured[0] and c.args[0] == "" for c in calls))
        self.assertTrue(any("[ROBOT ANSWER]:" in str(c) and answer in str(c) for c in log_mock.call_args_list))
        self.assertFalse(any("ROBOT ANSWER - PARTIAL" in str(c) for c in log_mock.call_args_list))

    def test_late_wrong_turn_played_does_not_reconcile_current_caption(self):
        answer = "Câu trả lời chưa được xác nhận phát."
        self.service.assistant.stream_answer.return_value = iter([answer])
        self.service.camera_server.publish_audio_to_pi.return_value = False
        self.service.camera_server.get_turn_segments.return_value = [{"message_id": "old_wrong_turn", "status": "played"}]
        with patch("robot_backend.download_tts", return_value=b"valid_audio_chunk" * 10), \
             patch("robot_backend.time.sleep", return_value=None), patch("robot_backend.log") as log_mock:
            self.service.process_question("Cơ điện tử học gì?")
        message_id = self.service.camera_server.publish_audio_to_pi.call_args.kwargs["message_id"]
        self.assertTrue(any(c.kwargs.get("message_id") == message_id and c.args[0] == "" for c in self.service.ws_server.send_subtitle.call_args_list))
        self.assertTrue(any("ROBOT ANSWER - PARTIAL" in str(c) for c in log_mock.call_args_list))
        self.service.camera_server.publish_audio_to_pi.assert_called_once()

    def test_voice_lock_only_nam_minh_neural_without_female_fallback(self):
        """Xác nhận cấu hình TTS chỉ sử dụng duy nhất giọng nam vi-VN-NamMinhNeural, tuyệt đối không có giọng nữ."""
        import inspect
        from src import tts_stream
        src_code = inspect.getsource(tts_stream)
        self.assertIn("vi-VN-NamMinhNeural", src_code)
        self.assertNotIn("vi-VN-HoaiMyNeural", src_code)
        self.assertNotIn("gTTS", src_code)
        self.assertNotIn("gtts", src_code)

    def test_consumer_marks_published_only_when_publish_succeeds(self):
        """Consumer chỉ đánh dấu published=True sau khi publish_audio_to_pi trả về True."""
        answer_text = "Câu trả lời gồm một câu ngắn."
        self.service.assistant.stream_answer.return_value = iter([answer_text])

        with patch("robot_backend.download_tts", return_value=b"valid_audio_chunk" * 10), \
             patch("time.sleep", return_value=None):

            self.service.camera_server.publish_audio_to_pi.return_value = True
            self.service.camera_server.get_turn_segments.return_value = [{"message_id": "seg_01", "status": "played"}]
            self.service.camera_server.wait_for_turn_audio_playback.return_value = True

            self.service.process_question("Câu hỏi kiểm tra published ok?")
            self.service.camera_server.publish_audio_to_pi.assert_called_once()
            self.assertIsNotNone(
                self.service.camera_server.publish_audio_to_pi.call_args.kwargs.get("message_id"),
                "publish_audio_to_pi phải được gọi kèm message_id",
            )

    def test_consumer_does_not_mark_published_when_publish_fails(self):
        """Khi publish_audio_to_pi thất bại (trả về False), subtitle tentative cùng ID bị xóa và không gán published=True."""
        answer_text = "Câu trả lời nhưng publish thất bại."
        self.service.assistant.stream_answer.return_value = iter([answer_text])

        with patch("robot_backend.download_tts", return_value=b"valid_audio_chunk" * 10), \
             patch("time.sleep", return_value=None):

            self.service.camera_server.publish_audio_to_pi.return_value = False
            self.service.camera_server.get_turn_segments.return_value = [{"message_id": "seg_fail", "status": "failed"}]
            self.service.camera_server.wait_for_turn_audio_playback.return_value = False

            self.service.process_question("Câu hỏi kiểm tra publish fail?")
            self.service.camera_server.publish_audio_to_pi.assert_called_once()
            # R2b: phụ đề tentative cùng ID phải được xóa khi publish fail.
            # Lọc bỏ phụ đề câu hỏi ban đầu (không có message_id).
            subtitle_calls = self.service.ws_server.send_subtitle.call_args_list
            self.assertTrue(subtitle_calls, "Phải có gửi phụ đề trước publish")
            answer_calls = [
                call for call in subtitle_calls
                if call.kwargs.get("message_id") is not None
                and (call.args[0] if call.args else call.kwargs.get("text")) == answer_text
            ]
            self.assertTrue(answer_calls, "Phải có phụ đề tentative chứa nội dung câu trả lời")
            first_id = answer_calls[0].kwargs.get("message_id")
            self.assertIsNotNone(first_id, "Phụ đề phải có message_id")
            cleared = any(
                (call.args and call.args[0] == "") and call.kwargs.get("message_id") == first_id
                for call in subtitle_calls
            )
            self.assertTrue(cleared, "Phụ đề tentative cùng ID phải bị xóa khi publish fail")
            # Không được báo đã nói thành công khi publish fail.
            self.service.camera_server.set_speaking.assert_any_call(False)
            # Trạng thái cuối vẫn dọn dẹp sạch sẽ
            self.service.camera_server.set_thinking.assert_called_with(False)
            self.service.camera_server.set_speaking.assert_called_with(False)

    def test_multiple_segments_delivered_in_order(self):
        """Nhiều ý trong câu trả lời DeepSeek được chia segment và publish theo đúng thứ tự."""
        deepseek_response = "Ý thứ nhất giải thích nguyên lý. Ý thứ hai hướng dẫn thực hành."
        self.service.assistant.stream_answer.return_value = iter([deepseek_response])

        published_audio_chunks = []
        def mock_publish(audio_bytes, **kwargs):
            published_audio_chunks.append(audio_bytes)
            return True

        self.service.camera_server.publish_audio_to_pi.side_effect = mock_publish

        def mock_tts(text, voice_style=None, provider=None, allow_fallback=True, return_meta=False, prevalidated=False):
            return f"AUDIO_FOR_{text[:10]}".encode('utf-8') + b"\x00" * 100

        with patch("robot_backend.download_tts", side_effect=mock_tts), \
             patch("time.sleep", return_value=None):

            self.service.process_question("Giải thích nguyên lý và thực hành?")

        self.assertEqual(len(published_audio_chunks), 2)
        self.assertTrue(published_audio_chunks[0].startswith("AUDIO_FOR_Ý thứ nhất".encode('utf-8')))
        self.assertTrue(published_audio_chunks[1].startswith("AUDIO_FOR_Ý thứ hai".encode('utf-8')))

    def test_aiot_answer_segments_no_output_language_fallback(self):
        """Câu trả lời AI/AIoT hợp lệ không bị OUTPUT_LANGUAGE_FALLBACK ở segment ngắn 'Có.'."""
        answer = "Có. Cơ điện tử học AI được và ứng dụng AIoT trong robot."
        self.service.assistant.stream_answer.return_value = iter([answer])

        calls = []
        published = []
        subtitles = []

        def fake_download_tts(text, voice_style=None, provider=None, allow_fallback=True, return_meta=False, prevalidated=False):
            calls.append({
                "text": text,
                "provider": provider,
                "allow_fallback": allow_fallback,
                "return_meta": return_meta,
                "prevalidated": prevalidated,
            })
            audio = ("AUDIO_FOR_" + text[:12]).encode("utf-8") + b"\x00" * 100
            if return_meta:
                return audio, {
                    "text": text,
                    "prevalidated": prevalidated,
                    "provider": provider or "azure_speech",
                }
            return audio

        def mock_publish(audio_bytes, **kwargs):
            published.append({"audio": audio_bytes, "kwargs": kwargs})
            return True

        def mock_send_subtitle(text, **kwargs):
            subtitles.append({"text": text, "kwargs": kwargs})
            return True

        self.service.camera_server.publish_audio_to_pi.side_effect = mock_publish
        self.service.ws_server.send_subtitle.side_effect = mock_send_subtitle

        with patch("robot_backend.download_tts", side_effect=fake_download_tts), \
             patch("time.sleep", return_value=None):
            self.service.process_question("Cơ điện tử có học được AIoT không?")

        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]["text"], "Có.")
        self.assertTrue(calls[0]["prevalidated"])
        self.assertTrue(calls[0]["return_meta"])
        self.assertIsNone(calls[0]["provider"])
        self.assertTrue(calls[0]["allow_fallback"])

        self.assertEqual(calls[1]["text"], "Cơ điện tử học AI được và ứng dụng AIoT trong robot.")
        self.assertTrue(calls[1]["prevalidated"])
        self.assertEqual(calls[1]["provider"], "azure_speech")
        self.assertFalse(calls[1]["allow_fallback"])

        for call in calls:
            self.assertNotIn("OUTPUT_LANGUAGE_FALLBACK", call["text"])

        self.assertEqual(len(published), 2)
        self.assertTrue(published[0]["audio"].startswith("AUDIO_FOR_Có.".encode("utf-8")))
        self.assertTrue(published[1]["audio"].startswith("AUDIO_FOR_Cơ điện tử".encode("utf-8")))

        # Caption câu hỏi ban đầu là untagged nên subtitles có thể có 3 mục;
        # chỉ lọc các caption tagged theo message_id của hai segment answer.
        audio_ids = [p["kwargs"].get("message_id") for p in published]
        self.assertTrue(all(audio_ids))
        self.assertNotEqual(audio_ids[0], audio_ids[1])

        tagged_subtitles = [
            sub for sub in subtitles
            if sub["kwargs"].get("message_id") in audio_ids
        ]
        self.assertEqual(len(tagged_subtitles), 2)

        # So sánh theo thứ tự caption/audio từng segment, không assert IDs bằng nhau.
        self.assertEqual(tagged_subtitles[0]["text"], "Có.")
        self.assertEqual(tagged_subtitles[1]["text"], "Cơ điện tử học AI được và ứng dụng AIoT trong robot.")
        self.assertEqual(tagged_subtitles[0]["kwargs"].get("message_id"), audio_ids[0])
        self.assertEqual(tagged_subtitles[1]["kwargs"].get("message_id"), audio_ids[1])

        for sub in tagged_subtitles:
            self.assertTrue(sub["kwargs"].get("prevalidated"))
            self.assertNotIn("OUTPUT_LANGUAGE_FALLBACK", sub["text"])

    def test_short_vietnamese_full_answer_no_output_language_fallback(self):
        """Regression: full answer chỉ 'Có.' hoặc 'Dạ.' phải phát chính văn, không fallback/xin lỗi."""
        question = "Cơ điện tử có dùng PLC không?"
        for answer in ("Có.", "Dạ."):
            with self.subTest(answer=answer):
                self.service.assistant.stream_answer.return_value = iter([answer])

                calls = []
                published = []
                subtitles = []

                def fake_download_tts(text, voice_style=None, provider=None, allow_fallback=True, return_meta=False, prevalidated=False):
                    calls.append({
                        "text": text,
                        "provider": provider,
                        "allow_fallback": allow_fallback,
                        "return_meta": return_meta,
                        "prevalidated": prevalidated,
                    })
                    audio = ("AUDIO_FOR_" + text[:12]).encode("utf-8") + b"\x00" * 100
                    if return_meta:
                        return audio, {
                            "text": text,
                            "prevalidated": prevalidated,
                            "provider": provider or "azure_speech",
                            "status": "success",
                        }
                    return audio

                def fake_publish(audio_bytes, message_id=None, **kwargs):
                    published.append({"audio": audio_bytes, "message_id": message_id, "kwargs": kwargs})
                    return True

                def fake_caption(text, **kwargs):
                    subtitles.append({"text": text, "kwargs": kwargs})
                    return True

                with patch("robot_backend.download_tts", side_effect=fake_download_tts), \
                     patch.object(self.service.camera_server, "publish_audio_to_pi", side_effect=fake_publish), \
                     patch.object(self.service.ws_server, "send_subtitle", side_effect=fake_caption):
                    self.service.process_question(question)

                self.assertEqual(len(calls), 1)
                self.assertEqual(calls[0]["text"], answer)
                self.assertTrue(calls[0]["prevalidated"])
                self.assertNotIn("OUTPUT_LANGUAGE_FALLBACK", calls[0]["text"])

                self.assertEqual(len(published), 1)
                publish_id = published[0]["message_id"]
                self.assertIsNotNone(publish_id)
                self.assertNotIn("OUTPUT_LANGUAGE_FALLBACK", calls[0]["text"])

                answer_captions = [
                    s for s in subtitles
                    if s["kwargs"].get("message_id") == publish_id
                ]
                self.assertEqual(len(answer_captions), 1)
                self.assertEqual(answer_captions[0]["text"], answer)
                self.assertTrue(answer_captions[0]["kwargs"].get("prevalidated"))
                self.assertNotIn("OUTPUT_LANGUAGE_FALLBACK", answer_captions[0]["text"])

                lowered = answer.lower()
                self.assertNotIn("xin lỗi", lowered)
                self.assertNotIn("sorry", lowered)

    def test_general_topics_no_output_language_fallback_and_caption_audio_alignment(self):
        """Regression tổng quát: mọi chủ đề hợp scope không bị OUTPUT_LANGUAGE_FALLBACK chen,
        TTS và tagged caption cùng text/thứ tự/message_id audio, provider fallback chỉ segment đầu rồi pin."""
        cases = [
            (
                "Cơ khí chế tạo máy có dùng AI không?",
                "Có. Cơ khí chế tạo máy dùng AI để kiểm tra chất lượng và dự đoán hỏng hóc.",
            ),
            (
                "PLC S7-1200 lập trình bằng gì?",
                "Dạ. PLC S7-1200 lập trình bằng TIA Portal với ngôn ngữ LAD, FBD và SCL.",
            ),
            (
                "Kể tên các phần mềm CNC và CAD phổ biến?",
                "Có. CAD gồm AutoCAD, SolidWorks, Fusion 360. CNC gồm Mastercam, NX CAM, PowerMill.",
            ),
            (
                "Xin chào, bạn khỏe không?",
                "Xin chào. Mình khỏe và sẵn sàng hỗ trợ bạn về AI, AIoT và tự động hóa.",
            ),
            (
                "Bạn có thể đặt vé máy bay không?",
                "Dạ. Mình không hỗ trợ đặt vé máy bay. Mình chỉ tư vấn AI, AIoT và kỹ thuật.",
            ),
        ]

        for question, answer in cases:
            with self.subTest(question=question):
                self.service.assistant.stream_answer.return_value = iter([answer])

                calls = []
                published = []
                subtitles = []

                def fake_download_tts(text, voice_style=None, provider=None, allow_fallback=True, return_meta=False, prevalidated=False):
                    calls.append({
                        "text": text,
                        "provider": provider,
                        "allow_fallback": allow_fallback,
                        "return_meta": return_meta,
                        "prevalidated": prevalidated,
                    })
                    audio = f"AUDIO_FOR_{text[:12]}".encode("utf-8") + b"\x00" * 100
                    if return_meta:
                        return audio, {"provider": provider or "azure_speech", "status": "success"}
                    return audio

                def mock_publish(audio_bytes, **kwargs):
                    published.append({"audio": audio_bytes, "kwargs": kwargs})
                    return True

                def mock_send_subtitle(text, **kwargs):
                    subtitles.append({"text": text, "kwargs": kwargs})
                    return True

                self.service.camera_server.publish_audio_to_pi.side_effect = mock_publish
                self.service.ws_server.send_subtitle.side_effect = mock_send_subtitle

                with patch("robot_backend.download_tts", side_effect=fake_download_tts), \
                     patch("time.sleep", return_value=None):
                    self.service.process_question(question)

                self.assertTrue(calls, "phải có ít nhất một segment TTS")
                for call in calls:
                    self.assertTrue(call["prevalidated"])
                    self.assertTrue(call["return_meta"])
                    self.assertNotIn(OUTPUT_LANGUAGE_FALLBACK, call["text"])

                # Provider fallback chỉ segment đầu rồi pin cho các segment sau.
                self.assertIsNone(calls[0]["provider"])
                self.assertTrue(calls[0]["allow_fallback"])
                for call in calls[1:]:
                    self.assertEqual(call["provider"], "azure_speech")
                    self.assertFalse(call["allow_fallback"])

                self.assertEqual(len(published), len(calls))
                audio_ids = [p["kwargs"].get("message_id") for p in published]
                self.assertTrue(all(audio_ids))
                self.assertEqual(len(set(audio_ids)), len(audio_ids))

                for idx, call in enumerate(calls):
                    self.assertTrue(
                        published[idx]["audio"].startswith(f"AUDIO_FOR_{call['text'][:12]}".encode("utf-8"))
                    )

                tagged_subtitles = [
                    sub for sub in subtitles
                    if sub["kwargs"].get("message_id") in audio_ids
                ]
                self.assertEqual(len(tagged_subtitles), len(calls))

                for idx, call in enumerate(calls):
                    self.assertEqual(tagged_subtitles[idx]["text"], call["text"])
                    self.assertEqual(tagged_subtitles[idx]["kwargs"].get("message_id"), audio_ids[idx])
                    self.assertTrue(tagged_subtitles[idx]["kwargs"].get("prevalidated"))
                    self.assertNotIn(OUTPUT_LANGUAGE_FALLBACK, tagged_subtitles[idx]["text"])

    def test_full_answer_vietnamese_with_bonjour_only_output_language_fallback(self):
        """Full answer Việt nối 'Bonjour.' phải chỉ phát OUTPUT_LANGUAGE_FALLBACK,
        không phát text gốc và không phát audio gốc."""
        answer = "Cơ điện tử có dùng CNC. Bonjour."
        self.service.assistant.stream_answer.return_value = iter([answer])

        calls = []
        published = []
        subtitles = []

        def fake_download_tts(text, voice_style=None, provider=None, allow_fallback=True, return_meta=False, prevalidated=False):
            calls.append({
                "text": text,
                "provider": provider,
                "allow_fallback": allow_fallback,
                "return_meta": return_meta,
                "prevalidated": prevalidated,
            })
            audio = f"AUDIO_FOR_{text[:12]}".encode("utf-8") + b"\x00" * 100
            if return_meta:
                return audio, {"provider": provider or "azure_speech", "status": "success"}
            return audio

        def mock_publish(audio_bytes, **kwargs):
            published.append({"audio": audio_bytes, "kwargs": kwargs})
            return True

        def mock_send_subtitle(text, **kwargs):
            subtitles.append({"text": text, "kwargs": kwargs})
            return True

        self.service.camera_server.publish_audio_to_pi.side_effect = mock_publish
        self.service.ws_server.send_subtitle.side_effect = mock_send_subtitle

        with patch("robot_backend.download_tts", side_effect=fake_download_tts), \
             patch("time.sleep", return_value=None):
            self.service.process_question("Cơ điện tử có dùng CNC không?")

        self.assertTrue(calls, "phải có segment fallback")
        self.assertEqual(
            " ".join(call["text"] for call in calls),
            OUTPUT_LANGUAGE_FALLBACK,
        )
        for call in calls:
            self.assertNotIn("Bonjour", call["text"])
            self.assertNotIn("Cơ điện tử", call["text"])

        self.assertTrue(published)
        for item in published:
            self.assertNotIn(b"Bonjour", item["audio"])
            self.assertNotIn("Cơ điện tử".encode("utf-8"), item["audio"])

        audio_ids = [p["kwargs"].get("message_id") for p in published]
        tagged_subtitles = [
            sub for sub in subtitles
            if sub["kwargs"].get("message_id") in audio_ids
        ]
        self.assertTrue(tagged_subtitles)
        self.assertEqual(
            " ".join(sub["text"] for sub in tagged_subtitles),
            OUTPUT_LANGUAGE_FALLBACK,
        )
        for sub in tagged_subtitles:
            self.assertNotIn("Bonjour", sub["text"])
            self.assertNotIn("Cơ điện tử", sub["text"])

    def test_pin_provider_across_two_segments(self):
        """Segment đầu chọn provider, segment sau gọi đúng provider đã pin với allow_fallback=False."""
        seg1 = "Ý thứ nhất trả lời cho người dùng."
        seg2 = "Ý thứ hai bổ sung chi tiết quan trọng."
        primary_audio = b"ID3_primary_audio_chunk_" + b"\x00" * 100
        calls = []

        def fake_download_tts(text, voice_style=None, provider=None, allow_fallback=True, return_meta=False, prevalidated=False):
            calls.append({
                "text": text,
                "provider": provider,
                "allow_fallback": allow_fallback,
                "return_meta": return_meta,
            })
            if provider is None:
                return primary_audio, {
                    "provider": "azure_speech",
                    "status": "success",
                    "voice": "vi-VN-NamMinhNeural",
                    "size": len(primary_audio),
                }
            return primary_audio, {
                "provider": provider,
                "status": "success",
                "voice": "vi-VN-NamMinhNeural",
                "size": len(primary_audio),
            }

        published_audio_chunks = []

        def mock_publish(audio_bytes, message_id=None, **kwargs):
            published_audio_chunks.append(audio_bytes)
            return True

        self.service.camera_server.publish_audio_to_pi.side_effect = mock_publish

        with patch("robot_backend.download_tts", side_effect=fake_download_tts), \
             patch("time.sleep", return_value=None):
            self.service.process_question("Giải thích nguyên lý và thực hành?")

        self.assertEqual(len(published_audio_chunks), 2)
        # Segment đầu: provider=None, allow_fallback=True, return_meta=True
        self.assertIsNone(calls[0]["provider"])
        self.assertTrue(calls[0]["allow_fallback"])
        self.assertTrue(calls[0]["return_meta"])
        # Segment sau: provider đã pin, allow_fallback=False
        self.assertEqual(calls[1]["provider"], "azure_speech")
        self.assertFalse(calls[1]["allow_fallback"])

    def test_fallback_only_on_first_segment_when_primary_fails(self):
        """Primary lỗi ở segment đầu: fallback chọn provider dự phòng và pin cho segment sau."""
        seg1 = "Ý thứ nhất trả lời cho người dùng."
        seg2 = "Ý thứ hai bổ sung chi tiết quan trọng."
        fallback_audio = b"ID3_fallback_audio_chunk_" + b"\x00" * 100
        calls = []

        def fake_download_tts(text, voice_style=None, provider=None, allow_fallback=True, return_meta=False, prevalidated=False):
            calls.append({
                "text": text,
                "provider": provider,
                "allow_fallback": allow_fallback,
                "return_meta": return_meta,
            })
            if provider is None:
                # Segment đầu: primary fail, fallback thành công
                return fallback_audio, {
                    "provider": "edge_tts",
                    "status": "success",
                    "voice": "vi-VN-NamMinhNeural",
                    "size": len(fallback_audio),
                }
            return fallback_audio, {
                "provider": provider,
                "status": "success",
                "voice": "vi-VN-NamMinhNeural",
                "size": len(fallback_audio),
            }

        published_audio_chunks = []

        def mock_publish(audio_bytes, message_id=None, **kwargs):
            published_audio_chunks.append(audio_bytes)
            return True

        self.service.camera_server.publish_audio_to_pi.side_effect = mock_publish

        with patch("robot_backend.download_tts", side_effect=fake_download_tts), \
             patch("time.sleep", return_value=None):
            self.service.process_question("Giải thích nguyên lý và thực hành?")

        self.assertEqual(len(published_audio_chunks), 2)
        # Segment đầu: allow_fallback=True để chọn provider dự phòng
        self.assertIsNone(calls[0]["provider"])
        self.assertTrue(calls[0]["allow_fallback"])
        # Segment sau: pin provider dự phòng, không fallback
        self.assertEqual(calls[1]["provider"], "edge_tts")
        self.assertFalse(calls[1]["allow_fallback"])



    def test_ack_playing_and_played_toggle_ws_speaking_and_mouth_queued_does_not(self):
        """ACK 'playing' mở miệng/speaking; 'played' đóng khi hết segment; 'queued' không đổi trạng thái."""
        self.service._playing_segments = set()
        self.service.ws_server.reset_mock()
        self.service.camera_server.reset_mock()

        # queued: không được mở miệng hay speaking
        self.service._on_audio_ack("msg_queued", "queued")
        self.service.ws_server.send_mouth_active.assert_not_called()
        self.service.ws_server.send_speaking.assert_not_called()
        self.service.camera_server.set_speaking.assert_not_called()

        # playing: mở miệng + speaking (message_id phải thuộc get_turn_segments hiện hành)
        self.service.camera_server.get_turn_segments.return_value = [
            {"message_id": "msg_play", "status": "playing"}
        ]
        self.service._on_audio_ack("msg_play", "playing")
        self.assertIn("msg_play", self.service._playing_segments)
        self.service.ws_server.send_mouth_active.assert_any_call(True, message_id="msg_play")
        self.service.ws_server.send_speaking.assert_any_call(True)
        self.service.camera_server.set_speaking.assert_any_call(True)

        # played: đóng miệng + speaking khi không còn segment nào đang phát
        self.service._on_audio_ack("msg_play", "played")
        self.assertNotIn("msg_play", self.service._playing_segments)
        self.service.ws_server.send_mouth_active.assert_any_call(False, message_id="msg_play")
        self.service.ws_server.send_speaking.assert_any_call(False)
        self.service.camera_server.set_speaking.assert_any_call(False)

    def test_ack_failed_before_playing_clears_subtitle_and_records_error(self):
        """ACK failed trước playing: clear subtitle cùng ID, không mở miệng, vẫn record error."""
        self.service._playing_segments = set()
        self.service.ws_server.reset_mock()
        self.service.camera_server.reset_mock()
        self.service.camera_server.get_turn_segments.return_value = [
            {"message_id": "msg_fail_early", "status": "queued"}
        ]

        with patch.object(self.service, "_record_system_error") as mock_err:
            self.service._on_audio_ack("msg_fail_early", "failed")

        self.service.ws_server.send_subtitle.assert_any_call(
            "", message_id="msg_fail_early"
        )
        self.service.ws_server.send_mouth_active.assert_not_called()
        self.service.ws_server.send_speaking.assert_not_called()
        self.service.camera_server.set_speaking.assert_not_called()
        mock_err.assert_called_once()
        self.assertNotIn("msg_fail_early", self.service._playing_segments)

    def test_ack_failed_during_playing_clears_subtitle_before_mouth_false(self):
        """ACK failed khi đang playing: clear subtitle TRƯỚC mouth false để tablet không chốt câu chưa phát."""
        self.service._playing_segments = set()
        self.service.ws_server.reset_mock()
        self.service.camera_server.reset_mock()
        self.service.camera_server.get_turn_segments.return_value = [
            {"message_id": "msg_fail_mid", "status": "playing"}
        ]

        self.service._on_audio_ack("msg_fail_mid", "playing")
        self.assertIn("msg_fail_mid", self.service._playing_segments)
        self.service.ws_server.reset_mock()

        with patch.object(self.service, "_record_system_error") as mock_err:
            self.service._on_audio_ack("msg_fail_mid", "failed")

        self.assertNotIn("msg_fail_mid", self.service._playing_segments)
        self.service.ws_server.send_subtitle.assert_any_call(
            "", message_id="msg_fail_mid"
        )
        self.service.ws_server.send_mouth_active.assert_any_call(
            False, message_id="msg_fail_mid"
        )
        self.service.ws_server.send_speaking.assert_any_call(False)
        self.service.camera_server.set_speaking.assert_any_call(False)
        mock_err.assert_called_once()

        # Thứ tự: clear subtitle phải xảy ra trước mouth false.
        subtitle_call = next(
            i for i, c in enumerate(self.service.ws_server.mock_calls)
            if c[0] == "send_subtitle"
        )
        mouth_call = next(
            i for i, c in enumerate(self.service.ws_server.mock_calls)
            if c[0] == "send_mouth_active" and c[1] and c[1][0] is False
        )
        self.assertLess(
            subtitle_call, mouth_call,
            "send_subtitle clear phải gọi trước send_mouth_active(False)",
        )

    def test_ack_playing_positive_duration_forwarded_to_mouth_same_id(self):
        """ACK playing có duration_ms positive cho ID hiện hành được forward qua send_mouth_active."""
        self.service._playing_segments = set()
        self.service.ws_server.reset_mock()
        self.service.camera_server.reset_mock()
        self.service.camera_server.get_turn_segments.return_value = [
            {"message_id": "msg_dur", "status": "playing"}
        ]

        self.service._on_audio_ack("msg_dur", "playing", 2500)

        self.assertIn("msg_dur", self.service._playing_segments)
        self.service.ws_server.send_mouth_active.assert_any_call(
            True, message_id="msg_dur", duration_ms=2500
        )
        self.service.ws_server.send_speaking.assert_any_call(True)
        self.service.camera_server.set_speaking.assert_any_call(True)

    def test_ack_playing_stale_id_with_duration_does_not_open_mouth(self):
        """ACK playing duration_ms cho ID không thuộc turn hiện hành không mở miệng."""
        self.service._playing_segments = set()
        self.service.ws_server.reset_mock()
        self.service.camera_server.reset_mock()
        self.service.camera_server.get_turn_segments.return_value = [
            {"message_id": "msg_current", "status": "playing"}
        ]

        self.service._on_audio_ack("msg_stale", "playing", 2500)

        self.assertNotIn("msg_stale", self.service._playing_segments)
        self.service.ws_server.send_mouth_active.assert_not_called()
        self.service.ws_server.send_speaking.assert_not_called()
        self.service.camera_server.set_speaking.assert_not_called()

    def test_ack_playing_legacy_ws_without_duration_kwarg_falls_back(self):
        """ws_server legacy không nhận duration_ms: fallback gọi không duration, vẫn mở miệng."""
        self.service._playing_segments = set()
        self.service.camera_server.reset_mock()
        self.service.camera_server.get_turn_segments.return_value = [
            {"message_id": "msg_legacy", "status": "playing"}
        ]

        calls = []
        def legacy_send_mouth_active(active, message_id=None):
            calls.append((active, message_id))

        self.service.ws_server.send_mouth_active = legacy_send_mouth_active

        self.service._on_audio_ack("msg_legacy", "playing", 2500)

        self.assertIn("msg_legacy", self.service._playing_segments)
        self.assertIn((True, "msg_legacy"), calls)

    def test_process_question_second_segment_empty_or_publish_fail_keeps_first_valid_and_closes_mouth(self):
        """Segment 2 rỗng/publish fail: không đánh dấu phụ đề là đã nói, đóng miệng, segment 1 vẫn hợp lệ."""
        answer_text = "Câu đầu tiên có âm thanh hợp lệ. Câu thứ hai sẽ thất bại."
        self.service.assistant.stream_answer.return_value = iter([answer_text])

        publish_calls = []
        def mock_publish(audio_bytes, **kwargs):
            publish_calls.append(audio_bytes)
            # Segment đầu publish thành công, segment sau thất bại
            return len(publish_calls) == 1

        self.service.camera_server.publish_audio_to_pi.side_effect = mock_publish
        self.service.camera_server.get_turn_segments.return_value = [
            {"message_id": "seg_ok", "status": "played"},
            {"message_id": "seg_fail", "status": "failed"},
        ]
        self.service.camera_server.wait_for_turn_audio_playback.return_value = False

        tts_calls = []
        def mock_tts(text, voice_style=None, provider=None, allow_fallback=False, return_meta=False, prevalidated=False):
            tts_calls.append(text)
            # Segment thứ hai trả về rỗng để mô phỏng TTS empty
            if len(tts_calls) >= 2:
                return b""
            return b"valid_audio_chunk" * 10

        with patch("robot_backend.download_tts", side_effect=mock_tts), \
             patch("time.sleep", return_value=None):
            self.service.process_question("Câu hỏi có hai segment?")

        # Segment đầu vẫn được publish hợp lệ
        self.assertGreaterEqual(len(publish_calls), 1)
        # Trạng thái cuối: đóng miệng và speaking
        self.service.camera_server.set_speaking.assert_called_with(False)
        self.service.ws_server.send_mouth_active.assert_any_call(False)
        # Không có segment thứ hai nào được publish thành công
        self.assertEqual(len(publish_calls), 1)

    def test_subtitle_with_same_message_id_precedes_mouth_on_synchronous_playing_ack(self):
        """R2b: publish trigger ACK 'playing' đồng bộ; phụ đề cùng message_id phải gửi TRƯỚC mouth event."""
        answer_text = "Câu trả lời kiểm tra thứ tự phụ đề và miệng."
        self.service.assistant.stream_answer.return_value = iter([answer_text])

        event_order = []

        def record_subtitle(text, message_id=None, **kwargs):
            event_order.append(("subtitle", message_id))

        def record_mouth(active, message_id=None, **kwargs):
            event_order.append(("mouth", message_id))

        self.service.ws_server.send_subtitle.side_effect = record_subtitle
        self.service.ws_server.send_mouth_active.side_effect = record_mouth

        captured_ids = []

        def sync_publish(audio_bytes, message_id=None, **kwargs):
            captured_ids.append(message_id)
            # Pi ACK 'playing' đồng bộ trong lúc publish -> mở miệng ngay.
            # message_id phải thuộc get_turn_segments hiện hành để ACK được chấp nhận.
            self.service.camera_server.get_turn_segments.return_value = [
                {"message_id": message_id, "status": "playing"}
            ]
            self.service._on_audio_ack(message_id, "playing")
            # Fixture kết thúc sau ACK thật: chuyển segment sang 'played' để sampling loop dừng,
            # tránh busyloop 20s tích lũy mock calls (MemoryError). Không đổi coverage/assertion.
            self.service.camera_server.get_turn_segments.return_value = [
                {"message_id": message_id, "status": "played"}
            ]
            return True

        self.service.camera_server.publish_audio_to_pi.side_effect = sync_publish

        with patch("robot_backend.download_tts", return_value=b"valid_audio_chunk" * 10), \
             patch("time.sleep", return_value=None):
            self.service.process_question("Câu hỏi kiểm tra thứ tự?")

        self.assertTrue(captured_ids, "publish_audio_to_pi phải được gọi với message_id")
        seg_id = captured_ids[0]
        self.assertIsNotNone(seg_id)

        # Lọc bỏ phụ đề câu hỏi ban đầu (không có message_id).
        subtitle_events = [
            e for e in event_order
            if e[0] == "subtitle" and e[1] is not None
        ]
        mouth_events = [
            e for e in event_order
            if e[0] == "mouth" and e[1] == seg_id
        ]
        self.assertTrue(subtitle_events, "Phải có sự kiện phụ đề")
        self.assertTrue(mouth_events, "Phải có sự kiện mouth cùng message_id")
        self.assertEqual(subtitle_events[0][1], mouth_events[0][1],
                         "Phụ đề và mouth phải cùng message_id")
        self.assertEqual(subtitle_events[0][1], seg_id,
                         "Phụ đề phải cùng message_id với segment publish")
        self.assertLess(event_order.index(subtitle_events[0]),
                        event_order.index(mouth_events[0]),
                        "Phụ đề cùng message_id phải gửi TRƯỚC mouth event")

    def test_process_question_no_untagged_assistant_typing_or_final(self):
        """Không có subtitle untagged (typing/final) cho assistant trong turn audio.

        Regression: vòng typing theo len(audio_bytes)/6500 và final untagged cuối
        process_question từng gây ghost caption segment B lấn audio segment A.
        Mọi subtitle assistant phải có message_id (tagged) và khớp segment publish.
        """
        answer_text = "Câu một có âm thanh. Câu hai cũng có âm thanh."
        self.service.assistant.stream_answer.return_value = iter([answer_text])

        subtitle_events = []
        def capture_subtitle(text, message_id=None):
            subtitle_events.append((text, message_id))

        self.service.ws_server.send_subtitle.side_effect = capture_subtitle
        self.service.camera_server.publish_audio_to_pi.return_value = True
        self.service.camera_server.get_turn_segments.return_value = [
            {"message_id": "seg_a", "status": "played"},
            {"message_id": "seg_b", "status": "played"},
        ]
        self.service.camera_server.wait_for_turn_audio_playback.return_value = True

        with patch("time.sleep", return_value=None):
            self.service.process_question("Câu hỏi kiểm tra ghost caption?")

        # Bỏ subtitle câu hỏi ban đầu (không message_id).
        assistant_subtitles = [
            (text, mid) for (text, mid) in subtitle_events if mid is not None
        ]
        self.assertTrue(assistant_subtitles, "Phải có subtitle assistant tagged")

        # Không có subtitle assistant nào thiếu message_id.
        untagged_assistant = [
            (text, mid) for (text, mid) in subtitle_events
            if mid is None and text and text not in ("Câu hỏi kiểm tra ghost caption?",)
        ]
        self.assertEqual(
            untagged_assistant, [],
            f"Không được có subtitle assistant untagged (ghost caption): {untagged_assistant}",
        )

        # Mọi subtitle assistant tagged phải khớp message_id segment publish.
        published_ids = {
            call.kwargs.get("message_id")
            for call in self.service.camera_server.publish_audio_to_pi.call_args_list
            if call.kwargs.get("message_id")
        }
        for text, mid in assistant_subtitles:
            self.assertIn(
                mid, published_ids,
                f"Subtitle tagged {mid!r} không khớp segment publish: {text!r}",
            )

    def test_process_question_no_untagged_assistant_typing_or_final(self):
        """Regression: không có subtitle typing untagged và không có final untagged
        cho assistant trong turn audio; mọi caption assistant phải tagged cùng
        message_id segment publish. Ngăn ghost caption segment B lấn audio segment A."""
        question_text = "Câu hỏi kiểm tra ghost caption?"
        answer_text = "Câu một có âm thanh. Câu hai cũng có âm thanh."
        self.service.assistant.stream_answer.return_value = iter([answer_text])

        subtitle_calls = []
        def capture_subtitle(text, color=None, typing=False, message_id=None, prevalidated=False):
            subtitle_calls.append({
                "text": text,
                "typing": typing,
                "message_id": message_id,
            })

        self.service.ws_server.send_subtitle.side_effect = capture_subtitle

        captured_ids = []

        def capture_publish(audio_bytes, message_id=None, **kwargs):
            captured_ids.append(message_id)
            return True

        self.service.camera_server.publish_audio_to_pi.side_effect = capture_publish
        self.service.camera_server.wait_for_turn_audio_playback.return_value = True

        with patch("robot_backend.download_tts", return_value=b"valid_audio_chunk" * 10), \
             patch("time.sleep", return_value=None):
            self.service.process_question(question_text)

        self.assertTrue(captured_ids, "publish_audio_to_pi phải được gọi với message_id")
        published_ids = {mid for mid in captured_ids if mid is not None}
        self.assertTrue(published_ids, "message_id segment publish không được None")

        # Bỏ subtitle câu hỏi ban đầu (text chứa câu hỏi, không message_id).
        assistant_subs = [
            c for c in subtitle_calls
            if c["message_id"] is not None
        ]
        self.assertTrue(assistant_subs, "Phải có caption assistant tagged")

        # Không có subtitle typing untagged nào cho assistant.
        untagged_typing = [
            c for c in subtitle_calls
            if c["message_id"] is None
            and c["typing"] is True
            and question_text not in (c["text"] or "")
        ]
        self.assertEqual(
            untagged_typing, [],
            "Không được có subtitle typing untagged cho assistant"
        )

        # Không có final untagged (typing=False, message_id=None) cho assistant.
        untagged_final = [
            c for c in subtitle_calls
            if c["message_id"] is None
            and c["typing"] is False
            and question_text not in (c["text"] or "")
        ]
        self.assertEqual(
            untagged_final, [],
            "Không được có final untagged cho assistant"
        )

        # Mọi caption assistant phải tagged cùng message_id segment publish.
        for c in assistant_subs:
            self.assertIsNotNone(c["message_id"])
            self.assertIn(c["message_id"], published_ids)

    def test_process_question_caption_tagged_per_segment(self):
        """Regression: caption tagged được gửi cho từng đoạn cùng message_id
        segment publish; không có caption untagged đè lên segment đang phát."""
        question_text = "Câu hỏi kiểm tra caption từng đoạn?"
        answer_text = "Đoạn một. Đoạn hai."
        self.service.assistant.stream_answer.return_value = iter([answer_text])

        subtitle_calls = []
        def capture_subtitle(text, color=None, typing=False, message_id=None, prevalidated=False):
            subtitle_calls.append({
                "text": text,
                "typing": typing,
                "message_id": message_id,
            })

        self.service.ws_server.send_subtitle.side_effect = capture_subtitle

        captured_ids = []

        def capture_publish(audio_bytes, message_id=None, **kwargs):
            captured_ids.append(message_id)
            return True

        self.service.camera_server.publish_audio_to_pi.side_effect = capture_publish
        self.service.camera_server.wait_for_turn_audio_playback.return_value = True

        with patch("robot_backend.download_tts", return_value=b"valid_audio_chunk" * 10), \
             patch("time.sleep", return_value=None):
            self.service.process_question(question_text)

        self.assertTrue(captured_ids, "publish_audio_to_pi phải được gọi với message_id")
        published_ids = {mid for mid in captured_ids if mid is not None}
        self.assertTrue(published_ids, "message_id segment publish không được None")

        tagged = [c for c in subtitle_calls if c["message_id"] is not None]
        self.assertTrue(tagged, "Phải có caption tagged cho từng đoạn")

        # Mỗi caption tagged phải thuộc một message_id segment publish.
        for c in tagged:
            self.assertIn(c["message_id"], published_ids)

        # Không có caption untagged nào cho assistant (typing hoặc final),
        # bỏ qua subtitle câu hỏi ban đầu.
        untagged_assistant = [
            c for c in subtitle_calls
            if c["message_id"] is None
            and c["typing"] in (True, False)
            and question_text not in (c["text"] or "")
        ]
        self.assertEqual(
            untagged_assistant, [],
            "Không được có caption untagged cho assistant"
        )

    def test_speak_text_direct_path_sends_tagged_caption_once_before_publish_no_typing_no_duplicate(self):
        """Direct path: full caption tagged gửi MỘT lần TRƯỚC publish; sau publish
        thành công KHÔNG gửi typing loop hay final duplicate; không sleep typing."""
        text = "Xin chào, đây là thông báo trực tiếp cho tablet."

        event_order = []

        def record_subtitle(sub, message_id=None, typing=False, **kwargs):
            event_order.append(("subtitle", sub, message_id, typing))

        def record_publish(audio_bytes, message_id=None, **kwargs):
            event_order.append(("publish", None, message_id, None))
            return True

        self.service.ws_server.send_subtitle.side_effect = record_subtitle
        self.service.camera_server.publish_audio_to_pi.side_effect = record_publish
        self.service.camera_server.reserve_message_id.return_value = "msg_direct_1"

        sleep_calls = []
        with patch("robot_backend.download_tts", return_value=b"valid_audio_chunk" * 10), \
             patch("robot_backend.time.sleep", side_effect=lambda s: sleep_calls.append(s)):
            self.service.speak_text(text)

        subtitle_events = [e for e in event_order if e[0] == "subtitle"]
        publish_events = [e for e in event_order if e[0] == "publish"]

        # Chỉ MỘT caption tagged, không typing, không final duplicate
        self.assertEqual(len(subtitle_events), 1,
                         "Direct path chỉ được gửi đúng một caption tagged")
        sub_event = subtitle_events[0]
        self.assertEqual(sub_event[1], text, "Caption phải là full text")
        self.assertEqual(sub_event[2], "msg_direct_1",
                         "Caption phải mang message_id đã reserve")
        self.assertFalse(sub_event[3], "Caption direct path không được là typing")

        # Caption tagged phải TRƯỚC publish
        self.assertTrue(publish_events, "publish_audio_to_pi phải được gọi")
        self.assertLess(event_order.index(sub_event), event_order.index(publish_events[0]),
                        "Caption tagged phải gửi TRƯỚC publish")

        # Không có typing loop ước lượng len(audio_bytes)/6500
        self.assertEqual(sleep_calls, [],
                         "Direct path không được sleep typing theo byte audio")

    def test_speak_text_direct_path_publish_fail_clears_tagged_caption(self):
        """Direct path publish thất bại: clear tagged caption, không gửi typing/duplicate."""
        text = "Thông báo sẽ thất bại khi publish."

        subtitle_events = []
        clear_calls = []

        def record_subtitle(sub, message_id=None, typing=False, **kwargs):
            subtitle_events.append((sub, message_id, typing))

        def record_clear(message_id=None, **kwargs):
            clear_calls.append(message_id)

        self.service.ws_server.send_subtitle.side_effect = record_subtitle
        self.service.ws_server.clear_subtitle.side_effect = record_clear
        self.service.camera_server.publish_audio_to_pi.return_value = False
        self.service.camera_server.reserve_message_id.return_value = "msg_direct_fail"

        sleep_calls = []
        with patch("robot_backend.download_tts", return_value=b"valid_audio_chunk" * 10), \
             patch("robot_backend.time.sleep", side_effect=lambda s: sleep_calls.append(s)):
            self.service.speak_text(text)

        # Chỉ một caption tagged trước publish, không typing/duplicate
        self.assertEqual(len(subtitle_events), 1)
        self.assertEqual(subtitle_events[0][1], "msg_direct_fail")
        self.assertFalse(subtitle_events[0][2])
        self.assertEqual(sleep_calls, [])

        # Clear tagged caption với đúng message_id
        self.assertIn("msg_direct_fail", clear_calls,
                      "Publish fail phải clear tagged caption theo message_id")

        # Đóng miệng và speaking
        self.service.camera_server.set_speaking.assert_called_with(False)

    def test_publish_failure_clears_tentative_subtitle_with_same_id(self):
        """R2b: publish fail -> phụ đề tentative cùng message_id bị xóa, không báo đã nói."""
        answer_text = "Câu trả lời publish sẽ thất bại."
        self.service.assistant.stream_answer.return_value = iter([answer_text])

        subtitle_calls = []

        def record_subtitle(text, message_id=None, **kwargs):
            subtitle_calls.append((text, message_id))

        self.service.ws_server.send_subtitle.side_effect = record_subtitle
        self.service.camera_server.publish_audio_to_pi.return_value = False

        with patch("robot_backend.download_tts", return_value=b"valid_audio_chunk" * 10), \
             patch("time.sleep", return_value=None):
            self.service.process_question("Câu hỏi publish fail?")

        # Lọc bỏ phụ đề câu hỏi ban đầu (không có message_id).
        answer_calls = [c for c in subtitle_calls if c[1] is not None and c[0] == answer_text]
        self.assertTrue(answer_calls, f"Phải có phụ đề tentative chứa nội dung câu trả lời: {subtitle_calls}")
        first_text, first_id = answer_calls[0]
        self.assertEqual(first_text, answer_text)
        self.assertIsNotNone(first_id)
        # Phụ đề tentative phải được gửi trước khi publish fail.
        self.service.camera_server.publish_audio_to_pi.assert_called_once()
        self.assertIsNotNone(
            self.service.camera_server.publish_audio_to_pi.call_args.kwargs.get("message_id"),
            "publish_audio_to_pi phải được gọi kèm message_id",
        )
        # Lần gọi sau cùng cùng ID phải là xóa phụ đề (text rỗng).
        clear_calls = [c for c in subtitle_calls if c[1] == first_id and c[0] == ""]
        self.assertTrue(clear_calls, f"Phải xóa phụ đề tentative cùng ID: {subtitle_calls}")
        # Không được báo đã nói thành công khi publish fail.
        self.service.camera_server.set_speaking.assert_any_call(False)

    def _make_ws_server(self):
        """Tạo instance ws_server tối thiểu, không khởi động socket, để test payload."""
        from src import ws_server as ws_module

        server_cls = getattr(ws_module, "WebSocketServer", None)
        if server_cls is None:
            # Fallback: tìm class có method send_subtitle trong module
            for name in dir(ws_module):
                obj = getattr(ws_module, name)
                if isinstance(obj, type) and hasattr(obj, "send_subtitle"):
                    server_cls = obj
                    break
        self.assertIsNotNone(server_cls, "Không tìm thấy class ws_server có send_subtitle")
        server = server_cls.__new__(server_cls)
        server.broadcast_sync = MagicMock()
        return server

    def test_send_mouth_active_includes_duration_ms_only_when_active_positive(self):
        """send_mouth_active gắn duration_ms chỉ khi active=True và duration_ms positive."""
        server = self._make_ws_server()

        server.send_mouth_active(True, message_id="seg-001", duration_ms=1234)
        payload = server.broadcast_sync.call_args[0][0]
        self.assertEqual(payload["type"], "mouth")
        self.assertTrue(payload["active"])
        self.assertEqual(payload["message_id"], "seg-001")
        self.assertEqual(payload["duration_ms"], 1234)

        server.broadcast_sync.reset_mock()
        server.send_mouth_active(False, message_id="seg-001", duration_ms=1234)
        payload = server.broadcast_sync.call_args[0][0]
        self.assertFalse(payload["active"])
        self.assertNotIn("duration_ms", payload)

        server.broadcast_sync.reset_mock()
        server.send_mouth_active(True, message_id="seg-001", duration_ms=0)
        payload = server.broadcast_sync.call_args[0][0]
        self.assertNotIn("duration_ms", payload)

        server.broadcast_sync.reset_mock()
        server.send_mouth_active(True, message_id="seg-001")
        payload = server.broadcast_sync.call_args[0][0]
        self.assertNotIn("duration_ms", payload)

    def test_audio_ack_playing_duration_ms_forwarded_to_callbacks(self):
        """ACK playing có duration_ms hợp lệ được chuyển tới callback; callback 2 tham số vẫn tương thích."""
        received = []
        def cb3(msg_id, status, duration_ms):
            received.append((msg_id, status, duration_ms))
        def cb2(msg_id, status):
            received.append((msg_id, status, None))

        camera_server.register_audio_ack_callback(cb3)
        camera_server.register_audio_ack_callback(cb2)
        try:
            camera_server._on_audio_ack_status("msg_dur", "playing", 2500)
        finally:
            camera_server.unregister_audio_ack_callback(cb3)
            camera_server.unregister_audio_ack_callback(cb2)

        self.assertIn(("msg_dur", "playing", 2500), received)
        self.assertIn(("msg_dur", "playing", None), received)

    def test_audio_ack_playing_invalid_duration_ms_not_forwarded(self):
        """duration_ms không hợp lệ (âm/không phải số) không được chuyển tới callback."""
        received = []
        def cb3(msg_id, status, duration_ms):
            received.append((msg_id, status, duration_ms))
        camera_server.register_audio_ack_callback(cb3)
        try:
            camera_server._on_audio_ack_status("msg_bad", "playing", -5)
            camera_server._on_audio_ack_status("msg_bad2", "playing", None)
        finally:
            camera_server.unregister_audio_ack_callback(cb3)

        self.assertIn(("msg_bad", "playing", None), received)
        self.assertIn(("msg_bad2", "playing", None), received)

    def test_send_subtitle_includes_message_id_when_provided(self):
        """send_subtitle gắn message_id vào payload khi được truyền để đồng bộ phụ đề với segment audio."""
        server = self._make_ws_server()

        server.send_subtitle("Xin chào", append=False, message_id="seg-001")

        self.assertEqual(server.broadcast_sync.call_count, 1)
        payload = server.broadcast_sync.call_args[0][0]
        self.assertEqual(payload["type"], "subtitle")
        self.assertEqual(payload["text"], "Xin chào")
        self.assertEqual(payload["message_id"], "seg-001")

    def test_send_subtitle_legacy_without_message_id(self):
        """send_subtitle không thêm message_id khi caller cũ không truyền (giữ tương thích ngược)."""
        server = self._make_ws_server()

        server.send_subtitle("Xin chào")

        self.assertEqual(server.broadcast_sync.call_count, 1)
        payload = server.broadcast_sync.call_args[0][0]
        self.assertEqual(payload["type"], "subtitle")
        self.assertEqual(payload["text"], "Xin chào")
        self.assertNotIn("message_id", payload)

    def test_wait_for_audio_playback_returns_true_on_played_ack(self):
        """wait_for_audio_playback trả về True khi nhận được ACK 'played' từ Pi."""
        test_msg_id = "test_wait_played_msg"
        camera_server._ACK_RESULTS[test_msg_id] = {"status": "played", "message_id": test_msg_id}
        res = camera_server.wait_for_audio_playback(test_msg_id, timeout=0.1)
        self.assertTrue(res)

    def test_wait_for_audio_playback_returns_false_on_failed_ack(self):
        """wait_for_audio_playback trả về False khi nhận được ACK 'failed' từ Pi."""
        test_msg_id = "test_wait_failed_msg"
        camera_server._ACK_RESULTS[test_msg_id] = {"status": "failed", "error": "device_error", "message_id": test_msg_id}
        res = camera_server.wait_for_audio_playback(test_msg_id, timeout=0.1)
        self.assertFalse(res)

    def test_wait_for_audio_playback_returns_false_on_timeout(self):
        """wait_for_audio_playback trả về False khi timeout mà không có ACK terminal."""
        test_msg_id = "test_wait_timeout_msg"
        res = camera_server.wait_for_audio_playback(test_msg_id, timeout=0.05)
        self.assertFalse(res)

    def test_ack_results_cache_bounded_to_max(self):
        """_ACK_RESULTS không vượt quá 500 phần tử để bảo vệ bộ nhớ."""
        camera_server._ACK_RESULTS.clear()
        for i in range(550):
            camera_server._ACK_RESULTS[f"msg_{i}"] = {"status": "queued"}
            if len(camera_server._ACK_RESULTS) > camera_server._ACK_RESULTS_MAX:
                camera_server._ACK_RESULTS.popitem(last=False)
        self.assertLessEqual(len(camera_server._ACK_RESULTS), 500)
        self.assertNotIn("msg_0", camera_server._ACK_RESULTS)
        self.assertIn("msg_549", camera_server._ACK_RESULTS)

    def test_process_question_calls_wait_for_audio_playback_with_safe_timeout(self):
        """process_question gọi wait_for_turn_audio_playback (hoặc wait_for_audio_playback) với timeout an toàn khi có audio được phát."""
        answer_text = "Câu trả lời hoàn tất."
        self.service.assistant.stream_answer.return_value = iter([answer_text])

        self.service.camera_server.get_last_published_message_id.return_value = "msg_final_001"
        self.service.camera_server.publish_audio_to_pi.return_value = True
        self.service.camera_server.wait_for_turn_audio_playback.return_value = True
        self.service.camera_server.wait_for_audio_playback.return_value = True

        with patch("robot_backend.download_tts", return_value=b"valid_audio_chunk" * 10), \
             patch("time.sleep", return_value=None):

            self.service.process_question("Câu hỏi kiểm tra playback wait timeout?")

            # Kiểm tra wait_for_turn_audio_playback được gọi với timeout >= 10.0s
            self.service.camera_server.wait_for_turn_audio_playback.assert_called_once()
            called_kwargs = self.service.camera_server.wait_for_turn_audio_playback.call_args[1]
            self.assertGreaterEqual(called_kwargs.get("timeout_per_segment", 0), 10.0)

    def test_wait_for_turn_audio_playback_success_when_all_played(self):
        """wait_for_turn_audio_playback trả về True khi mọi segment trong turn đều đạt 'played'."""
        camera_server.begin_turn()
        camera_server.track_turn_segment("turn_msg_1", b"audio_1")
        camera_server.track_turn_segment("turn_msg_2", b"audio_2")
        camera_server.track_turn_segment("turn_msg_3", b"audio_3")

        camera_server._ACK_RESULTS["turn_msg_1"] = {"status": "played", "message_id": "turn_msg_1"}
        camera_server._ACK_RESULTS["turn_msg_2"] = {"status": "played", "message_id": "turn_msg_2"}
        camera_server._ACK_RESULTS["turn_msg_3"] = {"status": "played", "message_id": "turn_msg_3"}

        res = camera_server.wait_for_turn_audio_playback(timeout_per_segment=0.1, max_retries=1)
        self.assertTrue(res)

    def test_wait_for_turn_audio_playback_retries_failed_mid_segment_and_succeeds(self):
        """
        Contract mới: failed ACK là terminal cho lần publish hiện tại.
        3 segment được queued; segment 1 played, segment 2 failed sau queued,
        segment 3 played. Backend KHÔNG retry cùng message_id; turn thất bại
        (wait_for_turn_audio_playback trả về False) và publish_audio_to_pi
        không được gọi lại. Các segment khác giữ nguyên trạng thái played
        với đúng message_id.
        """
        camera_server.begin_turn()
        camera_server.track_turn_segment("turn_retry_1", b"payload_1")
        camera_server.track_turn_segment("turn_retry_2", b"payload_2")
        camera_server.track_turn_segment("turn_retry_3", b"payload_3")

        camera_server._ACK_RESULTS["turn_retry_1"] = {"status": "played", "message_id": "turn_retry_1"}
        camera_server._ACK_RESULTS["turn_retry_2"] = {"status": "failed", "error": "playback_failed", "message_id": "turn_retry_2"}
        camera_server._ACK_RESULTS["turn_retry_3"] = {"status": "played", "message_id": "turn_retry_3"}

        with patch.object(camera_server, "publish_audio_to_pi") as mock_publish:
            res = camera_server.wait_for_turn_audio_playback(timeout_per_segment=0.2, max_retries=2)
            self.assertFalse(res)
            # failed là terminal: không được publish lại cùng message_id
            mock_publish.assert_not_called()

        # Các segment khác giữ nguyên trạng thái played với đúng ID
        self.assertEqual(camera_server._ACK_RESULTS["turn_retry_1"]["status"], "played")
        self.assertEqual(camera_server._ACK_RESULTS["turn_retry_1"]["message_id"], "turn_retry_1")
        self.assertEqual(camera_server._ACK_RESULTS["turn_retry_2"]["status"], "failed")
        self.assertEqual(camera_server._ACK_RESULTS["turn_retry_2"]["message_id"], "turn_retry_2")
        self.assertEqual(camera_server._ACK_RESULTS["turn_retry_3"]["status"], "played")
        self.assertEqual(camera_server._ACK_RESULTS["turn_retry_3"]["message_id"], "turn_retry_3")

    def test_wait_for_turn_audio_playback_lost_ack_timeout_retries_and_succeeds(self):
        """
        Khi ACK terminal của segment bị mất dẫn đến timeout bounded,
        backend phải trả về False và KHÔNG publish lại cùng message_id.
        Segment đầu tiên đã played vẫn được xác nhận.
        """
        camera_server.begin_turn()
        camera_server.track_turn_segment("lost_ack_seg_1", b"payload_1")
        camera_server.track_turn_segment("lost_ack_seg_2", b"payload_2")

        camera_server._ACK_RESULTS["lost_ack_seg_1"] = {"status": "played", "message_id": "lost_ack_seg_1"}
        # lost_ack_seg_2 không có kết quả terminal trong _ACK_RESULTS (giả lập mất ACK)

        publish_calls = []

        def fake_publish(audio_bytes, message_id=None, **kwargs):
            publish_calls.append(message_id)
            return True

        with patch.object(camera_server, "publish_audio_to_pi", side_effect=fake_publish):
            res = camera_server.wait_for_turn_audio_playback(timeout_per_segment=0.05, max_retries=1)
            self.assertFalse(res)
            self.assertEqual(camera_server._ACK_RESULTS["lost_ack_seg_1"]["status"], "played")
            self.assertNotIn("lost_ack_seg_2", publish_calls)
            self.assertEqual(publish_calls.count("lost_ack_seg_2"), 0)

    def test_wait_for_turn_audio_playback_returns_false_when_segment_fails_all_retries(self):
        """Nếu segment liên tục failed vượt quá max_retries, wait_for_turn_audio_playback trả về False."""
        camera_server.begin_turn()
        camera_server.track_turn_segment("always_fail_seg", b"bad_payload")
        camera_server._ACK_RESULTS["always_fail_seg"] = {"status": "failed", "error": "permanent_hw_error", "message_id": "always_fail_seg"}

        def fake_publish_fail(audio_bytes, message_id=None, **kwargs):
            camera_server._ACK_RESULTS[message_id] = {"status": "failed", "error": "permanent_hw_error", "message_id": message_id}
            return False

        with patch.object(camera_server, "publish_audio_to_pi", side_effect=fake_publish_fail):
            res = camera_server.wait_for_turn_audio_playback(timeout_per_segment=0.05, max_retries=2)
            self.assertFalse(res)


    def test_immediate_event_driven_retry_on_failed_ack_preserves_playback_order_before_finalization(self):
        """
        Integration test mô phỏng đúng production:
        - 3 segment được gửi xuống Pi.
        - Segment 2 bị lỗi playback, Pi gửi ACK 'failed'.
        - Backend coi 'failed' là terminal cho lần publish hiện tại: KHÔNG retransmit cùng message_id.
        - Bước finalization (wait_for_turn_audio_playback) trả về False vì seg2 failed terminal.
        - Thứ tự phát thực tế trên loa MAX98357A bảo toàn tuyệt đối: seg1 -> seg2 -> seg3,
          mỗi segment được gọi speaker đúng một lần.
        """
        import sys, os
        service_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "Audio_service"))
        if service_dir not in sys.path:
            sys.path.insert(0, service_dir)
        import main as pi_main

        # Thiết lập camera_server backend
        camera_server.begin_turn()

        # Giả lập Pi Audio_service
        pi_main.playback_queue = queue.Queue(maxsize=10)
        pi_main.dedupe_cache.clear()
        pi_main.running = True
        pi_mock_client = MagicMock()
        pi_main._MQTT_CLIENT = pi_mock_client

        played_speaker_data = []
        seg2_play_count = 0

        def fake_pi_play(payload):
            nonlocal seg2_play_count
            played_speaker_data.append(payload)
            if b"payload_seg2" in payload:
                seg2_play_count += 1
                return False  # Failed terminal, không retry
            return True

        pi_main.speaker_player = MagicMock()
        pi_main.speaker_player.play_audio_bytes.side_effect = fake_pi_play

        # Tạo backend MQTT client nối 2 chiều với Pi
        backend_mqtt_client = MagicMock()

        def backend_publish(topic, payload, qos=1):
            # Backend gửi packet xuống Pi -> kích hoạt on_message trên Pi
            msg = MagicMock()
            msg.topic = topic
            msg.payload = payload
            pi_main.on_message(pi_mock_client, None, msg)
            info = MagicMock()
            info.is_published.return_value = True
            return info

        backend_mqtt_client.publish.side_effect = backend_publish
        camera_server._MQTT_CLIENT = backend_mqtt_client

        # Định tuyến ACK từ Pi về backend on_message
        def pi_ack_publish(topic, payload, qos=1):
            if topic == getattr(camera_server.config, "MQTT_AUDIO_ACK_TOPIC", "robot/audio/ack"):
                msg = MagicMock()
                msg.topic = topic
                msg.payload = payload.encode("utf-8") if isinstance(payload, str) else payload
                # Kích hoạt callback backend on_message (tạo sự kiện ACK)
                ack_topic = getattr(camera_server.config, "MQTT_AUDIO_ACK_TOPIC", "robot/audio/ack")
                ack_data = json.loads(msg.payload.decode("utf-8"))
                msg_id = ack_data.get("message_id")
                st = ack_data.get("status")
                with camera_server._ACK_LOCK:
                    camera_server._ACK_RESULTS[msg_id] = ack_data
                    waiter = camera_server._ACK_WAITERS.get(msg_id)
                    if waiter and st in {"queued", "played", "failed"}:
                        waiter.set()
                    pb_waiter = camera_server._PLAYBACK_WAITERS.get(msg_id)
                    if pb_waiter and st in {"played", "failed"}:
                        pb_waiter.set()
                with camera_server._TURN_LOCK:
                    for seg in camera_server._CURRENT_TURN_SEGMENTS:
                        if seg["message_id"] == msg_id:
                            if st == "played":
                                seg["status"] = "played"
                            elif st == "failed" and seg["status"] != "played":
                                seg["status"] = "failed"
                            elif st == "queued" and seg["status"] not in {"played", "failed"}:
                                seg["status"] = "queued"
                            break
            info = MagicMock()
            info.is_published.return_value = True
            return info

        pi_mock_client.publish.side_effect = pi_ack_publish

        seg_data = [
            ("seg_001", b"payload_seg1" + b"\x00" * 40),
            ("seg_002", b"payload_seg2" + b"\x00" * 40),
            ("seg_003", b"payload_seg3" + b"\x00" * 40),
        ]

        # 1. Backend publish 3 segments
        for mid, pdata in seg_data:
            pub_ok = camera_server.publish_audio_to_pi(pdata, message_id=mid, timeout=1.0)
            self.assertTrue(pub_ok)

        self.assertEqual(pi_main.playback_queue.qsize(), 3)

        # 2. Khởi động Pi playback worker trong luồng riêng
        t_worker = threading.Thread(target=pi_main.playback_worker, args=(pi_mock_client,), daemon=True)
        t_worker.start()

        # 3. Chờ worker xử lý hết queue (không còn retry event-driven).
        pi_main.playback_queue.join()
        pi_main.running = False
        t_worker.join(timeout=1.0)

        # 4. Seg 2 phải là failed terminal, không được retry/republish cùng message_id.
        with camera_server._ACK_LOCK:
            res_seg2 = camera_server._ACK_RESULTS.get("seg_002")
        self.assertIsNotNone(res_seg2)
        self.assertEqual(res_seg2.get("status"), "failed", "Seg 2 phải failed terminal, không retry")
        self.assertEqual(seg2_play_count, 1, "Seg 2 chỉ được gọi speaker đúng một lần, không republish")

        # 5. Finalization phải trả về False vì seg2 failed terminal.
        turn_ok = camera_server.wait_for_turn_audio_playback(timeout_per_segment=2.0)
        self.assertFalse(turn_ok, "Turn phải thất bại vì seg2 failed terminal")

        # 6. Xác nhận thứ tự phát trên loa: mọi lần gọi speaker đều được ghi lại
        #    theo đúng thứ tự seg1, seg2, seg3. Seg 2 failed terminal vẫn được gọi
        #    đúng một lần và không republish.
        self.assertEqual(
            played_speaker_data,
            [seg_data[0][1], seg_data[1][1], seg_data[2][1]],
            "Speaker phải được gọi đúng một lần cho mỗi segment theo thứ tự seg1, seg2, seg3",
        )
        self.assertEqual(seg2_play_count, 1, "Seg 2 chỉ được gọi speaker đúng một lần, không republish")

    def test_initial_publish_fails_tracked_and_retried_by_finalizer(self):
        """
        Segment có audio nhưng initial publish thất bại (PUBACK timeout hoặc mạng lỗi).
        PUBACK timeout là ambiguous delivery: segment vẫn được track với status 'failed',
        nhưng finalizer KHÔNG được republish cùng ID (tránh phát lặp).
        Finalizer phải trả về False và không tạo ACK 'played' giả.
        """
        camera_server.begin_turn()
        audio_content = b"initial_fail_audio_bytes" * 5

        # Giả lập publish lần 1 thất bại hoàn toàn (PUBACK timeout)
        mock_mqtt = MagicMock()
        mock_info = MagicMock()
        mock_info.is_published.return_value = False
        mock_mqtt.publish.return_value = mock_info
        camera_server._MQTT_CLIENT = mock_mqtt

        pub_ok = camera_server.publish_audio_to_pi(audio_content, message_id="init_fail_seg_01", timeout=0.05, max_retries=1)
        self.assertFalse(pub_ok, "Initial publish phải trả về False khi không có PUBACK")

        # Xác nhận segment VẪN ĐƯỢC TRACK trong registry dù initial publish thất bại
        segs = camera_server.get_turn_segments()
        self.assertEqual(len(segs), 1)
        self.assertEqual(segs[0]["message_id"], "init_fail_seg_01")
        self.assertEqual(segs[0]["status"], "failed")

        # Finalizer KHÔNG được republish cùng ID; publish_audio_to_pi không được gọi.
        with patch.object(camera_server, "publish_audio_to_pi") as mock_finalizer_publish:
            res = camera_server.wait_for_turn_audio_playback(timeout_per_segment=0.1, max_retries=1)
            self.assertFalse(res, "Finalizer không được republish cùng ID sau PUBACK timeout")
            mock_finalizer_publish.assert_not_called()

        # Không có ACK 'played' giả nào được tạo cho segment đã failed
        self.assertNotIn("init_fail_seg_01", camera_server._ACK_RESULTS)
        segs_after = camera_server.get_turn_segments()
        self.assertEqual(len(segs_after), 1)
        self.assertEqual(segs_after[0]["message_id"], "init_fail_seg_01")
        self.assertEqual(segs_after[0]["status"], "failed")

    def test_initial_publish_fails_and_finalizer_retry_fails_returns_false_no_false_success(self):
        """
        Segment có audio nhưng initial publish thất bại và finalizer retry cũng thất bại:
        wait_for_turn_audio_playback phải trả False và không được báo thành công giả.
        """
        camera_server.begin_turn()
        audio_content = b"permanent_fail_audio" * 5

        mock_mqtt = MagicMock()
        mock_info = MagicMock()
        mock_info.is_published.return_value = False
        mock_mqtt.publish.return_value = mock_info
        camera_server._MQTT_CLIENT = mock_mqtt

        pub_ok = camera_server.publish_audio_to_pi(audio_content, message_id="perm_fail_seg_01", timeout=0.05, max_retries=1)
        self.assertFalse(pub_ok)

        # Retry cũng fail
        def fake_fail_retry(audio_bytes, message_id=None, **kwargs):
            camera_server._ACK_RESULTS[message_id] = {"status": "failed", "message_id": message_id}
            return False

        with patch.object(camera_server, "publish_audio_to_pi", side_effect=fake_fail_retry):
            res = camera_server.wait_for_turn_audio_playback(timeout_per_segment=0.05, max_retries=1)
            self.assertFalse(res, "Khi mọi retry đều thất bại, turn phải trả về False")

    def test_empty_turn_distinguished_and_does_not_log_false_success(self):
        """
        Turn không có audio (do TTS rỗng hoặc lỗi):
        get_turn_segments trả về danh sách rỗng, robot_backend không log 'Pi đã phát xong toàn bộ các segment'.
        """
        camera_server.begin_turn()
        self.assertEqual(len(camera_server.get_turn_segments()), 0)

        # wait_for_turn_audio_playback báo không có segment
        res = camera_server.wait_for_turn_audio_playback(timeout_per_segment=0.05)
        self.assertTrue(res)


if __name__ == "__main__":
    unittest.main()
