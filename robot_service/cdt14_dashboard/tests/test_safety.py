"""Unit tests for Task 4: SafetyController (TeleopWatchdog & EStopCoordinator)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import pytest

from cdt14_dashboard.audit import AuditLogger
from cdt14_dashboard.auth import Session
from cdt14_dashboard.config import AppConfig
from cdt14_dashboard.lease import ControlLeaseManager
from cdt14_dashboard.safety import SafetyController, SafetyError


class FakeClock:
    def __init__(self, t: float = 50.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def _sess(sid: str, user: str, role: str) -> Session:
    return Session(sid=sid, user=user, role=role, ip="127.0.0.1", created_at=0, last_seen=0, expires_at=9999, created_wall=datetime.now())  # type: ignore[arg-type]


def _make_safety(tmp_path: Path, reset_ok: bool = True):
    clock = FakeClock()
    cfg = AppConfig(var_dir=tmp_path / "var")
    audit = AuditLogger(cfg.var_dir)
    lease = ControlLeaseManager(audit, clock=clock)
    published: list[tuple[float, float]] = []
    calls: list[str] = []

    async def robot_estop() -> bool:
        calls.append("robot_estop")
        return True

    async def robot_reset() -> tuple[bool, str]:
        calls.append("robot_reset")
        return (True, "OK") if reset_ok else (False, "LiDAR chưa an toàn")

    async def cancel_nav(why: str) -> None:
        calls.append(f"cancel_nav:{why}")

    async def cancel_final() -> None:
        calls.append("cancel_final")

    safety = SafetyController(
        config=cfg,
        lease=lease,
        audit=audit,
        publish_twist=lambda vx, wz: published.append((vx, wz)),
        robot_estop=robot_estop,
        robot_reset_estop=robot_reset,
        cancel_nav=cancel_nav,
        cancel_final=cancel_final,
        clock=clock,
    )
    return safety, lease, published, calls, clock, audit


def test_teleop_clamps_velocity_and_rejects_non_monotonic_seq(tmp_path: Path):
    safety, lease, published, _, _, _ = _make_safety(tmp_path)
    op = _sess("s1", "CDT14", "OPERATOR")
    lease.acquire(op, "127.0.0.1")

    ok, err = safety.submit_teleop(op, vx=0.90, wz=-2.0, seq=1)
    assert (ok, err) == (True, None)
    pub, vx, wz = safety.step_watchdog()
    assert (pub, vx, wz) == (True, 0.30, -0.60)
    assert safety.submit_teleop(op, vx=0.1, wz=0.0, seq=1) == (False, "STALE_SEQ")

    # After browser F5 / WS reconnect with same session cookie, seq=1 must be accepted again
    safety.on_holder_disconnect(op.sid)
    assert safety.submit_teleop(op, vx=0.15, wz=0.0, seq=1) == (True, None)

    # Reverse clamp
    ok2, _ = safety.submit_teleop(op, vx=-0.50, wz=0.0, seq=2)
    assert ok2 is True
    assert safety.step_watchdog() == (True, -0.15, 0.0)

    # Duplicate seq rejected
    assert safety.submit_teleop(op, vx=0.1, wz=0.0, seq=2) == (False, "STALE_SEQ")


def test_deadman_300ms_sends_10_zero_packets_then_stops_publishing(tmp_path: Path):
    safety, lease, published, _, clock, audit = _make_safety(tmp_path)
    op = _sess("s1", "CDT14", "OPERATOR")
    lease.acquire(op, "127.0.0.1")

    safety.submit_teleop(op, vx=0.20, wz=0.0, seq=1)
    assert safety.step_watchdog() == (True, 0.20, 0.0)

    clock.advance(0.35)  # > 300 ms deadman
    for _ in range(10):
        assert safety.step_watchdog() == (True, 0.0, 0.0)
    # 11th tick MUST NOT publish so Nav2 is not contended
    assert safety.step_watchdog() == (False, 0.0, 0.0)
    assert any(e["action"] == "watchdog.trip" for e in audit.recent())


def test_ws_disconnect_trips_watchdog_immediately(tmp_path: Path):
    safety, lease, _, _, _, _ = _make_safety(tmp_path)
    op = _sess("s1", "CDT14", "OPERATOR")
    lease.acquire(op, "127.0.0.1")
    safety.submit_teleop(op, vx=0.20, wz=0.0, seq=1)
    assert safety.step_watchdog() == (True, 0.20, 0.0)

    safety.on_holder_disconnect("s1")
    assert safety.step_watchdog() == (True, 0.0, 0.0)


@pytest.mark.asyncio
async def test_estop_allowed_for_viewer_and_calls_robot_cancel_and_final(tmp_path: Path):
    safety, lease, _, calls, _, _ = _make_safety(tmp_path)
    op = _sess("s1", "CDT14", "OPERATOR")
    viewer = _sess("s2", "fmeiuh", "VIEWER")
    lease.acquire(op, "127.0.0.1")

    res = await safety.trigger_estop(viewer, source="button", ip="127.0.0.2")
    assert res == {"estop": True, "robot_ack": True}
    assert "robot_estop" in calls
    assert "cancel_nav:estop" in calls
    assert "cancel_final" in calls
    assert safety.submit_teleop(op, vx=0.1, wz=0.0, seq=1) == (False, "ESTOP_ACTIVE")


@pytest.mark.asyncio
async def test_estop_reset_requires_operator_and_hold_1000ms_and_robot_ack(tmp_path: Path):
    safety, _, _, _, _, _ = _make_safety(tmp_path, reset_ok=False)
    op = _sess("s1", "CDT14", "OPERATOR")
    viewer = _sess("s2", "fmeiuh", "VIEWER")
    await safety.trigger_estop(viewer, source="key", ip="127.0.0.1")

    with pytest.raises(SafetyError) as e_role:
        await safety.reset_estop(viewer, hold_ms=1000, ip="127.0.0.1")
    assert e_role.value.status == 403

    with pytest.raises(SafetyError) as e_hold:
        await safety.reset_estop(op, hold_ms=500, ip="127.0.0.1")
    assert e_hold.value.status == 400

    with pytest.raises(SafetyError) as e_lidar:
        await safety.reset_estop(op, hold_ms=1000, ip="127.0.0.1")
    assert e_lidar.value.status == 409
    assert safety.estop is True

    # Now with robot_reset_ok=True
    safety2, _, _, _, _, _ = _make_safety(tmp_path / "ok", reset_ok=True)
    await safety2.trigger_estop(viewer, source="key", ip="127.0.0.1")
    assert await safety2.reset_estop(op, hold_ms=1000, ip="127.0.0.1") == {"estop": False}
    assert safety2.estop is False


@pytest.mark.asyncio
async def test_mode_switch_manual_cancels_nav_and_auto_zeroes_teleop(tmp_path: Path):
    safety, lease, _, calls, _, _ = _make_safety(tmp_path)
    op = _sess("s1", "CDT14", "OPERATOR")
    lease.acquire(op, "127.0.0.1")

    safety.submit_teleop(op, vx=0.20, wz=0.0, seq=1)
    assert await safety.set_mode("AUTO", op, "127.0.0.1") == "AUTO"
    assert safety.step_watchdog() == (True, 0.0, 0.0)

    assert await safety.set_mode("MANUAL", op, "127.0.0.1") == "MANUAL"
    assert "cancel_nav:mode_to_manual" in calls
    assert "cancel_final" in calls
