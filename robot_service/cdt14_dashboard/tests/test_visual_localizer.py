"""Unit tests for Visual Place Recognition + Local LiDAR MapMatcher + Anisotropic Covariance."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
import yaml
from PIL import Image

from cdt14_dashboard.global_localizer import (
    MapMatcher,
    build_anisotropic_cov_36,
    fuse_scans_to_base_frame,
)
from cdt14_dashboard.tests.test_global_localizer import _raycast_216deg
from cdt14_dashboard.visual_localizer import DINOv2Embedder, VisualPlaceDB


def test_visual_place_db_4view_distinguishes_0_vs_180_and_corridors(tmp_path: Path) -> None:
    rng = np.random.default_rng(42)
    dim = 64

    def _rand_unit() -> np.ndarray:
        v = rng.standard_normal(dim).astype(np.float32)
        return v / np.linalg.norm(v)

    # Create distinct descriptors for 4 views at corridor A (x=-14, y=15.6) and corridor B (x=-14, y=4.0)
    views_A = {deg: _rand_unit() for deg in (0, 90, 180, 270)}
    views_B = {deg: _rand_unit() for deg in (0, 90, 180, 270)}

    db = VisualPlaceDB()
    for deg, vec in views_A.items():
        db.add(-14.0, 15.6, math.radians(deg), vec, tag="day")
    for deg, vec in views_B.items():
        db.add(-14.0, 4.0, math.radians(deg), vec, tag="day")

    # Roundtrip save & load
    npz_path = tmp_path / "vpr_test.npz"
    db.save(npz_path)
    db2 = VisualPlaceDB.load(npz_path)
    assert len(db2) == 8

    # Query robot at corridor A facing 180° (views captured at relative dyaw = 0, -90, -180, -270)
    # Absolute view headings for final_yaw=180°: 180°, 90°, 0°, 270°
    noise = lambda v: (v + 0.05 * rng.standard_normal(dim).astype(np.float32))
    q_views = [
        (0.0, noise(views_A[180])),
        (math.radians(-90.0), noise(views_A[90])),
        (math.radians(-180.0), noise(views_A[0])),
        (math.radians(-270.0), noise(views_A[270])),
    ]
    top = db2.query_top_k_multiview(q_views, top_k=3)
    assert len(top) >= 1
    best = top[0]
    assert math.hypot(best["x"] - (-14.0), best["y"] - 15.6) < 0.1
    yaw_err = abs((best["yaw"] - math.pi + math.pi) % (2.0 * math.pi) - math.pi)
    assert math.degrees(yaw_err) < 5.0
    assert best["vis_score"] > 0.85


def test_build_anisotropic_cov_36_rotates_with_heading() -> None:
    # Heading along +X (yaw=0): longitudinal variance along X, tight lateral along Y
    c0 = build_anisotropic_cov_36(0.0, sigma_long_m=1.5, sigma_lat_m=0.15, sigma_yaw_deg=5.0)
    assert len(c0) == 36
    assert abs(c0[0] - 2.25) < 1e-4
    assert abs(c0[7] - 0.0225) < 1e-4
    assert abs(c0[1]) < 1e-4

    # Heading along +Y (yaw=90°): longitudinal variance rotates onto Y, tight lateral onto X
    c90 = build_anisotropic_cov_36(math.pi / 2.0, sigma_long_m=1.5, sigma_lat_m=0.15, sigma_yaw_deg=5.0)
    assert abs(c90[0] - 0.0225) < 1e-4
    assert abs(c90[7] - 2.25) < 1e-4
    assert abs(c90[1]) < 1e-4

    # Diagonal robot (yaw=115°) in a Y-corridor snaps longitudinal ellipse to 90° corridor axis
    c_diag = build_anisotropic_cov_36(math.radians(115.0), sigma_long_m=1.5, sigma_lat_m=0.15, sigma_yaw_deg=5.0)
    assert abs(c_diag[0] - 0.0225) < 1e-4
    assert abs(c_diag[7] - 2.25) < 1e-4


def test_longitudinal_corridor_passes_while_180_flip_rejects() -> None:
    from cdt14_dashboard.global_localizer import evaluate_global_match_safety

    # Pure longitudinal shift in VPR straight corridor (second_score=0 after filtering longitudinal shifts) -> PASS
    ok, reason = evaluate_global_match_safety(
        {"ok": True, "x": 0.7, "y": 10.0, "yaw": 1.57, "score": 0.91, "second_score": 0.0, "margin": 0.91, "num_pts": 120},
        allow_longitudinal_corridor=True,
    )
    assert ok is True and reason == "ok"

    # Competing 180-deg flip or different VPR center with near-equal score -> REJECT
    ok, reason = evaluate_global_match_safety(
        {"ok": True, "x": 0.7, "y": 10.0, "yaw": 1.57, "score": 0.89, "second_score": 0.88, "margin": 0.01, "num_pts": 120},
        min_margin=0.03,
        allow_longitudinal_corridor=True,
    )
    assert ok is False and "ambiguous_corridor_match" in reason


def test_map_matcher_match_local_on_floor_x3_map() -> None:
    map_yaml = Path("/home/tinle/DATN/robot_service/ROS2/maps/floor_x3_map.yaml")
    map_pgm = Path("/home/tinle/DATN/robot_service/ROS2/maps/floor_x3_map.pgm")
    if not map_yaml.exists() or not map_pgm.exists():
        pytest.skip("floor_x3_map not present")

    meta = yaml.safe_load(map_yaml.read_text(encoding="utf-8"))
    img = np.flipud(np.array(Image.open(map_pgm)))
    grid = np.full(img.shape, -1, dtype=np.int16)
    grid[img < 50] = 100
    grid[img > 250] = 0

    matcher = MapMatcher(
        grid.shape[1], grid.shape[0], float(meta["resolution"]), float(meta["origin"][0]), float(meta["origin"][1]), grid.ravel()
    )
    occ = grid >= 50

    # Place robot near HOME (with staircase + plant alcoves) and give coarse visual candidate +-1.2m off
    tx, ty, tyaw = 0.20, 0.80, math.radians(90.0)
    samples = []
    for d in [0.0, math.radians(90), math.radians(180), math.radians(270)]:
        smp = _raycast_216deg(occ, float(meta["resolution"]), float(meta["origin"][0]), float(meta["origin"][1]), tx, ty, tyaw + d)
        smp["odom"] = (0.0, 0.0, d)
        samples.append(smp)
    px, py = fuse_scans_to_base_frame(samples, samples[-1]["odom"])
    true_final_yaw = (tyaw + math.radians(270) + math.pi) % (2.0 * math.pi) - math.pi

    centers = [
        {"x": 0.4, "y": 1.6, "yaw": true_final_yaw + math.radians(12.0), "vis_score": 0.88},
        {"x": -14.0, "y": 15.5, "yaw": 0.0, "vis_score": 0.52},
    ]
    res = matcher.match_local(px, py, centers, radius_m=2.5, yaw_window_deg=35.0)
    assert res["ok"] is True
    assert res["score"] >= 0.80
    assert math.hypot(res["x"] - tx, res["y"] - ty) < 0.08
    yaw_err = math.degrees(abs((res["yaw"] - true_final_yaw + math.pi) % (2.0 * math.pi) - math.pi))
    assert yaw_err < 4.0


def test_dinov2_preprocess_shape() -> None:
    img = Image.new("RGB", (640, 480), color=(120, 140, 160))
    arr = DINOv2Embedder.preprocess(img, size=224)
    assert arr.shape == (3, 224, 224)
    assert arr.dtype == np.float32
