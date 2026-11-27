"""Single-operator Control Lease manager with backup :8899 lockout."""

from __future__ import annotations

from dataclasses import dataclass
import secrets
import socket
import threading
import time
from typing import Callable

from .audit import AuditLogger
from .auth import Session


class LeaseError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


@dataclass
class LeaseInfo:
    lease_id: str
    session_id: str
    holder: str
    acquired_at: float
    last_ws_seen: float


def probe_tcp_port(host: str, port: int, timeout_s: float = 0.12) -> bool:
    """Return True if a TCP service is listening on host:port."""
    try:
        with socket.create_connection((host, port), timeout=timeout_s):
            return True
    except OSError:
        return False


class ControlLeaseManager:
    """Ensures at most one OPERATOR session holds active motion control."""

    def __init__(
        self,
        audit: AuditLogger,
        ttl_s: float = 10.0,
        backup_check: Callable[[], bool] | None = None,
        on_before_takeover: Callable[[str], None] | None = None,
        on_release: Callable[[str, str], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.audit = audit
        self.ttl_s = ttl_s
        self._backup_check = backup_check
        self._on_before_takeover = on_before_takeover
        self._on_release = on_release
        self._clock = clock
        self._lock = threading.Lock()
        self._current: LeaseInfo | None = None
        self._backup_cached: bool = False
        self._backup_checked_at: float = -1e9

    def is_backup_running(self, force: bool = False) -> bool:
        if self._backup_check is None:
            return False
        now = self._clock()
        if force or (now - self._backup_checked_at) >= 5.0:
            self._backup_cached = bool(self._backup_check())
            self._backup_checked_at = now
        return self._backup_cached

    def _ensure_operator_and_no_backup(self, session: Session, ip: str) -> None:
        if session.role != "OPERATOR":
            raise LeaseError(403, "FORBIDDEN_ROLE", "Chỉ tài khoản OPERATOR mới được nhận quyền điều khiển")
        if self.is_backup_running(force=True):
            self.audit.record(
                user=session.user,
                role=session.role,
                ip=ip,
                action="lease.blocked_8899",
                args={},
                result="rejected",
            )
            raise LeaseError(
                423,
                "BACKUP_DASHBOARD_RUNNING",
                "Dashboard dự phòng 8899 đang chạy — tắt 8899 trước khi nhận quyền điều khiển",
            )

    def acquire(self, session: Session, ip: str) -> LeaseInfo:
        self._ensure_operator_and_no_backup(session, ip)
        now = self._clock()
        with self._lock:
            if self._current is not None:
                if self._current.session_id == session.sid:
                    self._current.last_ws_seen = now
                    return self._current
                raise LeaseError(
                    409,
                    "LEASE_HELD",
                    f"Quyền điều khiển đang thuộc phiên của {self._current.holder}",
                )
            info = LeaseInfo(
                lease_id=f"L-{secrets.token_hex(2)}",
                session_id=session.sid,
                holder=session.user,
                acquired_at=now,
                last_ws_seen=now,
            )
            self._current = info
        self.audit.record(
            user=session.user,
            role=session.role,
            ip=ip,
            action="lease.acquire",
            args={},
            result="ok",
            lease=info.lease_id,
        )
        return info

    def takeover(self, session: Session, confirm: bool, ip: str) -> LeaseInfo:
        self._ensure_operator_and_no_backup(session, ip)
        if not confirm:
            raise LeaseError(400, "VALIDATION", "Cần confirm=true để giành quyền điều khiển")
        with self._lock:
            prev = self._current
        if prev is not None and prev.session_id == session.sid:
            return prev
        if prev is not None and self._on_before_takeover is not None:
            self._on_before_takeover(prev.session_id)
        now = self._clock()
        with self._lock:
            old_holder = self._current.holder if self._current else None
            info = LeaseInfo(
                lease_id=f"L-{secrets.token_hex(2)}",
                session_id=session.sid,
                holder=session.user,
                acquired_at=now,
                last_ws_seen=now,
            )
            self._current = info
        self.audit.record(
            user=session.user,
            role=session.role,
            ip=ip,
            action="lease.takeover",
            args={"previous_holder": old_holder},
            result="ok",
            lease=info.lease_id,
        )
        return info

    def release(self, session_id: str, reason: str = "explicit", ip: str = "") -> bool:
        with self._lock:
            if self._current is None or self._current.session_id != session_id:
                return False
            prev = self._current
            self._current = None
        self.audit.record(
            user=prev.holder,
            role="OPERATOR",
            ip=ip,
            action="lease.release",
            args={"reason": reason},
            result="ok",
            lease=prev.lease_id,
        )
        if self._on_release is not None:
            self._on_release(prev.session_id, reason)
        return True

    def touch_ws(self, session_id: str) -> None:
        now = self._clock()
        with self._lock:
            if self._current is not None and self._current.session_id == session_id:
                self._current.last_ws_seen = now

    def tick(self) -> bool:
        """Expire lease if holder WS silent > ttl_s."""
        now = self._clock()
        expired_sid: str | None = None
        with self._lock:
            if self._current is not None and (now - self._current.last_ws_seen) > self.ttl_s:
                expired_sid = self._current.session_id
        if expired_sid is not None:
            return self.release(expired_sid, reason="ws_ttl_expired")
        return False

    def is_holder(self, session_id: str | None) -> bool:
        if not session_id:
            return False
        with self._lock:
            return self._current is not None and self._current.session_id == session_id

    @property
    def current(self) -> LeaseInfo | None:
        with self._lock:
            return self._current

    def snapshot(self, session_id: str | None = None) -> dict:
        with self._lock:
            c = self._current
            return {
                "holder": c.holder if c else None,
                "lease_id": c.lease_id if c else None,
                "mine": bool(c and session_id and c.session_id == session_id),
            }
