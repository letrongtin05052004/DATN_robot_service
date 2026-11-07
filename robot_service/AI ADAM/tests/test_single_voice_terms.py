"""Single Adam voice: catalog terms speak via native IPA <phoneme>, never a
voice switch and never a partial/wrong phrase.

Model suffixes ("Raspberry Pi 4", "STM32 F4", "ESP32 S3") are display-only:
they stay ordinary escaped text OUTSIDE <phoneme>, so every <phoneme ph> is
catalog IPA and the rendered itertext still equals the input exactly.
"""
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

from src.speech_terms import (
    ENGLISH_TERMS,
    ENGLISH_TERM_IPA,
    english_ipa_text,
    lookup_term_ipa,
    render_ipa_text,
    split_speech_spans,
)

_IPA_VALUES = set(ENGLISH_TERM_IPA.values())


class CatalogCoverageTests(unittest.TestCase):
    def test_all_terms_have_ipa(self):
        self.assertEqual(len(ENGLISH_TERMS), 23)
        for term in ENGLISH_TERMS:
            self.assertTrue(ENGLISH_TERM_IPA.get(term), term)
        self.assertEqual(ENGLISH_TERM_IPA["AI"], "eɪ aɪ")
        self.assertEqual(ENGLISH_TERM_IPA["AIoT"], "eɪ aɪ oʊ tiː")

    def test_english_letter_names_not_vietnamese(self):
        # Chữ cái đọc tên tiếng Anh (L = ɛl, C = siː), không đọc tiếng Việt.
        self.assertEqual(english_ipa_text("PLC"), "piː ɛl siː")
        self.assertEqual(lookup_term_ipa("PLC"), "piː ɛl siː")
        self.assertEqual(english_ipa_text("CNC"), "siː ɛn siː")
        self.assertEqual(english_ipa_text("SCADA"), "ˈskɑːdə")
        self.assertIn("ɛl siː", english_ipa_text("PLC"))
        self.assertNotIn("Pi En Si", english_ipa_text("PLC"))
        self.assertNotIn("e lờ", english_ipa_text("PLC"))

    def test_lookup_returns_base_ipa_only(self):
        self.assertEqual(lookup_term_ipa("Raspberry Pi"), "ˈræzbəri paɪ")
        self.assertEqual(english_ipa_text("Arduino"), "ɑːrˈdwiːnoʊ")
        self.assertEqual(english_ipa_text("ESP32"), "iː ɛs piː ˈθɜːrti tuː")
        # Hậu tố model KHÔNG được nhét vào IPA: chỉ trả base catalog.
        self.assertEqual(lookup_term_ipa("Raspberry Pi 4"), "ˈræzbəri paɪ")
        self.assertEqual(lookup_term_ipa("STM32 F4"), "ɛs tiː ɛm ˈθɜːrti tuː")
        self.assertEqual(lookup_term_ipa("ESP32 S3"), "iː ɛs piː ˈθɜːrti tuː")
        for span in ("Raspberry Pi 4", "STM32 F4", "ESP32 S3"):
            value = lookup_term_ipa(span)
            self.assertIsNotNone(value)
            self.assertNotRegex(value, r"[0-9]")

    def test_english_ipa_text_alias_matches_lookup(self):
        # Wrapper tương thích công khai: cùng kết quả với lookup_term_ipa.
        for span in ("PLC", "Raspberry Pi 4", "Kubernetes"):
            self.assertEqual(english_ipa_text(span), lookup_term_ipa(span))

    def test_unknown_or_unsupported_span_has_no_ipa(self):
        self.assertIsNone(lookup_term_ipa("Kubernetes"))
        self.assertIsNone(english_ipa_text("Kubernetes"))
        # Hậu tố không phải model ("Pro", "and") -> fail closed, không IPA.
        self.assertIsNone(lookup_term_ipa("Raspberry Pi Pro"))
        self.assertIsNone(lookup_term_ipa("Raspberry Pi and"))


class RenderTests(unittest.TestCase):
    def test_model_suffix_stays_outside_phoneme(self):
        text = "Dùng Raspberry Pi 4, STM32 F4 và ESP32 S3 cho IoT."
        root = ET.fromstring(f"<r>{render_ipa_text(text)}</r>")
        phonemes = [
            (el.get("alphabet"), el.get("ph"), el.text)
            for el in root.iter()
            if el.tag == "phoneme"
        ]
        self.assertEqual(
            phonemes,
            [
                ("ipa", "ˈræzbəri paɪ", "Raspberry Pi"),
                ("ipa", "ɛs tiː ɛm ˈθɜːrti tuː", "STM32"),
                ("ipa", "iː ɛs piː ˈθɜːrti tuː", "ESP32"),
                ("ipa", "aɪ oʊ tiː", "IoT"),
            ],
        )
        # itertext khớp input, gồm cả hậu tố model nằm ngoài phoneme.
        self.assertEqual("".join(root.itertext()), text)
        # Không ph nào chứa hậu tố số/chữ thô.
        for _, ph, _ in phonemes:
            self.assertIn(ph, _IPA_VALUES)
            self.assertNotRegex(ph, r"[0-9]")
            self.assertNotIn("F4", ph)

    def test_display_unchanged_and_terms_wrapped(self):
        text = "Dùng PLC và CNC nhé."
        root = ET.fromstring(f"<r>{render_ipa_text(text)}</r>")
        phonemes = [
            (el.get("alphabet"), el.get("ph"), el.text)
            for el in root.iter()
            if el.tag == "phoneme"
        ]
        self.assertEqual(
            phonemes,
            [
                ("ipa", "piː ɛl siː", "PLC"),
                ("ipa", "siː ɛn siː", "CNC"),
            ],
        )
        self.assertEqual("".join(root.itertext()), text)

    def test_all_phonemes_are_catalog_ipa(self):
        text = " ".join(ENGLISH_TERMS)
        root = ET.fromstring(f"<r>{render_ipa_text(text)}</r>")
        phs = [el.get("ph") for el in root.iter() if el.tag == "phoneme"]
        self.assertEqual(len(phs), len(ENGLISH_TERMS))
        for ph in phs:
            self.assertIn(ph, _IPA_VALUES)
            self.assertNotRegex(ph, r"[0-9]")

    def test_pure_vietnamese_has_no_phoneme(self):
        text = "Xin chào, đây là tiếng Việt thuần."
        rendered = render_ipa_text(text)
        root = ET.fromstring(f"<r>{rendered}</r>")
        self.assertEqual([el for el in root.iter() if el.tag == "phoneme"], [])
        self.assertEqual("".join(root.itertext()), text)

    def test_arbitrary_text_escaped_not_tags(self):
        rendered = render_ipa_text('PLC <b>&"</b>')
        self.assertNotIn("<b>", rendered)
        self.assertIn("&lt;b&gt;", rendered)
        self.assertIn("&amp;", rendered)
        self.assertIn('<phoneme alphabet="ipa" ph="piː ɛl siː">PLC</phoneme>', rendered)
        root = ET.fromstring(f"<r>{rendered}</r>")
        self.assertEqual("".join(root.itertext()), 'PLC <b>&"</b>')

    def test_render_keeps_split_compatibility(self):
        text = "dùng Redmi và PLC."
        spans = list(split_speech_spans(text))
        self.assertEqual("".join(chunk for _, chunk in spans), text)
        rendered = render_ipa_text(text)
        self.assertIn("Redmi", rendered)
        self.assertIn("PLC", rendered)

    def test_no_partial_when_term_missing_ipa(self):
        # Mọi term trong catalog đều có IPA; nếu catalog lệch, render phải None
        # thay vì bỏ sót/phát thiếu một phần.
        with patch.dict("src.speech_terms.ENGLISH_TERM_IPA", {}, clear=True):
            self.assertIsNone(render_ipa_text("Dùng PLC."))


if __name__ == "__main__":
    unittest.main()
