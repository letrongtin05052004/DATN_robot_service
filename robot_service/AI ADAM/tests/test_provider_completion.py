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
from src.llm_router import DeepSeekError
from tests.test_scope_routing import FakeDeepSeek, make_assistant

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


if __name__ == "__main__":
    unittest.main()
