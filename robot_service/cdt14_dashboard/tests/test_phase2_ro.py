"""Unit tests for Phase 2: Read-Only ROS 2 parsers, MQTT real schemas, R1-R7 guarantees."""

from __future__ import annotations

import json
from pathlib import Path
from fastapi.testclient import TestClient

from cdt14_dashboard.app import create_app
from cdt14_dashboard.config import load_config
from cdt14_dashboard.hashpw import write_default_toml
from cdt14_dashboard.mqtt_client import handle_mqtt_message
from cdt14_dashboard.ros_node import (
    downsample_laserscan_180,
    occupancy_grid_to_png,
    parse_adam_telemetry_json,
    parse_collision_state,
)
from cdt14_dashboard.state import StateStore
from cdt14_dashboard.waypoints import load_waypoints_yaml


class FakeClock:
    def __init__(self, t: float = 100.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def test_load_real_floor_x3_waypoints_yaml():
    data = load_waypoints_yaml()
    assert data["map_id"] == "floor_x3_map"
    assert {"home", "X03.01A", "X03.07", "X03.12"}.issubset(set(data["waypoints"].keys()))
    assert len(data["waypoints"]) == 15
    assert len(data["waypoints"]["X03.01A"]["pose"]) == 3


def test_ros_laserscan_downsample_and_map_png_and_telemetry_parser():
    ranges = [1.5] * 360
    ranges[0] = 0.42
    bins, fmin = downsample_laserscan_180(ranges, angle_min=0.0, angle_increment=2 * 3.14159265 / 360)
    assert len(bins) == 180
    assert abs(fmin - 0.42) < 0.01

    png, sha = occupancy_grid_to_png(4, 3, [0, 100, -1, 0] * 3)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(sha) == 16

    st = StateStore(empty_defaults=True)
    ok = parse_adam_telemetry_json(
        json.dumps({"v_bat_mv": 23150, "imu_valid": True, "t_seq_drops": 2, "tx_dropped": 1, "esp_state": "READY", "esp_fault": 0, "vel_l": 0.15, "vel_r": 0.17}),
        st,
    )
    assert ok is True
    assert st.health["esp32"]["esp_state"] == "READY"
    assert st.health["esp32"]["t_seq_drops"] == 2
    assert st.vel["v_l_mmps"] == 150
    assert st.vel["v_r_mmps"] == 170
    assert parse_collision_state(1) == "stop"
    assert parse_collision_state(2) == "slowdown"
    assert parse_collision_state(0) == "none"


def test_mqtt_parsers_match_real_emotion_detection_and_battery_schemas():
    st = StateStore(empty_defaults=True)
    handle_mqtt_message("robot/system/battery", json.dumps({"voltage_v": 23.4, "percent": None, "percent_state": "unknown", "charging": False}).encode(), st)
    assert st.battery["pct"] is None
    assert st.battery["percent_state"] == "unknown"

    handle_mqtt_message("robot/system/battery", json.dumps({"voltage_v": 23.4, "percent": 82, "charging": True}).encode(), st)
    assert st.battery["pct"] == 82
    assert st.is_stale("battery") is False

    handle_mqtt_message("robot/system/battery/online", b"0", st)
    assert st.is_stale("battery") is True

    handle_mqtt_message("robot/system/pi_health", json.dumps({"cpu_pct": 44, "temp_c": 58.3}).encode(), st)
    assert st.health["pi5"]["cpu_pct"] == 44

    # R6: Real emotion_detection.py payload (name, emotion_confidence, face_x, face_y, captured_at_ms — NO fabricated bbox)
    handle_mqtt_message(
        "robot/vision/detections",
        json.dumps({"face_detected": True, "name": "Tin", "emotion": "happy", "emotion_confidence": 0.88, "face_x": 0.12, "face_y": -0.05, "captured_at_ms": 1732680000123}).encode(),
        st,
    )
    assert len(st.vision["faces"]) == 1
    assert st.vision["faces"][0]["identity"] == "Tin"
    assert st.vision["faces"][0]["emo_score"] == 0.88
    assert "bbox" not in st.vision["faces"][0]
    assert st.vision["faces"][0]["point"] == [0.12, -0.05]
    assert st.vision["frame_ts"] == "1732680000123"

    # R6: Real person_boxes payload
    handle_mqtt_message(
        "robot/vision/person_boxes",
        json.dumps({"target_box": [0.2, 0.1, 0.3, 0.7], "confidence": 0.91, "is_active": True, "captured_at_ms": 1732680000200}).encode(),
        st,
    )
    assert len(st.vision["persons"]) == 1
    assert st.vision["persons"][0]["bbox"] == [0.2, 0.1, 0.3, 0.7]


def test_amcl_only_stale_when_robot_moving_and_tf_mark_rx_at():
    clock = FakeClock()
    st = StateStore(clock=clock, empty_defaults=True)
    st.mark_rx("amcl")
    st.vel["v_meas"] = 0.0
    st.vel["w_meas"] = 0.0

    clock.advance(10.0)
    assert st.source_status("amcl") == "ok"

    st.vel["v_meas"] = 0.15
    assert st.source_status("amcl") == "stale"

    # R5: mark_rx_at with old TF timestamp immediately reports STALE
    st.mark_rx_at("tf", clock() - 0.8)
    assert st.is_stale("tf") is True


def test_live_read_only_mode_blocks_all_writes_honest_estop_and_no_fake_data(tmp_path: Path):
    toml_path = write_default_toml(tmp_path / "cdt14.toml", iterations=1000)
    cfg = load_config(
        toml_path=toml_path,
        env={"CDT14_VAR_DIR": str(tmp_path / "var"), "CDT14_MOCK": "0", "CDT14_READ_ONLY": "1", "CDT14_ALLOWED_HOSTS": "testserver,127.0.0.1"},
    )
    app = create_app(cfg, backup_check=lambda: False)
    with TestClient(app) as c:
        hdr = {"Origin": "http://testserver"}
        assert c.post("/api/auth/login", json={"user": "CDT14", "password": "123"}, headers=hdr).status_code == 200
        assert c.post("/api/control/lease", json={"action": "acquire"}, headers=hdr).status_code == 200

        # R3: No fabricated numbers in StateStore
        assert app.state.state_store.battery["pct"] is None
        assert app.state.state_store.pose["x"] is None
        assert app.state.state_store.cost["today_usd"] is None
        assert c.get("/api/ai/turns").status_code == 503
        assert c.get("/api/ai/cost").status_code == 503
        assert c.get("/api/ai/cost/export.csv").status_code == 503
        assert c.get("/api/diag/bundle").json()["source"] == "live_ro_p2"

        # R1: Honest E-STOP in P2 (robot_ack MUST be False, reset blocked)
        es = c.post("/api/control/estop", json={"source": "button"}, headers=hdr)
        assert es.status_code == 200
        assert es.json()["robot_ack"] is False
        assert c.post("/api/control/estop/reset", json={"hold_ms": 1000}, headers=hdr).status_code == 409

        # R2: Every write/control POST route returns 503 READ_ONLY_P2
        write_routes = [
            ("/api/control/mode", {"mode": "AUTO"}),
            ("/api/nav/goto", {"name": "diem_1"}),
            ("/api/nav/cancel", None),
            ("/api/nav/resume", None),
            ("/api/nav/teachpoints", {"name": "diem_3"}),
            ("/api/media/mic", {"enabled": False}),
            ("/api/media/speaker", {"enabled": False}),
            ("/api/media/vad", {"threshold_dbfs": -38}),
            ("/api/media/camera", {"stream": False}),
            ("/api/media/tts", {"text": "test"}),
            ("/api/diag/action", {"action": "ping_esp32"}),
            ("/api/ai/inject", {"text": "hello"}),
            ("/api/ai/routing", {"mode": "local_only"}),
            ("/api/ai/cost/budget", {"daily_budget_usd": 0.1, "auto_fallback_local_only": True}),
            ("/api/ai/cost/reset_day", {"confirm": True}),
            ("/api/ai/balance/refresh", None),
        ]
        for path, body in write_routes:
            res = c.post(path, json=body, headers=hdr) if body is not None else c.post(path, headers=hdr)
            assert res.status_code == 503, f"Expected 503 READ_ONLY_P2 on {path}, got {res.status_code}"
            assert res.json()["error"]["code"] == "READ_ONLY_P2"


def test_pi_health_freshness_and_publisher_helpers() -> None:
    import importlib.util
    import time

    from cdt14_dashboard.config import DEFAULT_STALE_THRESHOLDS_S, DEFAULT_WARN_THRESHOLDS_S
    from cdt14_dashboard.mqtt_client import handle_mqtt_message
    from cdt14_dashboard.state import StateStore

    st = StateStore(
        stale_thresholds_s=DEFAULT_STALE_THRESHOLDS_S,
        warn_thresholds_s=DEFAULT_WARN_THRESHOLDS_S,
        empty_defaults=True,
    )
    f0 = st.build_telemetry_frame(1, {"mode": "MANUAL"})
    assert f0["health"]["pi5"]["status"] == "stale"

    handle_mqtt_message("robot/system/pi_health", b'{"cpu_pct": 24.6, "temp_c": 51.3}', st)
    f1 = st.build_telemetry_frame(2, {"mode": "MANUAL"})
    assert f1["health"]["pi5"]["status"] == "ok"
    assert f1["health"]["pi5"]["cpu_pct"] == 25
    assert f1["health"]["pi5"]["temp_c"] == 51.3

    # Age out beyond 10s -> returns to stale honestly
    st.mark_rx_at("pi5", time.monotonic() - 12.0)
    f2 = st.build_telemetry_frame(3, {"mode": "MANUAL"})
    assert f2["health"]["pi5"]["status"] == "stale"

    # Verify pi_health_publisher.py math helpers
    pub_path = Path(__file__).resolve().parents[2] / "adam_spine" / "pi_health_publisher.py"
    spec = importlib.util.spec_from_file_location("pi_health_publisher", pub_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.compute_cpu_pct((100, 200), (150, 300)) == 50.0
    assert mod.compute_cpu_pct((100, 200), (100, 200)) == 0.0
    payload = mod.build_payload(22.5, 53.1, 41.0, 3600)
    assert payload["cpu_pct"] == 22.5 and payload["temp_c"] == 53.1

