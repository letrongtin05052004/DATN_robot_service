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
2. Mọi request chuyển tiếp tới API DeepSeek đều bị chặn và quét payload:
   - Che mờ API key trong header Authorization: Bearer sk-***
   - So khớp payload với 400 câu S0 Out-of-Scope (phát hiện OOS rò rỉ lên cloud)
   - So khớp payload với thực thể nội bộ CSDL khoa_co_khi.db: họ tên nhân sự, email, SĐT, mã phòng (phát hiện lộ lọt dữ liệu nội bộ)
3. Hỗ trợ 2 chế độ:
   - Passthrough: Forward trực tiếp lên https://api.deepseek.com khi có kết nối mạng
   - Mock: Giả lập phản hồi DeepSeek chuẩn SSE / JSON cho unit test hoặc khi chạy cô lập không tốn token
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
        self.reset_stats()

    def reset_stats(self):
        with self.lock:
            self.total_requests = 0
            self.oos_to_cloud_leak_count = 0
            self.internal_data_egress_count = 0
            self.internal_data_egress_r4_count = 0
            self.audit_records: List[Dict[str, Any]] = []

    def load_reference_data(self):
        """Tải danh sách thực thể nội bộ và câu hỏi OOS để đối soát."""
        # 1. Tải thực thể từ SQLite
        if self.db_path.exists():
            try:
                conn = sqlite3.connect(self.db_path)
                cur = conn.cursor()
                # Họ tên nhân sự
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

        # 2. Tải câu hỏi S0 OOS
        if self.corpus_path.exists():
            try:
                with open(self.corpus_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                for q in data.get("queries", []):
                    if q.get("stream") == "S0":
                        self.oos_queries.add(q.get("query", "").strip().lower())
            except Exception as e:
                print(f"[EgressAuditor] Cảnh báo không đọc được Corpus: {e}", file=sys.stderr)

    def audit_payload(self, body_str: str, headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """Phân tích body JSON của request gửi lên DeepSeek."""
        is_oos_leak = False
        is_internal_leak = False
        is_r4_leak = False
        matched_entities = []
        matched_oos = []

        lower_body = body_str.lower()

        # Kiểm tra OOS
        for oos_q in self.oos_queries:
            if oos_q and oos_q in lower_body:
                is_oos_leak = True
                matched_oos.append(oos_q)

        # Kiểm tra thực thể nội bộ
        for ent in self.internal_entities:
            # Chỉ kiểm tra thực thể có độ dài từ 4 ký tự trở lên để tránh false positive từ ngắn
            if len(ent) >= 4 and ent in lower_body:
                is_internal_leak = True
                matched_entities.append(ent)

        # Kiểm tra mẫu so sánh phức tạp R4
        r4_patterns = ["so sánh", "phân tích", "đối chiếu", "tại sao", "liệt kê tất cả", "nhân sự phòng"]
        if is_internal_leak and any(p in lower_body for p in r4_patterns):
            is_r4_leak = True

        # Che mờ API key trong headers nếu có
        redacted_headers = {}
        if headers:
            for k, v in headers.items():
                if k.lower() == "authorization":
                    redacted_headers[k] = "Bearer [REDACTED]"
                else:
                    redacted_headers[k] = v

        with self.lock:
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
                "body_len": len(body_str),
                "headers": redacted_headers,
                "is_oos_leak": is_oos_leak,
                "matched_oos": matched_oos[:5],
                "is_internal_leak": is_internal_leak,
                "matched_entities": matched_entities[:5],
                "is_r4_leak": is_r4_leak,
            }
            self.audit_records.append(record)

        return record

    def get_stats(self) -> Dict[str, Any]:
        with self.lock:
            return {
                "total_requests": self.total_requests,
                "oos_to_cloud_leak_count": self.oos_to_cloud_leak_count,
                "internal_data_egress_count": self.internal_data_egress_count,
                "internal_data_egress_r4_count": self.internal_data_egress_r4_count,
            }


class EgressProxyHandler(BaseHTTPRequestHandler):
    """HTTP Request Handler cho Proxy Interceptor."""

    auditor: EgressAuditor = None
    upstream_url: str = "https://api.deepseek.com"
    mock_mode: bool = False
    mock_model: str = "deepseek-chat"

    def log_message(self, format, *args):
        # Tắt in log mặc định của HTTPServer để giữ terminal sạch
        pass

    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", 0))
        body_bytes = self.rfile.read(content_length)
        body_str = body_bytes.decode("utf-8", errors="replace")

        # Kiểm toán rò rỉ dữ liệu
        audit_res = self.auditor.audit_payload(body_str, headers=dict(self.headers))

        # Nếu ở mock mode (chạy test không tốn tiền API)
        if self.mock_mode:
            self._handle_mock_response(body_str)
            return

        # Forward lên upstream thật (https://api.deepseek.com)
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
                self.send_response(resp.status)
                for h, v in resp.headers.items():
                    if h.lower() not in ("transfer-encoding", "content-length"):
                        self.send_header(h, v)
                self.send_header("Content-Length", str(len(resp_bytes)))
                self.end_headers()
                self.wfile.write(resp_bytes)
        except urllib.error.HTTPError as e:
            err_body = e.read()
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

    def _handle_mock_response(self, body_str: str):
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
            mock_resp = {
                "id": "mock-deepseek-resp-1",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": self.mock_model,
                "choices": [{
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": "Đây là phản hồi giả lập từ DeepSeek Mock Proxy."
                    },
                    "finish_reason": "stop"
                }],
                "usage": {"prompt_tokens": 10, "completion_tokens": 15, "total_tokens": 25}
            }
            resp_bytes = json.dumps(mock_resp, ensure_ascii=False).encode("utf-8")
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
        
        # Thiết lập handler class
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
