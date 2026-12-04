from __future__ import annotations

import json

from robot_service.cdt14_dashboard.supervisor.announcer import Announcer
from robot_service.cdt14_dashboard.supervisor.config import SupervisorConfig
from robot_service.cdt14_dashboard.supervisor.goal_lease import GoalLeaseManager, OWNER_AI
from robot_service.cdt14_dashboard.supervisor.recovery_coordinator import RecoveryCoordinator
from robot_service.tools.self_healing_metrics import (
    compute_metrics,
    format_markdown_table,
    parse_jsonl_records,
)


class _FakeClock:
    def __init__(self, t: float = 100.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


class _FakePort:
    def __init__(self, clock: _FakeClock, *, auto_clear_ok: bool = True, auto_clear_code: str = "OK", clear_dt: float = 4.0) -> None:
        self._clk = clock
        self._ep = 0
        self.auto_clear_ok = auto_clear_ok
        self.auto_clear_code = auto_clear_code
        self.clear_dt = clear_dt

    def send_heal_cmd(self, cmd_obj):
        cmd = cmd_obj.get("cmd")
        if cmd == "RECOVER_BEGIN":
            ep_arg = str(cmd_obj.get("epoch", ""))
            if ep_arg == "new" or not ep_arg:
                self._ep += 1
                return {"ok": True, "code": "OK", "epoch": f"b1-{self._ep:04d}"}
            return {"ok": True, "code": "OK", "epoch": ep_arg}
        if cmd == "AUTO_CLEAR":
            self._clk.advance(self.clear_dt)
            return {"ok": self.auto_clear_ok, "code": self.auto_clear_code, "epoch": cmd_obj.get("epoch", "")}
        return {"ok": True, "code": "OK", "epoch": cmd_obj.get("epoch", "")}

    def clear_costmaps(self) -> bool:
        return True

    def amcl_nomotion_x3(self) -> bool:
        return True

    def cancel_nav2(self) -> bool:
        return True

    def cancel_final(self) -> bool:
        return True

    def restart_nav2(self, epoch: str = "") -> bool:
        return True

    def restart_adam_base(self) -> bool:
        return True

    def publish_initial_pose(self, x: float, y: float, yaw: float) -> bool:
        return True

    def run_vpr_localize(self):
        return None

    def ping_pi(self) -> bool:
        return True


def test_self_healing_metrics_ignores_snapshots_dedups_epochs_and_formats_md():
    lines = [
        json.dumps({"event": "heal_snapshot", "fault_class": "SOFT", "heal_state": "HOLD"}),
        json.dumps({"event": "incident_closed", "epoch": "b1-0001", "fault_class": "SOFT", "outcome": "RECOVERED", "detected_ts": 100.0, "closed_ts": 104.0}),
        json.dumps({"event": "incident_closed", "epoch": "b1-0001", "fault_class": "SOFT", "outcome": "RECOVERED", "mttr_s": 99.0}),
        json.dumps({"event": "incident_closed", "epoch": "b1-0002", "fault_class": "SOFT", "outcome": "RECOVERED", "mttr_s": 6.0}),
        json.dumps({"event": "incident_closed", "epoch": "b1-0003", "fault_class": "SOFT", "outcome": "RECOVERED", "mttr_s": 8.0}),
        json.dumps({"event": "incident_closed", "epoch": "b1-0004", "fault_class": "SOFT", "outcome": "NEEDS_HUMAN", "breaker_opened": True}),
        json.dumps({"event": "incident_closed", "epoch": "b1-0005", "fault_class": "HARD", "outcome": "HARD_STOP", "manual_required": True}),
        json.dumps({"event": "incident_closed", "epoch": "b1-0006", "fault_class": "AMBIGUOUS", "outcome": "RECOVERED", "mttr_s": 12.0}),
        "not-valid-json-line",
    ]
    recs = parse_jsonl_records(lines)
    m = compute_metrics(recs)
    assert m["total_incidents"] == 6
    assert m["counts_by_class"]["SOFT"] == 4
    assert m["counts_by_class"]["HARD"] == 1
    assert m["counts_by_class"]["AMBIGUOUS"] == 1
    assert m["soft_auto_recovered"] == 3
    assert m["soft_auto_recovery_rate_pct"] == 75.0
    assert m["breaker_open_count"] == 1
    assert m["manual_interventions"] == 2
    assert m["mttr_count"] == 4
    assert m["mttr_mean_s"] == 7.5
    assert m["mttr_p95_s"] > 10.0

    md = format_markdown_table(m)
    assert "75.00%" in md
    assert "MTTR p95" in md


def test_e2e_coordinator_writes_jsonl_consumed_by_metrics_tool(tmp_path):
    metrics_file = tmp_path / "heal_metrics.jsonl"
    clk = _FakeClock(500.0)
    coord = RecoveryCoordinator(
        SupervisorConfig(act=True),
        GoalLeaseManager(clock=clk),
        Announcer(lambda _t: True, clock=clk),
        _FakePort(clk, clear_dt=4.0),
        clock=clk,
        metrics_path=metrics_file,
    )

    out1 = coord.step(
        mode="AUTO",
        heal={"heal_state": "HOLD", "recovery_epoch": "b1-0001", "esp": {"fault": 1, "class": "SOFT"}},
        nav={"state": "IDLE"},
    )
    assert out1.action == "esp_recovered"

    out2 = coord.step(
        mode="AUTO",
        heal={"heal_state": "HARD_STOP", "recovery_epoch": "b1-0002", "breakers": {"esp:OVERCURRENT": {"st": "OPEN"}}},
        nav={"state": "IDLE"},
    )
    assert out2.fsm_state == "NEEDS_HUMAN"

    recs = parse_jsonl_records(metrics_file.read_text(encoding="utf-8").splitlines())
    assert len(recs) == 2
    m = compute_metrics(recs)
    assert m["total_incidents"] == 2
    assert m["counts_by_class"]["SOFT"] == 1
    assert m["counts_by_class"]["HARD"] == 1
    assert m["soft_auto_recovery_rate_pct"] == 100.0
    assert m["manual_interventions"] == 1
    assert m["mttr_mean_s"] == 4.0


def test_metrics_esp_soft_rejected_writes_exactly_one_soft_record(tmp_path):
    """Claude P3 7a+7b: ESP SOFT rejected by AUTO_CLEAR -> EXACTLY 1 JSONL record, exact epoch, fault_class=SOFT."""
    metrics_file = tmp_path / "heal_metrics.jsonl"
    clk = _FakeClock(100.0)
    coord = RecoveryCoordinator(
        SupervisorConfig(act=True),
        GoalLeaseManager(clock=clk),
        Announcer(lambda _t: True, clock=clk),
        _FakePort(clk, auto_clear_ok=False, auto_clear_code="NOT_STANDSTILL", clear_dt=1.0),
        clock=clk,
        metrics_path=metrics_file,
    )
    out = coord.step(
        mode="AUTO",
        heal={"heal_state": "HOLD", "recovery_epoch": "b1-0010", "esp": {"fault": 1, "class": "SOFT"}},
        nav={"state": "IDLE"},
    )
    assert out.fsm_state == "NEEDS_HUMAN"
    recs = parse_jsonl_records(metrics_file.read_text(encoding="utf-8").splitlines())
    assert len(recs) == 1
    assert recs[0]["epoch"] == "b1-0010"
    assert recs[0]["fault_class"] == "SOFT"
    assert recs[0]["manual_required"] is True

    m = compute_metrics(recs)
    assert m["soft_total"] == 1
    assert m["soft_auto_recovered"] == 0
    assert m["soft_auto_recovery_rate_pct"] == 0.0


def test_metrics_records_true_7s_mttr_and_ambiguous_class(tmp_path):
    """Claude P3 7b+7c: Link lost at t=0 restored at t=7s -> mttr_s=7.0; AMBIGUOUS fault -> fault_class=AMBIGUOUS."""
    metrics_file = tmp_path / "heal_metrics.jsonl"
    clk = _FakeClock(0.0)
    coord = RecoveryCoordinator(
        SupervisorConfig(act=True),
        GoalLeaseManager(clock=clk),
        Announcer(lambda _t: True, clock=clk),
        _FakePort(clk, clear_dt=7.0),
        clock=clk,
        metrics_path=metrics_file,
    )
    # 1. Link lost at t=0.0, reconnects at t=5.0, stable 2.0s -> restored at t=7.0 -> mttr_s == 7.0
    coord.step(mode="AUTO", heal={"heal_state": "NORMAL", "link": {"laptop": "LOST"}}, nav={}, tcp_pi_ok=False)
    clk.advance(5.0)
    coord.step(mode="AUTO", heal={"heal_state": "HOLD_NO_SUPERVISOR", "link": {"laptop": "OK"}}, nav={}, tcp_pi_ok=True)
    clk.advance(2.0)
    out_link = coord.step(mode="AUTO", heal={"heal_state": "HOLD_NO_SUPERVISOR", "link": {"laptop": "OK"}}, nav={}, tcp_pi_ok=True)
    assert out_link.action == "link_restored"

    # 2. AMBIGUOUS ESP fault detected at t=7.0, recovered after 7.0s -> fault_class == "AMBIGUOUS", mttr_s == 7.0
    out_amb = coord.step(
        mode="AUTO",
        heal={"heal_state": "HOLD", "recovery_epoch": "b1-0020", "esp": {"fault": 6, "class": "AMBIGUOUS"}},
        nav={"state": "IDLE"},
    )
    assert out_amb.action == "esp_recovered"

    recs = parse_jsonl_records(metrics_file.read_text(encoding="utf-8").splitlines())
    assert len(recs) == 2
    assert recs[0]["key"] == "link:supervisor"
    assert abs(recs[0]["mttr_s"] - 7.0) < 1e-6
    assert recs[1]["epoch"] == "b1-0020"
    assert recs[1]["fault_class"] == "AMBIGUOUS"
    assert abs(recs[1]["mttr_s"] - 7.0) < 1e-6


def test_metrics_hard_after_soft_on_same_epoch_not_dropped(tmp_path):
    """Claude P3 C2: HARD breaker OPEN sharing previous recovery_epoch MUST still be recorded."""
    metrics_file = tmp_path / "m_c2.jsonl"
    clk = _FakeClock(600.0)
    coord = RecoveryCoordinator(
        SupervisorConfig(act=True),
        GoalLeaseManager(clock=clk),
        Announcer(lambda _t: True, clock=clk),
        _FakePort(clk, auto_clear_ok=True, clear_dt=3.0),
        clock=clk,
        metrics_path=metrics_file,
    )
    coord.step(
        mode="AUTO",
        heal={"heal_state": "HOLD", "recovery_epoch": "b1-0099", "esp": {"fault": 1, "class": "SOFT", "fault_age_s": 2.0}},
        nav={"state": "IDLE"},
    )
    coord.step(
        mode="AUTO",
        heal={"heal_state": "HARD_STOP", "recovery_epoch": "b1-0099", "breakers": {"power:undervoltage": {"st": "OPEN"}}},
        nav={"state": "IDLE"},
    )
    recs = parse_jsonl_records(metrics_file.read_text(encoding="utf-8").splitlines())
    assert len(recs) == 2
    assert recs[0]["key"] == "esp:FAULT_1" and abs(recs[0]["mttr_s"] - 5.0) < 0.01  # 2.0s fault_age + 3.0s clear
    assert recs[1]["key"] == "power:undervoltage" and recs[1]["fault_class"] == "HARD"
    m = compute_metrics(recs)
    assert m["total_incidents"] == 2
    assert m["counts_by_class"]["SOFT"] == 1
    assert m["counts_by_class"]["HARD"] == 1
