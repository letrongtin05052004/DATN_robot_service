"""Tests for native Azure timing helper."""
import hashlib
import sys
import threading
import unittest
from datetime import timedelta
from unittest.mock import MagicMock, patch

from src import speech_timeline as st
from src.tts_stream import normalize_tts_text


class FakeWordBoundaryEvent:
    def __init__(self, text, audio_offset_ticks):
        self.text = text
        self.audio_offset = audio_offset_ticks  # 100ns ticks


class FakeVisemeEvent:
    def __init__(self, viseme_id, audio_offset_ticks):
        self.viseme_id = viseme_id
        self.audio_offset = audio_offset_ticks


class FakeResult:
    def __init__(self, reason, audio_data=b'', audio_duration=None, cancellation_details=None):
        self.reason = reason
        self.audio_data = audio_data
        self.audio_duration = audio_duration
        self.cancellation_details = cancellation_details


class FakeCancellationDetails:
    def __init__(self, reason, error_details=''):
        self.reason = reason
        self.error_details = error_details


class FakeSynthesizer:
    def __init__(self):
        self.synthesis_word_boundary = FakeSignal()
        self.viseme_received = FakeSignal()
        self.synthesis_completed = FakeSignal()
        self.synthesis_canceled = FakeSignal()
        self.stopped = False

    def speak_ssml_async(self, ssml):
        pass

    def stop_speaking_async(self):
        self.stopped = True


class FakeSignal:
    def __init__(self):
        self.handlers = []

    def connect(self, handler):
        self.handlers.append(handler)

    def emit(self, event):
        for handler in self.handlers:
            handler(event)


class TestNativeTiming(unittest.TestCase):
    def setUp(self):
        self.display_text = "Xin chào Adam, IUH và X10.01"
        self.spoken_text = normalize_tts_text(self.display_text)
        self.ssml = "<speak version='1.0' xml:lang='vi-VN'><voice name='vi-VN-NamMinhNeural'>" + self.spoken_text + "</voice></speak>"
        self.key = 'fake_key'
        self.region = 'eastus'

    def _fake_sdk_module(self):
        sdk = MagicMock()
        sdk.SpeechConfig = MagicMock()
        sdk.SpeechSynthesisOutputFormat = MagicMock()
        sdk.SpeechSynthesisOutputFormat.Audio16Khz128KBitRateMonoMp3 = 'mp3'
        sdk.PropertyId = MagicMock()
        sdk.PropertyId.SpeechServiceResponse_RequestWordBoundary = 'word_boundary'
        sdk.SpeechSynthesizer = MagicMock()
        sdk.ResultReason = MagicMock()
        sdk.ResultReason.SynthesizingAudioCompleted = 'completed'
        sdk.ResultReason.Canceled = 'canceled'
        sdk.CancellationReason = MagicMock()
        sdk.CancellationReason.Error = 'error'
        return sdk

    def test_build_timeline_rejects_beyond_duration_after_collapse(self):
        display_text = "Adam"
        spoken_text = normalize_tts_text(display_text)
        audio = b'fakeaudio'
        duration_ms = 1000.0
        # Raw events: A at 0ms, Đam at 1001ms (beyond duration)
        words = [
            {'text': 'A', 'offset_ms': 0.0},
            {'text': 'Đam', 'offset_ms': 1001.0}
        ]
        visemes = [
            {'id': 0, 'offset_ms': 0.0},
            {'id': 1, 'offset_ms': 1001.0}
        ]
        result = st.build_timeline(display_text, spoken_text, words, visemes, duration_ms, audio)
        self.assertIsNone(result)

        # Both within duration should succeed and collapse to one row
        words[1]['offset_ms'] = 999.0
        visemes[1]['offset_ms'] = 999.0
        result = st.build_timeline(display_text, spoken_text, words, visemes, duration_ms, audio)
        self.assertIsNotNone(result)
        self.assertEqual(len(result['words']), 1)
        self.assertEqual(result['words'][0]['end'], len(display_text.encode('utf-16-le')) // 2)

        # Bool duration fails closed
        result = st.build_timeline(display_text, spoken_text, words, visemes, True, audio)
        self.assertIsNone(result)

        # Huge duration fails closed
        result = st.build_timeline(display_text, spoken_text, words, visemes, 300001.0, audio)
        self.assertIsNone(result)

        # Raw offset beyond duration fails closed
        words[1]['offset_ms'] = 1001.0
        visemes[1]['offset_ms'] = 1001.0
        result = st.build_timeline(display_text, spoken_text, words, visemes, duration_ms, audio)
        self.assertIsNone(result)

    def test_synthesize_timed_success(self):
        sdk = self._fake_sdk_module()
        fake_synth = FakeSynthesizer()
        sdk.SpeechSynthesizer.return_value = fake_synth
        # Simulate events after speak_ssml_async using normalized spoken text tokens
        def speak_side_effect(ssml):
            # Tokens from self.spoken_text (normalized): "Xin chào A Đam, Ai U Hát và ích mười chấm không một"
            fake_synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('Xin', 0))
            fake_synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('chào', 100000))
            fake_synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('A', 200000))
            fake_synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('Đam', 300000))
            fake_synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('Ai', 400000))
            fake_synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('U', 500000))
            fake_synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('Hát', 600000))
            fake_synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('và', 700000))
            fake_synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('ích', 800000))
            fake_synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('mười', 900000))
            fake_synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('chấm', 1000000))
            fake_synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('không', 1100000))
            fake_synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('một', 1200000))
            fake_synth.viseme_received.emit(FakeVisemeEvent(0, 0))
            fake_synth.viseme_received.emit(FakeVisemeEvent(1, 100000))
            fake_synth.viseme_received.emit(FakeVisemeEvent(2, 200000))
            result = FakeResult('completed', audio_data=b'audio', audio_duration=timedelta(seconds=1))
            fake_synth.synthesis_completed.emit(MagicMock(result=result))
        fake_synth.speak_ssml_async = MagicMock(side_effect=speak_side_effect)
        with patch.dict('sys.modules', {'azure.cognitiveservices.speech': sdk}):
            audio, timing, reason = st.synthesize_timed(
                self.display_text, self.spoken_text, self.ssml, self.key, self.region, timeout=2.0
            )
        self.assertEqual(reason, 'ok')
        self.assertEqual(audio, b'audio')
        self.assertIsNotNone(timing)
        self.assertEqual(timing['version'], 1)
        self.assertEqual(timing['source'], 'azure')
        self.assertEqual(len(timing['words']), 6)
        self.assertEqual(len(timing['visemes']), 3)
        self.assertEqual(timing['duration_ms'], 1000.0)
        self.assertEqual(timing['audio_sha256'], hashlib.sha256(b'audio').hexdigest())

    def test_synthesize_timed_timeout(self):
        sdk = self._fake_sdk_module()
        fake_synth = FakeSynthesizer()
        sdk.SpeechSynthesizer.return_value = fake_synth
        # No events, so wait times out
        with patch.dict('sys.modules', {'azure.cognitiveservices.speech': sdk}):
            audio, timing, reason = st.synthesize_timed(
                self.display_text, self.spoken_text, self.ssml, self.key, self.region, timeout=0.1
            )
        self.assertEqual(reason, 'timeout')
        self.assertEqual(audio, b'')
        self.assertIsNone(timing)
        self.assertTrue(fake_synth.stopped)

    def test_synthesize_timed_canceled(self):
        sdk = self._fake_sdk_module()
        fake_synth = FakeSynthesizer()
        sdk.SpeechSynthesizer.return_value = fake_synth
        def speak_side_effect(ssml):
            result = FakeResult('canceled', cancellation_details=FakeCancellationDetails('error', 'bad'))
            fake_synth.synthesis_canceled.emit(MagicMock(result=result))
        fake_synth.speak_ssml_async = MagicMock(side_effect=speak_side_effect)
        with patch.dict('sys.modules', {'azure.cognitiveservices.speech': sdk}):
            audio, timing, reason = st.synthesize_timed(
                self.display_text, self.spoken_text, self.ssml, self.key, self.region, timeout=2.0
            )
        self.assertIn('canceled', reason)
        self.assertEqual(audio, b'')
        self.assertIsNone(timing)

    def test_validate_timing_valid(self):
        timing = {
            'version': 1,
            'source': 'azure',
            'words': [
                {'offset_ms': 0.0, 'end': 3, 'text': 'Xin'},
                {'offset_ms': 100.0, 'end': 8, 'text': 'chào'}
            ],
            'visemes': [
                {'offset_ms': 0.0, 'id': 0},
                {'offset_ms': 50.0, 'id': 1}
            ],
            'duration_ms': 200.0,
            'audio_sha256': 'a' * 64
        }
        normalized = st.validate_timing(timing, self.display_text)
        self.assertIsNotNone(normalized)
        self.assertEqual(normalized['words'][0]['offset_ms'], 0.0)

    def test_validate_timing_invalid(self):
        # Missing words
        timing = {
            'version': 1,
            'source': 'azure',
            'words': [],
            'visemes': [{'offset_ms': 0.0, 'id': 0}],
            'duration_ms': 100.0,
            'audio_sha256': 'a' * 64
        }
        self.assertIsNone(st.validate_timing(timing, self.display_text))
        # Negative offset
        timing['words'] = [{'offset_ms': -1.0, 'end': 3, 'text': 'Xin'}]
        self.assertIsNone(st.validate_timing(timing, self.display_text))
        # Unordered
        timing['words'] = [
            {'offset_ms': 100.0, 'end': 3, 'text': 'Xin'},
            {'offset_ms': 50.0, 'end': 8, 'text': 'chào'}
        ]
        self.assertIsNone(st.validate_timing(timing, self.display_text))
        # Bool offset
        timing['words'] = [{'offset_ms': True, 'end': 3, 'text': 'Xin'}]
        self.assertIsNone(st.validate_timing(timing, self.display_text))
        # Non-finite offset
        timing['words'] = [{'offset_ms': float('inf'), 'end': 3, 'text': 'Xin'}]
        self.assertIsNone(st.validate_timing(timing, self.display_text))
        # String offset
        timing['words'] = [{'offset_ms': '0', 'end': 3, 'text': 'Xin'}]
        self.assertIsNone(st.validate_timing(timing, self.display_text))
        # Surrogate split end
        timing['words'] = [{'offset_ms': 0.0, 'end': 1, 'text': 'X'}]
        self.assertIsNone(st.validate_timing(timing, '😀'))
        # Lowercase hash required
        timing = {
            'version': 1,
            'source': 'azure',
            'words': [{'offset_ms': 0.0, 'end': 3, 'text': 'Xin'}],
            'visemes': [{'offset_ms': 0.0, 'id': 0}],
            'duration_ms': 100.0,
            'audio_sha256': 'A' * 64
        }
        self.assertIsNone(st.validate_timing(timing, self.display_text))
        # Container not dict
        self.assertIsNone(st.validate_timing([], self.display_text))
        # Unicode text with correct end
        timing = {
            'version': 1,
            'source': 'azure',
            'words': [{'offset_ms': 0.0, 'end': 2, 'text': 'Xin'}],
            'visemes': [{'offset_ms': 0.0, 'id': 0}],
            'duration_ms': 100.0,
            'audio_sha256': 'a' * 64
        }
        self.assertIsNotNone(st.validate_timing(timing, 'Xin chào'))
        # Repeated word end collapse
        timing = {
            'version': 1,
            'source': 'azure',
            'words': [
                {'offset_ms': 0.0, 'end': 3, 'text': 'Xin'},
                {'offset_ms': 100.0, 'end': 3, 'text': 'Xin'}
            ],
            'visemes': [{'offset_ms': 0.0, 'id': 0}],
            'duration_ms': 200.0,
            'audio_sha256': 'a' * 64
        }
        self.assertIsNone(st.validate_timing(timing, self.display_text))
        # Version bool invalid
        timing = {
            'version': True,
            'source': 'azure',
            'words': [{'offset_ms': 0.0, 'end': 3, 'text': 'Xin'}],
            'visemes': [{'offset_ms': 0.0, 'id': 0}],
            'duration_ms': 100.0,
            'audio_sha256': 'a' * 64
        }
        self.assertIsNone(st.validate_timing(timing, self.display_text))
        # Hash zero valid
        timing = {
            'version': 1,
            'source': 'azure',
            'words': [{'offset_ms': 0.0, 'end': 3, 'text': 'Xin'}],
            'visemes': [{'offset_ms': 0.0, 'id': 0}],
            'duration_ms': 100.0,
            'audio_sha256': '0' * 64
        }
        self.assertIsNotNone(st.validate_timing(timing, self.display_text))
        # Negative hash invalid
        timing['audio_sha256'] = '-' + 'a' * 63
        self.assertIsNone(st.validate_timing(timing, self.display_text))
        # Surrogate text invalid
        timing = {
            'version': 1,
            'source': 'azure',
            'words': [{'offset_ms': 0.0, 'end': 1, 'text': 'X'}],
            'visemes': [{'offset_ms': 0.0, 'id': 0}],
            'duration_ms': 100.0,
            'audio_sha256': 'a' * 64
        }
        self.assertIsNone(st.validate_timing(timing, '\ud800'))
        # Overflow duration invalid
        timing = {
            'version': 1,
            'source': 'azure',
            'words': [{'offset_ms': 0.0, 'end': 3, 'text': 'Xin'}],
            'visemes': [{'offset_ms': 0.0, 'id': 0}],
            'duration_ms': 1e309,
            'audio_sha256': 'a' * 64
        }
        self.assertIsNone(st.validate_timing(timing, self.display_text))
        # Room code check: id out of range
        timing = {
            'version': 1,
            'source': 'azure',
            'words': [{'offset_ms': 0.0, 'end': 3, 'text': 'Xin'}],
            'visemes': [{'offset_ms': 0.0, 'id': 22}],
            'duration_ms': 100.0,
            'audio_sha256': 'a' * 64
        }
        self.assertIsNone(st.validate_timing(timing, self.display_text))

    def test_build_timeline(self):
        # Use normalized spoken text tokens for X10.01 expansion
        words = [
            {'text': 'Xin', 'offset_ms': 0.0},
            {'text': 'chào', 'offset_ms': 10.0},
            {'text': 'A', 'offset_ms': 20.0},
            {'text': 'Đam', 'offset_ms': 30.0},
            {'text': 'Ai', 'offset_ms': 40.0},
            {'text': 'U', 'offset_ms': 50.0},
            {'text': 'Hát', 'offset_ms': 60.0},
            {'text': 'và', 'offset_ms': 70.0},
            {'text': 'ích', 'offset_ms': 80.0},
            {'text': 'mười', 'offset_ms': 90.0},
            {'text': 'chấm', 'offset_ms': 100.0},
            {'text': 'không', 'offset_ms': 110.0},
            {'text': 'một', 'offset_ms': 120.0}
        ]
        visemes = [
            {'offset_ms': 0.0, 'id': 0},
            {'offset_ms': 10.0, 'id': 1}
        ]
        audio = b'audio'
        timeline = st.build_timeline(
            self.display_text, self.spoken_text, words, visemes, 1000.0, audio
        )
        self.assertIsNotNone(timeline)
        self.assertEqual(timeline['audio_sha256'], hashlib.sha256(audio).hexdigest())
        self.assertEqual(len(timeline['words']), 6)
        # Check exact canonical UTF16 end list for all words
        expected_ends = [3, 8, 14, 18, 21, 28]
        actual_ends = [w['end'] for w in timeline['words']]
        self.assertEqual(actual_ends, expected_ends)
        # Check collapsed alias first offsets: Adam starts at 20ms, IUH at 40ms
        self.assertEqual(timeline['words'][2]['offset_ms'], 20.0)
        self.assertEqual(timeline['words'][3]['offset_ms'], 40.0)
        # Additional malformed tests
        self.assertIsNone(st.build_timeline(self.display_text, self.spoken_text, [], visemes, 1000.0, audio))
        self.assertIsNone(st.build_timeline(self.display_text, self.spoken_text, words, [], 1000.0, audio))
        self.assertIsNone(st.build_timeline(self.display_text, self.spoken_text, [{'text': 'Xin', 'offset_ms': -1.0}], visemes, 1000.0, audio))
        self.assertIsNone(st.build_timeline(self.display_text, self.spoken_text, [{'text': 'Xin', 'offset_ms': 0.0}], [{'offset_ms': 0.0, 'id': 22}], 1000.0, audio))
        # Descending offsets in words
        bad_words = [
            {'text': 'chào', 'offset_ms': 100.0},
            {'text': 'Xin', 'offset_ms': 0.0}
        ]
        self.assertIsNone(st.build_timeline(self.display_text, self.spoken_text, bad_words, visemes, 1000.0, audio))
        # NFD display text
        nfd_display = 'Xin cha\u0300o'
        nfd_spoken = normalize_tts_text(nfd_display)
        nfd_words = [{'text': 'Xin', 'offset_ms': 0.0}, {'text': 'cha\u0300o', 'offset_ms': 10.0}]
        nfd_timeline = st.build_timeline(nfd_display, nfd_spoken, nfd_words, visemes, 1000.0, audio)
        self.assertIsNotNone(nfd_timeline)
        # Repeated word mapping
        repeated_display = 'Xin Xin'
        repeated_spoken = normalize_tts_text(repeated_display)
        repeated_words = [{'text': 'Xin', 'offset_ms': 0.0}, {'text': 'Xin', 'offset_ms': 10.0}]
        repeated_timeline = st.build_timeline(repeated_display, repeated_spoken, repeated_words, visemes, 1000.0, audio)
        self.assertIsNotNone(repeated_timeline)
        self.assertEqual(len(repeated_timeline['words']), 2)
        self.assertNotEqual(repeated_timeline['words'][0]['end'], repeated_timeline['words'][1]['end'])

    def test_validate_timing_strict_bool(self):
        timing = {
            'version': 1,
            'source': 'azure',
            'words': [{'offset_ms': True, 'end': 3, 'text': 'Xin'}],
            'visemes': [{'offset_ms': 0.0, 'id': 0}],
            'duration_ms': 100.0,
            'audio_sha256': 'a' * 64
        }
        self.assertIsNone(st.validate_timing(timing, self.display_text))

    def test_validate_timing_text_none(self):
        timing = {
            'version': 1,
            'source': 'azure',
            'words': [{'offset_ms': 0.0, 'end': 3, 'text': 'Xin'}],
            'visemes': [{'offset_ms': 0.0, 'id': 0}],
            'duration_ms': 100.0,
            'audio_sha256': 'a' * 64
        }
        self.assertIsNone(st.validate_timing(timing, None))

    def test_validate_timing_lone_surrogate(self):
        timing = {
            'version': 1,
            'source': 'azure',
            'words': [{'offset_ms': 0.0, 'end': 1, 'text': 'X'}],
            'visemes': [{'offset_ms': 0.0, 'id': 0}],
            'duration_ms': 100.0,
            'audio_sha256': 'a' * 64
        }
        self.assertIsNone(st.validate_timing(timing, '\ud800'))

    def test_validate_timing_huge_int(self):
        timing = {
            'version': 1,
            'source': 'azure',
            'words': [{'offset_ms': 0.0, 'end': 10**100, 'text': 'Xin'}],
            'visemes': [{'offset_ms': 0.0, 'id': 0}],
            'duration_ms': 100.0,
            'audio_sha256': 'a' * 64
        }
        self.assertIsNone(st.validate_timing(timing, self.display_text))

    def test_validate_timing_malformed_count(self):
        # Real array count limit test: words length 4097 and visemes length 20001 must be rejected
        words = [{'offset_ms': 0.0, 'end': 3, 'text': 'Xin'}] * 4097
        visemes = [{'offset_ms': 0.0, 'id': 0}] * 20001
        timing = {
            'version': 1,
            'source': 'azure',
            'words': words,
            'visemes': visemes,
            'duration_ms': 100.0,
            'audio_sha256': 'a' * 64
        }
        self.assertIsNone(st.validate_timing(timing, self.display_text))

    def test_validate_timing_nfd_repeated_words(self):
        # NFD display text with repeated words
        nfd_display = 'Xin cha\u0300o Xin'
        nfd_spoken = normalize_tts_text(nfd_display)
        timing = {
            'version': 1,
            'source': 'azure',
            'words': [
                {'offset_ms': 0.0, 'end': 3, 'text': 'Xin'},
                {'offset_ms': 100.0, 'end': 8, 'text': 'cha\u0300o'},
                {'offset_ms': 200.0, 'end': 11, 'text': 'Xin'}
            ],
            'visemes': [{'offset_ms': 0.0, 'id': 0}],
            'duration_ms': 300.0,
            'audio_sha256': 'a' * 64
        }
        self.assertIsNotNone(st.validate_timing(timing, nfd_display))

    def test_validate_timing_descending_offsets_merged_alias(self):
        # Descending offsets within merged alias should be invalid
        timing = {
            'version': 1,
            'source': 'azure',
            'words': [
                {'offset_ms': 100.0, 'end': 3, 'text': 'Xin'},
                {'offset_ms': 50.0, 'end': 8, 'text': 'chào'}
            ],
            'visemes': [{'offset_ms': 0.0, 'id': 0}],
            'duration_ms': 200.0,
            'audio_sha256': 'a' * 64
        }
        self.assertIsNone(st.validate_timing(timing, self.display_text))

    def test_validate_timing_partial_missing_word_fail_closed(self):
        # Absent SDK word mapping: build_timeline returns None
        display = 'Xin chào'
        spoken = normalize_tts_text(display)
        words = [{'text': 'UNKNOWN', 'offset_ms': 0}]
        visemes = [{'offset_ms': 0.0, 'id': 0}]
        result = st.build_timeline(display, spoken, words, visemes, 1000, b'audio')
        self.assertIsNone(result)

    def test_validate_timing_exact_full_mapping_normalizer_room_passes(self):
        # Exact full mapping with normalizer room passes
        display = 'X10.01'
        spoken = normalize_tts_text(display)
        # Actual spoken tokens at 10ms increments
        words = [
            {'text': 'ích', 'offset_ms': 0},
            {'text': 'mười', 'offset_ms': 10},
            {'text': 'chấm', 'offset_ms': 20},
            {'text': 'không', 'offset_ms': 30},
            {'text': 'một', 'offset_ms': 40}
        ]
        visemes = [{'offset_ms': 0.0, 'id': 0}]
        result = st.build_timeline(display, spoken, words, visemes, 1000, b'audio')
        self.assertIsNotNone(result)
        # Assert one canonical word end 6, first offset 0, correct audio hash
        self.assertEqual(len(result['words']), 1)
        self.assertEqual(result['words'][0]['end'], 6)
        self.assertEqual(result['words'][0]['offset_ms'], 0)
        self.assertEqual(result['audio_sha256'], hashlib.sha256(b'audio').hexdigest())

    def test_sdk_setup_failure(self):
        sdk = self._fake_sdk_module()
        sdk.SpeechConfig.side_effect = Exception('setup failed')
        with patch.dict('sys.modules', {'azure.cognitiveservices.speech': sdk}):
            audio, timing, reason = st.synthesize_timed(
                self.display_text, self.spoken_text, self.ssml, self.key, self.region, timeout=2.0
            )
        self.assertEqual(reason, 'synthesis start failed')
        self.assertEqual(audio, b'')
        self.assertIsNone(timing)

    def test_late_callbacks_timeout(self):
        sdk = self._fake_sdk_module()
        fake_synth = FakeSynthesizer()
        sdk.SpeechSynthesizer.return_value = fake_synth
        # No events, timeout
        with patch.dict('sys.modules', {'azure.cognitiveservices.speech': sdk}):
            audio, timing, reason = st.synthesize_timed(
                self.display_text, self.spoken_text, self.ssml, self.key, self.region, timeout=0.1
            )
        self.assertEqual(reason, 'timeout')
        self.assertEqual(audio, b'')
        self.assertIsNone(timing)
        self.assertTrue(fake_synth.stopped)

    def test_fake_future_worker_success(self):
        sdk = self._fake_sdk_module()
        fake_synth = FakeSynthesizer()
        sdk.SpeechSynthesizer.return_value = fake_synth

        class FakeFuture:
            def __init__(self, synth):
                self.synth = synth
                self.get_called = False
            def get(self):
                self.get_called = True
                # Emit events similar to success test
                self.synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('Xin', 0))
                self.synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('chào', 100000))
                self.synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('A', 200000))
                self.synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('Đam', 300000))
                self.synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('Ai', 400000))
                self.synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('U', 500000))
                self.synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('Hát', 600000))
                self.synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('và', 700000))
                self.synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('ích', 800000))
                self.synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('mười', 900000))
                self.synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('chấm', 1000000))
                self.synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('không', 1100000))
                self.synth.synthesis_word_boundary.emit(FakeWordBoundaryEvent('một', 1200000))
                self.synth.viseme_received.emit(FakeVisemeEvent(0, 0))
                self.synth.viseme_received.emit(FakeVisemeEvent(1, 100000))
                self.synth.viseme_received.emit(FakeVisemeEvent(2, 200000))
                return FakeResult('completed', audio_data=b'audio', audio_duration=timedelta(seconds=1))

        fake_future = FakeFuture(fake_synth)
        fake_synth.speak_ssml_async = MagicMock(return_value=fake_future)

        with patch.dict('sys.modules', {'azure.cognitiveservices.speech': sdk}):
            audio, timing, reason = st.synthesize_timed(
                self.display_text, self.spoken_text, self.ssml, self.key, self.region, timeout=2.0
            )

        self.assertEqual(reason, 'ok')
        self.assertEqual(audio, b'audio')
        self.assertIsNotNone(timing)
        self.assertEqual(timing['version'], 1)
        self.assertEqual(timing['source'], 'azure')
        self.assertEqual(len(timing['words']), 6)
        self.assertEqual(len(timing['visemes']), 3)
        self.assertEqual(timing['duration_ms'], 1000.0)
        self.assertEqual(timing['audio_sha256'], hashlib.sha256(b'audio').hexdigest())
        fake_synth.speak_ssml_async.assert_called_once()
        self.assertTrue(fake_future.get_called)

    def test_timeout_with_blocking_future(self):
        sdk = self._fake_sdk_module()
        fake_synth = FakeSynthesizer()
        sdk.SpeechSynthesizer.return_value = fake_synth

        class FakeBlockingFuture:
            def __init__(self):
                self.get_called = False
                self.get_returned = threading.Event()
                self.block_event = threading.Event()
            def get(self):
                self.get_called = True
                self.block_event.wait()  # block until released
                self.get_returned.set()
                return FakeResult('completed', audio_data=b'audio', audio_duration=timedelta(seconds=1))

        fake_future = FakeBlockingFuture()
        fake_synth.speak_ssml_async = MagicMock(return_value=fake_future)

        with patch.dict('sys.modules', {'azure.cognitiveservices.speech': sdk}):
            audio, timing, reason = st.synthesize_timed(
                self.display_text, self.spoken_text, self.ssml, self.key, self.region, timeout=0.1
            )

        self.assertEqual(reason, 'timeout')
        self.assertEqual(audio, b'')
        self.assertIsNone(timing)
        self.assertTrue(fake_synth.stopped)
        self.assertTrue(fake_future.get_called)
        # Release the worker and ensure it completes without error
        fake_future.block_event.set()
        fake_future.get_returned.wait(timeout=1.0)
        self.assertTrue(fake_future.get_returned.is_set())
        fake_synth.speak_ssml_async.assert_called_once()

if __name__ == '__main__':
    unittest.main()
