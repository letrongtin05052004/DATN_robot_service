from __future__ import annotations

import threading
import time
from fastapi.testclient import TestClient

from cdt14_dashboard.app import create_app
from cdt14_dashboard.config import load_config
from cdt14_dashboard.hashpw import write_default_toml
from cdt14_dashboard.mqtt_client import handle_mqtt_message
from cdt14_dashboard.ros_node import HealAckWaiter
from cdt14_dashboard.state import StateStore


class FakeClock:
    def __init__(self, t: float = 100.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def test_mqtt_heal_freshness_rejects_retained_lwt_offline_and_stale_seq():
    clk = FakeClock(100.0)
    st = StateStore(clock=clk, empty_defaults=True)

    # Initial retained packet MUST remain STALE until a live packet arrives (no RTC trust)
    handle_mqtt_message(
        "robot/system/heal",
        b'{"v":1,"boot_id":"a1b2c3d4","seq":10,"heal_state":"NORMAL","ts_wall":999999}',
        st,
        retain=True,
    )
    assert st.source_status("heal") == "stale"

    # Live packet with seq=11 -> OK
    handle_mqtt_message(
        "robot/system/heal/online",
        b"1",
        st,
        retain=False,
    )
    handle_mqtt_message(
        "robot/system/heal",
        b'{"v":1,"boot_id":"a1b2c3d4","seq":11,"heal_state":"NORMAL","ts_wall":1}',
        st,
        retain=False,
    )
    assert st.source_status("heal") == "ok"

    # Duplicate/older seq does NOT refresh RX clock
    clk.advance(6.0)
    handle_mqtt_message(
        "robot/system/heal",
        b'{"v":1,"boot_id":"a1b2c3d4","seq":11,"heal_state":"NORMAL"}',
        st,
        retain=False,
    )
    assert st.source_status("heal") == "stale"

    # Higher seq refreshes -> OK, then LWT offline=0 forces STALE immediately
    handle_mqtt_message(
        "robot/system/heal",
        b'{"v":1,"boot_id":"a1b2c3d4","seq":12,"heal_state":"HOLD"}',
        st,
        retain=False,
    )
    assert st.source_status("heal") == "ok"
    handle_mqtt_message("robot/system/heal/online", b"0", st, retain=True)
    assert st.source_status("heal") == "stale"


def test_heal_ack_waiter_retries_and_handles_late_ack_and_timeout():
    waiter = HealAckWaiter()
    attempts = 0

    def _send_and_reply_on_second():
        nonlocal attempts
        attempts += 1
        if attempts == 2:
            threading.Timer(
                0.02,
                lambda: waiter.on_ack({"cmd_id": "c-late", "ok": True, "code": "OK", "epoch": "b1-0002"}),
            ).start()
        return True

    res = waiter.send_and_wait("c-late", _send_and_reply_on_second, retries=3, retry_interval_s=0.06)
    assert attempts == 2
    assert res["ok"] is True and res["code"] == "OK"

    # Timeout case
    res_to = waiter.send_and_wait("c-miss", lambda: True, retries=2, retry_interval_s=0.02)
    assert res_to["ok"] is False and res_to["code"] == "TIMEOUT"


ORIGIN_HDR = {"Origin": "http://testserver"}


def _login(client: TestClient, user: str, pw: str) -> None:
    r = client.post("/api/auth/login", json={"user": user, "password": pw}, headers=ORIGIN_HDR)
    assert r.status_code == 200


def test_api_heal_ack_enforces_operator_role_and_control_lease(tmp_path):
    toml_path = write_default_toml(tmp_path / "cdt14.toml", iterations=1000)
    cfg = load_config(
        toml_path=toml_path,
        env={
            "CDT14_MOCK": "1",
            "CDT14_VAR_DIR": str(tmp_path / "var"),
            "CDT14_ALLOWED_HOSTS": "testserver,127.0.0.1,localhost",
        },
    )
    app = create_app(cfg, backup_check=lambda: False)
    with TestClient(app) as client:
        # VIEWER forbidden (403)
        _login(client, "fmeiuh", "12345")
        r_v = client.post("/api/heal/ack", json={"key": "*"}, headers=ORIGIN_HDR)
        assert r_v.status_code == 403

        # OPERATOR without lease -> 403 LEASE_REQUIRED
        _login(client, "CDT14", "123")
        r_nl = client.post("/api/heal/ack", json={"key": "*"}, headers=ORIGIN_HDR)
        assert r_nl.status_code == 403

        # Acquire lease -> 200 OK
        r_l = client.post("/api/control/lease", json={"action": "acquire"}, headers=ORIGIN_HDR)
        assert r_l.status_code == 200
        r_ok = client.post("/api/heal/ack", json={"key": "esp:STALL1"}, headers=ORIGIN_HDR)
        assert r_ok.status_code == 200
        body = r_ok.json()
        assert body["ok"] is True and body["code"] == "OK"
