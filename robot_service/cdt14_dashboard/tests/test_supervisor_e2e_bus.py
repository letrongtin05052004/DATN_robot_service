"""In-process & real-rclpy end-to-end integration tests for Phase P2 (Claude P2 R2 PASS gate).

Tests:
1. Async multi-threaded bus delivering HEAL_ACK from a separate thread with 80 ms delay
   (verifies no single-thread deadlock, full AI acquire -> renew > 6s -> ESP SOFT HOLD ->
   RECOVER_BEGIN/AUTO_CLEAR/RECOVER_END -> READY -> AI resume -> E-STOP PAUSED_HUMAN).
2. clear_costmaps() == False halts recovery and escalates NEEDS_HUMAN (never sends AUTO_CLEAR).
3. Real ROS 2 message types (action_msgs/GoalStatusArray + geometry_msgs/PoseWithCovarianceStamped)
   and real rclpy MultiThreadedExecutor loopback smoke test (no Pi 5 required!).
"""

from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

import pytest

ROS2_SCRIPTS = Path(__file__).resolve().parents[2] / "ROS2" / "scripts"
if str(ROS2_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(ROS2_SCRIPTS))

from goal_lease_gate import GoalLeaseGate, RosLeaseRequester  # noqa: E402
from cdt14_dashboard.supervisor.config import SupervisorConfig  # noqa: E402
from cdt14_dashboard.supervisor.ros_port import SupervisorRosPort  # noqa: E402
from cdt14_dashboard.supervisor.runtime import SupervisorRuntime  # noqa: E402


class FakeClock:
    def __init__(self, t: float = 100.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


class FakeMsg:
    def __init__(self, data: str = "") -> None:
        self.data = data


class FakePublisher:
    def __init__(self, bus: "AsyncFakeRosBus", topic: str) -> None:
        self._bus = bus
        self._topic = topic

    def publish(self, msg: Any) -> None:
        self._bus.publish(self._topic, msg)


class AsyncFakeRosBus:
    """In-process pub/sub bus that delivers specified topics asynchronously from another thread."""

    def __init__(self, async_topics: set[str] | None = None, delay_s: float = 0.08) -> None:
        self.subs: dict[str, list[Callable[[Any], None]]] = {}
        self.sub_types: dict[str, Any] = {}
        self.last_msg: dict[str, Any] = {}
        self._async_topics = set(async_topics or set())
        self._delay_s = float(delay_s)

    def create_publisher(self, _msg_cls: Any, topic: str, _qos: Any = 10) -> FakePublisher:
        return FakePublisher(self, topic)

    def create_subscription(self, msg_cls: Any, topic: str, cb: Callable[[Any], None], _qos: Any = 10) -> None:
        self.sub_types[topic] = msg_cls
        self.subs.setdefault(topic, []).append(cb)
        if topic in self.last_msg:
            cb(self.last_msg[topic])

    def publish(self, topic: str, msg: Any) -> None:
        self.last_msg[topic] = msg
        cbs = list(self.subs.get(topic, []))
        if topic in self._async_topics:
            def _deliver() -> None:
                time.sleep(self._delay_s)
                for cb in cbs:
                    cb(msg)

            threading.Thread(target=_deliver, daemon=True).start()
        else:
            for cb in cbs:
                cb(msg)


class StubLiveRosBridge:
    def __init__(self, *, costmap_ok: bool = True) -> None:
        self.costmap_ok = costmap_ok

    def call_cancel_final_sync(self) -> bool:
        return True

    def clear_costmaps_sync(self) -> tuple[bool, str]:
        return self.costmap_ok, "ok" if self.costmap_ok else "failed"

    def request_nomotion_update_sync(self) -> bool:
        return True

    def cancel_nav2_goal(self) -> None:
        pass

    def publish_initial_pose(self, x: float, y: float, yaw: float) -> bool:
        return True


def test_e2e_async_thread_ack_lease_renew_recovery_ready_and_paused_human():
    clk = FakeClock(100.0)
    # Deliver /adam/heal/ack asynchronously from another thread with 80 ms delay!
    bus = AsyncFakeRosBus(async_topics={"/adam/heal/ack"}, delay_s=0.08)

    heal_ack_pub = bus.create_publisher(FakeMsg, "/adam/heal/ack")
    pi_cmds: list[dict[str, Any]] = []

    def _fake_pi_cmd_handler(msg: FakeMsg) -> None:
        cmd = json.loads(msg.data)
        pi_cmds.append(cmd)
        ep = "b1-0042" if cmd.get("epoch") in ("new", "") else cmd.get("epoch", "b1-0042")
        heal_ack_pub.publish(
            FakeMsg(json.dumps({"cmd_id": cmd.get("cmd_id"), "ok": True, "code": "OK", "epoch": ep}))
        )

    bus.create_subscription(FakeMsg, "/adam/heal/cmd", _fake_pi_cmd_handler)

    cfg = SupervisorConfig(enable=True, act=True, goal_lease_mode="enforce", restart_nav2=True, announce=False)
    rt = SupervisorRuntime(
        cfg,
        string_msg_cls=FakeMsg,
        ros_bridge=StubLiveRosBridge(costmap_ok=True),
        clock=clk,
        sleep_fn=lambda dt: clk.advance(dt),
    )
    rt.attach_ros(bus)
    rt.tick()

    req_pub = bus.create_publisher(FakeMsg, "/adam/goal_lease/req")
    ai_requester = RosLeaseRequester(lambda payload: req_pub.publish(FakeMsg(payload)), timeout_s=1.0)
    ai_gate = GoalLeaseGate("ai_nav_bridge", mode="enforce", request_fn=ai_requester.request, clock=clk)
    ai_resumed_goals: list[str] = []

    def _on_ai_lease_state(msg: FakeMsg) -> None:
        st = json.loads(msg.data)
        ai_requester.on_state_msg(st)
        ai_gate.on_lease_state(st)
        ready_ep = st.get("ready_epoch")
        if ready_ep and st.get("owner") == "ai_nav_bridge":
            assert ai_gate.check_ready_resume(str(ready_ep)) == (False, "CONVERSATION_INACTIVE", None)
            ok_r, _code_r, snap = ai_gate.check_ready_resume(
                str(ready_ep), conv_active=True, vision_persons=1, vision_age_s=1.0
            )
            if ok_r and snap is not None:
                ai_resumed_goals.append(str(snap["goal_id"]))

    bus.create_subscription(FakeMsg, "/adam/goal_lease/state", _on_ai_lease_state)

    # 1. AI acquires lease -> GRANTED
    assert ai_gate.acquire_for_goal("goal-ai-1", "P_KHOA") == (True, "GRANTED")

    # 2. Periodic renew keeps lease alive past 6s
    for _ in range(4):
        clk.advance(2.0)
        ok_ren, _ = ai_gate.renew_active()
        assert ok_ren is True
        rt.tick()
    assert rt.lease_mgr.snapshot()["state"] == "ACTIVE"

    # 3. Pi reports ESP SOFT HOLD -> Supervisor runs async RECOVER_BEGIN -> AUTO_CLEAR -> RECOVER_END -> READY -> AI resumes!
    heal_pub = bus.create_publisher(FakeMsg, "/adam/heal/status")
    heal_pub.publish(
        FakeMsg(json.dumps({"heal_state": "HOLD", "recovery_epoch": "b1-0042", "esp": {"fault": 1, "class": "SOFT"}}))
    )
    out = rt.tick()
    assert out is not None and out.action == "esp_recovered"
    assert ai_resumed_goals == ["goal-ai-1"]
    assert [c["cmd"] for c in pi_cmds] == ["RECOVER_BEGIN", "AUTO_CLEAR", "RECOVER_END"]

    # 4. Human E-STOP -> PAUSED_HUMAN, MUST NOT auto-resume!
    heal_pub.publish(FakeMsg(json.dumps({"heal_state": "NORMAL", "manual_estop": True, "esp": {"fault": 0}})))
    assert rt.lease_mgr.snapshot()["state"] == "PAUSED_HUMAN"
    rt.lease_mgr.mark_ready_for_resume("b1-0099")
    rt.publish_lease_state()
    assert ai_resumed_goals == ["goal-ai-1"]


def test_clear_costmaps_failure_halts_esp_ladder_and_never_sends_auto_clear():
    clk = FakeClock(100.0)
    bus = AsyncFakeRosBus(async_topics={"/adam/heal/ack"}, delay_s=0.02)
    heal_ack_pub = bus.create_publisher(FakeMsg, "/adam/heal/ack")
    pi_cmds: list[dict[str, Any]] = []

    def _fake_pi(msg: FakeMsg) -> None:
        cmd = json.loads(msg.data)
        pi_cmds.append(cmd)
        heal_ack_pub.publish(
            FakeMsg(json.dumps({"cmd_id": cmd.get("cmd_id"), "ok": True, "code": "OK", "epoch": "b1-0050"}))
        )

    bus.create_subscription(FakeMsg, "/adam/heal/cmd", _fake_pi)
    cfg = SupervisorConfig(enable=True, act=True)
    rt = SupervisorRuntime(
        cfg,
        string_msg_cls=FakeMsg,
        ros_bridge=StubLiveRosBridge(costmap_ok=False),
        clock=clk,
    )
    rt.attach_ros(bus)
    bus.create_publisher(FakeMsg, "/adam/heal/status").publish(
        FakeMsg(json.dumps({"heal_state": "HOLD", "recovery_epoch": "b1-0050", "esp": {"fault": 1, "class": "SOFT"}}))
    )
    out = rt.tick()
    assert out is not None and out.fsm_state == "NEEDS_HUMAN"
    verbs = [c["cmd"] for c in pi_cmds]
    assert "AUTO_CLEAR" not in verbs
    assert verbs == ["RECOVER_BEGIN", "RECOVER_END"]


def test_ros_port_restart_unit_sends_periodic_recover_extend_while_restarting():
    extends = 0

    def _slow_systemctl(cmd, **kwargs):
        time.sleep(0.18)
        return type("Res", (), {"returncode": 0})()

    def _inc():
        nonlocal extends
        extends += 1

    port = SupervisorRosPort(subprocess_runner=_slow_systemctl)
    ok = port._restart_unit("adam-nav2.service", on_tick_extend=_inc, extend_interval_s=0.05)
    assert ok is True
    assert extends >= 3


def test_real_rclpy_message_types_and_multithreaded_esp_soft_loopback():
    """Real rclpy loopback smoke test on Laptop (no Pi required): verifies exact ROS msg types + async ACK."""
    rclpy = pytest.importorskip("rclpy")
    from action_msgs.msg import GoalStatus, GoalStatusArray
    from geometry_msgs.msg import PoseWithCovarianceStamped
    from rclpy.executors import MultiThreadedExecutor
    from std_msgs.msg import String

    owns = False
    if not rclpy.ok():
        rclpy.init()
        owns = True

    cfg = SupervisorConfig(enable=True, act=True, goal_lease_mode="enforce", announce=False)
    sup_node = rclpy.create_node("test_adam_sup_loopback")
    fake_pi = rclpy.create_node("test_fake_pi_loopback")

    rt = SupervisorRuntime(
        cfg,
        ros_node=sup_node,
        string_msg_cls=String,
        ros_bridge=StubLiveRosBridge(costmap_ok=True),
    )
    rt.attach_ros(sup_node)

    # Real GoalStatusArray (ABORTED=6) & PoseWithCovarianceStamped parsing
    gsa = GoalStatusArray()
    gs = GoalStatus()
    gs.status = 6
    gsa.status_list = [gs]
    rt._on_nav_action_status(gsa)
    assert rt.latest_nav["state"] == "ABORTED"
    rt.latest_nav["state"] = "MOVING"

    amcl = PoseWithCovarianceStamped()
    amcl.pose.covariance[0] = 0.42
    amcl.pose.covariance[7] = 0.11
    rt._on_amcl_pose(amcl)
    assert abs(rt.latest_amcl_cov_var - 0.42) < 1e-6
    rt.latest_amcl_cov_var = 0.02

    # Fake Pi node responds asynchronously over real ROS 2 DDS!
    from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy

    tl_qos = QoSProfile(
        depth=1,
        reliability=ReliabilityPolicy.RELIABLE,
        durability=DurabilityPolicy.TRANSIENT_LOCAL,
    )
    pi_cmds: list[dict[str, Any]] = []
    ack_pub = fake_pi.create_publisher(String, "/adam/heal/ack", 10)
    status_pub = fake_pi.create_publisher(String, "/adam/heal/status", tl_qos)

    def _on_cmd(msg: String) -> None:
        cmd = json.loads(msg.data)
        pi_cmds.append(cmd)
        ack_pub.publish(
            String(data=json.dumps({"cmd_id": cmd.get("cmd_id"), "ok": True, "code": "OK", "epoch": "b1-0077"}))
        )

    fake_pi.create_subscription(String, "/adam/heal/cmd", _on_cmd, 10)

    executor = MultiThreadedExecutor(num_threads=2)
    executor.add_node(sup_node)
    executor.add_node(fake_pi)
    spin_t = threading.Thread(target=executor.spin, daemon=True)
    spin_t.start()
    try:
        time.sleep(0.25)  # DDS discovery
        status_pub.publish(
            String(data=json.dumps({"heal_state": "HOLD", "recovery_epoch": "b1-0077", "esp": {"fault": 1, "class": "SOFT"}}))
        )
        deadline = time.monotonic() + 2.0
        while rt.latest_heal.get("heal_state") != "HOLD" and time.monotonic() < deadline:
            time.sleep(0.05)
        assert rt.latest_heal.get("heal_state") == "HOLD"

        out = rt.tick()
        assert out is not None and out.action == "esp_recovered"
        assert [c["cmd"] for c in pi_cmds] == ["RECOVER_BEGIN", "AUTO_CLEAR", "RECOVER_END"]
    finally:
        executor.shutdown()
        spin_t.join(timeout=1.5)
        sup_node.destroy_node()
        fake_pi.destroy_node()
        if owns and rclpy.ok():
            rclpy.shutdown()
