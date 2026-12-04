from __future__ import annotations

from http.server import HTTPServer
import json
import os
import threading
import urllib.error
import urllib.request

from src import camera_server


def test_set_and_get_conversation_status_updates_timestamp():
    camera_server.set_conversation_active(False, now=100.0)
    assert camera_server.get_conversation_status() == {"active": False, "last_activity_ts": 100.0}

    camera_server.set_conversation_active(True, now=250.5)
    assert camera_server.get_conversation_status() == {"active": True, "last_activity_ts": 250.5}


def test_internal_ai_conversation_http_auth_and_payload(monkeypatch):
    monkeypatch.setenv("CDT14_INTERNAL_TOKEN", "test-secret-token")
    camera_server.set_conversation_active(True, now=1700000123.5)

    srv = HTTPServer(("127.0.0.1", 0), camera_server.AvatarHTTPRequestHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        url = f"http://127.0.0.1:{port}/internal/ai/conversation"
        # Missing token -> 401
        try:
            urllib.request.urlopen(url, timeout=2.0)
            raise AssertionError("Expected HTTP 401 without token")
        except urllib.error.HTTPError as e:
            assert e.code == 401

        # Valid X-CDT14-Token -> 200 with active & last_activity_ts
        req = urllib.request.Request(url, headers={"X-CDT14-Token": "test-secret-token"})
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            assert resp.status == 200
            body = json.loads(resp.read().decode("utf-8"))
        assert body["ok"] is True
        assert body["active"] is True
        assert body["last_activity_ts"] == 1700000123.5
    finally:
        srv.shutdown()
        srv.server_close()
