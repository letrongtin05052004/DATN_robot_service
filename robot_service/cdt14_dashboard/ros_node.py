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


def parse_adam_telemetry_json(raw: str, state: StateStore) -> bool:
    """Parse /adam/telemetry JSON (5 Hz) published by adam_spine_bridge.py."""
    try:
        d = json.loads(raw)
        if not isinstance(d, dict):
            return False
    except Exception:
        return False
    state.mark_rx("esp32")
    esp_upd: dict[str, Any] = {}
    if "esp_fault" in d:
        esp_upd["esp_fault"] = int(d["esp_fault"])
    if "esp_state" in d:
        esp_upd["esp_state"] = str(d["esp_state"])
    if "t_seq_drops" in d:
        esp_upd["t_seq_drops"] = int(d["t_seq_drops"])
    if "tx_dropped" in d:
        esp_upd["tx_dropped"] = int(d["tx_dropped"])
    if "imu_valid" in d:
        esp_upd["imu_valid"] = bool(d["imu_valid"])
    if esp_upd:
        state.update_section("health", esp_upd, subsection="esp32")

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
        on_log: Callable[[str, str, str], None] | None = None,
        on_final_status: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.state = state
        self.read_only = read_only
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
        self._amcl_cov: list[float] = [0.0, 0.0]

        # Live ROS 2 handles (populated only inside _run when read_only=False)
        self._node: Any = None
        self._pub_cmd: Any = None
        self._pub_cmd_direct: Any = None
        self._pub_initialpose: Any = None
        self._pub_final: Any = None
        self._estop_cli: Any = None
        self._reset_estop_cli: Any = None
        self._cancel_final_cli: Any = None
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

    def publish_initial_pose(self, x: float, y: float, yaw: float) -> bool:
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
            cov = [0.0] * 36
            cov[0] = 0.08
            cov[7] = 0.08
            cov[35] = 0.06
            msg.pose.covariance = cov
            self._pub_initialpose.publish(msg)
            return True
        except Exception as exc:
            self._log("ROS2", "WARN", f"publish_initial_pose failed: {exc}")
            return False

    def publish_twist(self, vx: float, wz: float) -> None:
        """Publish Twist via /cmd_vel_smoothed (when collision_monitor active) or /cmd_vel in MANUAL."""
        if self.read_only or (self._pub_cmd is None and self._pub_cmd_direct is None):
            return
        try:
            from geometry_msgs.msg import Twist

            out_vx = float(vx)
            out_wz = float(wz)
            use_smoothed = self._pub_cmd is not None and self.has_cmd_vel_subscriber()
            if not use_smoothed and self._pub_cmd_direct is not None:
                # In MANUAL with Nav2/collision_monitor stopped: guard forward motion using LiDAR front_min_m
                if out_vx > 0.0:
                    front_min = self.state.scan.get("front_min_m")
                    if front_min is not None and float(front_min) < 0.35:
                        out_vx = 0.0
                        self.state.update_section("collision", {"state": "stop"})
                    else:
                        self.state.update_section("collision", {"state": "none"})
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

    def publish_final_goal(self, tx: float, ty: float, tyaw: float) -> None:
        """Publish PoseStamped to /adam/final_goal (used ONLY by HybridGotoCoordinator)."""
        if self.read_only or self._pub_final is None or self._node is None:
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
        # S2: fast_ready_only avoids burning 0.4s in wait_for_service inside 0.5s retry budget
        ok, _ = self._call_trigger_sync(self._estop_cli, "/adam/estop", timeout_s=0.45, fast_ready_only=True)
        return ok

    def call_reset_estop_sync(self) -> tuple[bool, str]:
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
        if self.read_only or self._nav_cli is None or self._node is None:
            return "UNAVAILABLE"
        try:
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
                node_name = "cdt14_dashboard_ro" if bridge.read_only else "cdt14_dashboard_gw"
                super().__init__(node_name, enable_rosout=False, start_parameter_services=False)
                sensor_qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
                map_qos = QoSProfile(
                    depth=1,
                    reliability=ReliabilityPolicy.RELIABLE,
                    durability=DurabilityPolicy.TRANSIENT_LOCAL,
                )
                self.create_subscription(OccupancyGrid, "/map", self._on_map, map_qos)
                self.create_subscription(Odometry, "/odom", self._on_odom, 20)
                self.create_subscription(PoseWithCovarianceStamped, "/amcl_pose", self._on_amcl, 10)
                self.create_subscription(LaserScan, "/scan_filtered", self._on_scan, sensor_qos)
                self.create_subscription(String, "/adam/telemetry", self._on_telemetry, 10)
                self.create_subscription(String, "/adam/final_status", self._on_final_status, 10)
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

                    bridge._pub_cmd = self.create_publisher(Twist, "/cmd_vel_smoothed", 10)
                    bridge._pub_cmd_direct = self.create_publisher(Twist, "/cmd_vel", 10)
                    bridge._pub_initialpose = self.create_publisher(PoseWithCovarianceStamped, "/initialpose", 10)
                    bridge._pub_final = self.create_publisher(PoseStamped, "/adam/final_goal", 10)
                    bridge._estop_cli = self.create_client(Trigger, "/adam/estop")
                    bridge._reset_estop_cli = self.create_client(Trigger, "/adam/reset_estop")
                    bridge._cancel_final_cli = self.create_client(Trigger, "/adam/cancel_final")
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
                png, sha = occupancy_grid_to_png(w, h, list(msg.data))
                if not png:
                    return
                yaw = quat_to_yaw(msg.info.origin.orientation.z, msg.info.origin.orientation.w)
                with bridge._lock:
                    bridge._map_png = png
                    bridge._map_meta = {
                        "image": "/api/nav/map.png",
                        "resolution": float(msg.info.resolution),
                        "origin": [float(msg.info.origin.position.x), float(msg.info.origin.position.y), yaw],
                        "width": w,
                        "height": h,
                        "sha256": sha,
                    }
                bridge._log("ROS2", "INFO", f"/map received ({w}x{h}, res={msg.info.resolution:.3f} m)")

            def _on_odom(self, msg: Odometry) -> None:
                now = time.monotonic()
                vx = float(msg.twist.twist.linear.x)
                wz = float(msg.twist.twist.angular.z)
                with bridge._lock:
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
                    cov_xy = math.sqrt(max(0.0, float(cov[0]) + float(cov[7])))
                    bridge.state.update_section("pose", {"cov_xy": round(cov_xy, 4)})

            def _on_scan(self, msg: LaserScan) -> None:
                bridge.state.mark_rx("scan")
                bins, fmin = downsample_laserscan_180(
                    list(msg.ranges),
                    float(msg.angle_min),
                    float(msg.angle_increment),
                    float(msg.range_min or 0.05),
                    float(msg.range_max or 8.0),
                )
                bridge.state.update_section("scan", {"r_cm": bins, "front_min_m": fmin})

            def _on_telemetry(self, msg: String) -> None:
                if parse_adam_telemetry_json(msg.data, bridge.state):
                    now = time.monotonic()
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

            def _on_plan(self, msg: NavPath) -> None:
                poses = msg.poses
                if not poses:
                    return
                step = max(1, len(poses) // 100)
                pts = [[round(float(p.pose.position.x), 2), round(float(p.pose.position.y), 2)] for p in poses[::step][:100]]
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
