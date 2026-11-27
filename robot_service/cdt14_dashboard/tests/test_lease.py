"""Unit tests for Task 3: ControlLeaseManager."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import pytest

from cdt14_dashboard.audit import AuditLogger
from cdt14_dashboard.auth import Session
from cdt14_dashboard.lease import ControlLeaseManager, LeaseError


class FakeClock:
    def __init__(self, t: float = 100.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def _sess(sid: str, user: str, role: str) -> Session:
    return Session(sid=sid, user=user, role=role, ip="127.0.0.1", created_at=0, last_seen=0, expires_at=9999, created_wall=datetime.now())  # type: ignore[arg-type]


def test_viewer_cannot_acquire_lease(tmp_path: Path):
    mgr = ControlLeaseManager(AuditLogger(tmp_path))
    with pytest.raises(LeaseError) as exc:
        mgr.acquire(_sess("s1", "fmeiuh", "VIEWER"), "127.0.0.1")
    assert exc.value.status == 403
    assert exc.value.code == "FORBIDDEN_ROLE"


def test_single_holder_and_409_when_held_by_other_operator(tmp_path: Path):
    mgr = ControlLeaseManager(AuditLogger(tmp_path))
    op1 = _sess("s1", "CDT14", "OPERATOR")
    op2 = _sess("s2", "CDT14", "OPERATOR")
    info = mgr.acquire(op1, "127.0.0.1")
    assert info.holder == "CDT14"
    assert mgr.is_holder("s1") is True
    with pytest.raises(LeaseError) as exc:
        mgr.acquire(op2, "127.0.0.2")
    assert exc.value.status == 409
    assert exc.value.code == "LEASE_HELD"


def test_takeover_requires_confirm_and_calls_before_takeover_hook(tmp_path: Path):
    events: list[str] = []
    mgr = ControlLeaseManager(
        AuditLogger(tmp_path),
        on_before_takeover=lambda prev_sid: events.append(f"stop:{prev_sid}"),
    )
    op1 = _sess("s1", "CDT14", "OPERATOR")
    op2 = _sess("s2", "CDT14", "OPERATOR")
    mgr.acquire(op1, "127.0.0.1")

    with pytest.raises(LeaseError) as exc:
        mgr.takeover(op2, confirm=False, ip="127.0.0.2")
    assert exc.value.status == 400

    info2 = mgr.takeover(op2, confirm=True, ip="127.0.0.2")
    assert events == ["stop:s1"]
    assert info2.session_id == "s2"
    assert mgr.is_holder("s1") is False
    assert mgr.is_holder("s2") is True


def test_backup_8899_running_blocks_acquire_and_takeover_with_423(tmp_path: Path):
    mgr = ControlLeaseManager(AuditLogger(tmp_path), backup_check=lambda: True)
    op1 = _sess("s1", "CDT14", "OPERATOR")
    with pytest.raises(LeaseError) as exc:
        mgr.acquire(op1, "127.0.0.1")
    assert exc.value.status == 423
    assert exc.value.code == "BACKUP_DASHBOARD_RUNNING"


def test_ws_loss_expires_lease_after_ttl(tmp_path: Path):
    clock = FakeClock()
    released: list[tuple[str, str]] = []
    mgr = ControlLeaseManager(
        AuditLogger(tmp_path),
        ttl_s=10.0,
        on_release=lambda sid, reason: released.append((sid, reason)),
        clock=clock,
    )
    op1 = _sess("s1", "CDT14", "OPERATOR")
    mgr.acquire(op1, "127.0.0.1")
    clock.advance(5.0)
    assert mgr.tick() is False
    mgr.touch_ws("s1")
    clock.advance(8.0)
    assert mgr.tick() is False
    clock.advance(3.0)
    assert mgr.tick() is True
    assert mgr.current is None
    assert released == [("s1", "ws_ttl_expired")]
