#!/usr/bin/env python3
"""Auto-record Visual Place Recognition (VPR) database (`floor_x3_vpr_db.npz`) on Laptop.

Run this while driving/navigating Robot ADAM 1 lap (day + night, forward + reverse) around Floor X3.
Every `step_m` meters traveled or `step_deg` degrees rotated (only when AMCL is well-localized),
it fetches 1 JPEG snapshot from Pi 5 `:8090/snapshot.jpg`, extracts a 384-dim DINOv2 ViT-S/14 GeM
embedding on Laptop (0% Pi 5 overhead), and appends `(x, y, yaw, embedding, tag)` to the NPZ DB.

Usage:
  PYTHONPATH=/home/tinle/DATN/robot_service \\
  /home/tinle/DATN/robot_service/cdt14_dashboard/.venv/bin/python3 \\
  /home/tinle/DATN/robot_service/ROS2/scripts/record_vpr_db.py --tag day
"""

from __future__ import annotations

import argparse
import math
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from cdt14_dashboard.visual_localizer import DINOv2Embedder, VisualPlaceDB, fetch_pi_snapshot


def _wrap_angle(a: float) -> float:
    return (a + math.pi) % (2.0 * math.pi) - math.pi


def main() -> int:
    ap = argparse.ArgumentParser(description="Record DINOv2 Visual Place Recognition DB from live AMCL + Pi :8090")
    ap.add_argument(
        "--db",
        default="/home/tinle/DATN/robot_service/ROS2/maps/floor_x3_vpr_db.npz",
        help="Output NPZ database path (appends if already exists)",
    )
    ap.add_argument(
        "--camera-url",
        default=os.environ.get("CDT14_PI_CAMERA_URL", "http://100.76.109.87:8090"),
        help="Pi 5 MJPEG server base URL",
    )
    ap.add_argument(
        "--token",
        default=os.environ.get("CDT14_INTERNAL_TOKEN", ""),
        help="Optional X-CDT14-Token header",
    )
    ap.add_argument("--tag", default="day", choices=["day", "night", "mixed"], help="Lighting session tag")
    ap.add_argument("--step-m", type=float, default=1.0, help="Min translation (m) between recorded frames")
    ap.add_argument("--step-deg", type=float, default=45.0, help="Min rotation (deg) between recorded frames")
    ap.add_argument("--max-cov", type=float, default=0.10, help="Max AMCL variance (m^2) allowed to record")
    ap.add_argument(
        "--map-yaml",
        default="/home/tinle/DATN/robot_service/ROS2/maps/floor_x3_map.yaml",
        help="Map YAML used to reject off-map/corrupted AMCL poses",
    )
    args = ap.parse_args()

    # Load map free-space mask so off-map poses (e.g. x=15.8, y=16.8) can NEVER pollute VPR DB
    import numpy as np
    import yaml
    from PIL import Image

    map_meta = yaml.safe_load(Path(args.map_yaml).read_text(encoding="utf-8"))
    map_img = np.array(Image.open(Path(args.map_yaml).parent / map_meta["image"]))
    map_res = float(map_meta["resolution"])
    map_ox, map_oy = float(map_meta["origin"][0]), float(map_meta["origin"][1])
    map_h, map_w = map_img.shape

    def _pose_in_free_space(px: float, py: float) -> bool:
        c = int(round((px - map_ox) / map_res))
        r = map_h - 1 - int(round((py - map_oy) / map_res))
        return (0 <= c < map_w) and (0 <= r < map_h) and bool(map_img[r, c] > 200)

    token = args.token.strip()
    if not token:
        tok_file = Path("/home/tinle/DATN/robot_service/cdt14_dashboard/var/.internal_token")
        if tok_file.exists():
            token = tok_file.read_text(encoding="utf-8").strip()
    args.token = token

    import rclpy
    from geometry_msgs.msg import PoseWithCovarianceStamped
    from rclpy.node import Node

    db = VisualPlaceDB.load(args.db)
    print(f"[VPR] Loaded DB {args.db}: {len(db)} existing entries")
    embedder = DINOv2Embedder(device="auto")
    print("[VPR] Loading DINOv2 ViT-S/14...")
    embedder._ensure_loaded()
    print(f"[VPR] DINOv2 ready on {embedder._device}. Listening to /amcl_pose (Ctrl+C to save & exit)...")

    rclpy.init()
    node = Node("adam_vpr_recorder")
    last_recorded: list[float] | None = None
    added_count = 0

    def _on_amcl(msg: PoseWithCovarianceStamped) -> None:
        nonlocal last_recorded, added_count
        cov = msg.pose.covariance
        max_var = max(abs(float(cov[0])), abs(float(cov[7])))
        if max_var > args.max_cov:
            return
        p = msg.pose.pose.position
        q = msg.pose.pose.orientation
        x = float(p.x)
        y = float(p.y)
        if not _pose_in_free_space(x, y):
            return
        yaw = math.atan2(2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z))
        if last_recorded is not None:
            dist = math.hypot(x - last_recorded[0], y - last_recorded[1])
            dyaw_deg = math.degrees(abs(_wrap_angle(yaw - last_recorded[2])))
            if dist < args.step_m and dyaw_deg < args.step_deg:
                return
        img = fetch_pi_snapshot(args.camera_url, internal_token=args.token, timeout_s=2.0)
        if img is None:
            print("[VPR] WARN: snapshot failed from", args.camera_url)
            return
        t0 = time.monotonic()
        vec = embedder.embed(img)
        ms = (time.monotonic() - t0) * 1000.0
        db.add(x, y, yaw, vec, tag=args.tag)
        last_recorded = [x, y, yaw]
        added_count += 1
        print(
            f"[VPR] #{len(db)} (+{added_count}) saved pose=({x:.2f}, {y:.2f}, {math.degrees(yaw):.0f}°) "
            f"cov={max_var:.4f} tag={args.tag} ({ms:.0f}ms)"
        )
        if added_count % 5 == 0:
            db.save(args.db)

    node.create_subscription(PoseWithCovarianceStamped, "/amcl_pose", _on_amcl, 10)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        db.save(args.db)
        print(f"[VPR] Saved {len(db)} total entries (+{added_count} new) to {args.db}")
        node.destroy_node()
        rclpy.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
