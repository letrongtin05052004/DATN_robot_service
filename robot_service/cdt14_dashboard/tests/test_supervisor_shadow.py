from __future__ import annotations

import pytest

from cdt14_dashboard.supervisor import (
    ConfigConflictError,
    ShadowSupervisor,
    SupervisorConfig,
    load_supervisor_config,
)


class FakeClock:
    def __init__(self, t: float = 100.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def test_local_config_rejects_standalone_and_supervisor_act_conflict():
    with pytest.raises(ConfigConflictError):
        load_supervisor_config(
            {"ADAM_SUPERVISOR_ACT": "true", "ADAM_HEAL_PI_STANDALONE_RELEASE": "true"}
        )


def test_cross_host_conflict_detected_from_pi_heal_flags():
    logs: list[tuple[str, str, str]] = []
    sup = ShadowSupervisor(
        SupervisorConfig(enable=True, act=True),
        on_log=lambda s, lv, m: logs.append((s, lv, m)),
    )
    dec = sup.evaluate(
        heal={"heal_state": "HOLD", "flags": {"standalone_release": True}, "esp": {"fault": 1}},
        nav={"state": "MOVING", "stack_state": "active"},
        mode="AUTO",
    )
    assert dec.action == "conflict_standalone_release"
    assert dec.severity == "ERR"


def test_shadow_supervisor_logs_recommendations_and_respects_human_passive_60s():
    clk = FakeClock(200.0)
    logs: list[tuple[str, str, str]] = []
    sup = ShadowSupervisor(
        SupervisorConfig(enable=True, act=False),
        on_log=lambda s, lv, m: logs.append((s, lv, m)),
        clock=clk,
        passive_hold_s=60.0,
    )

    # SOFT HOLD -> would_auto_clear
    d1 = sup.evaluate(
        heal={"heal_state": "HOLD", "esp": {"fault": 1, "class": "SOFT"}, "recovery_epoch": "b1-0001"},
        nav={"state": "MOVING", "stack_state": "active"},
        mode="AUTO",
    )
    assert d1.action == "would_auto_clear"

    # Nav2 ABORTED -> would_clear_costmap
    d2 = sup.evaluate(
        heal={"heal_state": "NORMAL", "esp": {"fault": 0}},
        nav={"state": "ABORTED", "stack_state": "active", "goal": "P_KHOA"},
        mode="AUTO",
    )
    assert d2.action == "would_clear_costmap"

    # OPEN breaker -> would_escalate_hard
    d3 = sup.evaluate(
        heal={"heal_state": "HARD_STOP", "breakers": {"esp:BOTH_PULSES_LOST": {"st": "OPEN"}}},
        nav={"state": "IDLE", "stack_state": "active"},
        mode="AUTO",
    )
    assert d3.action == "would_escalate_hard"

    # Human action puts supervisor PASSIVE for 60s
    sup.notify_human_action("teleop_cmd")
    d4 = sup.evaluate(
        heal={"heal_state": "HOLD", "esp": {"fault": 1}},
        nav={"state": "ABORTED", "stack_state": "active"},
        mode="AUTO",
    )
    assert d4.action == "passive_human_active"

    clk.advance(61.0)
    d5 = sup.evaluate(
        heal={"heal_state": "HOLD", "esp": {"fault": 1}},
        nav={"state": "MOVING", "stack_state": "active"},
        mode="AUTO",
    )
    assert d5.action == "would_auto_clear"
