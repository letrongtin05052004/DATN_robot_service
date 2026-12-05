"""Unit tests for BatteryMonitor and RobotWebSocketServer battery replay (P3)."""

from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.battery_monitor import (
    BATTERY_ONLINE_TOPIC,
    BATTERY_TOPIC,
    BatteryMonitor,
)
from src.ws_server import RobotWebSocketServer


class FakeClock:
    def __init__(self, start: float = 100.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_initial_unknown_and_live_forward() -> None:
    clock = FakeClock()
    emitted: list[dict] = []
    mon = BatteryMonitor(on_battery=emitted.append, clock=clock)

    snap0 = mon.get_snapshot()
    assert snap0["type"] == "battery"
    assert snap0["v"] == 1
    assert snap0["status"] == "unknown"
    assert snap0["percent"] is None
    assert snap0["voltage_v"] is None

    payload = {
        "type": "battery",
        "v": 1,
        "seq": 10,
        "boot": "AABBCCDD",
        "status": "ok",
        "percent": 72,
        "percent_state": "live",
        "voltage_v": 23.28,
        "warning": 0,
        "charging": False,
        "charging_source": "heuristic",
        "charging_basis": None,
        "age_ms": 50,
    }
    assert mon.handle_mqtt_message(BATTERY_TOPIC, json.dumps(payload).encode("utf-8")) is True
    assert len(emitted) == 1
    assert emitted[0]["percent"] == 72
    assert emitted[0]["voltage_v"] == 23.28
    assert emitted[0]["status"] == "ok"


def test_retained_message_ignored_and_null_preserved() -> None:
    clock = FakeClock()
    emitted: list[dict] = []
    mon = BatteryMonitor(on_battery=emitted.append, clock=clock)

    payload = {
        "v": 1,
        "seq": 1,
        "boot": "BOOT1",
        "status": "ok",
        "percent": None,
        "percent_state": "settling",
        "voltage_v": 22.9,
        "warning": 0,
        "charging": None,
        "charging_source": "heuristic",
        "charging_basis": None,
    }
    # Retained must be ignored
    assert mon.handle_mqtt_message(BATTERY_TOPIC, json.dumps(payload).encode("utf-8"), retain=True) is False
    assert emitted == []

    # Non-retained preserves None (never turns into 0)
    assert mon.handle_mqtt_message(BATTERY_TOPIC, json.dumps(payload).encode("utf-8"), retain=False) is True
    assert emitted[0]["percent"] is None
    assert emitted[0]["percent_state"] == "settling"


def test_stale_after_5s_and_lwt_immediate_stale() -> None:
    clock = FakeClock()
    emitted: list[dict] = []
    mon = BatteryMonitor(on_battery=emitted.append, stale_timeout_s=5.0, clock=clock)

    live_msg = json.dumps({
        "v": 1,
        "seq": 2,
        "boot": "B1",
        "status": "ok",
        "percent": 55,
        "percent_state": "live",
        "voltage_v": 22.8,
        "warning": 0,
        "charging": True,
        "charging_source": "heuristic",
        "charging_basis": "step",
    }).encode("utf-8")

    mon.handle_mqtt_message(BATTERY_TOPIC, live_msg)
    clock.advance(2.0)
    mon.tick_watchdog()
    assert emitted[-1]["status"] == "ok"
    assert emitted[-1]["age_ms"] == 2000

    # Advance past 5 s -> stale with null percent/voltage/charging
    clock.advance(3.5)
    mon.tick_watchdog()
    assert emitted[-1]["status"] == "stale"
    assert emitted[-1]["percent"] is None
    assert emitted[-1]["voltage_v"] is None
    assert emitted[-1]["charging"] is None
    assert emitted[-1]["warning"] == 0

    # Fresh packet again, then LWT offline -> immediate stale
    mon.handle_mqtt_message(BATTERY_TOPIC, live_msg)
    assert emitted[-1]["status"] == "ok"
    assert mon.handle_mqtt_message(BATTERY_ONLINE_TOPIC, b"0") is True
    assert emitted[-1]["status"] == "stale"
    assert emitted[-1]["percent"] is None


def test_ws_server_caches_latest_battery_for_replay() -> None:
    srv = RobotWebSocketServer(host="127.0.0.1", port=0)
    assert srv._latest_battery_payload["status"] == "unknown"
    assert srv._latest_battery_payload["percent"] is None

    srv.send_battery({
        "v": 1,
        "status": "ok",
        "percent": 18,
        "percent_state": "live",
        "voltage_v": 21.48,
        "warning": 1,
        "charging": False,
        "charging_source": "heuristic",
        "charging_basis": None,
    })
    assert srv._latest_battery_payload["type"] == "battery"
    assert srv._latest_battery_payload["percent"] == 18
    assert srv._latest_battery_payload["warning"] == 1


def test_low_battery_announcer_threshold_debounce_cooldown_and_reset():
    from src.battery_monitor import LowBatteryAnnouncer

    now = [100.0]
    ann = LowBatteryAnnouncer(
        threshold_percent=20,
        reset_percent=25,
        confirm_samples=3,
        cooldown_s=180.0,
        clock=lambda: now[0],
    )

    def pkt(pct, *, charging=False, status="ok", p_state="live"):
        return {
            "status": status,
            "percent": pct,
            "percent_state": p_state,
            "charging": charging,
        }

    # Above threshold -> never announces
    for _ in range(5):
        assert ann.should_announce(pkt(21)) is None

    # Settling / charging / stale -> ignored
    assert ann.should_announce(pkt(18, p_state="settling")) is None
    assert ann.should_announce(pkt(18, charging=True)) is None
    assert ann.should_announce(pkt(18, status="stale")) is None

    # 2 consecutive <=20% samples -> not yet confirmed
    assert ann.should_announce(pkt(20)) is None
    assert ann.should_announce(pkt(19)) is None

    # 3rd sample while busy -> deferred
    assert ann.should_announce(pkt(19), busy=True) is None
    # Next sample when free -> announces 19%
    assert ann.should_announce(pkt(19), busy=False) == 19
    assert "19 phần trăm" in ann.format_message(19)
    assert "cắm sạc" in ann.format_message(19)

    # Within 180s cooldown -> suppressed
    now[0] += 60.0
    assert ann.should_announce(pkt(18)) is None

    # After cooldown -> repeats
    now[0] += 121.0
    assert ann.should_announce(pkt(17)) == 17

    # Charging resets streak & cooldown immediately
    assert ann.should_announce(pkt(17, charging=True)) is None
    now[0] += 5.0
    assert ann.should_announce(pkt(20)) is None
    assert ann.should_announce(pkt(20)) is None
    assert ann.should_announce(pkt(20)) == 20
