"""Deterministic 2D Global Self-Localization via 360-deg Scan Fusion + Coarse-to-Fine Map Correlation.

Replaces blind Monte-Carlo `/reinitialize_global_localization` (which collapses prematurely onto
wrong walls when AMCL uses sharp `sigma_hit=0.03` and 2500 particles over a rectangular room)
with an exact, deterministic 2-stage search over every free cell and 360-deg yaw on `/map`,
followed by `/initialpose` + AMCL nomotion lock.
"""

from __future__ import annotations

import math
import time
from typing import Any, Sequence

import numpy as np
from scipy.ndimage import binary_erosion, distance_transform_edt


def _wrap_angle(a: float) -> float:
    return (a + math.pi) % (2.0 * math.pi) - math.pi


def fuse_scans_to_base_frame(
    samples: Sequence[dict[str, Any]],
    final_odom: tuple[float, float, float],
    laser_offset: tuple[float, float, float] = (0.165, 0.020, 0.0),
    min_range_m: float = 0.25,
    max_range_m: float = 10.0,
    num_angle_bins: int = 180,
) -> tuple[np.ndarray, np.ndarray]:
    """Fuse multiple (odom, LaserScan) samples taken during an in-place spin into a single 360-deg
    point cloud expressed in the robot's FINAL `base_footprint` frame.

    Each sample dict must contain:
      - odom: (ox, oy, oyaw)
      - ranges: sequence[float]
      - angle_min: float
      - angle_increment: float
      - range_min: float (optional)
      - range_max: float (optional)
    """
    lx, ly, lyaw = laser_offset
    fx, fy, fyaw = final_odom
    c_l, s_l = math.cos(lyaw), math.sin(lyaw)
    c_inv, s_inv = math.cos(-fyaw), math.sin(-fyaw)

    all_bx: list[np.ndarray] = []
    all_by: list[np.ndarray] = []

    for smp in samples:
        ranges = np.asarray(smp["ranges"], dtype=np.float32)
        if ranges.size == 0:
            continue
        r_min = max(min_range_m, float(smp.get("range_min", 0.0) or 0.0))
        r_max = min(max_range_m, float(smp.get("range_max", max_range_m) or max_range_m))
        angles = float(smp["angle_min"]) + np.arange(ranges.size, dtype=np.float32) * float(smp["angle_increment"])
        valid = np.isfinite(ranges) & (ranges >= r_min) & (ranges <= r_max)
        if not np.any(valid):
            continue

        # 1. laser_frame -> sample base_footprint
        r_v = ranges[valid]
        a_v = angles[valid]
        px_l = r_v * np.cos(a_v)
        py_l = r_v * np.sin(a_v)
        px_b = px_l * c_l - py_l * s_l + lx
        py_b = px_l * s_l + py_l * c_l + ly

        # 2. sample base_footprint -> odom
        ox, oy, oyaw = smp["odom"]
        c_o, s_o = math.cos(oyaw), math.sin(oyaw)
        wx = px_b * c_o - py_b * s_o + ox
        wy = px_b * s_o + py_b * c_o + oy

        # 3. odom -> final base_footprint
        dx = wx - fx
        dy = wy - fy
        fbx = dx * c_inv - dy * s_inv
        fby = dx * s_inv + dy * c_inv
        all_bx.append(fbx.astype(np.float32))
        all_by.append(fby.astype(np.float32))

    if not all_bx:
        return np.empty(0, dtype=np.float32), np.empty(0, dtype=np.float32)

    xs = np.concatenate(all_bx)
    ys = np.concatenate(all_by)

    # Deduplicate into uniform angular bins (median range per bin -> crisp, uniform 360-deg cloud)
    angs = np.arctan2(ys, xs)  # [-pi, pi]
    rs = np.hypot(xs, ys)
    bins = np.floor((angs + math.pi) / (2.0 * math.pi) * num_angle_bins).astype(np.int32)
    bins = np.clip(bins, 0, num_angle_bins - 1)

    out_x: list[float] = []
    out_y: list[float] = []
    bin_step = (2.0 * math.pi) / num_angle_bins
    for b in np.unique(bins):
        mask = bins == b
        r_med = float(np.median(rs[mask]))
        # Use circular mean angle or bin center; median angle inside bin is accurate and fast
        a_med = float(np.median(angs[mask]))
        if abs(a_med - (-math.pi + (b + 0.5) * bin_step)) > bin_step:
            a_med = -math.pi + (b + 0.5) * bin_step
        out_x.append(r_med * math.cos(a_med))
        out_y.append(r_med * math.sin(a_med))

    return np.asarray(out_x, dtype=np.float32), np.asarray(out_y, dtype=np.float32)


class MapMatcher:
    """Precomputed 2D likelihood fields from an OccupancyGrid for fast, exact global scan matching."""

    def __init__(
        self,
        width: int,
        height: int,
        resolution: float,
        origin_x: float,
        origin_y: float,
        grid_data: Sequence[int] | np.ndarray,
        *,
        robot_erode_m: float = 0.20,
        coarse_step_m: float = 0.15,
        sigma_coarse_m: float = 0.14,
        sigma_fine_m: float = 0.045,
    ) -> None:
        self.width = int(width)
        self.height = int(height)
        self.resolution = float(resolution)
        self.inv_res = 1.0 / self.resolution
        self.origin_x = float(origin_x)
        self.origin_y = float(origin_y)

        grid = np.asarray(grid_data, dtype=np.int16).reshape((self.height, self.width))
        self.occ = grid >= 50
        self.free = grid == 0

        erode_px = max(1, int(round(robot_erode_m / self.resolution)))
        yy, xx = np.ogrid[-erode_px : erode_px + 1, -erode_px : erode_px + 1]
        disk = (xx * xx + yy * yy) <= (erode_px * erode_px)
        self.free_eroded = binary_erosion(self.free, structure=disk)
        if not np.any(self.free_eroded):
            self.free_eroded = self.free

        dist_m = distance_transform_edt(~self.occ) * self.resolution
        self.L_coarse = np.exp(-0.5 * (dist_m / sigma_coarse_m) ** 2).astype(np.float32)
        self.L_fine = np.exp(-0.5 * (dist_m / sigma_fine_m) ** 2).astype(np.float32)

        stride = max(1, int(round(coarse_step_m / self.resolution)))
        ys, xs = np.where(self.free_eroded[::stride, ::stride])
        self.cand_x = (self.origin_x + (xs * stride + 0.5) * self.resolution).astype(np.float32)
        self.cand_y = (self.origin_y + (ys * stride + 0.5) * self.resolution).astype(np.float32)

    def _score_batch(
        self,
        xs: np.ndarray,
        ys: np.ndarray,
        yaw: float,
        px: np.ndarray,
        py: np.ndarray,
        field: np.ndarray,
        check_visibility: bool = False,
    ) -> np.ndarray:
        c, sn = math.cos(yaw), math.sin(yaw)
        rx = px * c - py * sn
        ry = px * sn + py * c

        gx = np.rint((xs[:, None] + rx[None, :] - self.origin_x) * self.inv_res).astype(np.int32)
        gy = np.rint((ys[:, None] + ry[None, :] - self.origin_y) * self.inv_res).astype(np.int32)
        inb = (gx >= 0) & (gx < self.width) & (gy >= 0) & (gy < self.height)
        vals = np.where(
            inb,
            field[np.clip(gy, 0, self.height - 1), np.clip(gx, 0, self.width - 1)],
            -0.15,
        )

        if check_visibility:
            # Penalize poses where rays pass straight through solid map walls (0.50*r and 0.78*r)
            for frac in (0.50, 0.78):
                mx = np.rint((xs[:, None] + (rx * frac)[None, :] - self.origin_x) * self.inv_res).astype(np.int32)
                my = np.rint((ys[:, None] + (ry * frac)[None, :] - self.origin_y) * self.inv_res).astype(np.int32)
                minb = (mx >= 0) & (mx < self.width) & (my >= 0) & (my < self.height)
                hit_wall = minb & self.occ[np.clip(my, 0, self.height - 1), np.clip(mx, 0, self.width - 1)]
                vals = np.where(hit_wall, vals - 0.50, vals)

        return vals.mean(axis=1)

    def match(
        self,
        pts_x: np.ndarray,
        pts_y: np.ndarray,
        *,
        coarse_yaw_step_deg: float = 5.0,
        top_k_peaks: int = 16,
    ) -> dict[str, Any]:
        """Find the globally optimal robot pose (x, y, yaw) in `map` frame."""
        t0 = time.monotonic()
        pts_x = np.asarray(pts_x, dtype=np.float32)
        pts_y = np.asarray(pts_y, dtype=np.float32)
        if pts_x.size < 10 or self.cand_x.size == 0:
            return {
                "ok": False,
                "error": "insufficient_scan_or_map",
                "num_pts": int(pts_x.size),
                "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 1),
            }

        # Stage 1: Coarse global search (all free cells x 72 yaws)
        idx_c = np.linspace(0, pts_x.size - 1, min(72, pts_x.size), dtype=int)
        px_c, py_c = pts_x[idx_c], pts_y[idx_c]
        yaws_c = np.deg2rad(np.arange(0.0, 360.0, coarse_yaw_step_deg, dtype=np.float32))

        coarse_scores = np.empty((yaws_c.size, self.cand_x.size), dtype=np.float32)
        for yi, yaw in enumerate(yaws_c):
            coarse_scores[yi] = self._score_batch(
                self.cand_x, self.cand_y, float(yaw), px_c, py_c, self.L_coarse, check_visibility=False
            )

        # Extract Top-K spatially/angularly distinct peaks (NMS)
        flat_order = np.argsort(coarse_scores.ravel())[::-1]
        peaks: list[tuple[float, float, float, float]] = []
        n_cand = self.cand_x.size
        for fi in flat_order:
            yi, ci = divmod(int(fi), n_cand)
            x0, y0, a0 = float(self.cand_x[ci]), float(self.cand_y[ci]), float(yaws_c[yi])
            if all(
                math.hypot(x0 - px0, y0 - py0) >= 0.40 or abs(_wrap_angle(a0 - pa0)) >= math.radians(25.0)
                for px0, py0, pa0, _ in peaks
            ):
                peaks.append((x0, y0, a0, float(coarse_scores[yi, ci])))
                if len(peaks) >= top_k_peaks:
                    break

        # Stage 2a: Fine search + visibility check around each Top-K peak
        fine_candidates: list[tuple[float, float, float, float]] = []
        dxs = np.arange(-0.20, 0.201, 0.04, dtype=np.float32)
        dys = np.arange(-0.20, 0.201, 0.04, dtype=np.float32)
        das = np.deg2rad(np.arange(-8.0, 8.1, 2.0, dtype=np.float32))

        for x0, y0, a0, _ in peaks:
            gx0, gy0 = np.meshgrid(x0 + dxs, y0 + dys)
            fx = gx0.ravel()
            fy = gy0.ravel()
            # Keep only cells inside free space
            ix = np.rint((fx - self.origin_x) * self.inv_res).astype(np.int32)
            iy = np.rint((fy - self.origin_y) * self.inv_res).astype(np.int32)
            valid_c = (ix >= 0) & (ix < self.width) & (iy >= 0) & (iy < self.height)
            valid_c &= self.free[np.clip(iy, 0, self.height - 1), np.clip(ix, 0, self.width - 1)]
            if not np.any(valid_c):
                continue
            fx, fy = fx[valid_c], fy[valid_c]

            best_f = (-1e9, x0, y0, a0)
            for da in das:
                yaw = float(a0 + da)
                sc = self._score_batch(fx, fy, yaw, pts_x, pts_y, self.L_fine, check_visibility=True)
                bi = int(np.argmax(sc))
                if float(sc[bi]) > best_f[0]:
                    best_f = (float(sc[bi]), float(fx[bi]), float(fy[bi]), yaw)
            fine_candidates.append(best_f)

        if not fine_candidates:
            return {
                "ok": False,
                "error": "no_valid_pose_found",
                "num_pts": int(pts_x.size),
                "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 1),
            }

        fine_candidates.sort(key=lambda t: t[0], reverse=True)
        best_sc, bx, by, ba = fine_candidates[0]

        # Stage 2b: Ultra-fine polish around the winner (+-0.05m @ 0.02m, +-2 deg @ 0.5 deg)
        udx = np.arange(-0.04, 0.041, 0.02, dtype=np.float32)
        udy = np.arange(-0.04, 0.041, 0.02, dtype=np.float32)
        uda = np.deg2rad(np.arange(-2.0, 2.01, 0.5, dtype=np.float32))
        ugx, ugy = np.meshgrid(bx + udx, by + udy)
        ufx, ufy = ugx.ravel(), ugy.ravel()
        for da in uda:
            yaw = float(ba + da)
            sc = self._score_batch(ufx, ufy, yaw, pts_x, pts_y, self.L_fine, check_visibility=True)
            bi = int(np.argmax(sc))
            if float(sc[bi]) > best_sc:
                best_sc, bx, by, ba = float(sc[bi]), float(ufx[bi]), float(ufy[bi]), yaw

        ba = _wrap_angle(ba)

        # Find best distinct runner-up (>= 0.50m or >= 30 deg away) to compute confidence margin
        second_sc = 0.0
        for sc, rx, ry, ra in fine_candidates[1:]:
            if math.hypot(rx - bx, ry - by) >= 0.50 or abs(_wrap_angle(ra - ba)) >= math.radians(30.0):
                second_sc = sc
                break

        return {
            "ok": True,
            "x": round(bx, 4),
            "y": round(by, 4),
            "yaw": round(ba, 4),
            "score": round(best_sc, 4),
            "second_score": round(second_sc, 4),
            "margin": round(best_sc - second_sc, 4),
            "num_pts": int(pts_x.size),
            "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 1),
        }

    def match_local(
        self,
        pts_x: np.ndarray,
        pts_y: np.ndarray,
        centers: Sequence[dict[str, Any]],
        *,
        radius_m: float = 2.5,
        yaw_window_deg: float = 35.0,
        coarse_yaw_step_deg: float = 5.0,
    ) -> dict[str, Any]:
        """Local 2D scan-to-map matching restricted to `radius_m` & `yaw_window_deg` around
        Top-K visual candidate centers (10x faster and immune to symmetric-corridor jumps)."""
        t0 = time.monotonic()
        pts_x = np.asarray(pts_x, dtype=np.float32)
        pts_y = np.asarray(pts_y, dtype=np.float32)
        if pts_x.size < 10 or self.cand_x.size == 0 or not centers:
            return {
                "ok": False,
                "error": "insufficient_scan_map_or_centers",
                "num_pts": int(pts_x.size),
                "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 1),
            }

        idx_c = np.linspace(0, pts_x.size - 1, min(72, pts_x.size), dtype=int)
        px_c, py_c = pts_x[idx_c], pts_y[idx_c]
        r2 = float(radius_m) ** 2
        yaw_deltas = np.deg2rad(
            np.arange(-float(yaw_window_deg), float(yaw_window_deg) + 0.1, float(coarse_yaw_step_deg), dtype=np.float32)
        )

        # Stage 1: Coarse search only within each visual center's neighborhood
        peaks: list[tuple[float, float, float, float, int]] = []
        for c_idx, ctr in enumerate(centers):
            cx, cy, cyaw = float(ctr["x"]), float(ctr["y"]), float(ctr["yaw"])
            in_rad = ((self.cand_x - cx) ** 2 + (self.cand_y - cy) ** 2) <= r2
            if not np.any(in_rad):
                continue
            sub_x = self.cand_x[in_rad]
            sub_y = self.cand_y[in_rad]
            yaws_c = np.array([_wrap_angle(cyaw + float(d)) for d in yaw_deltas], dtype=np.float32)
            c_scores = np.empty((yaws_c.size, sub_x.size), dtype=np.float32)
            for yi, yaw in enumerate(yaws_c):
                c_scores[yi] = self._score_batch(sub_x, sub_y, float(yaw), px_c, py_c, self.L_coarse, check_visibility=False)
            flat_order = np.argsort(c_scores.ravel())[::-1]
            n_sub = sub_x.size
            added = 0
            for fi in flat_order:
                yi, ci = divmod(int(fi), n_sub)
                x0, y0, a0 = float(sub_x[ci]), float(sub_y[ci]), float(yaws_c[yi])
                if all(
                    math.hypot(x0 - px0, y0 - py0) >= 0.40 or abs(_wrap_angle(a0 - pa0)) >= math.radians(25.0)
                    for px0, py0, pa0, _, _ in peaks
                ):
                    peaks.append((x0, y0, a0, float(c_scores[yi, ci]), c_idx))
                    added += 1
                    if added >= 4:
                        break

        if not peaks:
            return {
                "ok": False,
                "error": "no_local_candidates_in_free_space",
                "num_pts": int(pts_x.size),
                "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 1),
            }

        # Stage 2a: Fine search + visibility check around each peak
        fine_candidates: list[tuple[float, float, float, float, int]] = []
        dxs = np.arange(-0.20, 0.201, 0.04, dtype=np.float32)
        dys = np.arange(-0.20, 0.201, 0.04, dtype=np.float32)
        das = np.deg2rad(np.arange(-8.0, 8.1, 2.0, dtype=np.float32))

        for x0, y0, a0, _, c_idx in peaks:
            gx0, gy0 = np.meshgrid(x0 + dxs, y0 + dys)
            fx, fy = gx0.ravel(), gy0.ravel()
            ix = np.rint((fx - self.origin_x) * self.inv_res).astype(np.int32)
            iy = np.rint((fy - self.origin_y) * self.inv_res).astype(np.int32)
            valid_c = (ix >= 0) & (ix < self.width) & (iy >= 0) & (iy < self.height)
            valid_c &= self.free[np.clip(iy, 0, self.height - 1), np.clip(ix, 0, self.width - 1)]
            if not np.any(valid_c):
                continue
            fx, fy = fx[valid_c], fy[valid_c]
            best_f = (-1e9, x0, y0, a0, c_idx)
            for da in das:
                yaw = float(a0 + da)
                sc = self._score_batch(fx, fy, yaw, pts_x, pts_y, self.L_fine, check_visibility=True)
                bi = int(np.argmax(sc))
                if float(sc[bi]) > best_f[0]:
                    best_f = (float(sc[bi]), float(fx[bi]), float(fy[bi]), yaw, c_idx)
            fine_candidates.append(best_f)

        if not fine_candidates:
            return {
                "ok": False,
                "error": "no_valid_local_pose_found",
                "num_pts": int(pts_x.size),
                "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 1),
            }

        fine_candidates.sort(key=lambda t: t[0], reverse=True)
        best_sc, bx, by, ba, best_c_idx = fine_candidates[0]

        # Stage 2b: Ultra-fine polish
        udx = np.arange(-0.04, 0.041, 0.02, dtype=np.float32)
        udy = np.arange(-0.04, 0.041, 0.02, dtype=np.float32)
        uda = np.deg2rad(np.arange(-2.0, 2.01, 0.5, dtype=np.float32))
        ugx, ugy = np.meshgrid(bx + udx, by + udy)
        ufx, ufy = ugx.ravel(), ugy.ravel()
        for da in uda:
            yaw = float(ba + da)
            sc = self._score_batch(ufx, ufy, yaw, pts_x, pts_y, self.L_fine, check_visibility=True)
            bi = int(np.argmax(sc))
            if float(sc[bi]) > best_sc:
                best_sc, bx, by, ba = float(sc[bi]), float(ufx[bi]), float(ufy[bi]), yaw

        ba = _wrap_angle(ba)
        corridor_yaw = snap_to_manhattan_corridor_yaw(ba)
        c_lat, s_lat = -math.sin(corridor_yaw), math.cos(corridor_yaw)
        second_sc = 0.0
        for sc, rx, ry, ra, r_cidx in fine_candidates[1:]:
            lateral_diff = abs((rx - bx) * c_lat + (ry - by) * s_lat)
            yaw_diff = abs(_wrap_angle(ra - ba))
            # Only treat as competing ambiguity if different VPR center, yaw >= 15 deg, or lateral >= 0.30 m;
            # pure longitudinal shifts along the same straight corridor are handled by sigma_long + Active Verification.
            if r_cidx != best_c_idx or yaw_diff >= math.radians(15.0) or lateral_diff >= 0.30:
                second_sc = sc
                break

        return {
            "ok": True,
            "x": round(bx, 4),
            "y": round(by, 4),
            "yaw": round(ba, 4),
            "score": round(best_sc, 4),
            "second_score": round(second_sc, 4),
            "margin": round(best_sc - second_sc, 4),
            "best_center_idx": int(best_c_idx),
            "num_pts": int(pts_x.size),
            "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 1),
        }


def snap_to_manhattan_corridor_yaw(yaw_rad: float) -> float:
    """Snap arbitrary robot yaw to the nearest Manhattan corridor axis (0, ±pi/2, pi)."""
    step = math.pi * 0.5
    snapped = round(float(yaw_rad) / step) * step
    return _wrap_angle(snapped)


def build_anisotropic_cov_36(
    yaw_rad: float,
    *,
    sigma_long_m: float = 1.5,
    sigma_lat_m: float = 0.15,
    sigma_yaw_deg: float = 5.0,
    snap_corridor_axis: bool = True,
) -> list[float]:
    """Build a 6x6 (36-float) ROS2 PoseWithCovariance matrix aligned with the corridor axis.

    Encodes honest uncertainty in a corridor: larger longitudinal uncertainty along the corridor
    (`sigma_long_m`) and tight lateral (`sigma_lat_m`) & yaw (`sigma_yaw_deg`) uncertainty.
    """
    axis_yaw = snap_to_manhattan_corridor_yaw(yaw_rad) if snap_corridor_axis else float(yaw_rad)
    v_long = float(sigma_long_m) ** 2
    v_lat = float(sigma_lat_m) ** 2
    v_yaw = math.radians(float(sigma_yaw_deg)) ** 2
    c, s = math.cos(axis_yaw), math.sin(axis_yaw)
    cov_xx = c * c * v_long + s * s * v_lat
    cov_yy = s * s * v_long + c * c * v_lat
    cov_xy = c * s * (v_long - v_lat)
    cov = [0.0] * 36
    cov[0] = round(cov_xx, 6)
    cov[1] = round(cov_xy, 6)
    cov[6] = round(cov_xy, 6)
    cov[7] = round(cov_yy, 6)
    cov[35] = round(v_yaw, 6)
    return cov


def evaluate_global_match_safety(
    match: dict[str, Any],
    *,
    current_pose: tuple[float, float, float] | None = None,
    amcl_localized: bool = False,
    force: bool = False,
    min_score: float = 0.50,
    min_margin: float = 0.05,
    min_pts: int = 72,
    max_jump_m: float = 1.0,
    max_jump_deg: float = 20.0,
    allow_longitudinal_corridor: bool = False,
) -> tuple[bool, str]:
    """Reject ambiguous corridor matches, sparse scans, or sudden pose jumps before overwriting AMCL."""
    if not match or not match.get("ok"):
        return False, str((match or {}).get("error", "scan_match_failed"))
    num_pts = int(match.get("num_pts", 0))
    if num_pts < int(min_pts):
        return False, f"sparse_scan_pts({num_pts}<{min_pts})"
    score = float(match.get("score", 0.0))
    if score < float(min_score):
        return False, f"low_match_score({score:.3f}<{min_score:.2f})"

    near_current = False
    if current_pose is not None:
        dist_jump = math.hypot(float(match["x"]) - float(current_pose[0]), float(match["y"]) - float(current_pose[1]))
        yaw_jump_deg = math.degrees(abs(_wrap_angle(float(match["yaw"]) - float(current_pose[2]))))
        near_current = dist_jump <= float(max_jump_m) and yaw_jump_deg <= float(max_jump_deg)
        if amcl_localized and not force and not near_current:
            return (
                False,
                f"pose_jump_rejected(d={dist_jump:.2f}m>{max_jump_m:.1f}m_or_dyaw={yaw_jump_deg:.1f}deg>{max_jump_deg:.0f}deg)",
            )

    second_score = float(match.get("second_score", 0.0))
    margin = float(match.get("margin", score - second_score))
    if second_score <= 0.0:
        if not (allow_longitudinal_corridor or (near_current and num_pts >= max(int(min_pts), 100))):
            return False, "no_distinct_runner_up"
    elif margin < float(min_margin):
        return False, f"ambiguous_corridor_match(margin={margin:.3f}<{min_margin:.2f})"
    return True, "ok"
