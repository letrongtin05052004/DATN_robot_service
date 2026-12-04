"""Real ROS 2 + MQTT + systemd adapter implementing `RecoveryPort` for `adam-supervisor.service`.

Subscribes to:
- `/navigate_to_pose/_action/status` (Nav2 ABORTED)
- `/amcl_pose` (per-axis covariance `max(cov_xx, cov_yy)`)
- `/adam/final_status` (FinalPoseController DONE/FAIL)
- `/adam/heal/status` & `/adam/heal/ack` (Pi 5 Tier-1 state & command ACKs)
- `/adam/goal_lease/req` (Single Goal Lease requests -> publishes `/adam/goal_lease/state` TRANSIENT_LOCAL)
- `/adam/supervisor/request` (delegated Dashboard recovery/ACK requests when ADAM_SUPERVISOR_ACT=true)

Systemd note: restarting `adam-nav2.service` / `adam-base.service` runs via
`sudo -n systemctl restart <unit>` (restricted sudoers rule allowing ONLY those 2 units).
"""

from __future__ import annotations

import json
import subprocess
import time
from typing import Any, Callable

from ..ros_node import HealAckWaiter


class SupervisorRosPort:
    """Thin IO adapter connecting RecoveryCoordinator to live ROS 2 / systemd / AI TTS."""

    ALLOWED_RESTART_UNITS = frozenset({"adam-nav2.service", "adam-base.service"})

    def __init__(
        self,
        *,
        pi_host: str = "100.76.109.87",
        subprocess_runner: Callable[..., Any] = subprocess.run,
        ros_bridge: Any = None,
    ) -> None:
        self.pi_host = pi_host
        self._run = subprocess_runner
        self._ros_bridge = ros_bridge
        self._ack_waiter = HealAckWaiter()
        self._pub_heal_cmd: Any = None
        self._string_msg_cls: Any = None
        self._latest_amcl_cov_var: float | None = None

    def set_amcl_cov_var(self, cov_var: float | None) -> None:
        self._latest_amcl_cov_var = cov_var

    def on_heal_ack(self, ack: dict[str, Any]) -> None:
        self._ack_waiter.on_ack(ack)

    def send_heal_cmd(self, cmd_obj: dict[str, Any]) -> dict[str, Any]:
        cmd_id = str(cmd_obj.get("cmd_id", ""))
        if self._pub_heal_cmd is None:
            return {"cmd_id": cmd_id, "ok": False, "code": "BRIDGE_UNAVAILABLE", "epoch": ""}
        msg_cls = self._string_msg_cls
        if msg_cls is None:
            from std_msgs.msg import String as msg_cls

        payload = json.dumps(cmd_obj, separators=(",", ":"))

        def _send() -> bool:
            msg = msg_cls()
            msg.data = payload
            self._pub_heal_cmd.publish(msg)
            return True

        return self._ack_waiter.send_and_wait(cmd_id, _send, retries=3, retry_interval_s=1.0)

    def cancel_nav2(self) -> bool:
        if self._ros_bridge is not None and hasattr(self._ros_bridge, "cancel_nav2_goal"):
            self._ros_bridge.cancel_nav2_goal()
            return True
        return False

    def cancel_final(self) -> bool:
        if self._ros_bridge is not None and hasattr(self._ros_bridge, "call_cancel_final_sync"):
            return bool(self._ros_bridge.call_cancel_final_sync())
        return False

    def clear_costmaps(self) -> bool:
        if self._ros_bridge is not None and hasattr(self._ros_bridge, "clear_costmaps_sync"):
            ok, _ = self._ros_bridge.clear_costmaps_sync()
            return bool(ok)
        return False

    def amcl_nomotion_x3(self) -> bool:
        if self._ros_bridge is None or not hasattr(self._ros_bridge, "request_nomotion_update_sync"):
            return False
        ok = False
        for _ in range(3):
            if self._ros_bridge.request_nomotion_update_sync():
                ok = True
            time.sleep(0.12)
        return ok

    def get_amcl_max_cov_var(self) -> float | None:
        return self._latest_amcl_cov_var

    def vpr_reinit(self) -> tuple[bool, float, float]:
        # Explicitly gated off until VPR is fixed (Design Doc §6.4 / B10)
        return False, 0.0, 0.0

    def retry_final_pose(self) -> bool:
        return False

    def _restart_unit(
        self,
        unit: str,
        on_tick_extend: Callable[[], None] | None = None,
        *,
        extend_interval_s: float = 5.0,
    ) -> bool:
        if unit not in self.ALLOWED_RESTART_UNITS:
            return False
        import threading

        result_box: dict[str, bool] = {"ok": False}

        def _worker() -> None:
            try:
                res = self._run(
                    ["sudo", "-n", "systemctl", "restart", unit],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=25.0,
                    check=False,
                )
                result_box["ok"] = getattr(res, "returncode", 1) == 0
            except Exception:
                result_box["ok"] = False

        t = threading.Thread(target=_worker, name=f"adam-restart-{unit}", daemon=True)
        t.start()
        while t.is_alive():
            if on_tick_extend is not None:
                on_tick_extend()
            t.join(timeout=max(0.05, float(extend_interval_s)))
        if on_tick_extend is not None:
            on_tick_extend()
        return result_box["ok"]

    def restart_nav2(self, on_tick_extend: Callable[[], None] | None = None) -> bool:
        return self._restart_unit("adam-nav2.service", on_tick_extend=on_tick_extend)

    def publish_initial_pose(self, pose: tuple[float, float, float]) -> bool:
        if self._ros_bridge is not None and hasattr(self._ros_bridge, "publish_initial_pose"):
            return bool(self._ros_bridge.publish_initial_pose(pose[0], pose[1], pose[2]))
        return False

    def restart_adam_base(self) -> bool:
        return self._restart_unit("adam-base.service")

    def ping_pi(self) -> bool:
        try:
            res = self._run(
                ["ping", "-c", "1", "-W", "2", self.pi_host],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3.0,
                check=False,
            )
            return getattr(res, "returncode", 1) == 0
        except Exception:
            return False
