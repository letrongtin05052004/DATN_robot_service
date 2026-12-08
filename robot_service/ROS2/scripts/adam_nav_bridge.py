#!/usr/bin/env python3
"""ROS 2 <-> MQTT Navigation Bridge for ADAM Robot (Gazebo Sim & Real Hardware).

Translates validated MQTT commands (`robot/navigation/goal`, `robot/navigation/cancel`)
into Nav2 `ComputePathToPose` + `NavigateToPose` action goals, publishes `1 Hz`
leased motion heartbeats on `robot/navigation/moving`, and emits QoS 1 status
transitions on `robot/navigation/status` (`retain=False`).
"""

from __future__ import annotations

import glob
import json
import math
import os
from pathlib import Path
import queue
import sys
import threading
import time
from typing import Any, Optional

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))


def _ensure_paho_mqtt():
    """Import paho-mqtt, searching sibling AI ADAM/.venv if system Python lacks it."""
    try:
        import paho.mqtt.client as mqtt_mod
        return mqtt_mod
    except ModuleNotFoundError:
        extra_env = os.getenv("ADAM_EXTRA_SITE_PACKAGES", "").strip()
        candidates: list[str] = []
        if extra_env:
            candidates.extend(p for p in extra_env.split(os.pathsep) if p)
        for root in (_SCRIPT_DIR.parents[1], Path("/home/tinle/DATN/robot_service")):
            pattern = str(root / "AI ADAM" / ".venv" / "lib" / "python3*" / "site-packages")
            candidates.extend(sorted(glob.glob(pattern), reverse=True))
        for site_dir in candidates:
            if os.path.isdir(site_dir) and site_dir not in sys.path:
                sys.path.append(site_dir)
        import paho.mqtt.client as mqtt_mod
        return mqtt_mod


from adam_nav_bridge_core import (  # noqa: E402
    ActiveGoalRecord,
    ArrivalYawConfig,
    ArrivalYawResult,
    DEFAULT_ARRIVAL_AXIS_OFFSET_RAD,
    DEFAULT_ARRIVAL_EXIT_RADIUS_M,
    DEFAULT_ARRIVAL_MIN_TRIP_M,
    DEFAULT_ARRIVAL_SNAP_TOL_DEG,
    NavBridgeCore,
    TrajectoryBuffer,
    VALID_ARRIVAL_YAW_MODES,
    compute_follower_facing_yaw,
    compute_user_facing_yaw,
    match_final_status_for_seq,
    yaw_to_quaternion_zw,
)
try:
    from goal_lease_gate import GoalLeaseGate, RosLeaseRequester, read_lease_mode_env  # noqa: E402
except ImportError:
    GoalLeaseGate = None  # type: ignore
    RosLeaseRequester = None  # type: ignore
    read_lease_mode_env = lambda _v="ADAM_GOAL_LEASE_MODE": "off"  # noqa: E731


MQTT_GOAL_TOPIC = os.getenv("MQTT_NAV_GOAL_TOPIC", "robot/navigation/goal")
MQTT_CANCEL_TOPIC = os.getenv("MQTT_NAV_CANCEL_TOPIC", "robot/navigation/cancel")
MQTT_STATUS_TOPIC = os.getenv("MQTT_NAV_STATUS_TOPIC", "robot/navigation/status")
MQTT_MOVING_TOPIC = os.getenv("MQTT_NAV_MOVING_TOPIC", "robot/navigation/moving")
MQTT_FACE_TURN_TOPIC = os.getenv("MQTT_FACE_TURN_TOPIC", "robot/navigation/face_turn")
MQTT_FACE_TURN_CANCEL_TOPIC = os.getenv("MQTT_FACE_TURN_CANCEL_TOPIC", "robot/navigation/face_turn_cancel")
MQTT_FACE_TURN_STATUS_TOPIC = os.getenv("MQTT_FACE_TURN_STATUS_TOPIC", "robot/navigation/face_turn_status")
MOVING_LEASE_SECONDS = 3.5


def _resolve_default_waypoints_yaml() -> Path:
    env_override = os.getenv("ADAM_WAYPOINTS_YAML", "").strip()
    if env_override and Path(env_override).is_file():
        return Path(env_override)
    fname = "floor_x3_waypoints.yaml"
    try:
        from ament_index_python.packages import get_package_share_directory

        share = Path(get_package_share_directory("adam_bringup"))
        cand = share / "config" / fname
        if cand.is_file():
            return cand
    except Exception:
        pass
    repo_cand = (
        _SCRIPT_DIR.parent
        / "src"
        / "adam_bringup"
        / "config"
        / fname
    )
    return repo_cand


def _cli_overrides_use_sim_time(argv: list[str]) -> bool:
    return any("use_sim_time" in arg for arg in argv)


class AdamNavBridgeRuntime:
    """Thread-safe runtime coupling ROS 2 Nav2 action clients with Mosquitto MQTT."""

    def __init__(self, argv: Optional[list[str]] = None) -> None:
        import rclpy
        from action_msgs.msg import GoalStatus
        from geometry_msgs.msg import PoseStamped
        from lifecycle_msgs.srv import GetState
        from nav2_msgs.action import ComputePathToPose, NavigateToPose
        from nav_msgs.msg import Odometry
        from rclpy.action import ActionClient
        from rclpy.callback_groups import ReentrantCallbackGroup
        from rclpy.parameter import Parameter
        from std_msgs.msg import String
        from std_srvs.srv import Trigger
        from tf2_ros import Buffer, TransformListener

        self.rclpy = rclpy
        self.GoalStatus = GoalStatus
        self.PoseStamped = PoseStamped
        self.ComputePathToPose = ComputePathToPose
        self.NavigateToPose = NavigateToPose
        self.mqtt = _ensure_paho_mqtt()

        raw_argv = list(sys.argv if argv is None else argv)
        overrides = (
            []
            if _cli_overrides_use_sim_time(raw_argv)
            else [Parameter("use_sim_time", value=False)]
        )
        self.node = rclpy.create_node(
            "adam_nav_bridge",
            cli_args=raw_argv,
            parameter_overrides=overrides,
        )
        self._cb_group = ReentrantCallbackGroup()

        default_yaml = str(_resolve_default_waypoints_yaml())
        yaml_path = str(self.node.declare_parameter("waypoints_yaml", default_yaml).value)
        default_broker = (
            os.getenv("MQTT_BROKER_IP")
            or os.getenv("MQTT_BROKER")
            or "192.168.1.121"
        )
        self.mqtt_host = str(
            self.node.declare_parameter(
                "mqtt_host", default_broker
            ).value
        )
        self.mqtt_port = int(
            self.node.declare_parameter(
                "mqtt_port", int(os.getenv("MQTT_PORT", "1883"))
            ).value
        )
        self.mqtt_disconnect_grace_s = float(
            self.node.declare_parameter("mqtt_disconnect_grace_s", 5.0).value
        )
        self.feedback_interval_s = float(
            self.node.declare_parameter("feedback_interval_s", 1.0).value
        )

        self.core = NavBridgeCore(yaml_path)
        self._stop_event = threading.Event()
        self._goal_queue: queue.Queue[ActiveGoalRecord] = queue.Queue()

        default_yaw_mode = os.getenv("ADAM_ARRIVAL_YAW_MODE", "trajectory").strip().lower()
        if default_yaw_mode not in VALID_ARRIVAL_YAW_MODES:
            default_yaw_mode = "trajectory"
        raw_yaw_mode = str(
            self.node.declare_parameter("arrival_yaw_mode", default_yaw_mode).value
        ).strip().lower()
        if raw_yaw_mode not in VALID_ARRIVAL_YAW_MODES:
            self.node.get_logger().warning(
                f"[NavBridge] Invalid arrival_yaw_mode='{raw_yaw_mode}', falling back to 'trajectory'."
            )
            raw_yaw_mode = "trajectory"
        self.arrival_yaw_mode = raw_yaw_mode

        self.use_trained_waypoint_yaw = bool(
            self.node.declare_parameter("use_trained_waypoint_yaw", False).value
        )
        if self.use_trained_waypoint_yaw and self.arrival_yaw_mode != "trained":
            self.node.get_logger().warning(
                "[NavBridge] Legacy param use_trained_waypoint_yaw=True overrides arrival_yaw_mode -> 'trained'."
            )
            self.arrival_yaw_mode = "trained"

        self.arrival_yaw_cfg = ArrivalYawConfig(
            exit_radius_m=float(
                self.node.declare_parameter("arrival_yaw_exit_radius_m", DEFAULT_ARRIVAL_EXIT_RADIUS_M).value
            ),
            min_trip_dist_m=float(
                self.node.declare_parameter("arrival_yaw_min_trip_m", DEFAULT_ARRIVAL_MIN_TRIP_M).value
            ),
            snap_tol_rad=math.radians(
                float(
                    self.node.declare_parameter("arrival_yaw_snap_tol_deg", DEFAULT_ARRIVAL_SNAP_TOL_DEG).value
                )
            ),
            axis_offset_rad=float(
                self.node.declare_parameter(
                    "arrival_yaw_axis_offset_rad", DEFAULT_ARRIVAL_AXIS_OFFSET_RAD
                ).value
            ),
        )
        self.node.get_logger().info(
            f"[NavBridge] Arrival yaw mode='{self.arrival_yaw_mode}' "
            f"(R={self.arrival_yaw_cfg.exit_radius_m:.2f}m, R_min={self.arrival_yaw_cfg.min_trip_dist_m:.2f}m, "
            f"snap_tol={math.degrees(self.arrival_yaw_cfg.snap_tol_rad):.1f}deg, "
            f"axis_offset={math.degrees(self.arrival_yaw_cfg.axis_offset_rad):+.1f}deg)"
        )
        self.enable_pi5_final_pose = bool(
            self.node.declare_parameter("enable_pi5_final_pose", True).value
        )
        self._final_ev = threading.Event()
        self._final_lock = threading.Lock()
        self._final_in_flight = False
        self._expected_final_seq: Optional[int] = None
        self._last_final_status: Optional[dict] = None
        self._pub_final_goal = self.node.create_publisher(PoseStamped, "/adam/final_goal", 10)
        self._sub_final_status = self.node.create_subscription(
            String,
            "/adam/final_status",
            self._on_final_status,
            10,
            callback_group=self._cb_group,
        )
        self._cancel_final_cli = self.node.create_client(
            Trigger, "/adam/cancel_final", callback_group=self._cb_group
        )
        self._pub_face_turn = self.node.create_publisher(String, "/adam/face_turn", 10)
        self._sub_face_status = self.node.create_subscription(
            String,
            "/adam/face_status",
            self._on_face_status,
            10,
            callback_group=self._cb_group,
        )
        self._cancel_face_cli = self.node.create_client(
            Trigger, "/adam/cancel_face_turn", callback_group=self._cb_group
        )
        # Phase P2 Single Goal Lease gate (default mode='off' -> 100% baseline dae927d)
        self._lease_mode = read_lease_mode_env("ADAM_GOAL_LEASE_MODE")
        self._pub_lease_req = None
        self._sub_lease_state = None
        self._lease_requester = None
        self._lease_renew_timer = None
        self._last_accepted_goal = None
        self._lease_gate = None
        if self._lease_mode != "off" and GoalLeaseGate is not None and RosLeaseRequester is not None:
            from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy

            lease_qos = QoSProfile(
                depth=1,
                reliability=ReliabilityPolicy.RELIABLE,
                durability=DurabilityPolicy.TRANSIENT_LOCAL,
            )
            self._pub_lease_req = self.node.create_publisher(String, "/adam/goal_lease/req", 10)
            self._lease_requester = RosLeaseRequester(
                lambda payload: self._pub_lease_req.publish(String(data=payload)),
                timeout_s=1.0,
            )
            self._lease_gate = GoalLeaseGate(
                "ai_nav_bridge",
                mode=self._lease_mode,
                request_fn=self._lease_requester.request,
            )
            self._sub_lease_state = self.node.create_subscription(
                String,
                "/adam/goal_lease/state",
                self._on_lease_state_msg,
                lease_qos,
                callback_group=self._cb_group,
            )
            self._lease_renew_timer = self.node.create_timer(
                2.0, self._on_lease_renew_timer, callback_group=self._cb_group
            )
        self._String = String
        self._Trigger = Trigger

        self._odom_lock = threading.Lock()
        self._linear_vel = 0.0
        self._angular_vel = 0.0
        self._mqtt_connected = threading.Event()
        self._mqtt_disconnected_since_mono: Optional[float] = None

        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self.node, spin_thread=False)
        self.odom_sub = self.node.create_subscription(
            Odometry,
            "/odom",
            self._on_odom,
            10,
            callback_group=self._cb_group,
        )

        self.compute_path_client = ActionClient(
            self.node,
            ComputePathToPose,
            "/compute_path_to_pose",
            callback_group=self._cb_group,
        )
        self.nav_to_pose_client = ActionClient(
            self.node,
            NavigateToPose,
            "/navigate_to_pose",
            callback_group=self._cb_group,
        )
        self.lifecycle_clients = {
            name: self.node.create_client(
                GetState, f"/{name}/get_state", callback_group=self._cb_group
            )
            for name in ("bt_navigator", "controller_server", "planner_server")
        }

        self.mqtt_client = self._build_mqtt_client()
        self._worker_thread = threading.Thread(
            target=self._goal_execution_worker, name="adam-nav-worker", daemon=True
        )

    def _build_mqtt_client(self):
        try:
            client = self.mqtt.Client(self.mqtt.CallbackAPIVersion.VERSION2)
        except AttributeError:
            client = self.mqtt.Client()

        def _on_connect(client_obj, userdata, flags, rc=0, properties=None):
            failed = getattr(rc, "is_failure", False) or (isinstance(rc, int) and rc != 0)
            if failed:
                self.node.get_logger().error(f"[NavBridge] MQTT connect failed: {rc}")
                return
            self._mqtt_connected.set()
            self._mqtt_disconnected_since_mono = None
            client_obj.subscribe(MQTT_GOAL_TOPIC, qos=1)
            client_obj.subscribe(MQTT_CANCEL_TOPIC, qos=1)
            client_obj.subscribe(MQTT_FACE_TURN_TOPIC, qos=1)
            client_obj.subscribe(MQTT_FACE_TURN_CANCEL_TOPIC, qos=1)
            self.node.get_logger().info(
                f"[NavBridge] Connected to MQTT {self.mqtt_host}:{self.mqtt_port}; "
                f"subscribed {MQTT_GOAL_TOPIC}, {MQTT_CANCEL_TOPIC}, "
                f"{MQTT_FACE_TURN_TOPIC}, {MQTT_FACE_TURN_CANCEL_TOPIC}"
            )

        def _on_disconnect(client_obj, userdata, *args):
            self._mqtt_connected.clear()
            if self._mqtt_disconnected_since_mono is None:
                self._mqtt_disconnected_since_mono = time.monotonic()
            self.node.get_logger().warning("[NavBridge] MQTT disconnected; grace timer started.")

        def _on_message(client_obj, userdata, msg):
            retain = getattr(msg, "retain", False) is True
            if msg.topic == MQTT_GOAL_TOPIC:
                decision = self.core.handle_goal_command(msg.payload, retain=retain)
                if decision.action == "IGNORE":
                    return
                if decision.status_payload is not None:
                    self._publish_status(decision.status_payload)
                if decision.action == "ACCEPT" and decision.goal is not None:
                    if self._lease_gate is not None and self._lease_mode != "off":
                        ok_l, code_l = self._lease_gate.acquire_for_goal(
                            goal_id=str(getattr(decision.goal, "goal_id", "")),
                            waypoint=str(getattr(decision.goal, "target_name", "")),
                        )
                        if not ok_l:
                            self.node.get_logger().warning(
                                f"[NavBridge] Goal rejected by GoalLeaseGate({self._lease_mode}): {code_l}"
                            )
                            self._publish_status(
                                {
                                    "goal_id": str(getattr(decision.goal, "goal_id", "")),
                                    "status": "REJECTED",
                                    "reason": f"lease_{code_l.lower()}",
                                }
                            )
                            return
                    self._last_accepted_goal = decision.goal
                    self._cancel_pi5_face_turn()
                    self._goal_queue.put(decision.goal)
            elif msg.topic == MQTT_CANCEL_TOPIC:
                decision = self.core.handle_cancel_command(msg.payload, retain=retain)
                if decision.action == "IGNORE":
                    return
                if self._lease_gate.mode != "off":
                    cancel_reason = ""
                    try:
                        payload_obj = json.loads(msg.payload.decode("utf-8"))
                        if isinstance(payload_obj, dict):
                            cancel_reason = str(payload_obj.get("reason", "")).strip().lower()
                    except Exception:
                        cancel_reason = ""
                    voice_pause_reasons = {"voice_stop", "voice_cancel", "user_stop", "pause", "voice"}
                    if cancel_reason in voice_pause_reasons:
                        threading.Thread(
                            target=self._lease_gate.notify_voice_pause,
                            kwargs={"reason": cancel_reason},
                            daemon=True,
                        ).start()
                    else:
                        threading.Thread(
                            target=self._lease_gate.notify_complete,
                            kwargs={"final_state": "CANCELED"},
                            daemon=True,
                        ).start()
                if decision.status_payload is not None:
                    self._publish_status(decision.status_payload)
            elif msg.topic == MQTT_FACE_TURN_TOPIC:
                with self._final_lock:
                    final_busy = self._final_in_flight
                decision = self.core.handle_face_turn_command(
                    msg.payload, retain=retain, final_pose_active=final_busy
                )
                if decision.action == "IGNORE":
                    return
                if decision.action == "REJECT" and decision.status_payload is not None:
                    self._publish_face_status(decision.status_payload)
                    return
                if decision.action == "ACCEPT":
                    smsg = self._String()
                    smsg.data = json.dumps(
                        {
                            "req_id": decision.req_id,
                            "delta_yaw_rad": decision.delta_yaw_rad,
                        },
                        separators=(",", ":"),
                    )
                    self._pub_face_turn.publish(smsg)
            elif msg.topic == MQTT_FACE_TURN_CANCEL_TOPIC:
                decision = self.core.handle_face_turn_cancel(msg.payload, retain=retain)
                if decision.action == "CANCEL":
                    self._cancel_pi5_face_turn()

        client.on_connect = _on_connect
        client.on_disconnect = _on_disconnect
        client.on_message = _on_message
        return client

    def _on_odom(self, msg) -> None:
        with self._odom_lock:
            self._linear_vel = float(msg.twist.twist.linear.x)
            self._angular_vel = float(msg.twist.twist.angular.z)

    def _publish_status(self, payload: dict[str, Any]) -> None:
        try:
            self.mqtt_client.publish(
                MQTT_STATUS_TOPIC,
                json.dumps(payload, ensure_ascii=False),
                qos=1,
                retain=False,
            )
        except Exception as exc:
            self.node.get_logger().error(f"[NavBridge] Failed publishing status: {exc}")

    def _publish_moving(self, moving: bool, goal_id: str) -> None:
        with self._odom_lock:
            lin = self._linear_vel if moving else 0.0
            ang = self._angular_vel if moving else 0.0
        payload = {
            "moving": bool(moving),
            "linear_velocity": round(lin, 4),
            "angular_velocity": round(ang, 4),
            "goal_id": goal_id,
            "lease_s": MOVING_LEASE_SECONDS if moving else 0.0,
            "ts_ms": int(time.time() * 1000),
        }
        try:
            self.mqtt_client.publish(
                MQTT_MOVING_TOPIC,
                json.dumps(payload, ensure_ascii=False),
                qos=0 if moving else 1,
                retain=False,
            )
        except Exception as exc:
            self.node.get_logger().warning(f"[NavBridge] Failed publishing moving: {exc}")

    def _wait_future(self, future, timeout_s: float) -> bool:
        deadline = time.monotonic() + float(timeout_s)
        while not future.done() and not self._stop_event.is_set():
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.02)
        return future.done()

    def _check_nav2_ready(self) -> bool:
        if not self.nav_to_pose_client.wait_for_server(timeout_sec=2.5):
            return False
        for name, client in self.lifecycle_clients.items():
            if not client.wait_for_service(timeout_sec=1.5):
                return False
            req = client.srv_type.Request()
            fut = client.call_async(req)
            if not self._wait_future(fut, 1.5):
                return False
            res = fut.result()
            # lifecycle_msgs/State PRIMARY_STATE_ACTIVE == 3
            if res is None or int(res.current_state.id) != 3:
                self.node.get_logger().warning(
                    f"[NavBridge] Lifecycle node {name} is not ACTIVE."
                )
                return False
        return True

    def _make_pose_stamped(self, x: float, y: float, yaw: float):
        pose = self.PoseStamped()
        pose.header.frame_id = self.core.frame_id
        pose.header.stamp = self.node.get_clock().now().to_msg()
        pose.pose.position.x = float(x)
        pose.pose.position.y = float(y)
        pose.pose.position.z = 0.0
        qz, qw = yaw_to_quaternion_zw(yaw)
        pose.pose.orientation.x = 0.0
        pose.pose.orientation.y = 0.0
        pose.pose.orientation.z = float(qz)
        pose.pose.orientation.w = float(qw)
        return pose

    def _lookup_robot_xy(self) -> Optional[tuple[float, float]]:
        pose = self._lookup_robot_pose()
        if pose is None:
            return None
        return pose[0], pose[1]

    def _lookup_robot_pose(self) -> Optional[tuple[float, float, float]]:
        from rclpy.time import Time

        for target_frame in ("base_footprint", "base_link"):
            try:
                tf_msg = self.tf_buffer.lookup_transform(
                    self.core.frame_id, target_frame, Time()
                )
                t = tf_msg.transform.translation
                q = tf_msg.transform.rotation
                siny_cosp = 2.0 * (float(q.w) * float(q.z) + float(q.x) * float(q.y))
                cosy_cosp = 1.0 - 2.0 * (float(q.y) * float(q.y) + float(q.z) * float(q.z))
                yaw = math.atan2(siny_cosp, cosy_cosp)
                return float(t.x), float(t.y), yaw
            except Exception:
                continue
        return None

    def _lookup_odom_xy(self) -> Optional[tuple[float, float]]:
        from rclpy.time import Time

        for target_frame in ("base_footprint", "base_link"):
            try:
                tf_msg = self.tf_buffer.lookup_transform("odom", target_frame, Time())
                t = tf_msg.transform.translation
                return float(t.x), float(t.y)
            except Exception:
                continue
        return None

    def _lookup_map_from_odom_yaw(self) -> Optional[float]:
        from rclpy.time import Time

        try:
            tf_msg = self.tf_buffer.lookup_transform(self.core.frame_id, "odom", Time())
            q = tf_msg.transform.rotation
            siny_cosp = 2.0 * (float(q.w) * float(q.z) + float(q.x) * float(q.y))
            cosy_cosp = 1.0 - 2.0 * (float(q.y) * float(q.y) + float(q.z) * float(q.z))
            return math.atan2(siny_cosp, cosy_cosp)
        except Exception:
            return None

    def _publish_face_status(self, payload: dict[str, Any]) -> None:
        try:
            self.mqtt_client.publish(
                MQTT_FACE_TURN_STATUS_TOPIC,
                json.dumps(payload, ensure_ascii=False),
                qos=1,
                retain=False,
            )
        except Exception as exc:
            self.node.get_logger().warning(f"[NavBridge] Failed publishing face status: {exc}")

    def _on_face_status(self, msg) -> None:
        try:
            st = json.loads(str(msg.data))
        except Exception:
            return
        if isinstance(st, dict):
            self._publish_face_status(st)

    def _on_lease_renew_timer(self) -> None:
        if self._lease_gate is not None and self._lease_gate.active_lease_id:
            self._lease_gate.renew_active()

    def _on_lease_state_msg(self, msg) -> None:
        if self._lease_gate is None:
            return
        try:
            st = json.loads(str(msg.data))
        except Exception:
            return
        if not isinstance(st, dict):
            return
        if self._lease_requester is not None:
            self._lease_requester.on_state_msg(st)
        self._lease_gate.on_lease_state(st)
        ready_ep = st.get("ready_epoch")
        if ready_ep and st.get("owner") == "ai_nav_bridge" and self._last_accepted_goal is not None:
            conv_ok, vis_persons, vis_age = self._query_ai_resume_context()
            ok_r, code_r, _ = self._lease_gate.check_ready_resume(
                str(ready_ep),
                conv_active=conv_ok,
                vision_persons=vis_persons,
                vision_age_s=vis_age,
            )
            if ok_r:
                self.node.get_logger().info(f"[NavBridge] Auto-resuming goal after READY({ready_ep})")
                self._goal_queue.put(self._last_accepted_goal)
            else:
                self.node.get_logger().info(f"[NavBridge] Skip auto-resume ({ready_ep}): {code_r}")

    def _query_ai_resume_context(self) -> tuple[bool, int, float | None]:
        """Fail-closed query of AI ADAM `/internal/ai/conversation` (defaults False/0/None on error)."""
        try:
            import urllib.request

            token = os.getenv("CDT14_INTERNAL_TOKEN", "").strip()
            ai_url = os.getenv("CDT14_AI_URL", "http://127.0.0.1:8008").rstrip("/")
            req = urllib.request.Request(
                f"{ai_url}/internal/ai/conversation",
                headers={"X-CDT14-Token": token} if token else {},
            )
            with urllib.request.urlopen(req, timeout=1.0) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            conv_ok = bool(body.get("active", False))
            # Vision freshness is checked fail-closed unless live detections are tracked
            return conv_ok, int(getattr(self, "_vision_persons", 0)), getattr(self, "_vision_age_s", None)
        except Exception:
            return False, 0, None

    def _cancel_pi5_face_turn(self) -> None:
        try:
            if self._cancel_face_cli.service_is_ready():
                self._cancel_face_cli.call_async(self._Trigger.Request())
        except Exception:
            pass

    def _on_final_status(self, msg) -> None:
        try:
            st = json.loads(str(msg.data))
        except Exception:
            return
        with self._final_lock:
            if not self._final_in_flight:
                return
            matched, next_seq = match_final_status_for_seq(st, self._expected_final_seq)
            self._expected_final_seq = next_seq
            if matched:
                self._last_final_status = st
                self._final_ev.set()

    def _cancel_pi5_final_pose(self) -> None:
        try:
            if self._cancel_final_cli.service_is_ready():
                self._cancel_final_cli.call_async(self._Trigger.Request())
        except Exception:
            pass

    def _run_pi5_final_pose(
        self, goal: ActiveGoalRecord, target_yaw: float, timeout_s: float = 22.0
    ) -> tuple[bool, Optional[float], Optional[float]]:
        """Hand off to Pi 5 50 Hz FinalPoseController (1:1 Hybrid-B2 with AMCL refine pass for <7 cm)."""
        # Step 1: Standstill settle (>= 0.60 s at |vx|<0.02, |wz|<0.04, max 3.0 s)
        # Allows AMCL to converge on stationary scans BEFORE locking map->odom for Pi 5 FinalPoseController.
        t_still: Optional[float] = None
        t_wait0 = time.monotonic()
        while (time.monotonic() - t_wait0) < 3.0 and not self._stop_event.is_set() and not goal.cancel_requested:
            with self._odom_lock:
                vx = abs(float(self._linear_vel))
                wz = abs(float(self._angular_vel))
            if vx < 0.02 and wz < 0.04:
                if t_still is None:
                    t_still = time.monotonic()
                elif (time.monotonic() - t_still) >= 0.60:
                    break
            else:
                t_still = None
            time.sleep(0.03)
        if self._stop_event.is_set() or goal.cancel_requested:
            return False, None, None

        # Step 2: Up to 4 Pi 5 FinalPoseController passes (FINAL_PI5 + up to 3 AMCL REFINE_PI5 passes if > 3.5 cm)
        last_err_cm: Optional[float] = None
        last_yaw_deg: Optional[float] = None
        for attempt in range(4):
            if self._stop_event.is_set() or goal.cancel_requested:
                return False, last_err_cm, last_yaw_deg
            with self._final_lock:
                self._final_ev.clear()
                self._last_final_status = None
                self._expected_final_seq = None
                self._final_in_flight = True
            try:
                self._pub_final_goal.publish(self._make_pose_stamped(goal.target_x, goal.target_y, target_yaw))
                deadline = time.monotonic() + timeout_s
                while not self._final_ev.is_set() and time.monotonic() < deadline and not self._stop_event.is_set():
                    if goal.cancel_requested:
                        self._cancel_pi5_final_pose()
                        return False, last_err_cm, last_yaw_deg
                    time.sleep(0.05)
                if not self._final_ev.is_set():
                    self._cancel_pi5_final_pose()
                    return False, last_err_cm, last_yaw_deg
                with self._final_lock:
                    st = self._last_final_status or {}
                if st.get("status") != "DONE":
                    return False, last_err_cm, last_yaw_deg
            finally:
                with self._final_lock:
                    self._final_in_flight = False
                    self._expected_final_seq = None

            # AMCL post-settle 0.50 s and residual check (only refine if outside <7 cm / 3.5 deg target)
            t_post = time.monotonic()
            while (time.monotonic() - t_post) < 0.50 and not self._stop_event.is_set() and not goal.cancel_requested:
                time.sleep(0.04)
            if self._stop_event.is_set() or goal.cancel_requested:
                return False, last_err_cm, last_yaw_deg

            pose = self._lookup_robot_pose()
            if pose is None:
                return True, None, None
            mx, my, myaw = pose
            dist_m = math.hypot(mx - goal.target_x, my - goal.target_y)
            dyaw_deg = math.degrees(math.atan2(math.sin(myaw - target_yaw), math.cos(myaw - target_yaw)))
            last_err_cm = round(dist_m * 100.0, 1)
            last_yaw_deg = round(dyaw_deg, 1)
            if attempt < 3 and (0.035 < dist_m < 0.45 or abs(dyaw_deg) > 2.5):
                self.node.get_logger().info(
                    f"[NavBridge] Post-settle residual dist={last_err_cm:.1f}cm, yaw={last_yaw_deg:+.1f}deg -> running REFINE_PI5 pass {attempt + 1}/3"
                )
                continue
            self.node.get_logger().info(
                f"[NavBridge] Pi 5 FinalPose DONE @ {goal.destination_id} (dist={last_err_cm:.1f}cm, yaw={last_yaw_deg:+.1f}deg)"
            )
            return True, last_err_cm, last_yaw_deg
        return True, last_err_cm, last_yaw_deg

    def _plan_arrival_yaw(self, goal: ActiveGoalRecord) -> float:
        wp = self.core.waypoints[goal.destination_id]
        if self.use_trained_waypoint_yaw:
            return float(goal.base_yaw)
        if goal.destination_id == "home" or goal.orientation_policy != "face_user_180":
            return float(goal.base_yaw)

        if not self.compute_path_client.wait_for_server(timeout_sec=1.5):
            return float(goal.base_yaw)

        req = self.ComputePathToPose.Goal()
        req.goal = self._make_pose_stamped(goal.target_x, goal.target_y, goal.base_yaw)
        req.use_start = False

        send_fut = self.compute_path_client.send_goal_async(req)
        if not self._wait_future(send_fut, 2.0):
            return float(goal.base_yaw)
        gh = send_fut.result()
        if gh is None or not gh.accepted:
            return float(goal.base_yaw)

        res_fut = gh.get_result_async()
        if not self._wait_future(res_fut, 3.0):
            return float(goal.base_yaw)
        wrapped = res_fut.result()
        if wrapped is None or wrapped.result is None or not wrapped.result.path.poses:
            return float(goal.base_yaw)

        path_xy = [
            (float(p.pose.position.x), float(p.pose.position.y))
            for p in wrapped.result.path.poses
        ]
        return compute_user_facing_yaw(wp, goal.destination_id, path_xy)

    def _execute_single_goal(self, goal: ActiveGoalRecord) -> None:
        if goal.cancel_requested:
            term = self.core.complete_active_goal(
                goal.goal_id, nav2_status="CANCELED", dist_to_goal_m=None
            )
            if term is not None:
                self._publish_status(term)
            return

        if not self._check_nav2_ready():
            term = self.core.complete_active_goal(
                goal.goal_id, nav2_status="FAILED", dist_to_goal_m=None
            )
            if term is not None:
                term["reason"] = "nav2_not_ready"
                self._publish_status(term)
            return

        # Nav2 on real ADAM has yaw_goal_tolerance=3.15; arrival yaw is computed post-SUCCEEDED
        # from the actual odom trajectory (immune to mid-trip reroutes) before Pi 5 FinalPoseController.
        target_yaw = float(goal.base_yaw)
        traj_buf = TrajectoryBuffer()
        if goal.cancel_requested:
            term = self.core.complete_active_goal(
                goal.goal_id,
                nav2_status="CANCELED",
                dist_to_goal_m=None,
                target_yaw=target_yaw,
                robot_xy=self._lookup_robot_xy(),
            )
            if term is not None:
                self._publish_status(term)
            return

        latest_feedback: dict[str, Optional[float]] = {"dist": None, "eta": None}
        fb_lock = threading.Lock()

        def _on_feedback(fb_msg):
            fb = fb_msg.feedback
            dist = float(getattr(fb, "distance_remaining", 0.0))
            eta_msg = getattr(fb, "estimated_time_remaining", None)
            eta = None
            if eta_msg is not None:
                eta = float(eta_msg.sec) + float(eta_msg.nanosec) * 1e-9
            with fb_lock:
                latest_feedback["dist"] = dist
                latest_feedback["eta"] = eta

        nav_goal = self.NavigateToPose.Goal()
        nav_goal.pose = self._make_pose_stamped(goal.target_x, goal.target_y, target_yaw)

        send_fut = self.nav_to_pose_client.send_goal_async(
            nav_goal, feedback_callback=_on_feedback
        )
        if not self._wait_future(send_fut, 4.0):
            term = self.core.complete_active_goal(
                goal.goal_id, nav2_status="FAILED", dist_to_goal_m=None, target_yaw=target_yaw
            )
            if term is not None:
                term["reason"] = "send_goal_timeout"
                self._publish_status(term)
            return

        goal_handle = send_fut.result()
        if goal_handle is None or not goal_handle.accepted:
            term = self.core.complete_active_goal(
                goal.goal_id, nav2_status="REJECTED", dist_to_goal_m=None, target_yaw=target_yaw
            )
            if term is not None:
                term["state"] = "REJECTED"
                term["reason"] = "nav2_goal_rejected"
                self._publish_status(term)
            return

        result_fut = goal_handle.get_result_async()
        t_nav_start = time.monotonic()
        self._publish_moving(True, goal.goal_id)
        self._publish_status(
            self.core.build_status_payload(
                request_id=goal.request_id,
                goal_id=goal.goal_id,
                session_id=goal.session_id,
                destination_id=goal.destination_id,
                state="RUNNING",
                reason="navigating",
                target_yaw=target_yaw,
                robot_xy=self._lookup_robot_xy(),
            )
        )

        last_moving_pub = time.monotonic()
        last_fb_pub = time.monotonic()
        cancel_sent = False

        while not result_fut.done() and not self._stop_event.is_set():
            now_mono = time.monotonic()

            odom_xy = self._lookup_odom_xy()
            if odom_xy is not None:
                traj_buf.record(odom_xy[0], odom_xy[1], now_mono)

            # Safety guard: cancel goal if MQTT broker stays disconnected beyond grace window
            if (
                not self._mqtt_connected.is_set()
                and self._mqtt_disconnected_since_mono is not None
                and (now_mono - self._mqtt_disconnected_since_mono) >= self.mqtt_disconnect_grace_s
                and not goal.cancel_requested
            ):
                goal.cancel_requested = True
                goal.cancel_reason = "mqtt_disconnect_timeout"

            if goal.cancel_requested and not cancel_sent:
                cancel_sent = True
                try:
                    goal_handle.cancel_goal_async()
                except Exception as exc:
                    self.node.get_logger().warning(f"[NavBridge] cancel_goal_async error: {exc}")

            if (now_mono - last_moving_pub) >= 1.0:
                self._publish_moving(True, goal.goal_id)
                last_moving_pub = now_mono

            if (now_mono - last_fb_pub) >= self.feedback_interval_s:
                with fb_lock:
                    dist_val = latest_feedback["dist"]
                    eta_val = latest_feedback["eta"]
                if dist_val is not None:
                    self._publish_status(
                        self.core.build_status_payload(
                            request_id=goal.request_id,
                            goal_id=goal.goal_id,
                            session_id=goal.session_id,
                            destination_id=goal.destination_id,
                            state="RUNNING",
                            reason="in_progress",
                            distance_remaining_m=dist_val,
                            eta_s=eta_val,
                            target_yaw=target_yaw,
                            robot_xy=self._lookup_robot_xy(),
                        )
                    )
                last_fb_pub = now_mono

            time.sleep(0.05)

        self._publish_moving(False, goal.goal_id)
        if self._stop_event.is_set() and not result_fut.done():
            try:
                goal_handle.cancel_goal_async()
            except Exception:
                pass
            return

        wrapped = result_fut.result()
        status_code = getattr(wrapped, "status", self.GoalStatus.STATUS_UNKNOWN)
        status_map = {
            self.GoalStatus.STATUS_SUCCEEDED: "SUCCEEDED",
            self.GoalStatus.STATUS_CANCELED: "CANCELED",
            self.GoalStatus.STATUS_ABORTED: "ABORTED",
        }
        nav2_status_str = status_map.get(status_code, "FAILED")
        t_arrived_s = round(max(0.0, time.monotonic() - t_nav_start), 1)
        final_err_cm: Optional[float] = None
        final_yaw_deg: Optional[float] = None
        yaw_res: Optional[ArrivalYawResult] = None
        effective_yaw_source: Optional[str] = None

        # Compute smart follower-facing arrival yaw from actual odom trail right after Nav2 SUCCEEDED.
        # Fail-closed: any unexpected error falls back to trained base_yaw so a SUCCEEDED trip never fails.
        if nav2_status_str == "SUCCEEDED" and not goal.cancel_requested:
            try:
                end_odom = self._lookup_odom_xy()
                if end_odom is not None:
                    traj_buf.record(end_odom[0], end_odom[1], time.monotonic())
                arrival_odom = end_odom or traj_buf.latest_xy()
                map_from_odom_yaw = self._lookup_map_from_odom_yaw()
                wp = self.core.waypoints.get(
                    goal.destination_id,
                    {"pose": [goal.target_x, goal.target_y, goal.base_yaw]},
                )
                yaw_res = compute_follower_facing_yaw(
                    traj_buf.snapshot(),
                    arrival_odom,
                    map_from_odom_yaw,
                    waypoint=wp,
                    destination_id=goal.destination_id,
                    orientation_policy=goal.orientation_policy,
                    mode=goal.mode,
                    cfg=self.arrival_yaw_cfg,
                    traj_disrupted=(traj_buf.had_jump or traj_buf.had_gap),
                )
                if self.arrival_yaw_mode == "trained":
                    target_yaw = float(goal.base_yaw)
                    effective_yaw_source = "mode_trained"
                else:
                    target_yaw = float(yaw_res.yaw_map)
                    effective_yaw_source = yaw_res.source

                if not math.isfinite(target_yaw):
                    target_yaw = float(goal.base_yaw)
                    effective_yaw_source = "fallback_nonfinite"

                bearing_str = (
                    f"{math.degrees(yaw_res.follower_bearing_map):+.1f}deg"
                    if yaw_res.follower_bearing_map is not None
                    else "n/a"
                )
                exit_str = f"{yaw_res.exit_dist_m:.2f}m" if yaw_res.exit_dist_m is not None else "n/a"
                self.node.get_logger().info(
                    f"[ArrivalYaw] dest={goal.destination_id} mode={self.arrival_yaw_mode} "
                    f"src={effective_yaw_source} target={math.degrees(target_yaw):+.1f}deg "
                    f"trained={math.degrees(goal.base_yaw):+.1f}deg bearing={bearing_str} "
                    f"snapped={yaw_res.snapped} exit_dist={exit_str} "
                    f"pts={len(traj_buf)} jumps={traj_buf.jump_count} gaps={traj_buf.gap_count}"
                )
            except Exception as exc:
                self.node.get_logger().error(
                    f"[ArrivalYaw] compute failed for {goal.destination_id}, falling back to trained yaw: {exc}"
                )
                yaw_res = None
                target_yaw = float(goal.base_yaw)
                effective_yaw_source = "fallback_exception"

        if not math.isfinite(target_yaw):
            target_yaw = float(goal.base_yaw)

        # Real robot: lock exact [x, y, target_yaw] via Pi 5 FinalPoseController (+ AMCL refine pass < 7 cm)
        if nav2_status_str == "SUCCEEDED" and self.enable_pi5_final_pose and not goal.cancel_requested:
            self._publish_moving(True, goal.goal_id)
            ok_final, final_err_cm, final_yaw_deg = self._run_pi5_final_pose(goal, target_yaw)
            self._publish_moving(False, goal.goal_id)
            if goal.cancel_requested:
                nav2_status_str = "CANCELED"
            elif not ok_final:
                self.node.get_logger().warning(
                    f"[NavBridge] Pi 5 FinalPoseController did not return DONE for {goal.destination_id}; keeping Nav2 arrival."
                )

        dist_to_goal: Optional[float] = None
        pose = self._lookup_robot_pose()
        xy = (pose[0], pose[1]) if pose is not None else None
        if pose is not None:
            dist_to_goal = math.hypot(pose[0] - goal.target_x, pose[1] - goal.target_y)
            if final_err_cm is None:
                final_err_cm = round(dist_to_goal * 100.0, 1)
            if final_yaw_deg is None:
                dyaw = math.atan2(math.sin(pose[2] - target_yaw), math.cos(pose[2] - target_yaw))
                final_yaw_deg = round(math.degrees(dyaw), 1)
        else:
            with fb_lock:
                if latest_feedback["dist"] is not None:
                    dist_to_goal = float(latest_feedback["dist"])

        terminal_payload = self.core.complete_active_goal(
            goal.goal_id,
            nav2_status=nav2_status_str,
            dist_to_goal_m=dist_to_goal,
            target_yaw=target_yaw,
            robot_xy=xy,
        )
        if terminal_payload is not None:
            terminal_payload["elapsed_s"] = t_arrived_s
            terminal_payload["err_cm"] = final_err_cm
            terminal_payload["yaw_deg"] = final_yaw_deg
            terminal_payload["source"] = "ai_adam"
            terminal_payload["trained_yaw_deg"] = round(math.degrees(goal.base_yaw), 1)
            if effective_yaw_source is not None:
                terminal_payload["yaw_source"] = effective_yaw_source
            if yaw_res is not None:
                terminal_payload["yaw_snapped"] = bool(yaw_res.snapped)
                if yaw_res.follower_bearing_map is not None:
                    terminal_payload["follower_bearing_deg"] = round(
                        math.degrees(yaw_res.follower_bearing_map), 1
                    )
                if yaw_res.exit_dist_m is not None:
                    terminal_payload["traj_exit_dist_m"] = yaw_res.exit_dist_m
            self._publish_status(terminal_payload)

    def _goal_execution_worker(self) -> None:
        while not self._stop_event.is_set():
            try:
                goal = self._goal_queue.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                self._execute_single_goal(goal)
            except Exception as exc:
                self.node.get_logger().error(
                    f"[NavBridge] Unhandled error executing goal {goal.goal_id}: {exc}"
                )
                self._publish_moving(False, goal.goal_id)
                term = self.core.complete_active_goal(
                    goal.goal_id, nav2_status="FAILED", dist_to_goal_m=None
                )
                if term is not None:
                    term["reason"] = "bridge_internal_exception"
                    self._publish_status(term)
            finally:
                self._goal_queue.task_done()

    def run(self) -> None:
        from rclpy.executors import MultiThreadedExecutor

        self.mqtt_client.connect_async(self.mqtt_host, self.mqtt_port, 60)
        self.mqtt_client.loop_start()
        self._worker_thread.start()

        executor = MultiThreadedExecutor(num_threads=2)
        executor.add_node(self.node)
        try:
            executor.spin()
        except KeyboardInterrupt:
            pass
        finally:
            self._stop_event.set()
            self._worker_thread.join(timeout=2.0)
            try:
                self.mqtt_client.loop_stop()
                self.mqtt_client.disconnect()
            except Exception:
                pass
            executor.shutdown()
            self.node.destroy_node()


def main(argv: Optional[list[str]] = None) -> None:
    import rclpy

    rclpy.init(args=argv)
    runtime = None
    try:
        runtime = AdamNavBridgeRuntime(argv=argv)
        runtime.run()
    finally:
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
