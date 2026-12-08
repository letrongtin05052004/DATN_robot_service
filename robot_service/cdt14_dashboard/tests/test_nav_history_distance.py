"""Tests verifying nav_history records traveled distance `traveled_m` for v = s/t checks."""

from __future__ import annotations

import asyncio
from pathlib import Path
import threading

import pytest

from cdt14_dashboard.audit import AuditLogger
from cdt14_dashboard.hybrid_goto import HybridGotoCoordinator
from cdt14_dashboard.mock import MockRobotBackend
from cdt14_dashboard.state import StateStore


class _FakeRos:
    def __init__(self, poses: list[tuple[float, float]]):
        self._poses = list(poses)
        self._idx = 0
        self.final_canceled = False

    def wait_for_nav2_server(self, timeout_s: float) -> bool:
        return True

    def get_map_pose(self):
        x, y = self._poses[min(self._idx, len(self._poses) - 1)]
        return (x, y, 0.0, "tf", [0.001, 0.001])

    def get_odom_vel(self):
        return (0.0, 0.0)

    def send_nav2_goal(self, tx, ty, tyaw, cancel_ev, on_feedback=None):
        for i in range(1, len(self._poses)):
            self._idx = i
            if on_feedback:
                on_feedback(max(0.0, 3.0 - i * 0.5), 0)
        return "SUCCEEDED"

    def publish_final_goal(self, tx, ty, tyaw):
        pass

    def cancel_nav2_goal(self):
        pass

    def cancel_final_sync(self):
        self.final_canceled = True


def test_hybrid_goto_records_traveled_m_in_history_and_event():
    state = StateStore()
    # 5 steps of 0.5m along +x => 2.50 m total
    ros = _FakeRos([(0.0, 0.0), (0.5, 0.0), (1.0, 0.0), (1.5, 0.0), (2.0, 0.0), (2.5, 0.0)])
    events: list[dict] = []
    t = 100.0

    def _clock():
        nonlocal t
        t += 1.0
        return t

    ctrl = HybridGotoCoordinator(
        ros,
        state,
        on_log=lambda src, lv, msg: None,
        on_nav_result=lambda ev: events.append(ev),
        clock=_clock,
        sleep_fn=lambda s: None,
    )

    # Trigger final DONE immediately when publish_final_goal runs
    def _pub_final(tx, ty, tyaw):
        ctrl.on_final_status({"status": "DONE"})

    ros.publish_final_goal = _pub_final

    ctrl.start_goto("X03.08", [2.5, 0.0, 0.0])
    ctrl._worker.join(timeout=3.0)

    assert len(ctrl.history) == 1
    entry = ctrl.history[0]
    assert entry["goal"] == "X03.08"
    assert entry["result"] == "SUCCEEDED"
    assert entry["traveled_m"] == pytest.approx(2.50, abs=0.01)
    assert events[-1]["traveled_m"] == pytest.approx(2.50, abs=0.01)


def test_hybrid_goto_external_trip_and_cancel_record_traveled_m():
    state = StateStore()
    ros = _FakeRos([(0.0, 0.0)])
    events: list[dict] = []
    ctrl = HybridGotoCoordinator(
        ros,
        state,
        on_log=lambda src, lv, msg: None,
        on_nav_result=lambda ev: events.append(ev),
        sleep_fn=lambda s: None,
    )
    ctrl.record_external_trip("[AI] X03.10", "SUCCEEDED", 12.5, 2.4, 0.5, traveled_m=5.123)
    assert ctrl.history[0]["traveled_m"] == pytest.approx(5.12)
    assert events[-1]["traveled_m"] == pytest.approx(5.12)

    # Cancel records partial traveled_m and elapsed_s
    ctrl._active_goal = {"name": "X03.07", "pose": [1.0, 0.0, 0.0]}
    state.update_section("nav", {"goal": "X03.07", "traveled_m": 1.85, "elapsed_s": 4.2})
    ctrl.cancel("operator")
    assert ctrl.history[0]["result"] == "CANCELED"
    assert ctrl.history[0]["traveled_m"] == pytest.approx(1.85)
    assert ctrl.history[0]["elapsed_s"] == pytest.approx(4.2)


def test_mock_backend_records_traveled_m_in_nav_history(tmp_path: Path):
    state = StateStore()
    mb = MockRobotBackend(state, AuditLogger(tmp_path / "audit.jsonl"))
    asyncio.run(mb.goto(pose=[state.pose["x"] + 1.0, state.pose["y"], 0.0]))
    for _ in range(100):
        mb.step_physics(0.1)
        if state.nav["state"] == "SUCCEEDED":
            break
    assert state.nav["state"] == "SUCCEEDED"
    assert len(mb.nav_history) >= 1
    assert mb.nav_history[0]["traveled_m"] > 0.8


def test_dashboard_html_has_distance_column():
    html = (Path(__file__).resolve().parents[1] / "static" / "index.html").read_text(encoding="utf-8")
    assert '<th class="r">s (m)</th>' in html
    assert '<td colspan="5" class="dim3">chưa có</td>' in html
