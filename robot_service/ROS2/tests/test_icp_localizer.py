"""Unit tests for 2D Point-to-Line ICP Doorway Localizer (icp_localizer.py)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from icp_localizer import icp_match_scans, scan_to_base_points  # noqa: E402


def _make_doorway_corridor_points(with_doorway: bool = True) -> np.ndarray:
    """Synthetic hallway walls along X with an optional doorway alcove + pillar at x=2..3m."""
    pts = []
    # Top wall (y = +1.0) and bottom wall (y = -1.0)
    for x in np.linspace(-2.0, 6.0, 80):
        if with_doorway and 1.8 <= x <= 3.0:
            # Doorway recess stepping out to y = +1.55
            pts.append([x, 1.55])
        else:
            pts.append([x, 1.0])
        pts.append([x, -1.0])
    if with_doorway:
        # Doorway jambs (vertical edges providing strong longitudinal observability!)
        for y in np.linspace(1.0, 1.55, 14):
            pts.append([1.8, y])
            pts.append([3.0, y])
        # End wall / corner at x = 6.0
        for y in np.linspace(-1.0, 1.0, 20):
            pts.append([6.0, y])
    return np.asarray(pts, dtype=np.float32)


def _transform_pts_as_robot_moved(ref_pts: np.ndarray, err_x: float, err_y: float, err_yaw_deg: float) -> np.ndarray:
    """Simulate scan observed when robot is at (err_x, err_y, err_yaw) relative to taught pose."""
    th = math.radians(err_yaw_deg)
    c, s = math.cos(-th), math.sin(-th)
    dx = ref_pts[:, 0] - err_x
    dy = ref_pts[:, 1] - err_y
    return np.column_stack((dx * c - dy * s, dx * s + dy * c)).astype(np.float32)


def test_1_recovers_085m_longitudinal_and_yaw_error() -> None:
    ref = _make_doorway_corridor_points(with_doorway=True)
    # Robot stopped 0.85 m short (err_x = -0.85), 0.12 m right (err_y = -0.12), +6 deg yaw
    cur = _transform_pts_as_robot_moved(ref, err_x=-0.85, err_y=-0.12, err_yaw_deg=6.0)
    res = icp_match_scans(cur, ref)
    assert res["ok"] is True, res
    # Expected move in CURRENT robot frame = inv((-0.85, -0.12, +6 deg))
    th = math.radians(-6.0)
    exp_mx = -(math.cos(th) * (-0.85) - math.sin(th) * (-0.12))
    exp_my = -(math.sin(th) * (-0.85) + math.cos(th) * (-0.12))
    assert abs(res["move_x"] - exp_mx) < 0.03, res
    assert abs(res["move_y"] - exp_my) < 0.03, res
    assert abs(math.degrees(res["move_yaw"]) - (-6.0)) < 0.8, res
    assert res["rms_m"] < 0.02


def test_2_recovers_large_135m_longitudinal_offset() -> None:
    ref = _make_doorway_corridor_points(with_doorway=True)
    cur = _transform_pts_as_robot_moved(ref, err_x=1.35, err_y=0.05, err_yaw_deg=-4.0)
    res = icp_match_scans(cur, ref)
    assert res["ok"] is True, res
    # Robot overshot +1.35m -> must move ~ -1.35m back
    assert abs(res["move_x"] - (-1.35)) < 0.05, res
    assert abs(math.degrees(res["move_yaw"]) - 4.0) < 1.0, res


def test_3_rejects_featureless_parallel_hallway_via_hessian_gate() -> None:
    ref = _make_doorway_corridor_points(with_doorway=False)
    cur = _transform_pts_as_robot_moved(ref, err_x=-0.50, err_y=0.0, err_yaw_deg=0.0)
    res = icp_match_scans(cur, ref)
    assert res["ok"] is False
    assert res["reason"] == "unobservable_longitudinal"


def test_4_rejects_heavily_occluded_doorway() -> None:
    ref = _make_doorway_corridor_points(with_doorway=True)
    cur = _transform_pts_as_robot_moved(ref, err_x=-0.30, err_y=0.0, err_yaw_deg=0.0)
    # Replace 55% of points with random clutter (e.g., crowd standing in front of robot)
    rng = np.random.default_rng(42)
    n_bad = int(0.55 * len(cur))
    cur[:n_bad] = rng.uniform(-0.5, 0.8, size=(n_bad, 2)).astype(np.float32)
    res = icp_match_scans(cur, ref)
    assert res["ok"] is False
    assert res["reason"] == "low_inlier_ratio"


def test_5_rejects_shift_beyond_max_bounds() -> None:
    ref = _make_doorway_corridor_points(with_doorway=True)
    cur = _transform_pts_as_robot_moved(ref, err_x=-2.50, err_y=0.0, err_yaw_deg=0.0)
    res = icp_match_scans(cur, ref, max_shift_m=1.60)
    assert res["ok"] is False


def test_6_scan_to_base_points_applies_laser_offset() -> None:
    ranges = [float("nan"), 1.0, 2.0, float("inf")]
    pts = scan_to_base_points(ranges, angle_min=0.0, angle_inc=math.pi / 2.0, laser_offset=(0.165, 0.020, 0.0))
    assert pts.shape == (2, 2)
    # Beam 1 at angle pi/2, r=1.0 -> (0, 1.0) + (0.165, 0.020) = (0.165, 1.020)
    assert abs(pts[0, 0] - 0.165) < 1e-4
    assert abs(pts[0, 1] - 1.020) < 1e-4


def test_7_rejects_parallel_hallway_with_3_noise_points() -> None:
    """P1-3: A featureless corridor with only 3 perpendicular noise points must still be rejected."""
    ref = _make_doorway_corridor_points(with_doorway=False)
    noise = np.asarray([[2.5, 0.0], [2.5, 0.10], [2.5, 0.20]], dtype=np.float32)
    ref_with_noise = np.vstack((ref, noise))
    cur = _transform_pts_as_robot_moved(ref_with_noise, err_x=-0.40, err_y=0.0, err_yaw_deg=0.0)
    res = icp_match_scans(cur, ref_with_noise)
    assert res["ok"] is False
    assert res["reason"] == "unobservable_longitudinal"
