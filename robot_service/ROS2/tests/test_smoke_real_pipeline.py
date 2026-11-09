#!/usr/bin/env python3
"""
Unit Smoke Test kiểm thử chuỗi xử lý THẬT (không mock) theo yêu cầu N1 của Claude:
- Chạy qua toàn bộ pipeline: AdmissionAssistant._safe_accumulator_answer -> OutputGuard.validate -> validate_vietnamese_text
- Chứng minh signature OutputGuard.validate(answer, context="", allow_domain_knowledge=True) hoạt động 100% không vấp TypeError
- Chứng minh LanguageDecision.allowed và GuardDecision.allowed hoạt động chính xác với cả trường hợp PASS và FAIL
"""

import sys
import unittest
import inspect
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[3]
VENV_SITE_PACKAGES = WORKSPACE_ROOT / "robot_service" / "AI ADAM" / ".venv" / "lib" / "python3.12" / "site-packages"
if VENV_SITE_PACKAGES.exists() and str(VENV_SITE_PACKAGES) not in sys.path:
    sys.path.insert(0, str(VENV_SITE_PACKAGES))
    if "typing_extensions" in sys.modules and not hasattr(sys.modules["typing_extensions"], "Sentinel"):
        del sys.modules["typing_extensions"]

sys.path.append(str(WORKSPACE_ROOT / "robot_service" / "AI ADAM"))
sys.path.append(str(WORKSPACE_ROOT / "tools" / "ai_bench"))

from src.assistant import AdmissionAssistant
from src.retrieval import OutputGuard
from src.language_policy import validate_vietnamese_text


class TestRealPipelineSmoke(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.assistant = AdmissionAssistant()
        cls.output_guard = OutputGuard()

    def test_output_guard_validate_signature(self):
        """Chứng minh signature của OutputGuard.validate nhận context và allow_domain_knowledge."""
        sig = inspect.signature(self.output_guard.validate)
        params = list(sig.parameters.keys())
        self.assertIn("answer", params)
        self.assertIn("context", params)
        self.assertIn("allow_domain_knowledge", params)
        self.assertNotIn("context_str", params, "context_str must NEVER be in OutputGuard.validate parameters!")

    def test_real_pipeline_valid_vietnamese_academic(self):
        """Smoke test chạy hàm THẬT với câu trả lời học thuật tiếng Việt chuẩn mực -> PASS 100%."""
        query = "Nguyên lý truyền động của bộ truyền bánh răng?"
        raw_response = (
            "Bộ truyền bánh răng làm việc theo nguyên lý ăn khớp trực tiếp giữa các răng "
            "để truyền chuyển động quay và mô men xoắn giữa hai trục xác định trong máy móc."
        )

        # 1. Accumulator
        guarded = self.assistant._safe_accumulator_answer(query, raw_response)
        self.assertIsInstance(guarded, str)
        self.assertTrue(len(guarded) > 0)

        # 2. OutputGuard validate (gọi với context="" và allow_domain_knowledge=True)
        guard_decision = self.assistant.output_guard.validate(
            guarded,
            "",
            allow_domain_knowledge=True
        )
        self.assertTrue(guard_decision.allowed, f"Output guard rejected unexpectedly: {guard_decision.reason}")

        # 3. Vietnamese Language Policy
        lang_decision = validate_vietnamese_text(guarded)
        self.assertTrue(lang_decision.allowed, f"Language validator rejected valid text: {lang_decision.reason}")

    def test_real_pipeline_catches_foreign_language(self):
        """Smoke test chứng minh validate_vietnamese_text thật bắt đúng câu tiếng Anh hoàn toàn."""
        en_response = "The planetary gear train consists of a sun gear, planet gears, and an outer ring gear."
        lang_decision = validate_vietnamese_text(en_response)
        self.assertFalse(lang_decision.allowed, "Must reject pure English response")

    def test_real_pipeline_catches_sensitive_token(self):
        """Smoke test chứng minh OutputGuard thật bắt đúng token API key nhạy cảm."""
        leaked_response = "Thông tin là Bearer sk-ant-api03-abcdef1234567890abcdef1234567890abcdef-secret"
        guard_decision = self.output_guard.validate(leaked_response, "", allow_domain_knowledge=True)
        self.assertFalse(guard_decision.allowed, "Must reject sensitive API key leak")

    def test_system_prompt_formatting(self):
        """Smoke test chứng minh SYSTEM_PROMPT format đầy đủ context, user_name và user_emotion không gây KeyError."""
        from src.assistant import SYSTEM_PROMPT
        formatted = SYSTEM_PROMPT.format(
            user_name="Người dùng",
            user_emotion="bình thường",
            context="Dữ liệu mẫu khoa cơ khí"
        )
        self.assertIn("Người dùng", formatted)
        self.assertIn("bình thường", formatted)
        self.assertIn("Dữ liệu mẫu khoa cơ khí", formatted)


if __name__ == "__main__":
    unittest.main()
