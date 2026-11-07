import json
import unittest
from unittest.mock import patch

from src.llm_router import DeepSeekClient, DeepSeekError, ModelRouter


class FakeResponse:
    def __init__(self, body=b"", lines=None):
        self.body = body
        self.lines = lines or []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self):
        return self.body

    def __iter__(self):
        return iter(self.lines)


class ModelRouterTests(unittest.TestCase):
    def make_client(self, enabled=True, api_key="test-key"):
        return DeepSeekClient(
            api_key=api_key,
            base_url="https://api.deepseek.com",
            model="deepseek-flash",
            enabled=enabled,
        )

    def test_local_when_cloud_is_disabled(self):
        router = ModelRouter(self.make_client(enabled=False), mode="local_first")
        decision = router.decide("Hãy phân tích ngành Cơ điện tử")
        self.assertEqual(decision.provider, "local")

    def test_complex_question_routes_to_deepseek(self):
        router = ModelRouter(self.make_client(), mode="local_first")
        decision = router.decide("So sánh ngành Cơ điện tử và Chế tạo máy")
        self.assertEqual(decision.provider, "deepseek")

    def test_natural_comparison_phrase_routes_to_deepseek(self):
        router = ModelRouter(self.make_client(), mode="local_first")
        decision = router.decide("Cơ điện tử và tự động hóa khác nhau như thế nào?")
        self.assertEqual(decision.provider, "deepseek")

    def test_direct_technical_comparison_routes_to_deepseek(self):
        router = ModelRouter(self.make_client(), mode="local_first")
        for question in ("SCADA khác PLC ở vai trò nào?", "Encoder khác cảm biến tiệm cận chỗ nào?",
                         "Encoder khác cảm biến tiệm cận thế nào?",
                         "Modbus RTU khác Modbus TCP ở đường truyền nào?"):
            with self.subTest(question=question):
                self.assertEqual(router.decide(question).provider, "deepseek")

    def test_khac_conversational_usage_stays_local(self):
        router = ModelRouter(self.make_client(), mode="local_first")
        for question in ("Phòng khác ở đâu?", "Ai khác phụ trách phòng?",
                         "Sinh viên ngành khác nộp hồ sơ ở chỗ nào?"):
            with self.subTest(question=question):
                self.assertEqual(router.decide(question).provider, "local")

    def test_direct_comparison_respects_local_modes(self):
        question = "SCADA khác PLC ở vai trò nào?"
        for router in (ModelRouter(self.make_client(enabled=False)),
                       ModelRouter(self.make_client(), mode="local_only")):
            with self.subTest(mode=router.mode, enabled=router.deepseek_client.enabled):
                self.assertEqual(router.decide(question).provider, "local")
        router = ModelRouter(self.make_client())
        self.assertEqual(router.decide(question, force_provider="local").provider, "local")

    def test_normal_question_routes_to_local(self):
        router = ModelRouter(self.make_client(), mode="local_first")
        decision = router.decide("Phòng trưởng khoa ở đâu?")
        self.assertEqual(decision.provider, "local")

    def test_local_only_ignores_force_cloud(self):
        router = ModelRouter(self.make_client(), mode="local_only")
        decision = router.decide("Phân tích dữ liệu", force_provider="deepseek")
        self.assertEqual(decision.provider, "local")

    def test_request_uses_non_thinking_mode(self):
        client = self.make_client()
        request = client._build_request([{"role": "user", "content": "Xin chào"}], stream=False)
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["model"], "deepseek-flash")
        self.assertEqual(payload["thinking"], {"type": "disabled"})
        self.assertNotIn("test-key", request.data.decode("utf-8"))

    @patch("urllib.request.urlopen")
    def test_invoke_reads_final_content(self, mock_urlopen):
        body = json.dumps({
            "choices": [{"message": {"content": "Dạ, đây là câu trả lời."}}]
        }).encode("utf-8")
        mock_urlopen.return_value = FakeResponse(body=body)
        result = self.make_client().invoke([{"role": "user", "content": "Câu hỏi"}])
        self.assertEqual(result, "Dạ, đây là câu trả lời.")

    @patch("urllib.request.urlopen")
    def test_stream_ignores_reasoning_content(self, mock_urlopen):
        mock_urlopen.return_value = FakeResponse(lines=[
            b'data: {"choices":[{"delta":{"reasoning_content":"internal"}}]}\n',
            b'data: {"choices":[{"delta":{"content":"Xin "}}]}\n',
            b'data: {"choices":[{"delta":{"content":"chao"}}]}\n',
            b'data: [DONE]\n',
        ])
        chunks = list(self.make_client().stream([{"role": "user", "content": "Câu hỏi"}]))
        self.assertEqual(chunks, ["Xin ", "chao"])

    @patch("urllib.request.urlopen")
    def test_invoke_accepts_finish_reason_stop(self, mock_urlopen):
        body = json.dumps({
            "choices": [{
                "message": {"content": "Dạ, đây là câu trả lời."},
                "finish_reason": "stop",
            }]
        }).encode("utf-8")
        mock_urlopen.return_value = FakeResponse(body=body)
        result = self.make_client().invoke([{"role": "user", "content": "Câu hỏi"}])
        self.assertEqual(result, "Dạ, đây là câu trả lời.")

    @patch("urllib.request.urlopen")
    def test_invoke_accepts_missing_finish_reason(self, mock_urlopen):
        body = json.dumps({
            "choices": [{"message": {"content": "Dạ, đây là câu trả lời."}}]
        }).encode("utf-8")
        mock_urlopen.return_value = FakeResponse(body=body)
        result = self.make_client().invoke([{"role": "user", "content": "Câu hỏi"}])
        self.assertEqual(result, "Dạ, đây là câu trả lời.")

    @patch("urllib.request.urlopen")
    def test_invoke_raises_on_finish_reason_length(self, mock_urlopen):
        body = json.dumps({
            "choices": [{
                "message": {"content": "Dạ, đây là câu trả lời bị cắt"},
                "finish_reason": "length",
            }]
        }).encode("utf-8")
        mock_urlopen.return_value = FakeResponse(body=body)
        with self.assertRaises(DeepSeekError):
            self.make_client().invoke([{"role": "user", "content": "Câu hỏi"}])

    @patch("urllib.request.urlopen")
    def test_invoke_raises_on_finish_reason_content_filter(self, mock_urlopen):
        body = json.dumps({
            "choices": [{
                "message": {"content": "Dạ, đây là câu trả lời bị lọc"},
                "finish_reason": "content_filter",
            }]
        }).encode("utf-8")
        mock_urlopen.return_value = FakeResponse(body=body)
        with self.assertRaises(DeepSeekError):
            self.make_client().invoke([{"role": "user", "content": "Câu hỏi"}])

    def test_request_uses_configured_max_tokens(self):
        client = self.make_client()
        request = client._build_request([{"role": "user", "content": "Xin chào"}], stream=False)
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["max_tokens"], client.max_tokens)


if __name__ == "__main__":
    unittest.main()
