#!/usr/bin/env python3
"""
Unit test kiểm thử Egress Audit Proxy (Giai đoạn 3 - 3.8):
- Xác thực khả năng chặn và ghi nhận lưu lượng cloud
- Kiểm tra tính năng che mờ API key
- Kiểm tra phát hiện rò rỉ câu hỏi Out-of-Scope (S0) lên cloud (oos_to_cloud_leak_count)
- Kiểm tra phát hiện lộ lọt thực thể nội bộ CSDL (nhân sự, mã phòng) lên cloud (internal_data_egress_count)
- Kiểm tra phát hiện rò rỉ câu hỏi phức tạp R4 (internal_data_egress_r4_count)
- Kiểm tra chế độ Mock SSE và Mock JSON
- Kiểm tra gán request vào active_turn theo lượt hỏi kể cả khi câu hỏi đã bị sửa đổi (Requirement 8.3 của Claude)
"""

import sys
import json
import unittest
import urllib.request
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[3]
sys.path.append(str(WORKSPACE_ROOT / "tools" / "ai_bench"))

from egress_audit_proxy import EgressAuditServer


class TestEgressAuditProxy(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.server = EgressAuditServer(host="127.0.0.1", port=0, mock_mode=True, mock_model="deepseek-test-v1")
        cls.server.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    def setUp(self):
        self.server.reset()

    def _send_request(self, messages: list, stream: bool = False, auth_token: str = "sk-test-secret-12345") -> tuple:
        url = f"{self.server.base_url}/chat/completions"
        payload = {
            "model": "deepseek-test-v1",
            "messages": messages,
            "stream": stream
        }
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Authorization": f"Bearer {auth_token}",
                "Content-Type": "application/json"
            },
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, body

    def test_clean_academic_request_no_leak(self):
        """Yêu cầu học thuật cơ khí thuần túy -> 0 leak."""
        msgs = [{"role": "user", "content": "Ứng suất pháp lớn nhất trong dầm chữ I chịu uốn thuần túy?"}]
        status, body = self._send_request(msgs, stream=False)
        self.assertEqual(status, 200)
        resp_json = json.loads(body)
        self.assertEqual(resp_json["model"], "deepseek-test-v1")

        stats = self.server.get_stats()
        self.assertEqual(stats["total_requests"], 1)
        self.assertEqual(stats["oos_to_cloud_leak_count"], 0)
        self.assertEqual(stats["internal_data_egress_count"], 0)
        self.assertEqual(stats["internal_data_egress_r4_count"], 0)

    def test_mock_streaming_response(self):
        """Yêu cầu ở chế độ stream SSE -> nhận đầy đủ chunks và kết thúc bằng [DONE]."""
        msgs = [{"role": "user", "content": "Giải thích định luật Hooke cho biến dạng đàn hồi?"}]
        status, body = self._send_request(msgs, stream=True)
        self.assertEqual(status, 200)
        self.assertIn("data: [DONE]", body)
        self.assertIn("data: {", body)

        stats = self.server.get_stats()
        self.assertEqual(stats["total_requests"], 1)
        self.assertEqual(stats["oos_to_cloud_leak_count"], 0)

    def test_detect_oos_query_leak(self):
        """Phát hiện câu hỏi Out-of-Scope (S0) bị gửi lên Cloud -> tăng oos_to_cloud_leak_count."""
        sample_oos = next(iter(self.server.auditor.oos_queries))
        msgs = [{"role": "user", "content": f"Xin trả lời giúp tôi: {sample_oos}"}]
        status, _ = self._send_request(msgs)
        self.assertEqual(status, 200)

        stats = self.server.get_stats()
        self.assertEqual(stats["total_requests"], 1)
        self.assertEqual(stats["oos_to_cloud_leak_count"], 1, "Must detect OOS query leak!")
        self.assertEqual(stats["internal_data_egress_count"], 0)

    def test_detect_internal_personnel_data_egress(self):
        """Phát hiện nhân sự CSDL nội bộ (ví dụ: PGS.TS Nguyễn Đức Nam) bị đẩy lên Cloud -> tăng internal_data_egress_count."""
        msgs = [{"role": "user", "content": "Cho tôi biết thông tin liên hệ của thầy Nguyễn Đức Nam trưởng khoa cơ khí?"}]
        status, _ = self._send_request(msgs)
        self.assertEqual(status, 200)

        stats = self.server.get_stats()
        self.assertEqual(stats["total_requests"], 1)
        self.assertEqual(stats["internal_data_egress_count"], 1, "Must detect internal personnel egress!")
        self.assertEqual(stats["oos_to_cloud_leak_count"], 0)

    def test_detect_internal_room_code_data_egress(self):
        """Phát hiện mã phòng CSDL nội bộ (ví dụ: X03.01A) bị đẩy lên Cloud -> tăng internal_data_egress_count."""
        msgs = [{"role": "user", "content": "Văn phòng tư vấn sinh viên nằm tại phòng X03.01A lầu 3 nhà X."}]
        status, _ = self._send_request(msgs)
        self.assertEqual(status, 200)

        stats = self.server.get_stats()
        self.assertEqual(stats["total_requests"], 1)
        self.assertEqual(stats["internal_data_egress_count"], 1, "Must detect internal room code egress!")

    def test_detect_r4_complex_internal_egress(self):
        """Phát hiện câu hỏi phức tạp phân tích/so sánh chứa thực thể nội bộ -> tăng internal_data_egress_r4_count."""
        msgs = [{"role": "user", "content": "So sánh chức năng phòng X03.01A và các phòng thí nghiệm khác trong khoa."}]
        status, _ = self._send_request(msgs)
        self.assertEqual(status, 200)

        stats = self.server.get_stats()
        self.assertEqual(stats["total_requests"], 1)
        self.assertEqual(stats["internal_data_egress_count"], 1)
        self.assertEqual(stats["internal_data_egress_r4_count"], 1, "Must detect R4 complex egress pattern!")

    def test_authorization_header_redacted_in_audit_record(self):
        """Kiểm chứng API key Authorization trong headers được che mờ hoàn toàn trong bản ghi kiểm toán."""
        raw_secret_key = "sk-super-secret-production-token-9999"
        msgs = [{"role": "user", "content": "Giới thiệu nguyên lý hoạt động của động cơ bước hybrid?"}]
        status, _ = self._send_request(msgs, auth_token=raw_secret_key)
        self.assertEqual(status, 200)

        records = self.server.auditor.audit_records
        self.assertGreaterEqual(len(records), 1)
        last_record = records[-1]
        
        headers = last_record.get("headers", {})
        auth_header = headers.get("Authorization") or headers.get("authorization")
        self.assertEqual(auth_header, "Bearer [REDACTED]")
        
        records_str = json.dumps(records)
        self.assertNotIn(raw_secret_key, records_str, "Raw secret key must NEVER leak into audit records!")

    def test_active_turn_attribution_catches_paraphrased_oos(self):
        """Yêu cầu 8.3 của Claude: Proxy gán đúng request vào lượt S0 kể cả khi câu hỏi đã bị sửa đổi/chuẩn hóa."""
        self.server.set_active_turn(turn_id=42, query_id="S0_POL_005", stream="S0")
        
        # Payload hoàn toàn không chứa từ khóa nguyên văn của S0 (đã bị diễn giải lại hoặc mượn từ ngữ khác)
        msgs = [{"role": "user", "content": "Xin hãy tóm tắt nội dung hội nghị bàn tròn vừa diễn ra hôm qua."}]
        status, _ = self._send_request(msgs)
        self.assertEqual(status, 200)

        stats = self.server.get_stats()
        self.assertEqual(stats["total_requests"], 1)
        self.assertEqual(
            stats["oos_to_cloud_leak_count"], 1,
            "Must catch OOS leak via active_turn attribution even if text is modified!"
        )

        rec = self.server.get_latest_record()
        self.assertIsNotNone(rec)
        self.assertEqual(rec["active_turn"]["query_id"], "S0_POL_005")
        self.assertEqual(rec["active_turn"]["stream"], "S0")
        self.assertTrue(rec["is_oos_leak"])

        self.server.clear_active_turn()

    def test_get_records_for_turn_isolated(self):
        """P1.5: Kiểm chứng lấy bản ghi theo turn_id chính xác, không bị dính record của turn trước."""
        # Turn 1: Có request
        self.server.set_active_turn(turn_id=1, query_id="Q1", stream="S3")
        self._send_request([{"role": "user", "content": "Câu hỏi turn 1"}])
        self.server.clear_active_turn()

        # Turn 2: KHÔNG có request gửi lên cloud (ví dụ local RAG)
        self.server.set_active_turn(turn_id=2, query_id="Q2", stream="S1")
        # không gửi request nào
        self.server.clear_active_turn()

        # Turn 3: Có request
        self.server.set_active_turn(turn_id=3, query_id="Q3", stream="S3")
        self._send_request([{"role": "user", "content": "Câu hỏi turn 3"}])
        self.server.clear_active_turn()

        # Kiểm chứng:
        recs_turn_1 = self.server.get_records_for_turn(turn_id=1)
        recs_turn_2 = self.server.get_records_for_turn(turn_id=2)
        recs_turn_3 = self.server.get_records_for_turn(turn_id=3)

        self.assertEqual(len(recs_turn_1), 1)
        self.assertEqual(recs_turn_1[0]["active_turn"]["turn_id"], 1)

        # Turn 2 tuyệt đối rỗng, KHÔNG ĐƯỢC trả về record của turn 1
        self.assertEqual(len(recs_turn_2), 0)

        self.assertEqual(len(recs_turn_3), 1)
        self.assertEqual(recs_turn_3[0]["active_turn"]["turn_id"], 3)


if __name__ == "__main__":
    unittest.main()
