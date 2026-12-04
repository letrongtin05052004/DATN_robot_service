from __future__ import annotations

from cdt14_dashboard.supervisor.announcer import Announcer
from cdt14_dashboard.supervisor.config import SupervisorConfig
from cdt14_dashboard.supervisor.goal_lease import GoalLeaseManager, OWNER_AI
from cdt14_dashboard.supervisor.recovery_coordinator import RecoveryCoordinator


class FakeClock:
    def __init__(self, t: float = 100.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


class FakeRecoveryPort:
    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []
        self.next_epoch = "b1-0001"
        self.post_nomotion_cov: float | None = 0.05
        self.ping_ok: bool = True
        self.vpr_result: tuple[bool, float, float] = (False, 0.0, 0.0)

    def send_heal_cmd(self, cmd_obj):
        self.calls.append(("heal_cmd", cmd_obj))
        verb = cmd_obj.get("cmd")
        ep = self.next_epoch if cmd_obj.get("epoch") == "new" else cmd_obj.get("epoch", self.next_epoch)
        return {"cmd_id": cmd_obj.get("cmd_id"), "ok": True, "code": "OK", "epoch": ep}

    def cancel_nav2(self) -> bool:
        self.calls.append(("cancel_nav2", None))
        return True

    def cancel_final(self) -> bool:
        self.calls.append(("cancel_final", None))
        return True

    def clear_costmaps(self) -> bool:
        self.calls.append(("clear_costmaps", None))
        return True

    def amcl_nomotion_x3(self) -> bool:
        self.calls.append(("amcl_nomotion_x3", None))
        return True

    def get_amcl_max_cov_var(self) -> float | None:
        return self.post_nomotion_cov

    def vpr_reinit(self) -> tuple[bool, float, float]:
        self.calls.append(("vpr_reinit", None))
        return self.vpr_result

    def retry_final_pose(self) -> bool:
        self.calls.append(("retry_final_pose", None))
        return True

    def restart_nav2(self, on_tick_extend=None) -> bool:
        self.calls.append(("restart_nav2", None))
        if on_tick_extend is not None:
            on_tick_extend()
        return True

    def publish_initial_pose(self, pose) -> bool:
        self.calls.append(("publish_initial_pose", pose))
        return True

    def restart_adam_base(self) -> bool:
        self.calls.append(("restart_adam_base", None))
        return True

    def ping_pi(self) -> bool:
        return self.ping_ok


def _make_coord(cfg: SupervisorConfig | None = None):
    clk = FakeClock(100.0)
    lease = GoalLeaseManager(clock=clk)
    tts_sent: list[str] = []
    ann = Announcer(lambda txt: (tts_sent.append(txt) or True), clock=clk, enabled=True)
    port = FakeRecoveryPort()
    coord = RecoveryCoordinator(
        cfg or SupervisorConfig(enable=True, act=True, restart_nav2=True, vpr_reinit=False, announce=True),
        lease,
        ann,
        port,
        clock=clk,
        sleep_fn=lambda dt: clk.advance(dt),
    )
    return coord, clk, lease, port, tts_sent


def test_esp_soft_hold_runs_full_recover_begin_clear_end_and_marks_lease_ready():
    coord, _clk, lease, port, tts = _make_coord()
    lease.acquire(OWNER_AI, "g1", "P_KHOA")

    out = coord.step(
        mode="AUTO",
        heal={"heal_state": "HOLD", "recovery_epoch": "b1-0007", "esp": {"fault": 1, "class": "SOFT"}},
        nav={"state": "MOVING", "stack_state": "active"},
    )
    assert out.action == "esp_recovered"
    verbs = [c[1]["cmd"] for c in port.calls if c[0] == "heal_cmd"]
    assert verbs == ["RECOVER_BEGIN", "AUTO_CLEAR", "RECOVER_END"]
    assert lease.snapshot()["ready_epoch"] == "b1-0007"
    assert tts == []  # SOFT recovery is silent


def test_nav2_restart_requires_standstill_sends_recover_extend_and_restores_pose():
    coord, _clk, lease, port, _tts = _make_coord()
    lease.acquire(OWNER_AI, "g1", "P_KHOA")
    coord.record_good_pose(1.5, 2.5, 0.2)

    # Blocked while moving!
    out_mv = coord.step(
        mode="AUTO",
        heal={"heal_state": "NORMAL", "esp": {"fault": 0}},
        nav={"state": "MOVING", "stack_state": "failed"},
        moving=True,
    )
    assert out_mv.action == "nav2_restart_deferred_moving"

    # Standstill -> restarts nav2, sends RECOVER_EXTEND, restores /initialpose, marks READY
    out = coord.step(
        mode="AUTO",
        heal={"heal_state": "NORMAL", "esp": {"fault": 0}},
        nav={"state": "IDLE", "stack_state": "failed"},
        moving=False,
    )
    assert out.action == "nav2_restarted"
    verbs = [c[1]["cmd"] for c in port.calls if c[0] == "heal_cmd"]
    assert "RECOVER_EXTEND" in verbs
    assert ("publish_initial_pose", (1.5, 2.5, 0.2)) in port.calls
    assert lease.snapshot()["ready_epoch"] == "b1-0001"


def test_amcl_poor_never_calls_global_localize_and_escalates_localization_lost():
    coord, _clk, _lease, port, tts = _make_coord()
    port.post_nomotion_cov = 0.60  # still > 0.25 m^2 after nomotion x3

    out = coord.step(
        mode="AUTO",
        heal={"heal_state": "NORMAL", "esp": {"fault": 0}},
        nav={"state": "MOVING", "stack_state": "active"},
        amcl_max_cov_var=0.80,
    )
    assert out.fsm_state == "NEEDS_HUMAN"
    assert out.action == "escalate:LOCALIZATION_LOST"
    assert ("vpr_reinit", None) not in port.calls  # vpr_reinit=False by default
    assert len(tts) == 1


def test_pi_power_loss_escalates_hardware_suspect_without_retry():
    coord, _clk, _lease, port, tts = _make_coord()
    port.ping_ok = False
    out = coord.step(
        mode="AUTO",
        heal={"heal_state": "UNKNOWN"},
        nav={"state": "MOVING", "stack_state": "active"},
        tcp_pi_ok=False,
        pi_health_fresh=False,
    )
    assert out.fsm_state == "NEEDS_HUMAN"
    assert out.action == "escalate:HARDWARE_SUSPECT"
    assert ("restart_adam_base", None) not in port.calls
    assert len(tts) == 1


def test_link_restore_suppresses_nav2_abort_in_hold_window():
    coord, clk, _lease, port, _tts = _make_coord()
    out0 = coord.step(
        mode="AUTO",
        heal={"heal_state": "HOLD_NO_SUPERVISOR", "link": {"laptop": "OK"}, "esp": {"fault": 0}},
        nav={"state": "MOVING", "stack_state": "active"},
    )
    assert out0.action == "wait_link_stable_2s"
    clk.advance(2.1)
    out1 = coord.step(
        mode="AUTO",
        heal={"heal_state": "HOLD_NO_SUPERVISOR", "link": {"laptop": "OK"}, "esp": {"fault": 0}},
        nav={"state": "MOVING", "stack_state": "active"},
    )
    assert out1.action == "link_restored"

    # Immediately following Nav2 ABORTED must be suppressed (not burn nav:aborted budget)
    out2 = coord.step(
        mode="AUTO",
        heal={"heal_state": "NORMAL", "esp": {"fault": 0}},
        nav={"state": "ABORTED", "stack_state": "active"},
        reroute_exhausted=True,
    )
    assert out2.action == "nav_abort_suppressed_link_hold"


def test_link_restore_reject_never_emits_fake_ready_or_burns_lease_attempt():
    coord, clk, lease, port, _tts = _make_coord()
    ok_a, _, snap = lease.acquire("ai_nav_bridge", "g1", "P301")
    assert ok_a and snap is not None
    lease.pause_recovery("b1-0001")
    assert lease.snapshot()["attempt"] == 0

    # 1) First tick at 0s -> waits >= 2s before RECOVER_BEGIN (no READY emitted)
    out0 = coord.step(
        mode="AUTO",
        heal={"heal_state": "HOLD_NO_SUPERVISOR", "link": {"laptop": "OK"}, "esp": {"fault": 0}},
        nav={},
    )
    assert out0.action == "wait_link_stable_2s"
    assert lease.snapshot().get("ready_epoch") is None
    assert lease.snapshot()["attempt"] == 0

    # 2) At +2.1s, Pi rejects 1st RECOVER_END with LINK_NOT_STABLE_2S -> NO READY, same epoch kept!
    orig_send = port.send_heal_cmd
    end_calls: list[dict] = []

    def _reject_first_end(cmd_obj):
        if cmd_obj.get("cmd") == "RECOVER_END":
            end_calls.append(dict(cmd_obj))
            if len(end_calls) == 1:
                return {"ok": False, "code": "LINK_NOT_STABLE_2S", "epoch": cmd_obj.get("epoch", "")}
        return orig_send(cmd_obj)

    port.send_heal_cmd = _reject_first_end
    clk.advance(2.1)
    out1 = coord.step(
        mode="AUTO",
        heal={"heal_state": "HOLD_NO_SUPERVISOR", "link": {"laptop": "OK"}, "esp": {"fault": 0}},
        nav={},
    )
    assert out1.action != "link_restored"
    assert lease.snapshot().get("ready_epoch") is None
    assert lease.snapshot()["attempt"] == 0

    # 3) Retry after 1.1s uses fresh cmd_id on the SAME epoch -> succeeds and emits READY
    clk.advance(1.1)
    out2 = coord.step(
        mode="AUTO",
        heal={"heal_state": "HOLD_NO_SUPERVISOR", "link": {"laptop": "OK"}, "esp": {"fault": 0}},
        nav={},
    )
    assert out2.action == "link_restored"
    assert len(end_calls) == 2
    assert end_calls[0]["epoch"] == end_calls[1]["epoch"]
    assert end_calls[0]["cmd_id"] != end_calls[1]["cmd_id"]
    assert lease.snapshot().get("ready_epoch") == out2.epoch
    assert lease.snapshot()["attempt"] == 0
