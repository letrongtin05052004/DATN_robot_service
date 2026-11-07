import os
import re
import unittest
import urllib.error
from types import SimpleNamespace
from unittest.mock import patch, MagicMock
from src.tts_stream import download_tts, RealtimeSentenceTTS, _build_azure_ssml, _synthesize_edge_tts
from src.user_affect import get_voice_style, VoiceStyle, CANONICAL_AFFECTS

FAKE_MP3 = b"ID3" + bytes(150)


def _fake_response(data=FAKE_MP3, status=200):
    resp = MagicMock()
    resp.status = status
    resp.getcode.return_value = status
    resp.read.return_value = data
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


class MockCommunicate:
    calls = []

    def __init__(self, text, voice, rate="+0%", volume="+100%", pitch="+0Hz", **kwargs):
        self.text = text
        self.voice = voice
        self.rate = rate
        self.volume = volume
        self.pitch = pitch
        self.kwargs = kwargs
        MockCommunicate.calls.append({
            "text": text,
            "voice": voice,
            "rate": rate,
            "volume": volume,
            "pitch": pitch,
        })

    async def stream(self):
        # Yield fake valid MP3 audio chunk with ID3 header (>100 bytes)
        yield {"type": "audio", "data": b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 150}


class AffectTTSTests(unittest.TestCase):
    def setUp(self):
        MockCommunicate.calls.clear()

    @patch("edge_tts.Communicate", new=MockCommunicate)
    def test_download_tts_with_explicit_voice_style(self):
        style = VoiceStyle(rate="+6%", pitch="+3Hz", volume="+100%")
        audio = download_tts("Xin chào các bạn", voice_style=style)
        self.assertIsNotNone(audio)
        self.assertEqual(len(MockCommunicate.calls), 1)
        call = MockCommunicate.calls[0]
        self.assertEqual(call["voice"], "vi-VN-NamMinhNeural")
        self.assertEqual(call["rate"], "+6%")
        self.assertEqual(call["pitch"], "+3Hz")
        self.assertEqual(call["volume"], "+0%")

    @patch("edge_tts.Communicate", new=MockCommunicate)
    def test_download_tts_with_affect_name(self):
        audio = download_tts("Tôi rất buồn", affect="sad")
        self.assertIsNotNone(audio)
        self.assertEqual(len(MockCommunicate.calls), 1)
        call = MockCommunicate.calls[0]
        self.assertEqual(call["rate"], "-18%")
        self.assertEqual(call["pitch"], "-10Hz")

    @patch("edge_tts.Communicate", new=MockCommunicate)
    def test_download_tts_legacy_default_fallback(self):
        audio = download_tts("Câu hỏi bình thường")
        self.assertIsNotNone(audio)
        self.assertEqual(len(MockCommunicate.calls), 1)
        call = MockCommunicate.calls[0]
        self.assertEqual(call["rate"], "+0%")
        self.assertEqual(call["pitch"], "+0Hz")
        self.assertEqual(call["volume"], "+0%")

    @patch("edge_tts.Communicate", new=MockCommunicate)
    def test_realtime_sentence_tts_carries_voice_style(self):
        received = []
        tts = RealtimeSentenceTTS(
            on_chunk_callback=received.append,
            affect="happy"
        )
        tts.feed("Dạ tuyệt vời quá ạ. ")
        tts.finalize()
        self.assertGreater(len(received), 0)
        self.assertEqual(len(MockCommunicate.calls), 1)
        self.assertEqual(MockCommunicate.calls[0]["rate"], "+16%")

    def test_edge_tts_failure_returns_none_and_never_falls_back(self):
        with patch("src.tts_stream._synthesize_edge_tts", return_value=None):
            audio, meta = download_tts("Câu hỏi khi Edge TTS lỗi", return_meta=True)
            self.assertIsNone(audio)
            self.assertIsNone(meta["provider"])
            self.assertEqual(meta["status"], "failed")
            self.assertEqual(meta["size"], 0)


    @patch("edge_tts.Communicate", new=MockCommunicate)
    def test_all_affects_same_sentence_single_voice_neutral_volume_no_state_leak(self):
        sentence = "Xin chào các bạn, hôm nay trời đẹp"
        for affect in CANONICAL_AFFECTS:
            with self.subTest(affect=affect):
                MockCommunicate.calls.clear()
                expected = get_voice_style(affect)
                audio = download_tts(sentence, affect=affect, lang="en")
                self.assertIsNotNone(audio)
                self.assertEqual(len(MockCommunicate.calls), 1)
                call = MockCommunicate.calls[0]
                self.assertEqual(call["voice"], "vi-VN-NamMinhNeural")
                self.assertEqual(call["volume"], "+0%")
                self.assertEqual(call["rate"], expected.rate)
                self.assertEqual(call["pitch"], expected.pitch)
        MockCommunicate.calls.clear()
        self.assertIsNotNone(download_tts(sentence, affect="happy"))
        self.assertIsNotNone(download_tts(sentence))
        self.assertEqual(len(MockCommunicate.calls), 2)
        self.assertEqual(MockCommunicate.calls[0]["rate"], "+16%")
        self.assertEqual(MockCommunicate.calls[0]["pitch"], "+12Hz")
        self.assertEqual(MockCommunicate.calls[1]["rate"], "+0%")
        self.assertEqual(MockCommunicate.calls[1]["pitch"], "+0Hz")
        self.assertEqual(MockCommunicate.calls[1]["volume"], "+0%")
        self.assertEqual(MockCommunicate.calls[1]["voice"], "vi-VN-NamMinhNeural")

    def test_custom_extreme_and_malformed_clamped_neutral_at_both_adapters(self):
        sentence = "Xin chào các bạn, hôm nay trời đẹp"
        cases = [
            ("extreme", SimpleNamespace(rate="+999%", pitch="-999Hz", volume="+100%", voice="en-US-GuyNeural", voice_name="vi-VN-HoaiMyNeural"), "+16%", "-10Hz"),
            ("wrong_types", SimpleNamespace(rate=123, pitch=["-4Hz"], volume="+100%"), "+0%", "+0Hz"),
            ("markup", SimpleNamespace(rate="<rate>+999%</rate>", pitch="<pitch>-999Hz</pitch>", volume="loud"), "+0%", "+0Hz"),
            ("very_long", SimpleNamespace(rate="+999%" * 1000, pitch="-999Hz" * 1000, volume="+999%"), "+0%", "+0Hz"),
        ]
        for name, style, exp_rate, exp_pitch in cases:
            with self.subTest(case=name, adapter="edge"):
                MockCommunicate.calls.clear()
                with patch("edge_tts.Communicate", new=MockCommunicate):
                    audio = _synthesize_edge_tts(sentence, voice_style=style)
                self.assertIsNotNone(audio)
                self.assertEqual(len(MockCommunicate.calls), 1)
                call = MockCommunicate.calls[0]
                self.assertEqual(call["voice"], "vi-VN-NamMinhNeural")
                self.assertEqual(call["volume"], "+0%")
                self.assertEqual(call["rate"], exp_rate)
                self.assertEqual(call["pitch"], exp_pitch)
            with self.subTest(case=name, adapter="azure"):
                ssml = _build_azure_ssml(sentence, style)
                self.assertIsNotNone(ssml)
                self.assertEqual(ssml.count("<voice "), 1)
                self.assertIn('name="vi-VN-NamMinhNeural"', ssml)
                self.assertIn('volume="default"', ssml)
                self.assertIn(f'rate="{exp_rate}"', ssml)
                self.assertIn(f'pitch="{exp_pitch}"', ssml)

    @patch("edge_tts.Communicate", new=MockCommunicate)
    def test_v2_golden_pairs_survive_both_adapters_without_clamp(self):
        sentence = "Xin chào các bạn, hôm nay trời đẹp"
        golden = [("happy", "+16%", "+12Hz"), ("sad", "-18%", "-10Hz"), ("surprise", "+4%", "+22Hz")]
        for name, exp_rate, exp_pitch in golden:
            style = VoiceStyle(rate=exp_rate, pitch=exp_pitch, volume="+100%")
            with self.subTest(name=name, adapter="edge"):
                MockCommunicate.calls.clear()
                audio = _synthesize_edge_tts(sentence, voice_style=style)
                self.assertIsNotNone(audio)
                self.assertEqual(len(MockCommunicate.calls), 1)
                call = MockCommunicate.calls[0]
                self.assertEqual(call["voice"], "vi-VN-NamMinhNeural")
                self.assertEqual(call["volume"], "+0%")
                self.assertEqual(call["rate"], exp_rate)
                self.assertEqual(call["pitch"], exp_pitch)
            with self.subTest(name=name, adapter="azure"):
                ssml = _build_azure_ssml(sentence, style)
                self.assertIsNotNone(ssml)
                self.assertEqual(ssml.count("<voice "), 1)
                self.assertIn('name="vi-VN-NamMinhNeural"', ssml)
                self.assertIn('volume="default"', ssml)
                self.assertIn(f'rate="{exp_rate}"', ssml)
                self.assertIn(f'pitch="{exp_pitch}"', ssml)

    @patch.dict(os.environ, {"AZURE_SPEECH_KEY": "test-key", "AZURE_SPEECH_REGION": "eastus"}, clear=False)
    def test_v2_golden_pairs_survive_both_fallback_directions(self):
        sentence = "Xin chào các bạn, hôm nay trời đẹp"
        golden = [("happy", "+16%", "+12Hz"), ("sad", "-18%", "-10Hz"), ("surprise", "+4%", "+22Hz")]

        def edge_params(call):
            return (call["voice"], call["rate"], call["pitch"], call["volume"])

        def azure_params(ssml):
            return (
                re.search(r'<voice name="([^"]+)"', ssml).group(1),
                re.search(r'rate="([^"]+)"', ssml).group(1),
                re.search(r'pitch="([^"]+)"', ssml).group(1),
                re.search(r'volume="([^"]+)"', ssml).group(1),
            )

        class FailingCommunicate:
            def __init__(self, *args, **kwargs):
                MockCommunicate.calls.append({
                    "voice": args[1] if len(args) > 1 else kwargs.get("voice"),
                    "rate": kwargs.get("rate"),
                    "pitch": kwargs.get("pitch"),
                    "volume": kwargs.get("volume"),
                })
            async def stream(self):
                yield {"type": "audio", "data": b"not-a-valid-mp3"}

        for affect, exp_rate, exp_pitch in golden:
            style = get_voice_style(affect)
            with self.subTest(affect=affect, direction="azure_to_edge"):
                MockCommunicate.calls.clear()
                requests = []
                def fail_urlopen(req, timeout=None):
                    requests.append(req)
                    raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", None, None)
                with patch("src.tts_stream.urllib.request.urlopen", side_effect=fail_urlopen) as urlopen_mock, patch("edge_tts.Communicate", new=MockCommunicate):
                    audio = download_tts(sentence, provider="azure_speech", voice_style=style, allow_fallback=True)
                self.assertIsNotNone(audio)
                self.assertEqual(urlopen_mock.call_count, 1)
                self.assertEqual(len(requests), 1)
                self.assertEqual(len(MockCommunicate.calls), 1)
                self.assertEqual(edge_params(MockCommunicate.calls[0]), ("vi-VN-NamMinhNeural", exp_rate, exp_pitch, "+0%"))
                self.assertEqual(azure_params(requests[0].data.decode("utf-8")), ("vi-VN-NamMinhNeural", exp_rate, exp_pitch, "default"))
            with self.subTest(affect=affect, direction="edge_to_azure"):
                MockCommunicate.calls.clear()
                requests = []
                def ok_urlopen(req, timeout=None):
                    requests.append(req)
                    return _fake_response()
                with patch("src.tts_stream.EDGE_TTS_MAX_RETRIES", 1), patch("src.tts_stream.time.sleep") as sleep_mock, patch("edge_tts.Communicate", new=FailingCommunicate), patch("src.tts_stream.urllib.request.urlopen", side_effect=ok_urlopen) as urlopen_mock:
                    audio = download_tts(sentence, provider="edge_tts", voice_style=style, allow_fallback=True)
                self.assertEqual(audio, FAKE_MP3)
                self.assertEqual(sleep_mock.call_count, 0)
                self.assertEqual(urlopen_mock.call_count, 1)
                self.assertEqual(len(MockCommunicate.calls), 1)
                self.assertEqual(edge_params(MockCommunicate.calls[0]), ("vi-VN-NamMinhNeural", exp_rate, exp_pitch, "+0%"))
                self.assertEqual(azure_params(requests[0].data.decode("utf-8")), ("vi-VN-NamMinhNeural", exp_rate, exp_pitch, "default"))

    def test_azure_ssml_single_voice_and_escaped_injection(self):
        text = 'Xin chào </voice><voice name="other"> các bạn'
        ssml = _build_azure_ssml(text, VoiceStyle(rate="+6%", pitch="+3Hz", volume="+100%"))
        self.assertIsNotNone(ssml)
        self.assertEqual(ssml.count("<voice "), 1)
        self.assertEqual(ssml.count("</voice>"), 1)
        self.assertIn('<voice name="vi-VN-NamMinhNeural">', ssml)
        self.assertIn('volume="default"', ssml)
        self.assertIn("&lt;/voice&gt;", ssml)
        self.assertNotIn('</voice><voice name="other">', ssml)

    @patch.dict(os.environ, {"AZURE_SPEECH_KEY": "test-key", "AZURE_SPEECH_REGION": "eastus"}, clear=False)
    def test_native_timing_captures_same_single_voice_ssml(self):
        sentence = "Xin chào các bạn, hôm nay trời đẹp"
        style = VoiceStyle(rate="+999%", pitch="-999Hz", volume="+100%")
        with patch("src.tts_stream.synthesize_timed", return_value=(FAKE_MP3, {"words": []}, None)) as timed:
            audio, meta = download_tts(sentence, provider="azure_speech", voice_style=style, with_timing=True, return_meta=True)
        self.assertEqual(audio, FAKE_MP3)
        self.assertEqual(meta["provider"], "azure_speech")
        self.assertEqual(meta["voice"], "vi-VN-NamMinhNeural")
        self.assertEqual(timed.call_count, 1)
        ssml = timed.call_args.args[2]
        self.assertEqual(ssml.count("<voice "), 1)
        self.assertIn('name="vi-VN-NamMinhNeural"', ssml)
        self.assertIn('volume="default"', ssml)
        self.assertIn('rate="+16%"', ssml)
        self.assertIn('pitch="-10Hz"', ssml)

    @patch.dict(os.environ, {"AZURE_SPEECH_KEY": "test-key", "AZURE_SPEECH_REGION": "eastus"}, clear=False)
    def test_fallback_azure_http400_no_rest_retry_to_edge_uses_single_voice(self):
        sentence = "Xin chào các bạn, hôm nay trời đẹp"
        style = VoiceStyle(rate="+999%", pitch="-999Hz", volume="+100%")
        requests = []
        def fail_urlopen(req, timeout=None):
            requests.append(req)
            raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", None, None)
        with patch("src.tts_stream.urllib.request.urlopen", side_effect=fail_urlopen) as urlopen_mock, patch("edge_tts.Communicate", new=MockCommunicate):
            audio = download_tts(sentence, provider="azure_speech", voice_style=style, allow_fallback=True)
        self.assertIsNotNone(audio)
        self.assertEqual(urlopen_mock.call_count, 1)
        self.assertEqual(len(requests), 1)
        ssml = requests[0].data.decode("utf-8")
        self.assertEqual(ssml.count("<voice "), 1)
        self.assertIn('name="vi-VN-NamMinhNeural"', ssml)
        self.assertIn('volume="default"', ssml)
        self.assertIn('rate="+16%"', ssml)
        self.assertIn('pitch="-10Hz"', ssml)
        self.assertEqual(len(MockCommunicate.calls), 1)
        call = MockCommunicate.calls[0]
        self.assertEqual(call["voice"], "vi-VN-NamMinhNeural")
        self.assertEqual(call["volume"], "+0%")
        self.assertEqual(call["rate"], "+16%")
        self.assertEqual(call["pitch"], "-10Hz")

    @patch.dict(os.environ, {"AZURE_SPEECH_KEY": "test-key", "AZURE_SPEECH_REGION": "eastus"}, clear=False)
    def test_fallback_edge_retry_once_then_azure_uses_same_single_voice_and_clamped_params(self):
        sentence = "Xin chào các bạn, hôm nay trời đẹp"
        style = VoiceStyle(rate="+999%", pitch="-999Hz", volume="+100%")
        class FailingCommunicate:
            def __init__(self, *args, **kwargs):
                MockCommunicate.calls.append({
                    "voice": args[1] if len(args) > 1 else kwargs.get("voice"),
                    "rate": kwargs.get("rate"),
                    "pitch": kwargs.get("pitch"),
                    "volume": kwargs.get("volume"),
                })
            async def stream(self):
                yield {"type": "audio", "data": b"not-a-valid-mp3"}
        requests = []
        def ok_urlopen(req, timeout=None):
            requests.append(req)
            return _fake_response()
        with patch("src.tts_stream.EDGE_TTS_MAX_RETRIES", 1), patch("src.tts_stream.time.sleep") as sleep_mock, patch("edge_tts.Communicate", new=FailingCommunicate), patch("src.tts_stream.urllib.request.urlopen", side_effect=ok_urlopen) as urlopen_mock:
            audio = download_tts(sentence, provider="edge_tts", voice_style=style, allow_fallback=True)
        self.assertEqual(audio, FAKE_MP3)
        self.assertEqual(sleep_mock.call_count, 0)
        self.assertEqual(len(MockCommunicate.calls), 1)
        edge_call = MockCommunicate.calls[0]
        self.assertEqual(edge_call["voice"], "vi-VN-NamMinhNeural")
        self.assertEqual(edge_call["volume"], "+0%")
        self.assertEqual(edge_call["rate"], "+16%")
        self.assertEqual(edge_call["pitch"], "-10Hz")
        self.assertEqual(urlopen_mock.call_count, 1)
        ssml = requests[0].data.decode("utf-8")
        self.assertEqual(ssml.count("<voice "), 1)
        self.assertIn('name="vi-VN-NamMinhNeural"', ssml)
        self.assertIn('volume="default"', ssml)
        self.assertIn('rate="+16%"', ssml)
        self.assertIn('pitch="-10Hz"', ssml)

if __name__ == "__main__":
    unittest.main()

