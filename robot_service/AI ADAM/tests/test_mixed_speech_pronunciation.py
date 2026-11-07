"""Test mixed Việt/Anh: catalog speech_terms + SSML/segment TTS bằng mock, không gọi mạng."""
import asyncio
import os
import time
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

from src.speech_terms import english_speech_text, split_speech_spans
from src.tts_stream import _synthesize_azure_speech, _synthesize_edge_tts, is_valid_mp3
from src.user_affect import VoiceStyle

VALID_MP3 = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 150
VI_VOICE = "vi-VN-NamMinhNeural"
EN_VOICE = "en-US-GuyNeural"


def spans(text):
    return list(split_speech_spans(text))


class SplitSpanTests(unittest.TestCase):
    def test_whole_word_unicode_bounds(self):
        # "áPLC" là một từ tiếng Việt; "camera" không bị CAM cắt vào giữa.
        self.assertEqual(spans("áPLC"), [("vi", "áPLC")])
        self.assertEqual(spans("camera tự động"), [("vi", "camera tự động")])

    def test_canonical_terms_keep_parens_and_model_suffix(self):
        self.assertEqual(spans("(PLC)"), [("en", "(PLC)")])
        self.assertEqual(spans("Raspberry Pi 4"), [("en", "Raspberry Pi 4")])
        self.assertEqual(spans("dùng Redmi"), [("vi", "dùng "), ("en", "Redmi")])

    def test_split_keeps_exact_text_and_no_empty_punctuation_span(self):
        for text in ("PLC GPIO", "(PLC)", "dùng PLC.", "Raspberry Pi 4 và PLC.", "áPLC GPIO"):
            got = spans(text)
            self.assertEqual("".join(chunk for _, chunk in got), text, text)
            for _lang, chunk in got:
                self.assertTrue(chunk.strip(), (text, got))
                self.assertTrue(any(c.isalnum() for c in chunk), (text, got))

    def test_english_letters_spelled_not_vietnamese_reading(self):
        self.assertEqual(english_speech_text("PLC"), "P L C")
        self.assertEqual(english_speech_text("PLC GPIO"), "P L C G P I O")
        self.assertNotIn("Pi En Si", english_speech_text("PLC"))


class _FakeResponse:
    status = 200

    def __init__(self, body):
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def azure_ssml(text, style):
    captured = {}

    def fake_urlopen(req, timeout=None):
        captured["ssml"] = req.data.decode("utf-8")
        return _FakeResponse(VALID_MP3)

    with patch.dict(os.environ, {"AZURE_SPEECH_KEY": "test-key", "AZURE_SPEECH_REGION": "southeastasia"}), patch(
        "urllib.request.urlopen", side_effect=fake_urlopen
    ):
        audio = _synthesize_azure_speech(text, voice_style=style)
    return audio, captured


class AzureSsmlTests(unittest.TestCase):
    def test_single_voice_with_native_ipa_phoneme(self):
        audio, cap = azure_ssml("Cơ điện tử dùng PLC.", VoiceStyle(rate="+0%", pitch="+0Hz"))
        self.assertTrue(is_valid_mp3(audio))
        ssml = cap["ssml"]
        # Một <voice> + một <prosody> cho cả utterance, không đổi sang voice Anh.
        self.assertEqual(ssml.count("<voice "), 1)
        self.assertEqual(ssml.count("<prosody "), 1)
        self.assertIn(VI_VOICE, ssml)
        self.assertNotIn(EN_VOICE, ssml)
        self.assertIn(
            '<phoneme alphabet="ipa" ph="piː ɛl siː">PLC</phoneme>', ssml
        )

    def test_pure_vietnamese_uses_only_vi_voice(self):
        audio, cap = azure_ssml("Xin chào các bạn", VoiceStyle(rate="+0%", pitch="+0Hz"))
        self.assertTrue(is_valid_mp3(audio))
        self.assertEqual(cap["ssml"].count("<voice "), 1)
        self.assertNotIn(EN_VOICE, cap["ssml"])
        self.assertNotIn("<phoneme", cap["ssml"])

    def test_invalid_style_neutralized_to_valid_xml(self):
        injected = '+0%" onload="x & <y>'
        audio, cap = azure_ssml("Cơ điện tử dùng PLC.", VoiceStyle(rate=injected, pitch="+0Hz"))
        self.assertTrue(is_valid_mp3(audio))
        ssml = cap["ssml"]
        self.assertNotIn(injected, ssml)
        self.assertEqual(ssml.count("<voice "), 1)
        self.assertIn(VI_VOICE, ssml)
        self.assertNotIn(EN_VOICE, ssml)
        root = ET.fromstring(ssml)
        rates = [el.get("rate") for el in root.iter() if el.get("rate")]
        pitches = [el.get("pitch") for el in root.iter() if el.get("pitch")]
        volumes = [el.get("volume") for el in root.iter() if el.get("volume")]
        self.assertEqual(len(rates), 1)
        self.assertEqual(rates, ["+0%"])
        self.assertEqual(pitches, ["+0Hz"])
        self.assertEqual(volumes, ["default"])

    def test_injected_text_is_escaped_not_markup(self):
        audio, cap = azure_ssml("PLC <b>&</b>", VoiceStyle(rate="+0%", pitch="+0Hz"))
        self.assertTrue(is_valid_mp3(audio))
        ssml = cap["ssml"]
        self.assertIn("&lt;b&gt;&amp;&lt;/b&gt;", ssml)
        self.assertNotIn("<b>", ssml)
        self.assertIn('<phoneme alphabet="ipa" ph="piː ɛl siː">PLC</phoneme>', ssml)
        ET.fromstring(ssml)  # vẫn là XML hợp lệ


class _FakeCommunicate:
    calls = []
    empty_voices = set()

    def __init__(self, text, voice, rate="+0%", pitch="+0Hz", volume="+100%", **kwargs):
        self.text = text
        self.voice = voice
        self.volume = volume
        _FakeCommunicate.calls.append((text, voice, volume))

    async def stream(self):
        data = b"" if self.voice in _FakeCommunicate.empty_voices else VALID_MP3
        if data:
            yield {"type": "audio", "data": data}


class EdgeMockTests(unittest.TestCase):
    def setUp(self):
        _FakeCommunicate.calls = []
        _FakeCommunicate.empty_voices = set()

    def test_mixed_catalog_term_fails_closed_no_request(self):
        with patch("edge_tts.Communicate", new=_FakeCommunicate):
            audio = _synthesize_edge_tts("Cơ điện tử dùng PLC.")
        self.assertIsNone(audio)
        # Không đổi sang voice Anh, không gửi request sai/partial nào.
        self.assertEqual(_FakeCommunicate.calls, [])

    def test_pure_vietnamese_single_request(self):
        with patch("edge_tts.Communicate", new=_FakeCommunicate):
            audio = _synthesize_edge_tts("Xin chào các bạn")
        self.assertEqual([v for _, v, _ in _FakeCommunicate.calls], [VI_VOICE])
        self.assertEqual(audio, VALID_MP3)

    def test_invalid_audio_fails_whole_segment(self):
        _FakeCommunicate.empty_voices = {VI_VOICE}
        with patch("edge_tts.Communicate", new=_FakeCommunicate), patch(
            "src.tts_stream.EDGE_TTS_MAX_RETRIES", 1
        ):
            audio = _synthesize_edge_tts("Xin chào các bạn")
        self.assertIsNone(audio)
        self.assertEqual(len(_FakeCommunicate.calls), 1)

    def test_timeout_bounded_per_attempt(self):
        class Hanging(_FakeCommunicate):
            async def stream(self):
                await asyncio.sleep(30)
                yield {"type": "audio", "data": VALID_MP3}

        with patch("edge_tts.Communicate", new=Hanging), patch(
            "src.tts_stream.EDGE_TTS_MAX_RETRIES", 2
        ), patch("src.tts_stream.EDGE_TTS_TIMEOUT_PER_ATTEMPT", 0.2):
            started = time.monotonic()
            audio = _synthesize_edge_tts("Xin chào các bạn")
            elapsed = time.monotonic() - started
        self.assertIsNone(audio)
        self.assertEqual(len(Hanging.calls), 2)
        self.assertLess(elapsed, 5.0, "mỗi attempt bị chặn timeout, không chạy hết sleep")

    def test_transient_failure_retries_same_voice_and_neutral_volume(self):
        clock = {"now": 1000.0}

        class _FakeTime:
            @staticmethod
            def monotonic():
                return clock["now"]

            @staticmethod
            def sleep(seconds):
                clock["now"] += seconds

        class TransientFail(_FakeCommunicate):
            async def stream(self):
                if len(TransientFail.calls) == 1 and self.volume == "+0%":
                    raise TimeoutError("transient")
                yield {"type": "audio", "data": VALID_MP3}

        real_wait_for = asyncio.wait_for
        recorded = []

        def recording_wait_for(awaitable, timeout=None):
            recorded.append(timeout)
            return real_wait_for(awaitable, timeout)

        with patch("edge_tts.Communicate", new=TransientFail), patch(
            "src.tts_stream.time", _FakeTime
        ), patch("asyncio.wait_for", new=recording_wait_for), patch(
            "src.tts_stream.EDGE_TTS_MAX_RETRIES", 2
        ), patch("src.tts_stream.EDGE_TTS_TIMEOUT_PER_ATTEMPT", 10.0):
            audio = _synthesize_edge_tts("Xin chào các bạn")
        self.assertEqual(audio, VALID_MP3)
        self.assertEqual([v for _, v, _ in TransientFail.calls], [VI_VOICE, VI_VOICE])
        self.assertEqual([vol for _, _, vol in TransientFail.calls], ["+0%", "+0%"])
        self.assertEqual(recorded, [10.0, 10.0])


if __name__ == "__main__":
    unittest.main()
