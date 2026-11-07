import unittest
import random
from unittest.mock import patch
from src.emotion_policy import AdamEmotion, EmotionCatalog, EmotionPolicy, EmotionEvent, EmotionDecision

class TestEmotionPolicy(unittest.TestCase):
    def setUp(self):
        self.policy = EmotionPolicy()

    def test_catalog_exact_50_ids(self):
        catalog = EmotionCatalog()
        self.assertEqual(len(catalog.CANONICAL_IDS), 50)
        self.assertEqual(len(catalog.catalog), 50)
        catalog.validate_catalog()
        for emotion_id, meta in catalog.catalog.items():
            self.assertIn("source_triggers", meta)
            self.assertGreater(len(meta["source_triggers"]), 0)
            self.assertIn("priority", meta)
            self.assertIn("hold_duration_ms", meta)
            self.assertIn("autonomous_allowed", meta)
            self.assertIn("category", meta)

    def test_restricted_not_in_autonomous(self):
        catalog = EmotionCatalog()
        for emotion in catalog.RESTRICTED_IDS:
            self.assertNotIn(emotion, catalog.AUTONOMOUS_IDS)
            self.assertFalse(catalog.get(emotion)["autonomous_allowed"])
        self.assertEqual(len(catalog.CANONICAL_IDS), 50)
        self.assertEqual(len(catalog.AUTONOMOUS_IDS), 44)
        self.assertEqual(len(catalog.RESTRICTED_IDS), 6)
        self.assertEqual(len(catalog.AUTONOMOUS_IDS) + len(catalog.RESTRICTED_IDS), 50)
        self.assertEqual(
            catalog.RESTRICTED_IDS,
            frozenset([
                AdamEmotion.CRYING,
                AdamEmotion.ANGRY,
                AdamEmotion.SUPER_ANGRY,
                AdamEmotion.EYE_ROLL,
                AdamEmotion.DIZZY,
                AdamEmotion.SWEATING,
            ])
        )
        self.assertNotIn(AdamEmotion.EYE_ROLL, catalog.AUTONOMOUS_IDS)
        self.assertNotIn(AdamEmotion.DIZZY, catalog.AUTONOMOUS_IDS)
        self.assertNotIn(AdamEmotion.SWEATING, catalog.AUTONOMOUS_IDS)
        self.assertFalse(catalog.get(AdamEmotion.EYE_ROLL)["autonomous_allowed"])
        self.assertFalse(catalog.get(AdamEmotion.SWEATING)["autonomous_allowed"])
        self.assertEqual(catalog.get(AdamEmotion.SWEATING)["category"], "restricted")
        self.assertNotIn(AdamEmotion.SWEATING, catalog.EMOTION_GROUPS)
        self.assertFalse(catalog.get(AdamEmotion.SWEATING)["autonomous_allowed"])
        self.assertEqual(catalog.get(AdamEmotion.SWEATING)["category"], "restricted")
        self.assertNotIn(AdamEmotion.SWEATING, catalog.EMOTION_GROUPS)
        self.assertFalse(catalog.get(AdamEmotion.SWEATING)["autonomous_allowed"])
        self.assertEqual(catalog.get(AdamEmotion.SWEATING)["category"], "restricted")
        self.assertNotIn(AdamEmotion.SWEATING, catalog.EMOTION_GROUPS)
        self.assertFalse(catalog.get(AdamEmotion.DIZZY)["autonomous_allowed"])
        self.assertFalse(catalog.get(AdamEmotion.SWEATING)["autonomous_allowed"])
        self.assertEqual(catalog.get(AdamEmotion.SWEATING)["category"], "restricted")

    def test_three_groups_and_blend_recipes(self):
        """Kiểm tra taxonomy 3 nhóm tự chủ và 24 blend recipes theo REQUEST."""
        catalog = EmotionCatalog()
        # 3 groups: positive, social_response, cognitive_conversation
        self.assertEqual(catalog.GROUP_TARGET_RATIOS[catalog.GROUP_POSITIVE], 0.42)
        self.assertEqual(catalog.GROUP_TARGET_RATIOS[catalog.GROUP_SOCIAL_RESPONSE], 0.38)
        self.assertEqual(catalog.GROUP_TARGET_RATIOS[catalog.GROUP_COGNITIVE_CONVERSATION], 0.20)
        # Sum of positive + social_response = 80%
        self.assertAlmostEqual(
            catalog.GROUP_TARGET_RATIOS[catalog.GROUP_POSITIVE] + catalog.GROUP_TARGET_RATIOS[catalog.GROUP_SOCIAL_RESPONSE],
            0.80,
            places=2
        )

        pos_count = sum(1 for e in catalog.AUTONOMOUS_IDS if catalog.get_group(e) == catalog.GROUP_POSITIVE)
        soc_count = sum(1 for e in catalog.AUTONOMOUS_IDS if catalog.get_group(e) == catalog.GROUP_SOCIAL_RESPONSE)
        cog_count = sum(1 for e in catalog.AUTONOMOUS_IDS if catalog.get_group(e) == catalog.GROUP_COGNITIVE_CONVERSATION)
        self.assertEqual(pos_count, 14)
        self.assertEqual(soc_count, 14)
        self.assertEqual(cog_count, 16)
        self.assertEqual(pos_count + soc_count + cog_count, 44)

        # 24 blend recipes (DEFAULT nay alias NORMAL nên NORMAL có blend recipe)
        self.assertEqual(len(catalog.BLEND_RECIPES), 24)
        for blend_id, recipe in catalog.BLEND_RECIPES.items():
            self.assertIn(blend_id, catalog.AUTONOMOUS_IDS)
            parents = recipe["parents"]
            self.assertGreaterEqual(len(parents), 2)
            for p in parents:
                self.assertIn(p, catalog.AUTONOMOUS_IDS)
                self.assertNotIn(p, catalog.RESTRICTED_IDS)

    def test_restricted_eye_roll_and_dizzy_context_guards(self):
        """Kiểm tra EYE_ROLL và DIZZY trong nhóm restricted: chỉ chọn khi đúng guard an toàn chuyên biệt."""
        # 1. EYE_ROLL: Playful tease + positive affect -> EYE_ROLL
        ev_tease_happy = EmotionEvent(
            event_type="playful_tease",
            text="Haha đố mẹo lại trêu tí thôi mà",
            user_affect="happy",
            intent="playful_tease",
        )
        dec_tease = self.policy.controller.decide(ev_tease_happy)
        self.assertEqual(dec_tease.emotion, AdamEmotion.EYE_ROLL)

        # 2. EYE_ROLL: Cùng intent nhưng affect neutral/sad/angry/worried -> KHÔNG được phát EYE_ROLL
        for non_pos in ["neutral", "sad", "angry", "worried"]:
            ev_non_pos = EmotionEvent(
                event_type="playful_tease",
                text="Haha đố mẹo lại trêu tí thôi mà",
                user_affect=non_pos,
                intent="playful_tease",
            )
            dec_non_pos = self.policy.controller.decide(ev_non_pos)
            self.assertNotEqual(
                dec_non_pos.emotion,
                AdamEmotion.EYE_ROLL,
                f"EYE_ROLL không được kích hoạt khi user affect là '{non_pos}'"
            )

        # 3. DIZZY: Lỗi hệ thống lặp lại >= 3 -> DIZZY
        ev_dizzy = EmotionEvent(event_type="system_error", error_count=3)
        dec_dizzy = self.policy.controller.decide(ev_dizzy)
        self.assertEqual(dec_dizzy.emotion, AdamEmotion.DIZZY)

        # 4. DIZZY: Người dùng nói 'tôi chóng mặt' -> REASSURING, tuyệt đối không DIZZY
        for stmt in ["tôi thấy chóng mặt quá", "mình bị hoa mắt chóng mặt", "thấy chóng mặt và mệt"]:
            ev_symptom = EmotionEvent(event_type="segment", text=stmt)
            dec_symptom = self.policy.controller.decide(ev_symptom)
            self.assertNotEqual(
                dec_symptom.emotion,
                AdamEmotion.DIZZY,
                f"Câu nói '{stmt}' không được kích hoạt DIZZY!"
            )
            self.assertIn(dec_symptom.emotion, [AdamEmotion.REASSURING, AdamEmotion.EMPATHETIC])

    def test_autonomous_sampling_never_restricted(self):
        catalog = EmotionCatalog()
        for _ in range(10000):
            affect = random.choice(["clarification_intent", "refusal", "error", "no_content", "sad", "surprise", "positive", "normal"])
            emotion = self.policy.select_for_segment("test text", random.randint(0, 10), 10, "context", affect)
            self.assertNotIn(emotion, catalog.RESTRICTED_IDS)
            
            emotion_act = self.policy.select_for_activity(f"context_{random.random()}", affect)
            self.assertNotIn(emotion_act, catalog.RESTRICTED_IDS)

    def test_legacy_autonomous_apis_exclude_all_six_restricted(self):
        """select_for_segment/select_for_activity must never return any of the
        6 restricted emotions, including when affect='error' would otherwise
        trigger SWEATING/DIZZY via decide()."""
        catalog = EmotionCatalog()
        restricted = set(catalog.RESTRICTED_IDS)
        self.assertEqual(len(restricted), 6)
        self.assertIn("SWEATING", restricted)
        self.assertIn("DIZZY", restricted)
        self.assertIn("EYE_ROLL", restricted)

        affects = [
            "error",
            "clarification_intent",
            "refusal",
            "no_content",
            "sad",
            "surprise",
            "positive",
            "normal",
        ]
        activities = ["speaking", "idle", "listening", "thinking", "context"]

        for affect in affects:
            for activity in activities:
                for i in range(200):
                    seg = self.policy.select_for_segment(
                        "test text", i, 10, activity, affect
                    )
                    self.assertNotIn(
                        seg,
                        restricted,
                        f"select_for_segment leaked {seg} for affect={affect} activity={activity}",
                    )
                    act = self.policy.select_for_activity(
                        f"{activity}_{i}", affect
                    )
                    self.assertNotIn(
                        act,
                        restricted,
                        f"select_for_activity leaked {act} for affect={affect} activity={activity}",
                    )

    def test_legacy_autonomous_fallback_blocks_restricted_sweating(self):
        """SWEATING is demo-only: even when decide() is forced to return the
        restricted SWEATING emotion, the legacy autonomous selectors must
        deterministically fall back to NORMAL.

        Note: affect="error" is no longer a reliable trigger because it now
        legitimately maps to THINKING, so we mock decide() directly to prove
        the restricted emotion cannot leak through the autonomous path.
        """
        catalog = EmotionCatalog()
        restricted = set(catalog.RESTRICTED_IDS)
        self.assertIn(AdamEmotion.SWEATING, restricted)

        # Force decide() to yield the restricted SWEATING emotion and confirm
        # the legacy selectors replace it with NORMAL.
        with patch.object(
            self.policy.controller,
            "decide",
            return_value=EmotionDecision(
                emotion=AdamEmotion.SWEATING,
                source="forced_test",
                reason="forced restricted for regression",
                duration_ms=1500,
            ),
        ):
            for _ in range(50):
                seg = self.policy.select_for_segment(
                    "test text", 0, 10, "speaking", "error"
                )
                act = self.policy.select_for_activity("speaking", "error")
                self.assertNotIn(seg, restricted)
                self.assertNotIn(act, restricted)
                self.assertEqual(seg, "NORMAL")
                self.assertEqual(act, "NORMAL")

    def test_demo_parser_vietnamese(self):
        self.assertEqual(self.policy.parse_demo_request("Adam hãy biểu cảm khóc đi"), AdamEmotion.CRYING)
        self.assertEqual(self.policy.parse_demo_request("Adam hãy biểu cảm tức giận"), AdamEmotion.ANGRY)
        self.assertEqual(self.policy.parse_demo_request("Adam thể hiện tức giận"), AdamEmotion.ANGRY)
        self.assertEqual(self.policy.parse_demo_request("Adam hãy biểu cảm rất tức giận"), AdamEmotion.SUPER_ANGRY)
        self.assertEqual(self.policy.parse_demo_request("Adam hãy biểu cảm đảo mắt"), AdamEmotion.EYE_ROLL)
        self.assertEqual(self.policy.parse_demo_request("Adam thể hiện đảo mắt"), AdamEmotion.EYE_ROLL)
        self.assertEqual(self.policy.parse_demo_request("Adam hãy biểu cảm chóng mặt"), AdamEmotion.DIZZY)
        self.assertEqual(self.policy.parse_demo_request("Adam hãy biểu cảm cười lớn"), AdamEmotion.BIG_SMILE)
        self.assertEqual(self.policy.parse_demo_request("Adam hãy thể hiện khích lệ"), AdamEmotion.ENCOURAGING)
        self.assertEqual(self.policy.parse_demo_request("Adam thể hiện winking"), AdamEmotion.WINKING)

    def test_user_statement_never_triggers_restricted_demo(self):
        # Lời kể, tâm sự hoặc mô tả triệu chứng không được kích hoạt demo
        user_statements = [
            "Tôi đang tức giận vì điểm thấp",
            "Mình buồn thảm vì thi không tốt",
            "Tôi thấy chóng mặt",
            "Cậu ấy đang đảo mắt nhìn quanh",
            "Hôm nay tôi thấy rất giận dữ",
            "Em bé đang khóc nhè ngoài sân",
            "Tôi bị hoa mắt chóng mặt",
        ]
        for stmt in user_statements:
            self.assertIsNone(
                self.policy.parse_demo_request(stmt),
                f"Statement '{stmt}' should not trigger demo emotion"
            )

    def test_each_emotion_reachable(self):
        catalog = EmotionCatalog()

        # 1. Every canonical ID must be reachable via parse_demo_request
        #    and must round-trip to exactly itself (no alias collapse).
        reachable = set()
        for canonical_id in sorted(catalog.CANONICAL_IDS):
            parsed = self.policy.parse_demo_request(canonical_id)
            self.assertEqual(
                parsed,
                canonical_id,
                f"parse_demo_request('{canonical_id}') returned {parsed!r}, expected {canonical_id!r}",
            )
            reachable.add(parsed)

        # The set of parsed canonical IDs must equal the canonical catalog exactly.
        self.assertEqual(
            reachable,
            set(catalog.CANONICAL_IDS),
            f"Reachable set mismatch. Missing={set(catalog.CANONICAL_IDS) - reachable}, "
            f"Extra={reachable - set(catalog.CANONICAL_IDS)}",
        )
        self.assertEqual(len(reachable), 50)

        # 2. Sample autonomous selectors; every result must be canonical
        #    and must never be a restricted emotion.
        autonomous_reachable = set()
        affects = [
            "clarification_intent",
            "refusal",
            "error",
            "no_content",
            "sad",
            "surprise",
            "positive",
            "normal",
        ]
        texts = ["buồn", "vui", "bất ngờ", "ngành cơ điện tử", ""]

        for affect in affects:
            for text in texts:
                for i in range(200):
                    emotion = self.policy.select_for_segment(text, i, 10, "speaking", affect)
                    autonomous_reachable.add(emotion)

        for act in ["idle", "listening", "thinking", "speaking"]:
            for aff in affects:
                for i in range(50):
                    emotion = self.policy.select_for_activity(f"{act}_{i}", aff)
                    autonomous_reachable.add(emotion)

        # Autonomous results must be canonical and never restricted.
        self.assertTrue(
            autonomous_reachable.issubset(set(catalog.CANONICAL_IDS)),
            f"Autonomous selectors returned non-canonical IDs: "
            f"{autonomous_reachable - set(catalog.CANONICAL_IDS)}",
        )
        self.assertTrue(
            autonomous_reachable.isdisjoint(catalog.RESTRICTED_IDS),
            f"Autonomous selectors returned restricted IDs: "
            f"{autonomous_reachable & set(catalog.RESTRICTED_IDS)}",
        )

    def test_runtime_automatic_reachability_excludes_sweating(self):
        """Chứng minh runtime tự động đạt đúng 49 canonical emotion (50 trừ SWEATING).

        SWEATING là demo-only: không event runtime tự động nào được phép chọn nó.
        Emotion thứ 50 chỉ đạt được qua demo parser (xem test_demo_parser_sweating).
        """
        catalog = EmotionCatalog()
        runtime_events_matrix = [
            (EmotionEvent(event_type="startup"), AdamEmotion.DEFAULT),
            (EmotionEvent(event_type="turn_end"), AdamEmotion.NORMAL),
            (EmotionEvent(event_type="thinking"), AdamEmotion.THINKING),
            (EmotionEvent(event_type="segment", text="Công thức tính toán thông số kỹ thuật và hệ số ma sát"), AdamEmotion.FOCUSED),
            (EmotionEvent(event_type="listening", voice_active=True), AdamEmotion.ATTENTIVE),
            (EmotionEvent(event_type="segment", text="Chương trình đào tạo gồm các môn đại cương và chuyên ngành"), AdamEmotion.EXPLAINING),
            (EmotionEvent(event_type="segment", text="So sánh ưu điểm và nhược điểm giữa hai phương pháp gia công"), AdamEmotion.SCRUTINIZING),
            (EmotionEvent(event_type="idle", idle_duration_s=60.0), AdamEmotion.SLEEPY),
            (EmotionEvent(event_type="welcoming"), AdamEmotion.WELCOMING),
            (EmotionEvent(event_type="segment", user_affect="happy", text="Rất vui được đồng hành cùng bạn"), AdamEmotion.HAPPY),
            (EmotionEvent(event_type="gesture_smile", gesture="smile"), AdamEmotion.BIG_SMILE),
            (EmotionEvent(event_type="segment", text="Bạn hãy tự tin kiên trì nỗ lực rèn luyện nhé"), AdamEmotion.ENCOURAGING),
            (EmotionEvent(event_type="segment", text="Chúc mừng bạn đã đạt thủ khoa tốt nghiệp xuất sắc"), AdamEmotion.CELEBRATING),
            (EmotionEvent(event_type="gesture_wink", gesture="wink"), AdamEmotion.WINKING),
            (EmotionEvent(event_type="segment", user_affect="surprise", text="Thật bất ngờ và kỳ thú"), AdamEmotion.SURPRISED),
            (EmotionEvent(event_type="segment", user_affect="sad", text="Em rất chia sẻ và đồng cảm với nỗi buồn của bạn"), AdamEmotion.EMPATHETIC),
            (EmotionEvent(event_type="segment", user_affect="worried", text="Bạn yên tâm đừng lo lắng quá nhé"), AdamEmotion.REASSURING),
            (EmotionEvent(event_type="segment", text="Thật tiếc nuối khi kết quả chưa đạt mong muốn"), AdamEmotion.SAD),
            (EmotionEvent(event_type="clarification", intent="clarification"), AdamEmotion.CURIOUS),
            (EmotionEvent(event_type="empty_response"), AdamEmotion.SPEECHLESS),
            (EmotionEvent(event_type="refusal", intent="refusal"), AdamEmotion.REFUSING),
            (EmotionEvent(event_type="grief", intent="severe_grief", user_affect="sad"), AdamEmotion.CRYING),
            (EmotionEvent(event_type="harassment_protest", safety_context="bullying"), AdamEmotion.ANGRY),
            (EmotionEvent(event_type="danger_alert", safety_context="violence"), AdamEmotion.SUPER_ANGRY),
            (EmotionEvent(event_type="playful_tease", intent="playful_tease", user_affect="happy"), AdamEmotion.EYE_ROLL),
            (EmotionEvent(event_type="system_error", error_count=3), AdamEmotion.DIZZY),
            # 24 Blend Emotions
            (EmotionEvent(event_type="segment", text="Chân thành cảm ơn sự đồng hành của bạn"), AdamEmotion.GRATEFUL),
            (EmotionEvent(event_type="segment", text="Tràn đầy hy vọng hướng tới tương lai tốt đẹp"), AdamEmotion.HOPEFUL),
            (EmotionEvent(event_type="segment", text="Nhiệt huyết say mê nghiên cứu sáng tạo"), AdamEmotion.ENTHUSIASTIC),
            (EmotionEvent(event_type="segment", text="Thở phào nhẹ nhõm vì mọi việc đã ổn thỏa"), AdamEmotion.RELIEVED),
            (EmotionEvent(event_type="intent", intent="eureka"), AdamEmotion.EUREKA),
            (EmotionEvent(event_type="intent", intent="laughing"), AdamEmotion.LAUGHING),
            (EmotionEvent(event_type="intent", intent="mischievous"), AdamEmotion.MISCHIEVOUS),
            (EmotionEvent(event_type="segment", text="Thân thiện mến khách chào đón bạn đến với chúng tôi"), AdamEmotion.FRIENDLY),
            (EmotionEvent(event_type="intent", intent="listening"), AdamEmotion.LISTENING),
            (EmotionEvent(event_type="intent", intent="acknowledging"), AdamEmotion.ACKNOWLEDGING),
            (EmotionEvent(event_type="intent", intent="shy"), AdamEmotion.SHY),
            (EmotionEvent(event_type="intent", intent="embarrassed"), AdamEmotion.EMBARRASSED),
            (EmotionEvent(event_type="intent", intent="fearful"), AdamEmotion.FEARFUL),
            (EmotionEvent(event_type="intent", intent="disgusted"), AdamEmotion.DISGUSTED),
            (EmotionEvent(event_type="intent", intent="playful"), AdamEmotion.PLAYFUL),
            (EmotionEvent(event_type="intent", intent="calm"), AdamEmotion.CALM),
            (EmotionEvent(event_type="intent", intent="puzzled"), AdamEmotion.PUZZLED),
            (EmotionEvent(event_type="intent", intent="processing"), AdamEmotion.PROCESSING),
            (EmotionEvent(event_type="intent", intent="bored"), AdamEmotion.BORED),
            (EmotionEvent(event_type="intent", intent="determined"), AdamEmotion.DETERMINED),
            (EmotionEvent(event_type="intent", intent="skeptical"), AdamEmotion.SKEPTICAL),
            (EmotionEvent(event_type="intent", intent="amazed"), AdamEmotion.AMAZED),
            (EmotionEvent(event_type="intent", intent="cautious"), AdamEmotion.CAUTIOUS),
            (EmotionEvent(event_type="intent", intent="overloaded"), AdamEmotion.OVERLOADED),
        ]

        reached_emotions = set()
        for event, expected_id in runtime_events_matrix:
            dec = self.policy.controller.decide(event)
            self.assertEqual(dec.emotion, expected_id, f"Event {event.event_type} expected {expected_id}, got {dec.emotion}")
            reached_emotions.add(dec.emotion)

        # SWEATING must never be reachable through automatic runtime events.
        self.assertNotIn(
            AdamEmotion.SWEATING,
            reached_emotions,
            "SWEATING leaked into automatic runtime reachability",
        )
        self.assertEqual(
            len(reached_emotions),
            49,
            f"Automatic runtime must reach exactly 49 canonical emotions (50 minus SWEATING), got {len(reached_emotions)}",
        )
        self.assertEqual(
            reached_emotions,
            catalog.CANONICAL_IDS - {AdamEmotion.SWEATING},
            "Automatic runtime reachability must equal canonical minus SWEATING",
        )

    def test_demo_parser_sweating_is_the_50th_emotion(self):
        """SWEATING chỉ đạt được qua demo parser, không qua runtime tự động.

        Đây là emotion thứ 50 trong canonical catalog và phải parse được từ
        câu demo tiếng Việt nói về việc đổ mồ hôi.
        """
        catalog = EmotionCatalog()
        self.assertIn(AdamEmotion.SWEATING, catalog.CANONICAL_IDS)
        self.assertIn(AdamEmotion.SWEATING, catalog.RESTRICTED_IDS)

        parsed = self.policy.parse_demo_request("Adam hãy biểu cảm đổ mồ hôi")
        self.assertIsNotNone(parsed, "demo parser must recognize SWEATING request")
        self.assertEqual(parsed, AdamEmotion.SWEATING)

        # The 50th canonical emotion (SWEATING) is only reachable through the
        # explicit demo parser.
        self.assertEqual(
            self.policy.parse_demo_request("Adam hãy biểu cảm đổ mồ hôi"),
            AdamEmotion.SWEATING,
        )

    def test_strong_emotions_guards_and_follow_up(self):
        """Kiểm tra các strong emotions chỉ kích hoạt khi đủ điều kiện và có follow_up an toàn."""
        # 1. CRYING có follow_up EMPATHETIC
        crying_ev = EmotionEvent(event_type="grief", intent="severe_grief", user_affect="sad")
        dec_crying = self.policy.controller.decide(crying_ev)
        self.assertEqual(dec_crying.emotion, AdamEmotion.CRYING)
        self.assertEqual(dec_crying.follow_up, AdamEmotion.EMPATHETIC)
        self.assertLessEqual(dec_crying.duration_ms, 2500)

        # 2. ANGRY có follow_up REASSURING
        angry_ev = EmotionEvent(event_type="harassment_protest", safety_context="bullying")
        dec_angry = self.policy.controller.decide(angry_ev)
        self.assertEqual(dec_angry.emotion, AdamEmotion.ANGRY)
        self.assertEqual(dec_angry.follow_up, AdamEmotion.REASSURING)
        self.assertLessEqual(dec_angry.duration_ms, 2500)

        # 3. SUPER_ANGRY có follow_up an toàn
        super_angry_ev = EmotionEvent(event_type="danger_alert", safety_context="violence")
        dec_super = self.policy.controller.decide(super_angry_ev)
        self.assertEqual(dec_super.emotion, AdamEmotion.SUPER_ANGRY)
        self.assertIn(dec_super.follow_up, (AdamEmotion.REASSURING, AdamEmotion.REFUSING))

        # 4. EYE_ROLL có follow_up HAPPY
        eye_roll_ev = EmotionEvent(event_type="playful_tease", intent="playful_tease", user_affect="happy")
        dec_eye_roll = self.policy.controller.decide(eye_roll_ev)
        self.assertEqual(dec_eye_roll.emotion, AdamEmotion.EYE_ROLL)
        self.assertEqual(dec_eye_roll.follow_up, AdamEmotion.HAPPY)

        # 5. DIZZY có follow_up NORMAL (không tạo vòng DIZZY -> SWEATING)
        dizzy_ev = EmotionEvent(event_type="system_error", error_count=3)
        dec_dizzy = self.policy.controller.decide(dizzy_ev)
        self.assertEqual(dec_dizzy.emotion, AdamEmotion.DIZZY)
        self.assertEqual(dec_dizzy.follow_up, AdamEmotion.NORMAL)
        self.assertNotEqual(dec_dizzy.follow_up, AdamEmotion.SWEATING)

    def test_runtime_observability_and_counting(self):
        """Kiểm tra bộ đếm thread-safe và khả năng ghi nhận telemetry runtime."""
        self.policy.reset_runtime_counts()
        self.assertEqual(len(self.policy.get_runtime_counts()), 50)
        self.assertEqual(len(self.policy.get_runtime_coverage()), 0)

        # Dispatch 2 canonical emotions; DEFAULT là alias của NORMAL nên cộng chung NORMAL
        self.policy.record_runtime_dispatch(AdamEmotion.DEFAULT, source="startup", reason="baseline")
        self.policy.record_runtime_dispatch(AdamEmotion.THINKING, source="rag", reason="thinking")
        self.policy.record_runtime_dispatch(AdamEmotion.THINKING, source="rag", reason="thinking")
        self.policy.record_runtime_dispatch(AdamEmotion.NORMAL, source="turn", reason="steady")

        counts = self.policy.get_runtime_counts()
        self.assertEqual(counts[AdamEmotion.NORMAL], 2)
        self.assertEqual(counts[AdamEmotion.THINKING], 2)
        self.assertEqual(counts[AdamEmotion.HAPPY], 0)

        cov = self.policy.get_runtime_coverage()
        self.assertEqual(cov, {AdamEmotion.NORMAL, AdamEmotion.THINKING})

    def test_segment_selection_deterministic(self):
        out1 = self.policy.select_for_segment("test text", 1, 10, "context", "positive")
        self.policy.last_emotion = None
        out2 = self.policy.select_for_segment("test text", 1, 10, "context", "positive")
        self.assertEqual(out1, out2)

    def test_anti_repeat(self):
        e1 = self.policy.select_for_segment("test text", 1, 10, "context", "positive")
        e2 = self.policy.select_for_segment("test text", 1, 10, "context", "positive")
        self.assertNotEqual(e1, e2)

    def test_clarification_only_curious(self):
        e1 = self.policy.select_for_segment("what is this?", 1, 1, "context", "clarification_intent")
        self.assertEqual(e1, AdamEmotion.CURIOUS)
        # Question mark alone does NOT make it curious
        e2 = self.policy.select_for_segment("Bạn có biết ngành cơ điện tử không?", 1, 1, "context", "normal")
        self.assertNotEqual(e2, AdamEmotion.CURIOUS)

    def test_cue_payload_format(self):
        cue = self.policy.build_emotion_cue(AdamEmotion.HAPPY, "test_source")
        self.assertEqual(cue["type"], "emotion_cue")
        self.assertEqual(cue["value"], AdamEmotion.HAPPY)
        self.assertEqual(cue["source"], "test_source")
        self.assertIn("duration_ms", cue)

if __name__ == '__main__':
    unittest.main()
