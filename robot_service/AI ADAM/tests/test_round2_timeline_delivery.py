import copy
import hashlib
from unittest.mock import MagicMock, patch, ANY

import pytest

from src.ws_server import RobotWebSocketServer
import test_deepseek_tts_delivery as base_module
from src.language_policy import OUTPUT_LANGUAGE_FALLBACK, INPUT_LANGUAGE_FALLBACK
from src.speech_timeline import validate_timing
from src.conversation.session_manager import SessionManager


@pytest.fixture
def server():
    srv = RobotWebSocketServer.__new__(RobotWebSocketServer)
    srv.broadcast_sync = MagicMock()
    return srv


def _valid_timing():
    """Return a valid timing dictionary according to the real schema."""
    return {
        "version": 1,
        "source": "azure",
        "words": [
            {"offset_ms": 0, "end": 3},
            {"offset_ms": 100, "end": 8},
        ],
        "visemes": [
            {"offset_ms": 0, "id": 0},
            {"offset_ms": 50, "id": 1},
        ],
        "duration_ms": 200,
        "audio_sha256": "a" * 64,
    }


class TestSendSubtitleTiming:
    def test_legacy_no_timing_unchanged(self, server):
        server.send_subtitle("Xin chào")
        payload = server.broadcast_sync.call_args[0][0]
        assert "timing" not in payload
        assert payload == {
            "type": "subtitle",
            "text": "Xin chào",
            "append": False,
            "typing": False,
        }


class TestSendSubtitleTimingValidation:
    def test_valid_timing_attached_and_unchanged(self, server):
        text = "Xin chào"
        timing = _valid_timing()
        original = copy.deepcopy(timing)
        server.send_subtitle(text, timing=timing)
        payload = server.broadcast_sync.call_args[0][0]
        assert "timing" in payload
        assert payload["timing"] == timing
        assert timing == original  # input not mutated

    def test_invalid_nan_omitted(self, server):
        timing = _valid_timing()
        timing["words"][0]["offset_ms"] = float('nan')
        server.send_subtitle("Xin chào", timing=timing)
        payload = server.broadcast_sync.call_args[0][0]
        assert "timing" not in payload

    def test_invalid_bool_version_omitted(self, server):
        timing = _valid_timing()
        timing["version"] = False
        server.send_subtitle("Xin chào", timing=timing)
        payload = server.broadcast_sync.call_args[0][0]
        assert "timing" not in payload

    def test_invalid_negative_offset_omitted(self, server):
        timing = _valid_timing()
        timing["visemes"][0]["offset_ms"] = -1
        server.send_subtitle("Xin chào", timing=timing)
        payload = server.broadcast_sync.call_args[0][0]
        assert "timing" not in payload

    def test_invalid_out_of_duration_omitted(self, server):
        timing = _valid_timing()
        timing["words"][1]["offset_ms"] = 250  # > duration_ms 200
        server.send_subtitle("Xin chào", timing=timing)
        payload = server.broadcast_sync.call_args[0][0]
        assert "timing" not in payload

    def test_invalid_end_past_text_omitted(self, server):
        # Word end offset exceeds duration, simulating end past text length
        timing = _valid_timing()
        timing["words"][0]["end"] = 300  # > duration_ms 200
        server.send_subtitle("Xin chào", timing=timing)
        payload = server.broadcast_sync.call_args[0][0]
        assert "timing" not in payload

    def test_invalid_surrogate_split_omitted(self, server):
        text = "😊"
        timing = _valid_timing()
        timing["words"] = [{"offset_ms": 0, "end": 1}]
        server.send_subtitle(text, timing=timing, prevalidated=True)
        payload = server.broadcast_sync.call_args[0][0]
        assert "timing" not in payload

    def test_invalid_count_over4096_omitted(self, server):
        timing = _valid_timing()
        # Create 4097 word entries (over the per-list limit)
        many_words = [{"offset_ms": 0, "end": 1}] * 4097
        timing["words"] = many_words
        server.send_subtitle("Xin chào", timing=timing)
        payload = server.broadcast_sync.call_args[0][0]
        assert "timing" not in payload

    def test_invalid_count_20000_omitted(self, server):
        timing = _valid_timing()
        # Per-array limit: visemes cannot exceed 20000
        timing["visemes"] = [{"offset_ms": 0, "id": 0}] * 20001
        server.send_subtitle("Xin chào", timing=timing)
        payload = server.broadcast_sync.call_args[0][0]
        assert "timing" not in payload

    def test_invalid_missing_hash_omitted(self, server):
        timing = _valid_timing()
        del timing["audio_sha256"]
        server.send_subtitle("Xin chào", timing=timing)
        payload = server.broadcast_sync.call_args[0][0]
        assert "timing" not in payload

    def test_valid_emoji_with_prevalidated(self, server):
        text = "😊"
        timing = _valid_timing()
        timing["words"] = [{"offset_ms": 0, "end": 2}]
        server.send_subtitle(text, timing=timing, prevalidated=True)
        payload = server.broadcast_sync.call_args[0][0]
        assert "timing" in payload
        assert payload["timing"] == timing

    def test_valid_emoji_end2(self, server):
        text = "😊"
        timing = _valid_timing()
        timing["words"] = [{"offset_ms": 0, "end": 2}]
        server.send_subtitle(text, timing=timing, prevalidated=True)
        payload = server.broadcast_sync.call_args[0][0]
        assert "timing" in payload

    def test_language_replacement_discards_timing(self, server):
        non_vi_text = "Hello world"
        timing = _valid_timing()
        # Adjust timing to have a word that would fit fallback text length
        timing["words"][0]["end"] = 3
        server.send_subtitle(non_vi_text, timing=timing)
        payload = server.broadcast_sync.call_args[0][0]
        assert payload["text"] == OUTPUT_LANGUAGE_FALLBACK
        assert "timing" not in payload

    def test_typing_foreign_returns_early(self, server):
        non_vi_text = "Hello"
        timing = _valid_timing()
        server.send_subtitle(non_vi_text, typing=True, timing=timing)
        server.broadcast_sync.assert_not_called()

    def test_prevalidated_skips_language_guard_not_timing(self, server):
        non_vi_text = "Hello"
        timing = _valid_timing()
        timing["words"] = [{"offset_ms": 0, "end": 5}]
        server.send_subtitle(non_vi_text, prevalidated=True, timing=timing)
        payload = server.broadcast_sync.call_args[0][0]
        assert payload["text"] == non_vi_text
        assert "timing" in payload
        assert payload["timing"] == timing

    def test_empty_text_invalid_timeline_omitted(self, server):
        text = ""
        timing = _valid_timing()
        # Even with valid timing, empty text should cause validation failure
        server.send_subtitle(text, timing=timing)
        payload = server.broadcast_sync.call_args[0][0]
        assert "timing" not in payload


@pytest.fixture
def base_case():
    case = base_module.DeepSeekTTSDeliveryTests()
    case.setUp()
    # Use real SessionManager for archive tests
    case.service.assistant.session_manager = SessionManager()
    # Override get_turn_segments to return played copies, avoid waiting for physical ACK
    case.service.camera_server.get_turn_segments.side_effect = lambda *args, **kwargs: [
        {**copy.deepcopy(seg), "status": "played"} for seg in case._mock_segments
    ]
    try:
        yield case
    finally:
        case.tearDown()


class TestRound2Backend:
    def test_queued_two_sentence_answer_timeline(self, base_case):
        case = base_case
        events = []
        # Capture subtitle and publish calls with correct signatures
        def capture_subtitle(text, **kwargs):
            events.append(("subtitle", {"text": text, **kwargs}))
        case.service.ws_server.send_subtitle.side_effect = capture_subtitle

        original_publish = case.service.camera_server.publish_audio_to_pi.side_effect
        def capture_publish(audio, **kwargs):
            events.append(("publish", (audio,), kwargs))
            return original_publish(audio, **kwargs)
        case.service.camera_server.publish_audio_to_pi.side_effect = capture_publish

        # Mock assistant stream
        case.service.assistant.stream_answer.return_value = iter(["Python dùng cho robot. PLC điều khiển hệ thống."])

        # Record download calls and provide distinct audio/meta
        download_calls = []
        audio_counter = 0

        def fake_download(text, **kwargs):
            nonlocal audio_counter
            download_calls.append((text, kwargs))
            audio_counter += 1
            audio = f"audio_{audio_counter}".encode() * 10  # distinct
            timing = {
                "version": 1,
                "source": "azure",
                "words": [{"offset_ms": 0, "end": len(text)}],
                "visemes": [{"offset_ms": 0, "id": 0}],
                "duration_ms": 100,
                "audio_sha256": hashlib.sha256(audio).hexdigest(),
            }
            provider = kwargs.get("provider", "azure_speech")
            meta = {
                "provider": provider,
                "text": text,
                "timing": timing,
            }
            if kwargs.get("return_meta"):
                return audio, meta
            return audio

        case.rb.download_tts.side_effect = fake_download

        # Trigger question processing
        case.service.process_question("Cơ điện tử học gì?")

        # Assertions
        publish_events = [e for e in events if e[0] == "publish"]
        subtitle_events = [e for e in events if e[0] == "subtitle"]
        subtitle_with_id = [e for e in subtitle_events if e[1].get("message_id") is not None]
        assert len(publish_events) == 2
        assert len(subtitle_with_id) == 2

        for pub in publish_events:
            pub_args, pub_kwargs = pub[1], pub[2]
            message_id = pub_kwargs.get("message_id")
            assert message_id is not None
            sub = next((s for s in subtitle_with_id if s[1].get("message_id") == message_id), None)
            assert sub is not None
            assert events.index(sub) < events.index(pub)

        audios = [pub[1][0] for pub in publish_events]
        assert len(set(audios)) == 2
        texts = [sub[1]["text"] for sub in subtitle_with_id]
        assert len(set(texts)) == 2

        assert all(kwargs.get("with_timing") is True for _, kwargs in download_calls)
        assert download_calls[0][1].get("allow_fallback") is True
        for _, kwargs in download_calls[1:]:
            assert kwargs.get("provider") == "azure_speech"
            assert kwargs.get("allow_fallback") is False

    def test_greeting_speak_text_timeline(self, base_case):
        case = base_case
        events = []
        def capture_subtitle(text, **kwargs):
            events.append(("subtitle", {"text": text, **kwargs}))
        case.service.ws_server.send_subtitle.side_effect = capture_subtitle

        original_publish = case.service.camera_server.publish_audio_to_pi.side_effect
        def capture_publish(audio, **kwargs):
            events.append(("publish", (audio,), kwargs))
            return original_publish(audio, **kwargs)
        case.service.camera_server.publish_audio_to_pi.side_effect = capture_publish

        download_calls = []
        audio = b"greet_audio"
        timing = {
            "version": 1,
            "source": "azure",
            "words": [{"offset_ms": 0, "end": 5}],
            "visemes": [{"offset_ms": 0, "id": 0}],
            "duration_ms": 100,
            "audio_sha256": hashlib.sha256(audio).hexdigest(),
        }
        meta = {"provider": "azure_speech", "text": "Hello", "timing": timing}

        def fake_download(text, **kwargs):
            download_calls.append((text, kwargs))
            if kwargs.get("return_meta"):
                return audio, meta
            return audio

        case.rb.download_tts.side_effect = fake_download

        case.service.speak_text("greet")

        publish_events = [e for e in events if e[0] == "publish"]
        subtitle_events = [e for e in events if e[0] == "subtitle"]
        assert len(publish_events) == 1
        assert len(subtitle_events) == 1
        pub = publish_events[0]
        sub = subtitle_events[0]
        assert events.index(sub) < events.index(pub)
        assert pub[2].get("message_id") == sub[1].get("message_id")
        assert pub[1][0] == audio
        assert sub[1].get("timing") == timing
        assert download_calls[0][1].get("with_timing") is True

    def test_followup_timeline(self, base_case):
        case = base_case
        events = []
        def capture_subtitle(text, **kwargs):
            events.append(("subtitle", {"text": text, **kwargs}))
        case.service.ws_server.send_subtitle.side_effect = capture_subtitle

        original_publish = case.service.camera_server.publish_audio_to_pi.side_effect
        def capture_publish(audio, **kwargs):
            events.append(("publish", (audio,), kwargs))
            return original_publish(audio, **kwargs)
        case.service.camera_server.publish_audio_to_pi.side_effect = capture_publish

        # Set state for follow-up conditions
        case.service.camera_server.STATE["face_detected"] = True
        case.service.camera_server.STATE["user_emotion"] = "happy"

        with patch.object(case.service.social_policy, "can_trigger", return_value=True), \
             patch.object(case.service.social_policy, "get_followup", return_value="Bạn có muốn biết thêm?"), \
             patch.object(case.rb.TurnAffectTracker, "resolve", return_value="happy"):
            case.service.assistant.stream_answer.return_value = iter(["Câu trả lời chính."])
            download_calls = []
            def fake_download(text, **kwargs):
                download_calls.append((text, kwargs))
                audio = f"audio_{len(download_calls)}".encode()
                timing = {
                    "version": 1,
                    "source": "azure",
                    "words": [{"offset_ms": 0, "end": len(text)}],
                    "visemes": [{"offset_ms": 0, "id": 0}],
                    "duration_ms": 100,
                    "audio_sha256": hashlib.sha256(audio).hexdigest(),
                }
                meta = {"provider": "azure_speech", "text": text, "timing": timing}
                if kwargs.get("return_meta"):
                    return audio, meta
                return audio
            case.rb.download_tts.side_effect = fake_download

            case.service.process_question("Cơ điện tử học gì?")

        followup_text = "Bạn có muốn biết thêm?"
        followup_sub = next((e for e in events if e[0] == "subtitle" and e[1].get("text") == followup_text), None)
        assert followup_sub is not None
        message_id = followup_sub[1].get("message_id")
        followup_pub = next((e for e in events if e[0] == "publish" and e[2].get("message_id") == message_id), None)
        assert followup_pub is not None
        assert events.index(followup_sub) < events.index(followup_pub)

        # Verify main answer is Vietnamese and no goodbye
        main_sub = next((e for e in events if e[0] == "subtitle" and e[1].get("text") == "Câu trả lời chính."), None)
        assert main_sub is not None
        assert not any(e[0] == "subtitle" and "Tạm biệt" in e[1].get("text", "") for e in events)

        # Verify follow-up audio hash matches metadata from subtitle timing
        followup_download = next((c for c in download_calls if c[0] == followup_text), None)
        assert followup_download is not None
        assert followup_download[1].get('provider') == 'azure_speech'
        assert followup_download[1].get('with_timing') is True
        expected_audio_sha = followup_sub[1].get('timing', {}).get('audio_sha256')
        followup_audio = followup_pub[1][0]
        assert hashlib.sha256(followup_audio).hexdigest() == expected_audio_sha

    # --- New D2 archive regression tests ---

    @pytest.mark.parametrize("query", ["__greeting__", "__clarify__"])
    def test_control_query_archive_no_synthetic_user(self, base_case, query):
        case = base_case
        # Setup real session
        case.service.assistant.session_manager.ensure_session()
        session_id_before = case.service.assistant.session_manager.get_state().session_id
        assert session_id_before is not None

        # Prepare state
        case.service.camera_server.claim_voice_query.return_value = query
        case.service.camera_server.STATE["conversation_active"] = True
        case.service.camera_server.STATE["face_detected"] = True
        case.service.camera_server.STATE["thinking"] = False
        case.service.camera_server.STATE["speaking"] = False
        case.service._last_conversation_active = True

        # Patch speak_text and ensure_session (track but keep real)
        with patch.object(case.service, 'speak_text', MagicMock()) as mock_speak, \
             patch.object(case.service.assistant.session_manager, 'ensure_session', wraps=case.service.assistant.session_manager.ensure_session) as mock_ensure:
            case.service.step_run_loop()

            # Assert ensure_session called
            mock_ensure.assert_called()

            # Assert session not replaced
            session_id_after = case.service.assistant.session_manager.get_state().session_id
            assert session_id_after == session_id_before

            # Assert speak_text called once with expected text
            mock_speak.assert_called_once()
            spoken_text = mock_speak.call_args[0][0]
            assert spoken_text  # not empty

        # Check transcript
        transcript = case.service.assistant.session_manager.get_transcript()
        # Filter assistant messages
        assistant_entries = [msg for msg in transcript if msg.get("role") == "assistant"]
        # Should be exactly one assistant message matching spoken text
        assert len(assistant_entries) == 1
        assert assistant_entries[0]["content"] == spoken_text
        # No synthetic user
        user_entries = [msg for msg in transcript if msg.get("role") == "user"]
        assert len(user_entries) == 0

    def test_control_clarify_second_call_no_extra_archive(self, base_case):
        case = base_case
        case.service.assistant.session_manager.ensure_session()
        session_id_before = case.service.assistant.session_manager.get_state().session_id

        # Prepare state for both calls
        case.service.camera_server.claim_voice_query.return_value = "__clarify__"
        case.service.camera_server.STATE["conversation_active"] = True
        case.service.camera_server.STATE["face_detected"] = True
        case.service.camera_server.STATE["thinking"] = False
        case.service.camera_server.STATE["speaking"] = False
        case.service._last_conversation_active = True

        with patch.object(case.service, 'speak_text', MagicMock()) as mock_speak:
            # First call
            case.service.step_run_loop()
            first_spoken = mock_speak.call_args[0][0] if mock_speak.called else None
            transcript_after_first = case.service.assistant.session_manager.get_transcript()
            assistant_count_first = sum(1 for m in transcript_after_first if m["role"] == "assistant")
            assert assistant_count_first == 1

            # Reset mock to check second call doesn't speak
            mock_speak.reset_mock()
            # Second call
            case.service.step_run_loop()
            # Should not add new assistant message
            transcript_after_second = case.service.assistant.session_manager.get_transcript()
            assistant_count_second = sum(1 for m in transcript_after_second if m["role"] == "assistant")
            assert assistant_count_second == assistant_count_first
            # mock_speak should not be called on second
            mock_speak.assert_not_called()
            # Session unchanged
            session_id_after = case.service.assistant.session_manager.get_state().session_id
            assert session_id_after == session_id_before

    def test_foreign_language_input_archive_only_fallback(self, base_case):
        case = base_case
        # Ensure active session
        case.service.assistant.session_manager.ensure_session()
        raw_input = "Привет, как дела?"  # Russian

        with patch.object(case.service, 'speak_text', MagicMock()) as mock_speak, \
             patch.object(case.service.assistant, 'stream_answer', MagicMock()) as mock_stream:
            case.service.process_question(raw_input)

        # Assert stream_answer not called
        mock_stream.assert_not_called()
        # Assert speak_text called once with fallback
        mock_speak.assert_called_once()
        assert mock_speak.call_args[0][0] == INPUT_LANGUAGE_FALLBACK

        transcript = case.service.assistant.session_manager.get_transcript()
        # Exactly one user entry with raw input, one assistant fallback
        user_entries = [m for m in transcript if m["role"] == "user"]
        assistant_entries = [m for m in transcript if m["role"] == "assistant"]
        assert len(user_entries) == 1
        assert user_entries[0]["content"] == raw_input
        assert len(assistant_entries) == 1
        assert assistant_entries[0]["content"] == INPUT_LANGUAGE_FALLBACK

    def test_followup_archive_present_once(self, base_case):
        case = base_case
        # Setup similar to existing followup test
        events = []
        def capture_subtitle(text, **kwargs):
            events.append(("subtitle", {"text": text, **kwargs}))
        case.service.ws_server.send_subtitle.side_effect = capture_subtitle

        original_publish = case.service.camera_server.publish_audio_to_pi.side_effect
        def capture_publish(audio, **kwargs):
            events.append(("publish", (audio,), kwargs))
            return original_publish(audio, **kwargs)
        case.service.camera_server.publish_audio_to_pi.side_effect = capture_publish

        case.service.camera_server.STATE["face_detected"] = True
        case.service.camera_server.STATE["user_emotion"] = "happy"

        with patch.object(case.service.social_policy, "can_trigger", return_value=True), \
             patch.object(case.service.social_policy, "get_followup", return_value="Bạn có muốn biết thêm?"), \
             patch.object(case.rb.TurnAffectTracker, "resolve", return_value="happy"):
            case.service.assistant.stream_answer.return_value = iter(["Câu trả lời chính."])
            download_calls = []
            def fake_download(text, **kwargs):
                download_calls.append((text, kwargs))
                audio = f"audio_{len(download_calls)}".encode()
                timing = {
                    "version": 1,
                    "source": "azure",
                    "words": [{"offset_ms": 0, "end": len(text)}],
                    "visemes": [{"offset_ms": 0, "id": 0}],
                    "duration_ms": 100,
                    "audio_sha256": hashlib.sha256(audio).hexdigest(),
                }
                meta = {"provider": "azure_speech", "text": text, "timing": timing}
                if kwargs.get("return_meta"):
                    return audio, meta
                return audio
            case.rb.download_tts.side_effect = fake_download

            # Capture ensure_session calls before and after
            session_before = case.service.assistant.session_manager.get_state()
            session_id_before = session_before.session_id if session_before else None
            with patch.object(case.service.assistant.session_manager, 'ensure_session', wraps=case.service.assistant.session_manager.ensure_session) as mock_ensure:
                case.service.process_question("Cơ điện tử học gì?")
                mock_ensure.assert_called()

        followup_text = "Bạn có muốn biết thêm?"
        transcript = case.service.assistant.session_manager.get_transcript()
        followup_entries = [m for m in transcript if m["role"] == "assistant" and m["content"] == followup_text]
        assert len(followup_entries) == 1

    def test_interrupted_followup_not_archived(self, base_case):
        case = base_case
        followup_text = "Bạn có muốn biết thêm?"
        # Setup similar, but interrupt during followup publish
        events = []
        followup_message_id = []

        def capture_subtitle(text, **kwargs):
            events.append(("subtitle", {"text": text, **kwargs}))
            if text == followup_text:
                followup_message_id.append(kwargs.get("message_id"))

        case.service.ws_server.send_subtitle.side_effect = capture_subtitle

        original_publish = case.service.camera_server.publish_audio_to_pi.side_effect
        def capture_publish(audio, **kwargs):
            events.append(("publish", (audio,), kwargs))
            if followup_message_id and kwargs.get("message_id") == followup_message_id[0]:
                # Set interrupt event before success branch
                case.rb._CURRENT_INTERRUPT.set()
            return original_publish(audio, **kwargs)
        case.service.camera_server.publish_audio_to_pi.side_effect = capture_publish

        case.service.camera_server.STATE["face_detected"] = True
        case.service.camera_server.STATE["user_emotion"] = "happy"

        with patch.object(case.service.social_policy, "can_trigger", return_value=True), \
             patch.object(case.service.social_policy, "get_followup", return_value=followup_text), \
             patch.object(case.rb.TurnAffectTracker, "resolve", return_value="happy"):
            case.service.assistant.stream_answer.return_value = iter(["Câu trả lời chính."])
            download_calls = []
            def fake_download(text, **kwargs):
                download_calls.append((text, kwargs))
                audio = f"audio_{len(download_calls)}".encode()
                timing = {
                    "version": 1,
                    "source": "azure",
                    "words": [{"offset_ms": 0, "end": len(text)}],
                    "visemes": [{"offset_ms": 0, "id": 0}],
                    "duration_ms": 100,
                    "audio_sha256": hashlib.sha256(audio).hexdigest(),
                }
                meta = {"provider": "azure_speech", "text": text, "timing": timing}
                if kwargs.get("return_meta"):
                    return audio, meta
                return audio
            case.rb.download_tts.side_effect = fake_download

            case.service.process_question("Cơ điện tử học gì?")

        # Find followup subtitle event to confirm message_id captured
        followup_sub = next((e for e in events if e[0] == "subtitle" and e[1].get("text") == followup_text), None)
        assert followup_sub is not None
        # Now check archive
        transcript = case.service.assistant.session_manager.get_transcript()
        followup_entries = [m for m in transcript if m["role"] == "assistant" and m["content"] == followup_text]
        assert len(followup_entries) == 0

    def test_malformed_timing_list_no_exception_no_timing(self, base_case):
        case = base_case
        events = []
        def capture_subtitle(text, **kwargs):
            events.append(("subtitle", {"text": text, **kwargs}))
        case.service.ws_server.send_subtitle.side_effect = capture_subtitle

        original_publish = case.service.camera_server.publish_audio_to_pi.side_effect
        def capture_publish(audio, **kwargs):
            events.append(("publish", (audio,), kwargs))
            return original_publish(audio, **kwargs)
        case.service.camera_server.publish_audio_to_pi.side_effect = capture_publish

        # Mock stream answer
        case.service.assistant.stream_answer.return_value = iter(["Câu trả lời chính."])
        # Mock download with malformed timing
        def fake_download(text, **kwargs):
            audio = b"audio_bytes"
            meta = {"provider": "azure_speech", "text": text, "timing": ["bad"]}
            if kwargs.get("return_meta"):
                return audio, meta
            return audio
        case.rb.download_tts.side_effect = fake_download

        # Call process_question
        case.service.process_question("Câu hỏi?")

        # Find subtitle for main answer
        main_sub = next((e for e in events if e[0] == "subtitle" and e[1].get("text") == "Câu trả lời chính."), None)
        assert main_sub is not None
        # Ensure no 'timing' key or timing is None
        assert "timing" not in main_sub[1] or main_sub[1]["timing"] is None

    def test_legacy_download_no_with_timing_called_once(self, base_case):
        case = base_case
        calls = []
        def legacy_download(text, voice_style=None, allow_fallback=False, return_meta=False, provider=None, prevalidated=False):
            calls.append(text)
            audio = b"audio"
            if return_meta:
                return audio, {'provider': 'legacy', 'text': text}
            return audio
        case.rb.download_tts.side_effect = legacy_download
        case.service.speak_text("test")
        assert len(calls) == 1
        # with_timing is not passed because signature doesn't support it

    def test_internal_typeerror_called_once(self, base_case):
        case = base_case
        calls = []
        def type_error_download(text, **kwargs):
            calls.append(text)
            raise TypeError("Internal error")
        case.rb.download_tts.side_effect = type_error_download
        with pytest.raises(TypeError):
            case.service.speak_text("error")
        assert len(calls) == 1

    def test_legacy_subtitle_signature_once(self, base_case):
        case = base_case
        calls = []
        def legacy_send_subtitle(text, color=None, typing=False, message_id=None):
            calls.append(text)
            return MagicMock()
        case.service.ws_server.send_subtitle.side_effect = legacy_send_subtitle
        audio = b"audio"
        timing = _valid_timing()
        meta = {"provider": "azure", "text": "test", "timing": timing}
        def fake_download(text, **kwargs):
            if kwargs.get("return_meta"):
                return audio, meta
            return audio
        case.rb.download_tts.side_effect = fake_download
        case.service.speak_text("test")
        assert len(calls) == 1

    def test_internal_subtitle_typeerror_no_retry(self, base_case):
        case = base_case
        calls = []
        def failing_send_subtitle(text, **kwargs):
            calls.append(kwargs)
            raise TypeError("subtitle error")
        case.service.ws_server.send_subtitle.side_effect = failing_send_subtitle
        audio = b"audio"
        timing = _valid_timing()
        meta = {"provider": "azure", "text": "test", "timing": timing}
        def fake_download(text, **kwargs):
            if kwargs.get("return_meta"):
                return audio, meta
            return audio
        case.rb.download_tts.side_effect = fake_download
        with pytest.raises(TypeError):
            case.service.speak_text("test")
        assert len(calls) == 1

    def test_malformed_timing_keeps_audio_without_timing(self, base_case):
        case = base_case
        audio = b"good_audio"
        bad_timing = {"version": 1, "source": "azure", "words": [], "visemes": [], "duration_ms": 100, "audio_sha256": "badhash"}
        meta = {"provider": "azure", "text": "Good", "timing": bad_timing}
        def fake_download(text, **kwargs):
            if kwargs.get("return_meta"):
                return audio, meta
            return audio
        case.rb.download_tts.side_effect = fake_download
        case.service.speak_text("good")
        sub_call = case.service.ws_server.send_subtitle.call_args
        assert sub_call is not None
        assert "timing" not in sub_call.kwargs
        case.service.camera_server.publish_audio_to_pi.assert_called_with(audio, message_id=ANY)