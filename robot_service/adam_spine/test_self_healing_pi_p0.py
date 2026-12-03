from __future__ import annotations

import json
import sys
from pathlib import Path

SPINE_DIR = Path(__file__).resolve().parent
if str(SPINE_DIR) not in sys.path:
    sys.path.insert(0, str(SPINE_DIR))

from self_healing_pi import (  # noqa: E402
    ALLOWED_ESTOP_ORIGINS,
    EstopOriginTracker,
    PowerMonitor,
    build_p0_heal_payload,
    format_heal_ack_tcp_line,
    format_heal_tcp_line,
    read_system_boot_id,
)


class FakeClock:
    def __init__(self, t: float = 100.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def test_estop_legacy_defaults_to_human_legacy():
    clk = FakeClock(10.0)
    tr = EstopOriginTracker(clock=clk)
    assert tr.latched is False
    assert tr.origin is None
    assert tr.on_estop() == "human_legacy"
    assert tr.latched is True
    assert tr.origin == "human_legacy"


def test_estop_origin_relabels_within_1s_window():
    clk = FakeClock(10.0)
    tr = EstopOriginTracker(clock=clk, relabel_window_s=1.0)
    tr.on_estop()
    clk.advance(0.4)
    assert tr.on_estop_origin("human_dash") is True
    assert tr.origin == "human_dash"
    assert tr.latched is True


def test_estop_origin_orphan_without_estop_does_not_latch():
    clk = FakeClock(10.0)
    tr = EstopOriginTracker(clock=clk, relabel_window_s=1.0)
    assert tr.on_estop_origin("human_dash") is False
    assert tr.latched is False
    assert tr.origin is None


def test_estop_origin_late_after_1s_ignored():
    clk = FakeClock(10.0)
    tr = EstopOriginTracker(clock=clk, relabel_window_s=1.0)
    tr.on_estop()
    clk.advance(1.01)
    assert tr.on_estop_origin("human_tablet") is False
    assert tr.origin == "human_legacy"


def test_estop_origin_rejects_voice_and_supervisor():
    clk = FakeClock(10.0)
    tr = EstopOriginTracker(clock=clk, relabel_window_s=1.0)
    tr.on_estop()
    assert "human_voice" not in ALLOWED_ESTOP_ORIGINS
    assert "supervisor" not in ALLOWED_ESTOP_ORIGINS
    assert tr.on_estop_origin("human_voice") is False
    assert tr.on_estop_origin("supervisor") is False
    assert tr.origin == "human_legacy"
    tr.on_reset_estop()
    assert tr.latched is False
    assert tr.origin is None


def test_power_monitor_debounces_undervoltage_1s_and_tracks_recent():
    clk = FakeClock(50.0)
    pm = PowerMonitor(clock=clk, undervoltage_debounce_s=1.0)

    s0 = pm.update(True, "0x50001", 23.0, 0, charging=False)
    assert s0["undervoltage_now"] is True
    assert s0["undervoltage_hard"] is False

    clk.advance(0.6)
    s1 = pm.update(True, "0x50001", 23.0, 0, charging=False)
    assert s1["undervoltage_hard"] is False

    clk.advance(0.5)  # total 1.1s >= 1.0s
    s2 = pm.update(True, "0x50001", 23.0, 0, charging=False)
    assert s2["undervoltage_hard"] is True
    assert s2["undervoltage_s"] >= 1.0

    # Clears -> recent tracks elapsed time since last undervoltage
    clk.advance(2.5)
    s3 = pm.update(False, "0x50000", 23.1, 0, charging=False)
    assert s3["undervoltage_now"] is False
    assert s3["undervoltage_hard"] is False
    assert s3["undervoltage_recent_s"] == 2.5


def test_power_monitor_batt_low_requires_3s_when_not_charging_or_warning_2():
    clk = FakeClock(100.0)
    pm = PowerMonitor(clock=clk, batt_low_v=20.0, batt_low_debounce_s=3.0)

    # Low voltage while charging must NOT trigger batt_low_hard
    s0 = pm.update(False, "0x0", 19.9, 1, charging=True)
    assert s0["batt_low_hard"] is False

    # Not charging, < 3s -> not hard yet
    s1 = pm.update(False, "0x0", 19.9, 1, charging=False)
    assert s1["batt_low_hard"] is False
    clk.advance(2.0)
    s2 = pm.update(False, "0x0", 19.9, 1, charging=False)
    assert s2["batt_low_hard"] is False

    # >= 3s -> batt_low_hard True
    clk.advance(1.1)
    s3 = pm.update(False, "0x0", 19.9, 1, charging=False)
    assert s3["batt_low_hard"] is True

    # warning == 2 triggers immediately when not charging
    clk.advance(1.0)
    s4 = pm.update(False, "0x0", 21.0, 2, charging=False)
    assert s4["batt_low_hard"] is True


def test_format_heal_and_ack_tcp_lines_are_single_csv_prefixed_lines():
    payload = build_p0_heal_payload(
        boot_id="a1b2c3d4",
        seq=7,
        ts_wall=1796309400.1,
        ts_mono=42.5,
        estop_origin="human_dash",
        manual_estop=True,
        esp_state="IDLE",
        esp_fault=0,
        power={"undervoltage_now": False, "undervoltage_s": 0.0, "undervoltage_recent_s": None, "throttled_hex": "0x0", "batt_v": 23.1, "batt_warn": 0},
        lidar_down=False,
        laptop_link_ok=True,
        laptop_lost_s=0.0,
        final_active=False,
    )
    line = format_heal_tcp_line(payload)
    assert line.startswith("HEAL,{")
    assert line.endswith("\n")
    assert "\n" not in line[:-1]
    parsed = json.loads(line[len("HEAL,") :].strip())
    assert parsed["v"] == 1
    assert parsed["boot_id"] == "a1b2c3d4"
    assert parsed["estop_origin"] == "human_dash"
    assert parsed["manual_estop"] is True

    ack = format_heal_ack_tcp_line("cmd-1", False, "MANUAL_ESTOP_LATCHED", "a1b2c3d4-0001")
    assert ack == "HEAL_ACK,cmd-1,0,MANUAL_ESTOP_LATCHED,a1b2c3d4-0001\n"
    assert parsed["mode"] == "p0_shadow"


def test_read_system_boot_id_reads_kernel_file_and_falls_back(tmp_path):
    boot_file = tmp_path / "boot_id"
    boot_file.write_text("9F8E7D6C-1234-5678-90ab-cdef01234567\n", encoding="utf-8")
    assert read_system_boot_id(str(boot_file)) == "9f8e7d6c"

    fallback = read_system_boot_id(str(tmp_path / "missing_boot_id"))
    assert len(fallback) == 8
    int(fallback, 16)
