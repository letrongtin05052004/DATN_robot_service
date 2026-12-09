"""ROS 2 Bridge for CDT14 Dashboard (P2 read-only mode + P3 live control mode).

In `read_only=True` (P2): creates ZERO publishers, ZERO service clients, ZERO action clients.
In `read_only=False` (P3): adds `/cmd_vel_smoothed` (through collision_monitor),
`navigate_to_pose`, `/adam/final_goal`, `/adam/estop`, `/adam/reset_estop`, `/adam/cancel_final`.
"""

from __future__ import annotations

import hashlib
import json
import math
import struct
import threading
import time
from typing import Any, Callable
import zlib

from .state import StateStore


def quat_to_yaw(qz: float, qw: float) -> float:
    return math.atan2(2.0 * qw * qz, 1.0 - 2.0 * qz * qz)


def compose_2d_tf(
    a: tuple[float, float, float],
    b: tuple[float, float, float],
) -> tuple[float, float, float]:
    """Compose two 2D transforms a ∘ b (e.g. map->odom ∘ odom->base_footprint)."""
    ax, ay, ayaw = float(a[0]), float(a[1]), float(a[2])
    bx, by, byaw = float(b[0]), float(b[1]), float(b[2])
    c, s = math.cos(ayaw), math.sin(ayaw)
    x = ax + bx * c - by * s
    y = ay + bx * s + by * c
    yaw = math.atan2(math.sin(ayaw + byaw), math.cos(ayaw + byaw))
    return (x, y, yaw)


ESP32_FAULT_NAMES: dict[int, str] = {
    0: "NONE",
    1: "WATCHDOG (mất nhịp lệnh)",
    2: "DEADLINE",
    3: "STALL1 (kẹt bánh / quá tải động cơ 1)",
    4: "STALL2 (kẹt bánh / quá tải động cơ 2)",
    5: "POLARITY (ngược chiều encoder)",
    6: "DIVERGENCE",
    7: "TIMING",
    8: "CONFIG",
    9: "TIMER",
    10: "BOTH_PULSES_LOST (mất xung 2 encoder)",
    11: "VEL_REVERSAL",
}


class HealAckWaiter:
    """Thread-safe cmd_id correlation + retry loop (3x @ 1.0s) for /adam/heal/cmd -> /adam/heal/ack."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pending: dict[str, tuple[threading.Event, dict[str, Any]]] = {}

    def on_ack(self, ack: dict[str, Any]) -> bool:
        cmd_id = str(ack.get("cmd_id", "")).strip()
        if not cmd_id:
            return False
        with self._lock:
            entry = self._pending.get(cmd_id)
            if entry is None:
                return False
            ev, box = entry
            box.update(ack)
            ev.set()
            return True

    def send_and_wait(
        self,
        cmd_id: str,
        send_fn: Callable[[], bool],
        *,
        retries: int = 3,
        retry_interval_s: float = 1.0,
    ) -> dict[str, Any]:
        ev = threading.Event()
        box: dict[str, Any] = {}
        with self._lock:
            self._pending[cmd_id] = (ev, box)
        try:
            for _ in range(max(1, int(retries))):
                if not send_fn():
                    return {"cmd_id": cmd_id, "ok": False, "code": "BRIDGE_UNAVAILABLE", "epoch": ""}
                if ev.wait(timeout=max(0.01, float(retry_interval_s))):
                    return dict(box)
            return {"cmd_id": cmd_id, "ok": False, "code": "TIMEOUT", "epoch": ""}
        finally:
            with self._lock:
                self._pending.pop(cmd_id, None)


def build_recovery_diagnostic(
    *,
    esp_state: str,
    esp_fault: int,
    collision_state: str,
    odom_stale: bool,
    costmap_cleared: bool,
    amcl_refreshed: bool,
) -> tuple[bool, str]:
    """Return (has_warning, human_readable_vi_message) summarizing robot health after full recovery."""
    warns: list[str] = []
    if odom_stale or esp_state == "LINK_DOWN":
        warns.append("Mất kết nối Pi 5 — kiểm tra Wi-Fi/Hotspot")
    if esp_state == "FAULT" or esp_fault != 0:
        fname = ESP32_FAULT_NAMES.get(int(esp_fault), f"FAULT#{esp_fault}")
        warns.append(f"ESP32 vẫn còn lỗi {fname} — kiểm tra bánh xe/dây động cơ")
    if str(collision_state).upper() == "STOP":
        warns.append("Đang quá sát tường/vật cản (< 28 cm) — chuyển MANUAL nhích ra 10 cm")
    if warns:
        return True, "Đã reset nhưng còn cản trở: " + " · ".join(warns)
    parts = ["ESP32 OK"]
    if costmap_cleared:
        parts.append("Xóa sạch Costmap")
    if amcl_refreshed:
        parts.append("Làm mới AMCL")
    return False, "Đã reset toàn bộ: " + " · ".join(parts) + " — sẵn sàng chạy!"


def evaluate_manual_obstacle_guard(
    r_cm: list[int],
    vx: float,
    *,
    lidar_x: float = 0.165,
    lidar_y: float = 0.020,
    stop_radius_m: float = 0.35,
    slow_radius_m: float = 0.60,
) -> tuple[float, str]:
    """B5: 360-deg base_footprint obstacle guard for MANUAL direct /cmd_vel.

    Projects all 180 LaserScan rays into base_footprint (accounting for LiDAR offset),
    then checks the half-plane of travel (bx >= 0 for vx > 0, bx <= 0 for vx < 0).
    Stops translation inside stop_radius_m (0.35m >= StopCircle 0.33m) and scales
    down speed inside slow_radius_m (0.60m).
    """
    if abs(vx) < 1e-6 or not r_cm:
        return (float(vx), "none")

    n = len(r_cm)
    bin_w = (2.0 * math.pi) / float(n)
    min_d = 99.0
    forward = vx > 0.0
    for idx, cm in enumerate(r_cm):
        if cm <= 0:
            continue
        r_m = float(cm) / 100.0
        ang = -math.pi + (idx + 0.5) * bin_w
        bx = lidar_x + r_m * math.cos(ang)
        by = lidar_y + r_m * math.sin(ang)
        if (forward and bx >= 0.0) or ((not forward) and bx <= 0.0):
            d = math.hypot(bx, by)
            if d < min_d:
                min_d = d

    if min_d < stop_radius_m:
        return (0.0, "stop")
    if min_d < slow_radius_m:
        span = max(0.05, slow_radius_m - stop_radius_m)
        scale = max(0.25, min(1.0, (min_d - stop_radius_m) / span))
        return (float(vx) * scale, "slowdown")
    return (float(vx), "none")


def downsample_laserscan_180(
    ranges: list[float],
    angle_min: float,
    angle_increment: float,
    range_min: float = 0.05,
    range_max: float = 8.0,
) -> tuple[list[int], float]:
    """Bin arbitrary LaserScan into 180 rays (2 deg, -pi..+pi) in integer cm + front_min_m (±30 deg)."""
    bins = [0] * 180
    front_min = range_max
    if not ranges or angle_increment == 0.0:
        return bins, front_min

    two_pi = 2.0 * math.pi
    bin_w = two_pi / 180.0
    for i, r in enumerate(ranges):
        if not math.isfinite(r) or r < range_min or r > range_max:
            continue
        ang = math.atan2(math.sin(angle_min + i * angle_increment), math.cos(angle_min + i * angle_increment))
        if abs(ang) <= math.radians(30.0) and r < front_min:
            front_min = r
        idx = int((ang + math.pi) / bin_w) % 180
        cm = int(round(min(8.0, r) * 100.0))
        if bins[idx] == 0 or cm < bins[idx]:
            bins[idx] = cm
    return bins, round(front_min, 3)


def occupancy_grid_to_png(width: int, height: int, data: list[int]) -> tuple[bytes, str]:
    """Convert ROS OccupancyGrid (-1 unknown, 0 free, 100 occupied) to 8-bit grayscale PNG (top-down)."""
    if width <= 0 or height <= 0 or len(data) < width * height:
        return b"", ""

    def chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    raw = bytearray()
    for row_img in range(height):
        # Flip Y so north (+Y in map) is top of PNG
        row_map = height - 1 - row_img
        base = row_map * width
        raw.append(0)
        for col in range(width):
            v = data[base + col]
            if v < 0:
                raw.append(225)  # unknown: light slate
            elif v >= 65:
                raw.append(42)   # occupied: dark wall
            elif v > 0:
                raw.append(190)  # inflated/partial
            else:
                raw.append(250)  # free: crisp light background
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        + chunk(b"IEND", b"")
    )
    return png, hashlib.sha256(png).hexdigest()[:16]


LINK_DOWN_FLAG = 0x80


def parse_adam_telemetry_json(raw: str, state: StateStore) -> bool:
    """Parse /adam/telemetry JSON (5 Hz) published by adam_spine_bridge.py.

    Returns True iff ESP32 link is UP (bit 0x80 LINK_DOWN_FLAG is clear).
    When LINK_DOWN_FLAG is set, does NOT mark esp32 fresh so Dashboard accurately
    reports ESP32 offline instead of fake 5 Hz.
    """
    try:
        d = json.loads(raw)
        if not isinstance(d, dict):
            return False
    except Exception:
        return False

    flags = int(d.get("flags", 0) or 0)
    link_down = bool(flags & LINK_DOWN_FLAG)

    esp_upd: dict[str, Any] = {}
    if "esp_fault" in d:
        esp_upd["esp_fault"] = int(d["esp_fault"])
    if link_down:
        esp_upd["esp_state"] = "LINK_DOWN"
        esp_upd["t_rate_hz"] = 0.0
    elif "esp_state" in d:
        esp_upd["esp_state"] = str(d["esp_state"])
    if "t_seq_drops" in d:
        esp_upd["t_seq_drops"] = int(d["t_seq_drops"])
    if "tx_dropped" in d:
        esp_upd["tx_dropped"] = int(d["tx_dropped"])
    if "imu_valid" in d:
        esp_upd["imu_valid"] = bool(d["imu_valid"])
    if esp_upd:
        state.update_section("health", esp_upd, subsection="esp32")

    if link_down:
        return False

    state.mark_rx("esp32")

    vel_upd: dict[str, Any] = {}
    if "vel_l" in d:
        vel_upd["v_l_mmps"] = int(round(float(d["vel_l"]) * 1000.0))
    if "vel_r" in d:
        vel_upd["v_r_mmps"] = int(round(float(d["vel_r"]) * 1000.0))
    if vel_upd:
        state.update_section("vel", vel_upd)

    if "v_bat_mv" in d and float(d["v_bat_mv"]) > 0 and state.is_stale("battery"):
        state.update_section("battery", {"v": round(float(d["v_bat_mv"]) / 1000.0, 2)})
    return True


def parse_collision_state(action_type: int) -> str:
    """Map nav2_msgs/CollisionMonitorState action_type (0=DO_NOTHING, 1=STOP, 2=SLOWDOWN, 3=APPROACH)."""
    if action_type == 1:
        return "stop"
    if action_type in (2, 3):
        return "slowdown"
    return "none"


def cancel_inflight_goal_future(send_fut: Any) -> None:
    """B1: Ensure an in-flight NavigateToPose send_goal_async future is canceled once accepted."""
    def _on_done(fut: Any) -> None:
        try:
            gh = fut.result()
            if gh is not None and getattr(gh, "accepted", False):
                gh.cancel_goal_async()
        except Exception:
            pass

    if getattr(send_fut, "done", lambda: False)():
        _on_done(send_fut)
    elif hasattr(send_fut, "add_done_callback"):
        send_fut.add_done_callback(_on_done)


class RosBridge:
    """ROS 2 bridge running on a daemon thread (supports P2 read_only=True and P3 live control)."""

    def __init__(
        self,
        state: StateStore,
        *,
        read_only: bool = False,
        node_name: str | None = None,
        recovery_only: bool = False,
        on_log: Callable[[str, str, str], None] | None = None,
        on_final_status: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.state = state
        self.read_only = read_only
        self.node_name = str(node_name).strip() if node_name else None
        self.recovery_only = bool(recovery_only)
        self._on_log = on_log
        self._on_final_status = on_final_status
        self._thread: threading.Thread | None = None
        self._stop_ev = threading.Event()
        self._lock = threading.Lock()
        self._ctrl_lock = threading.Lock()
        self._map_png: bytes = b""
        self._map_meta: dict[str, Any] = {
            "image": "/api/nav/map.png",
            "resolution": 0.025,
            "origin": [0.0, 0.0, 0.0],
            "width": 0,
            "height": 0,
            "sha256": "",
        }
        self._odom_times: list[float] = []
        self._telem_times: list[float] = []
        self._odom_vel: tuple[float, float] = (0.0, 0.0)
        self._last_odom_pose: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self._odom_epoch: int = 1
        self._last_odom_xy: tuple[float, float] | None = None
        self._last_telem_mono: float = 0.0
        self._bridge_was_seen: bool = False
        self._bridge_missing: bool = False
        self._amcl_cov: list[float] = [0.0, 0.0]
        self._amcl_seen: bool = False
        self._tf_map_odom: tuple[float, float, float] | None = None
        self._tf_odom_base: tuple[float, float, float] | None = None
        self._map_grid_raw: tuple[int, int, float, float, float, list[int]] | None = None
        self._map_matcher: Any = None
        self._map_matcher_sha: str = ""
        self._last_scan_raw: dict[str, Any] | None = None
        self._laser_offset: tuple[float, float, float] = (0.165, 0.020, 0.0)
        self._laser_offset_resolved: bool = False

        # Live ROS 2 handles (populated only inside _run when read_only=False)
        self._node: Any = None
        self._pub_cmd: Any = None
        self._pub_cmd_direct: Any = None
        self._pub_initialpose: Any = None
        self._pub_final: Any = None
        self._pub_heal_cmd: Any = None
        self._pub_sup_req: Any = None
        self._pub_lease_req: Any = None
        self._heal_waiter = HealAckWaiter()
        self._sup_ack_waiter = HealAckWaiter()
        self._on_lease_state_cb: Callable[[dict[str, Any]], None] | None = None
        self._lease_pending_lock = threading.Lock()
        self._lease_pending: dict[str, tuple[threading.Event, dict[str, Any]]] = {}
        self._estop_cli: Any = None
        self._reset_estop_cli: Any = None
        self._cancel_final_cli: Any = None
        self._lm_is_active_cli: Any = None
        self._cancel_all_goals_cli: Any = None
        self._nomotion_cli: Any = None
        self._global_loc_cli: Any = None
        self._clear_global_cli: Any = None
        self._clear_local_cli: Any = None
        self._nav_cli: Any = None
        self._active_goal_handle: Any = None
        self._pending_send_fut: Any = None

    def set_final_status_callback(self, cb: Callable[[dict[str, Any]], None] | None) -> None:
        self._on_final_status = cb

    def map_metadata(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._map_meta)

    def map_png_bytes(self) -> bytes:
        with self._lock:
            return self._map_png

    def get_odom_vel(self) -> tuple[float, float]:
        with self._lock:
            return self._odom_vel

    def get_map_pose(self) -> tuple[float, float, float, str, list[float]]:
        """Return (x, y, yaw, src, [cov_xx, cov_yy]) from StateStore + AMCL cov."""
        with self.state._lock:
            px = float(self.state.pose.get("x") or 0.0)
            py = float(self.state.pose.get("y") or 0.0)
            pyaw = float(self.state.pose.get("yaw") or 0.0)
            src = str(self.state.pose.get("src") or "unknown")
        with self._lock:
            cov = list(self._amcl_cov)
        return px, py, pyaw, src, cov

    def get_map_to_odom_tf(self) -> tuple[float, float, float] | None:
        """B1: Return latest map->odom 2D transform (x, y, yaw) or None."""
        with self._lock:
            return self._tf_map_odom

    def get_odom_epoch(self) -> int:
        """X2: Monotonic odom session counter; increments on bridge restart, telemetry >2s gap, or >0.2m odom jump."""
        with self._lock:
            return self._odom_epoch

    def get_odom_to_base_tf(self) -> tuple[float, float, float] | None:
        """B1: Return latest odom->base_footprint 2D transform (x, y, yaw) or None."""
        with self._lock:
            return self._tf_odom_base

    def is_node_ready(self) -> bool:
        """R2: Return True once rclpy Node is initialized and spinning."""
        return self._node is not None

    def is_amcl_localized(self, max_cov_var: float = 0.05) -> bool:
        """B1/R1: Return True iff AMCL is fresh and per-axis variance max(cov_xx, cov_yy) <= max_cov_var (0.05 m^2)."""
        with self._lock:
            seen = self._amcl_seen
            cov = list(self._amcl_cov)
        if not seen or self.state.is_stale("amcl"):
            return False
        return max(abs(float(cov[0])), abs(float(cov[1]))) <= max_cov_var

    def request_nomotion_update_sync(self) -> bool:
        """R1: Trigger AMCL /request_nomotion_update so AMCL converges in place while stationary."""
        if self.read_only or self._nomotion_cli is None:
            return False
        try:
            if not self._nomotion_cli.service_is_ready():
                return False
            from std_srvs.srv import Empty

            fut = self._nomotion_cli.call_async(Empty.Request())
            deadline = time.monotonic() + 0.5
            while not fut.done() and time.monotonic() < deadline:
                time.sleep(0.02)
            return fut.done()
        except Exception:
            return False

    def reinitialize_global_localization_sync(self) -> bool:
        """Scatter AMCL particles uniformly over free space via /reinitialize_global_localization."""
        if self.read_only or self._global_loc_cli is None:
            return False
        try:
            if not self._global_loc_cli.service_is_ready():
                return False
            from std_srvs.srv import Empty

            fut = self._global_loc_cli.call_async(Empty.Request())
            deadline = time.monotonic() + 1.0
            while not fut.done() and time.monotonic() < deadline:
                time.sleep(0.02)
            return fut.done()
        except Exception:
            return False

    def _get_or_build_map_matcher(self) -> Any:
        with self._lock:
            raw = self._map_grid_raw
            sha = str(self._map_meta.get("sha256", ""))
            if self._map_matcher is not None and self._map_matcher_sha == sha:
                return self._map_matcher
        if raw is None:
            return None
        from .global_localizer import MapMatcher

        w, h, res, ox, oy, data = raw
        matcher = MapMatcher(w, h, res, ox, oy, data)
        with self._lock:
            self._map_matcher = matcher
            self._map_matcher_sha = sha
        return matcher

    def spin_to_localize_sync(
        self,
        duration_s: float = 6.5,
        min_spin_s: float = 2.5,
        omega: float = 0.80,
        stop_check: Callable[[], bool] | None = None,
        force: bool = False,
    ) -> dict[str, Any]:
        """Spin in place (~220 deg) to fuse a full 360-deg LiDAR scan, run deterministic
        2D scan-to-map global matching, and snap AMCL onto the exact pose via /initialpose."""
        if self.read_only:
            return {"ok": False, "localized": False, "error": "read_only"}

        now_mono = time.monotonic()
        last_call = float(getattr(self, "_last_global_loc_mono", 0.0))
        if not force and last_call > 0.0 and (now_mono - last_call) < 10.0:
            wait_s = round(10.0 - (now_mono - last_call), 1)
            return {"ok": False, "localized": False, "error": f"rate_limited_wait_{wait_s}s"}
        self._last_global_loc_mono = now_mono

        matcher = self._get_or_build_map_matcher()
        if matcher is None:
            # Fallback to AMCL global localization if raw map is not loaded (e.g. unit test mocks)
            ok_glob = self.reinitialize_global_localization_sync()
            if not ok_glob:
                return {"ok": False, "localized": False, "error": "map_and_global_loc_unavailable"}
            time.sleep(0.25)
            self.request_nomotion_update_sync()
            t0 = time.monotonic()
            converged = False
            try:
                while (time.monotonic() - t0) < duration_s:
                    if stop_check is not None and stop_check():
                        break
                    self.publish_twist(0.0, float(omega))
                    time.sleep(0.10)
                    if (time.monotonic() - t0) >= min_spin_s and self.is_amcl_localized(max_cov_var=0.04):
                        converged = True
                        break
            finally:
                for _ in range(4):
                    self.publish_twist(0.0, 0.0)
                    time.sleep(0.04)
            time.sleep(0.20)
            self.request_nomotion_update_sync()
            time.sleep(0.20)
            localized = converged or self.is_amcl_localized(max_cov_var=0.05)
            p = self.state.pose
            with self._lock:
                cov = list(self._amcl_cov)
            return {
                "ok": True,
                "localized": bool(localized),
                "method": "amcl_fallback",
                "pose": [round(float(p.get("x", 0.0)), 3), round(float(p.get("y", 0.0)), 3), round(float(p.get("yaw", 0.0)), 3)],
                "cov": [round(float(cov[0]), 4), round(float(cov[1]), 4)],
                "elapsed_s": round(time.monotonic() - t0, 2),
            }

        from .global_localizer import (
            build_anisotropic_cov_36,
            evaluate_global_match_safety,
            fuse_scans_to_base_frame,
        )
        from .visual_localizer import DINOv2Embedder, VisualPlaceDB, fetch_pi_snapshot
        import os

        vpr_db_path = os.environ.get(
            "CDT14_VPR_DB", "/home/tinle/DATN/robot_service/ROS2/maps/floor_x3_vpr_db.npz"
        )
        cam_url = os.environ.get("CDT14_PI_CAMERA_URL", "").strip()
        cam_token = os.environ.get("CDT14_INTERNAL_TOKEN", "").strip()
        if not cam_token:
            tok_path = Path("/home/tinle/DATN/robot_service/cdt14_dashboard/var/.internal_token")
            if tok_path.exists():
                cam_token = tok_path.read_text(encoding="utf-8").strip()
        vpr_db = VisualPlaceDB.load(vpr_db_path) if vpr_db_path else VisualPlaceDB()
        use_vpr = len(vpr_db) > 0 and bool(cam_url)

        t0 = time.monotonic()
        samples: list[dict[str, Any]] = []
        vis_views: list[tuple[float, Any]] = []  # (odom_yaw_rad, PIL.Image)
        last_sample_mono = 0.0
        next_vis_rot = 0.0

        def _capture_sample() -> None:
            nonlocal last_sample_mono
            with self._lock:
                scan = dict(self._last_scan_raw) if self._last_scan_raw is not None else None
                odom_p = self._last_odom_pose
            if scan is None:
                return
            if scan.get("mono", 0.0) <= last_sample_mono and samples:
                return
            last_sample_mono = float(scan.get("mono", time.monotonic()))
            scan["odom"] = odom_p
            samples.append(scan)

        def _capture_vis_if_due(cum_rot_rad: float) -> None:
            nonlocal next_vis_rot
            if not use_vpr or len(vis_views) >= 4 or cum_rot_rad < next_vis_rot:
                return
            # Pause briefly while grabbing JPEG so frame is crisp and yaw is midpoint-aligned
            self.publish_twist(0.0, 0.0)
            time.sleep(0.08)
            with self._lock:
                yaw_before = float(self._last_odom_pose[2])
            img = fetch_pi_snapshot(cam_url, internal_token=cam_token, timeout_s=1.2)
            with self._lock:
                yaw_after = float(self._last_odom_pose[2])
            if img is not None:
                mid_yaw = math.atan2(
                    math.sin(yaw_before) + math.sin(yaw_after),
                    math.cos(yaw_before) + math.cos(yaw_after),
                )
                vis_views.append((mid_yaw, img))
                next_vis_rot = cum_rot_rad + math.radians(88.0)

        _capture_sample()
        _capture_vis_if_due(0.0)

        with self._lock:
            prev_yaw = self._last_odom_pose[2]
        cum_rot = 0.0
        target_rot = math.radians(355.0 if use_vpr else 220.0)
        spin_limit_s = max(float(duration_s), 9.5 if use_vpr else float(duration_s))

        try:
            while (time.monotonic() - t0) < spin_limit_s:
                if stop_check is not None and stop_check():
                    break
                self.publish_twist(0.0, float(omega))
                time.sleep(0.10)
                with self._lock:
                    cur_yaw = self._last_odom_pose[2]
                dyaw = (cur_yaw - prev_yaw + math.pi) % (2.0 * math.pi) - math.pi
                cum_rot += abs(dyaw)
                prev_yaw = cur_yaw
                if (time.monotonic() - last_sample_mono) >= 0.30 or len(samples) < 2:
                    _capture_sample()
                _capture_vis_if_due(cum_rot)
                elapsed = time.monotonic() - t0
                if elapsed >= min_spin_s and cum_rot >= target_rot:
                    break
        finally:
            for _ in range(4):
                self.publish_twist(0.0, 0.0)
                time.sleep(0.04)

        time.sleep(0.20)
        _capture_sample()

        with self._lock:
            final_odom = self._last_odom_pose
            laser_off = self._laser_offset

        pts_x, pts_y = fuse_scans_to_base_frame(samples, final_odom, laser_offset=laser_off)

        method = "scan_map_360"
        vis_candidates: list[dict[str, Any]] = []
        if use_vpr and vis_views:
            embedder = getattr(self, "_vpr_embedder", None)
            if embedder is None:
                embedder = DINOv2Embedder(device="auto")
                self._vpr_embedder = embedder
            final_yaw = float(final_odom[2])
            view_embs: list[tuple[float, Any]] = []
            for oyaw, img in vis_views:
                rel_dyaw = (oyaw - final_yaw + math.pi) % (2.0 * math.pi) - math.pi
                try:
                    view_embs.append((rel_dyaw, embedder.embed(img)))
                except Exception:
                    pass
            if view_embs:
                vis_candidates = vpr_db.query_top_k_multiview(view_embs, top_k=3)

        if vis_candidates:
            match = matcher.match_local(pts_x, pts_y, vis_candidates, radius_m=2.5, yaw_window_deg=35.0)
            method = "vpr_lidar_360"
        else:
            match = matcher.match(pts_x, pts_y)

        cur_p = self.state.pose
        cur_pose_tuple = (
            float(cur_p.get("x", 0.0)),
            float(cur_p.get("y", 0.0)),
            float(cur_p.get("yaw", 0.0)),
        )
        safe_ok, safe_reason = evaluate_global_match_safety(
            match,
            current_pose=cur_pose_tuple,
            amcl_localized=(False if method == "vpr_lidar_360" else self.is_amcl_localized(max_cov_var=0.05)),
            force=force,
            min_pts=36 if method == "vpr_lidar_360" else 72,
            min_margin=0.02 if method == "vpr_lidar_360" else 0.05,
            allow_longitudinal_corridor=(method == "vpr_lidar_360"),
        )
        if not safe_ok:
            self._log(
                "ROS2",
                "WARN",
                f"global_localize rejected ({method}): {safe_reason} "
                f"score={match.get('score')} margin={match.get('margin')} "
                f"pts={match.get('num_pts')} vis={len(vis_candidates)}",
            )
            return {
                "ok": False,
                "localized": False,
                "method": method,
                "error": safe_reason,
                "score": round(float(match.get("score", 0.0)), 3),
                "margin": round(float(match.get("margin", 0.0)), 3),
                "vis_candidates": len(vis_candidates),
                "num_pts": int(match.get("num_pts", 0)),
                "elapsed_s": round(time.monotonic() - t0, 2),
            }

        mx, my, myaw = float(match["x"]), float(match["y"]), float(match["yaw"])
        margin = float(match.get("margin", 0.0))
        cov_36 = build_anisotropic_cov_36(
            myaw,
            sigma_long_m=0.25 if margin >= 0.12 else 1.50,
            sigma_lat_m=0.15,
            sigma_yaw_deg=5.0,
        )
        self.publish_initial_pose(mx, my, myaw, cov_36=cov_36)
        for _ in range(4):
            time.sleep(0.15)
            self.request_nomotion_update_sync()
        time.sleep(0.15)

        # Active Verification: if longitudinal uncertainty is still high in a straight corridor,
        # slowly creep up to 2.5m (with collision guard) so AMCL locks onto the next doorway/corner.
        active_verify_m = 0.0
        if not self.is_amcl_localized(max_cov_var=0.25):
            with self._lock:
                start_ox, start_oy, _ = self._last_odom_pose
            v_t0 = time.monotonic()
            try:
                while (time.monotonic() - v_t0) < 14.0:
                    if stop_check is not None and stop_check():
                        break
                    if str((self.state.collision or {}).get("state", "OK")).upper() == "STOP":
                        break
                    if float((self.state.scan or {}).get("min_front_m", 9.9) or 9.9) < 0.55:
                        break
                    self.publish_twist(0.18, 0.0)
                    time.sleep(0.10)
                    with self._lock:
                        cx_o, cy_o, _ = self._last_odom_pose
                    active_verify_m = math.hypot(cx_o - start_ox, cy_o - start_oy)
                    if self.is_amcl_localized(max_cov_var=0.25) or active_verify_m >= 2.5:
                        break
            finally:
                for _ in range(4):
                    self.publish_twist(0.0, 0.0)
                    time.sleep(0.04)
            time.sleep(0.15)

        with self._lock:
            cov = list(self._amcl_cov)
        score = float(match.get("score", 0.0))
        localized_ok = bool(score >= 0.50 and self.is_amcl_localized(max_cov_var=0.25))
        return {
            "ok": True,
            "localized": localized_ok,
            "method": method,
            "pose": [round(mx, 3), round(my, 3), round(myaw, 3)],
            "score": round(score, 3),
            "margin": round(margin, 3),
            "vis_candidates": len(vis_candidates),
            "active_verify_m": round(active_verify_m, 2),
            "num_pts": int(match.get("num_pts", 0)),
            "samples": len(samples),
            "rot_deg": round(math.degrees(cum_rot), 1),
            "cov": [round(float(cov[0]), 4), round(float(cov[1]), 4)],
            "elapsed_s": round(time.monotonic() - t0, 2),
        }

    def has_any_nav2_nodes(self) -> bool:
        """B2: Return True if any core Nav2 node is still present in the ROS 2 graph."""
        node = self._node
        if node is None:
            return False
        nav2_names = {
            "bt_navigator",
            "controller_server",
            "planner_server",
            "collision_monitor",
            "amcl",
            "map_server",
        }
        try:
            names = {n for n, _ns in node.get_node_names_and_namespaces()}
            return bool(names & nav2_names)
        except Exception:
            return False

    def is_nav2_lifecycle_active(self) -> bool:
        """B4: True iff /lifecycle_manager_navigation/is_active returns True AND navigate_to_pose ready."""
        if self.read_only or self._lm_is_active_cli is None or self._nav_cli is None:
            return False
        try:
            if not self._nav_cli.server_is_ready():
                return False
            if not self._lm_is_active_cli.service_is_ready():
                return False
            from std_srvs.srv import Trigger

            fut = self._lm_is_active_cli.call_async(Trigger.Request())
            deadline = time.monotonic() + 0.5
            while not fut.done() and time.monotonic() < deadline:
                time.sleep(0.02)
            if not fut.done():
                return False
            res = fut.result()
            return bool(res and getattr(res, "success", False))
        except Exception:
            return False

    def cancel_all_nav2_goals_sync(self) -> bool:
        """B2: Cancel ALL active NavigateToPose goals (UUID 0) — safe across Gateway restarts."""
        self.cancel_nav2_goal()
        if self.read_only or self._cancel_all_goals_cli is None:
            return False
        try:
            if not self._cancel_all_goals_cli.service_is_ready():
                return False
            from action_msgs.srv import CancelGoal

            req = CancelGoal.Request()
            req.goal_info.goal_id.uuid = [0] * 16
            fut = self._cancel_all_goals_cli.call_async(req)
            deadline = time.monotonic() + 1.0
            while not fut.done() and time.monotonic() < deadline:
                time.sleep(0.02)
            if not fut.done():
                return False
            res = fut.result()
            # CancelGoal.Response.ERROR_NONE == 0, ERROR_UNKNOWN_GOAL_ID == 2 (no active goal)
            rc = getattr(res, "return_code", 0)
            return int(rc) in (0, 2)
        except Exception:
            return False

    def has_node(self, node_name: str) -> bool:
        """Return True if a ROS 2 node with `node_name` is currently discovered in the graph."""
        node = self._node
        if node is None:
            return False
        try:
            names = [n for n, _ns in node.get_node_names_and_namespaces()]
            return node_name in names
        except Exception:
            return False

    def has_cmd_vel_subscriber(self) -> bool:
        """Return True iff `collision_monitor` itself is subscribed to /cmd_vel_smoothed (B2)."""
        node = self._node
        if node is None or self.read_only:
            return False
        try:
            infos = node.get_subscriptions_info_by_topic("/cmd_vel_smoothed")
            return any(getattr(info, "node_name", "") == "collision_monitor" for info in infos)
        except Exception:
            return False

    def has_direct_cmd_vel_subscriber(self) -> bool:
        """Return True if `adam_spine_bridge` (or any non-self node) is subscribed to /cmd_vel."""
        node = self._node
        if node is None or self.read_only:
            return False
        try:
            infos = node.get_subscriptions_info_by_topic("/cmd_vel")
            return any(getattr(info, "node_name", "") == "adam_spine_bridge" for info in infos)
        except Exception:
            return False

    def publish_initial_pose(
        self,
        x: float,
        y: float,
        yaw: float,
        cov_36: list[float] | None = None,
    ) -> bool:
        """Publish PoseWithCovarianceStamped to /initialpose to restore AMCL localization."""
        if self.read_only or self._pub_initialpose is None or self._node is None:
            return False
        try:
            from geometry_msgs.msg import PoseWithCovarianceStamped

            msg = PoseWithCovarianceStamped()
            msg.header.frame_id = "map"
            msg.header.stamp = self._node.get_clock().now().to_msg()
            msg.pose.pose.position.x = float(x)
            msg.pose.pose.position.y = float(y)
            msg.pose.pose.orientation.z = math.sin(float(yaw) * 0.5)
            msg.pose.pose.orientation.w = math.cos(float(yaw) * 0.5)
            if cov_36 is not None and len(cov_36) == 36:
                msg.pose.covariance = [float(v) for v in cov_36]
            else:
                cov = [0.0] * 36
                cov[0] = 0.01
                cov[7] = 0.01
                cov[35] = 0.02
                msg.pose.covariance = cov
            self._pub_initialpose.publish(msg)
            return True
        except Exception as exc:
            self._log("ROS2", "WARN", f"publish_initial_pose failed: {exc}")
            return False

    def publish_twist(self, vx: float, wz: float) -> None:
        """Publish Twist via /cmd_vel_smoothed (when collision_monitor active) or /cmd_vel in MANUAL."""
        if self.read_only or self.recovery_only or (self._pub_cmd is None and self._pub_cmd_direct is None):
            return
        try:
            from geometry_msgs.msg import Twist

            out_vx = float(vx)
            out_wz = float(wz)
            use_smoothed = self._pub_cmd is not None and self.has_cmd_vel_subscriber()
            if not use_smoothed and self._pub_cmd_direct is not None:
                # B5: In MANUAL with Nav2/collision_monitor stopped: enforce scan age <= 0.3s
                # and 360-deg base_footprint obstacle stop (0.35m) + slowdown (0.60m)
                if abs(out_vx) > 1e-6:
                    scan_age = self.state.source_age_s("scan")
                    if scan_age is None or scan_age > 0.30:
                        out_vx = 0.0
                        self.state.update_section("collision", {"state": "stop"})
                    else:
                        r_cm = list(self.state.scan.get("r_cm") or [])
                        out_vx, col_state = evaluate_manual_obstacle_guard(r_cm, out_vx)
                        self.state.update_section("collision", {"state": col_state})
                pub = self._pub_cmd_direct
            else:
                pub = self._pub_cmd

            if pub is None:
                return
            msg = Twist()
            msg.linear.x = out_vx
            msg.angular.z = out_wz
            pub.publish(msg)
            self.state.update_section("vel", {"v_cmd": round(out_vx, 3), "w_cmd": round(out_wz, 3)})
        except Exception as exc:
            self._log("ROS2", "ERR", f"publish_twist failed: {exc}")

    def send_supervisor_request_sync(
        self,
        action: str,
        operator: str,
        *,
        timeout_s: float = 10.0,
    ) -> dict[str, Any]:
        """Delegate recovery request to `/adam/supervisor/request` when ADAM_SUPERVISOR_ACT=true."""
        import uuid as _uuid

        req_id = f"sup-{_uuid.uuid4().hex[:8]}"
        if self.read_only or self._pub_sup_req is None or self._node is None:
            return {"ok": False, "warn": True, "msg": "Supervisor chưa sẵn sàng (/adam/supervisor/request unavailable)"}
        from std_msgs.msg import String

        payload = json.dumps({"req_id": req_id, "action": action, "operator": operator}, separators=(",", ":"))

        def _send() -> bool:
            pub = self._pub_sup_req
            if pub is None:
                return False
            msg = String()
            msg.data = payload
            pub.publish(msg)
            return True

        res = self._sup_ack_waiter.send_and_wait(req_id, _send, retries=1, retry_interval_s=timeout_s)
        if not res.get("ok"):
            return {"ok": False, "warn": True, "msg": f"Supervisor không phản hồi ({res.get('code', 'TIMEOUT')})"}
        return res

    def send_lease_request_sync(self, req: dict[str, Any], *, timeout_s: float = 1.0) -> dict[str, Any] | None:
        """Publish `/adam/goal_lease/req` and await correlated `/adam/goal_lease/state`."""
        if self.read_only or self._pub_lease_req is None or self._node is None:
            return None
        from std_msgs.msg import String

        req_id = str(req.get("req_id", ""))
        ev = threading.Event()
        box: dict[str, Any] = {}
        with self._lease_pending_lock:
            self._lease_pending[req_id] = (ev, box)
        try:
            msg = String()
            msg.data = json.dumps(req, separators=(",", ":"))
            self._pub_lease_req.publish(msg)
            if ev.wait(timeout=timeout_s):
                return dict(box)
            return None
        finally:
            with self._lease_pending_lock:
                self._lease_pending.pop(req_id, None)

    def send_heal_ack_sync(
        self,
        cmd_id: str,
        key: str,
        operator: str,
        *,
        retries: int = 3,
        retry_interval_s: float = 1.0,
    ) -> dict[str, Any]:
        """Publish ACK_AND_RESUME to /adam/heal/cmd and wait for matching /adam/heal/ack."""
        if self.read_only or self._pub_heal_cmd is None or self._node is None:
            return {"cmd_id": cmd_id, "ok": False, "code": "BRIDGE_UNAVAILABLE", "epoch": ""}
        from std_msgs.msg import String

        payload = json.dumps(
            {"cmd": "ACK_AND_RESUME", "cmd_id": cmd_id, "key": key, "operator": operator},
            separators=(",", ":"),
        )

        def _send() -> bool:
            pub = self._pub_heal_cmd
            if pub is None:
                return False
            msg = String()
            msg.data = payload
            pub.publish(msg)
            return True

        return self._heal_waiter.send_and_wait(
            cmd_id,
            _send,
            retries=retries,
            retry_interval_s=retry_interval_s,
        )

    def publish_final_goal(self, tx: float, ty: float, tyaw: float) -> None:
        """Publish PoseStamped to /adam/final_goal (used ONLY by HybridGotoCoordinator)."""
        if self.read_only or self.recovery_only or self._pub_final is None or self._node is None:
            return
        from geometry_msgs.msg import PoseStamped

        msg = PoseStamped()
        msg.header.frame_id = "map"
        msg.header.stamp = self._node.get_clock().now().to_msg()
        msg.pose.position.x = float(tx)
        msg.pose.position.y = float(ty)
        msg.pose.orientation.z = math.sin(float(tyaw) * 0.5)
        msg.pose.orientation.w = math.cos(float(tyaw) * 0.5)
        self._pub_final.publish(msg)

    def _call_trigger_sync(
        self,
        client: Any,
        name: str,
        timeout_s: float,
        *,
        fast_ready_only: bool = False,
    ) -> tuple[bool, str]:
        if self.read_only or client is None:
            return False, f"{name} unavailable"
        try:
            from std_srvs.srv import Trigger

            if fast_ready_only:
                if not client.service_is_ready():
                    return False, f"service {name} not ready"
            elif not client.wait_for_service(timeout_sec=min(0.4, timeout_s)):
                return False, f"service {name} not ready"
            fut = client.call_async(Trigger.Request())
            deadline = time.monotonic() + timeout_s
            while not fut.done() and time.monotonic() < deadline:
                time.sleep(0.01)
            if not fut.done():
                return False, f"service {name} timeout"
            resp = fut.result()
            return bool(resp.success), str(getattr(resp, "message", ""))
        except Exception as exc:
            return False, f"{name} error: {exc}"

    def call_estop_sync(self) -> bool:
        if self.recovery_only:
            return False
        # S2: fast_ready_only avoids burning 0.4s in wait_for_service inside 0.5s retry budget
        ok, _ = self._call_trigger_sync(self._estop_cli, "/adam/estop", timeout_s=0.45, fast_ready_only=True)
        return ok

    def call_reset_estop_sync(self) -> tuple[bool, str]:
        if self.recovery_only:
            return False, "recovery_only mode"
        return self._call_trigger_sync(self._reset_estop_cli, "/adam/reset_estop", timeout_s=2.0)

    def call_cancel_final_sync(self) -> bool:
        ok, _ = self._call_trigger_sync(self._cancel_final_cli, "/adam/cancel_final", timeout_s=1.5)
        return ok

    def cancel_final_sync(self) -> bool:
        return self.call_cancel_final_sync()

    def clear_costmaps_sync(self) -> tuple[bool, str]:
        if self.read_only:
            return False, "read-only mode"
        try:
            from nav2_msgs.srv import ClearEntireCostmap

            msgs: list[str] = []
            for label, cli in (("global", self._clear_global_cli), ("local", self._clear_local_cli)):
                if cli is not None and cli.wait_for_service(timeout_sec=0.5):
                    fut = cli.call_async(ClearEntireCostmap.Request())
                    deadline = time.monotonic() + 2.0
                    while not fut.done() and time.monotonic() < deadline:
                        time.sleep(0.02)
                    msgs.append(f"{label}:ok" if fut.done() else f"{label}:timeout")
                else:
                    msgs.append(f"{label}:unavailable")
            return any(":ok" in m for m in msgs), ", ".join(msgs)
        except Exception as exc:
            return False, str(exc)

    def full_recovery_sync(self) -> dict[str, Any]:
        """One-button recovery after E-STOP reset: cancel lingering FINAL, clear both costmaps,
        refresh AMCL in place, and report any remaining physical blocker in Vietnamese."""
        if self.read_only:
            return {"warn": False, "msg": "Đã reset E-STOP"}
        self.call_cancel_final_sync()
        cm_ok, cm_msg = self.clear_costmaps_sync()
        amcl_ok = False
        for _ in range(3):
            if self.request_nomotion_update_sync():
                amcl_ok = True
            time.sleep(0.12)
        time.sleep(0.15)
        esp = dict((self.state.health or {}).get("esp32", {}) or {})
        col = dict(self.state.collision or {})
        warn, msg = build_recovery_diagnostic(
            esp_state=str(esp.get("esp_state", "IDLE")),
            esp_fault=int(esp.get("esp_fault", 0) or 0),
            collision_state=str(col.get("state", "OK")),
            odom_stale=self.state.is_stale("odom"),
            costmap_cleared=cm_ok,
            amcl_refreshed=amcl_ok,
        )
        self._log("ROS2", "WARN" if warn else "INFO", f"Full recovery: {msg} (costmap={cm_msg})")
        return {"warn": warn, "msg": msg, "costmap": cm_msg, "amcl_refreshed": amcl_ok}

    def wait_for_nav2_server(self, timeout_s: float) -> bool:
        if self.read_only or self._nav_cli is None:
            return False
        try:
            return bool(self._nav_cli.wait_for_server(timeout_sec=timeout_s))
        except Exception:
            return False

    def send_nav2_goal(
        self,
        tx: float,
        ty: float,
        tyaw: float,
        cancel_ev: threading.Event,
        on_feedback: Callable[[float, int], None] | None = None,
    ) -> str:
        if self.recovery_only:
            return "RECOVERY_ONLY_FORBIDDEN"
        if self.read_only or self._nav_cli is None or self._node is None:
            return "UNAVAILABLE"
        try:
            # Wipe any stale ghost obstacles from previous trips before planning new path
            self.clear_costmaps_sync()
            from action_msgs.msg import GoalStatus
            from nav2_msgs.action import NavigateToPose

            goal = NavigateToPose.Goal()
            goal.pose.header.frame_id = "map"
            goal.pose.header.stamp = self._node.get_clock().now().to_msg()
            goal.pose.pose.position.x = float(tx)
            goal.pose.pose.position.y = float(ty)
            goal.pose.pose.orientation.z = math.sin(float(tyaw) * 0.5)
            goal.pose.pose.orientation.w = math.cos(float(tyaw) * 0.5)

            def _fb_cb(fb_msg: Any) -> None:
                if on_feedback is not None:
                    fb = fb_msg.feedback
                    on_feedback(float(getattr(fb, "distance_remaining", 0.0)), int(getattr(fb, "number_of_recoveries", 0)))

            send_fut = self._nav_cli.send_goal_async(goal, feedback_callback=_fb_cb)
            with self._ctrl_lock:
                self._pending_send_fut = send_fut
            while not send_fut.done() and not cancel_ev.is_set():
                time.sleep(0.05)
            with self._ctrl_lock:
                if self._pending_send_fut is send_fut:
                    self._pending_send_fut = None
            if cancel_ev.is_set():
                # B1: If goal is still in flight, cancel it the instant Nav2 accepts it
                cancel_inflight_goal_future(send_fut)
                return "CANCELED"
            gh = send_fut.result()
            if not gh or not gh.accepted:
                return "REJECTED"
            with self._ctrl_lock:
                self._active_goal_handle = gh
            if cancel_ev.is_set():
                try:
                    gh.cancel_goal_async()
                except Exception:
                    pass
                with self._ctrl_lock:
                    if self._active_goal_handle is gh:
                        self._active_goal_handle = None
                return "CANCELED"
            res_fut = gh.get_result_async()
            while not res_fut.done() and not cancel_ev.is_set():
                time.sleep(0.05)
            with self._ctrl_lock:
                if self._active_goal_handle is gh:
                    self._active_goal_handle = None
            if cancel_ev.is_set():
                try:
                    gh.cancel_goal_async()
                except Exception:
                    pass
                return "CANCELED"
            res = res_fut.result()
            if res is None:
                return "ABORTED"
            if res.status == GoalStatus.STATUS_SUCCEEDED:
                return "SUCCEEDED"
            if res.status == GoalStatus.STATUS_CANCELED:
                return "CANCELED"
            return "ABORTED"
        except Exception as exc:
            self._log("ROS2", "ERR", f"send_nav2_goal error: {exc}")
            return "ABORTED"

    def cancel_nav2_goal(self) -> None:
        with self._ctrl_lock:
            gh = self._active_goal_handle
            pending_fut = self._pending_send_fut
        if gh is not None:
            try:
                gh.cancel_goal_async()
            except Exception:
                pass
        if pending_fut is not None:
            cancel_inflight_goal_future(pending_fut)

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_ev.clear()
        tname = "cdt14-ros2-ro" if self.read_only else "cdt14-ros2-live"
        self._thread = threading.Thread(target=self._run, name=tname, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_ev.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)

    def _log(self, src: str, lv: str, msg: str) -> None:
        if self._on_log is not None:
            self._on_log(src, lv, msg)

    def _run(self) -> None:
        try:
            import rclpy
            from rclpy.executors import SingleThreadedExecutor
            from rclpy.node import Node
            from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
            from geometry_msgs.msg import PoseStamped, PoseWithCovarianceStamped, Twist
            from nav_msgs.msg import OccupancyGrid, Odometry, Path as NavPath
            from rcl_interfaces.msg import Log as RosLog
            from sensor_msgs.msg import LaserScan
            from std_msgs.msg import String
            import tf2_ros
        except Exception as exc:
            self._log("ROS2", "ERR", f"rclpy unavailable: {exc}")
            return

        owns_init = not rclpy.ok()
        if owns_init:
            rclpy.init()

        bridge = self

        class _DashboardNode(Node):
            def __init__(self) -> None:
                default_name = "cdt14_dashboard_ro" if bridge.read_only else "cdt14_dashboard_gw"
                node_name = bridge.node_name or default_name
                super().__init__(node_name, enable_rosout=False, start_parameter_services=False)
                sensor_qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
                map_qos = QoSProfile(
                    depth=1,
                    reliability=ReliabilityPolicy.RELIABLE,
                    durability=DurabilityPolicy.TRANSIENT_LOCAL,
                )
                self.create_subscription(OccupancyGrid, "/map", self._on_map, map_qos)
                self.create_subscription(Odometry, "/odom", self._on_odom, 20)
                self.create_subscription(Twist, "/cmd_vel", self._on_cmd_vel, 20)
                self.create_subscription(PoseWithCovarianceStamped, "/amcl_pose", self._on_amcl, 10)
                self.create_subscription(LaserScan, "/scan_filtered", self._on_scan, sensor_qos)
                self.create_subscription(String, "/adam/telemetry", self._on_telemetry, 10)
                self.create_subscription(String, "/adam/final_status", self._on_final_status, 10)
                self.create_subscription(String, "/adam/heal/status", self._on_heal_status, 10)
                self.create_subscription(String, "/adam/heal/ack", self._on_heal_ack, 10)
                self.create_subscription(String, "/adam/supervisor/ack", self._on_sup_ack, 10)
                self.create_subscription(String, "/adam/goal_lease/state", self._on_lease_state, 10)
                self.create_subscription(NavPath, "/plan", self._on_plan, 5)
                self.create_subscription(RosLog, "/rosout", self._on_rosout, 20)

                try:
                    from nav2_msgs.msg import CollisionMonitorState
                    self.create_subscription(CollisionMonitorState, "/collision_monitor_state", self._on_cm, 10)
                except Exception:
                    pass

                if not bridge.read_only:
                    from rclpy.action import ActionClient
                    from std_srvs.srv import Trigger

                    if not bridge.recovery_only:
                        bridge._pub_cmd = self.create_publisher(Twist, "/cmd_vel_smoothed", 10)
                        bridge._pub_cmd_direct = self.create_publisher(Twist, "/cmd_vel", 10)
                        bridge._pub_final = self.create_publisher(PoseStamped, "/adam/final_goal", 10)
                        bridge._estop_cli = self.create_client(Trigger, "/adam/estop")
                        bridge._reset_estop_cli = self.create_client(Trigger, "/adam/reset_estop")
                    bridge._pub_initialpose = self.create_publisher(PoseWithCovarianceStamped, "/initialpose", 10)
                    bridge._pub_heal_cmd = self.create_publisher(String, "/adam/heal/cmd", 10)
                    bridge._pub_sup_req = self.create_publisher(String, "/adam/supervisor/request", 10)
                    bridge._pub_lease_req = self.create_publisher(String, "/adam/goal_lease/req", 10)
                    bridge._cancel_final_cli = self.create_client(Trigger, "/adam/cancel_final")
                    bridge._lm_is_active_cli = self.create_client(Trigger, "/lifecycle_manager_navigation/is_active")
                    try:
                        from std_srvs.srv import Empty

                        bridge._nomotion_cli = self.create_client(Empty, "/request_nomotion_update")
                        if not bridge.recovery_only:
                            bridge._global_loc_cli = self.create_client(Empty, "/reinitialize_global_localization")
                    except Exception:
                        pass
                    try:
                        from action_msgs.srv import CancelGoal

                        bridge._cancel_all_goals_cli = self.create_client(
                            CancelGoal, "/navigate_to_pose/_action/cancel_goal"
                        )
                    except Exception:
                        pass
                    try:
                        from nav2_msgs.action import NavigateToPose
                        from nav2_msgs.srv import ClearEntireCostmap

                        bridge._nav_cli = ActionClient(self, NavigateToPose, "navigate_to_pose")
                        bridge._clear_global_cli = self.create_client(
                            ClearEntireCostmap, "/global_costmap/clear_entirely_global_costmap"
                        )
                        bridge._clear_local_cli = self.create_client(
                            ClearEntireCostmap, "/local_costmap/clear_entirely_local_costmap"
                        )
                    except Exception as exc:
                        bridge._log("ROS2", "WARN", f"nav2_msgs action/srv unavailable: {exc}")

                self.tf_buffer = tf2_ros.Buffer()
                self.tf_listener = tf2_ros.TransformListener(self.tf_buffer, self, spin_thread=False)
                self.create_timer(0.1, self._poll_tf)

            def _on_map(self, msg: OccupancyGrid) -> None:
                w, h = int(msg.info.width), int(msg.info.height)
                raw_data = list(msg.data)
                png, sha = occupancy_grid_to_png(w, h, raw_data)
                if not png:
                    return
                yaw = quat_to_yaw(msg.info.origin.orientation.z, msg.info.origin.orientation.w)
                with bridge._lock:
                    bridge._map_png = png
                    bridge._map_grid_raw = (
                        w,
                        h,
                        float(msg.info.resolution),
                        float(msg.info.origin.position.x),
                        float(msg.info.origin.position.y),
                        raw_data,
                    )
                    if bridge._map_matcher_sha != sha:
                        bridge._map_matcher = None
                    bridge._map_meta = {
                        "image": "/api/nav/map.png",
                        "resolution": float(msg.info.resolution),
                        "origin": [float(msg.info.origin.position.x), float(msg.info.origin.position.y), yaw],
                        "width": w,
                        "height": h,
                        "sha256": sha,
                    }
                bridge._log("ROS2", "INFO", f"/map received ({w}x{h}, res={msg.info.resolution:.3f} m)")

            def _on_cmd_vel(self, msg: Twist) -> None:
                bridge.state.update_section(
                    "vel",
                    {
                        "v_cmd": round(float(msg.linear.x), 3),
                        "w_cmd": round(float(msg.angular.z), 3),
                    },
                )

            def _on_odom(self, msg: Odometry) -> None:
                now = time.monotonic()
                vx = float(msg.twist.twist.linear.x)
                wz = float(msg.twist.twist.angular.z)
                ox = float(msg.pose.pose.position.x)
                oy = float(msg.pose.pose.position.y)
                oyaw = quat_to_yaw(msg.pose.pose.orientation.z, msg.pose.pose.orientation.w)
                with bridge._lock:
                    if bridge._last_odom_xy is not None:
                        if math.hypot(ox - bridge._last_odom_xy[0], oy - bridge._last_odom_xy[1]) > 0.20:
                            bridge._odom_epoch += 1
                    bridge._last_odom_xy = (ox, oy)
                    bridge._last_odom_pose = (ox, oy, oyaw)
                    bridge._odom_vel = (vx, wz)
                bridge.state.mark_rx("odom")
                bridge.state.update_section("vel", {"v_meas": vx, "w_meas": wz})
                bridge._odom_times.append(now)
                cutoff = now - 1.0
                while bridge._odom_times and bridge._odom_times[0] < cutoff:
                    bridge._odom_times.pop(0)
                bridge.state.update_section("health", {"odom_hz": round(float(len(bridge._odom_times)), 1)}, subsection="esp32")

            def _on_amcl(self, msg: PoseWithCovarianceStamped) -> None:
                # Single pose authority = TF; AMCL only updates covariance (no pose flip-flop)
                bridge.state.mark_rx("amcl")
                cov = msg.pose.covariance
                if len(cov) >= 8:
                    with bridge._lock:
                        bridge._amcl_cov = [float(cov[0]), float(cov[7])]
                        bridge._amcl_seen = True
                    cov_xy = math.sqrt(max(0.0, float(cov[0]) + float(cov[7])))
                    bridge.state.update_section("pose", {"cov_xy": round(cov_xy, 4)})

            def _on_scan(self, msg: LaserScan) -> None:
                bridge.state.mark_rx("scan")
                ranges_list = list(msg.ranges)
                amin = float(msg.angle_min)
                ainc = float(msg.angle_increment)
                rmin = float(msg.range_min or 0.05)
                rmax = float(msg.range_max or 8.0)
                frame_id = str(msg.header.frame_id or "laser_frame")
                with bridge._lock:
                    bridge._last_scan_raw = {
                        "ranges": ranges_list,
                        "angle_min": amin,
                        "angle_increment": ainc,
                        "range_min": rmin,
                        "range_max": rmax,
                        "frame_id": frame_id,
                        "mono": time.monotonic(),
                    }
                    need_tf = not bridge._laser_offset_resolved
                if need_tf and frame_id:
                    try:
                        tf_l = self.tf_buffer.lookup_transform("base_footprint", frame_id, rclpy.time.Time())
                        lx = float(tf_l.transform.translation.x)
                        ly = float(tf_l.transform.translation.y)
                        lyaw = quat_to_yaw(tf_l.transform.rotation.z, tf_l.transform.rotation.w)
                        with bridge._lock:
                            bridge._laser_offset = (lx, ly, lyaw)
                            bridge._laser_offset_resolved = True
                    except Exception:
                        pass
                bins, fmin = downsample_laserscan_180(ranges_list, amin, ainc, rmin, rmax)
                bridge.state.update_section("scan", {"r_cm": bins, "front_min_m": fmin})

            def _on_telemetry(self, msg: String) -> None:
                if parse_adam_telemetry_json(msg.data, bridge.state):
                    now = time.monotonic()
                    with bridge._lock:
                        if bridge._last_telem_mono > 0.0 and (now - bridge._last_telem_mono) > 2.0:
                            bridge._odom_epoch += 1
                        bridge._last_telem_mono = now
                    bridge._telem_times.append(now)
                    cutoff = now - 1.0
                    while bridge._telem_times and bridge._telem_times[0] < cutoff:
                        bridge._telem_times.pop(0)
                    bridge.state.update_section("health", {"t_rate_hz": round(float(len(bridge._telem_times)), 1)}, subsection="esp32")

            def _on_final_status(self, msg: String) -> None:
                bridge._log("ROS2", "INFO", f"/adam/final_status: {msg.data[:140]}")
                if bridge._on_final_status is not None:
                    try:
                        parsed = json.loads(msg.data)
                        if isinstance(parsed, dict):
                            bridge._on_final_status(parsed)
                    except Exception:
                        pass

            def _on_heal_status(self, msg: String) -> None:
                try:
                    parsed = json.loads(msg.data)
                    if isinstance(parsed, dict):
                        bridge.state.update_heal_snapshot(parsed, retained=False)
                except Exception:
                    pass

            def _on_heal_ack(self, msg: String) -> None:
                try:
                    parsed = json.loads(msg.data)
                    if isinstance(parsed, dict):
                        bridge._heal_waiter.on_ack(parsed)
                except Exception:
                    pass

            def _on_sup_ack(self, msg: String) -> None:
                try:
                    parsed = json.loads(msg.data)
                    if isinstance(parsed, dict):
                        bridge._sup_ack_waiter.on_ack(parsed)
                except Exception:
                    pass

            def _on_lease_state(self, msg: String) -> None:
                try:
                    parsed = json.loads(msg.data)
                    if not isinstance(parsed, dict):
                        return
                except Exception:
                    return
                req_id = str(parsed.get("req_id", "")).strip()
                if req_id:
                    with bridge._lease_pending_lock:
                        entry = bridge._lease_pending.get(req_id)
                        if entry is not None:
                            ev, box = entry
                            box.update(parsed)
                            ev.set()
                if bridge._on_lease_state_cb is not None:
                    try:
                        bridge._on_lease_state_cb(parsed)
                    except Exception:
                        pass

            def _on_plan(self, msg: NavPath) -> None:
                poses = msg.poses
                if not poses:
                    return
                step = max(1, len(poses) // 120)
                sampled = list(poses[::step][:120])
                if sampled[-1] is not poses[-1]:
                    sampled.append(poses[-1])
                pts = [[round(float(p.pose.position.x), 2), round(float(p.pose.position.y), 2)] for p in sampled]
                bridge.state.update_section("nav", {"path": pts})

            def _on_cm(self, msg: Any) -> None:
                bridge.state.update_section("collision", {"state": parse_collision_state(int(getattr(msg, "action_type", 0)))})

            def _poll_tf(self) -> None:
                try:
                    tf = self.tf_buffer.lookup_transform("map", "base_footprint", rclpy.time.Time())
                    stamp_ns = int(tf.header.stamp.sec) * 1_000_000_000 + int(tf.header.stamp.nanosec)
                    now_ns = self.get_clock().now().nanoseconds
                    age_s = max(0.0, (now_ns - stamp_ns) / 1e9) if stamp_ns > 0 else 0.0
                    bridge.state.mark_rx_at("tf", time.monotonic() - age_s)
                    t = tf.transform.translation
                    r = tf.transform.rotation
                    bridge.state.update_section("pose", {
                        "x": float(t.x),
                        "y": float(t.y),
                        "yaw": quat_to_yaw(float(r.z), float(r.w)),
                        "src": "tf",
                    })
                except Exception:
                    pass
                try:
                    tf_mo = self.tf_buffer.lookup_transform("map", "odom", rclpy.time.Time())
                    with bridge._lock:
                        bridge._tf_map_odom = (
                            float(tf_mo.transform.translation.x),
                            float(tf_mo.transform.translation.y),
                            quat_to_yaw(float(tf_mo.transform.rotation.z), float(tf_mo.transform.rotation.w)),
                        )
                except Exception:
                    pass
                try:
                    tf_ob = self.tf_buffer.lookup_transform("odom", "base_footprint", rclpy.time.Time())
                    with bridge._lock:
                        bridge._tf_odom_base = (
                            float(tf_ob.transform.translation.x),
                            float(tf_ob.transform.translation.y),
                            quat_to_yaw(float(tf_ob.transform.rotation.z), float(tf_ob.transform.rotation.w)),
                        )
                except Exception:
                    pass
                # X2: Increment odom_epoch if adam_spine_bridge disappears and reappears
                try:
                    names = {n for n, _ns in self.get_node_names_and_namespaces()}
                    present = "adam_spine_bridge" in names
                    with bridge._lock:
                        if present:
                            if bridge._bridge_was_seen and bridge._bridge_missing:
                                bridge._odom_epoch += 1
                            bridge._bridge_was_seen = True
                            bridge._bridge_missing = False
                        elif bridge._bridge_was_seen:
                            bridge._bridge_missing = True
                except Exception:
                    pass

            def _on_rosout(self, msg: RosLog) -> None:
                if msg.level < 30:  # Forward WARN (30) and ERR (40+) to keep console clean
                    return
                lv = "ERR" if msg.level >= 40 else "WARN"
                bridge._log("ROS2", lv, f"[{msg.name}] {msg.msg[:200]}")

        node = _DashboardNode()
        self._node = node
        executor = SingleThreadedExecutor()
        executor.add_node(node)
        mode_desc = "read-only (0 publishers)" if self.read_only else "live control (/cmd_vel_smoothed + Nav2 + /adam/*)"
        self._log("ROS2", "INFO", f"{node.get_name()} started: {mode_desc}")
        try:
            while not self._stop_ev.is_set() and rclpy.ok():
                executor.spin_once(timeout_sec=0.05)
        finally:
            self._node = None
            self._pub_cmd = None
            self._pub_final = None
            executor.remove_node(node)
            node.destroy_node()
            if owns_init and rclpy.ok():
                rclpy.shutdown()


class RosReadOnlyBridge(RosBridge):
    """Backward-compatible P2 Read-Only alias (guarantees read_only=True)."""

    def __init__(
        self,
        state: StateStore,
        on_log: Callable[[str, str, str], None] | None = None,
    ) -> None:
        super().__init__(state, read_only=True, on_log=on_log)
