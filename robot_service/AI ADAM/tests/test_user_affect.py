import unittest
from src.user_affect import (
    normalize_user_affect,
    get_vietnamese_emotion_label,
    get_voice_style,
    get_voice_style_for_emotion,
    clamp_voice_style,
    EMOTION_VOICE_STYLES,
    UserAffectStabilizer,
    TurnAffectTracker,
    SocialFollowupPolicy,
    SOCIAL_FOLLOWUP_TEMPLATES,
    get_social_followup_template,
    CANONICAL_AFFECTS,
    VOICE_STYLES,
)


class UserAffectPolicyTests(unittest.TestCase):
    def test_canonical_and_alias_normalization(self):
        self.assertEqual(normalize_user_affect("happy"), "happy")
        self.assertEqual(normalize_user_affect("JOY"), "happy")
        self.assertEqual(normalize_user_affect(" smiling "), "happy")
        self.assertEqual(normalize_user_affect("sad"), "sad")
        self.assertEqual(normalize_user_affect("SORROW"), "sad")
        self.assertEqual(normalize_user_affect("crying"), "sad")
        self.assertEqual(normalize_user_affect("angry"), "angry")
        self.assertEqual(normalize_user_affect("mad"), "angry")
        self.assertEqual(normalize_user_affect("surprise"), "surprise")
        self.assertEqual(normalize_user_affect("surprised"), "surprise")
        self.assertEqual(normalize_user_affect("fear"), "fear")
        self.assertEqual(normalize_user_affect("scared"), "fear")
        self.assertEqual(normalize_user_affect("disgust"), "disgust")
        self.assertEqual(normalize_user_affect("disgusted"), "disgust")
        self.assertEqual(normalize_user_affect("neutral"), "neutral")
        self.assertEqual(normalize_user_affect("calm"), "neutral")

    def test_unknown_and_none_fallback_to_neutral(self):
        self.assertEqual(normalize_user_affect(None), "neutral")
        self.assertEqual(normalize_user_affect(""), "neutral")
        self.assertEqual(normalize_user_affect("   "), "neutral")
        self.assertEqual(normalize_user_affect("bored"), "neutral")
        self.assertEqual(normalize_user_affect("alien_emotion"), "neutral")

    def test_vietnamese_label_mapping(self):
        self.assertEqual(get_vietnamese_emotion_label("happy"), "vui vẻ")
        self.assertEqual(get_vietnamese_emotion_label("sad"), "hơi buồn")
        self.assertEqual(get_vietnamese_emotion_label("angry"), "khó chịu")
        self.assertEqual(get_vietnamese_emotion_label("disgust"), "khó chịu")
        self.assertEqual(get_vietnamese_emotion_label("surprise"), "ngạc nhiên")
        self.assertEqual(get_vietnamese_emotion_label("fear"), "sợ hãi")
        self.assertEqual(get_vietnamese_emotion_label("neutral"), "bình thường")
        self.assertEqual(get_vietnamese_emotion_label("unknown"), "bình thường")

    def test_voice_styles_bounded_and_friendly(self):
        for affect in CANONICAL_AFFECTS:
            style = get_voice_style(affect)
            self.assertIsNotNone(style)
            self.assertEqual(style.volume, "+0%")
            self.assertTrue(style.rate.endswith("%"))
            self.assertTrue(style.pitch.endswith("Hz"))
            # Rate bounds: [-18%, +16%]
            rate_val = int(style.rate.replace("%", "").replace("+", ""))
            self.assertGreaterEqual(rate_val, -18)
            self.assertLessEqual(rate_val, 16)
            # Pitch bounds: [-10Hz, +22Hz]
            pitch_val = int(style.pitch.replace("Hz", "").replace("+", ""))
            self.assertGreaterEqual(pitch_val, -10)
            self.assertLessEqual(pitch_val, 22)

        # Exact V2 prosody characteristics
        self.assertEqual(get_voice_style("happy").rate, "+16%")
        self.assertEqual(get_voice_style("sad").rate, "-18%")
        self.assertEqual(get_voice_style("angry").rate, "-6%")
        self.assertEqual(get_voice_style("surprise").rate, "+4%")
        self.assertEqual(get_voice_style("surprise").pitch, "+22Hz")
        self.assertEqual(get_voice_style("fear").rate, "-5%")
        self.assertEqual(get_voice_style("neutral").rate, "+0%")


class VoiceStyleContractTests(unittest.TestCase):
    def test_happy_sad_surprise_exact_prosody(self):
        self.assertEqual((get_voice_style("happy").rate, get_voice_style("happy").pitch), ("+16%", "+12Hz"))
        self.assertEqual((get_voice_style("sad").rate, get_voice_style("sad").pitch), ("-18%", "-10Hz"))
        self.assertEqual((get_voice_style("surprise").rate, get_voice_style("surprise").pitch), ("+4%", "+22Hz"))

    def test_surprised_and_amazed_synced_with_surprise(self):
        for emotion in ("SURPRISED", "AMAZED"):
            style = get_voice_style_for_emotion(emotion)
            self.assertEqual((style.rate, style.pitch, style.volume), ("+4%", "+22Hz", "+0%"))

    def test_get_voice_style_for_emotion_v2_golden_profiles(self):
        for emotion in ("HAPPY", "BIG_SMILE", "CELEBRATING"):
            style = get_voice_style_for_emotion(emotion, user_affect="happy")
            self.assertEqual((style.rate, style.pitch, style.volume), ("+16%", "+12Hz", "+0%"))
        for emotion in ("EMPATHETIC", "REASSURING", "SAD"):
            style = get_voice_style_for_emotion(emotion, user_affect="sad")
            self.assertEqual((style.rate, style.pitch, style.volume), ("-18%", "-10Hz", "+0%"))
        for emotion in ("SURPRISED", "AMAZED"):
            style = get_voice_style_for_emotion(emotion, user_affect="surprise")
            self.assertEqual((style.rate, style.pitch, style.volume), ("+4%", "+22Hz", "+0%"))
        fear = get_voice_style_for_emotion("EMPATHETIC", user_affect="fear")
        self.assertEqual((fear.rate, fear.pitch, fear.volume), ("-7%", "-2Hz", "+0%"))

    def test_custom_voice_style_clamped_to_safe_bounds(self):
        style = clamp_voice_style("+20%", "+30Hz")
        self.assertEqual((style.rate, style.pitch, style.volume), ("+16%", "+22Hz", "+0%"))
        style = clamp_voice_style("-30%", "-20Hz")
        self.assertEqual((style.rate, style.pitch), ("-18%", "-10Hz"))
        style = clamp_voice_style("+5%", "-2Hz")
        self.assertEqual((style.rate, style.pitch), ("+5%", "-2Hz"))

    def test_custom_voice_style_boundary_signs_clamp_not_neutral(self):
        for rate, pitch, expected in (
            ("+16%", "+22Hz", ("+16%", "+22Hz")),
            ("-18%", "-10Hz", ("-18%", "-10Hz")),
            ("+17%", "+23Hz", ("+16%", "+22Hz")),
            ("-19%", "-11Hz", ("-18%", "-10Hz")),
        ):
            style = clamp_voice_style(rate, pitch)
            self.assertEqual((style.rate, style.pitch, style.volume), expected + ("+0%",))

    def test_invalid_custom_voice_style_falls_back_to_neutral(self):
        for rate, pitch in (
            (None, "+2Hz"),
            ("+5", "+2Hz"),
            ("+5%", "2"),
            ("+5%", "+2px"),
            (5, 2),
        ):
            style = clamp_voice_style(rate, pitch)
            self.assertEqual((style.rate, style.pitch, style.volume), ("+0%", "+0Hz", "+0%"))

    def test_extreme_or_malformed_custom_inputs_fall_back_to_neutral(self):
        neutral = ("+0%", "+0Hz", "+0%")
        huge = "9" * 5000
        for rate, pitch in (
            (huge + "%", "+2Hz"),
            ("+" + huge + "%", "+2Hz"),
            ("+5%", huge + "Hz"),
            ("+5%", "+" + huge + "Hz"),
            ("+5%", "+٢Hz"),
            ("+5%", "+2Hz<script>"),
            ("<b>+5%</b>", "+2Hz"),
            ("+5%", "<script>alert(1)</script>"),
            ("+5%", "+2px"),
            (True, "+2Hz"),
            ("+5%", 2),
        ):
            style = clamp_voice_style(rate, pitch)
            self.assertEqual((style.rate, style.pitch, style.volume), neutral)

    def test_boundary_values_and_signs_clamp(self):
        cases = (
            ("+16%", "+22Hz", "+16%", "+22Hz"),
            ("-18%", "-10Hz", "-18%", "-10Hz"),
            ("+17%", "+23Hz", "+16%", "+22Hz"),
            ("-19%", "-11Hz", "-18%", "-10Hz"),
            ("16%", "22Hz", "+16%", "+22Hz"),
            ("-0%", "-0Hz", "+0%", "+0Hz"),
        )
        for rate, pitch, exp_rate, exp_pitch in cases:
            style = clamp_voice_style(rate, pitch)
            self.assertEqual((style.rate, style.pitch, style.volume), (exp_rate, exp_pitch, "+0%"))

    def test_all_emotion_styles_have_neutral_volume_and_safe_bounds(self):
        self.assertEqual(len(EMOTION_VOICE_STYLES), 50)
        for style in EMOTION_VOICE_STYLES.values():
            self.assertEqual(style.volume, "+0%")
            rate = int(style.rate.replace("%", "").replace("+", ""))
            pitch = int(style.pitch.replace("Hz", "").replace("+", ""))
            self.assertGreaterEqual(rate, -18)
            self.assertLessEqual(rate, 16)
            self.assertGreaterEqual(pitch, -10)
            self.assertLessEqual(pitch, 22)


class UserAffectStabilizerTests(unittest.TestCase):
    def test_spike_does_not_change_stable_affect(self):
        stabilizer = UserAffectStabilizer(min_samples=3)
        self.assertEqual(stabilizer.current_stable, "neutral")

        # Single frame spike of happy
        result1 = stabilizer.update("happy", face_detected=True)
        self.assertEqual(result1, "neutral")
        self.assertEqual(stabilizer.current_stable, "neutral")

        # Returned to neutral on next frame
        result2 = stabilizer.update("neutral", face_detected=True)
        self.assertEqual(result2, "neutral")
        self.assertEqual(stabilizer.current_stable, "neutral")

    def test_consecutive_samples_confirm_stable_affect(self):
        stabilizer = UserAffectStabilizer(min_samples=3)
        self.assertEqual(stabilizer.update("happy", face_detected=True), "neutral")
        self.assertEqual(stabilizer.update("happy", face_detected=True), "neutral")
        # 3rd consecutive sample triggers transition
        self.assertEqual(stabilizer.update("happy", face_detected=True), "happy")
        self.assertEqual(stabilizer.current_stable, "happy")

        # Additional happy samples stay happy
        self.assertEqual(stabilizer.update("happy", face_detected=True), "happy")

    def test_face_loss_debounced_requires_consecutive_misses(self):
        stabilizer = UserAffectStabilizer(min_samples=3, face_loss_samples=3)
        # Establish stable happy
        for _ in range(3):
            stabilizer.update("happy", face_detected=True)
        self.assertEqual(stabilizer.current_stable, "happy")

        # 1 single missed frame does not drop stable affect
        result_miss1 = stabilizer.update("happy", face_detected=False)
        self.assertEqual(result_miss1, "happy")
        self.assertEqual(stabilizer.current_stable, "happy")

        # Face returns: candidate loss is canceled, stays happy
        result_return = stabilizer.update("happy", face_detected=True)
        self.assertEqual(result_return, "happy")
        self.assertEqual(stabilizer.current_stable, "happy")

        # Now simulate consecutive misses up to threshold (3 misses)
        self.assertEqual(stabilizer.update(None, face_detected=False), "happy")
        self.assertEqual(stabilizer.update(None, face_detected=False), "happy")
        result_miss3 = stabilizer.update(None, face_detected=False)
        self.assertEqual(result_miss3, "neutral")
        self.assertEqual(stabilizer.current_stable, "neutral")

    def test_reset_clears_state_to_neutral(self):
        stabilizer = UserAffectStabilizer(min_samples=3)
        for _ in range(3):
            stabilizer.update("sad", face_detected=True)
        self.assertEqual(stabilizer.current_stable, "sad")

        stabilizer.reset()
        self.assertEqual(stabilizer.current_stable, "neutral")


class TurnAffectTrackerTests(unittest.TestCase):
    def test_spike_or_too_few_observations_does_not_qualify(self):
        tracker = TurnAffectTracker(min_observations=3, min_duration=1.0)
        # 1 observation only
        tracker.observe("happy", face_detected=True, timestamp=1.0)
        self.assertIsNone(tracker.resolve())

        # 2 observations with 1.2s duration (fewer than 3 observations)
        tracker.observe("happy", face_detected=True, timestamp=2.2)
        self.assertIsNone(tracker.resolve())

    def test_short_duration_does_not_qualify(self):
        tracker = TurnAffectTracker(min_observations=3, min_duration=1.0)
        # 5 observations within 0.5s duration
        for t in [1.0, 1.1, 1.2, 1.3, 1.5]:
            tracker.observe("happy", face_detected=True, timestamp=t)
        # duration = 0.5 < 1.0s
        self.assertIsNone(tracker.resolve())

    def test_sustained_affect_qualifies(self):
        tracker = TurnAffectTracker(min_observations=3, min_duration=1.0)
        # 4 observations over 1.2s duration
        tracker.observe("happy", face_detected=True, timestamp=1.0)
        tracker.observe("happy", face_detected=True, timestamp=1.4)
        tracker.observe("happy", face_detected=True, timestamp=1.8)
        tracker.observe("happy", face_detected=True, timestamp=2.2)
        self.assertEqual(tracker.resolve(), "happy")

    def test_neutral_and_face_loss_discarded(self):
        tracker = TurnAffectTracker(min_observations=3, min_duration=1.0)
        tracker.observe("neutral", face_detected=True, timestamp=1.0)
        tracker.observe("neutral", face_detected=True, timestamp=2.0)
        tracker.observe("neutral", face_detected=True, timestamp=3.0)
        self.assertIsNone(tracker.resolve())

        # Face loss discarded
        tracker.observe("happy", face_detected=False, timestamp=4.0)
        tracker.observe("happy", face_detected=False, timestamp=5.0)
        tracker.observe("happy", face_detected=False, timestamp=6.0)
        self.assertIsNone(tracker.resolve())

    def test_face_loss_splits_runs(self):
        tracker = TurnAffectTracker(min_observations=3, min_duration=1.0)
        # Run 1: 2 observations over 0.6s (not qualified)
        tracker.observe("happy", face_detected=True, timestamp=1.0)
        tracker.observe("happy", face_detected=True, timestamp=1.6)
        # Face lost
        tracker.observe("happy", face_detected=False, timestamp=2.0)
        # Run 2: 2 observations over 0.5s (not qualified)
        tracker.observe("happy", face_detected=True, timestamp=3.0)
        tracker.observe("happy", face_detected=True, timestamp=3.5)
        # Neither run individually reached 3 observations and 1.0s duration
        self.assertIsNone(tracker.resolve())

    def test_most_durable_evidence_wins(self):
        tracker = TurnAffectTracker(min_observations=3, min_duration=1.0)
        # Happy: duration 2.5s (t=1.0 to 3.5, 4 samples)
        for t in [1.0, 1.8, 2.6, 3.5]:
            tracker.observe("happy", face_detected=True, timestamp=t)

        # Surprise: duration 1.1s (t=4.0 to 5.1, 3 samples)
        for t in [4.0, 4.5, 5.1]:
            tracker.observe("surprise", face_detected=True, timestamp=t)

        # Happy has more durable evidence (2.5s > 1.1s)
        self.assertEqual(tracker.resolve(), "happy")

    def test_newer_affect_wins_on_tie(self):
        tracker = TurnAffectTracker(min_observations=3, min_duration=1.0)
        # Sad: duration 1.5s (t=1.0 to 2.5, 3 samples)
        for t in [1.0, 1.75, 2.5]:
            tracker.observe("sad", face_detected=True, timestamp=t)

        # Fear: duration 1.5s (t=4.0 to 5.5, 3 samples)
        for t in [4.0, 4.75, 5.5]:
            tracker.observe("fear", face_detected=True, timestamp=t)

        # Tied duration and count: newer last_seen timestamp wins
        self.assertEqual(tracker.resolve(), "fear")

    def test_reset_clears_all_evidence(self):
        tracker = TurnAffectTracker(min_observations=3, min_duration=1.0)
        for t in [1.0, 1.5, 2.0, 2.5]:
            tracker.observe("surprise", face_detected=True, timestamp=t)
        self.assertEqual(tracker.resolve(), "surprise")

        tracker.reset()
        self.assertIsNone(tracker.resolve())


class SocialFollowupTemplatesTests(unittest.TestCase):
    def test_covers_all_non_neutral_canonical_affects(self):
        from src.user_affect import (
            SOCIAL_FOLLOWUP_TEMPLATES,
            get_social_followup_template,
        )
        non_neutral = ["happy", "surprise", "sad", "angry", "fear", "disgust"]
        for affect in non_neutral:
            self.assertIn(affect, SOCIAL_FOLLOWUP_TEMPLATES)
            templates = SOCIAL_FOLLOWUP_TEMPLATES[affect]
            self.assertGreaterEqual(len(templates), 2)
            for idx in range(len(templates)):
                t = get_social_followup_template(affect, template_index=idx)
                self.assertIsNotNone(t)
                self.assertTrue(len(t) > 10)

    def test_neutral_and_unknown_return_none(self):
        from src.user_affect import get_social_followup_template
        self.assertIsNone(get_social_followup_template("neutral"))
        self.assertIsNone(get_social_followup_template(None))
        self.assertIsNone(get_social_followup_template("unknown"))
        self.assertIsNone(get_social_followup_template(""))

    def test_templates_polite_no_hallucination_or_overclaiming(self):
        from src.user_affect import SOCIAL_FOLLOWUP_TEMPLATES
        for affect, templates in SOCIAL_FOLLOWUP_TEMPLATES.items():
            for t in templates:
                # Should not make speculative claims about liking majors
                self.assertNotIn("bạn thích ngành", t.lower())
                self.assertNotIn("chắc chắn bạn muốn học", t.lower())
                # Should not give psychological diagnoses
                self.assertNotIn("trầm cảm", t.lower())
                self.assertNotIn("bệnh", t.lower())
                # Should not attribute cause to Adam's explanation or assert dissatisfaction
                self.assertNotIn("phần giải thích vừa rồi", t.lower())
                self.assertNotIn("chưa hài lòng", t.lower())
                # Should be courteous Vietnamese
                self.assertTrue(any(w in t.lower() for w in ["bạn", "em", "mình", "nhé", "ạ"]))

        # Camera labels do not establish a person's mental state.
        for templates in SOCIAL_FOLLOWUP_TEMPLATES.values():
            for t in templates:
                for claim in ("cảm nhận bạn", "thấy bạn", "bạn có vẻ", "buồn", "lo lắng", "chưa thoải mái", "bận lòng", "bất ngờ", "ngạc nhiên"):
                    self.assertNotIn(claim, t.lower())


class SocialFollowupPolicyTests(unittest.TestCase):
    def test_consecutive_turn_same_affect_blocked_by_cooldown(self):
        from src.user_affect import SocialFollowupPolicy
        policy = SocialFollowupPolicy(cooldown_turns=1)

        # Turn 1: happy -> allowed
        self.assertTrue(policy.can_trigger("happy"))
        msg1 = policy.get_followup("happy")
        self.assertIsNotNone(msg1)
        policy.record_followup("happy", msg1)

        # Turn 2: happy again -> blocked by cooldown
        self.assertFalse(policy.can_trigger("happy"))
        self.assertIsNone(policy.get_followup("happy"))

    def test_different_affect_allowed_in_consecutive_turn(self):
        from src.user_affect import SocialFollowupPolicy
        policy = SocialFollowupPolicy(cooldown_turns=1)

        # Turn 1: happy
        msg1 = policy.get_followup("happy")
        policy.record_followup("happy", msg1)

        # Turn 2: surprise -> different affect, allowed!
        self.assertTrue(policy.can_trigger("surprise"))
        msg2 = policy.get_followup("surprise")
        self.assertIsNotNone(msg2)
        policy.record_followup("surprise", msg2)

    def test_cooldown_elapses_after_unaffected_turn(self):
        from src.user_affect import SocialFollowupPolicy
        policy = SocialFollowupPolicy(cooldown_turns=1)

        # Turn 1: happy
        msg1 = policy.get_followup("happy")
        policy.record_followup("happy", msg1)

        # Turn 2: turn without follow-up (e.g. neutral)
        policy.record_turn_without_followup()

        # Turn 3: happy allowed again after 1 turn cooldown
        self.assertTrue(policy.can_trigger("happy"))
        msg3 = policy.get_followup("happy")
        self.assertIsNotNone(msg3)

    def test_template_anti_repeat_alternates(self):
        from src.user_affect import SocialFollowupPolicy
        policy = SocialFollowupPolicy(cooldown_turns=1)

        msg1 = policy.get_followup("surprise")
        policy.record_followup("surprise", msg1)

        policy.record_turn_without_followup()

        msg2 = policy.get_followup("surprise")
        self.assertNotEqual(msg1, msg2)

    def test_reset_clears_policy_state(self):
        from src.user_affect import SocialFollowupPolicy
        policy = SocialFollowupPolicy(cooldown_turns=1)

        msg1 = policy.get_followup("sad")
        policy.record_followup("sad", msg1)
        self.assertFalse(policy.can_trigger("sad"))

        policy.reset()
        self.assertTrue(policy.can_trigger("sad"))


if __name__ == "__main__":
    unittest.main()
