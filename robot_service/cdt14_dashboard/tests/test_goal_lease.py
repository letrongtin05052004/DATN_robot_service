from __future__ import annotations

from cdt14_dashboard.supervisor.goal_lease import (
    GoalLeaseManager,
    OWNER_AI,
    OWNER_DASHBOARD,
)


class FakeClock:
    def __init__(self, t: float = 100.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def test_dashboard_preempts_ai_and_ai_cannot_preempt_dashboard():
    clk = FakeClock(100.0)
    mgr = GoalLeaseManager(clock=clk)

    ok_ai, code_ai, l_ai = mgr.acquire(OWNER_AI, "g-ai", "P_KHOA")
    assert ok_ai is True and code_ai == "GRANTED" and l_ai["owner"] == OWNER_AI

    # Dashboard preempts AI -> Dashboard wins, AI marked PREEMPTED
    ok_d, code_d, l_d = mgr.acquire(OWNER_DASHBOARD, "g-dash", "P_H01")
    assert ok_d is True and code_d == "GRANTED" and l_d["owner"] == OWNER_DASHBOARD
    preempted = mgr.pop_preempted()
    assert preempted is not None and preempted["owner"] == OWNER_AI and preempted["state"] == "PREEMPTED"

    # AI tries to preempt Dashboard -> DENIED
    ok_ai2, code_ai2, _ = mgr.acquire(OWNER_AI, "g-ai-2", "P_KHOA")
    assert ok_ai2 is False and code_ai2 == "DASHBOARD_HOLDS_LEASE"


def test_heartbeat_paused_during_recovery_survives_nav2_restart_and_dead_owner_cancels():
    clk = FakeClock(100.0)
    mgr = GoalLeaseManager(clock=clk, heartbeat_timeout_s=6.0)
    _, _, lease = mgr.acquire(OWNER_AI, "g-1", "P_KHOA")
    lid = lease["lease_id"]

    # Enter PAUSED_RECOVERY -> heartbeat timer MUST pause for 25s (nav2 restart)
    mgr.pause_recovery("b1-0001")
    clk.advance(25.0)
    assert mgr.tick() == []
    assert mgr.snapshot()["state"] == "PAUSED_RECOVERY"

    # Resume -> ACTIVE, then owner dies for > 6s -> EXPIRED + cancel_nav_dead_owner
    mgr.mark_ready_for_resume("b1-0001")
    ok_att, _ = mgr.record_resume_attempt(lid)
    assert ok_att is True
    clk.advance(7.0)
    assert mgr.tick() == ["cancel_nav_dead_owner"]
    assert mgr.snapshot()["state"] == "EXPIRED"


def test_paused_human_never_auto_resumes_and_requires_explicit_human_resume():
    clk = FakeClock(100.0)
    mgr = GoalLeaseManager(clock=clk)
    _, _, lease = mgr.acquire(OWNER_DASHBOARD, "g-1", "P_KHOA")
    lid = lease["lease_id"]

    mgr.pause_human()
    assert mgr.snapshot()["state"] == "PAUSED_HUMAN"

    # Even if supervisor calls mark_ready_for_resume -> PAUSED_HUMAN must NOT change
    mgr.mark_ready_for_resume("b1-0005")
    ok_can, code_can = mgr.can_owner_resume(lid, epoch="b1-0005")
    assert ok_can is False and code_can == "PAUSED_HUMAN_NO_AUTO_RESUME"

    # Only explicit human_resume transitions back to ACTIVE
    ok_hr, code_hr = mgr.human_resume(lid)
    assert ok_hr is True and code_hr == "OK"
    assert mgr.snapshot()["state"] == "ACTIVE"


def test_ai_resume_requires_active_conversation_and_fresh_visitor_in_vision():
    clk = FakeClock(100.0)
    mgr = GoalLeaseManager(clock=clk)
    _, _, lease = mgr.acquire(OWNER_AI, "g-ai", "P_KHOA", max_attempts=2)
    lid = lease["lease_id"]

    mgr.pause_recovery("b1-0002")
    mgr.mark_ready_for_resume("b1-0002")

    # Conversation ended -> denied
    assert mgr.can_owner_resume(lid, epoch="b1-0002", conv_active=False, vision_persons=1, vision_age_s=1.0) == (
        False,
        "CONVERSATION_INACTIVE",
    )
    # Visitor walked away -> denied
    assert mgr.can_owner_resume(lid, epoch="b1-0002", conv_active=True, vision_persons=0, vision_age_s=1.0) == (
        False,
        "VISITOR_NOT_PRESENT",
    )
    # Vision stale > 10s -> denied
    assert mgr.can_owner_resume(lid, epoch="b1-0002", conv_active=True, vision_persons=1, vision_age_s=12.0) == (
        False,
        "VISION_STALE",
    )
    # All conditions met -> OK
    assert mgr.can_owner_resume(lid, epoch="b1-0002", conv_active=True, vision_persons=1, vision_age_s=2.0) == (
        True,
        "OK",
    )


def test_handle_request_wire_contract_correlates_req_id():
    clk = FakeClock(100.0)
    mgr = GoalLeaseManager(clock=clk)
    resp = mgr.handle_request({"req_id": "r-1", "action": "acquire", "owner": OWNER_AI, "goal_id": "g1", "waypoint": "P1"})
    assert resp["req_id"] == "r-1" and resp["ok"] is True and resp["code"] == "GRANTED"
    lid = resp["lease"]["lease_id"]
    resp2 = mgr.handle_request({"req_id": "r-2", "action": "renew", "lease_id": lid, "owner": OWNER_AI})
    assert resp2["req_id"] == "r-2" and resp2["ok"] is True


def test_voice_pause_sets_paused_human_without_estop_and_respects_owner():
    clk = FakeClock(100.0)
    mgr = GoalLeaseManager(clock=clk)
    ok, _, lease = mgr.acquire(OWNER_AI, "g1", "P301")
    assert ok and lease is not None
    lid = lease["lease_id"]

    # Voice "dừng lại" from AI pauses AI lease to PAUSED_HUMAN (never auto-resumes!)
    resp = mgr.handle_request({"req_id": "vp-1", "action": "pause_voice", "owner": OWNER_AI, "reason": "voice_cancel"})
    assert resp["ok"] is True
    assert resp["lease"]["state"] == "PAUSED_HUMAN"
    assert resp["lease"]["pause_reason"] == "voice_cancel"

    mgr.mark_ready_for_resume("b1-0009")
    assert mgr.can_owner_resume(lid, epoch="b1-0009") == (False, "PAUSED_HUMAN_NO_AUTO_RESUME")

    # Dashboard operator preempts; AI voice pause must NOT pause dashboard_operator's trip
    ok2, _, lease2 = mgr.acquire(OWNER_DASHBOARD, "g2", "P302")
    assert ok2 and lease2 is not None
    resp_block = mgr.handle_request({"req_id": "vp-2", "action": "pause_voice", "owner": OWNER_AI})
    assert resp_block["ok"] is False and resp_block["code"] == "NO_MATCHING_LEASE"
    assert mgr.snapshot()["state"] == "ACTIVE"

