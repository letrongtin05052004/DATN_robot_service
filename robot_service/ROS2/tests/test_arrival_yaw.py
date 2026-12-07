#!/usr/bin/env python3
"""Unit tests for trajectory-based Smart User-Facing Arrival Yaw."""

from __future__ import annotations

import math
from pathlib import Path
import sys

ROS2_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROS2_ROOT / "scripts"))

from adam_nav_bridge_core import (  # noqa: E402
    ArrivalYawConfig,
    TrajectoryBuffer,
    compute_follower_facing_yaw,
    snap_yaw_to_axis,
    wrap_pi,
)


def _angle_err_deg(a: float, b: float) -> float:
    return abs(math.degrees(wrap_pi(float(a) - float(b))))


def _line_pts(x0: float, y0: float, x1: float, y1: float, step: float = 0.05) -> list[tuple[float, float]]:
    dist = math.hypot(x1 - x0, y1 - y0)
    n = max(1, int(math.ceil(dist / step)))
    return [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n + 1)]


def test_home_to_x0307_both_corridor_directions():
    """X03.07 taught yaw is 3.1204 rad (+178.8 deg).
    - Approaching from East (short south path): faces East on trained reverse axis (base + pi = -1.2 deg).
    - Approaching from West (rerouted north loop): faces West on exact trained axis (base = +178.8 deg)."""
    wp_x0307 = {"name": "X03.07", "pose": [-2.6507, 5.1476, 3.1204]}

    # 1) Short path from East (0, 5.15) -> (-2.65, 5.15): follower is to the East -> base + pi (-1.2 deg)
    traj_east_approach = _line_pts(0.0, 5.15, -2.65, 5.15)
    res_short = compute_follower_facing_yaw(
        traj_east_approach, (-2.65, 5.15), 0.0, waypoint=wp_x0307, destination_id="X03.07"
    )
    assert res_short.source == "trajectory_trained_axis"
    assert res_short.snapped is True
    assert _angle_err_deg(res_short.yaw_map, wrap_pi(3.1204 + math.pi)) < 1e-6

    # 2) Loop path from West (-7.14, 5.15) -> (-2.65, 5.15): follower is to the West -> exact base (178.8 deg)
    traj_west_approach = _line_pts(-7.14, 5.15, -2.65, 5.15)
    res_loop = compute_follower_facing_yaw(
        traj_west_approach, (-2.65, 5.15), 0.0, waypoint=wp_x0307, destination_id="X03.07"
    )
    assert res_loop.source == "trajectory_trained_axis"
    assert res_loop.snapped is True
    assert _angle_err_deg(res_loop.yaw_map, 3.1204) < 1e-6


def test_x0310_perpendicular_trained_yaw_falls_back_to_map_axis():
    """X03.10 has taught yaw ~+90.6 deg (perpendicular to south corridor); approaching East-West
    does NOT match trained axis, so it falls through to orthogonal map axis snap (0 deg / 180 deg)."""
    wp_x0310 = {"name": "X03.10", "pose": [-4.3498, 4.0764, 1.5819]}
    traj_from_east = _line_pts(-1.5, 4.08, -4.35, 4.08)
    res = compute_follower_facing_yaw(
        traj_from_east, (-4.35, 4.08), 0.0, waypoint=wp_x0310, destination_id="X03.10"
    )
    assert res.source == "trajectory_snapped"
    assert res.snapped is True
    assert _angle_err_deg(res.yaw_map, 0.0) < 1e-6


def test_mid_trip_reroute_uses_actual_final_approach():
    """Robot starts heading West, hits blockage, U-turns and loops around to approach from West."""
    wp = {"name": "X03.04", "pose": [-10.23, 15.55, 0.076]}
    # Simulated reroute: approaches (-10.23, 15.55) from the West (-15.0 -> -10.23)
    traj = (
        _line_pts(0.0, 15.55, -5.0, 15.55)
        + _line_pts(-5.0, 15.55, -5.0, 5.0)
        + _line_pts(-5.0, 5.0, -15.0, 5.0)
        + _line_pts(-15.0, 5.0, -15.0, 15.55)
        + _line_pts(-15.0, 15.55, -10.23, 15.55)
    )
    res = compute_follower_facing_yaw(
        traj, (-10.23, 15.55), 0.0, waypoint=wp, destination_id="X03.04"
    )
    assert res.source == "trajectory_trained_axis"
    assert _angle_err_deg(res.yaw_map, wrap_pi(0.076 + math.pi)) < 1e-6


def test_turn_right_before_goal_keeps_raw_diagonal_bearing():
    """Corner right before doorway -> exit point at 1.3m is around the corner (~45 deg off axis),
    so snap_tol=25 deg does NOT snap and keeps raw bearing facing the corner where follower walks."""
    wp = {"name": "X03.03", "pose": [-3.2, 15.65, -0.07]}
    # Walk North along x=0 up to y=15.0, then turn West 0.8m to (-0.8, 15.0)
    # Exit circle R=1.3m around (-0.8, 15.0) intersects x=0 around y = 15.0 - sqrt(1.3^2 - 0.8^2) = 13.975
    # Vector to exit point is (+0.8, -1.025) -> angle ~ -52 deg (38 deg away from 0 and -90)
    traj = _line_pts(0.0, 10.0, 0.0, 15.0, step=0.05) + _line_pts(0.0, 15.0, -0.8, 15.0, step=0.05)
    res = compute_follower_facing_yaw(
        traj, (-0.8, 15.0), 0.0, waypoint=wp, destination_id="X03.03"
    )
    assert res.source == "trajectory_raw"
    assert res.snapped is False
    assert -65.0 < math.degrees(res.yaw_map) < -40.0


def test_final_approach_wiggle_immune_via_euclidean_radius():
    """Wiggling / BackUp / Spin inside 0.3m of goal must NOT corrupt exit bearing."""
    wp = {"name": "X03.01B", "pose": [1.5, 8.16, -1.58]}
    # Walk North (+y) from y=3.0 to y=8.16, then wiggle wildly inside 0.25m of (1.5, 8.16)
    traj = _line_pts(1.5, 3.0, 1.5, 8.16, step=0.05) + [
        (1.65, 8.20),
        (1.35, 8.05),
        (1.60, 8.30),
        (1.40, 8.10),
        (1.50, 8.16),
    ]
    res = compute_follower_facing_yaw(
        traj, (1.50, 8.16), 0.0, waypoint=wp, destination_id="X03.01B"
    )
    assert res.source == "trajectory_trained_axis"
    assert _angle_err_deg(res.yaw_map, -1.58) < 1e-6


def test_short_trip_below_r_min_falls_back_to_base_yaw():
    """Trip shorter than R_min=0.6m falls back safely to base_yaw with fallback_short_trip."""
    wp = {"name": "X03.02A", "pose": [1.49, 11.13, -1.55]}
    traj = _line_pts(1.49, 10.70, 1.49, 11.13, step=0.05)  # 0.43 m < 0.6 m
    res = compute_follower_facing_yaw(
        traj, (1.49, 11.13), 0.0, waypoint=wp, destination_id="X03.02A"
    )
    assert res.source == "fallback_short_trip"
    assert _angle_err_deg(res.yaw_map, -1.55) < 1e-6

    # Trip between R_min (0.6m) and R (1.3m) uses farthest point (0.9m)
    traj_mid = _line_pts(1.49, 12.03, 1.49, 11.13, step=0.05)  # 0.90 m heading South -> face North (base + pi)
    res_mid = compute_follower_facing_yaw(
        traj_mid, (1.49, 11.13), 0.0, waypoint=wp, destination_id="X03.02A"
    )
    assert res_mid.source == "trajectory_trained_axis"
    assert _angle_err_deg(res_mid.yaw_map, wrap_pi(-1.55 + math.pi)) < 1e-6


def test_trajectory_buffer_decimation_jump_and_gap_reset():
    buf = TrajectoryBuffer(min_step_m=0.03, max_points=400, max_jump_m=0.30, max_gap_s=1.0)
    assert buf.record(0.0, 0.0, 10.0) == "appended"
    assert buf.record(0.01, 0.0, 10.05) == "skipped_small_step"
    assert len(buf) == 1
    assert buf.record(0.05, 0.0, 10.10) == "appended"
    assert len(buf) == 2

    # Odom jump > 0.30m clears old points and flags had_jump
    assert buf.record(1.0, 0.0, 10.15) == "jump_reset"
    assert buf.had_jump is True
    assert buf.jump_count == 1
    assert len(buf) == 1

    # Evaluating right after jump (< 0.6m travel since jump) -> fallback_traj_invalid
    wp = {"name": "X03.07", "pose": [-2.65, 5.15, 3.12]}
    buf.record(1.2, 0.0, 10.20)
    res = compute_follower_facing_yaw(
        buf.snapshot(),
        buf.latest_xy(),
        0.0,
        waypoint=wp,
        destination_id="X03.07",
        traj_disrupted=(buf.had_jump or buf.had_gap),
    )
    assert res.source == "fallback_traj_invalid"
    assert _angle_err_deg(res.yaw_map, 3.12) < 1e-6

    # TF gap > 1.0s clears old points and flags had_gap
    assert buf.record(1.25, 0.0, 11.50) == "gap_reset"
    assert buf.had_gap is True
    assert buf.gap_count == 1
    assert len(buf) == 1


def test_home_homing_and_fixed_override_always_use_base_yaw():
    traj = _line_pts(0.0, 0.0, 3.0, 0.0)

    # 1) home destination
    wp_home = {"name": "home", "pose": [0.0, 0.0, 0.0295]}
    res_home = compute_follower_facing_yaw(
        traj, (3.0, 0.0), 0.0, waypoint=wp_home, destination_id="home", mode="guide"
    )
    assert res_home.source == "policy_fixed"
    assert math.isclose(res_home.yaw_map, 0.0295, abs_tol=1e-6)

    # 2) homing mode
    wp_room = {"name": "X03.07", "pose": [-2.65, 5.15, 3.1204]}
    res_homing = compute_follower_facing_yaw(
        traj, (3.0, 0.0), 0.0, waypoint=wp_room, destination_id="X03.07", mode="homing"
    )
    assert res_homing.source == "policy_fixed"
    assert _angle_err_deg(res_homing.yaw_map, 3.1204) < 1e-6

    # 3) waypoint_default orientation_policy
    res_pol = compute_follower_facing_yaw(
        traj,
        (3.0, 0.0),
        0.0,
        waypoint=wp_room,
        destination_id="X03.07",
        orientation_policy="waypoint_default",
    )
    assert res_pol.source == "policy_fixed"

    # 4) per-waypoint YAML override `arrival_yaw: fixed`
    wp_fixed = {"name": "X03.10", "pose": [-4.35, 4.08, 1.5819], "arrival_yaw": "fixed"}
    res_fixed = compute_follower_facing_yaw(
        traj, (3.0, 0.0), 0.0, waypoint=wp_fixed, destination_id="X03.10"
    )
    assert res_fixed.source == "policy_fixed"
    assert _angle_err_deg(res_fixed.yaw_map, 1.5819) < 1e-6


def test_map_from_odom_rotation_and_wrap_pi_and_axis_offset():
    wp = {"name": "X03.08", "pose": [-7.14, 5.19, -3.12]}

    # 1) Odom rotated by +90 deg relative to map: walking +x in odom = walking +y in map -> follower at -y (-pi/2)
    traj_odom = _line_pts(0.0, 0.0, 2.0, 0.0)
    res_rot = compute_follower_facing_yaw(
        traj_odom, (2.0, 0.0), 0.5 * math.pi, waypoint=wp, destination_id="X03.08"
    )
    assert res_rot.source == "trajectory_snapped"
    assert _angle_err_deg(res_rot.yaw_map, -0.5 * math.pi) < 1e-6

    # 2) Wrap around ±pi boundary: raw bearing = -175 deg should snap cleanly to pi
    snapped_yaw, is_snapped = snap_yaw_to_axis(math.radians(-175.0))
    assert is_snapped is True
    assert _angle_err_deg(snapped_yaw, math.pi) < 1e-6

    # 3) Map tilted by +5 deg with perpendicular trained yaw: corridor axis offset = +5 deg snaps to +5 deg
    wp_perp = {"name": "X03.10", "pose": [-4.35, 4.08, 1.58]}
    cfg_tilt = ArrivalYawConfig(axis_offset_rad=math.radians(5.0))
    traj_tilt = _line_pts(2.0, 0.18, 0.0, 0.0)  # bearing ~ +5.1 deg
    res_tilt = compute_follower_facing_yaw(
        traj_tilt, (0.0, 0.0), 0.0, waypoint=wp_perp, destination_id="X03.10", cfg=cfg_tilt
    )
    assert res_tilt.source == "trajectory_snapped"
    assert _angle_err_deg(res_tilt.yaw_map, math.radians(5.0)) < 1e-6


if __name__ == "__main__":
    import pytest

    raise SystemExit(pytest.main([__file__, "-v"]))
