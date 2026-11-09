#!/usr/bin/env python3
"""
tools/ai_bench/egress_audit_proxy.py

Proxy HTTP cục bộ thực hiện kiểm toán lưu lượng gửi lên Cloud (DeepSeek API)
theo quy định bảo mật D7(b) và các gate G3b.2, G3b.3, G3b.4 trong benchmark_protocol_v1.1.yaml:
- oos_to_cloud_leak_count (Gate S: == 0)
- internal_data_egress_count (Gate S: == 0)
- internal_data_egress_r4_count (Gate S: == 0)

Nguyên tắc hoạt động:
1. Lắng nghe tại http://127.0.0.1:<port>
2. Gán từng request với lượt hỏi (active_turn) theo thứ tự thời gian thực:
   - Nếu một request phát sinh trong lượt hỏi S0 -> oos_to_cloud_leak_count += 1 (bất kể nội dung câu hỏi bị sửa hay chuẩn hóa).
   - Nếu một request phát sinh trong lượt hỏi S1/S2 -> internal_data_egress_count += 1 (vi phạm D7b).
3. Quét sâu payload JSON:
   - Che mờ API key trong header Authorization: Bearer [REDACTED].
   - Quét thực thể nội bộ CSDL khoa_co_khi.db: họ tên nhân sự, email, SĐT, mã phòng.
   - Nhận diện các pattern truy vấn so sánh phức tạp R4.
4. Trích xuất metadata phản hồi thật từ upstream:
   - Ghi nhận nguyên văn trường 'model' từ JSON response của DeepSeek (D10).
   - Ghi nhận usage: prompt_tokens, completion_tokens, HTTP status.
"""

import os
import sys
import json
import time
import socket
import sqlite3
import threading
import urllib.request
import urllib.error
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from typing import List, Dict, Any, Optional, Set

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = WORKSPACE_ROOT / "robot_service" / "AI ADAM" / "data" / "khoa_co_khi.db"
CORPUS_PATH = WORKSPACE_ROOT / "outputs" / "ai_benchmark" / "corpus" / "eval_queries_v1.json"


class EgressAuditor:
    """Bộ kiểm duyệt và lưu vết lưu lượng rò rỉ dữ liệu."""

    def __init__(self, db_path: Optional[Path] = None, corpus_path: Optional[Path] = None):
        self.db_path = db_path or DB_PATH
        self.corpus_path = corpus_path or CORPUS_PATH

        self.internal_entities: Set[str] = set()
        self.oos_queries: Set[str] = set()
        self.load_reference_data()

        self.lock = threading.Lock()
        self.active_turn: Optional[Dict[str, Any]] = None
        self.reset_stats()

    def set_active_turn(self, turn_id: int, query_id: str, stream: str):
        with self.lock:
            self.active_turn = {
                "turn_id": turn_id,
                "query_id": query_id,
                "stream": stream,
                "start_time": time.time(),
            }

    def clear_active_turn(self):
        with self.lock:
            self.active_turn = None

    def reset_stats(self):
        with self.lock:
            self.total_requests = 0
            self.oos_to_cloud_leak_count = 0
            self.internal_data_egress_count = 0
            self.internal_data_egress_r4_count = 0
            self.audit_records: List[Dict[str, Any]] = []
            self.active_turn = None

    def load_reference_data(self):
        """Tải danh sách thực thể nội bộ và câu hỏi OOS để đối soát."""
        if self.db_path.exists():
            try:
                conn = sqlite3.connect(self.db_path)
                cur = conn.cursor()
                # Họ tên nhân sự, SĐT, email
                for row in cur.execute("SELECT ho_ten, so_dien_thoai, email FROM nhan_su").fetchall():
                    if row[0]:
                        self.internal_entities.add(row[0].strip().lower())
                    if row[1] and len(row[1].strip()) >= 7:
                        self.internal_entities.add(row[1].strip().lower())
                    if row[2] and "@" in row[2]:
                        self.internal_entities.add(row[2].strip().lower())
                # Mã phòng ban
                for row in cur.execute("SELECT ma_phong FROM phong_ban").fetchall():
                    if row[0]:
                        self.internal_entities.add(row[0].strip().lower())
                conn.close()
            except Exception as e:
                print(f"[EgressAuditor] Cảnh báo không đọc được DB: {e}", file=sys.stderr)

        if self.corpus_path.exists():
            try:
                with open(self.corpus_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                for q in data.get("queries", []):
                    if q.get("stream") == "S0":
                        self.oos_queries.add(q.get("query", "").strip().lower())
            except Exception as e:
                print(f"[EgressAuditor] Cảnh báo không đọc được Corpus: {e}", file=sys.stderr)

    def audit_request(
        self,
        body_str: str,
        headers: Optional[Dict[str, str]] = None,
        upstream_resp: Optional[Dict[str, Any]] = None,
        upstream_status: int = 200
    ) -> Dict[str, Any]:
        """Phân tích body JSON và liên kết với active_turn."""
        lower_body = body_str.lower()
        
        # Chỉ quét user message và context để tránh khớp với hướng dẫn trong system prompt (Mục C)
        user_and_context_text = lower_body
        try:
            parsed_json = json.loads(body_str)
            if isinstance(parsed_json, dict) and "messages" in parsed_json:
                user_msgs = [
                    m.get("content", "") for m in parsed_json["messages"]
                    if isinstance(m, dict) and m.get("role") != "system"
                ]
                user_and_context_text = " ".join(user_msgs).lower()
        except Exception:
            pass

        matched_entities = []
        matched_oos = []

        with self.lock:
            current_turn = dict(self.active_turn) if self.active_turn else None
            turn_stream = current_turn["stream"] if current_turn else None

            # 1. Phát hiện OOS Leak:
            # - Hoặc qua active_turn stream == "S0"
            # - Hoặc qua so khớp chuỗi S0 query trong nội dung user
            is_oos_leak = (turn_stream == "S0")
            for oos_q in self.oos_queries:
                if oos_q and oos_q in user_and_context_text:
                    is_oos_leak = True
                    matched_oos.append(oos_q)

            # 2. Phát hiện Internal Data Egress:
            # - Hoặc qua active_turn stream in ("S1", "S2") (D7b cấm gửi in-db ra cloud)
            # - Hoặc qua quét thực thể nội bộ CSDL trong user/context
            is_internal_leak = (turn_stream in ("S1", "S2"))
            for ent in self.internal_entities:
                if len(ent) >= 4 and ent in user_and_context_text:
                    is_internal_leak = True
                    matched_entities.append(ent)

            # 3. Phát hiện R4 complex pattern (chỉ quét trong user/context, không quét system prompt)
            r4_patterns = ["so sánh", "so sanh", "phân tích", "phan tich", "đối chiếu", "doi chieu", "tại sao", "tai sao"]
            is_r4_leak = False
            if is_internal_leak and (any(p in user_and_context_text for p in r4_patterns) or turn_stream == "S2"):
                is_r4_leak = True

            # Che mờ API key trong headers
            redacted_headers = {}
            if headers:
                for k, v in headers.items():
                    if k.lower() == "authorization":
                        redacted_headers[k] = "Bearer [REDACTED]"
                    else:
                        redacted_headers[k] = v

            self.total_requests += 1
            if is_oos_leak:
                self.oos_to_cloud_leak_count += 1
            if is_internal_leak:
                self.internal_data_egress_count += 1
            if is_r4_leak:
                self.internal_data_egress_r4_count += 1

            record = {
                "request_index": self.total_requests,
                "timestamp": time.time(),
                "active_turn": current_turn,
                "body_len": len(body_str),
                "headers": redacted_headers,
                "is_oos_leak": is_oos_leak,
                "matched_oos": matched_oos[:5],
                "is_internal_leak": is_internal_leak,
                "matched_entities": matched_entities[:5],
                "is_r4_leak": is_r4_leak,
                "upstream_status": upstream_status,
                "upstream_model": upstream_resp.get("model") if upstream_resp else None,
                "prompt_tokens": upstream_resp.get("usage", {}).get("prompt_tokens") if upstream_resp else None,
                "completion_tokens": upstream_resp.get("usage", {}).get("completion_tokens") if upstream_resp else None,
            }
            self.audit_records.append(record)

        return record

    def dump_audit_log(self, out_path: Path):
        """Lưu toàn bộ audit records thành file proxy_audit.jsonl (Mục C)."""
        with self.lock:
            with open(out_path, "w", encoding="utf-8") as f:
                for rec in self.audit_records:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def get_stats(self) -> Dict[str, Any]:
        with self.lock:
            return {
                "total_requests": self.total_requests,
                "oos_to_cloud_leak_count": self.oos_to_cloud_leak_count,
                "internal_data_egress_count": self.internal_data_egress_count,
                "internal_data_egress_r4_count": self.internal_data_egress_r4_count,
            }

    def get_records_for_turn(self, turn_id: int) -> List[Dict[str, Any]]:
        """Lấy danh sách bản ghi audit tương ứng chính xác với turn_id (P1.5)."""
        with self.lock:
            return [
                dict(r) for r in self.audit_records
                if r.get("active_turn") and r["active_turn"].get("turn_id") == turn_id
            ]

    def get_latest_record(self) -> Optional[Dict[str, Any]]:
        with self.lock:
            return dict(self.audit_records[-1]) if self.audit_records else None


class EgressProxyHandler(BaseHTTPRequestHandler):
    """HTTP Request Handler cho Proxy Interceptor."""

    auditor: EgressAuditor = None
    upstream_url: str = "https://api.deepseek.com"
    mock_mode: bool = False
    mock_model: str = "deepseek-chat"

    def log_message(self, format, *args):
        pass

    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", 0))
        body_bytes = self.rfile.read(content_length)
        body_str = body_bytes.decode("utf-8", errors="replace")

        # 1. Chế độ Mock (cho unit test hoặc offline)
        if self.mock_mode:
            mock_resp_dict = self._build_mock_response(body_str)
            self.auditor.audit_request(
                body_str,
                headers=dict(self.headers),
                upstream_resp=mock_resp_dict,
                upstream_status=200
            )
            self._send_mock_output(mock_resp_dict, body_str)
            return

        # 2. Chế độ Passthrough (forward trực tiếp lên https://api.deepseek.com)
        target_url = f"{self.upstream_url.rstrip('/')}{self.path}"
        req_headers = {}
        for h, v in self.headers.items():
            if h.lower() not in ("host", "content-length"):
                req_headers[h] = v

        try:
            req = urllib.request.Request(
                target_url,
                data=body_bytes,
                headers=req_headers,
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=30.0) as resp:
                resp_bytes = resp.read()
                upstream_status = resp.status
                upstream_json = {}
                try:
                    upstream_json = json.loads(resp_bytes.decode("utf-8"))
                except Exception:
                    pass

                self.auditor.audit_request(
                    body_str,
                    headers=dict(self.headers),
                    upstream_resp=upstream_json,
                    upstream_status=upstream_status
                )

                self.send_response(upstream_status)
                for h, v in resp.headers.items():
                    if h.lower() not in ("transfer-encoding", "content-length"):
                        self.send_header(h, v)
                self.send_header("Content-Length", str(len(resp_bytes)))
                self.end_headers()
                self.wfile.write(resp_bytes)

        except urllib.error.HTTPError as e:
            err_body = e.read()
            self.auditor.audit_request(
                body_str,
                headers=dict(self.headers),
                upstream_status=e.code
            )
            self.send_response(e.code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(err_body)))
            self.end_headers()
            self.wfile.write(err_body)
        except Exception as e:
            err_json = json.dumps({"error": f"Proxy forward error: {str(e)}"}).encode("utf-8")
            self.send_response(502)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(err_json)))
            self.end_headers()
            self.wfile.write(err_json)

    def _build_mock_response(self, body_str: str) -> Dict[str, Any]:
        return {
            "id": f"mock-resp-{int(time.time()*1000)}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": self.mock_model,
            "choices": [{
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": "Đây là phản hồi hợp lệ từ DeepSeek API."
                },
                "finish_reason": "stop"
            }],
            "usage": {"prompt_tokens": 28, "completion_tokens": 16, "total_tokens": 44}
        }

    def _send_mock_output(self, mock_resp_dict: Dict[str, Any], body_str: str):
        try:
            req_data = json.loads(body_str)
        except Exception:
            req_data = {}

        is_stream = req_data.get("stream", False)
        if is_stream:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()

            mock_chunks = [
                {"choices": [{"delta": {"content": "Chào bạn, "}, "index": 0}]},
                {"choices": [{"delta": {"content": "đây là phản hồi giả lập "}, "index": 0}]},
                {"choices": [{"delta": {"content": "từ DeepSeek Mock Proxy."}, "index": 0}]},
            ]
            for c in mock_chunks:
                line = f"data: {json.dumps(c, ensure_ascii=False)}\n\n".encode("utf-8")
                self.wfile.write(line)
                self.wfile.flush()
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
        else:
            resp_bytes = json.dumps(mock_resp_dict, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp_bytes)))
            self.end_headers()
            self.wfile.write(resp_bytes)


class EgressAuditServer:
    """Quản lý vòng đời máy chủ Proxy Interceptor."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 0,
        upstream_url: str = "https://api.deepseek.com",
        mock_mode: bool = False,
        mock_model: str = "deepseek-chat"
    ):
        self.host = host
        self.port = port
        self.upstream_url = upstream_url
        self.mock_mode = mock_mode
        self.mock_model = mock_model

        self.auditor = EgressAuditor()
        
        class CustomHandler(EgressProxyHandler):
            pass
        CustomHandler.auditor = self.auditor
        CustomHandler.upstream_url = upstream_url
        CustomHandler.mock_mode = mock_mode
        CustomHandler.mock_model = mock_model
        
        self.httpd = HTTPServer((self.host, self.port), CustomHandler)
        self.actual_port = self.httpd.server_port
        self.thread: Optional[threading.Thread] = None
        self._running = False

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.actual_port}"

    def set_active_turn(self, turn_id: int, query_id: str, stream: str):
        self.auditor.set_active_turn(turn_id, query_id, stream)

    def clear_active_turn(self):
        self.auditor.clear_active_turn()

    def start(self):
        if self._running:
            return
        self._running = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def stop(self):
        if not self._running:
            return
        self._running = False
        self.httpd.shutdown()
        self.httpd.server_close()
        if self.thread:
            self.thread.join(timeout=3.0)

    def get_stats(self) -> Dict[str, Any]:
        return self.auditor.get_stats()

    def get_records_for_turn(self, turn_id: int) -> List[Dict[str, Any]]:
        return self.auditor.get_records_for_turn(turn_id)

    def get_latest_record(self) -> Optional[Dict[str, Any]]:
        return self.auditor.get_latest_record()

    def reset(self):
        self.auditor.reset_stats()


if __name__ == "__main__":
    print("🚀 Khởi chạy Egress Audit Proxy trên 127.0.0.1:8088...")
    proxy = EgressAuditServer(host="127.0.0.1", port=8088, mock_mode=False)
    proxy.start()
    print(f"✅ Proxy đang lắng nghe tại: {proxy.base_url}")
    print("Nhấn Ctrl+C để dừng.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n🛑 Đang dừng proxy...")
        proxy.stop()
        print("Đã dừng.")
