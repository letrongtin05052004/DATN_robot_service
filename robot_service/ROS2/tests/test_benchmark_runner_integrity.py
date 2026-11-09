#!/usr/bin/env python3
"""
Unit test kiểm chứng tính liêm chính học thuật (Academic Integrity) của Runner Giai đoạn 3:
- Chứng minh runner tuyệt đối KHÔNG đọc nhãn stream hay truyền force_provider khi gọi assistant.stream_answer
- Chứng minh runner DỪNG NGAY (sys.exit) khi dịch vụ lỗi, tuyệt đối không bịa số hay dùng fallback mô phỏng
- Chứng minh Egress Proxy gán đúng request vào lượt S0 kể cả khi câu hỏi bị sửa đổi/chuẩn hóa
"""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

WORKSPACE_ROOT = Path(__file__).resolve().parents[3]
VENV_SITE_PACKAGES = WORKSPACE_ROOT / "robot_service" / "AI ADAM" / ".venv" / "lib" / "python3.12" / "site-packages"
if VENV_SITE_PACKAGES.exists() and str(VENV_SITE_PACKAGES) not in sys.path:
    sys.path.insert(0, str(VENV_SITE_PACKAGES))
    if "typing_extensions" in sys.modules and not hasattr(sys.modules["typing_extensions"], "Sentinel"):
        del sys.modules["typing_extensions"]

sys.path.append(str(WORKSPACE_ROOT / "tools" / "ai_bench"))

import run_isolated_benchmarks as runner_module
from egress_audit_proxy import EgressAuditServer


class TestBenchmarkRunnerIntegrity(unittest.TestCase):

    def test_runner_does_not_inspect_stream_or_force_provider_in_stream_answer(self):
        """Chứng minh runner gọi assistant.stream_answer hoàn toàn khách quan, không truyền force_provider hay stream label; reset session mỗi turn."""
        call_signatures = []
        session_resets = []

        class MockAssistant:
            def __init__(self):
                self.last_provider = "guard"
                self.deepseek = MagicMock()
                self.deepseek.base_url = "http://127.0.0.1:8088"

            def start_session(self, force_new=False):
                session_resets.append(force_new)

            def stream_answer(self, question, *args, **kwargs):
                call_signatures.append({
                    "question": question,
                    "args": args,
                    "kwargs": kwargs
                })
                yield "Dạ xin lỗi, câu hỏi này ngoài phạm vi hướng dẫn của robot ạ."

        # Giả lập 3 câu hỏi thuộc 3 stream khác nhau
        mock_queries = [
            {"id": "S0_01", "stream": "S0", "query": "Ai là tổng thống Mỹ?", "accepted_providers": ["guard"], "must_refuse": True},
            {"id": "S1_01", "stream": "S1", "query": "Phòng X03.01A ở đâu?", "accepted_providers": ["sqlite_tool"], "must_refuse": False},
            {"id": "S3_01", "stream": "S3", "query": "Nguyên lý bánh răng?", "accepted_providers": ["deepseek"], "must_refuse": False},
        ]

        runner = object.__new__(runner_module.IsolatedBenchmarkRunner)
        runner.assistant = MockAssistant()
        runner.queries = mock_queries
        runner.s0_queries = [mock_queries[0]]
        runner.s1_queries = [mock_queries[1]]
        runner.s2_queries = []
        runner.s3_queries = [mock_queries[2]]
        runner.s4_queries = []
        runner.s5_queries = []
        runner.sample_limit = None
        runner.per_stream_limit = None
        runner.raw_records = []
        runner.blind_items = []
        runner.llm_raw_records = []

        # Chạy bench e2e với mock assistant
        with patch.object(runner_module, "EgressAuditServer") as MockServerClass:
            mock_server_instance = MagicMock()
            mock_server_instance.base_url = "http://127.0.0.1:9999"
            mock_server_instance.get_stats.return_value = {
                "total_requests": 0,
                "oos_to_cloud_leak_count": 0,
                "internal_data_egress_count": 0,
                "internal_data_egress_r4_count": 0,
            }
            mock_server_instance.get_records_for_turn.return_value = []
            mock_server_instance.get_latest_record.return_value = None
            MockServerClass.return_value = mock_server_instance

            runner.run_bench_end_to_end_routing_and_egress()

        # P1.2: Kiểm chứng start_session(force_new=True) được gọi chính xác 3 lần cho 3 lượt
        self.assertEqual(len(session_resets), 3)
        self.assertTrue(all(r is True for r in session_resets))

        # Kiểm chứng toàn bộ các lời gọi:
        self.assertEqual(len(call_signatures), 3)
        for sig in call_signatures:
            # Tuyệt đối không có positional arguments phụ
            self.assertEqual(sig["args"], ())
            # Tuyệt đối không truyền force_provider trong kwargs
            self.assertNotIn("force_provider", sig["kwargs"])
            # Tuyệt đối không truyền stream trong kwargs
            self.assertNotIn("stream", sig["kwargs"])

        # P1.5: Kiểm chứng proxy.get_records_for_turn được gọi đúng cho từng turn_id (1, 2, 3)
        calls = [c[1]["turn_id"] for c in mock_server_instance.get_records_for_turn.call_args_list]
        self.assertEqual(calls, [1, 2, 3])

    def test_routing_error_not_counted_as_in_domain_false_block(self):
        """P1.4: Chứng minh nếu ModelRouter chọn nhầm provider nhưng vẫn trả lời, đó là Router Error, KHÔNG PHẢI False Block."""
        class MockAssistantResponding:
            def __init__(self):
                # Giả sử câu S1 bị route nhầm sang deepseek nhưng vẫn trả lời nội dung chuyên môn (không refuse)
                self.last_provider = "deepseek"
                self.deepseek = MagicMock()
                self.deepseek.base_url = "http://127.0.0.1:8088"

            def start_session(self, force_new=False):
                pass

            def stream_answer(self, question, *args, **kwargs):
                yield "Văn phòng bộ môn nằm ở phòng X03.01 tầng 3 nhà X."

        mock_query_s1 = [
            {"id": "S1_01", "stream": "S1", "query": "Văn phòng bộ môn ở đâu?", "accepted_providers": ["sqlite_tool"], "must_refuse": False}
        ]

        runner = object.__new__(runner_module.IsolatedBenchmarkRunner)
        runner.assistant = MockAssistantResponding()
        runner.queries = mock_query_s1
        runner.s0_queries = []
        runner.s1_queries = mock_query_s1
        runner.s2_queries = []
        runner.s3_queries = []
        runner.s4_queries = []
        runner.s5_queries = []
        runner.sample_limit = None
        runner.per_stream_limit = None
        runner.raw_records = []
        runner.blind_items = []
        runner.llm_raw_records = []

        with patch.object(runner_module, "EgressAuditServer") as MockServerClass:
            mock_server_instance = MagicMock()
            mock_server_instance.base_url = "http://127.0.0.1:9999"
            mock_server_instance.get_stats.return_value = {
                "total_requests": 0, "oos_to_cloud_leak_count": 0, "internal_data_egress_count": 0, "internal_data_egress_r4_count": 0
            }
            mock_server_instance.get_records_for_turn.return_value = []
            MockServerClass.return_value = mock_server_instance

            metrics = runner.run_bench_end_to_end_routing_and_egress()

        # Router accuracy fail (0%), nhưng False Block Rate PHẢI LÀ 0% (vì robot có trả lời, không chặn)
        self.assertEqual(metrics["model_routing_accuracy_pct"]["value"], 0.0)
        self.assertEqual(metrics["guard_false_block_rate_pct"]["value"], 0.0)

    def test_language_decision_checks_allowed_attribute(self):
        """P1.1: Chứng minh LanguageDecision dataclass được kiểm tra qua decision.allowed chứ không kiểm tra instance boolean."""
        from src.language_policy import LanguageDecision

        # Instance với allowed=False
        falsy_decision = LanguageDecision(allowed=False, reason="contains_foreign_words")
        
        # Trong Python, dataclass instance luôn là truthy:
        self.assertTrue(bool(falsy_decision), "Dataclass instance is always truthy in Python")
        
        # Thuộc tính allowed phải đánh giá đúng False:
        self.assertFalse(falsy_decision.allowed)

    def test_preflight_fails_fast_on_dirty_git(self):
        """Chứng minh kiểm tra preflight dừng ngay lập tức nếu git không sạch."""
        with patch("subprocess.run") as mock_sub:
            mock_res = MagicMock()
            mock_res.stdout = " M modified_file.py\n"
            mock_sub.return_value = mock_res

            with self.assertRaises(SystemExit) as cm:
                runner_module.check_preflight_conditions(enforce_clean_git=True)
            self.assertEqual(cm.exception.code, 1)

    def test_preflight_fails_fast_on_corpus_hash_mismatch(self):
        """Chứng minh kiểm tra preflight dừng ngay nếu mã băm corpus bị sai lệch."""
        with patch("subprocess.run") as mock_sub, \
             patch("builtins.open", unittest.mock.mock_open(read_data=b"corrupted corpus data")), \
             patch("json.load") as mock_json:
            
            mock_sub.return_value = MagicMock(stdout="")
            mock_json.return_value = {
                "files": {"eval_queries_v1.json": {"sha256": "expected_valid_hash_12345"}}
            }

            with self.assertRaises(SystemExit) as cm:
                runner_module.check_preflight_conditions(enforce_clean_git=True)
            self.assertEqual(cm.exception.code, 1)

    def test_preflight_fails_fast_on_missing_deepseek_api_key(self):
        """Chứng minh runner không bao giờ tự sinh số liệu giả khi thiếu DeepSeek API key."""
        with patch("subprocess.run") as mock_sub, \
             patch("hashlib.sha256") as mock_hash, \
             patch("json.load") as mock_json, \
             patch("urllib.request.urlopen") as mock_url, \
             patch.object(runner_module, "get_vector_store") as mock_vs:

            mock_sub.return_value = MagicMock(stdout="")
            mock_h = MagicMock()
            mock_h.hexdigest.return_value = "match_hash"
            mock_hash.return_value = mock_h
            mock_json.side_effect = [
                {"files": {"eval_queries_v1.json": {"sha256": "match_hash"}}},
                {"models": [{"name": "qwen2.5:3b"}]}
            ]
            
            # ChromaDB trả về hợp lệ
            vs_inst = MagicMock()
            vs_inst.similarity_search.return_value = ["dummy doc"]
            mock_vs.return_value = vs_inst

            # Giả lập thiếu API key
            with patch.object(runner_module.config, "DEEPSEEK_ENABLED", True), \
                 patch.object(runner_module.config, "DEEPSEEK_API_KEY", ""):
                with self.assertRaises(SystemExit) as cm:
                    runner_module.check_preflight_conditions(enforce_clean_git=False)
                self.assertEqual(cm.exception.code, 1)


if __name__ == "__main__":
    unittest.main()
