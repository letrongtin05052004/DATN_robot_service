"""Regression: local LLM answer bị cắt (done_reason=length) không lộ partial text.

Stdlib unittest. Không mạng, không ghi config, không reload shared config.
"""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from langchain_core.messages import AIMessage, AIMessageChunk

from src import assistant as assistant_module
from src.assistant import CompleteLocalAnswerParser, LocalAnswerTruncatedError
from src.llm_router import DeepSeekError, RouteDecision
from tests.test_scope_routing import FakeDeepSeek, NO_CONTEXT, make_assistant

PROJECT_ROOT = Path(assistant_module.__file__).resolve().parents[1]

PARTIAL_TEXT = "Nội dung dở"
TRUNCATED_HINT = "chia câu hỏi"
DOMAIN_QUESTION = "So sánh ngành Cơ điện tử và Tự động hóa"


class TruncatingChain:
    def stream(self, inputs):
        yield PARTIAL_TEXT
        raise LocalAnswerTruncatedError("output bị cắt")


class ExplodingChain:
    def stream(self, inputs):
        raise RuntimeError("lỗi không liên quan")


class ParserTruncationTests(unittest.TestCase):
    def setUp(self):
        self.parser = CompleteLocalAnswerParser()

    def test_answer_complete_giu_nguyen(self):
        msg = AIMessage(content="Câu đủ.", response_metadata={"done_reason": "stop"})
        self.assertEqual(self.parser.invoke(msg), "Câu đủ.")

    def test_done_reason_length_raise(self):
        msg = AIMessage(content="Câu bị cắt", response_metadata={"done_reason": "length"})
        with self.assertRaises(LocalAnswerTruncatedError):
            self.parser.invoke(msg)

    def test_khong_metadata_giu_nguyen(self):
        answer = self.parser.invoke(AIMessage(content="Không metadata."))
        self.assertEqual(answer, "Không metadata.")

    def test_transform_join_raise_khi_chunk_cuoi_length(self):
        chunks = iter([
            AIMessageChunk(content="Dở"),
            AIMessageChunk(content="", response_metadata={"done_reason": "length"}),
        ])
        with self.assertRaises(LocalAnswerTruncatedError):
            "".join(self.parser.transform(chunks))


class LocalNumPredictConfigTests(unittest.TestCase):
    def test_env_override_doc_boi_process_moi(self):
        with mock.patch.dict(os.environ, {"LOCAL_LLM_NUM_PREDICT": "17"}):
            out = subprocess.check_output(
                [
                    sys.executable,
                    "-c",
                    "from src import config; print(config.LOCAL_LLM_NUM_PREDICT)",
                ],
                env={**os.environ, "LOCAL_LLM_NUM_PREDICT": "17"},
                cwd=str(PROJECT_ROOT),
            )
        self.assertEqual(out.decode().strip(), "17")


class AssistantFallbackTests(unittest.TestCase):
    def _make_assistant(self):
        assistant = make_assistant(FakeDeepSeek(error=DeepSeekError("offline")))
        assistant.model_router.mode = "cloud_first"
        return assistant

    def test_cau_tra_loi_bi_cat_khong_lo_partial(self):
        assistant = self._make_assistant()
        assistant.mechanical_generation_chain = TruncatingChain()
        answer = assistant.ask(DOMAIN_QUESTION)
        self.assertNotIn(PARTIAL_TEXT, answer)
        self.assertIn(TRUNCATED_HINT, answer)
        snapshot = assistant.get_session_snapshot()
        self.assertIsNotNone(snapshot)
        history = snapshot.domain_history
        self.assertNotIn(PARTIAL_TEXT, repr(history))

    def test_loi_khac_khong_bi_nuot(self):
        assistant = self._make_assistant()
        assistant.mechanical_generation_chain = ExplodingChain()
        with self.assertRaises(RuntimeError):
            assistant.ask(DOMAIN_QUESTION)

    def test_truncation_rescue_calls_deepseek_when_cloud_allowed(self):
        """Khi Qwen local bị cắt trên câu hỏi lý thuyết độc lập (cloud_permitted=True, không có RAG nội bộ), DeepSeek cứu hộ."""
        fake_ds = FakeDeepSeek(
            response="Bộ điều khiển PID gồm ba khâu tỉ lệ, tích phân và vi phân giúp ổn định sai số hệ thống."
        )
        assistant = make_assistant(fake_ds)
        assistant.model_router.mode = "local_first"
        assistant.mechanical_generation_chain = TruncatingChain()
        with mock.patch.object(
            assistant.model_router,
            "decide",
            return_value=RouteDecision("local", "Câu hỏi thông thường; ưu tiên Qwen local."),
        ):
            answer = assistant.ask("Nguyên lý hoạt động của bộ điều khiển PID trong tự động hóa là gì?")
        self.assertEqual(len(fake_ds.calls), 1)
        self.assertEqual(assistant.last_provider, "deepseek_truncation_rescue")
        self.assertIn("PID", answer)
        self.assertNotIn(PARTIAL_TEXT, answer)

    def test_truncation_rescue_blocked_when_d7b_or_internal_rag_context(self):
        """Khi câu hỏi có RAG context nội bộ hoặc thực thể CSDL (cloud_permitted=False), local bị cắt TUYỆT ĐỐI không gọi DeepSeek."""
        fake_ds = FakeDeepSeek(
            response="Câu trả lời giả định từ cloud."
        )
        assistant = make_assistant(fake_ds)
        assistant.model_router.mode = "local_first"
        assistant.entity_memory.update_state = lambda *a, **kw: None
        assistant.local_generation_chain = TruncatingChain()
        assistant.mechanical_generation_chain = TruncatingChain()
        assistant.get_context_str = (
            lambda q, structured_only=False, **kw: NO_CONTEXT
            if structured_only
            else (
                "Chương trình đào tạo ngành Công nghệ Kỹ thuật Cơ điện tử gồm các môn: "
                "PLC, vi điều khiển, robot công nghiệp, CAD/CAM, cảm biến và truyền động."
            )
        )
        # Ca 1: Câu hỏi chương trình đào tạo của Khoa có RAG context nội bộ -> is_cloud_allowed = False -> calls == 0
        answer_edu = assistant.ask("Ngành Cơ điện tử của Khoa học những môn chuyên ngành nào?")
        self.assertEqual(len(fake_ds.calls), 0)
        self.assertIn(TRUNCATED_HINT, answer_edu)

        # Ca 2: Câu hỏi chứa tên giảng viên trong CSDL -> is_cloud_allowed = False -> calls == 0
        answer_staff = assistant.ask("Thầy Nguyễn Đức Nam dạy những môn chuyên ngành nào?")
        self.assertEqual(len(fake_ds.calls), 0)
        self.assertIn(TRUNCATED_HINT, answer_staff)

    def test_truncation_rescue_falls_back_to_standard_notice_when_guard_rejects(self):
        """Nếu DeepSeek cứu hộ trả về nội dung bị OutputGuard chặn, trả lại đúng câu thông báo chuẩn."""
        fake_ds = FakeDeepSeek(
            response="Email riêng là secret@gmail.com và mã khóa sk-1234567890abcdef1234567890"
        )
        assistant = make_assistant(fake_ds)
        assistant.model_router.mode = "local_first"
        assistant.mechanical_generation_chain = TruncatingChain()
        with mock.patch.object(
            assistant.model_router,
            "decide",
            return_value=RouteDecision("local", "Câu hỏi thông thường; ưu tiên Qwen local."),
        ), mock.patch.object(
            assistant.output_guard,
            "validate",
            return_value=mock.MagicMock(allowed=False, reason="blocked_test"),
        ):
            answer = assistant.ask("Nguyên lý hoạt động của bộ điều khiển PID trong tự động hóa là gì?")
        self.assertEqual(len(fake_ds.calls), 1)
        self.assertIn(TRUNCATED_HINT, answer)
        self.assertNotIn("secret@gmail.com", answer)

    def test_local_concise_retry_succeeds_for_internal_query_without_calling_cloud(self):
        """Câu hỏi nội bộ bị cắt ở lần 1 -> thử lại local 1 lần với hậu tố ngắn gọn -> thành công, không gọi DeepSeek."""
        class RetrySuccessChain:
            def __init__(self):
                self.calls = []

            def stream(self, inputs):
                self.calls.append(dict(inputs))
                if len(self.calls) == 1:
                    yield PARTIAL_TEXT
                    raise LocalAnswerTruncatedError("output bị cắt lần 1")
                yield "Khoa Công nghệ Cơ khí đào tạo các ngành Cơ khí, Chế tạo máy và Cơ điện tử."

        fake_ds = FakeDeepSeek(response="Cloud không được phép gọi.")
        assistant = make_assistant(fake_ds)
        assistant.model_router.mode = "local_first"
        assistant.entity_memory.update_state = lambda *a, **kw: None
        chain = RetrySuccessChain()
        assistant.local_generation_chain = chain
        assistant.mechanical_generation_chain = chain
        assistant.get_context_str = (
            lambda q, structured_only=False, **kw: NO_CONTEXT
            if structured_only
            else (
                "Khoa Công nghệ Cơ khí đào tạo 3 ngành: Công nghệ Kỹ thuật Cơ khí, "
                "Công nghệ Kỹ thuật Chế tạo máy và Công nghệ Kỹ thuật Cơ điện tử."
            )
        )
        answer = assistant.ask("Khoa cơ khí đào tạo những chuyên ngành gì?")
        self.assertEqual(len(fake_ds.calls), 0)
        self.assertEqual(len(chain.calls), 2)
        self.assertIn("tối đa 2 câu", chain.calls[1]["question"])
        self.assertIn("Cơ điện tử", answer)
        self.assertNotIn(TRUNCATED_HINT, answer)
        self.assertNotIn(PARTIAL_TEXT, answer)

    def test_local_concise_retry_goes_through_output_guard(self):
        """Câu trả lời từ lần thử lại local vẫn phải qua OutputGuard; nếu bị chặn không được lộ nội dung."""
        class RetryBadOutputChain:
            def __init__(self):
                self.calls = []

            def stream(self, inputs):
                self.calls.append(dict(inputs))
                if len(self.calls) == 1:
                    raise LocalAnswerTruncatedError("output bị cắt lần 1")
                yield "Thông tin bịa đặt không có trong tài liệu sk-secret-123456."

        fake_ds = FakeDeepSeek(response="Cloud không được phép gọi.")
        assistant = make_assistant(fake_ds)
        assistant.model_router.mode = "local_first"
        assistant.entity_memory.update_state = lambda *a, **kw: None
        chain = RetryBadOutputChain()
        assistant.local_generation_chain = chain
        assistant.mechanical_generation_chain = chain
        assistant.get_context_str = (
            lambda q, structured_only=False, **kw: NO_CONTEXT
            if structured_only
            else "Khoa Công nghệ Cơ khí đào tạo 3 ngành đại học chính quy."
        )
        with mock.patch.object(
            assistant.output_guard,
            "validate",
            return_value=mock.MagicMock(allowed=False, reason="blocked_retry_test"),
        ):
            answer = assistant.ask("Khoa cơ khí đào tạo những chuyên ngành gì?")
        self.assertEqual(len(fake_ds.calls), 0)
        self.assertEqual(len(chain.calls), 2)
        self.assertNotIn("sk-secret-123456", answer)
        self.assertNotIn(TRUNCATED_HINT, answer)

    def test_default_num_predict_is_384(self):
        """Mặc định LOCAL_LLM_NUM_PREDICT phải là 384 để tránh cắt cụt tiếng Việt trên Qwen 3B."""
        env = {k: v for k, v in os.environ.items() if k != "LOCAL_LLM_NUM_PREDICT"}
        out = subprocess.check_output(
            [
                sys.executable,
                "-c",
                "from src import config; print(config.LOCAL_LLM_NUM_PREDICT)",
            ],
            env=env,
            cwd=str(PROJECT_ROOT),
        )
        self.assertEqual(out.decode().strip(), "384")

    def test_stt_correction_rejects_dropping_canonical_major_name(self):
        """STT semantic correction không được làm mất tên ngành hợp lệ (vd 'cơ điện tử' -> 'cơ khí điện tử')."""
        class CorruptingMajorLLM:
            def invoke(self, prompt):
                return (
                    '{"corrected": "Tôi học sinh lớp 12 thích cơ khí điện tử và tự động hóa '
                    'thì nên chọn ngành cơ khí điện tử hay tự động hóa"}'
                )

        assistant = make_assistant(FakeDeepSeek(response="ok"))
        assistant.llm = CorruptingMajorLLM()
        assistant.session_manager.add_message("user", "So sánh ngành cơ điện tử và tự động hóa")
        state = assistant.session_manager.get_state()
        assistant._remember_domain_exchange(
            state,
            "So sánh ngành cơ điện tử và tự động hóa",
            "Cơ điện tử tích hợp cơ khí, điện tử và lập trình; tự động hóa tập trung vào điều khiển.",
        )
        raw_q = (
            "Tôi học sinh lớp 12 thích cơ khí điện tử và tự động hóa "
            "thì nên chọn ngành cơ điện tử hay tự động hóa"
        )
        corrected, meta = assistant._correct_stt_candidate(raw_q, state)
        self.assertFalse(meta.get("accepted"))
        self.assertEqual(meta.get("reason"), "major_entity_dropped")
        self.assertEqual(corrected, raw_q)


if __name__ == "__main__":
    unittest.main()
