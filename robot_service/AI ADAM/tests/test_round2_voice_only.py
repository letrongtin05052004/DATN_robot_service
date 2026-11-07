"""Test voice-only B1: Adam robot vật lý, người dùng chỉ nói.

Bao phủ:
- Prompt SYSTEM_PROMPT và MECHANICAL_EXPERT_PROMPT có ràng buộc voice-only.
- Helper rewrite yêu cầu gõ/nhập tích cực thành nói lại/đánh vần.
- Canonical display Python/AI/IoT/SCADA/PLC.
- Giữ nguyên phủ định \"không cần gõ\" và \"gõ lệnh\" trong lập trình.
- Tích hợp: câu trả lời thực tế sinh ra yêu cầu gõ được rewrite trước khi
  yield/record.
"""

import unittest

from src.assistant import SYSTEM_PROMPT, MECHANICAL_EXPERT_PROMPT, AdmissionAssistant
from src.robot_speech_policy import (
    canonicalize_display,
    rewrite_voice_only_requests,
)
from test_scope_routing import FakeDeepSeek, make_assistant


class PromptConstraintTests(unittest.TestCase):
    def test_system_prompt_forbids_typing_and_requires_verbal(self):
        lowered = SYSTEM_PROMPT.lower()
        for banned in ("gõ", "nhập", "đánh máy", "ô chat", "khung chat"):
            self.assertIn(banned, lowered)
        self.assertIn("nói lại", lowered)
        self.assertIn("đánh vần", lowered)
        self.assertIn("voice-only", lowered)

    def test_mechanical_prompt_forbids_typing_and_requires_verbal(self):
        lowered = MECHANICAL_EXPERT_PROMPT.lower()
        self.assertIn("nói lại", lowered)
        self.assertIn("đánh vần", lowered)
        self.assertIn("voice-only", lowered)
        self.assertIn("không", lowered)


class RewriteVoiceOnlyTests(unittest.TestCase):
    def test_positive_type_request_is_rewritten(self):
        text = "Bạn nói lại thuật ngữ hoặc gõ vào giúp Adam nhé."
        out = rewrite_voice_only_requests(text)
        self.assertNotIn("gõ", out.lower())
        self.assertIn("nói lại", out.lower())
        self.assertIn("đánh vần", out.lower())

    def test_video_reply_rewritten_exact(self):
        text = "Bạn nói lại thuật ngữ hoặc gõ vào giúp Adam nhé."
        out = rewrite_voice_only_requests(text)
        self.assertIn("nói lại", out)
        self.assertNotIn("gõ", out)

    def test_negated_typing_is_preserved(self):
        text = "Anh/chị không cần gõ, chỉ cần nói thôi ạ."
        out = rewrite_voice_only_requests(text)
        self.assertEqual(out, text)

    def test_programming_go_lenh_is_preserved(self):
        text = "Khi lập trình PLC bạn gõ lệnh theo cấu trúc ladder nhé."
        out = rewrite_voice_only_requests(text)
        self.assertIn("gõ lệnh", out)

    def test_canonical_terms(self):
        out = canonicalize_display(
            "ứng dụng ai trong robot với python, iot, scada, plc, aiot"
        )
        self.assertIn("AI", out)
        self.assertIn("Python", out)
        self.assertIn("IoT", out)
        self.assertIn("SCADA", out)
        self.assertIn("PLC", out)
        self.assertIn("AIoT", out)

    def test_pronoun_ai_not_uppercased_by_canonical_terms(self):
        out = canonicalize_display("ai cũng nên học plc")
        self.assertIn("ai cũng", out)
        self.assertNotIn("AI cũng", out)


class VoiceOnlyIntegrationTests(unittest.TestCase):
    def _ask(self, response):
        deepseek = FakeDeepSeek(response=response)
        assistant = make_assistant(deepseek)
        answer = "".join(assistant.stream_answer("PLC là gì?"))
        return answer, assistant, deepseek

    def test_generated_type_request_is_rewritten_before_output(self):
        response = "Dạ em chưa rõ, anh/chị gõ lại thuật ngữ vào khung chat giúp em nhé."
        answer, assistant, deepseek = self._ask(response)
        self.assertNotIn("gõ", answer.lower())
        self.assertNotIn("khung chat", answer.lower())
        self.assertNotIn("nhập", answer.lower())
        self.assertIn("nói lại", answer.lower())
        self.assertIn("đánh vần", answer.lower())
        self.assertTrue(deepseek.calls)

    def test_stored_memory_is_canonicalized(self):
        response = "Python và AI liên quan tới IoT trong PLC."
        answer, assistant, _ = self._ask(response)
        self.assertIn("Python", answer)
        self.assertIn("AI", answer)
        self.assertIn("IoT", answer)
        self.assertIn("PLC", answer)
        self.assertNotIn("python", answer)

    def test_pronoun_ai_is_preserved(self):
        response = "Theo em, ai cũng nên học plc."
        answer, _, _ = self._ask(response)
        self.assertIn("ai cũng", answer)
        self.assertNotIn("AI cũng", answer)

    def test_negative_and_coding_preserved_through_pipeline(self):
        response = "Anh/chị không cần gõ, chỉ cần nói ạ. Còn khi lập trình PLC thì gõ lệnh nhé."
        answer, _, _ = self._ask(response)
        self.assertIn("không cần gõ", answer)
        self.assertIn("gõ lệnh", answer)


class FactorySanityTests(unittest.TestCase):
    def test_factory_builds_real_guards(self):
        deepseek = FakeDeepSeek()
        assistant = make_assistant(deepseek)
        self.assertIsInstance(assistant, AdmissionAssistant)
        self.assertIsNotNone(getattr(assistant, "output_guard", None))
        self.assertIsNotNone(getattr(assistant, "scope_guard", None))
        self.assertIsNotNone(getattr(assistant, "retrieval_guard", None))


if __name__ == "__main__":
    unittest.main()
