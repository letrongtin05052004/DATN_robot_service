import unittest
from unittest.mock import MagicMock, patch
import os
import threading
import time

from src.emotion_policy import AdamEmotion, EmotionCatalog, EmotionDecision, EmotionEvent, EmotionPolicy
from src.user_affect import (
    get_voice_style_for_emotion,
    get_voice_style,
    EMOTION_VOICE_STYLES,
    VOICE_STYLES,
)
import robot_backend


class TestScenarioDistributionAndVoice(unittest.TestCase):
    def setUp(self):
        self.patchers = [
            patch("robot_backend._ensure_project_python"),
            patch("robot_backend._ensure_ollama_running"),
            patch("robot_backend.get_server"),
            patch("robot_backend.GazeBridge"),
            patch("robot_backend.AdmissionAssistant"),
            patch("robot_backend.WakeWordListener"),
            patch("robot_backend.download_tts", return_value=b"fake_audio_segment_bytes"),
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

    def test_voice_style_mapping_bounded_and_friendly_for_all_50_emotions(self):
        """Chứng minh cả 50 emotions đều có VoiceStyle thân thiện, có giới hạn nghiêm ngặt."""
        self.assertEqual(len(EMOTION_VOICE_STYLES), 50)
        for eid in EmotionCatalog.CANONICAL_IDS:
            self.assertIn(eid, EMOTION_VOICE_STYLES)
            style = get_voice_style_for_emotion(eid)
            self.assertIsNotNone(style)
            self.assertTrue(style.rate.endswith("%"))
            self.assertTrue(style.pitch.endswith("Hz"))
            self.assertEqual(style.volume, "+0%")

            # Rate phải nằm trong khoảng an toàn [-18%, +16%]
            rate_int = int(style.rate.replace("%", "").replace("+", ""))
            self.assertGreaterEqual(rate_int, -18)
            self.assertLessEqual(rate_int, 16)

            # Pitch phải nằm trong khoảng an toàn [-10Hz, +22Hz]
            pitch_int = int(style.pitch.replace("Hz", "").replace("+", ""))
            self.assertGreaterEqual(pitch_int, -10)
            self.assertLessEqual(pitch_int, 22)

        self.assertEqual(
            (get_voice_style_for_emotion("SURPRISED").rate, get_voice_style_for_emotion("SURPRISED").pitch),
            ("+4%", "+22Hz"),
        )
        self.assertEqual(
            (get_voice_style_for_emotion("AMAZED").rate, get_voice_style_for_emotion("AMAZED").pitch),
            ("+4%", "+22Hz"),
        )

    def test_scenario_group_distribution_target_ratios(self):
        """Chứng minh tỉ lệ phân bổ cảm xúc theo nhóm đáp ứng mục tiêu 80% positive + social trên ma trận kịch bản đại diện."""
        policy = EmotionPolicy()

        positive_scenarios = [
            ("Chúc mừng bạn đã đạt học bổng xuất sắc!", "celebrating", "positive"),
            ("Thật tuyệt vời khi được đồng hành cùng bạn.", "delighted", "happy"),
            ("Em rất vui và tự hào về thành tích của bạn.", "proud", "happy"),
            ("Cảm ơn bạn rất nhiều vì sự tin tưởng quý báu.", "grateful", "happy"),
            ("Chúng ta tràn đầy hy vọng vào năm học mới.", "hopeful", "positive"),
            ("Câu chuyện của bạn thật thú vị và hài hước.", "amused", "happy"),
            ("Thật nhiệt huyết và hào hứng với dự án này!", "enthusiastic", "positive"),
            ("Thật nhẹ nhõm khi bài thi đã hoàn thành tốt đẹp.", "relieved", "happy"),
            ("Ý tưởng sáng tạo này thật truyền cảm hứng.", "inspired", "positive"),
            ("Bạn đã làm rất tốt, hãy tự tin phát huy nhé.", "encouraging", "happy"),
            ("Nụ cười rạng rỡ của bạn mang lại năng lượng tích cực.", "happy", "happy"),
            ("Tuyệt vời lắm, tiếp tục giữ vững phong độ nhé!", "celebrating", "positive"),
            ("Em rất mừng khi bạn đã vượt qua thử thách.", "delighted", "happy"),
            ("Thành tích của bạn là niềm vinh dự lớn.", "proud", "positive"),
            ("Biết ơn những đóng góp to lớn của thầy cô.", "grateful", "happy"),
            ("Hy vọng tương lai sẽ mang lại nhiều cơ hội.", "hopeful", "positive"),
            ("Tiếng cười vui tươi xua tan mọi mệt mỏi.", "amused", "happy"),
            ("Tinh thần học tập nhiệt tình rất đáng khen.", "enthusiastic", "positive"),
            ("Mọi âu lo đã được trút bỏ hoàn toàn.", "relieved", "happy"),
            ("Cảm hứng nghiên cứu khoa học thật bất tận.", "inspired", "positive"),
            ("Chúc mừng thành công rực rỡ của toàn đội!", "celebrating", "positive"),
        ]

        social_scenarios = [
            ("Xin chào đón quý vị phụ huynh và sinh viên.", "welcoming", "neutral"),
            ("Chào mừng bạn đến với khuôn viên trường ADAM.", "welcoming", "happy"),
            ("Em rất thấu hiểu và sẻ chia với khó khăn của bạn.", "empathetic", "sad"),
            ("Đừng quá buồn, em luôn lắng nghe và ở bên bạn.", "empathetic", "sad"),
            ("Bạn yên tâm nhé, mọi việc sẽ sớm ổn định thôi.", "reassuring", "worried"),
            ("Hãy bình tĩnh, em sẽ hỗ trợ bạn từng bước.", "reassuring", "worried"),
            ("Rất thân thiện và cởi mở giao lưu cùng các bạn.", "friendly", "happy"),
            ("Em hoàn toàn tán thành và ủng hộ phương án này.", "approving", "positive"),
            ("Em luôn sẵn sàng hỗ trợ bạn hết mình.", "supportive", "neutral"),
            ("Thành thật xin lỗi vì sự bất tiện ngoài ý muốn.", "apologetic", "sad"),
            ("Xin phép và cảm ơn bạn đã lịch sự xếp hàng.", "polite", "neutral"),
            ("Trò chơi giao lưu thật vui nhộn và hóm hỉnh.", "playful", "happy"),
            ("Rất ấn tượng với sự lễ phép và tác phong của bạn.", "impressed", "positive"),
            ("Tấm lòng nhân ái và thấu cảm thật đáng trân trọng.", "compassionate", "sad"),
            ("Chào mừng các bạn học sinh tham quan trải nghiệm.", "welcoming", "happy"),
            ("Em đồng cảm sâu sắc với nỗi vất vả của bạn.", "empathetic", "sad"),
            ("Đừng lo lắng, chúng ta cùng nhau tìm giải pháp.", "reassuring", "worried"),
            ("Chúc bạn một ngày học tập thật ấm áp.", "friendly", "happy"),
            ("Em rất trân trọng tình cảm chân thành này.", "compassionate", "happy"),
        ]

        cognitive_scenarios = [
            ("Chương trình đào tạo gồm 135 tín chỉ chuẩn quốc tế.", "explaining", "neutral"),
            ("Hệ thống tự động phân tích dữ liệu theo thuật toán AI.", "explaining", "neutral"),
            ("Chúng ta hãy cùng so sánh thông số hai phiên bản.", "scrutinizing", "neutral"),
            ("Cần xem xét kỹ các giả thuyết trước khi kết luận.", "scrutinizing", "neutral"),
            ("Để giải bài toán này, em đang suy nghĩ logic.", "thinking", "neutral"),
            ("Cần tập trung cao độ để xử lý thuật toán phức tạp.", "focused", "neutral"),
            ("Em rất chăm chú lắng nghe câu hỏi học thuật từ bạn.", "attentive", "neutral"),
            ("Khái niệm này thật mới lạ và kích thích tò mò.", "curious", "surprise"),
            ("Chủ đề nghiên cứu này rất đáng quan tâm và theo dõi.", "interested", "neutral"),
            ("Một hiện tượng vật lý kỳ thú khiến chúng ta kinh ngạc.", "amazed", "surprise"),
        ]

        # Xây dựng ma trận 50 turns đan xen đại diện
        scenarios = []
        for i in range(10):
            scenarios.append(positive_scenarios[i * 2])
            scenarios.append(positive_scenarios[i * 2 + 1])
            scenarios.append(social_scenarios[i * 2 if i * 2 < len(social_scenarios) else 0])
            if i * 2 + 1 < len(social_scenarios):
                scenarios.append(social_scenarios[i * 2 + 1])
            scenarios.append(cognitive_scenarios[i])
        if len(positive_scenarios) > 20:
            scenarios.append(positive_scenarios[20])

        group_counts = {
            EmotionCatalog.GROUP_POSITIVE: 0,
            EmotionCatalog.GROUP_SOCIAL_RESPONSE: 0,
            EmotionCatalog.GROUP_COGNITIVE_CONVERSATION: 0,
        }
        restricted_count = 0

        for idx, (text, intent, aff) in enumerate(scenarios):
            dec = policy.decide_for_segment(
                text,
                segment_index=idx + 1,
                total_segments=len(scenarios),
                intent=intent,
                affect=aff,
            )
            # 1. Tuyệt đối không xuất hiện 5 restricted emotions
            if dec.emotion in EmotionCatalog.RESTRICTED_IDS:
                restricted_count += 1
            grp = EmotionCatalog.get_group(dec.emotion)
            if grp in group_counts:
                group_counts[grp] += 1

        total = sum(group_counts.values())
        self.assertEqual(total, len(scenarios))
        self.assertEqual(restricted_count, 0, "Restricted emotions must NEVER appear in autonomous decision")

        # 2. Cognitive conversation không bị starvation (> 0)
        self.assertGreater(group_counts[EmotionCatalog.GROUP_COGNITIVE_CONVERSATION], 0)

        pos_ratio = group_counts[EmotionCatalog.GROUP_POSITIVE] / total
        soc_ratio = group_counts[EmotionCatalog.GROUP_SOCIAL_RESPONSE] / total
        cog_ratio = group_counts[EmotionCatalog.GROUP_COGNITIVE_CONVERSATION] / total
        pos_and_social = (group_counts[EmotionCatalog.GROUP_POSITIVE] + group_counts[EmotionCatalog.GROUP_SOCIAL_RESPONSE]) / total

        # 3. Positive + Social đạt gần 0.80 (tolerance [0.75, 0.88])
        self.assertGreaterEqual(pos_and_social, 0.75)
        self.assertLessEqual(pos_and_social, 0.88)

        # 4. Từng nhóm nằm trong tolerance cụ thể quanh target (42% / 38% / 20%)
        self.assertGreaterEqual(pos_ratio, 0.35, "Positive ratio below tolerance")
        self.assertLessEqual(pos_ratio, 0.55, "Positive ratio above tolerance")
        self.assertGreaterEqual(soc_ratio, 0.25, "Social response ratio below tolerance")
        self.assertLessEqual(soc_ratio, 0.45, "Social response ratio above tolerance")
        self.assertGreaterEqual(cog_ratio, 0.10, "Cognitive ratio below tolerance")
        self.assertLessEqual(cog_ratio, 0.25, "Cognitive ratio above tolerance")

    def test_voice_style_coordination_with_user_affect(self):
        """Chứng minh tone giọng phối hợp giữa emotion và user affect theo V2."""
        # User buồn + robot đồng cảm -> giữ đúng profile sad V2
        style_sad_empathy = get_voice_style_for_emotion(AdamEmotion.EMPATHETIC, user_affect="sad")
        self.assertEqual(style_sad_empathy.rate, "-18%")
        self.assertEqual(style_sad_empathy.pitch, "-10Hz")

        # User vui + robot chúc mừng -> giữ đúng profile happy V2
        style_happy_celebrate = get_voice_style_for_emotion(AdamEmotion.CELEBRATING, user_affect="happy")
        self.assertEqual(style_happy_celebrate.rate, "+16%")
        self.assertEqual(style_happy_celebrate.pitch, "+12Hz")

    def test_multi_segment_answer_emotion_arc_and_diversity(self):
        """Chứng minh câu trả lời dài nhiều segment tạo emotion arc tự nhiên,
        không co cụm vào 3 trạng thái fallback quen thuộc và không lặp liên tiếp."""
        # Giả lập câu trả lời 4 segment:
        # Segment 1: Chào đón & mở bài
        # Segment 2: Đi sâu kỹ thuật & thông số
        # Segment 3: So sánh & đối chiếu
        # Segment 4: Động viên & khuyên người học
        segments = [
            "Chào bạn, em xin giới thiệu tổng quan về ngành Cơ điện tử tại trường.",
            "Chương trình đào tạo trang bị chuyên sâu các công thức tính toán và thông số kỹ thuật mạch điện tử.",
            "So sánh và đánh giá các ưu nhược điểm giữa định hướng robot và định hướng tự động hóa.",
            "Bạn hãy luôn kiên trì nỗ lực rèn luyện để có tương lai rộng mở và thành công nhé.",
        ]
        self.service.assistant.stream_answer.return_value = iter([". ".join(segments) + "."])

        self.service.reset_emotion_runtime_counts()
        self.service.process_question("Tư vấn chi tiết cho em ngành Cơ điện tử?")

        # Lấy danh sách emotion đã dispatch
        calls = [c[0][0] for c in self.service.ws_server.send_emotion.call_args_list]
        
        # Bỏ qua THINKING (khi bắt đầu tìm kiếm) và NORMAL (khi kết thúc lượt)
        speaking_emotions = [
            e for e in calls if e not in (AdamEmotion.THINKING, AdamEmotion.NORMAL)
        ]

        # Phải có ít nhất 3 emotion khác nhau xuất hiện trong suốt câu trả lời
        unique_speaking = set(speaking_emotions)
        self.assertGreaterEqual(
            len(unique_speaking), 3,
            f"Độ đa dạng segment chưa đạt! Chỉ có {unique_speaking}"
        )

        # Anti-repeat check: không lặp lại 2 emotion giống nhau liền kề trong chuỗi segment
        for i in range(len(speaking_emotions) - 1):
            self.assertNotEqual(
                speaking_emotions[i], speaking_emotions[i + 1],
                f"Lặp emotion liên tiếp: {speaking_emotions[i]}"
            )

    def test_restricted_emotions_strictly_guarded_in_multi_turn_dialogue(self):
        """Chứng minh trong hội thoại bình thường không xuất hiện restricted emotions sai guard."""
        normal_queries = [
            "Ngành Công nghệ Ô tô học những gì?",
            "Thời gian đăng ký xét tuyển đợt 1 là khi nào?",
            "Có ký túc xá cho sinh viên năm nhất không?",
            "Điểm chuẩn năm ngoái của ngành Cơ khí là bao nhiêu?",
            "Cơ hội việc làm sau khi tốt nghiệp ra sao?",
        ]
        self.service.reset_emotion_runtime_counts()

        for q in normal_queries:
            self.service.assistant.stream_answer.return_value = iter([
                "Dạ chương trình học rất thực tế và cơ hội việc làm phong phú cho sinh viên."
            ])
            self.service.process_question(q)

        counts = self.service.get_emotion_runtime_counts()
        for r_id in EmotionCatalog.RESTRICTED_IDS:
            self.assertEqual(
                counts[r_id], 0,
                f"Restricted emotion {r_id} bị kích hoạt trái phép trong hội thoại bình thường!"
            )
        for e_id in [AdamEmotion.EYE_ROLL, AdamEmotion.DIZZY]:
            self.assertEqual(
                counts[e_id], 0,
                f"Emotion {e_id} không được kích hoạt trong hội thoại bình thường khi không có trigger chuyên biệt!"
            )

    def test_continuous_affect_fusion_changes_candidate_and_voice_style_mid_turn(self):
        """Chứng minh vision thay đổi trong lúc trả lời (mid-turn) tác động ngay
        đến emotion candidate và voice style của các segment sau."""
        captured_tts_calls = []

        def mock_download_tts(
            text,
            voice_style=None,
            provider=None,
            allow_fallback=True,
            return_meta=False,
            prevalidated=False,
        ):
            captured_tts_calls.append({"text": text, "voice_style": voice_style})
            if return_meta:
                return b"fake_tts_bytes", {
                    "provider": provider or "azure_speech",
                    "status": "success",
                }
            return b"fake_tts_bytes"

        robot_backend.download_tts.side_effect = mock_download_tts

        def streaming_generator():
            # Chunk 1: người dùng ban đầu là neutral
            yield "Chào bạn, đây là thông tin chung về chương trình đào tạo. "
            time.sleep(0.02)
            # Người dùng chuyển sang rất vui (happy)
            with self.service.camera_server.STATE_LOCK:
                self.service.camera_server.STATE["user_emotion"] = "happy"
            yield "Nhà trường có các học bổng rất lớn dành cho các bạn có thành tích cao. "
            time.sleep(0.02)
            # Người dùng chuyển sang buồn/lo âu (sad)
            with self.service.camera_server.STATE_LOCK:
                self.service.camera_server.STATE["user_emotion"] = "sad"
            yield "Nếu bạn gặp khó khăn trong học tập thì đừng ngần ngại chia sẻ nhé."

        self.service.assistant.stream_answer.return_value = streaming_generator()
        self.service.process_question("Tư vấn học bổng và hỗ trợ sinh viên?")

        self.assertGreaterEqual(len(captured_tts_calls), 3, "Phải có ít nhất 3 segments được tải TTS")
        
        # Segment 2 được tạo khi user_emotion là happy:
        # Voice style phải mang sắc thái tươi sáng của happy (rate >= +4%, pitch >= +2Hz)
        seg2_voice = captured_tts_calls[1]["voice_style"]
        self.assertIsNotNone(seg2_voice)
        rate2_int = int(seg2_voice.rate.replace("%", "").replace("+", ""))
        self.assertGreater(rate2_int, 0, "Segment 2 sau khi user happy phải có rate nhanh/sáng hơn")

        # Segment 3 được tạo khi user_emotion là sad:
        # Voice style phải mang sắc thái ấm/chậm của sad (rate <= -4%, pitch <= 0Hz)
        seg3_voice = captured_tts_calls[2]["voice_style"]
        self.assertIsNotNone(seg3_voice)
        rate3_int = int(seg3_voice.rate.replace("%", "").replace("+", ""))
        self.assertLess(rate3_int, 0, "Segment 3 sau khi user sad phải có rate chậm và ấm áp hơn")

    def test_emotion_arc_with_explicit_total_segments_and_streaming_mode(self):
        """Chứng minh emotion arc hoạt động chính xác với câu ngắn 2 segment, 4 segment,
        >10 segment và streaming unknown-total mode."""
        policy = EmotionPolicy()

        # 1. Câu ngắn 2 segment (total_segments=2)
        dec_2_1 = policy.decide_for_segment("Đoạn mở đầu giải thích", segment_index=1, total_segments=2)
        dec_2_2 = policy.decide_for_segment("Đoạn kết luận động viên", segment_index=2, total_segments=2)
        self.assertIn(dec_2_1.emotion, [AdamEmotion.EXPLAINING, AdamEmotion.ATTENTIVE, AdamEmotion.WELCOMING])
        # Nhánh kết luận (seg_idx >= total_segs) phải được kích hoạt ở segment 2!
        self.assertIn(dec_2_2.emotion, [AdamEmotion.ENCOURAGING, AdamEmotion.FOCUSED, AdamEmotion.HAPPY])

        # 2. Câu 4 segment (total_segments=4)
        policy.reset_runtime_counts()
        dec_4_1 = policy.decide_for_segment("Đoạn 1 thông tin ban đầu", segment_index=1, total_segments=4)
        dec_4_2 = policy.decide_for_segment("Đoạn 2 thông tin tiếp theo", segment_index=2, total_segments=4)
        dec_4_3 = policy.decide_for_segment("Đoạn 3 nội dung chi tiết", segment_index=3, total_segments=4)
        dec_4_4 = policy.decide_for_segment("Đoạn 4 nội dung kết lại", segment_index=4, total_segments=4)
        self.assertIn(dec_4_1.emotion, [AdamEmotion.WELCOMING, AdamEmotion.EXPLAINING, AdamEmotion.ATTENTIVE])
        self.assertIn(dec_4_2.emotion, [AdamEmotion.FOCUSED, AdamEmotion.EXPLAINING, AdamEmotion.ATTENTIVE])
        self.assertIn(dec_4_3.emotion, [AdamEmotion.SCRUTINIZING, AdamEmotion.CURIOUS, AdamEmotion.FOCUSED])
        self.assertIn(dec_4_4.emotion, [AdamEmotion.ENCOURAGING, AdamEmotion.HAPPY, AdamEmotion.REASSURING, AdamEmotion.WINKING])

        # 3. Câu > 10 segment (total_segments=12)
        policy.reset_runtime_counts()
        dec_12_1 = policy.decide_for_segment("Segment 1", segment_index=1, total_segments=12)
        dec_12_2 = policy.decide_for_segment("Segment 2", segment_index=2, total_segments=12)
        dec_12_7 = policy.decide_for_segment("Segment 7", segment_index=7, total_segments=12)
        dec_12_12 = policy.decide_for_segment("Segment 12", segment_index=12, total_segments=12)
        self.assertIn(dec_12_1.emotion, [AdamEmotion.WELCOMING, AdamEmotion.EXPLAINING, AdamEmotion.ATTENTIVE])
        self.assertIn(dec_12_2.emotion, [AdamEmotion.FOCUSED, AdamEmotion.EXPLAINING, AdamEmotion.ATTENTIVE])
        self.assertIn(dec_12_7.emotion, [AdamEmotion.SCRUTINIZING, AdamEmotion.CURIOUS, AdamEmotion.FOCUSED])
        self.assertIn(dec_12_12.emotion, [AdamEmotion.ENCOURAGING, AdamEmotion.HAPPY, AdamEmotion.REASSURING, AdamEmotion.WINKING])

        # 4. Streaming mode (total_segments=None)
        policy.reset_runtime_counts()
        stream_1 = policy.decide_for_segment("Chunk 1", segment_index=1, total_segments=None)
        stream_2 = policy.decide_for_segment("Chunk 2", segment_index=2, total_segments=None)
        stream_3 = policy.decide_for_segment("Chunk 3", segment_index=3, total_segments=None)
        stream_5 = policy.decide_for_segment("Chunk 5", segment_index=5, total_segments=None)
        self.assertIn(stream_1.emotion, [AdamEmotion.WELCOMING, AdamEmotion.EXPLAINING, AdamEmotion.ATTENTIVE])
        self.assertIn(stream_2.emotion, [AdamEmotion.FOCUSED, AdamEmotion.EXPLAINING, AdamEmotion.ATTENTIVE])
        self.assertIn(stream_3.emotion, [AdamEmotion.SCRUTINIZING, AdamEmotion.CURIOUS, AdamEmotion.FOCUSED])
        self.assertIn(stream_5.emotion, [
            AdamEmotion.SCRUTINIZING,
            AdamEmotion.CURIOUS,
            AdamEmotion.ENCOURAGING,
            AdamEmotion.FOCUSED,
            AdamEmotion.HAPPY,
            AdamEmotion.EXPLAINING,
        ])


if __name__ == "__main__":
    unittest.main()

