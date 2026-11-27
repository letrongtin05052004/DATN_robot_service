"""Loader & atomic dual-file writer for ROS 2 lab_square_waypoints.yaml (schema v2)."""

from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import tempfile
from typing import Any
import yaml

ROS2_ROOT = Path(__file__).resolve().parent.parent / "ROS2"
DEFAULT_WAYPOINTS_PATH = ROS2_ROOT / "src" / "adam_bringup" / "config" / "lab_square_waypoints.yaml"
DEFAULT_MAPS_WAYPOINTS_PATH = ROS2_ROOT / "maps" / "lab_square_waypoints.yaml"

# Spec §5.2 exact teachpoint name regex
WAYPOINT_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{1,23}$")
PROTECTED_WAYPOINTS = frozenset({"home", "diem_1", "diem_2"})


class TeachpointExistsError(Exception):
    def __init__(self, name: str, old_pose: list[float] | None = None, protected: bool = False) -> None:
        self.name = name
        self.old_pose = old_pose
        self.protected = protected
        msg = (
            f"Điểm '{name}' đã tồn tại (pose cũ: {old_pose}). Gửi overwrite=true để xác nhận ghi đè."
            if not protected
            else f"Điểm chuẩn '{name}' đã PASS nghiệm thu (pose cũ: {old_pose}). Cần overwrite=true để xác nhận ghi đè."
        )
        super().__init__(msg)


def load_waypoints_yaml(path: Path | None = None) -> dict[str, Any]:
    """Read schema-v2 waypoints YAML. Returns normalized dict with map_id, sha256, waypoints."""
    target = path if path is not None else DEFAULT_WAYPOINTS_PATH
    if not target.exists():
        return {"map_id": "unknown", "source_map_sha256": "", "waypoints": {}}
    raw = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    waypoints: dict[str, dict[str, Any]] = {}
    for key, entry in (raw.get("waypoints") or {}).items():
        if not isinstance(entry, dict):
            continue
        pose = entry.get("pose")
        if not isinstance(pose, list) or len(pose) != 3:
            continue
        waypoints[str(key)] = {
            "name": str(entry.get("name") or key),
            "pose": [float(pose[0]), float(pose[1]), float(pose[2])],
            "clearance_m": float(entry.get("clearance_m", 0.0)),
        }
    return {
        "map_id": str(raw.get("map_id") or "lab_square_map"),
        "source_map_sha256": str(raw.get("source_map_sha256") or ""),
        "waypoints": waypoints,
    }


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        bak = path.with_suffix(path.suffix + ".bak")
        shutil.copy2(path, bak)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def save_waypoint_atomic(
    name: str,
    pose: tuple[float, float, float],
    amcl_cov: list[float] | None = None,
    *,
    overwrite: bool = False,
    paths: tuple[Path, ...] | None = None,
) -> dict[str, Any]:
    """Atomically save a teachpoint to both ROS2/maps and ROS2/src/adam_bringup/config YAML files (with .bak)."""
    clean = str(name or "").strip().lower()
    if not WAYPOINT_NAME_RE.match(clean):
        raise ValueError("Tên teachpoint phải theo chuẩn ^[a-z][a-z0-9_]{1,23}$ (bắt đầu bằng chữ thường, 2–24 ký tự)")
    px, py, pyaw = round(float(pose[0]), 4), round(float(pose[1]), 4), round(float(pose[2]), 4)
    cov = [round(float(v), 5) for v in (amcl_cov or [0.0, 0.0])[:2]]
    targets = paths if paths is not None else (DEFAULT_MAPS_WAYPOINTS_PATH, DEFAULT_WAYPOINTS_PATH)

    # First pass: inspect existing docs and enforce overwrite protection before touching disk
    docs: list[tuple[Path, dict[str, Any]]] = []
    old_pose: list[float] | None = None
    for wp_file in targets:
        doc = (
            yaml.safe_load(wp_file.read_text(encoding="utf-8"))
            if wp_file.exists()
            else {"schema_version": 2, "frame_id": "map", "waypoints": {}}
        )
        if not isinstance(doc, dict):
            doc = {"schema_version": 2, "frame_id": "map", "waypoints": {}}
        existing = (doc.get("waypoints") or {}).get(clean)
        if isinstance(existing, dict) and existing.get("pose") is not None:
            old_pose = list(existing["pose"])
            if not overwrite:
                raise TeachpointExistsError(clean, old_pose=old_pose, protected=(clean in PROTECTED_WAYPOINTS))
        docs.append((wp_file, doc))

    for wp_file, doc in docs:
        wps = doc.setdefault("waypoints", {})
        entry = wps.setdefault(clean, {"name": f"Trạm {clean}"})
        entry["pose"] = [px, py, pyaw]
        entry["amcl_cov"] = cov
        rendered = yaml.safe_dump(doc, sort_keys=False, allow_unicode=True)
        _atomic_write_text(wp_file, rendered)

    out: dict[str, Any] = {"name": clean, "pose": [px, py, pyaw], "amcl_cov": cov}
    if old_pose is not None:
        out["old_pose"] = old_pose
        out["overwritten"] = True
    return out
