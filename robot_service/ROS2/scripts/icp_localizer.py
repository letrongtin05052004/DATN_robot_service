#!/usr/bin/env python3
"""2D Point-to-Line ICP Localizer for Doorway-Level Precision (2-5 cm) using Reference Scans.

Pure NumPy/SciPy (no ROS dependency) so it can be unit-tested offline and invoked directly
after Nav2 arrives within +-1.5 m of a taught room. Includes:
  1. Coarse 2D grid correlation pre-alignment (handles up to +-1.5 m longitudinal slip)
  2. Iterative Point-to-Line Gauss-Newton ICP refinement
  3. Strict safety & observability gates (inlier_ratio, RMS, Hessian min-eigenvalue)
     so featureless corridors or occluded doorways safely fall back to AMCL without false moves.
"""

from __future__ import annotations

import math
from typing import Any, Sequence

import numpy as np
from scipy.spatial import cKDTree


def _wrap_angle(a: float) -> float:
    return (a + math.pi) % (2.0 * math.pi) - math.pi


def scan_to_base_points(
    ranges: Sequence[float],
    angle_min: float,
    angle_inc: float,
    laser_offset: tuple[float, float, float] = (0.165, 0.020, 0.0),
    min_range_m: float = 0.25,
    max_range_m: float = 10.0,
) -> np.ndarray:
    """Convert a LaserScan into an (N, 2) float32 array of [x, y] points in `base_footprint`."""
    r = np.asarray(ranges, dtype=np.float32)
    if r.size == 0:
        return np.empty((0, 2), dtype=np.float32)
    angs = float(angle_min) + np.arange(r.size, dtype=np.float32) * float(angle_inc)
    valid = np.isfinite(r) & (r >= min_range_m) & (r <= max_range_m)
    if not np.any(valid):
        return np.empty((0, 2), dtype=np.float32)
    rv = r[valid]
    av = angs[valid]
    lx, ly, lyaw = laser_offset
    px_l = rv * np.cos(av)
    py_l = rv * np.sin(av)
    c, s = math.cos(lyaw), math.sin(lyaw)
    bx = px_l * c - py_l * s + lx
    by = px_l * s + py_l * c + ly
    return np.column_stack((bx, by)).astype(np.float32)


def _estimate_normals(pts: np.ndarray, k: int = 5, max_neigh_dist: float = 0.45) -> tuple[np.ndarray, np.ndarray]:
    """Estimate unit 2D surface normals for each point in `pts` (N, 2) via local PCA."""
    n = pts.shape[0]
    normals = np.zeros((n, 2), dtype=np.float64)
    valid = np.zeros(n, dtype=bool)
    if n < 3:
        return normals, valid
    tree = cKDTree(pts)
    kk = min(k, n)
    dists, idxs = tree.query(pts, k=kk)
    for i in range(n):
        nb_mask = dists[i] <= max_neigh_dist
        nb_idx = idxs[i][nb_mask]
        if nb_idx.size < 2:
            continue
        sub = pts[nb_idx].astype(np.float64)
        mean = sub.mean(axis=0)
        centered = sub - mean
        cov = centered.T @ centered
        eigvals, eigvecs = np.linalg.eigh(cov)
        # Smallest eigenvector is the normal; require clear line structure (not a round blob)
        if eigvals[1] > 1e-4 and eigvals[0] <= 0.25 * eigvals[1]:
            nv = eigvecs[:, 0]
            norm = math.hypot(float(nv[0]), float(nv[1]))
            if norm > 1e-9:
                normals[i] = nv / norm
                valid[i] = True
    return normals, valid


def _coarse_align(
    cur_pts: np.ndarray,
    ref_pts: np.ndarray,
    max_shift_m: float,
    max_yaw_deg: float,
) -> tuple[float, float, float]:
    """Fast 2D grid correlation to initialize ICP within +-0.10 m and +-3 deg."""
    res = 0.10
    pad = max_shift_m + 0.5
    xmin = float(ref_pts[:, 0].min()) - pad
    xmax = float(ref_pts[:, 0].max()) + pad
    ymin = float(ref_pts[:, 1].min()) - pad
    ymax = float(ref_pts[:, 1].max()) + pad
    gw = int(math.ceil((xmax - xmin) / res)) + 1
    gh = int(math.ceil((ymax - ymin) / res)) + 1
    if gw <= 0 or gh <= 0 or gw * gh > 400_000:
        return 0.0, 0.0, 0.0

    from scipy.ndimage import distance_transform_edt

    occ = np.zeros((gh, gw), dtype=bool)
    rx = np.clip(np.rint((ref_pts[:, 0] - xmin) / res).astype(np.int32), 0, gw - 1)
    ry = np.clip(np.rint((ref_pts[:, 1] - ymin) / res).astype(np.int32), 0, gh - 1)
    occ[ry, rx] = True
    dist_m = distance_transform_edt(~occ) * res
    field = np.exp(-0.5 * (dist_m / 0.18) ** 2).astype(np.float32)

    # Search tx, ty in [-max_shift_m, +max_shift_m] step 0.15m, yaw step 3 deg
    t_vals = np.arange(-max_shift_m, max_shift_m + 0.01, 0.15, dtype=np.float32)
    tx_g, ty_g = np.meshgrid(t_vals, t_vals)
    txs = tx_g.ravel()
    tys = ty_g.ravel()
    rad_mask = (txs * txs + tys * tys) <= (max_shift_m * max_shift_m + 0.05)
    txs, tys = txs[rad_mask], tys[rad_mask]

    yaws = np.deg2rad(np.arange(-max_yaw_deg, max_yaw_deg + 0.1, 3.0, dtype=np.float32))
    inv_res = 1.0 / res
    best = (-1.0, 0.0, 0.0, 0.0)
    cx = cur_pts[:, 0]
    cy = cur_pts[:, 1]
    for yaw in yaws:
        c, s = math.cos(float(yaw)), math.sin(float(yaw))
        qx = cx * c - cy * s
        qy = cx * s + cy * c
        gx = np.rint((txs[:, None] + qx[None, :] - xmin) * inv_res).astype(np.int32)
        gy = np.rint((tys[:, None] + qy[None, :] - ymin) * inv_res).astype(np.int32)
        inb = (gx >= 0) & (gx < gw) & (gy >= 0) & (gy < gh)
        sc = np.where(inb, field[np.clip(gy, 0, gh - 1), np.clip(gx, 0, gw - 1)], 0.0).mean(axis=1)
        bi = int(np.argmax(sc))
        if float(sc[bi]) > best[0]:
            best = (float(sc[bi]), float(txs[bi]), float(tys[bi]), float(yaw))
    return best[1], best[2], best[3]


def icp_match_scans(
    cur_pts: np.ndarray,
    ref_pts: np.ndarray,
    *,
    max_shift_m: float = 1.60,
    max_yaw_deg: float = 20.0,
    inlier_dist_m: float = 0.10,
    min_inlier_ratio: float = 0.55,
    max_rms_m: float = 0.045,
    min_trans_eig: float = 4.0,
    min_trans_eig_ratio: float = 0.08,
    max_iters: int = 25,
) -> dict[str, Any]:
    """Match `cur_pts` against `ref_pts` (both in robot `base_footprint` frame).

    Returns dict with:
      - ok: bool
      - reason: str ("ok" or rejection code)
      - move_x, move_y, move_yaw: residual motion in robot's CURRENT base_footprint frame
        needed to reach the exact taught reference pose!
      - inlier_ratio, rms_m, min_trans_eig
    """
    cur = np.asarray(cur_pts, dtype=np.float64)
    ref = np.asarray(ref_pts, dtype=np.float64)
    if cur.ndim != 2 or ref.ndim != 2 or cur.shape[0] < 15 or ref.shape[0] < 15:
        return {"ok": False, "reason": "insufficient_points", "move_x": 0.0, "move_y": 0.0, "move_yaw": 0.0}

    normals, n_valid = _estimate_normals(ref)
    if int(np.sum(n_valid)) < 10:
        return {"ok": False, "reason": "no_ref_normals", "move_x": 0.0, "move_y": 0.0, "move_yaw": 0.0}

    tree = cKDTree(ref)

    # Stage 1: Coarse grid alignment (avoids local minima for shifts up to +-1.6 m)
    tx, ty, th = _coarse_align(cur.astype(np.float32), ref.astype(np.float32), max_shift_m, max_yaw_deg)

    # Stage 2: Iterative Point-to-Line Gauss-Newton ICP
    # Transform maps cur -> ref: q = R(th) @ p + [tx, ty]
    for it in range(max_iters):
        c, s = math.cos(th), math.sin(th)
        qx = cur[:, 0] * c - cur[:, 1] * s + tx
        qy = cur[:, 0] * s + cur[:, 1] * c + ty
        q = np.column_stack((qx, qy))

        dists, idxs = tree.query(q)
        corresp_thresh = 0.35 if it < 6 else 0.18
        mask = (dists <= corresp_thresh) & n_valid[idxs]
        if int(np.sum(mask)) < 8:
            break

        p_m = cur[mask]
        q_m = q[mask]
        r_m = ref[idxs[mask]]
        nv = normals[idxs[mask]]

        # Point-to-line residual: e_i = n_i . (q_i - r_i)
        res_v = np.sum(nv * (q_m - r_m), axis=1)

        # Jacobian of q_i w.r.t. [tx, ty, th]:
        # dq/dtx = [1, 0], dq/dty = [0, 1], dq/dth = [-s*px - c*py, c*px - s*py]
        dq_dth_x = -s * p_m[:, 0] - c * p_m[:, 1]
        dq_dth_y = c * p_m[:, 0] - s * p_m[:, 1]
        j_th = nv[:, 0] * dq_dth_x + nv[:, 1] * dq_dth_y
        J = np.column_stack((nv[:, 0], nv[:, 1], j_th))

        # Huber-like weights to suppress outlier beams
        w = np.where(np.abs(res_v) <= 0.05, 1.0, 0.05 / np.maximum(np.abs(res_v), 1e-6))
        Jw = J * w[:, None]
        H = Jw.T @ J + np.diag([1e-4, 1e-4, 1e-4])
        g = Jw.T @ res_v
        try:
            delta = -np.linalg.solve(H, g)
        except np.linalg.LinAlgError:
            break

        tx += float(delta[0])
        ty += float(delta[1])
        th = _wrap_angle(th + float(delta[2]))
        if math.hypot(float(delta[0]), float(delta[1])) < 1e-4 and abs(float(delta[2])) < 1e-4:
            break

    # Final evaluation & observability gates
    c, s = math.cos(th), math.sin(th)
    q_final = np.column_stack((cur[:, 0] * c - cur[:, 1] * s + tx, cur[:, 0] * s + cur[:, 1] * c + ty))
    dists, idxs = tree.query(q_final)
    inliers = dists <= inlier_dist_m
    inlier_ratio = float(np.mean(inliers))
    if inlier_ratio < min_inlier_ratio:
        return {
            "ok": False,
            "reason": "low_inlier_ratio",
            "inlier_ratio": round(inlier_ratio, 3),
            "move_x": 0.0,
            "move_y": 0.0,
            "move_yaw": 0.0,
        }

    # Point-to-line RMS & translational Hessian observability on inliers with valid normals
    obs_mask = inliers & n_valid[idxs]
    if int(np.sum(obs_mask)) < 8:
        return {"ok": False, "reason": "insufficient_obs_inliers", "move_x": 0.0, "move_y": 0.0, "move_yaw": 0.0}

    nv_in = normals[idxs[obs_mask]]
    res_in = np.sum(nv_in * (q_final[obs_mask] - ref[idxs[obs_mask]]), axis=1)
    rms_m = float(np.sqrt(np.mean(res_in * res_in)))
    if rms_m > max_rms_m:
        return {
            "ok": False,
            "reason": "high_rms",
            "inlier_ratio": round(inlier_ratio, 3),
            "rms_m": round(rms_m, 4),
            "move_x": 0.0,
            "move_y": 0.0,
            "move_yaw": 0.0,
        }

    # Translational information matrix H_xy = sum(n_i n_i^T):
    # Require min eigenvalue >= max(min_trans_eig, min_trans_eig_ratio * N_obs)
    # so 2-3 noise points (person leg / trash bin) in a featureless hallway are rejected!
    n_obs = int(nv_in.shape[0])
    H_xy = nv_in.T @ nv_in
    eig_xy = np.linalg.eigvalsh(H_xy)
    min_eig = float(eig_xy[0])
    eig_thresh = max(float(min_trans_eig), float(min_trans_eig_ratio) * n_obs)
    if min_eig < eig_thresh:
        return {
            "ok": False,
            "reason": "unobservable_longitudinal",
            "inlier_ratio": round(inlier_ratio, 3),
            "rms_m": round(rms_m, 4),
            "min_trans_eig": round(min_eig, 3),
            "eig_thresh": round(eig_thresh, 2),
            "move_x": 0.0,
            "move_y": 0.0,
            "move_yaw": 0.0,
        }

    # Convert T_ref_cur = (tx, ty, th) to T_cur_ref = inv(T_ref_cur) = residual move in CURRENT base frame
    move_yaw = _wrap_angle(-th)
    ci, si = math.cos(move_yaw), math.sin(move_yaw)
    move_x = -(ci * tx - si * ty)
    move_y = -(si * tx + ci * ty)

    if math.hypot(move_x, move_y) > max_shift_m or abs(math.degrees(move_yaw)) > max_yaw_deg:
        return {
            "ok": False,
            "reason": "shift_out_of_bounds",
            "inlier_ratio": round(inlier_ratio, 3),
            "rms_m": round(rms_m, 4),
            "min_trans_eig": round(min_eig, 3),
            "move_x": 0.0,
            "move_y": 0.0,
            "move_yaw": 0.0,
        }

    return {
        "ok": True,
        "reason": "ok",
        "move_x": round(move_x, 4),
        "move_y": round(move_y, 4),
        "move_yaw": round(move_yaw, 4),
        "inlier_ratio": round(inlier_ratio, 3),
        "rms_m": round(rms_m, 4),
        "min_trans_eig": round(min_eig, 2),
    }
