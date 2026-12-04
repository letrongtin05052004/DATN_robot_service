from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

ROS2_SCRIPTS = Path(__file__).resolve().parents[2] / "ROS2" / "scripts"
if str(ROS2_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(ROS2_SCRIPTS))

from goal_lease_gate import GoalLeaseGate  # noqa: E402
from cdt14_dashboard.hybrid_goto import HybridGotoCoordinator  # noqa: E402
from cdt14_dashboard.state import StateStore  # noqa: E402
from cdt14_dashboard.supervisor.goal_lease import GoalLeaseManager, OWNER_AI, OWNER_DASHBOARD  # noqa: E402


class FakeClock:
    def __init__(self, t: float = 100.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


class StubRosPort:
    def __init__(self) -> None:
        self.sent_goals: list[tuple[float, float, float]] = []

    def wait_for_nav2_server(self, timeout_s: float) -> bool:
        return True

    def send_nav2_goal(self, tx, ty, tyaw, cancel_ev, on_feedback=None) -> str:
        self.sent_goals.append((tx, ty, tyaw))
        return "CANCELED" if cancel_ev.is_set() else "SUCCEEDED"

    def cancel_nav2_goal(self) -> None:
        pass

    def publish_final_goal(self, tx, ty, tyaw) -> None:
        pass

    def cancel_final_sync(self) -> bool:
        return True

    def get_odom_vel(self) -> tuple[float, float]:
        return 0.0, 0.0

    def get_map_pose(self):
        return 0.0, 0.0, 0.0, "amcl", [0.01, 0.01]


def test_simultaneous_dashboard_and_ai_in_enforce_dashboard_wins_and_ai_preempted():
    clk = FakeClock(100.0)
    mgr = GoalLeaseManager(clock=clk)

    gate_ai = GoalLeaseGate(OWNER_AI, mode="enforce", request_fn=mgr.handle_request, clock=clk)
    gate_dash = GoalLeaseGate(OWNER_DASHBOARD, mode="enforce", request_fn=mgr.handle_request, clock=clk)
    gate_ai.mark_supervisor_alive()
    gate_dash.mark_supervisor_alive()

    ok_ai, code_ai = gate_ai.acquire_for_goal("g-ai", "P_KHOA")
    assert ok_ai is True and code_ai == "GRANTED"

    # Dashboard submits -> Dashboard wins, AI is PREEMPTED
    ok_d, code_d = gate_dash.acquire_for_goal("g-dash", "P_H01")
    assert ok_d is True and code_d == "GRANTED"
    assert mgr.snapshot()["owner"] == OWNER_DASHBOARD

    # AI tries to override Dashboard -> DENIED in enforce mode
    ok_ai2, code_ai2 = gate_ai.acquire_for_goal("g-ai-2", "P_KHOA")
    assert ok_ai2 is False and code_ai2 == "DASHBOARD_HOLDS_LEASE"


def test_enforce_fails_closed_when_supervisor_silent_while_advisory_allows():
    clk = FakeClock(100.0)
    gate_enf = GoalLeaseGate(OWNER_AI, mode="enforce", request_fn=lambda r: None, clock=clk)
    gate_adv = GoalLeaseGate(OWNER_AI, mode="advisory", request_fn=lambda r: None, clock=clk)

    gate_enf.mark_supervisor_alive()
    gate_adv.mark_supervisor_alive()
    clk.advance(6.0)  # > 5.0s silence

    assert gate_enf.acquire_for_goal("g1", "P1") == (False, "SUPERVISOR_UNAVAILABLE")
    assert gate_adv.acquire_for_goal("g1", "P1") == (True, "ADVISORY_SUPERVISOR_SILENT")


def test_hybrid_goto_paused_human_never_auto_resumes_but_paused_recovery_resumes():
    clk = FakeClock(100.0)
    mgr = GoalLeaseManager(clock=clk)
    gate = GoalLeaseGate(OWNER_DASHBOARD, mode="enforce", request_fn=mgr.handle_request, clock=clk)
    gate.mark_supervisor_alive()

    ros_port = StubRosPort()
    coord = HybridGotoCoordinator(ros_port, StateStore(clock=clk), lease_gate=gate, sleep_fn=lambda _: None, clock=clk)

    coord.start_goto("P_KHOA", [1.0, 2.0, 0.5])
    # Human E-STOP -> PAUSED_HUMAN
    coord.cancel("estop")
    gate.on_lease_state(mgr.snapshot())
    mgr.mark_ready_for_resume("b1-0001")
    gate.on_lease_state(mgr.snapshot())
    assert coord.on_recovery_ready("b1-0001") is None  # MUST NOT auto-resume PAUSED_HUMAN!

    # Fresh goal -> PAUSED_RECOVERY -> READY(b1-0002) -> auto-resumes!
    coord.start_goto("P_KHOA", [1.0, 2.0, 0.5])
    mgr.pause_recovery("b1-0002")
    mgr.mark_ready_for_resume("b1-0002")
    gate.on_lease_state(mgr.snapshot())
    resumed = coord.on_recovery_ready("b1-0002")
    assert resumed is not None and resumed["goal"] == "P_KHOA"
