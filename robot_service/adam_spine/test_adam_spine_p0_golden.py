from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

SPINE_DIR = Path(__file__).resolve().parent
if str(SPINE_DIR) not in sys.path:
    sys.path.insert(0, str(SPINE_DIR))

import adam_spine  # noqa: E402
from test_adam_spine import FakeSerial  # noqa: E402

GOLDEN_FIXTURE = SPINE_DIR / "tests" / "fixtures" / "p0_golden_dae927d.json"


def _run_golden_sequence(heal_pi_enable: bool, extra_origin_lines: bool = False):
    fake = FakeSerial()
    published_mqtt: list[dict[str, Any]] = []
    d = adam_spine.AdamSpineDaemon(
        mock=False,
        require_lidar=False,
        obstacle_stop_enabled=False,
        serial_factory=lambda: fake,
        heal_pi_enable=heal_pi_enable,
        heal_publish_override=published_mqtt.append,
    )
    assert d.connect_serial(now=1000.0) is True
    d.dispatch_line('{"type":"boot","boot_id":"b001","state":"IDLE","fault":0}')
    d.handle_tcp_line("CMD,0.0,0.0", now=1000.10)
    d.step_once(now=1000.12, dt=0.02)
    d.handle_tcp_line("CMD,1.2,1.2", now=1000.14)
    d.step_once(now=1000.16, dt=0.02)
    d.handle_tcp_line("ESTOP", now=1000.20)
    if extra_origin_lines:
        d.handle_tcp_line("ESTOP_ORIGIN,human_dash", now=1000.21)
    d.step_once(now=1000.22, dt=0.02)
    d.handle_tcp_line("RESET_ESTOP", now=1000.30)
    d.step_once(now=1000.32, dt=0.02)
    d.handle_tcp_line("FACE_TURN,7,0.30", now=1000.40)
    d.handle_tcp_line("FACE_CANCEL", now=1000.45)
    return d, fake, published_mqtt


def test_golden_replay_flag_off_matches_dae927d_exactly():
    expected = json.loads(GOLDEN_FIXTURE.read_text(encoding="utf-8"))
    d, fake, published_mqtt = _run_golden_sequence(heal_pi_enable=False)

    assert fake.tx_bytes.decode("utf-8", errors="replace") == expected["serial_tx"]
    assert d.drain_event_lines() == expected["event_lines"]
    assert d.drain_heal_lines(now=1001.0) == []
    assert published_mqtt == []
    assert d._power_thread is None
    assert d.manual_estop == expected["manual_estop"]
    assert d.emergency_stop == expected["emergency_stop"]


def test_estop_origin_tracker_invariant_matches_manual_estop():
    d = adam_spine.AdamSpineDaemon(mock=True, require_lidar=False, heal_pi_enable=False)
    assert d._estop_origin.latched == d.manual_estop is False

    # Orphan ESTOP_ORIGIN must NEVER latch manual_estop or tracker
    d.handle_tcp_line("ESTOP_ORIGIN,human_dash", now=100.0)
    assert d.manual_estop is False
    assert d._estop_origin.latched == d.manual_estop
    assert d._estop_origin.origin is None

    # Real ESTOP latches both
    d.handle_tcp_line("ESTOP", now=101.0)
    assert d.manual_estop is True
    assert d._estop_origin.latched == d.manual_estop
    assert d._estop_origin.origin == "human_legacy"

    # Relabel within 1.0s
    d.handle_tcp_line("ESTOP_ORIGIN,human_dash", now=101.3)
    assert d.manual_estop is True
    assert d._estop_origin.latched == d.manual_estop
    assert d._estop_origin.origin == "human_dash"

    # Reset clears both
    d.handle_tcp_line("RESET_ESTOP", now=102.0)
    assert d.manual_estop is False
    assert d._estop_origin.latched == d.manual_estop
    assert d._estop_origin.origin is None


def test_p0_flag_on_emits_heal_tcp_line_and_mqtt_payload():
    d, _fake, published_mqtt = _run_golden_sequence(heal_pi_enable=True, extra_origin_lines=True)
    lines = d.drain_heal_lines(now=1001.0)
    assert len(lines) >= 1
    assert lines[-1].startswith("HEAL,{")
    assert lines[-1].endswith("\n")
    payload = json.loads(lines[-1][len("HEAL,") :].strip())
    assert payload["v"] == 1
    assert "ts_wall" in payload and "ts_mono" in payload
    assert payload["heal_state"] == "NORMAL"
    assert len(published_mqtt) >= 1


def test_p0_mqtt_publishes_without_tcp_client_and_tracks_lost_s():
    published_mqtt: list[dict[str, Any]] = []
    d = adam_spine.AdamSpineDaemon(
        mock=True,
        require_lidar=False,
        heal_pi_enable=True,
        heal_publish_override=published_mqtt.append,
    )
    d._tcp_client_connected = False
    d._tcp_disconnected_since = 500.0

    p1 = d.tick_heal_telemetry(now=502.0)
    p2 = d.tick_heal_telemetry(now=505.5)
    assert p1 is not None and p2 is not None
    assert len(published_mqtt) == 2
    assert p1["link"] == {"laptop": "LOST", "lost_s": 2.0}
    assert p2["link"] == {"laptop": "LOST", "lost_s": 5.5}
    assert p2["link"]["lost_s"] > p1["link"]["lost_s"]
    assert p2["mode"] == "p0_shadow"


def test_heal_mqtt_publisher_sets_retained_lwt_and_republishes_on_reconnect():
    calls: list[tuple[str, Any]] = []

    class FakeClient:
        def __init__(self):
            self.on_connect = None

        def will_set(self, topic, payload=None, qos=0, retain=False):
            calls.append(("will_set", (topic, payload, qos, retain)))

        def publish(self, topic, payload=None, qos=0, retain=False):
            calls.append(("publish", (topic, payload, qos, retain)))
            return type("Info", (), {"rc": 0})()

    pub = adam_spine.HealMqttPublisher(host="127.0.0.1", port=1883)
    fc = FakeClient()
    pub._configure_client(fc)
    assert fc.on_connect is not None
    assert calls[0] == ("will_set", ("robot/system/heal/online", "0", 1, True))

    # First connect -> publishes retained "1"
    fc.on_connect(fc, None, None, 0)
    assert calls[1] == ("publish", ("robot/system/heal/online", "1", 1, True))

    # Publish a payload
    pub._publish_payload(fc, {"v": 1, "ts_wall": 1.0})
    assert calls[2][0] == "publish"
    assert calls[2][1][0] == "robot/system/heal"
    assert calls[2][1][3] is True  # retain=True

    # Simulate broker reconnect -> must republish BOTH retained "1" and latest payload
    calls.clear()
    fc.on_connect(fc, None, None, 0)
    assert calls[0] == ("publish", ("robot/system/heal/online", "1", 1, True))
    assert calls[1][0] == "publish"
    assert calls[1][1][0] == "robot/system/heal"
    assert calls[1][1][3] is True
