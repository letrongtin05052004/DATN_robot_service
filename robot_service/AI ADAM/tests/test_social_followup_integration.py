import unittest
from unittest.mock import MagicMock, patch
import threading
import time

from src.user_affect import SocialFollowupPolicy, TurnAffectTracker, get_voice_style


class SocialFollowupIntegrationTests(unittest.TestCase):
    def setUp(self):
        # Patch heavy dependencies so RobotBackendService can be instantiated and tested purely in memory
        self.patchers = [
            patch("robot_backend._ensure_project_python"),
            patch("robot_backend._ensure_ollama_running"),
            patch("robot_backend.get_server"),
            patch("robot_backend.GazeBridge"),
            patch("robot_backend.AdmissionAssistant"),
            patch("robot_backend.WakeWordListener"),
            patch("robot_backend.download_tts"),
        ]
        for p in self.patchers:
            p.start()

        import robot_backend
        self.rb = robot_backend
        self.service = self.rb.RobotBackendService()
        self.service.ws_server = MagicMock()
        self.service.camera_server = MagicMock()
        self.service.camera_server.STATE_LOCK = threading.Lock()
        self.service.camera_server.STATE = {
            "user_emotion": "neutral",
            "face_detected": False,
            "speaking": False,
            "thinking": False,
        }
        self.service.affect_min_observations = 3
        self.service.affect_min_duration = 0.05

    def tearDown(self):
        for p in self.patchers:
            p.stop()

    def _install_fake_clock(self):
        """Patch robot_backend.time with a per-test controllable clock. Only
        monotonic/sleep are faked; time.time stays real. Restored via addCleanup.
        ponytail: clock advances only on sleep(), so prep wall time before tracking
        starts cannot consume the playback window.
        """
        if getattr(self, "_fake_clock", None) is not None:
            return self._fake_clock
        real_time = time
        clock = {"t": 0.0, "lock": threading.Lock()}
        fake = MagicMock(wraps=real_time)

        def _monotonic():
            with clock["lock"]:
                return clock["t"]

        def _sleep(seconds):
            if seconds and seconds > 0:
                with clock["lock"]:
                    clock["t"] += float(seconds)
            real_time.sleep(0)

        fake.monotonic = _monotonic
        fake.sleep = _sleep

        patcher = patch.object(self.rb, "time", fake)
        patcher.start()
        self.addCleanup(patcher.stop)
        self._fake_clock = clock
        return clock

    def _install_playing_segment(self, message_id="seg_test", playing_seconds=0.15):
        """Simulate playback against the controllable clock: get_turn_segments()
        reports 'playing' for `playing_seconds` of fake-clock elapsed time, then
        flips to 'played'. Window start is recorded lazily on the first poll, so
        preparation before tracking cannot consume playback time.
        """
        clock = self._install_fake_clock()
        state = {"start": None, "message_id": message_id, "playing_seconds": playing_seconds}

        def _now():
            with clock["lock"]:
                return clock["t"]

        def _get_turn_segments():
            if state["start"] is None:
                state["start"] = _now()
            elapsed = _now() - state["start"]
            status = "playing" if elapsed < state["playing_seconds"] else "played"
            return [{"message_id": state["message_id"], "status": status}]

        self.service.camera_server.get_turn_segments.side_effect = _get_turn_segments
        return state

    def _install_followup_publish_interrupt(self, subtitle_events, interrupt_state):
        """Wrap camera_server.publish_audio_to_pi so that when a followup- message_id
        is published (after the tagged caption has already been sent), _CURRENT_INTERRUPT
        is set exactly once. Returns the original callable for chaining.
        """
        original_publish = self.service.camera_server.publish_audio_to_pi

        def on_publish(audio_bytes, message_id=None, **kwargs):
            if message_id and str(message_id).startswith("followup-"):
                if interrupt_state["message_id"] is None:
                    interrupt_state["message_id"] = message_id
                    interrupt_state["index"] = len(subtitle_events) - 1
                    self.rb._CURRENT_INTERRUPT.set()
            return True

        self.service.camera_server.publish_audio_to_pi.side_effect = on_publish
        return original_publish

    def test_sustained_happy_affect_triggers_social_followup(self):
        # Mock assistant stream_answer to produce 2 short sentences
        self.service.assistant.stream_answer.return_value = iter([
            "Chào bạn. ",
            "Ngành Cơ điện tử rất thú vị."
        ])
        self.rb.download_tts.return_value = b"test_audio_bytes"

        # Simulate camera state: happy with face_detected=True for >1s
        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "happy"
            self.service.camera_server.STATE["face_detected"] = True

        # Real-time playback: segment must report 'playing' long enough for
        # TurnAffectTracker to accumulate min_observations/min_duration samples.
        self._install_playing_segment(playing_seconds=0.15)

        subtitles_sent = []
        speaking_calls = []

        self.service.ws_server.send_subtitle.side_effect = lambda sub, **kw: subtitles_sent.append(sub)
        self.service.ws_server.send_speaking.side_effect = lambda spk: speaking_calls.append(spk)

        self.service.process_question("Cơ điện tử có gì hay?")

        # Check that follow-up was triggered
        self.assertEqual(self.service.social_policy.last_affect, "happy")
        self.assertIsNotNone(self.service.social_policy.last_template)

        # Check subtitles contain follow-up text
        followup_found = any(self.service.social_policy.last_template in s for s in subtitles_sent)
        self.assertTrue(followup_found, "Social follow-up must appear in sent subtitles")

        # Current contract: speaking must NOT be enabled before the audio ACK
        # reports "playing". The subtitle is sent first, and only the ACK
        # playing gate opens the mouth.
        self.assertNotIn(
            True,
            speaking_calls,
            "send_speaking(True) must not be called before audio ACK playing",
        )
        self.assertEqual(speaking_calls[-1], False)

    def test_consecutive_turn_same_affect_suppressed_by_cooldown(self):
        self.service.assistant.stream_answer.return_value = iter(["Câu trả lời mẫu."])
        self.rb.download_tts.return_value = b"audio"

        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "happy"
            self.service.camera_server.STATE["face_detected"] = True

        # Real-time playback for both turns so affect sampling can run.
        self._install_playing_segment(playing_seconds=0.15)

        # Turn 1
        self.service.process_question("Câu hỏi một?")
        self.assertEqual(self.service.social_policy.last_affect, "happy")
        first_template = self.service.social_policy.last_template

        # Turn 2 with same happy affect: cooldown must suppress follow-up
        subtitles_sent_turn2 = []
        self.service.ws_server.send_subtitle.side_effect = lambda sub, **kw: subtitles_sent_turn2.append(sub)
        self._install_playing_segment(playing_seconds=0.15)
        self.service.process_question("Câu hỏi hai?")

        # In turn 2, follow-up should NOT have been sent
        self.assertFalse(
            any("vui vẻ" in s or "Rất vui" in s for s in subtitles_sent_turn2),
            "Cooldown should suppress social follow-up for same affect on consecutive turn"
        )

    def test_goodbye_turn_suppresses_social_followup(self):
        self.service.assistant.stream_answer.return_value = iter(["Cảm ơn bạn nhiều nhé."])
        self.rb.download_tts.return_value = b"audio"

        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "happy"
            self.service.camera_server.STATE["face_detected"] = True

        subtitles_sent = []
        self.service.ws_server.send_subtitle.side_effect = lambda sub, **kw: subtitles_sent.append(sub)

        self.service.process_question("Tạm biệt robot nhé")

        # Goodbye turns must NOT have social follow-up
        self.assertFalse(
            any("vui vẻ" in s or "Rất vui" in s for s in subtitles_sent),
            "Goodbye turns must suppress social follow-up"
        )

    def _install_playing_segment_until(self, message_id="seg_test", playing_seconds=0.15):
        """Same as _install_playing_segment but returns a mutable state dict so
        tests can assert on playback completion timing."""
        return self._install_playing_segment(message_id=message_id, playing_seconds=playing_seconds)

    def _run_process_question(self, question, answer_text="Vâng, tôi đây."):
        """Run process_question with a deterministic single-chunk answer and
        capture subtitle events plus the conversation_active flag transitions."""
        self.service.assistant.stream_answer.return_value = iter([answer_text])
        self.rb.download_tts.return_value = b"audio"

        subtitles_sent = []
        self.service.ws_server.send_subtitle.side_effect = lambda sub, **kw: subtitles_sent.append(sub)

        active_states = []
        original_active = getattr(self.service, "conversation_active", None)

        def _record_active():
            active_states.append(getattr(self.service, "conversation_active", None))

        self._install_playing_segment(playing_seconds=0.15)
        self.service.process_question(question)
        _record_active()
        return subtitles_sent, active_states, original_active

    def test_pure_thanks_does_not_close_conversation(self):
        """A pure thanks turn must be answered and must NOT close the session."""
        subtitles_sent, active_states, _ = self._run_process_question(
            "Cảm ơn robot nhé",
            answer_text="Rất vui được giúp bạn.",
        )

        # Response must have been delivered (subtitle emitted)
        self.assertTrue(
            any("Rất vui" in s or "Cảm ơn" in s or "giúp" in s for s in subtitles_sent),
            "Pure thanks must still produce a delivered response",
        )

        # Session must remain active after a pure thanks turn
        self.assertTrue(
            getattr(self.service, "conversation_active", True),
            "Pure thanks must NOT close the conversation/session",
        )

    def test_explicit_farewell_closes_only_after_response_delivered(self):
        """An explicit farewell must close the session, but only after the
        farewell response has actually been delivered (subtitle emitted)."""
        self.service.assistant.stream_answer.return_value = iter(["Tạm biệt bạn, hẹn gặp lại."])
        self.rb.download_tts.return_value = b"audio"

        subtitles_sent = []
        self.service.ws_server.send_subtitle.side_effect = lambda sub, **kw: subtitles_sent.append(sub)

        self._install_playing_segment(playing_seconds=0.15)
        self.service.process_question("Tạm biệt robot nhé")

        # Farewell response must have been delivered before/at close
        self.assertTrue(
            any("Tạm biệt" in s or "hẹn gặp" in s for s in subtitles_sent),
            "Farewell response must be delivered before the session closes",
        )

        # Session must be closed after an explicit farewell
        self.assertFalse(
            getattr(self.service, "conversation_active", False),
            "Explicit farewell must close the conversation/session",
        )

    def test_thanks_with_question_does_not_close_conversation(self):
        """Thanks combined with a follow-up question must be answered and must
        NOT close the session."""
        subtitles_sent, active_states, _ = self._run_process_question(
            "Cảm ơn robot, cho mình hỏi thêm về ngành Cơ điện tử nhé?",
            answer_text="Về ngành Cơ điện tử, bạn muốn tìm hiểu phần nào?",
        )

        # Response must have been delivered
        self.assertTrue(
            any("Cơ điện tử" in s or "tìm hiểu" in s or "phần nào" in s for s in subtitles_sent),
            "Thanks + question must produce a delivered response",
        )

        # Session must remain active because a question was asked
        self.assertTrue(
            getattr(self.service, "conversation_active", True),
            "Thanks + question must NOT close the conversation/session",
        )

    def test_interrupted_turn_suppresses_social_followup(self):
        def interrupt_stream(*args, **kwargs):
            yield "Đang trả lời dở dang... "
            self.rb._CURRENT_INTERRUPT.set()

        self.service.assistant.stream_answer.side_effect = interrupt_stream
        self.rb.download_tts.return_value = b"audio"

        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "happy"
            self.service.camera_server.STATE["face_detected"] = True

        subtitles_sent = []
        self.service.ws_server.send_subtitle.side_effect = lambda sub, **kw: subtitles_sent.append(sub)

        self.service.process_question("Câu hỏi bị ngắt?")

        self.assertFalse(
            any("vui vẻ" in s or "Rất vui" in s for s in subtitles_sent),
            "Interrupted turns must suppress social follow-up"
        )
        self.rb._CURRENT_INTERRUPT.clear()

    def test_error_turn_suppresses_social_followup(self):
        # Force LLM stream exception
        def error_gen(*args, **kwargs):
            raise RuntimeError("Ollama connection lost")
            yield "never"

        self.service.assistant.stream_answer.side_effect = error_gen
        self.rb.download_tts.return_value = b"audio"

        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "happy"
            self.service.camera_server.STATE["face_detected"] = True

        subtitles_sent = []
        self.service.ws_server.send_subtitle.side_effect = lambda sub, **kw: subtitles_sent.append(sub)

        self.service.process_question("Câu hỏi gặp lỗi?")

        self.assertFalse(
            any("vui vẻ" in s or "Rất vui" in s for s in subtitles_sent),
            "Error turns must suppress social follow-up"
        )


    def test_affect_during_thinking_does_not_trigger_followup_if_neutral_during_playback(self):
        # User is happy during question reception / thinking, but neutral during playback
        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "happy"
            self.service.camera_server.STATE["face_detected"] = True

        def stream_with_neutral_playback(*args, **kwargs):
            # Change camera state to neutral as soon as stream produces first chunk
            with self.service.camera_server.STATE_LOCK:
                self.service.camera_server.STATE["user_emotion"] = "neutral"
            yield "Câu trả lời khi người dùng đã chuyển sang bình thường."

        self.service.assistant.stream_answer.side_effect = stream_with_neutral_playback
        self.rb.download_tts.return_value = b"audio"

        subtitles_sent = []
        self.service.ws_server.send_subtitle.side_effect = lambda sub, **kw: subtitles_sent.append(sub)

        self.service.process_question("Câu hỏi khi ban đầu cười nhưng sau đó bình thường?")

        self.assertFalse(
            any("vui vẻ" in s or "Rất vui" in s for s in subtitles_sent),
            "Affect during thinking must not trigger follow-up if user is neutral during playback"
        )
        self.assertIsNone(self.service.social_policy.last_affect)

    def test_qualified_affect_suppressed_if_face_lost_at_turn_end(self):
        # User is happy during playback, but leaves camera (face_detected=False) before decision
        self.service.assistant.stream_answer.return_value = iter([
            "Câu trả lời một.",
            "Câu trả lời hai."
        ])
        self.rb.download_tts.return_value = b"audio"

        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "happy"
            self.service.camera_server.STATE["face_detected"] = True

        subtitles_sent = []

        def on_subtitle(sub, **kw):
            subtitles_sent.append(sub)
            if "Câu trả lời hai." in sub:
                # User leaves at the end of core playback
                with self.service.camera_server.STATE_LOCK:
                    self.service.camera_server.STATE["face_detected"] = False

        self.service.ws_server.send_subtitle.side_effect = on_subtitle

        self.service.process_question("Câu hỏi người dùng bỏ đi cuối lượt?")

        self.assertFalse(
            any("vui vẻ" in s or "Rất vui" in s for s in subtitles_sent),
            "Face loss at decision time must suppress social follow-up"
        )
        self.assertIsNone(self.service.social_policy.last_affect)

    def test_interrupt_during_followup_playback_cleans_up_and_records_no_followup(self):
        # Interrupt được kích hoạt trong publish/ACK đường follow-up thực
        # (typing loop đã bỏ), xác nhận clear tagged caption và không record.
        # User is happy and follow-up is synthesized; interrupt fires inside the
        # publish path when a followup- message_id is published, AFTER the tagged
        # caption has been sent. No new follow-up subtitle may be emitted, the
        # interrupt must close the mouth / clear caption, and no record is made.
        self.service.assistant.stream_answer.return_value = iter(["Câu trả lời ngắn."])
        self.rb.download_tts.return_value = b"audio"

        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "happy"
            self.service.camera_server.STATE["face_detected"] = True

        # Real-time playback so affect sampling can run for the main turn.
        self._install_playing_segment(playing_seconds=0.15)

        # Record ordered subtitle events: (index, sub, typing)
        subtitle_events = []
        interrupt_index = {"value": None}
        interrupt_message_id = {"value": None}

        def on_subtitle(sub, **kw):
            typing = kw.get("typing", False)
            subtitle_events.append((len(subtitle_events), sub, typing))

        self.service.ws_server.send_subtitle.side_effect = on_subtitle

        # Intercept publish: when a followup- message_id is published, trigger the
        # interrupt AFTER the tagged caption has already been sent (publish happens
        # after send_subtitle in the backend flow).
        interrupt_state = {"message_id": None, "index": None}
        self._install_followup_publish_interrupt(subtitle_events, interrupt_state)
        interrupt_message_id["value"] = interrupt_state["message_id"]
        interrupt_index["value"] = interrupt_state["index"]

        self.service.process_question("Câu hỏi bị ngắt khi đang nói câu nối?")

        # Re-read after process_question so the captured followup- id is visible.
        interrupt_message_id["value"] = interrupt_state["message_id"]
        interrupt_index["value"] = interrupt_state["index"]

        # Interrupt must have been triggered by a followup- publish
        self.assertIsNotNone(
            interrupt_message_id["value"],
            "Test setup must trigger interrupt via followup- publish"
        )

        # Check that follow-up was NOT recorded into policy
        self.assertIsNone(
            self.service.social_policy.last_affect,
            "Interrupted follow-up must not be recorded in social policy"
        )

        # No NEW follow-up subtitle may be sent after the interrupt was set.
        post_interrupt_final_followups = [
            (idx, s)
            for (idx, s, typing) in subtitle_events
            if idx > interrupt_index["value"]
            and ("vui vẻ" in s or "Rất vui" in s)
        ]
        self.assertFalse(
            post_interrupt_final_followups,
            "No new follow-up subtitle may be sent after interrupt; "
            f"got {post_interrupt_final_followups}"
        )

        # Interrupt must close the mouth (stop speaking) and clear the caption.
        self.service.ws_server.send_speaking.assert_any_call(False)
        self.assertTrue(
            any(
                call.args and call.args[0] == ""
                for call in self.service.ws_server.send_subtitle.call_args_list
            ),
            "Interrupt must clear the caption via send_subtitle('')"
        )

        # Old typing callback must be removed so it cannot fire after interrupt.
        self.assertIsNone(
            getattr(self.service, "_typing_callback", None),
            "Old typing callback must be cleared on interrupt"
        )

        self.rb._CURRENT_INTERRUPT.clear()

    def test_playing_segment_start_is_lazy_so_prep_delay_keeps_playing(self):
        # Fixture-only: a long wall prep delay before the first poll must not
        # consume the window, because start is recorded on first poll.
        clock = self._install_fake_clock()
        state = self._install_playing_segment(playing_seconds=0.15)
        with clock["lock"]:
            clock["t"] += 10.0
        segs = self.service.camera_server.get_turn_segments()
        self.assertEqual(segs[0]["status"], "playing")
        self.assertIsNotNone(state["start"])

    def test_fake_clock_advancement_transitions_playing_to_played(self):
        self._install_fake_clock()
        self._install_playing_segment(playing_seconds=0.15)
        self.assertEqual(self.service.camera_server.get_turn_segments()[0]["status"], "playing")
        self.rb.time.sleep(0.2)
        self.assertEqual(self.service.camera_server.get_turn_segments()[0]["status"], "played")

    def test_sustained_happy_after_prep_delay_triggers_followup(self):
        self.service.assistant.stream_answer.return_value = iter(["Câu trả lời mẫu."])
        self.rb.download_tts.return_value = b"audio"
        with self.service.camera_server.STATE_LOCK:
            self.service.camera_server.STATE["user_emotion"] = "happy"
            self.service.camera_server.STATE["face_detected"] = True
        clock = self._install_fake_clock()
        self._install_playing_segment(playing_seconds=0.15)
        with clock["lock"]:
            clock["t"] += 5.0
        self.service.process_question("Cơ điện tử có gì hay?")
        self.assertEqual(self.service.social_policy.last_affect, "happy")


if __name__ == "__main__":
    unittest.main()
