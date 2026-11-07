import unittest
from unittest.mock import MagicMock, patch
import threading
import time


class DeepSeekTTSDeliveryTests(unittest.TestCase):
    def setUp(self):
        # Patch heavy dependencies so RobotBackendService runs purely in memory without real hardware or external APIs
        self.patchers = [
            patch("robot_backend._ensure_project_python"),
            patch("robot_backend._ensure_ollama_running"),
            patch("robot_backend.get_server"),
            patch("robot_backend.GazeBridge"),
            patch("robot_backend.AdmissionAssistant"),
            patch("robot_backend.WakeWordListener"),
            patch("robot_backend.download_tts"),
        ]
        for p in self.patchers:
            p.start()

        import robot_backend
        self.rb = robot_backend
        self.service = self.rb.RobotBackendService()
        self.service.ws_server = MagicMock()
        self.service.camera_server = MagicMock()
        self.service.camera_server.STATE_LOCK = threading.Lock()
        self.service.camera_server.STATE = {
            "user_emotion": "neutral",
            "face_detected": False,
            "speaking": False,
            "thinking": False,
        }
        self.service.affect_min_observations = 3
        self.service.affect_min_duration = 0.05
        self._mock_segments = []
        self.service.camera_server.begin_turn.side_effect = lambda: self._mock_segments.clear()
        self.service.camera_server.get_turn_segments.side_effect = lambda: list(self._mock_segments)
        def mock_track(msg_id, audio, raw=False, **kw):
            self._mock_segments.append({"message_id": msg_id, "audio_bytes": audio, "status": "queued"})
        self.service.camera_server.track_turn_segment.side_effect = mock_track
        def mock_publish(audio, **kw):
            msg_id = kw.get("message_id") or "mock_msg"
            mock_track(msg_id, audio)
            return True
        self.service.camera_server.publish_audio_to_pi.side_effect = mock_publish
        self.service.camera_server.wait_for_turn_audio_playback.return_value = True
        self.rb._CURRENT_INTERRUPT.clear()
        self.rb._RUNNING = True

    def tearDown(self):
        self.rb._CURRENT_INTERRUPT.clear()
        self.rb._RUNNING = True
        for p in self.patchers:
            p.stop()

    def test_slow_tts_past_10s_is_delivered_exactly_once(self):
        """TTS chậm hơn ngưỡng 10 giây cũ (>10s trong simulated clock) vẫn được publish đúng 1 lần."""
        answer_text = "Hệ thống cơ điện tử kết hợp cơ khí, điện tử và công nghệ thông tin."
        self.service.assistant.stream_answer.return_value = iter([answer_text])

        tts_release = threading.Event()
        start_wait_seen = threading.Event()
        current_time = [100.0]

        def fake_monotonic():
            val = current_time[0]
            if val == 100.0:
                start_wait_seen.set()
            return val

        def delayed_download_tts(text, voice_style=None, provider=None, allow_fallback=None, return_meta=False, prevalidated=False):
            tts_release.wait(timeout=3.0)
            audio = b"deepseek_slow_tts_audio_bytes"
            if return_meta:
                return audio, {"provider": provider or "fake"}
            return audio

        self.rb.download_tts.side_effect = delayed_download_tts

        published_audio = []
        self.service.camera_server.publish_audio_to_pi.side_effect = lambda b, **kwargs: (published_audio.append(b), True)[1]

        with patch("time.monotonic", side_effect=fake_monotonic), patch("time.sleep", return_value=None):
            proc_thread = threading.Thread(
                target=self.service.process_question,
                args=("Cơ điện tử là gì?",)
            )
            proc_thread.start()

            # Chờ consumer bắt đầu chờ với start_wait = 100.0
            self.assertTrue(start_wait_seen.wait(timeout=2.0), "Consumer phải bắt đầu ghi nhận start_wait")

            # Tiến đồng hồ lên 112.5 giây (12.5s trôi qua, vượt ngưỡng 10.0 giây cũ)
            current_time[0] = 112.5

            # Giải phóng cho downloader hoàn thành sau ngưỡng 10s cũ
            tts_release.set()

            proc_thread.join(timeout=3.0)
            self.assertFalse(proc_thread.is_alive(), "Luồng process_question phải kết thúc")

        # Âm thanh phải được publish đúng một lần
        self.assertEqual(len(published_audio), 1, "Audio phải được publish đúng một lần")
        self.assertEqual(published_audio[0], b"deepseek_slow_tts_audio_bytes")
        self.service.camera_server.publish_audio_to_pi.assert_called_once()
        self.assertEqual(
            self.service.camera_server.publish_audio_to_pi.call_args.args[0],
            b"deepseek_slow_tts_audio_bytes",
        )

    def test_fast_local_answer_tts_delivered_as_normal(self):
        """Câu trả lời local nhanh vẫn publish âm thanh bình thường đúng 1 lần."""
        answer_text = "Khoa Cơ khí IUH thành lập năm 1999."
        self.service.assistant.stream_answer.return_value = iter([answer_text])
        self.rb.download_tts.return_value = b"fast_local_audio"

        published_audio = []
        self.service.camera_server.publish_audio_to_pi.side_effect = lambda b, **kwargs: (published_audio.append(b), True)[1]

        with patch("time.sleep", return_value=None):
            self.service.process_question("Khoa thành lập năm nào?")

        self.assertEqual(len(published_audio), 1)
        self.assertEqual(published_audio[0], b"fast_local_audio")

    def test_empty_tts_does_not_publish_and_completes_cleanly(self):
        """TTS trả về rỗng không làm crash, không publish và hoàn tất sạch sẽ."""
        answer_text = "Câu trả lời nhưng TTS lỗi trả về rỗng."
        self.service.assistant.stream_answer.return_value = iter([answer_text])
        self.rb.download_tts.return_value = b""

        published_audio = []
        self.service.camera_server.publish_audio_to_pi.side_effect = lambda b, **kwargs: published_audio.append(b)

        with patch("time.sleep", return_value=None):
            self.service.process_question("Câu hỏi test rỗng?")

        self.assertEqual(len(published_audio), 0, "Không được publish audio khi TTS rỗng")
        # Cuối lượt nói, trạng thái thinking và speaking phải được giải phóng về False
        self.service.camera_server.set_thinking.assert_called_with(False)
        self.service.camera_server.set_speaking.assert_called_with(False)

    def test_error_tts_does_not_publish_and_handles_exception(self):
        """TTS ném ngoại lệ không làm chết worker và tiến trình kết thúc an toàn."""
        answer_text = "Câu trả lời khi TTS mạng lỗi."
        self.service.assistant.stream_answer.return_value = iter([answer_text])
        self.rb.download_tts.side_effect = RuntimeError("Mất kết nối Edge TTS")

        published_audio = []
        self.service.camera_server.publish_audio_to_pi.side_effect = lambda b, **kwargs: published_audio.append(b)

        with patch("time.sleep", return_value=None):
            self.service.process_question("Câu hỏi test exception?")

        self.assertEqual(len(published_audio), 0, "Không được publish khi TTS lỗi")
        self.service.camera_server.set_thinking.assert_called_with(False)
        self.service.camera_server.set_speaking.assert_called_with(False)

    def test_interrupt_during_wait_aborts_immediately(self):
        """Ngắt trong khi đang chờ TTS phải thoát ngay mà không chờ hết timeout."""
        answer_text = "Câu trả lời dài đang được sinh ra."
        self.service.assistant.stream_answer.return_value = iter([answer_text])

        tts_started = threading.Event()
        tts_hang = threading.Event()

        def hanging_download_tts(text, voice_style=None, provider=None, allow_fallback=None, return_meta=False, prevalidated=False):
            tts_started.set()
            tts_hang.wait(timeout=3.0)
            audio = b"audio"
            if return_meta:
                return audio, {"provider": provider or "fake"}
            return audio

        self.rb.download_tts.side_effect = hanging_download_tts

        with patch("time.sleep", return_value=None):
            proc_thread = threading.Thread(
                target=self.service.process_question,
                args=("Câu hỏi test interrupt?",)
            )
            proc_thread.start()

            self.assertTrue(tts_started.wait(timeout=2.0))
            # Kích hoạt ngắt khi đang chờ
            self.rb._CURRENT_INTERRUPT.set()

            proc_thread.join(timeout=1.0)
            self.assertFalse(proc_thread.is_alive(), "Luồng phải dừng ngay khi có interrupt")

            tts_hang.set()

        self.service.camera_server.publish_audio_to_pi.assert_not_called()
        self.service.camera_server.set_speaking.assert_called_with(False)

    def test_russian_input_does_not_reach_llm_and_speaks_fallback(self):
        """Input tiếng Nga: không gọi assistant.stream_answer, speak_text nhận INPUT_LANGUAGE_FALLBACK, raw không tới subtitle."""
        from src.language_policy import INPUT_LANGUAGE_FALLBACK

        russian_input = "Что такое мехатроника?"
        self.service.assistant.stream_answer.return_value = iter(["unused"])
        self.rb.download_tts.return_value = b"fallback_audio"

        published_audio = []
        self.service.camera_server.publish_audio_to_pi.side_effect = lambda b, **kwargs: (published_audio.append(b), True)[1]

        with patch("time.sleep", return_value=None):
            self.service.process_question(russian_input)

        self.service.assistant.stream_answer.assert_not_called()
        self.rb.download_tts.assert_called()
        called_texts = [c.args[0] if c.args else c.kwargs.get("text") for c in self.rb.download_tts.call_args_list]
        self.assertIn(INPUT_LANGUAGE_FALLBACK, called_texts)
        for t in called_texts:
            self.assertNotIn(russian_input, t or "")
        for call in self.service.ws_server.send_subtitle.call_args_list:
            payload = call.args[0] if call.args else call.kwargs.get("text", "")
            self.assertNotIn(russian_input, str(payload))

    def test_mechatronics_vs_automation_question_reaches_provider_once_and_speaks_technical_answer(self):
        """Câu hỏi so sánh Cơ điện tử/Tự động hóa: scope allow, provider gọi đúng
        một lần, câu trả lời tiếng Việt chuyên môn có acronym/thuật ngữ Latin
        không bị thay bằng OUTPUT_LANGUAGE_FALLBACK.
        """
        from src.language_policy import OUTPUT_LANGUAGE_FALLBACK

        question = "Cơ điện tử và tự động hóa khác nhau như thế nào?"
        technical_answer = (
            "Cơ điện tử là sự tích hợp giữa cơ khí, điện tử, điều khiển và lập trình, "
            "còn tự động hóa tập trung vào việc dùng PLC, SCADA, HMI, robot, sensor, "
            "actuator và controller để vận hành hệ thống mà không cần con người can thiệp."
        )
        self.service.assistant.stream_answer.return_value = iter([technical_answer])
        self.rb.download_tts.return_value = b"technical_audio"

        published_audio = []
        self.service.camera_server.publish_audio_to_pi.side_effect = lambda b, **kwargs: (published_audio.append(b), True)[1]

        with patch("time.sleep", return_value=None):
            self.service.process_question(question)

        # Runtime normalizes the question before calling the provider, so the
        # exact text may differ slightly; we only require exactly one call.
        self.service.assistant.stream_answer.assert_called_once()
        called_texts = [
            c.args[0] if c.args else c.kwargs.get("text")
            for c in self.rb.download_tts.call_args_list
        ]
        self.assertTrue(called_texts, "download_tts phải được gọi với câu trả lời kỹ thuật")
        for t in called_texts:
            self.assertNotEqual((t or "").strip(), OUTPUT_LANGUAGE_FALLBACK)
            self.assertNotIn(OUTPUT_LANGUAGE_FALLBACK, t or "")
        joined = " ".join(t or "" for t in called_texts)
        self.assertIn("Cơ điện tử", joined)
        self.assertIn("tự động hóa", joined)
        # TTS may segment the answer; PLC and SCADA must appear somewhere in the
        # joined spoken texts, not necessarily within the same chunk.
        self.assertIn("PLC", joined, f"expected PLC in spoken texts, got: {called_texts!r}")
        self.assertIn("SCADA", joined, f"expected SCADA in spoken texts, got: {called_texts!r}")
        self.assertTrue(published_audio, "phải publish audio cho câu trả lời kỹ thuật")

    def test_multi_chunk_vietnamese_then_russian_only_fallback_emitted(self):
        """Generator trả nhiều chunk Việt rồi Nga: không chunk gốc nào tới download_tts/subtitle, chỉ OUTPUT_LANGUAGE_FALLBACK."""
        from src.language_policy import OUTPUT_LANGUAGE_FALLBACK

        chunks = [
            "Cơ điện tử là ngành kết hợp cơ khí và điện tử. ",
            "Что такое мехатроника?",
        ]
        self.service.assistant.stream_answer.return_value = iter(chunks)
        self.rb.download_tts.return_value = b"fallback_audio"

        published_audio = []
        self.service.camera_server.publish_audio_to_pi.side_effect = lambda b, **kwargs: (published_audio.append(b), True)[1]

        with patch("time.sleep", return_value=None):
            self.service.process_question("Cơ điện tử là gì?")

        called_texts = [c.args[0] if c.args else c.kwargs.get("text") for c in self.rb.download_tts.call_args_list]
        joined_tts = " ".join((t or "") for t in called_texts)
        self.assertIn(OUTPUT_LANGUAGE_FALLBACK, joined_tts)
        for t in called_texts:
            self.assertNotRegex(t or "", r"[\u0400-\u04FF]")
            for chunk in chunks:
                self.assertNotIn(chunk.strip(), (t or ""))
        for call in self.service.ws_server.send_subtitle.call_args_list:
            payload = call.args[0] if call.args else call.kwargs.get("text", "")
            self.assertNotRegex(str(payload), r"[\u0400-\u04FF]")
            for chunk in chunks:
                self.assertNotIn(chunk.strip(), str(payload))

    def test_timeout_beyond_max_limit_logs_and_continues_without_audio(self):
        """Khi vượt quá timeout tối đa (30s), consumer tiếp tục mà không treo vô hạn."""
        answer_text = "Câu trả lời bị timeout TTS hoàn toàn."
        self.service.assistant.stream_answer.return_value = iter([answer_text])

        start_wait_seen = threading.Event()
        tts_unblock = threading.Event()
        current_time = [100.0]

        def fake_monotonic():
            val = current_time[0]
            if val >= 100.0:
                start_wait_seen.set()
            current_time[0] += 10.0
            return val

        def stalled_download_tts(text, voice_style=None, provider=None, allow_fallback=None, return_meta=False, prevalidated=False):
            tts_unblock.wait(timeout=3.0)
            audio = b"late_audio"
            if return_meta:
                return audio, {"provider": provider or "fake"}
            return audio

        self.rb.download_tts.side_effect = stalled_download_tts

        published_audio = []
        self.service.camera_server.publish_audio_to_pi.side_effect = lambda b, **kwargs: published_audio.append(b)

        with patch("time.monotonic", side_effect=fake_monotonic), patch("time.sleep", return_value=None):
            proc_thread = threading.Thread(
                target=self.service.process_question,
                args=("Câu hỏi test timeout?",)
            )
            proc_thread.start()

            self.assertTrue(start_wait_seen.wait(timeout=2.0), "Consumer phải bắt đầu ghi nhận start_wait")
            # Vượt quá 30.0 giây (35s trôi qua)
            current_time[0] = 135.0

            proc_thread.join(timeout=2.0)
            self.assertFalse(proc_thread.is_alive(), "Luồng phải kết thúc sau timeout")
            tts_unblock.set()

        self.assertEqual(len(published_audio), 0, "Không được publish audio khi đã timeout")
        self.service.camera_server.set_thinking.assert_called_with(False)
        self.service.camera_server.set_speaking.assert_called_with(False)


if __name__ == "__main__":
    unittest.main()
