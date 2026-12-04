"""Live ROS 2 runtime for `adam-supervisor.service` (production & in-process testable).

Wires:
- `GoalLeaseManager` <-> `/adam/goal_lease/req` & `/adam/goal_lease/state` (TRANSIENT_LOCAL)
- `RecoveryCoordinator` + `SupervisorRosPort` <-> `/adam/heal/cmd`, `/adam/heal/ack`,
  `/adam/heal/status`, `/navigate_to_pose/_action/status`, `/amcl_pose`, `/adam/final_status`,
  `/adam/supervisor/request`, `/adam/supervisor/ack`, `/adam/supervisor/status`
- `Announcer` -> AI ADAM `POST /internal/tts`
"""

from __future__ import annotations

import json
import time
from typing import Any, Callable

from .announcer import Announcer
from .config import SupervisorConfig
from .goal_lease import GoalLeaseManager
from .recovery_coordinator import RecoveryCoordinator, RecoveryOutcome
from .ros_port import SupervisorRosPort
from .shadow_supervisor import ShadowSupervisor


class _StringMsg:
    """Minimal fallback msg wrapper when running with an in-process fake ROS bus (no rclpy)."""

    def __init__(self, data: str = "") -> None:
        self.data = data


class SupervisorRuntime:
    """Production Tier-2 Supervisor runtime binding ROS 2 topics to Lease + RecoveryCoordinator."""

    def __init__(
        self,
        config: SupervisorConfig,
        *,
        ros_node: Any = None,
        string_msg_cls: Any = None,
        ros_bridge: Any = None,
        port: SupervisorRosPort | None = None,
        tts_sender: Callable[[str], bool] | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep_fn: Callable[[float], None] = time.sleep,
        on_log: Callable[[str, str, str], None] | None = None,
    ) -> None:
        self.config = config
        self._clock = clock
        self._on_log = on_log
        self._node = ros_node
        self._owns_rclpy = False
        self._String = string_msg_cls or _StringMsg

        self.lease_mgr = GoalLeaseManager(clock=clock)
        self.announcer = Announcer(
            tts_sender or (lambda _txt: False),
            clock=clock,
            enabled=config.announce,
        )
        self.port = port or SupervisorRosPort(pi_host=config.mqtt_host, ros_bridge=ros_bridge)
        self.shadow = ShadowSupervisor(config, on_log=on_log, clock=clock)
        import os as _os

        metrics_path = _os.getenv("ADAM_HEAL_METRICS_PATH", "").strip() or None
        self.coordinator = RecoveryCoordinator(
            config,
            self.lease_mgr,
            self.announcer,
            self.port,
            clock=clock,
            sleep_fn=sleep_fn,
            on_log=on_log,
            metrics_path=metrics_path,
        )

        # Latest observed telemetry
        self.mode: str = "AUTO"
        self.latest_heal: dict[str, Any] = {"heal_state": "UNKNOWN", "esp": {"fault": 0}}
        self.latest_nav: dict[str, Any] = {"state": "IDLE", "stack_state": "active"}
        self.latest_amcl_cov_var: float | None = None
        self.latest_final_failed: bool = False
        self.latest_final_pos_err_m: float = 0.0
        self.audio_speaking: bool = False
        self.moving: bool = False
        self.final_active: bool = False
        self._last_heartbeat_pub: float = -1e9

        self._pub_heal_cmd: Any = None
        self._pub_lease_state: Any = None
        self._pub_sup_status: Any = None
        self._pub_sup_ack: Any = None
        self.wired_topics: list[str] = []

    def attach_ros(self, node: Any | None = None) -> None:
        """Bind all production ROS 2 publishers and subscriptions onto `node` (or create rclpy node)."""
        if node is not None:
            self._node = node
        if self._node is None:
            import rclpy
            from std_msgs.msg import String as RosString

            if not rclpy.ok():
                rclpy.init()
                self._owns_rclpy = True
            self._node = rclpy.create_node("adam_supervisor")
            self._String = RosString

        try:
            from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy

            tl_qos: Any = QoSProfile(
                depth=1,
                reliability=ReliabilityPolicy.RELIABLE,
                durability=DurabilityPolicy.TRANSIENT_LOCAL,
            )
        except Exception:
            tl_qos = 10

        # Use real ROS 2 message types when available (Claude P2 R2 #1)
        nav_status_cls: Any = self._String
        amcl_pose_cls: Any = self._String
        try:
            from action_msgs.msg import GoalStatusArray
            from geometry_msgs.msg import PoseWithCovarianceStamped

            nav_status_cls = GoalStatusArray
            amcl_pose_cls = PoseWithCovarianceStamped
        except Exception:
            pass

        n = self._node
        self._pub_heal_cmd = n.create_publisher(self._String, "/adam/heal/cmd", 10)
        self._pub_lease_state = n.create_publisher(self._String, "/adam/goal_lease/state", tl_qos)
        self._pub_sup_status = n.create_publisher(self._String, "/adam/supervisor/status", tl_qos)
        self._pub_sup_ack = n.create_publisher(self._String, "/adam/supervisor/ack", 10)
        self.port._pub_heal_cmd = self._pub_heal_cmd
        self.port._string_msg_cls = self._String

        n.create_subscription(self._String, "/adam/heal/status", self._on_heal_status, tl_qos)
        n.create_subscription(self._String, "/adam/heal/ack", self._on_heal_ack, 10)
        n.create_subscription(self._String, "/adam/goal_lease/req", self._on_lease_req, 10)
        n.create_subscription(self._String, "/adam/supervisor/request", self._on_sup_request, 10)
        n.create_subscription(self._String, "/adam/final_status", self._on_final_status, 10)
        n.create_subscription(nav_status_cls, "/navigate_to_pose/_action/status", self._on_nav_action_status, 10)
        n.create_subscription(amcl_pose_cls, "/amcl_pose", self._on_amcl_pose, 10)

        self.wired_topics = [
            "/adam/heal/cmd",
            "/adam/goal_lease/state",
            "/adam/supervisor/status",
            "/adam/supervisor/ack",
            "/adam/heal/status",
            "/adam/heal/ack",
            "/adam/goal_lease/req",
            "/adam/supervisor/request",
            "/adam/final_status",
            "/navigate_to_pose/_action/status",
            "/amcl_pose",
        ]

    def _pub_json(self, pub: Any, payload: dict[str, Any]) -> None:
        if pub is None:
            return
        msg = self._String()
        msg.data = json.dumps(payload, separators=(",", ":"))
        pub.publish(msg)

    def publish_lease_state(self, extra: dict[str, Any] | None = None) -> None:
        snap = self.lease_mgr.snapshot()
        payload: dict[str, Any] = dict(snap) if snap is not None else {"state": "NONE"}
        payload["supervisor_alive"] = True
        if extra:
            payload.update(extra)
        self._pub_json(self._pub_lease_state, payload)

    def _on_heal_status(self, msg: Any) -> None:
        try:
            d = json.loads(str(msg.data))
            if isinstance(d, dict):
                self.latest_heal = d
                if bool(d.get("manual_estop", False)):
                    # Human E-STOP mid-trip -> PAUSED_HUMAN (never auto-resumes!)
                    self.lease_mgr.pause_human()
                    self.publish_lease_state()
        except Exception:
            pass

    def _on_heal_ack(self, msg: Any) -> None:
        try:
            d = json.loads(str(msg.data))
            if isinstance(d, dict):
                self.port.on_heal_ack(d)
        except Exception:
            pass

    def _on_lease_req(self, msg: Any) -> None:
        try:
            req = json.loads(str(msg.data))
        except Exception:
            return
        if not isinstance(req, dict):
            return
        resp = self.lease_mgr.handle_request(req)
        self.publish_lease_state(
            extra={
                "req_id": resp["req_id"],
                "ok": resp["ok"],
                "code": resp["code"],
                "lease": resp["lease"],
                "preempted": resp.get("preempted"),
            }
        )

    def _on_sup_request(self, msg: Any) -> None:
        try:
            req = json.loads(str(msg.data))
        except Exception:
            return
        if not isinstance(req, dict):
            return
        req_id = str(req.get("req_id", ""))
        action = str(req.get("action", ""))
        if action == "full_recovery":
            self.port.cancel_final()
            cm_ok = self.port.clear_costmaps()
            amcl_ok = self.port.amcl_nomotion_x3()
            self._pub_json(
                self._pub_sup_ack,
                {
                    "req_id": req_id,
                    "ok": True,
                    "warn": not (cm_ok and amcl_ok),
                    "msg": f"Supervisor recovery: costmap={cm_ok}, amcl={amcl_ok}",
                },
            )
        else:
            self._pub_json(self._pub_sup_ack, {"req_id": req_id, "ok": False, "msg": f"unknown:{action}"})

    def _on_final_status(self, msg: Any) -> None:
        try:
            d = json.loads(str(msg.data))
            if isinstance(d, dict):
                st = str(d.get("status", ""))
                self.latest_final_failed = st == "FAIL"
                self.final_active = st == "ACTIVE"
                self.latest_final_pos_err_m = float(d.get("dist_m", 0.0) or 0.0)
        except Exception:
            pass

    def _on_nav_action_status(self, msg: Any) -> None:
        try:
            # Real action_msgs/msg/GoalStatusArray: status == 6 is STATUS_ABORTED, 4 is SUCCEEDED, 2 is EXECUTING
            status_list = getattr(msg, "status_list", None)
            if status_list is not None:
                if len(status_list) == 0:
                    return
                code = int(getattr(status_list[-1], "status", 0))
                if code == 6:
                    self.latest_nav["state"] = "ABORTED"
                elif code == 4:
                    self.latest_nav["state"] = "SUCCEEDED"
                elif code in (1, 2):
                    self.latest_nav["state"] = "MOVING"
                elif code == 5:
                    self.latest_nav["state"] = "CANCELED"
                return
            raw = getattr(msg, "data", None)
            if isinstance(raw, str):
                d = json.loads(raw)
                if isinstance(d, dict) and "state" in d:
                    self.latest_nav["state"] = str(d["state"])
        except Exception:
            pass

    def _on_amcl_pose(self, msg: Any) -> None:
        try:
            pose_cov = getattr(msg, "pose", None)
            if pose_cov is not None and hasattr(pose_cov, "covariance"):
                cov = pose_cov.covariance
                cov_var = max(float(cov[0]), float(cov[7]))
                self.latest_amcl_cov_var = cov_var
                self.port.set_amcl_cov_var(cov_var)
                return
            raw = getattr(msg, "data", None)
            if isinstance(raw, str):
                d = json.loads(raw)
                if isinstance(d, dict) and "max_cov_var" in d:
                    cov_var = float(d["max_cov_var"])
                    self.latest_amcl_cov_var = cov_var
                    self.port.set_amcl_cov_var(cov_var)
        except Exception:
            pass

    def attach_default_ros_bridge(self) -> Any:
        """Create an independent RosBridge instance for live service calls (cancel_final/costmaps/AMCL/initialpose)."""
        from ..ros_node import RosBridge
        from ..state import StateStore

        bridge = RosBridge(
            StateStore(empty_defaults=True),
            read_only=False,
            recovery_only=True,
            node_name="adam_supervisor_gw",
            on_log=self._on_log,
        )
        bridge.start()
        self.port._ros_bridge = bridge
        self._owned_bridge = bridge
        return bridge

    def tick(self) -> RecoveryOutcome | None:
        now = float(self._clock())
        if (now - self._last_heartbeat_pub) >= 1.0:
            self._last_heartbeat_pub = now
            self.publish_lease_state()
            self._pub_json(
                self._pub_sup_status,
                {
                    "mode": "ACT" if self.config.act else "SHADOW",
                    "fsm_state": self.coordinator.fsm_state,
                    "lease": self.lease_mgr.snapshot(),
                    "ts_mono": round(now, 2),
                },
            )

        if not self.config.act:
            self.shadow.evaluate(heal=self.latest_heal, nav=self.latest_nav, mode=self.mode)
            return None

        prev_ready = (self.lease_mgr.snapshot() or {}).get("ready_epoch")
        out = self.coordinator.step(
            mode=self.mode,
            heal=self.latest_heal,
            nav=self.latest_nav,
            moving=self.moving,
            final_active=self.final_active,
            audio_speaking=self.audio_speaking,
            amcl_max_cov_var=self.latest_amcl_cov_var,
            final_failed=self.latest_final_failed,
            final_pos_err_m=self.latest_final_pos_err_m,
        )
        new_ready = (self.lease_mgr.snapshot() or {}).get("ready_epoch")
        if new_ready and new_ready != prev_ready:
            self.publish_lease_state()
        return out

    def shutdown(self) -> None:
        owned_bridge = getattr(self, "_owned_bridge", None)
        if owned_bridge is not None:
            try:
                owned_bridge.stop()
            except Exception:
                pass
        if self._owns_rclpy and self._node is not None:
            try:
                import rclpy

                self._node.destroy_node()
                if rclpy.ok():
                    rclpy.shutdown()
            except Exception:
                pass
