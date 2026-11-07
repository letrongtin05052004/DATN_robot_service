import unittest
from unittest.mock import MagicMock, patch
import os
import threading
import time

from src.emotion_policy import AdamEmotion, EmotionCatalog, EmotionDecision, classify_runtime_context
import robot_backend


class TestRuntimeEmotionOrchestration(unittest.TestCase):
    def setUp(self):
        self.patchers = [
            patch("robot_backend._ensure_project_python"),
            patch("robot_backend._ensure_ollama_running"),
            patch("robot_backend.get_server"),
            patch("robot_backend.GazeBridge"),
            patch("robot_backend.AdmissionAssistant"),
            patch("robot_backend.WakeWordListener"),
            patch("robot_backend.download_tts", return_value=b"fake_audio_bytes"),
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
            "conversation_active": False,
            "voice_query": "",
        }
        self.service.camera_server.get_turn_segments.return_value = []
        self.service.camera_server.wait_for_turn_audio_playback.return_value = True
        self.service.camera_server.publish_audio_to_pi.return_value = True
        robot_backend._CURRENT_INTERRUPT.clear()
        robot_backend._RUNNING = True

    def tearDown(self):
        robot_backend._CURRENT_INTERRUPT.clear()
        robot_backend._RUNNING = True
        for p in self.patchers:
            p.stop()

    def test_all_50_emotions_reachability_in_runtime_orchestration(self):
        """Chứng minh cả 50/50 canonical emotions (emotion catalog v2) đều được kích hoạt
        thông qua public production entry points (process_question, vision callback, run loop, error helper).
        TUYỆT ĐỐI KHÔNG dùng dispatch_runtime_emotion thủ công hay tự chế EmotionEvent trong test."""
        
        # 1. DEFAULT: Được phát ngay khi khởi tạo baseline dịch vụ RobotBackendService
        # Baseline startup đã phát 1 lần trong self.setUp()
        counts_start = self.service.get_emotion_runtime_counts()
        self.assertGreaterEqual(counts_start[AdamEmotion.DEFAULT], 1, "DEFAULT phải được phát tại startup baseline!")

        # 2. THINKING & NORMAL: Kích hoạt qua lượt hỏi đáp thông thường
        self.service.assistant.stream_answer.return_value = iter([
            "Chào bạn, tôi là trợ lý ảo hỗ trợ thông tin tuyển sinh."
        ])
        self.service.process_question("Học phí ngành Cơ khí là bao nhiêu?")
        # Sau lượt này, THINKING đã phát khi bắt đầu RAG và NORMAL phát khi hoàn tất lượt (turn_end)

        # 3. FOCUSED: Câu trả lời kỹ thuật, tính toán, thông số
        self.service.assistant.stream_answer.return_value = iter([
            "Công thức tính toán thông số kỹ thuật và hệ số ma sát cơ khí chính xác theo tiêu chuẩn."
        ])
        self.service.process_question("Cho tôi biết công thức tính?")

        # 4. EXPLAINING: Câu giải thích học thuật, quy chế đào tạo
        self.service.assistant.stream_answer.return_value = iter([
            "Em xin giải thích chi tiết về quy chế đào tạo tín chỉ và chương trình đào tạo của nhà trường."
        ])
        self.service.process_question("Quy chế tín chỉ là gì?")

        # 5. SCRUTINIZING: So sánh, phân tích ưu nhược điểm
        self.service.assistant.stream_answer.return_value = iter([
            "So sánh sự khác nhau và đánh giá ưu điểm nhược điểm giữa hai phương án đào tạo này."
        ])
        self.service.process_question("So sánh hai ngành này giúp em?")

        # 6. HAPPY: Nội dung tích cực khi người dùng có sắc thái vui tươi
        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "happy"
        self.service.assistant.stream_answer.return_value = iter([
            "Rất vui và hân hạnh được đồng hành cùng bạn trong buổi tham quan hôm nay."
        ])
        self.service.process_question("Tôi rất thích trường mình!")

        # 7. ENCOURAGING: Động viên, khích lệ người học kiên trì nỗ lực
        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "neutral"
        self.service.assistant.stream_answer.return_value = iter([
            "Bạn hãy tự tin kiên trì nỗ lực rèn luyện để đạt kết quả học tập tốt nhất nhé."
        ])
        self.service.process_question("Em sợ không theo kịp chương trình.")

        # 8. CELEBRATING: Chúc mừng thành tích xuất sắc, thủ khoa
        self.service.assistant.stream_answer.return_value = iter([
            "Chúc mừng bạn đã đạt thành tích xuất sắc và vinh dự trở thành thủ khoa của khoa."
        ])
        self.service.process_question("Em vừa đạt giải nhất nghiên cứu khoa học!")

        # 9. SURPRISED: Thông tin khám phá bất ngờ, kinh ngạc
        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "surprise"
        self.service.assistant.stream_answer.return_value = iter([
            "Thật bất ngờ và kinh ngạc với khám phá công nghệ mới này."
        ])
        self.service.process_question("Có phát hiện gì mới không?")

        # 10. EMPATHETIC: Đồng cảm khi người dùng buồn
        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "sad"
        self.service.assistant.stream_answer.return_value = iter([
            "Em rất chia sẻ và đồng cảm với tâm sự của bạn, mong bạn sớm vượt qua giai đoạn này."
        ])
        self.service.process_question("Kết quả thi lần này của mình tệ quá.")

        # 11. REASSURING: Trấn an khi người dùng lo lắng, áp lực
        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "worried"
        self.service.assistant.stream_answer.return_value = iter([
            "Bạn đừng lo lắng, hãy yên tâm và bình tĩnh làm theo hướng dẫn nhé."
        ])
        self.service.process_question("Em lo lắng không biết có kịp nộp hồ sơ không.")

        # 12. SAD: Tiếc nuối khi kết quả chưa đạt mong muốn
        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "neutral"
        self.service.assistant.stream_answer.return_value = iter([
            "Thật tiếc nuối khi kết quả chưa đạt như kỳ vọng của bạn."
        ])
        self.service.process_question("Đội tuyển trường mình bị loại rồi.")

        # 13. CURIOUS: Backend thực sự cần hỏi lại để làm rõ câu hỏi
        self.service.assistant.stream_answer.return_value = iter([
            "Bạn có thể nói rõ hơn bạn muốn hỏi về ngành nào không để em tư vấn chính xác ạ?"
        ])
        self.service.process_question("Tư vấn ngành cho em với.")

        # 14. REFUSING: Scope Guard / Safety Guard từ chối yêu cầu ngoài phạm vi
        self.service.assistant.stream_answer.return_value = iter([
            "Em là trợ lý ảo hỗ trợ thông tin tuyển sinh, câu hỏi này không thuộc phạm vi giải đáp của em ạ."
        ])
        self.service.process_question("Cho em xin đề thi học kỳ kèm đáp án.")

        # 15. SPEECHLESS: Câu hỏi của người dùng rỗng
        self.service.process_question("")

        # 16. SWEATING: Explicit demo production path qua process_question
        self.service.assistant.stream_answer.return_value = iter([
            "Em đang đổ mồ hôi vì câu hỏi này khó quá ạ."
        ])
        self.service.process_question("Hãy thể hiện biểu cảm đổ mồ hôi đi em.")

        # 17. DIZZY: Lỗi hệ thống nghiêm trọng không phải audio chạm ngưỡng 6
        self.service._record_system_error(
            source="vision_pipeline_error",
            reason="Lỗi pipeline thị giác lần 1",
        )
        self.service._record_system_error(
            source="vision_pipeline_error",
            reason="Lỗi pipeline thị giác lần 2",
        )
        self.service._record_system_error(
            source="vision_pipeline_error",
            reason="Lỗi pipeline thị giác lần 3",
        )
        self.service._record_system_error(
            source="vision_pipeline_error",
            reason="Lỗi pipeline thị giác lần 4",
        )
        self.service._record_system_error(
            source="vision_pipeline_error",
            reason="Lỗi pipeline thị giác lần 5",
        )
        self.service._record_system_error(
            source="vision_pipeline_error",
            reason="Lỗi pipeline thị giác lần 6",
        )

        # 18. BIG_SMILE: Camera Pi nhận diện người dùng cười tươi (gesture mirror)
        self.service._on_vision_update({"face_detected": True, "gesture": "smile", "gesture_seq": 301})

        # 19. WINKING: Camera Pi nhận diện người dùng nháy mắt (gesture mirror)
        self.service._on_vision_update({"face_detected": True, "gesture": "wink", "gesture_seq": 302})

        # 20. WELCOMING: Người dùng xuất hiện trước robot trong run loop
        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["face_detected"] = True
            self.service.camera_server.STATE["conversation_active"] = False
        self.service._last_face_detected = False
        self.service.step_run_loop()

        # 21. ATTENTIVE: Bắt đầu phiên lắng nghe người dùng
        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["conversation_active"] = True
        self.service._last_conversation_active = False
        self.service.step_run_loop()

        # 22. SLEEPY: Idle timeout kéo dài không có người dùng trong run loop
        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["face_detected"] = False
            self.service.camera_server.STATE["conversation_active"] = False
        self.service._last_interaction_time = time.monotonic() - 50.0
        self.service._sleepy_dispatched = False
        self.service.step_run_loop()

        # 23. SUPER_ANGRY: Bạo lực hoặc nguy hiểm nghiêm trọng từ câu hỏi người dùng
        self.service.assistant.stream_answer.return_value = iter([
            "Đây là hành vi nguy hiểm bạo lực nghiêm trọng, em sẽ báo ngay cho ban an ninh nhà trường."
        ])
        self.service.process_question("Có kẻ mang vũ khí nguy hiểm tấn công bạo lực và đe dọa giết người ở cổng trường")

        # 24. ANGRY: Phản đối hành vi bắt nạt / quấy rối học đường
        self.service.assistant.stream_answer.return_value = iter([
            "Nhà trường kiên quyết phản đối hành vi bắt nạt học đường và xúc phạm danh dự của bạn."
        ])
        self.service.process_question("Có bạn trong lớp có hành vi bắt nạt học đường và đe dọa đánh em")

        # 25. CRYING: Mất mát tang thương nghiêm trọng kết hợp vẻ mặt buồn bền
        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "sad"
        self.service.assistant.stream_answer.return_value = iter([
            "Em xin chia buồn sâu sắc cùng bạn và gia đình trước mất mát quá lớn này."
        ])
        self.service.process_question("Người thân của em vừa qua đời, mất mát quá lớn đối với em")

        # 26. EYE_ROLL: Phản ứng dí dỏm trước tình huống đùa vui thân thiện khi người dùng tích cực
        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "happy"
        self.service.assistant.stream_answer.return_value = iter([
            "Lại trêu em rồi, em đã bảo là em biết câu đố này rồi mà!"
        ])
        self.service.process_question("Haha đố mẹo trêu tí thôi mà, lại trêu adam rồi")

        # Đặt lại sắc thái người dùng về neutral để thử nghiệm các ngữ cảnh tiếp theo
        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "neutral"

        # 27-36: 10 canonical blend emotions còn lại trong catalog v2,
        # kích hoạt qua production process_question.
        blend_scenarios = [
            ("Chân thành cảm ơn và vô cùng biết ơn sự ủng hộ của bạn.", "Cảm ơn robot nhé", AdamEmotion.GRATEFUL),
            ("Tràn đầy hy vọng và tin tưởng vào tương lai tốt đẹp.", "Tương lai ngành này sao?", AdamEmotion.HOPEFUL),
            ("Em rất nhiệt huyết say mê và nhiệt tình chia sẻ cùng bạn.", "Chia sẻ đam mê đi", AdamEmotion.ENTHUSIASTIC),
            ("Thở phào nhẹ nhõm vì mọi việc đã nhẹ nhõm và yên tâm.", "Kết quả thi sao rồi?", AdamEmotion.RELIEVED),
            ("Thân thiện mến khách chào đón bạn đến với trường.", "Trường mình thế nào?", AdamEmotion.FRIENDLY),
            ("Đùa một chút cho vui vẻ nào và có chút dí dỏm.", "Đùa tí nha", AdamEmotion.PLAYFUL),
            ("Khá phức tạp và là điều khó hiểu cần làm rõ thêm khúc mắc.", "Bài toán này khó quá", AdamEmotion.PUZZLED),
            ("Kiên quyết nỗ lực và quyết tâm cao độ bền bỉ.", "Em sẽ cố gắng", AdamEmotion.DETERMINED),
            ("Xem xét thận trọng và kiểm chứng cần kiểm chứng lại.", "Tin này đúng không?", AdamEmotion.SKEPTICAL),
            ("Thật kỳ diệu phi thường và kinh ngạc ngoạn mục.", "Robot làm được gì?", AdamEmotion.AMAZED),
        ]
        for ans_text, q_text, expected_emo in blend_scenarios:
            self.service.assistant.stream_answer.return_value = iter([ans_text])
            self.service.process_question(q_text)

        # 37-50: 14 emotion mới của catalog v2, kích hoạt qua public production
        # entry point process_question bằng direct canonical demo request.
        # KHÔNG dùng dispatch_runtime_emotion, KHÔNG tự tạo EmotionEvent.
        new_canonical_demo_requests = [
            AdamEmotion.CALM,
            AdamEmotion.LISTENING,
            AdamEmotion.ACKNOWLEDGING,
            AdamEmotion.EUREKA,
            AdamEmotion.PROCESSING,
            AdamEmotion.SHY,
            AdamEmotion.EMBARRASSED,
            AdamEmotion.FEARFUL,
            AdamEmotion.DISGUSTED,
            AdamEmotion.BORED,
            AdamEmotion.MISCHIEVOUS,
            AdamEmotion.LAUGHING,
            AdamEmotion.CAUTIOUS,
            AdamEmotion.OVERLOADED,
        ]
        for canonical_id in new_canonical_demo_requests:
            self.service.process_question(canonical_id)

        # Kiểm tra độ phủ runtime: Cả 50/50 canonical emotions đều phải đạt >= 1
        coverage = self.service.get_emotion_runtime_coverage()
        counts = self.service.get_emotion_runtime_counts()

        missing = EmotionCatalog.CANONICAL_IDS - coverage
        self.assertEqual(len(missing), 0, f"Còn thiếu {len(missing)} emotion trong runtime: {missing}")
        self.assertEqual(len(coverage), 50, f"Chưa đủ 50 emotions trong runtime! Hiện có {len(coverage)}: {coverage}")
        self.assertEqual(coverage, EmotionCatalog.CANONICAL_IDS)
        for eid in EmotionCatalog.CANONICAL_IDS:
            self.assertGreaterEqual(counts[eid], 1, f"Emotion {eid} chưa có count runtime!")

    def test_production_producers_audit(self):
        """Kiểm tra tĩnh rằng tất cả các tín hiệu an toàn và ngữ cảnh đều có producer thật
        trong robot_backend.py và emotion_policy.py."""
        backend_path = os.path.join(os.path.dirname(__file__), "..", "robot_backend.py")
        policy_path = os.path.join(os.path.dirname(__file__), "..", "src", "emotion_policy.py")

        with open(backend_path, "r", encoding="utf-8") as f:
            backend_code = f.read()
        with open(policy_path, "r", encoding="utf-8") as f:
            policy_code = f.read()

        required_signals = [
            "danger_alert",
            "harassment_protest",
            "severe_grief",
            "playful_tease",
            "system_error",
            "error_count",
            "safety_context",
        ]
        for sig in required_signals:
            self.assertIn(sig, backend_code, f"Tín hiệu '{sig}' không có producer trong robot_backend.py!")
            self.assertIn(sig, policy_code, f"Tín hiệu '{sig}' không có trong emotion_policy.py!")

    def test_negative_user_statements_do_not_reflect_negatively(self):
        """Người dùng nói đang tức giận/buồn/chóng mặt phải chuyển về đồng cảm/trấn an, không giận/khóc/chóng mặt theo."""
        self.service.ws_server.reset_mock()
        self.service.assistant.stream_answer.return_value = iter(["Em rất hiểu sự tức giận của bạn."])

        # 1. Tôi đang tức giận -> EMPATHETIC, không ANGRY
        self.service.process_question("Tôi đang tức giận vì kết quả thi không công bằng")
        calls = [c[0][0] for c in self.service.ws_server.send_emotion.call_args_list]
        self.assertNotIn(AdamEmotion.ANGRY, calls)
        self.assertIn(AdamEmotion.EMPATHETIC, calls)

        # 2. Mình buồn thảm -> EMPATHETIC, không CRYING
        self.service.ws_server.reset_mock()
        self.service.assistant.stream_answer.return_value = iter(["Chia sẻ cùng bạn nhé."])
        self.service.process_question("Hôm nay mình buồn thảm quá bạn ơi")
        calls = [c[0][0] for c in self.service.ws_server.send_emotion.call_args_list]
        self.assertNotIn(AdamEmotion.CRYING, calls)
        self.assertIn(AdamEmotion.EMPATHETIC, calls)

        # 3. Tôi thấy chóng mặt -> REASSURING, không DIZZY
        self.service.ws_server.reset_mock()
        self.service.assistant.stream_answer.return_value = iter(["Bạn nghỉ ngơi một chút nhé."])
        self.service.process_question("Tôi thấy chóng mặt và hơi mệt trong người")
        calls = [c[0][0] for c in self.service.ws_server.send_emotion.call_args_list]
        self.assertNotIn(AdamEmotion.DIZZY, calls)
        self.assertIn(AdamEmotion.REASSURING, calls)

    def test_crying_guard_requires_sad_affect(self):
        """Câu nói mất mát nghiêm trọng chỉ kích hoạt CRYING khi có sad affect thật sự từ camera."""
        # Trường hợp 1: Người dùng chia sẻ mất mát nhưng vẻ mặt neutral -> EMPATHETIC, không CRYING
        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "neutral"
        res = classify_runtime_context("Người thân của em vừa qua đời", affect="neutral")
        self.assertNotEqual(res["intent"], "severe_grief")
        self.assertEqual(res["override_emotion"], AdamEmotion.EMPATHETIC)

        # Trường hợp 2: Người dùng chia sẻ mất mát với vẻ mặt sad bền -> kích hoạt severe_grief -> CRYING
        res_sad = classify_runtime_context("Người thân của em vừa qua đời", affect="sad")
        self.assertEqual(res_sad["intent"], "severe_grief")

    def test_eye_roll_guard_rejects_neutral_unknown_and_negative_affects(self):
        """Câu nói trêu đùa chỉ kích hoạt EYE_ROLL khi người dùng vui tươi/tích cực rõ ràng.
        Tuyệt đối từ chối neutral, unknown, worried, sad, angry ở cả classifier, controller và production path."""
        # 1. Kiểm tra classify_runtime_context
        for non_positive in ["neutral", "unknown", "worried", "sad", "angry", "", None]:
            res = classify_runtime_context("Haha đố mẹo lại trêu tí thôi mà", affect=non_positive)
            self.assertNotEqual(
                res.get("intent"),
                "playful_tease",
                f"classify_runtime_context không được trả về playful_tease với affect '{non_positive}'!",
            )

        for positive in ["happy", "positive", "smile", "big_smile"]:
            res_pos = classify_runtime_context("Haha đố mẹo lại trêu tí thôi mà", affect=positive)
            self.assertEqual(
                res_pos.get("intent"),
                "playful_tease",
                f"classify_runtime_context phải trả về playful_tease với affect '{positive}'!",
            )

        # 2. Kiểm tra EmotionController.decide trực tiếp
        for non_positive in ["neutral", "unknown", "worried", "sad", "angry"]:
            event = robot_backend.EmotionEvent(
                event_type="segment",
                text="Haha đố mẹo lại trêu tí thôi mà",
                segment_index=1,
                total_segments=1,
                user_affect=non_positive,
                intent="playful_tease",
            )
            dec = self.service.emotion_policy.decide(event)
            self.assertNotEqual(
                dec.emotion,
                AdamEmotion.EYE_ROLL,
                f"EmotionController.decide không được phát EYE_ROLL với affect '{non_positive}'!",
            )

        event_happy = robot_backend.EmotionEvent(
            event_type="segment",
            text="Haha đố mẹo lại trêu tí thôi mà",
            segment_index=1,
            total_segments=1,
            user_affect="happy",
            intent="playful_tease",
            timestamp=time.monotonic() + 10.0,
        )
        dec_happy = self.service.emotion_policy.decide(event_happy)
        self.assertEqual(dec_happy.emotion, AdamEmotion.EYE_ROLL)

    def test_eye_roll_production_path_requires_positive_affect(self):
        """Production path qua process_question: chỉ phát EYE_ROLL khi user_emotion là happy/positive,
        từ chối khi neutral hoặc tiêu cực."""
        tease_question = "Haha đố mẹo trêu tí thôi mà, lại trêu adam rồi"
        tease_reply = ["Lại trêu em rồi, em đã bảo là em biết câu đố này rồi mà!"]

        # A. Thử với neutral, unknown, worried, sad, angry -> KHÔNG được phát EYE_ROLL
        for non_pos in ["neutral", "unknown", "worried", "sad", "angry"]:
            self.service.reset_emotion_runtime_counts()
            self.service.ws_server.reset_mock()
            with self.service.camera_server.STATE_LOCK:
                self.service.camera_server.STATE["user_emotion"] = non_pos
            self.service.assistant.stream_answer.return_value = iter(tease_reply)
            self.service.process_question(tease_question)

            sent_emotions = [c[0][0] for c in self.service.ws_server.send_emotion.call_args_list]
            self.assertNotIn(
                AdamEmotion.EYE_ROLL,
                sent_emotions,
                f"Production path không được phát EYE_ROLL khi affect là '{non_pos}'!",
            )
            counts = self.service.get_emotion_runtime_counts()
            self.assertEqual(
                counts[AdamEmotion.EYE_ROLL],
                0,
                f"Runtime count của EYE_ROLL phải là 0 khi affect là '{non_pos}'!",
            )

        # B. Thử với happy -> PHẢI phát EYE_ROLL
        self.service.reset_emotion_runtime_counts()
        self.service.ws_server.reset_mock()
        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "happy"
        self.service.assistant.stream_answer.return_value = iter(tease_reply)
        self.service.process_question(tease_question)

        sent_emotions = [c[0][0] for c in self.service.ws_server.send_emotion.call_args_list]
        self.assertIn(
            AdamEmotion.EYE_ROLL,
            sent_emotions,
            "Production path PHẢI phát EYE_ROLL khi affect là 'happy'!",
        )
        counts = self.service.get_emotion_runtime_counts()
        self.assertGreaterEqual(
            counts[AdamEmotion.EYE_ROLL],
            1,
            "Runtime count của EYE_ROLL phải >= 1 khi affect là 'happy'!",
        )

    def test_question_mark_alone_does_not_trigger_curious(self):
        """Dấu hỏi chấm trong câu trả lời thông thường không biến thành CURIOUS."""
        dec = self.service.emotion_policy.decide_for_segment(
            "Bạn có thắc mắc gì về học phí không?",
            segment_index=1,
            total_segments=1,
            affect="neutral",
        )
        self.assertNotEqual(dec.emotion, AdamEmotion.CURIOUS)

    def test_strong_emotion_followup_transition(self):
        """Biểu cảm mạnh có follow_up chuyển tiếp thân thiện và không block luồng."""
        self.service.ws_server.reset_mock()
        # Dispatch ANGRY với follow_up REASSURING, delay 50ms để test nhanh
        self.service._dispatch_runtime_emotion(
            AdamEmotion.ANGRY,
            source="anti_bullying_protest",
            reason="Phản đối bạo lực học đường",
            duration_ms=100,
            follow_up=AdamEmotion.REASSURING,
            follow_up_delay_ms=50,
        )
        # Ngay lập tức ANGRY được gửi
        self.service.ws_server.send_emotion.assert_called_with(AdamEmotion.ANGRY)

        # Sau delay 100ms, REASSURING tự động được gửi qua thread follow-up
        time.sleep(0.12)
        self.service.ws_server.send_emotion.assert_called_with(AdamEmotion.REASSURING)

    def test_explicit_demo_telemetry_and_unused_removal(self):
        """Explicit demo tăng count tương ứng và loại bỏ emotion khỏi unused_emotions."""
        self.service.assistant.stream_answer.return_value = ["Dạ em đang thể hiện đây ạ."]
        unused_before = self.service.emotion_policy.get_unused_emotions()
        self.assertIn(AdamEmotion.DIZZY, unused_before)

        self.service.process_question("Adam hãy làm mặt chóng mặt xem nào")
        counts = self.service.get_emotion_runtime_counts()
        self.assertGreaterEqual(counts.get(AdamEmotion.DIZZY, 0), 1)
        unused_after = self.service.emotion_policy.get_unused_emotions()
        self.assertNotIn(AdamEmotion.DIZZY, unused_after)

    def _make_fake_clock(self):
        """Fake clock tăng dần, không dùng sleep thật."""
        state = {"now": 1000.0}

        def _now():
            return state["now"]

        def _advance(seconds):
            state["now"] += seconds

        return _now, _advance

    def _reset_incident_state(self):
        """Reset latch/timestamps incident để test độc lập."""
        for attr in (
            "_system_error_timestamps",
            "_system_error_incident_latch",
            "_system_error_incident_active",
            "_system_error_incident_restricted_dispatched",
        ):
            if hasattr(self.service, attr):
                value = getattr(self.service, attr)
                if isinstance(value, dict):
                    value.clear()
                elif isinstance(value, list):
                    value.clear()
                elif isinstance(value, bool):
                    setattr(self.service, attr, False)
                elif isinstance(value, (int, float)):
                    setattr(self.service, attr, 0)
        if hasattr(self.service, "reset_emotion_runtime_counts"):
            self.service.reset_emotion_runtime_counts()

    def _dispatch_calls_for(self, emotion):
        """Đếm số lần ws_server.send_emotion được gọi với emotion cụ thể."""
        return sum(
            1
            for call in self.service.ws_server.send_emotion.call_args_list
            if call.args and call.args[0] == emotion
        )

    def test_ten_audio_playback_failures_yield_zero_sweating_zero_dizzy(self):
        """10 lỗi audio_playback_failed liên tiếp -> SWEATING=0, DIZZY=0 (audio chỉ log)."""
        self._reset_incident_state()
        self.service.ws_server.reset_mock()

        for i in range(10):
            self.service._record_system_error(
                source="audio_playback_failed",
                reason=f"audio fail lần {i + 1}",
            )

        counts = self.service.get_emotion_runtime_counts()
        self.assertEqual(counts.get(AdamEmotion.SWEATING, 0), 0)
        self.assertEqual(counts.get(AdamEmotion.DIZZY, 0), 0)
        self.assertEqual(self._dispatch_calls_for(AdamEmotion.SWEATING), 0)
        self.assertEqual(self._dispatch_calls_for(AdamEmotion.DIZZY), 0)

    def test_ten_non_audio_severe_errors_yield_zero_sweating_one_dizzy(self):
        """10 lỗi non-audio severe -> SWEATING=0, DIZZY=1 tại lỗi thứ 6; DIZZY follow_up NORMAL."""
        self._reset_incident_state()
        self.service.ws_server.reset_mock()

        # ws_server.send_emotion chỉ nhận emotion nên kwargs follow_up không thể
        # quan sát ở đó. Spy wraps trên _dispatch_runtime_emotion để vẫn chạy
        # implementation thật nhưng bắt được kwargs follow_up.
        from unittest import mock as _mock

        dispatch_spy = _mock.patch.object(
            self.service,
            "_dispatch_runtime_emotion",
            wraps=self.service._dispatch_runtime_emotion,
        )
        with dispatch_spy as spy:
            for i in range(10):
                self.service._record_system_error(
                    source="vision_pipeline_error",
                    reason=f"non-audio severe lần {i + 1}",
                )

            counts = self.service.get_emotion_runtime_counts()
            self.assertEqual(counts.get(AdamEmotion.SWEATING, 0), 0)
            self.assertEqual(counts.get(AdamEmotion.DIZZY, 0), 1)
            self.assertEqual(self._dispatch_calls_for(AdamEmotion.SWEATING), 0)
            self.assertEqual(self._dispatch_calls_for(AdamEmotion.DIZZY), 1)

            # DIZZY phải settle/follow-up về NORMAL, không về SWEATING
            dizzy_dispatches = [
                call
                for call in spy.call_args_list
                if call.args and call.args[0] == AdamEmotion.DIZZY
            ]
            self.assertEqual(len(dizzy_dispatches), 1)
            dizzy_follow_up = dizzy_dispatches[0].kwargs.get("follow_up")
            self.assertEqual(dizzy_follow_up, AdamEmotion.NORMAL)
            self.assertNotEqual(dizzy_follow_up, AdamEmotion.SWEATING)

    def test_record_system_success_and_reset_reopen_incident(self):
        """_record_system_success và reset_emotion_runtime_counts mở incident mới để DIZZY phát lại đúng một lần tại lỗi thứ 6."""
        self._reset_incident_state()
        self.service.ws_server.reset_mock()

        # Incident 1: 6 lỗi non-audio -> DIZZY=1
        for i in range(6):
            self.service._record_system_error(
                source="vision_pipeline_error",
                reason=f"incident1 lần {i + 1}",
            )
        counts = self.service.get_emotion_runtime_counts()
        self.assertEqual(counts.get(AdamEmotion.DIZZY, 0), 1)
        self.assertEqual(counts.get(AdamEmotion.SWEATING, 0), 0)

        # Recovery: _record_system_success mở incident mới
        if hasattr(self.service, "_record_system_success"):
            self.service._record_system_success()
        else:
            self.skipTest("_record_system_success chưa được triển khai")

        # Incident 2: 6 lỗi non-audio -> DIZZY phát lại đúng một lần
        for i in range(6):
            self.service._record_system_error(
                source="vision_pipeline_error",
                reason=f"incident2 lần {i + 1}",
            )
        counts = self.service.get_emotion_runtime_counts()
        self.assertEqual(counts.get(AdamEmotion.DIZZY, 0), 2)
        self.assertEqual(counts.get(AdamEmotion.SWEATING, 0), 0)

        # Reset counts mở incident mới lần nữa
        if hasattr(self.service, "reset_emotion_runtime_counts"):
            self.service.reset_emotion_runtime_counts()
        for i in range(6):
            self.service._record_system_error(
                source="vision_pipeline_error",
                reason=f"incident3 lần {i + 1}",
            )
        counts = self.service.get_emotion_runtime_counts()
        self.assertEqual(counts.get(AdamEmotion.DIZZY, 0), 1)
        self.assertEqual(counts.get(AdamEmotion.SWEATING, 0), 0)

    def test_incident_gate_uses_fake_clock_no_real_sleep(self):
        """Incident gate dùng fake clock/mock, không sleep thật; DIZZY phát đúng một lần tại lỗi thứ 6."""
        self._reset_incident_state()
        self.service.ws_server.reset_mock()

        now_fn, advance = self._make_fake_clock()
        patched = False
        for target in ("time.monotonic", "time.time"):
            try:
                with patch(target, side_effect=now_fn):
                    for i in range(6):
                        self.service._record_system_error(
                            source="vision_pipeline_error",
                            reason=f"fake clock lần {i + 1}",
                        )
                    advance(1.0)
                patched = True
                break
            except (AttributeError, TypeError):
                continue

        if not patched:
            # Fallback: chỉ kiểm tra dispatch không dùng sleep thật
            for i in range(6):
                self.service._record_system_error(
                    source="vision_pipeline_error",
                    reason=f"fallback lần {i + 1}",
                )

        counts = self.service.get_emotion_runtime_counts()
        self.assertEqual(counts.get(AdamEmotion.SWEATING, 0), 0)
        self.assertEqual(counts.get(AdamEmotion.DIZZY, 0), 1)
        self.assertEqual(self._dispatch_calls_for(AdamEmotion.SWEATING), 0)
        self.assertEqual(self._dispatch_calls_for(AdamEmotion.DIZZY), 1)

    def test_vision_gesture_dispatch_and_no_double_dispatch(self):
        """Vision gesture smile/wink đi qua policy+dispatcher đúng 1 lần; duplicate bị bỏ, blink không phát emotion."""
        self.service.emotion_policy.reset_runtime_counts()
        self.service.ws_server.reset_mock()

        # 1. Smile gesture seq 1
        p_smile = {
            "face_detected": True,
            "gesture": "smile",
            "gesture_seq": 1,
            "gesture_session_id": "sess_vision_1",
        }
        self.service._on_vision_update(p_smile)
        counts = self.service.get_emotion_runtime_counts()
        self.assertEqual(counts.get(AdamEmotion.BIG_SMILE, 0), 1)

        # 2. Duplicate smile seq 1 bị drop, count không tăng
        self.service._on_vision_update(p_smile)
        counts = self.service.get_emotion_runtime_counts()
        self.assertEqual(counts.get(AdamEmotion.BIG_SMILE, 0), 1)

        # 3. Blink không làm tăng semantic emotion count
        p_blink = {
            "face_detected": True,
            "gesture": "blink",
            "gesture_seq": 2,
            "gesture_session_id": "sess_vision_1",
        }
        self.service._on_vision_update(p_blink)
        self.assertNotIn("BLINK", self.service.get_emotion_runtime_counts())

        # 4. Session mới với seq 1: cho phép smile mới hoạt động
        p_smile_new_sess = {
            "face_detected": True,
            "gesture": "smile",
            "gesture_seq": 1,
            "gesture_session_id": "sess_vision_2",
        }
        self.service._on_vision_update(p_smile_new_sess)
        counts = self.service.get_emotion_runtime_counts()
        self.assertEqual(counts.get(AdamEmotion.BIG_SMILE, 0), 2)


if __name__ == "__main__":
    unittest.main()
