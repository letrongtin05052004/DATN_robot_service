# -*- coding: utf-8 -*-
"""
Unit tests for Emotion Fusion & Choreography.
Kiểm tra:
- Độc lập 7 kênh tín hiệu (bật/tắt/thiếu kênh) -> Scorer luôn trả về kết quả hợp lệ với fallback an toàn.
- Semantic compatibility & Conflict resolution (negative user statement vs positive answer, gesture vs answer).
- Starvation bonus (candidate điểm > 0 không bị starvation, restricted emotions tuyệt đối không nhận starvation bonus).
- Choreography builder (lead -> primary -> settle, intensity và duration_ms bounded).
- Telemetry snapshot (ranked_candidates, unused_emotions, recent_history, active_intent).
"""

import time
import unittest
from unittest.mock import MagicMock, patch
import robot_backend
from src.emotion_policy import (
    EmotionCatalog,
    EmotionController,
    SignalBundle,
    ChoreographyStep,
    EmotionChoreography,
    score_context_channel,
    score_intent_channel,
    score_utterance_channel,
    score_observed_affect_channel,
    score_answer_channel,
    score_gesture_channel,
    score_safety_and_system_channel,
    build_choreography,
)


class TestEmotionFusionAndChoreography(unittest.TestCase):
    def setUp(self):
        self.controller = EmotionController()

    def test_missing_channels_fallback_safely(self):
        """Bật/tắt/thiếu từng kênh tín hiệu độc lập trong 7 kênh -> Scorer vẫn trả về kết quả hợp lệ."""
        # 1. Bundle hoàn toàn rỗng
        empty_bundle = SignalBundle()
        decision = self.controller.decide(empty_bundle)
        self.assertIsNotNone(decision.emotion)
        self.assertIn(decision.emotion, ["NORMAL", "DEFAULT", "WELCOMING", "ATTENTIVE"])

        # 2. Chỉ có observed_affect
        bundle_affect = SignalBundle(observed_affect="happy")
        decision_affect = self.controller.decide(bundle_affect)
        self.assertIn(decision_affect.emotion, ["HAPPY", "BIG_SMILE", "WELCOMING", "ATTENTIVE"])

        # 3. Chỉ có gesture
        bundle_gesture = SignalBundle(gesture="nod")
        decision_gesture = self.controller.decide(bundle_gesture)
        self.assertIn(decision_gesture.emotion, ["ATTENTIVE", "ENCOURAGING", "HAPPY", "NORMAL"])

        # 4. Chỉ có safety/system error
        bundle_safety = SignalBundle(safety_context="camera_offline")
        decision_safety = self.controller.decide(bundle_safety)
        self.assertIn(decision_safety.emotion, ["SWEATING", "SPEECHLESS", "THINKING", "ATTENTIVE", "NORMAL", "EXPLAINING"])

    def test_channel_scorers_pure_functions(self):
        """Kiểm tra từng hàm scorer độc lập không crash và trả về dict điểm hợp lệ."""
        c1, _ = score_context_channel(SignalBundle(activity_context="speaking"))
        self.assertIsInstance(c1, dict)
        self.assertIn("EXPLAINING", c1)

        c2, _ = score_intent_channel(SignalBundle(intent="praise_robot"))
        self.assertIsInstance(c2, dict)
        self.assertIn("HAPPY", c2)

        c3, _ = score_utterance_channel(SignalBundle(user_text="chào em robot adam"))
        self.assertIsInstance(c3, dict)
        self.assertIn("WELCOMING", c3)

        c4, _ = score_observed_affect_channel(SignalBundle(observed_affect="sad"))
        self.assertIsInstance(c4, dict)
        self.assertIn("EMPATHETIC", c4)

        c5, _ = score_answer_channel(SignalBundle(answer_text="Chúc mừng bạn đã đạt kết quả xuất sắc!"))
        self.assertIsInstance(c5, dict)
        self.assertIn("CELEBRATING", c5)

        c6, _ = score_gesture_channel(SignalBundle(gesture="smile"))
        self.assertIsInstance(c6, dict)
        self.assertIn("BIG_SMILE", c6)

        c7, _ = score_safety_and_system_channel(SignalBundle(safety_context="temperature_high"))
        self.assertIsInstance(c7, dict)
        # SWEATING is demo-only and must never be produced by the automatic
        # safety scorer; the fallback must be a valid non-restricted emotion.
        self.assertNotIn("SWEATING", c7)
        self.assertTrue(
            any(emotion in c7 for emotion in ("THINKING", "ATTENTIVE", "NORMAL")),
            f"temperature_high fallback must contain THINKING/ATTENTIVE/NORMAL, got {c7}",
        )
        # Ensure no restricted emotion leaks through the automatic safety scorer.
        catalog = EmotionCatalog()
        for restricted_id in catalog.RESTRICTED_IDS:
            self.assertNotIn(
                restricted_id,
                c7,
                f"safety scorer leaked restricted emotion {restricted_id} for temperature_high",
            )

    def test_conflict_resolution_and_negative_user_statement(self):
        """Conflict resolution: người dùng nói buồn/đau ốm thì robot đồng cảm xoa dịu, không tiêu cực theo."""
        bundle = SignalBundle(
            user_text="tôi vừa bị trượt môn và cảm thấy rất buồn chán",
            answer_text="Đừng nản lòng nhé, mình cùng cố gắng lại vào kỳ sau nha!",
            observed_affect="sad",
            gesture="look_down",
        )
        decision = self.controller.decide(bundle)
        self.assertIn(decision.emotion, ["EMPATHETIC", "REASSURING", "ENCOURAGING"])
        self.assertNotIn(decision.emotion, ["CRYING", "SAD", "ANGRY", "DIZZY"])

    def test_starvation_bonus_and_restricted_exclusion(self):
        """Candidate có điểm dương nhận starvation bonus; Restricted emotions tuyệt đối không nhận starvation bonus."""
        ctrl = EmotionController()
        # Đưa ANGRY và CRYING vào unused bằng cách chưa từng dùng
        unused = ctrl.get_unused_emotions()
        self.assertIn("ANGRY", unused)
        self.assertIn("CRYING", unused)

        # Tạo tình huống trung tính thông thường
        bundle = SignalBundle(answer_text="Hôm nay thời tiết rất đẹp tại trường Đại học Công nghiệp")
        decision = ctrl.decide(bundle)
        # 6 restricted tuyệt đối không được chọn dù chưa từng dùng
        self.assertNotIn(
            decision.emotion,
            ["ANGRY", "CRYING", "SUPER_ANGRY", "DIZZY", "EYE_ROLL", "SWEATING"],
        )

        # Kiểm tra candidate hợp lệ
        telemetry = ctrl.get_telemetry_snapshot()
        ranked = telemetry.get("ranked_candidates", [])
        self.assertTrue(len(ranked) > 0)
        for cand in ranked:
            self.assertNotIn(
                cand["emotion"],
                ["ANGRY", "CRYING", "SUPER_ANGRY", "DIZZY", "EYE_ROLL", "SWEATING"],
            )

        # Kiểm tra tập RESTRICTED_IDS chính xác gồm 6 emotion
        self.assertEqual(
            EmotionCatalog.RESTRICTED_IDS,
            frozenset(["CRYING", "ANGRY", "SUPER_ANGRY", "EYE_ROLL", "DIZZY", "SWEATING"]),
        )

        # Tình huống đùa vui với affect tích cực: guarded trigger chuyên biệt cho phép EYE_ROLL
        # (restricted không đồng nghĩa vô hiệu hóa explicit/guarded trigger), giống contract test_emotion_policy.
        ctrl.reset_runtime_counts()
        tease_bundle = SignalBundle(
            intent="playful_tease",
            observed_affect="happy",
            user_text="Haha lại trêu adam tí thôi",
            answer_text="Lại trêu em rồi nha!",
        )
        tease_dec = ctrl.decide(tease_bundle)
        self.assertEqual(tease_dec.emotion, "EYE_ROLL")

        # Ranking autonomous sau playful_tease vẫn phải loại toàn bộ restricted
        tease_telemetry = ctrl.get_telemetry_snapshot()
        tease_ranked = tease_telemetry.get("ranked_candidates", [])
        for cand in tease_ranked:
            self.assertNotIn(cand["emotion"], EmotionCatalog.RESTRICTED_IDS)

    def test_choreography_builder_bounds(self):
        """Choreography builder tạo chuỗi 3 bước bounded."""
        choreo = build_choreography("HAPPY", reason="Test joy", duration_ms=4000, intensity=1.5)
        choreo_dict = choreo.to_dict()

        self.assertIn("primary", choreo_dict)
        self.assertEqual(choreo_dict["primary"]["emotion"], "HAPPY")
        # Intensity bị clamp về [0.2, 1.0]
        self.assertLessEqual(choreo_dict["primary"]["intensity"], 1.0)
        self.assertGreaterEqual(choreo_dict["primary"]["intensity"], 0.2)
        # Duration bị clamp về [200, 3000]
        self.assertLessEqual(choreo_dict["primary"]["duration_ms"], 3000)
        self.assertGreaterEqual(choreo_dict["primary"]["duration_ms"], 200)

        # Lead step hợp lý
        if choreo_dict.get("lead"):
            self.assertIn("emotion", choreo_dict["lead"])
            self.assertLessEqual(choreo_dict["lead"]["duration_ms"], 450)

        # Settle step hợp lý
        if choreo_dict.get("settle"):
            self.assertIn("emotion", choreo_dict["settle"])
            self.assertIn(choreo_dict["settle"]["emotion"], ["NORMAL", "WELCOMING", "ATTENTIVE", "HAPPY"])

    def test_telemetry_snapshot(self):
        """Telemetry snapshot chứa đầy đủ trường cần thiết."""
        self.controller.new_turn("turn_telemetry_99")
        bundle = SignalBundle(
            intent="ask_major",
            answer_text="Khoa Cơ khí có các ngành Cơ điện tử, Kỹ thuật Máy và Tự động hóa.",
            activity_context="speaking",
            turn_id="turn_telemetry_99",
        )
        decision = self.controller.decide(bundle)
        snapshot = self.controller.get_telemetry_snapshot()

        self.assertEqual(snapshot.get("turn_id"), "turn_telemetry_99")
        self.assertIn("ranked_candidates", snapshot)
        self.assertIsInstance(snapshot["ranked_candidates"], list)
        self.assertIn("unused_emotions", snapshot)
        self.assertIsInstance(snapshot["unused_emotions"], list)
        self.assertIn("recent_history", snapshot)
        self.assertIsInstance(snapshot["recent_history"], list)
        self.assertEqual(snapshot.get("active_intent"), "ask_major")

    def test_decision_correlation_metadata(self):
        """Kiểm tra decision_id được sinh ra và gán đồng bộ vào cue và choreography."""
        decision = self.controller.decide(SignalBundle(intent="greeting"))
        self.assertTrue(bool(decision.decision_id))
        self.assertEqual(decision.choreography.decision_id, decision.decision_id)
        cue = decision.to_cue()
        self.assertEqual(cue.get("decision_id"), decision.decision_id)
        self.assertTrue(cue.get("has_choreography"))
        choreo_dict = decision.to_choreography_dict()
        self.assertEqual(choreo_dict.get("decision_id"), decision.decision_id)


class TestChoreographyDispatchAndScheduler(unittest.TestCase):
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
        robot_backend._CURRENT_INTERRUPT.clear()
        robot_backend._RUNNING = True

    def tearDown(self):
        self.service._cancel_pending_followup()
        robot_backend._CURRENT_INTERRUPT.clear()
        robot_backend._RUNNING = True
        for p in self.patchers:
            p.stop()

    def test_choreography_dispatch_does_not_create_sleeping_thread_or_followup_timer(self):
        """Khi decision có choreography, sequence đã có settle, không tạo thread ngủ hay timer follow-up."""
        choreo = build_choreography("HAPPY", reason="test_choreo", duration_ms=1000)
        self.service.ws_server.reset_mock()

        self.service._dispatch_runtime_emotion(
            "HAPPY",
            source="test_source",
            reason="test_reason",
            choreography=choreo,
            follow_up="NORMAL",
        )

        # 1. Không có follow-up timer được tạo
        self.assertIsNone(self.service._pending_followup_timer)

        # 2. send_emotion và send_emotion_cue được gắn cờ has_choreography=True và decision_id
        self.service.ws_server.send_emotion.assert_called_once()
        call_kwargs_emo = self.service.ws_server.send_emotion.call_args[1]
        self.assertTrue(call_kwargs_emo.get("has_choreography"))
        self.assertTrue(bool(call_kwargs_emo.get("decision_id")))

        self.service.ws_server.send_emotion_cue.assert_called_once()
        call_kwargs_cue = self.service.ws_server.send_emotion_cue.call_args[1]
        self.assertTrue(call_kwargs_cue.get("has_choreography"))
        self.assertEqual(call_kwargs_cue.get("decision_id"), call_kwargs_emo.get("decision_id"))

        # 3. send_emotion_choreography được gọi với payload chứa đúng decision_id
        self.service.ws_server.send_emotion_choreography.assert_called_once()
        choreo_payload = self.service.ws_server.send_emotion_choreography.call_args[0][0]
        self.assertEqual(choreo_payload.get("decision_id"), call_kwargs_emo.get("decision_id"))

    def test_legacy_dispatch_without_choreography_uses_cancellable_timer_and_cancels_on_new_turn(self):
        """Khi dispatch legacy (không có choreography) có follow_up, dùng cancellable timer; turn mới hủy callback cũ."""
        self.service.ws_server.reset_mock()

        # Dispatch legacy không có choreography
        self.service._dispatch_runtime_emotion(
            "SURPRISED",
            source="legacy_test",
            reason="legacy_reason",
            choreography=None,
            follow_up="NORMAL",
            follow_up_delay_ms=200,
        )

        # Timer được lập lịch
        self.assertIsNotNone(self.service._pending_followup_timer)
        self.assertTrue(self.service._pending_followup_timer.is_alive())

        # Gửi turn mới hoặc hủy follow-up
        self.service._cancel_pending_followup()
        self.assertIsNone(self.service._pending_followup_timer)

        # Chờ quá 250ms đảm bảo timer không chạy và không phát thêm follow-up
        time.sleep(0.25)
        # Chỉ có 1 lần gọi send_emotion ban đầu (cho SURPRISED), không có lần 2 cho NORMAL
        self.assertEqual(self.service.ws_server.send_emotion.call_count, 1)


if __name__ == "__main__":
    unittest.main()
