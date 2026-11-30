"""Integration tests for Task 6: Role x Endpoint matrix, CSRF, CSV BOM, and WS /ws."""

from __future__ import annotations

import json
from pathlib import Path
from fastapi.testclient import TestClient
import pytest
from starlette.websockets import WebSocketDisconnect

from cdt14_dashboard.app import create_app
from cdt14_dashboard.config import load_config
from cdt14_dashboard.hashpw import write_default_toml


def _make_client(tmp_path: Path, backup_running: bool = False, extra_env: dict | None = None) -> TestClient:
    toml_path = write_default_toml(tmp_path / "cdt14.toml", iterations=1000)
    env = {"CDT14_VAR_DIR": str(tmp_path / "var"), "CDT14_ALLOWED_HOSTS": "testserver,127.0.0.1,localhost"}
    if extra_env:
        env.update(extra_env)
    cfg = load_config(toml_path=toml_path, env=env)
    app = create_app(cfg, backup_check=lambda: backup_running)
    return TestClient(app)


ORIGIN_HDR = {"Origin": "http://testserver"}


def _login(client: TestClient, user: str, password: str):
    return client.post(
        "/api/auth/login",
        json={"user": user, "password": password},
        headers=ORIGIN_HDR,
    )


def test_health_public_and_unauthenticated_api_returns_401(tmp_path: Path):
    with _make_client(tmp_path) as c:
        assert c.get("/api/health").status_code == 200
        assert c.get("/api/auth/me").status_code == 401
        assert c.get("/api/ai/cost").status_code == 401
        assert c.post("/api/control/estop", json={"source": "button"}, headers=ORIGIN_HDR).status_code == 401


def test_login_cookie_flags_and_csrf_origin_and_dns_rebinding_rejection(tmp_path: Path):
    with _make_client(tmp_path) as c:
        # Missing Origin header rejected on mutating route (B3)
        no_origin = c.post("/api/auth/login", json={"user": "CDT14", "password": "123"})
        assert no_origin.status_code == 403

        # DNS rebinding: matching Origin and Host for untrusted domain rejected (B3)
        rebind = c.post(
            "/api/auth/login",
            json={"user": "CDT14", "password": "123"},
            headers={"Origin": "http://evil.example", "Host": "evil.example"},
        )
        assert rebind.status_code == 403

        r = _login(c, "CDT14", "123")
        assert r.status_code == 200
        set_cookie = r.headers.get("set-cookie", "").lower()
        assert "cdt14_sid=" in set_cookie
        assert "httponly" in set_cookie
        assert "samesite=lax" in set_cookie

        # Foreign origin blocked on mutating route
        bad = c.post(
            "/api/control/lease",
            json={"action": "acquire"},
            headers={"Origin": "https://evil.example"},
        )
        assert bad.status_code == 403


def test_role_endpoint_matrix_viewer_gets_403_on_all_op_routes_but_200_on_estop(tmp_path: Path):
    op_routes = [
        ("POST", "/api/control/lease", {"action": "acquire"}),
        ("POST", "/api/control/mode", {"mode": "AUTO"}),
        ("POST", "/api/control/estop/reset", {"hold_ms": 1000}),
        ("POST", "/api/nav/goto", {"name": "diem_1"}),
        ("POST", "/api/nav/cancel", None),
        ("POST", "/api/nav/resume", None),
        ("POST", "/api/nav/teachpoints", {"name": "diem_3"}),
        ("POST", "/api/media/mic", {"enabled": False}),
        ("POST", "/api/media/speaker", {"enabled": False, "volume": 50}),
        ("POST", "/api/media/vad", {"threshold_dbfs": -35}),
        ("POST", "/api/media/camera", {"stream": False}),
        ("POST", "/api/media/tts", {"text": "test"}),
        ("POST", "/api/diag/action", {"action": "reset_costmap"}),
        ("POST", "/api/ai/inject", {"text": "xin chào"}),
        ("POST", "/api/ai/routing", {"mode": "local_only"}),
        ("POST", "/api/ai/cost/budget", {"daily_budget_usd": 0.1, "auto_fallback_local_only": True}),
        ("POST", "/api/ai/cost/reset_day", {"confirm": True}),
    ]
    with _make_client(tmp_path) as c:
        assert _login(c, "fmeiuh", "12345").status_code == 200

        # VIEWER can read and ping ESP32
        assert c.get("/api/auth/me").json()["role"] == "VIEWER"
        assert c.post("/api/diag/action", json={"action": "ping_esp32"}, headers=ORIGIN_HDR).status_code == 200

        # VIEWER blocked on every OP route
        for method, path, body in op_routes:
            res = (
                c.request(method, path, json=body, headers=ORIGIN_HDR)
                if body is not None
                else c.request(method, path, headers=ORIGIN_HDR)
            )
            assert res.status_code == 403, f"Expected 403 for VIEWER on {method} {path}, got {res.status_code}"

        # VIEWER CAN trigger global E-STOP
        estop_res = c.post("/api/control/estop", json={"source": "button"}, headers=ORIGIN_HDR)
        assert estop_res.status_code == 200
        assert estop_res.json()["estop"] is True


def test_ws_auth_4401_and_hello_telemetry_ping_and_session_expiry(tmp_path: Path):
    with _make_client(tmp_path) as c:
        # Missing Origin rejected with 4403 (B3)
        with pytest.raises(WebSocketDisconnect) as exc0:
            with c.websocket_connect("/ws"):
                pass
        assert exc0.value.code == 4403

        # Unauthenticated WS with valid Origin closes with 4401
        with pytest.raises(WebSocketDisconnect) as exc:
            with c.websocket_connect("/ws", headers=ORIGIN_HDR):
                pass
        assert exc.value.code == 4401

        assert _login(c, "CDT14", "123").status_code == 200
        assert c.post("/api/control/lease", json={"action": "acquire"}, headers=ORIGIN_HDR).status_code == 200
        with c.websocket_connect("/ws", headers=ORIGIN_HDR) as ws:
            hello = ws.receive_json()
            assert hello["t"] == "hello"
            assert hello["user"] == "CDT14"
            assert hello["role"] == "OPERATOR"

            ws.send_json({"t": "ping", "id": 7})
            got_pong = False
            got_tel = False
            for _ in range(15):
                msg = ws.receive_json()
                if msg["t"] == "pong" and msg["id"] == 7:
                    got_pong = True
                elif msg["t"] == "telemetry":
                    raw = json.dumps(msg, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                    assert len(raw) <= 3072
                    got_tel = True
                if got_pong and got_tel:
                    break
            assert got_pong and got_tel

            # C3: Malformed WS frames (non-dict JSON, bad types) must NOT crash WS
            ws.send_json([1, 2, 3])
            ws.send_json({"t": "teleop_cmd", "vx": "bad", "wz": None, "seq": "nope"})
            ws.send_json({"t": "ping", "id": 8})
            got_pong8 = False
            for _ in range(15):
                msg = ws.receive_json()
                if msg["t"] == "pong" and msg["id"] == 8:
                    got_pong8 = True
                    break
            assert got_pong8

            # B4: Invalidate session server-side, next WS message must release lease & close 4401
            c.app.state.auth._sessions.clear()
            ws.send_json({"t": "ping", "id": 99})
            with pytest.raises(WebSocketDisconnect) as exc_exp:
                for _ in range(10):
                    ws.receive_json()
            assert exc_exp.value.code == 4401
            assert c.app.state.lease.current is None


def test_auto_cancel_on_operator_loss(tmp_path: Path):
    import time

    with _make_client(tmp_path, extra_env={"CDT14_AUTO_CANCEL_LOSS_S": "0.2"}) as c:
        assert _login(c, "CDT14", "123").status_code == 200
        assert c.post("/api/control/lease", json={"action": "acquire"}, headers=ORIGIN_HDR).status_code == 200
        assert c.post("/api/control/mode", json={"mode": "AUTO"}, headers=ORIGIN_HDR).status_code == 200
        assert c.post("/api/nav/goto", json={"name": "X03.01A"}, headers=ORIGIN_HDR).status_code == 200
        assert c.app.state.state_store.nav["state"] == "NAVIGATING"

        # Release lease while AUTO nav is active -> auto-cancels after timeout
        assert c.post("/api/control/lease", json={"action": "release"}, headers=ORIGIN_HDR).status_code == 200
        time.sleep(2.3)
        assert c.app.state.state_store.nav["state"] == "CANCELED"
        assert any(e["action"] == "nav.auto_cancel_operator_loss" for e in c.app.state.audit.recent())


def test_csv_export_has_utf8_bom_and_spec_columns(tmp_path: Path):
    with _make_client(tmp_path) as c:
        assert _login(c, "fmeiuh", "12345").status_code == 200
        res = c.get("/api/ai/cost/export.csv")
        assert res.status_code == 200
        assert res.text.startswith("\ufefftimestamp,turn_id,model,route_mode,reason,prompt_cache_hit_tokens,prompt_cache_miss_tokens,completion_tokens,usage_source,cost_usd,cost_vnd")
