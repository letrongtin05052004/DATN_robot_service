"""Unit tests for deterministic 2D Global Self-Localization (global_localizer.py)."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
import yaml

from cdt14_dashboard.global_localizer import (
    MapMatcher,
    evaluate_global_match_safety,
    fuse_scans_to_base_frame,
)


def _raycast_216deg(
    occ: np.ndarray,
    res: float,
    ox: float,
    oy: float,
    rx: float,
    ry: float,
    ryaw: float,
    laser_offset: tuple[float, float, float] = (0.165, 0.020, 0.0),
    n_beams: int = 108,
    max_range: float = 10.0,
) -> dict:
    """Simulate a 216-deg (-108..+108 deg) LiDAR scan on an occupancy grid."""
    h, w = occ.shape
    lx, ly, lyaw = laser_offset
    c_r, s_r = math.cos(ryaw), math.sin(ryaw)
    sx = rx + lx * c_r - ly * s_r
    sy = ry + lx * s_r + ly * c_r
    syaw = ryaw + lyaw

    amin = math.radians(-108.0)
    amax = math.radians(108.0)
    ainc = (amax - amin) / (n_beams - 1)
    ranges = []
    step = res * 0.5
    for i in range(n_beams):
        ang = syaw + amin + i * ainc
        ca, sa = math.cos(ang), math.sin(ang)
        hit_r = float("inf")
        d = 0.25
        while d <= max_range:
            gx = int(round((sx + d * ca - ox) / res))
            gy = int(round((sy + d * sa - oy) / res))
            if gx < 0 or gx >= w or gy < 0 or gy >= h:
                break
            if occ[gy, gx]:
                hit_r = d
                break
            d += step
        ranges.append(hit_r)
    return {
        "ranges": ranges,
        "angle_min": amin,
        "angle_increment": ainc,
        "range_min": 0.15,
        "range_max": max_range,
    }


def _build_asymmetric_room() -> tuple[int, int, float, float, float, np.ndarray]:
    res = 0.05
    w, h = 160, 120  # 8m x 6m
    ox, oy = -2.0, -2.0
    grid = np.zeros((h, w), dtype=np.int16)
    # Outer walls
    grid[0:2, :] = 100
    grid[-2:, :] = 100
    grid[:, 0:2] = 100
    grid[:, -2:] = 100
    # Asymmetric alcove + pillar so 180-deg symmetry is broken
    grid[10:45, 110:158] = 100
    grid[70:85, 35:50] = 100
    grid[20:32, 60:72] = 100
    return w, h, res, ox, oy, grid


def test_global_localizer_recovers_pose_with_360_spin_fusion() -> None:
    w, h, res, ox, oy, grid = _build_asymmetric_room()
    matcher = MapMatcher(w, h, res, ox, oy, grid.ravel())
    occ = grid >= 50

    true_x, true_y, start_yaw = 1.65, 1.35, 0.42
    spin_deltas = [0.0, math.radians(75.0), math.radians(150.0), math.radians(220.0)]
    samples = []
    for d in spin_deltas:
        yaw = start_yaw + d
        smp = _raycast_216deg(occ, res, ox, oy, true_x, true_y, yaw)
        # Odom has arbitrary offset from map frame
        smp["odom"] = (0.10, -0.20, -0.8 + d)
        samples.append(smp)

    final_odom = samples[-1]["odom"]
    true_final_yaw = (start_yaw + spin_deltas[-1] + math.pi) % (2.0 * math.pi) - math.pi

    px, py = fuse_scans_to_base_frame(samples, final_odom)
    assert px.size >= 120  # full 360-deg coverage

    res_m = matcher.match(px, py)
    assert res_m["ok"] is True
    assert res_m["score"] >= 0.70
    assert math.hypot(res_m["x"] - true_x, res_m["y"] - true_y) < 0.08
    yaw_err = abs((res_m["yaw"] - true_final_yaw + math.pi) % (2.0 * math.pi) - math.pi)
    assert math.degrees(yaw_err) < 4.0


def test_global_localizer_on_real_lab_square_map_teachpoints() -> None:
    map_yaml = Path("/home/tinle/DATN/robot_service/ROS2/maps/lab_square_map.yaml")
    map_pgm = Path("/home/tinle/DATN/robot_service/ROS2/maps/lab_square_map.pgm")
    if not map_yaml.exists() or not map_pgm.exists():
        pytest.skip("lab_square_map not present")

    meta = yaml.safe_load(map_yaml.read_text(encoding="utf-8"))
    res = float(meta["resolution"])
    ox, oy = float(meta["origin"][0]), float(meta["origin"][1])

    # Parse binary PGM (P5)
    raw = map_pgm.read_bytes()
    idx = 0
    tokens: list[bytes] = []
    while len(tokens) < 4:
        while idx < len(raw) and raw[idx] in b" \t\r\n":
            idx += 1
        if raw[idx : idx + 1] == b"#":
            while idx < len(raw) and raw[idx] != 10:
                idx += 1
            continue
        start = idx
        while idx < len(raw) and raw[idx] not in b" \t\r\n":
            idx += 1
        tokens.append(raw[start:idx])
    idx += 1  # single whitespace after maxval
    w, h = int(tokens[1]), int(tokens[2])
    img = np.frombuffer(raw[idx : idx + w * h], dtype=np.uint8).reshape((h, w))
    # PGM top-to-bottom -> ROS OccupancyGrid bottom-to-top
    img = np.flipud(img)
    grid = np.full((h, w), -1, dtype=np.int16)
    grid[img >= 250] = 0
    grid[img <= 50] = 100

    matcher = MapMatcher(w, h, res, ox, oy, grid.ravel())
    occ = grid >= 50

    teachpoints = [
        ("home", 0.0, 0.0, 0.0),
        ("diem_1", 0.1923, -3.7304, -0.0061),
        ("diem_2", 2.1232, -3.2122, 1.5828),
    ]
    for name, tx, ty, tyaw in teachpoints:
        spin_deltas = [0.0, math.radians(75.0), math.radians(150.0), math.radians(220.0)]
        samples = []
        for d in spin_deltas:
            smp = _raycast_216deg(occ, res, ox, oy, tx, ty, tyaw + d)
            smp["odom"] = (0.0, 0.0, d)
            samples.append(smp)
        px, py = fuse_scans_to_base_frame(samples, samples[-1]["odom"])
        res_m = matcher.match(px, py)
        true_final_yaw = (tyaw + spin_deltas[-1] + math.pi) % (2.0 * math.pi) - math.pi
        pos_err = math.hypot(res_m["x"] - tx, res_m["y"] - ty)
        yaw_err = math.degrees(abs((res_m["yaw"] - true_final_yaw + math.pi) % (2.0 * math.pi) - math.pi))
        assert res_m["ok"] is True, f"{name}: {res_m}"
        assert pos_err < 0.08, f"{name}: pos_err={pos_err:.3f}m, res={res_m}"
        assert yaw_err < 4.0, f"{name}: yaw_err={yaw_err:.1f}deg, res={res_m}"


def test_global_match_safety_rejects_ambiguous_corridor_and_sparse_scan() -> None:
    # Unique landmark (e.g. Home near staircase lobby) passes
    ok, reason = evaluate_global_match_safety(
        {"ok": True, "x": 0.0, "y": 0.0, "yaw": 0.0, "score": 0.92, "second_score": 0.78, "margin": 0.14, "num_pts": 150}
    )
    assert ok is True and reason == "ok"

    # Symmetric corridor with near-identical runner-up is rejected
    ok, reason = evaluate_global_match_safety(
        {"ok": True, "x": 0.7, "y": 10.0, "yaw": 1.57, "score": 0.88, "second_score": 0.86, "margin": 0.02, "num_pts": 120}
    )
    assert ok is False and "ambiguous_corridor_match" in reason

    # Missing runner-up (second_score == 0) is rejected unless near current pose with dense scan
    ok, reason = evaluate_global_match_safety(
        {"ok": True, "x": 0.7, "y": 10.0, "yaw": 1.57, "score": 0.90, "second_score": 0.0, "margin": 0.90, "num_pts": 120}
    )
    assert ok is False and reason == "no_distinct_runner_up"

    ok, reason = evaluate_global_match_safety(
        {"ok": True, "x": 0.1, "y": 0.1, "yaw": 0.05, "score": 0.90, "second_score": 0.0, "margin": 0.90, "num_pts": 120},
        current_pose=(0.0, 0.0, 0.0),
    )
    assert ok is True and reason == "ok"

    # Large pose jump (>1.0m or >20deg) when AMCL is already localized is rejected unless force=True
    ok, reason = evaluate_global_match_safety(
        {"ok": True, "x": -0.3, "y": 17.6, "yaw": -1.9, "score": 0.91, "second_score": 0.75, "margin": 0.16, "num_pts": 130},
        current_pose=(0.7, 6.3, 1.57),
        amcl_localized=True,
        force=False,
    )
    assert ok is False and "pose_jump_rejected" in reason

    # Sparse/occluded scan (<72 bins) is rejected
    ok, reason = evaluate_global_match_safety(
        {"ok": True, "x": 0.0, "y": 0.0, "yaw": 0.0, "score": 0.90, "second_score": 0.60, "margin": 0.30, "num_pts": 55}
    )
    assert ok is False and "sparse_scan_pts" in reason

    # Low absolute score is rejected
    ok, reason = evaluate_global_match_safety(
        {"ok": True, "x": 0.0, "y": 0.0, "yaw": 0.0, "score": 0.42, "second_score": 0.20, "margin": 0.22, "num_pts": 100}
    )
    assert ok is False and "low_match_score" in reason


def test_build_recovery_diagnostic_reports_clear_and_blockers() -> None:
    from cdt14_dashboard.ros_node import build_recovery_diagnostic

    warn, msg = build_recovery_diagnostic(
        esp_state="IDLE",
        esp_fault=0,
        collision_state="OK",
        odom_stale=False,
        costmap_cleared=True,
        amcl_refreshed=True,
    )
    assert warn is False and "sẵn sàng chạy" in msg

    warn, msg = build_recovery_diagnostic(
        esp_state="FAULT",
        esp_fault=3,
        collision_state="STOP",
        odom_stale=False,
        costmap_cleared=True,
        amcl_refreshed=True,
    )
    assert warn is True and "STALL1" in msg and "28 cm" in msg

    warn, msg = build_recovery_diagnostic(
        esp_state="LINK_DOWN",
        esp_fault=0,
        collision_state="OK",
        odom_stale=True,
        costmap_cleared=False,
        amcl_refreshed=False,
    )
    assert warn is True and "Pi 5" in msg
