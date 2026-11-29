"""Synthetic unit tests for Manhattan-World Yaw Corrector (no ROS required)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from manhattan_yaw_corrector import ManhattanCorrector, dominant_wall_angle, wrap45  # noqa: E402


def _sim_corridor_scan(yaw_offset_deg: float, half_width: float = 1.0, n_beams: int = 216):
    """Simulate 216-deg LiDAR scan inside a 2m-wide corridor rotated by `yaw_offset_deg`."""
    amin = math.radians(-108.0)
    amax = math.radians(108.0)
    ainc = (amax - amin) / (n_beams - 1)
    phi = math.radians(yaw_offset_deg)  # wall orientation in base frame
    ranges = []
    for i in range(n_beams):
        a = amin + i * ainc
        # Ray angle relative to corridor axis
        rel = a - phi
        s = math.sin(rel)
        if abs(s) < 1e-3:
            ranges.append(float("inf"))
        else:
            r = abs(half_width / s)
            ranges.append(r if r <= 8.0 else float("inf"))
    return ranges, amin, ainc


def test_1_corridor_wall_angle_detection_accuracy() -> None:
    for deg in (0.0, 5.0, 30.0):
        ranges, amin, ainc = _sim_corridor_scan(deg)
        theta, conf, total = dominant_wall_angle(ranges, amin, ainc)
        assert theta is not None
        assert total > 2.0
        assert conf > 0.80, f"deg={deg}: conf={conf}"
        expected = wrap45(math.radians(deg))
        err_deg = abs(math.degrees(wrap45(theta - expected)))
        assert err_deg < 0.25, f"deg={deg}: theta={math.degrees(theta):.2f}, err={err_deg:.2f}"


def test_2_corrector_cancels_slow_odom_drift() -> None:
    mc = ManhattanCorrector(gain=0.10, max_step_deg=0.25, max_err_deg=6.0, min_conf=0.55, max_wz=0.10, init_scans=1)
    dt = 1.0 / 7.0  # 7 Hz LiDAR
    drift_rate = math.radians(0.4)  # 0.4 deg/s drift over 30s = 12 deg total
    ox = 0.0
    oy = 0.0
    oyaw = 0.0
    for step in range(int(30.0 / dt)):
        ox += 0.20 * dt
        oyaw += drift_rate * dt
        mc.update(0.0, 0.90, (ox, oy, oyaw), wz=0.0)
        _, _, yaw_mw = mc.mw_pose(ox, oy, oyaw)
        if step > 20:
            assert abs(math.degrees(wrap45(yaw_mw))) < 1.0, f"step={step}: yaw_mw={math.degrees(yaw_mw):.2f}"


def test_3_no_correction_while_turning() -> None:
    mc = ManhattanCorrector(init_scans=1)
    mc.update(0.0, 0.9, (0.0, 0.0, 0.0), wz=0.0)
    d = mc.update(math.radians(3.0), 0.9, (1.0, 0.0, 0.0), wz=0.50)
    assert d == 0.0
    assert mc.last_reason == "turning"


def test_4_round_pillar_or_clutter_rejected_by_low_conf() -> None:
    n_beams = 216
    amin = math.radians(-108.0)
    ainc = math.radians(216.0) / (n_beams - 1)
    ranges = [1.5] * n_beams
    theta, conf, _ = dominant_wall_angle(ranges, amin, ainc)
    assert conf < 0.55
    mc = ManhattanCorrector(min_conf=0.55, init_scans=1)
    d = mc.update(theta, conf, (0.0, 0.0, 0.0), wz=0.0)
    assert d == 0.0
    assert mc.last_reason == "low_conf"


def test_5_large_20deg_outlier_rejected_by_max_err() -> None:
    mc = ManhattanCorrector(max_err_deg=6.0, init_scans=1)
    mc.update(0.0, 0.9, (0.0, 0.0, 0.0), wz=0.0)
    d = mc.update(math.radians(20.0), 0.9, (1.0, 0.0, 0.0), wz=0.0)
    assert d == 0.0
    assert mc.last_reason == "max_err"


def test_6_mw_position_is_continuous_zero_jump() -> None:
    mc = ManhattanCorrector(gain=0.20, max_step_deg=0.25, init_scans=1)
    mc.update(0.0, 0.9, (0.0, 0.0, 0.0), wz=0.0)
    odom_pose = (8.5, -3.2, math.radians(2.5))
    x_before, y_before, _ = mc.mw_pose(*odom_pose)
    d = mc.update(0.0, 0.9, odom_pose, wz=0.0)
    assert abs(d) > 0.0
    x_after, y_after, _ = mc.mw_pose(*odom_pose)
    assert math.hypot(x_after - x_before, y_after - y_before) < 1e-9


def test_7_init_waits_10_scans_and_uses_median() -> None:
    mc = ManhattanCorrector(init_scans=10)
    # 9 scans with ~4.0 deg and 1 outlier at 25 deg -> median must be ~4.0 deg, inited False until 10th
    samples_deg = [4.0, 4.1, 3.9, 25.0, 4.0, 4.2, 3.8, 4.0, 4.1, 3.9]
    for idx, deg in enumerate(samples_deg):
        d = mc.update(math.radians(deg), 0.9, (0.0, 0.0, 0.0), wz=0.0)
        if idx < 9:
            assert mc.inited is False
            assert d == 0.0
        else:
            assert mc.inited is True
            assert abs(math.degrees(d) - (-4.0)) < 0.2


def test_8_recovers_from_consistent_10deg_corner_error() -> None:
    mc = ManhattanCorrector(max_err_deg=6.0, recover_max_err_deg=15.0, recover_min_scans=15, init_scans=1)
    mc.update(0.0, 0.9, (0.0, 0.0, 0.0), wz=0.0)
    # Feed 14 scans at +10 deg -> still rejected; 15th triggers gentle recovery!
    for i in range(14):
        d = mc.update(math.radians(10.0), 0.9, (2.0, 0.0, 0.0), wz=0.0)
        assert d == 0.0
        assert mc.last_reason == "max_err"
    d = mc.update(math.radians(10.0), 0.9, (2.0, 0.0, 0.0), wz=0.0)
    assert d < 0.0
    assert mc.last_reason == "recover_large_err"
    # Single 20-deg outlier must still be rejected
    d2 = mc.update(math.radians(20.0), 0.9, (2.0, 0.0, 0.0), wz=0.0)
    assert d2 == 0.0
    assert mc.last_reason == "max_err"
