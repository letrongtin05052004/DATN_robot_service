from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SPINE_DIR = Path(__file__).resolve().parent
if str(SPINE_DIR) not in sys.path:
    sys.path.insert(0, str(SPINE_DIR))

from pi_health_publisher import (  # noqa: E402
    build_payload,
    parse_throttled_hex,
    read_power_throttled,
)


def test_parse_throttled_hex_normal():
    res = parse_throttled_hex("throttled=0x0\n")
    assert res == {
        "throttled_hex": "0x0",
        "undervoltage_now": False,
        "undervoltage_occurred": False,
    }


def test_parse_throttled_hex_undervoltage_now_and_occurred():
    res = parse_throttled_hex("throttled=0x50005")
    assert res == {
        "throttled_hex": "0x50005",
        "undervoltage_now": True,
        "undervoltage_occurred": True,
    }


def test_parse_throttled_hex_occurred_only():
    res = parse_throttled_hex("throttled=0x50000")
    assert res == {
        "throttled_hex": "0x50000",
        "undervoltage_now": False,
        "undervoltage_occurred": True,
    }


def test_parse_throttled_hex_malformed():
    res = parse_throttled_hex("garbage output")
    assert res == {
        "throttled_hex": None,
        "undervoltage_now": None,
        "undervoltage_occurred": None,
    }


def test_read_power_throttled_selects_only_rpi_volt_among_multiple_hwmons(tmp_path):
    # hwmon0 is a non-rpi_volt sensor with alarm=1 (must be ignored!)
    h0 = tmp_path / "hwmon0"
    h0.mkdir()
    (h0 / "name").write_text("cpu_thermal\n", encoding="utf-8")
    (h0 / "in0_lcrit_alarm").write_text("1\n", encoding="utf-8")

    # hwmon1 is rpi_volt with alarm=0
    h1 = tmp_path / "hwmon1"
    h1.mkdir()
    (h1 / "name").write_text("rpi_volt\n", encoding="utf-8")
    (h1 / "in0_lcrit_alarm").write_text("0\n", encoding="utf-8")

    def _forbid(*args, **kwargs):
        raise AssertionError("vcgencmd should not be called when rpi_volt hwmon is available")

    res = read_power_throttled(hwmon_root=str(tmp_path), vcgencmd_runner=_forbid)
    assert res == {
        "throttled_hex": None,
        "undervoltage_now": False,
        "undervoltage_occurred": None,
    }


def test_read_power_throttled_falls_back_to_vcgencmd_when_no_rpi_volt(tmp_path):
    h0 = tmp_path / "hwmon0"
    h0.mkdir()
    (h0 / "name").write_text("pwmfan\n", encoding="utf-8")
    (h0 / "in0_lcrit_alarm").write_text("1\n", encoding="utf-8")

    def _fake_vcgencmd(cmd, **kwargs):
        assert cmd == ["vcgencmd", "get_throttled"]
        assert kwargs.get("timeout") == 0.5
        return subprocess.CompletedProcess(cmd, 0, stdout="throttled=0x50001\n", stderr="")

    res = read_power_throttled(hwmon_root=str(tmp_path), vcgencmd_runner=_fake_vcgencmd)
    assert res == {
        "throttled_hex": "0x50001",
        "undervoltage_now": True,
        "undervoltage_occurred": True,
    }


def test_read_power_throttled_handles_missing_hwmon_and_failing_vcgencmd():
    def _boom(*args, **kwargs):
        raise FileNotFoundError("vcgencmd missing")

    res = read_power_throttled(hwmon_root="/nonexistent/hwmon_dir", vcgencmd_runner=_boom)
    assert res == {
        "throttled_hex": None,
        "undervoltage_now": None,
        "undervoltage_occurred": None,
    }


def test_build_payload_backward_compatible_and_includes_power():
    base = build_payload(12.3, 45.6, 50.0, 99)
    assert base["cpu_pct"] == 12.3
    assert "undervoltage_now" not in base

    with_power = build_payload(
        12.3,
        45.6,
        50.0,
        99,
        power={"throttled_hex": "0x0", "undervoltage_now": False, "undervoltage_occurred": False},
    )
    assert with_power["throttled_hex"] == "0x0"
    assert with_power["undervoltage_now"] is False
    assert with_power["undervoltage_occurred"] is False
