"""Unit tests for _recognize_google_phrases phrase splitting.

Deterministic PCM (no network): real sr.AudioData built from tone/silence
frames and a fake recognizer that records calls.
"""

import math
import os
import struct
import sys
import unittest

import speech_recognition as sr

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src.voice_listener import _recognize_google_phrases  # noqa: E402

_SR = 16000
_SW = 2
_FRAME_MS = 20
_FRAME_SAMPLES = int(_SR * _FRAME_MS / 1000)


def _speech_frame(amp=3000):
    buf = bytearray()
    for i in range(_FRAME_SAMPLES):
        value = int(amp * math.sin(2.0 * math.pi * 220.0 * i / _SR))
        buf += struct.pack("<h", value)
    return bytes(buf)


_SILENCE_FRAME = b"\x00\x00" * _FRAME_SAMPLES
_SPEECH_FRAME = _speech_frame()


def _audio(*segments):
    """segments: ("s", n) speech frames or ("q", n) silence frames."""
    raw = bytearray()
    for kind, n in segments:
        raw += _SPEECH_FRAME * n if kind == "s" else _SILENCE_FRAME * n
    return sr.AudioData(bytes(raw), _SR, _SW)


class _FakeRecognizer:
    def __init__(self, responder):
        self.calls = []
        self._responder = responder

    def recognize_google(self, audio, language="vi-VN", show_all=False):
        self.calls.append(audio)
        return self._responder(audio, len(self.calls))


def _three_phrase_audio():
    # 4s speech, 0.6s pause, 4s speech, 0.6s pause, 4s speech = 13.2s
    return _audio(("s", 200), ("q", 30), ("s", 200), ("q", 30), ("s", 200))


class TestSingleCallFallbacks(unittest.TestCase):
    def test_short_continuous_uses_single_call(self):
        rec = _FakeRecognizer(lambda a, n: {"alternative": [{"transcript": "ngắn"}]})
        result = _recognize_google_phrases(rec, _audio(("s", 200)))
        self.assertEqual(len(rec.calls), 1)
        self.assertEqual(result["alternative"][0]["transcript"], "ngắn")

    def test_unsupported_sample_rate_uses_single_call(self):
        rec = _FakeRecognizer(lambda a, n: {"alternative": [{"transcript": "x"}]})
        audio = sr.AudioData(_SPEECH_FRAME * 700, 8000, _SW)
        _recognize_google_phrases(rec, audio)
        self.assertEqual(len(rec.calls), 1)

    def test_non_audiodata_uses_single_call(self):
        rec = _FakeRecognizer(lambda a, n: {"alternative": [{"transcript": "x"}]})
        _recognize_google_phrases(rec, object())
        self.assertEqual(len(rec.calls), 1)


class TestPhraseSplit(unittest.TestCase):
    def test_split_order_join_and_byte_coverage(self):
        rec = _FakeRecognizer(
            lambda a, n: {"alternative": [{"transcript": "p%d" % n}], "final": True}
        )
        audio = _three_phrase_audio()
        result = _recognize_google_phrases(rec, audio)
        self.assertEqual(len(rec.calls), 3)
        covered = b"".join(a.get_raw_data() for a in rec.calls)
        self.assertEqual(covered, audio.get_raw_data())
        self.assertEqual(result["alternative"][0]["transcript"], "p1 p2 p3")
        segments = result["segments"]
        self.assertEqual(len(segments), 3)
        self.assertEqual(segments[0]["start_byte"], 0)
        self.assertEqual(segments[-1]["end_byte"], len(audio.get_raw_data()))
        for prev, nxt in zip(segments, segments[1:]):
            self.assertEqual(prev["end_byte"], nxt["start_byte"])

    def test_no_fabricated_confidence(self):
        rec = _FakeRecognizer(lambda a, n: {"alternative": [{"transcript": "p%d" % n}]})
        result = _recognize_google_phrases(rec, _three_phrase_audio())
        for alt in result["alternative"]:
            self.assertNotIn("confidence", alt)

    def test_trailing_silence_not_cut(self):
        rec = _FakeRecognizer(lambda a, n: {"alternative": [{"transcript": "p%d" % n}]})
        # 4s speech, 0.6s pause, 4s speech, 1.5s trailing silence
        audio = _audio(("s", 200), ("q", 30), ("s", 200), ("q", 75))
        result = _recognize_google_phrases(rec, audio)
        self.assertEqual(len(rec.calls), 2)
        covered = b"".join(a.get_raw_data() for a in rec.calls)
        self.assertEqual(covered, audio.get_raw_data())
        self.assertEqual(result["alternative"][0]["transcript"], "p1 p2")
        self.assertEqual(result["segments"][-1]["end_byte"], len(audio.get_raw_data()))

    def test_leading_silence_not_cut(self):
        rec = _FakeRecognizer(lambda a, n: {"alternative": [{"transcript": "p%d" % n}]})
        # 2s leading silence (100 frames), 4s speech (200 frames), 0.6s pause (30 frames), 4s speech (200 frames) = 10.6s
        audio = _audio(("q", 100), ("s", 200), ("q", 30), ("s", 200))
        result = _recognize_google_phrases(rec, audio)
        self.assertEqual(len(rec.calls), 2)
        covered = b"".join(a.get_raw_data() for a in rec.calls)
        self.assertEqual(covered, audio.get_raw_data())
        self.assertEqual(result["alternative"][0]["transcript"], "p1 p2")
        self.assertEqual(result["segments"][0]["start_byte"], 0)
        self.assertEqual(result["segments"][-1]["end_byte"], len(audio.get_raw_data()))


class TestPhraseErrors(unittest.TestCase):
    def test_empty_piece_raises_never_partial(self):
        def responder(a, n):
            if n == 2:
                return {}
            return {"alternative": [{"transcript": "p%d" % n}]}

        rec = _FakeRecognizer(responder)
        with self.assertRaises(sr.UnknownValueError):
            _recognize_google_phrases(rec, _three_phrase_audio())

    def test_empty_alternatives_raises(self):
        def responder(a, n):
            if n == 2:
                return {"alternative": []}
            return {"alternative": [{"transcript": "p%d" % n}]}

        rec = _FakeRecognizer(responder)
        with self.assertRaises(sr.UnknownValueError):
            _recognize_google_phrases(rec, _three_phrase_audio())

    def test_unknown_value_propagates(self):
        def responder(a, n):
            if n == 2:
                raise sr.UnknownValueError("no speech")
            return {"alternative": [{"transcript": "p%d" % n}]}

        rec = _FakeRecognizer(responder)
        with self.assertRaises(sr.UnknownValueError):
            _recognize_google_phrases(rec, _three_phrase_audio())

    def test_request_error_propagates(self):
        def responder(a, n):
            if n == 3:
                raise sr.RequestError("boom")
            return {"alternative": [{"transcript": "p%d" % n}]}

        rec = _FakeRecognizer(responder)
        with self.assertRaises(sr.RequestError):
            _recognize_google_phrases(rec, _three_phrase_audio())


class TestPhraseAlternatives(unittest.TestCase):
    def test_negation_variant_preserved_not_cartesian(self):
        def responder(a, n):
            if n == 2:
                return {
                    "alternative": [
                        {"transcript": "bật đèn"},
                        {"transcript": "không bật đèn"},
                    ]
                }
            return {"alternative": [{"transcript": "p%d" % n}]}

        rec = _FakeRecognizer(responder)
        result = _recognize_google_phrases(rec, _three_phrase_audio())
        texts = [alt.get("transcript", "") for alt in result["alternative"]]
        self.assertEqual(texts[0], "p1 bật đèn p3")
        self.assertIn("p1 không bật đèn p3", texts)
        self.assertEqual(len(texts), 2)


if __name__ == "__main__":
    unittest.main()
