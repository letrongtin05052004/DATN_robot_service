"""B2b: chặn social follow-up khi người dùng yêu cầu trả lời ngắn gọn/đếm câu.

Chạy thật qua RobotBackendService.process_question, tái dùng hạ tầng fixture
SocialFollowupIntegrationTests thay vì lặp lại setup nặng.
"""
import unittest

import test_social_followup_integration as fixtures


class TestVideoConciseFollowup(unittest.TestCase):
    CONCISE_CASES = [
        "Trả lời ngắn gọn về PLC.",
        "Tóm tắt 2-3 câu về PLC.",
        "Nêu một câu về PLC.",
        "Trả lời hai câu về PLC.",
        "Trình bày ba câu về PLC.",
        "Tóm tắt 2 đến 3 câu về PLC.",
        "Hai đến ba câu về PLC.",
        "Chốt nội dung chính về PLC.",
    ]

    def setUp(self):
        self.case = self._make_case()

    def _make_case(self):
        case = fixtures.SocialFollowupIntegrationTests(methodName="runTest")
        case.setUp()
        # LIFO: tearDown() chạy trước doCleanups() giống TestCase thật.
        self.addCleanup(case.doCleanups)
        self.addCleanup(case.tearDown)
        return case

    def _run_scenario_on(self, case, question):
        events = []
        case.service.ws_server.send_subtitle.side_effect = (
            lambda text, **kw: events.append((text, kw))
        )
        case.service.assistant.stream_answer.return_value = iter(
            ["PLC là bộ điều khiển logic khả trình."]
        )
        case.rb.download_tts.return_value = b"test_audio_bytes"
        with case.service.camera_server.STATE_LOCK:
            case.service.camera_server.STATE.update(
                user_emotion="happy", face_detected=True
            )
        case._install_playing_segment(playing_seconds=0.15)
        case.service.process_question(question)
        return events

    def _run_scenario(self, question):
        return self._run_scenario_on(self.case, question)

    @staticmethod
    def _followups(events):
        return [
            kw
            for _text, kw in events
            if str(kw.get("message_id", "")).startswith("followup-")
        ]

    @staticmethod
    def _mains(events):
        return [
            (text, kw)
            for text, kw in events
            if not str(kw.get("message_id", "")).startswith("followup-")
        ]

    def test_pending_correction_inherits_concise_only_for_current_session(self):
        from src.conversation.session_state import SessionState
        for question, pending_sid, suppress in (
            ('Ý tôi là SCADA.', 'current', True),
            ('Giới thiệu ngành Cơ điện tử IUH.', 'current', False),
            ('Ý tôi là SCADA.', 'previous', False),
        ):
            with self.subTest(question=question, pending_sid=pending_sid):
                case = self._make_case()
                state = SessionState(session_id='current')
                state.pending_clarification = {
                    'session_id': pending_sid,
                    'original_user_question': 'shader khác PLC ở vai trò nào? Trả lời hai câu ngắn.',
                    'heard_term': 'shader',
                    'assistant_question': 'Bạn nói lại giúp Adam "shader" là gì nhé.',
                }
                case.service.assistant.session_manager.get_state.return_value = state
                events = self._run_scenario_on(case, question)
                self.assertTrue(self._mains(events))
                self.assertEqual(bool(self._followups(events)), not suppress)

    def test_concise_request_suppresses_followup(self):
        for question in self.CONCISE_CASES:
            with self.subTest(question=question):
                case = self._make_case()
                events = self._run_scenario_on(case, question)
                self.assertTrue(
                    self._mains(events),
                    "câu trả lời chính vẫn phải được phát",
                )
                self.assertFalse(
                    self._followups(events),
                    "yêu cầu ngắn gọn không được phát social follow-up",
                )

    def test_concise_regex_boundaries(self):
        from robot_backend import _CONCISE_REQUEST_RE as rx

        matching = [
            "mot cau",
            "hai cau",
            "ba cau",
            "2 den 3 cau",
            "2-3 cau",
            "hai den ba cau",
            "ngan gon",
            "chot",
        ]
        non_matching = [
            "cau hoi kho",
            "cau lac bo robot",
            "mot cau hoi kho",
            "hai cau lac bo",
            "nganh co dien tu",
        ]
        for text in matching:
            with self.subTest(match=text):
                self.assertTrue(rx.search(text), text)
        for text in non_matching:
            with self.subTest(nomatch=text):
                self.assertFalse(rx.search(text), text)

    def test_ordinary_question_with_nganh_triggers_followup(self):
        events = self._run_scenario("Giới thiệu ngành Cơ điện tử IUH.")
        self.assertTrue(
            self._followups(events),
            "câu hỏi thường chứa 'nganh' vẫn phải có social follow-up",
        )


if __name__ == "__main__":
    unittest.main()
