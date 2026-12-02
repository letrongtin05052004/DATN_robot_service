"""Visual Place Recognition (VPR) for Floor X3 Global Localization (Zero Wall Stickers).

Uses DINOv2 ViT-S/14 + GeM pooling (on-demand, lazy-loaded on Laptop — 0% Pi 5 CPU impact)
to narrow down 4 panoramic snapshots (0°, 90°, 180°, 270°) captured during a 360° spin
into Top-K spatially distinct candidate centers for local 2D LiDAR MapMatcher.
"""

from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Any, Callable, Sequence

import numpy as np
from PIL import Image


def _wrap_angle(a: float) -> float:
    return (a + math.pi) % (2.0 * math.pi) - math.pi


def fetch_pi_snapshot(
    camera_url: str,
    internal_token: str = "",
    timeout_s: float = 2.0,
) -> Image.Image | None:
    """Fetch a single JPEG frame from Pi 5 MJPEG server (:8090/snapshot.jpg)."""
    if not camera_url:
        return None
    url = camera_url.rstrip("/") + "/snapshot.jpg"
    headers = {"X-CDT14-Token": internal_token.strip()} if internal_token.strip() else {}
    try:
        import httpx

        with httpx.Client(timeout=timeout_s) as client:
            resp = client.get(url, headers=headers)
            if resp.status_code != 200 or not resp.content:
                return None
            return Image.open(io.BytesIO(resp.content)).convert("RGB")
    except Exception:
        return None


class DINOv2Embedder:
    """Lazy-loaded DINOv2 ViT-S/14 + GeM (p=3.0) L2-normalized image descriptor."""

    def __init__(self, device: str = "auto", gem_p: float = 3.0) -> None:
        self._requested_device = device
        self._gem_p = float(gem_p)
        self._model: Any = None
        self._device: str = "cpu"

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        import torch

        if self._requested_device == "auto":
            self._device = "cuda" if torch.cuda.is_available() else "cpu"
        else:
            self._device = self._requested_device
        model = torch.hub.load("facebookresearch/dinov2", "dinov2_vits14", verbose=False)
        model.eval().to(self._device)
        self._model = model

    @staticmethod
    def preprocess(img: Image.Image, size: int = 224) -> np.ndarray:
        """Resize & ImageNet-normalize PIL RGB image to (3, H, W) float32."""
        rgb = img.convert("RGB").resize((size, size), Image.Resampling.BILINEAR)
        arr = np.asarray(rgb, dtype=np.float32) / 255.0
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        arr = (arr - mean) / std
        return np.transpose(arr, (2, 0, 1)).astype(np.float32)

    def embed(self, img: Image.Image) -> np.ndarray:
        """Compute L2-normalized (384,) float32 GeM descriptor for one PIL image."""
        self._ensure_loaded()
        import torch

        x = torch.from_numpy(self.preprocess(img)).unsqueeze(0).to(self._device)
        with torch.no_grad():
            feats = self._model.forward_features(x)
            # Use signed CLS token + mean patch token (zero-mean LayerNorm features);
            # clamping to >=0 would collapse all images into the positive orthant (sim ~0.93).
            cls_tok = feats["x_norm_clstoken"][0]  # (384,)
            patch_mean = feats["x_norm_patchtokens"][0].mean(dim=0)  # (384,)
            vec = (0.5 * cls_tok + 0.5 * patch_mean).detach().cpu().numpy().astype(np.float32)
        norm = float(np.linalg.norm(vec))
        return (vec / norm).astype(np.float32) if norm > 1e-9 else vec


class VisualPlaceDB:
    """Compact NPZ database of (x, y, yaw) poses and L2-normalized visual descriptors."""

    def __init__(
        self,
        poses: np.ndarray | None = None,
        embeddings: np.ndarray | None = None,
        tags: Sequence[str] | None = None,
    ) -> None:
        if poses is None or len(poses) == 0:
            self.poses = np.empty((0, 3), dtype=np.float32)
            self.embeddings = np.empty((0, 0), dtype=np.float32)
            self.tags: list[str] = []
        else:
            self.poses = np.asarray(poses, dtype=np.float32).reshape((-1, 3))
            emb = np.asarray(embeddings, dtype=np.float32)
            norms = np.linalg.norm(emb, axis=1, keepdims=True)
            norms = np.where(norms > 1e-9, norms, 1.0)
            self.embeddings = (emb / norms).astype(np.float32)
            self.tags = list(tags) if tags is not None else ["default"] * len(self.poses)

    def __len__(self) -> int:
        return int(self.poses.shape[0])

    def add(self, x: float, y: float, yaw: float, embedding: np.ndarray, tag: str = "default") -> None:
        vec = np.asarray(embedding, dtype=np.float32).ravel()
        norm = float(np.linalg.norm(vec))
        if norm > 1e-9:
            vec = (vec / norm).astype(np.float32)
        pose_row = np.array([[float(x), float(y), float(_wrap_angle(yaw))]], dtype=np.float32)
        if len(self) == 0:
            self.poses = pose_row
            self.embeddings = vec.reshape((1, -1))
            self.tags = [str(tag)]
        else:
            if vec.size != self.embeddings.shape[1]:
                raise ValueError(f"Embedding dim mismatch: {vec.size} != {self.embeddings.shape[1]}")
            self.poses = np.vstack([self.poses, pose_row])
            self.embeddings = np.vstack([self.embeddings, vec.reshape((1, -1))])
            self.tags.append(str(tag))

    def save(self, path: str | Path) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            p,
            poses=self.poses,
            embeddings=self.embeddings,
            tags=np.asarray(self.tags, dtype=object),
        )

    @classmethod
    def load(cls, path: str | Path) -> VisualPlaceDB:
        p = Path(path)
        if not p.exists():
            return cls()
        data = np.load(p, allow_pickle=True)
        poses = data["poses"]
        embeddings = data["embeddings"]
        tags = list(data["tags"].tolist()) if "tags" in data else ["default"] * len(poses)
        return cls(poses=poses, embeddings=embeddings, tags=tags)

    def query_top_k_multiview(
        self,
        view_embeddings: Sequence[tuple[float, np.ndarray]],
        *,
        top_k: int = 3,
        nms_dist_m: float = 2.0,
        spatial_radius_m: float = 1.5,
        yaw_tol_deg: float = 40.0,
        min_score: float = 0.35,
    ) -> list[dict[str, Any]]:
        """Score every DB pose as a candidate FINAL robot pose using multi-view yaw-consistent voting.

        `view_embeddings` is a list of `(dyaw_from_final_rad, l2_norm_embedding)` captured during
        an in-place 360° spin (e.g. dyaw = 0°, -90°, -180°, -270° relative to final robot heading).
        For each candidate final pose `(cx, cy, cyaw)` in the DB:
          For each query view `(dyaw_i, q_i)`:
            expected view heading = wrap(cyaw + dyaw_i)
            find the best matching DB entry within `spatial_radius_m` and `yaw_tol_deg` of that heading.
        Returns Top-K spatially distinct candidates sorted by mean cosine similarity.
        """
        if len(self) == 0 or not view_embeddings:
            return []

        q_vecs = []
        q_dyaws = []
        for dyaw, vec in view_embeddings:
            v = np.asarray(vec, dtype=np.float32).ravel()
            if v.size != self.embeddings.shape[1]:
                continue
            n = float(np.linalg.norm(v))
            if n > 1e-9:
                v = v / n
            q_vecs.append(v)
            q_dyaws.append(float(dyaw))
        if not q_vecs:
            return []

        Q = np.vstack(q_vecs)  # (V, D)
        sims = Q @ self.embeddings.T  # (V, N) cosine similarities

        n_db = len(self)
        xs = self.poses[:, 0]
        ys = self.poses[:, 1]
        yaws = self.poses[:, 2]
        yaw_tol_rad = math.radians(float(yaw_tol_deg))
        r2_max = float(spatial_radius_m) ** 2

        # Pairwise squared distances between DB poses
        dx = xs[:, None] - xs[None, :]
        dy = ys[:, None] - ys[None, :]
        near_spatial = (dx * dx + dy * dy) <= r2_max  # (N, N)

        scores = np.zeros(n_db, dtype=np.float32)
        matched_views = np.zeros(n_db, dtype=np.int32)

        for vi, dyaw in enumerate(q_dyaws):
            target_yaws = np.arctan2(np.sin(yaws + dyaw), np.cos(yaws + dyaw))  # (N,)
            # Angular diff between candidate's expected view yaw[i] and DB entry yaw[j]
            adiff = np.abs(np.arctan2(np.sin(yaws[None, :] - target_yaws[:, None]), np.cos(yaws[None, :] - target_yaws[:, None])))
            mask = near_spatial & (adiff <= yaw_tol_rad)
            # For each candidate i, take max cosine similarity among valid neighbors j
            row_sims = np.where(mask, sims[vi][None, :], -2.0)
            best_v = row_sims.max(axis=1)
            valid = best_v > -1.5
            scores += np.where(valid, best_v, 0.0)
            matched_views += valid.astype(np.int32)

        # Score by mean cosine similarity across matched views (require >=2 matched views when
        # >=2 query views are given) WITHOUT giving an unfair bonus to turnaround corners that
        # happened to record 4 headings while mid-corridor points only recorded 2 headings (+-90 deg).
        min_req = min(2, len(q_dyaws))
        denom = np.maximum(matched_views, 1).astype(np.float32)
        final_scores = np.where(matched_views >= min_req, scores / denom, -1.0)

        order = np.argsort(final_scores)[::-1]
        results: list[dict[str, Any]] = []
        for idx in order:
            sc = float(final_scores[idx])
            if sc < float(min_score):
                break
            cx, cy, cyaw = float(xs[idx]), float(ys[idx]), float(yaws[idx])
            if all(
                math.hypot(cx - r["x"], cy - r["y"]) >= float(nms_dist_m)
                or abs(_wrap_angle(cyaw - r["yaw"])) >= math.radians(60.0)
                for r in results
            ):
                results.append(
                    {
                        "x": round(cx, 4),
                        "y": round(cy, 4),
                        "yaw": round(cyaw, 4),
                        "vis_score": round(sc, 4),
                        "matched_views": int(matched_views[idx]),
                        "total_views": len(q_dyaws),
                    }
                )
                if len(results) >= int(top_k):
                    break
        return results
