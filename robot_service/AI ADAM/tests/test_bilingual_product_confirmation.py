"""Tests for targeted bilingual (vi-VN -> en-US) product confirmation.

Secondary recognizer is mocked; no external network. Covers the narrow
BlackBerry/Redmi + technical-context trigger, evidence extraction, phone bypass,
stale-session drop, and preservation of raw/alternatives/confidence.
"""
import os
import sys
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.abspath(os.path.join(_HERE, os.pardir, "src"))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

import voice_listener as vl  # noqa: E402


RAW_VI = "em dùng Blackberry passport và PLC để học cơ điện tử"
VI_ALTS = [
    "em dùng Blackberry passport và pnc để học cơ điện tử",
    "em dùng Blackberry passport và tlc để học cơ điện tử",
    "em dùng Blackberry Passport pnc để học cơ điện tử",
]
EN_ALTS = [
    {"transcript": "Indian Raspberry Pi 4 TLC", "confidence": 0.64903641},
    {"transcript": "Indian Raspberry Pi 4 the TLC", "confidence": 0.54584473},
]
CONFLICTING_EN = [
    {"transcript": "Raspberry Pi 4", "confidence": 0.6},
    {"transcript": "Raspberry Pi 3", "confidence": 0.5},
]


class BilingualProductConfirmationTest(unittest.TestCase):
    # --- trigger ---
    def test_trigger_fires_for_blackberry_technical(self):
        self.assertTrue(vl._narrow_bilingual_trigger(RAW_VI))

    def test_trigger_skips_explicit_phone_context(self):
        self.assertFalse(vl._narrow_bilingual_trigger("dùng BlackBerry Passport điện thoại android"))
        self.assertFalse(vl._narrow_bilingual_trigger("dùng Redmi và Android để lập trình PLC"))

    def test_trigger_skips_non_ambiguous_text(self):
        self.assertFalse(vl._narrow_bilingual_trigger("em dùng Raspberry Pi 4 và PLC để học cơ điện tử"))

    # --- extraction ---
    def test_extract_unique_product_from_real_english_alts(self):
        self.assertEqual(vl._extract_unique_english_product(EN_ALTS), "Raspberry Pi 4")

    def test_extract_none_on_conflict_or_absence(self):
        self.assertIsNone(vl._extract_unique_english_product(None))
        self.assertIsNone(vl._extract_unique_english_product([]))
        self.assertIsNone(vl._extract_unique_english_product(CONFLICTING_EN))

    # --- repair with/without evidence ---
    def test_repair_uses_english_evidence_and_preserves_vi_context(self):
        res = vl.repair_stt_semantic(
            raw_stt=RAW_VI, alternatives=VI_ALTS, confidence=0.94535124, english_evidence=EN_ALTS
        )
        self.assertEqual(res["normalized_query"], "em dùng Raspberry Pi 4 và PLC để học cơ điện tử")
        self.assertEqual(res["normalization_reason"], "bilingual_product_confirmation")
        self.assertTrue(res["needs_clarification"])
        self.assertEqual(res["ambiguous_term"], "PLC")
        self.assertEqual(res["raw_stt"], RAW_VI)
        self.assertEqual(res["alternatives"], VI_ALTS)
        self.assertEqual(res["confidence"], 0.94535124)
        self.assertEqual(res["english_evidence"], EN_ALTS)
        # Confidence thực báo từ en-US (0.64903641), KHÔNG lấy confidence vi-VN.
        self.assertEqual(res["normalization_confidence"], 0.64903641)

    def test_repair_clarifies_when_english_absent(self):
        res = vl.repair_stt_semantic(raw_stt=RAW_VI, alternatives=VI_ALTS, confidence=0.94535124)
        self.assertTrue(res["needs_clarification"])
        self.assertEqual(res["normalization_reason"], "ambiguous_brand_technical_clarify")
        self.assertEqual(res["normalized_query"], RAW_VI)
        self.assertEqual(res["confidence"], 0.94535124)

    def test_repair_clarifies_on_conflicting_english(self):
        res = vl.repair_stt_semantic(
            raw_stt=RAW_VI, alternatives=VI_ALTS, confidence=0.9, english_evidence=CONFLICTING_EN
        )
        self.assertTrue(res["needs_clarification"])
        self.assertEqual(res["normalization_reason"], "ambiguous_brand_technical_clarify")
        self.assertEqual(res["english_evidence"], CONFLICTING_EN)

    def test_negative_and_long_clauses_preserved(self):
        text = ("em không dùng Blackberry passport để nhắn tin, mà dùng nó cùng PLC "
                "và cảm biến để học cơ điện tử và lập trình robot")
        res = vl.repair_stt_semantic(raw_stt=text, confidence=0.9, english_evidence=EN_ALTS)
        self.assertFalse(res["needs_clarification"])
        self.assertIn("không dùng Raspberry Pi 4", res["normalized_query"])
        self.assertIn("PLC", res["normalized_query"])
        self.assertIn("robot", res["normalized_query"])
        self.assertNotIn("Blackberry", res["normalized_query"])

    # --- explicit phone bypass (no secondary, stays phone) ---
    def test_explicit_phone_blackberry_stays_phone(self):
        text = "em dùng BlackBerry Passport điện thoại để nhắn tin"
        res = vl.repair_stt_semantic(raw_stt=text, confidence=0.9)
        self.assertFalse(res["needs_clarification"])
        self.assertIn("blackberry", res["normalized_query"].lower())

    def test_explicit_phone_redmi_android_stays_phone(self):
        text = "cài app trên Redmi Android kết nối PLC"
        res = vl.repair_stt_semantic(raw_stt=text, confidence=0.9)
        self.assertFalse(res["needs_clarification"])
        self.assertIn("redmi", res["normalized_query"].lower())

    # --- existing redmi ambiguity reason preserved ---
    def test_existing_redmi_reason_preserved(self):
        res = vl.repair_stt_semantic(raw_stt="dùng Redmi cho robot và GPIO", confidence=0.9)
        self.assertEqual(res["normalization_reason"], "redmi_robot_tech_ambiguous_clarify")
        self.assertTrue(res["needs_clarification"])

    # --- no extra API outside narrow trigger ---
    def test_normal_packet_no_secondary_and_no_clarify(self):
        text = "em dùng Raspberry Pi 4 và PLC để học cơ điện tử"
        calls = []
        ev, dropped, ran = vl._run_secondary_confirmation_with_guard(
            text,
            {"alternatives": VI_ALTS},
            lambda audio, si: calls.append(si) or EN_ALTS,
            lambda: True,
            b"x",
        )
        self.assertEqual((ev, dropped, ran), (None, False, False))
        self.assertEqual(calls, [])
        res = vl.repair_stt_semantic(raw_stt=text, confidence=0.9)
        self.assertFalse(res["needs_clarification"])
        self.assertNotEqual(res["normalization_reason"], "ambiguous_brand_technical_clarify")

    # --- same audio identity, evidence returned ---
    def test_run_secondary_passes_same_audio_explicitly(self):
        audio = object()
        stt_info = {"alternatives": VI_ALTS, "confidence": 0.94535124}
        seen = []

        def _confirm(audio_data, si):
            seen.append((audio_data, si))
            return EN_ALTS

        ev, dropped, ran = vl._run_secondary_confirmation_with_guard(
            RAW_VI, stt_info, _confirm, lambda: True, audio
        )
        self.assertTrue(ran)
        self.assertFalse(dropped)
        self.assertEqual(ev, EN_ALTS)
        self.assertIs(seen[0][0], audio)
        self.assertIs(seen[0][1], stt_info)

    # --- stale drop after extra API ---
    def test_run_secondary_drops_stale_packet_after_extra_call(self):
        stt_info = {"alternatives": VI_ALTS}
        ev, dropped, ran = vl._run_secondary_confirmation_with_guard(
            RAW_VI, stt_info, lambda audio, si: EN_ALTS, lambda: False, b"x"
        )
        self.assertEqual((ev, dropped, ran), (None, True, True))

    def test_run_secondary_no_call_for_explicit_phone(self):
        calls = []
        ev, dropped, ran = vl._run_secondary_confirmation_with_guard(
            "dùng Redmi Android điều khiển PLC",
            {"alternatives": VI_ALTS},
            lambda audio, si: calls.append(si) or EN_ALTS,
            lambda: True,
            b"x",
        )
        self.assertEqual((ev, dropped, ran), (None, False, False))
        self.assertEqual(calls, [])


    # --- extractor: model tùy chọn, xung đột/board lạ => clarify ---
    def test_extract_accepts_raspberry_pi_without_model(self):
        ev = [{"transcript": "raspberry pi"}, {"transcript": "Raspberry Pi"}]
        self.assertEqual(vl._extract_unique_english_product(ev), "Raspberry Pi")

    def test_extract_conflict_pi4_vs_pi5_is_none(self):
        ev = [{"transcript": "Raspberry Pi 4"}, {"transcript": "Raspberry Pi 5"}]
        self.assertIsNone(vl._extract_unique_english_product(ev))

    def test_extract_rejects_other_board_instead_of_false_unique(self):
        ev = [{"transcript": "Raspberry Pi 4"}, {"transcript": "Arduino Uno board"}]
        self.assertIsNone(vl._extract_unique_english_product(ev))

    def test_reported_confidence_accepts_real_score_only(self):
        self.assertEqual(vl._reported_english_confidence(EN_ALTS), 0.64903641)
        self.assertEqual(vl._reported_english_confidence([{"confidence": True}]), 0.0)
        self.assertEqual(vl._reported_english_confidence([{"confidence": float("nan")}]), 0.0)
        self.assertEqual(vl._reported_english_confidence(None), 0.0)

    def test_multiple_ambiguous_brands_clarify(self):
        text = "em dùng Blackberry passport và Redmi cho robot với PLC"
        res = vl.repair_stt_semantic(raw_stt=text, confidence=0.9, english_evidence=EN_ALTS)
        self.assertTrue(res["needs_clarification"])
        self.assertEqual(res["normalization_reason"], "ambiguous_brand_technical_clarify")
        self.assertEqual(res["normalized_query"], text)

    def test_negated_phone_is_not_phone_context_and_negation_kept(self):
        text = "em không phải điện thoại mà dùng Blackberry passport với PLC"
        self.assertTrue(vl._narrow_bilingual_trigger(text))
        res = vl.repair_stt_semantic(raw_stt=text, confidence=0.9, english_evidence=EN_ALTS)
        self.assertFalse(res["needs_clarification"])
        self.assertIn("không phải điện thoại", res["normalized_query"])
        self.assertIn("Raspberry Pi 4", res["normalized_query"])

    def test_redmi_guard_recovers_with_valid_english_evidence(self):
        text = "dùng Redmi cho robot và GPIO"
        res = vl.repair_stt_semantic(raw_stt=text, confidence=0.9, english_evidence=EN_ALTS)
        self.assertFalse(res["needs_clarification"])
        self.assertEqual(res["normalization_reason"], "bilingual_product_confirmation")
        self.assertEqual(res["normalized_query"], "dùng Raspberry Pi 4 cho robot và GPIO")
        self.assertEqual(res["normalization_confidence"], 0.64903641)

    def test_en_evidence_without_confidence_stays_zero_not_faked(self):
        ev = [{"transcript": "Indian Raspberry Pi 4 TLC"}, {"transcript": "Raspberry Pi 4"}]
        res = vl.repair_stt_semantic(
            raw_stt=RAW_VI, alternatives=VI_ALTS, confidence=0.94535124, english_evidence=ev
        )
        self.assertEqual(res["normalized_query"], "em dùng Raspberry Pi 4 và PLC để học cơ điện tử")
        self.assertTrue(res["needs_clarification"])
        self.assertEqual(res["ambiguous_term"], "PLC")
        # Không có score en-US hợp lệ => 0.0, không bịa 1.0 và không lấy confidence vi-VN.
        self.assertEqual(res["normalization_confidence"], 0.0)
        self.assertEqual(res["confidence"], 0.94535124)

    # --- real _loop wiring (mock network + camera_server) ---
    def _drive_real_loop(self, transcript, en_transcripts, tokens=None):
        import threading
        from unittest.mock import patch

        import speech_recognition as sr
        import src.camera_server as cs

        seen = {"primary": None, "secondary": None, "languages": [], "published": []}
        packet = sr.AudioData(b"\xe8\x03" * 16000, 16000, 2).get_wav_data()
        listener = vl.WakeWordListener.__new__(vl.WakeWordListener)
        listener.running = True
        listener.recognizer = sr.Recognizer()
        listener.last_input_time = None
        listener._was_busy = False
        listener.last_raw_audio = None
        listener.last_audio_calibration = None
        listener.last_stt_info = None
        listener.last_repair_result = None
        if tokens is not None:
            listener.session_token_callback = lambda: tokens["current"]

        state = {
            "conversation_active": True, "thinking": False, "speaking": False,
            "face_detected": True, "voice_query": "", "voice_query_envelope": None,
        }

        def _pop():
            return packet

        def _publish(query):
            seen["published"].append(query)
            listener.running = False
            return True

        def _phrases(_recognizer, audio):
            seen["primary"] = audio
            return {"alternative": [{"transcript": transcript, "confidence": 0.945}]}

        def _google(_recognizer, audio, language="vi-VN", show_all=True):
            seen["secondary"] = audio
            seen["languages"].append(language)
            if tokens is not None and tokens.get("flip"):
                tokens["current"] = ("session_id", "S2")
                listener.running = False
            return {"alternative": [{"transcript": t, "confidence": 0.6} for t in en_transcripts]}

        with patch.object(cs, "STATE", state), patch.object(
            cs, "STATE_LOCK", threading.Lock()
        ), patch.object(cs, "pop_audio_input", _pop), patch.object(
            cs, "publish_voice_query", _publish
        ), patch.object(vl, "_recognize_google_phrases", _phrases), patch.object(
            sr.Recognizer, "recognize_google", _google
        ):
            listener._loop()
        return seen

    def test_real_loop_enus_uses_same_audio_and_publishes_canonical(self):
        seen = self._drive_real_loop(RAW_VI, [a["transcript"] for a in EN_ALTS])
        self.assertIsNotNone(seen["primary"])
        self.assertIs(seen["secondary"], seen["primary"])
        self.assertEqual(seen["languages"], ["en-US"])
        self.assertEqual(len(seen["published"]), 1)
        payload = seen["published"][0]
        self.assertEqual(str(payload), "em dùng Raspberry Pi 4 và PLC để học cơ điện tử")
        self.assertEqual(getattr(payload, "raw_stt", None), RAW_VI)

    def test_real_loop_stale_after_secondary_drops_publish(self):
        tokens = {"current": ("session_id", "S1"), "flip": True}
        seen = self._drive_real_loop(RAW_VI, [a["transcript"] for a in EN_ALTS], tokens=tokens)
        self.assertIs(seen["secondary"], seen["primary"])
        self.assertEqual(seen["published"], [])

    def test_real_loop_normal_packet_skips_secondary(self):
        seen = self._drive_real_loop(
            "em dùng Raspberry Pi 4 và PLC để học cơ điện tử", ["Raspberry Pi 4"]
        )
        self.assertIsNone(seen["secondary"])
        self.assertEqual(len(seen["published"]), 1)


if __name__ == "__main__":
    unittest.main()
