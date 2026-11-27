"""Authentication, session management, login rate-limiting, and CSRF Origin checks."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
import ipaddress
import secrets
import threading
import time
from typing import Callable
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from .audit import AuditLogger
from .config import AppConfig, Role
from .hashpw import DUMMY_HASH, verify_password

TZ_VN = ZoneInfo("Asia/Ho_Chi_Minh")
GENERIC_LOGIN_ERROR = "Sai tên đăng nhập hoặc mật khẩu"


class AuthError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


@dataclass
class Session:
    sid: str
    user: str
    role: Role
    ip: str
    created_at: float
    last_seen: float
    expires_at: float
    created_wall: datetime

    def expires_iso(self) -> str:
        remaining = max(0.0, self.expires_at - self.created_at)
        return (self.created_wall + timedelta(seconds=remaining)).isoformat(timespec="seconds")


class LoginRateLimiter:
    """Locks (ip, user) for lock_s seconds after max_failures within window_s."""

    def __init__(
        self,
        max_failures: int = 5,
        window_s: float = 300.0,
        lock_s: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_failures = max_failures
        self.window_s = window_s
        self.lock_s = lock_s
        self._clock = clock
        self._failures: dict[tuple[str, str], deque[float]] = {}
        self._locked_until: dict[tuple[str, str], float] = {}
        self._lock = threading.Lock()

    def is_locked(self, ip: str, user: str) -> float:
        now = self._clock()
        key = (ip, user)
        with self._lock:
            until = self._locked_until.get(key, 0.0)
            if until > now:
                return until - now
            if key in self._locked_until:
                del self._locked_until[key]
            return 0.0

    def record_failure(self, ip: str, user: str) -> bool:
        now = self._clock()
        key = (ip, user)
        with self._lock:
            q = self._failures.setdefault(key, deque())
            cutoff = now - self.window_s
            while q and q[0] < cutoff:
                q.popleft()
            q.append(now)
            if len(q) >= self.max_failures:
                self._locked_until[key] = now + self.lock_s
                q.clear()
                return True
            return False

    def reset(self, ip: str, user: str) -> None:
        key = (ip, user)
        with self._lock:
            self._failures.pop(key, None)
            self._locked_until.pop(key, None)


class AuthService:
    """In-memory session store + PBKDF2 authentication + CSRF Origin validator."""

    COOKIE_NAME = "cdt14_sid"

    def __init__(
        self,
        config: AppConfig,
        audit: AuditLogger,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config
        self.audit = audit
        self._clock = clock
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()
        self.rate_limiter = LoginRateLimiter(clock=clock)

    def login(self, user: str, password: str, ip: str) -> Session:
        uname = (user or "").strip()
        remaining = self.rate_limiter.is_locked(ip, uname)
        if remaining > 0:
            self.audit.record(
                user=uname or "-",
                role="-",
                ip=ip,
                action="auth.login_fail",
                args={"reason": "rate_limited", "retry_after_s": int(remaining)},
                result="rejected",
            )
            raise AuthError(
                429,
                "RATE_LIMITED",
                f"Đăng nhập sai quá nhiều lần. Vui lòng thử lại sau {int(remaining) + 1} giây.",
            )

        acct = self.config.users.get(uname)
        if acct is None:
            # Constant-time dummy check so invalid usernames do not short-circuit.
            verify_password(password or "", DUMMY_HASH)
            locked = self.rate_limiter.record_failure(ip, uname)
            self.audit.record(
                user=uname or "-",
                role="-",
                ip=ip,
                action="auth.login_fail",
                args={"locked": locked},
                result="rejected",
            )
            raise AuthError(401, "AUTH_FAILED", GENERIC_LOGIN_ERROR)

        if not verify_password(password or "", acct.password_hash):
            locked = self.rate_limiter.record_failure(ip, uname)
            self.audit.record(
                user=uname,
                role=acct.role,
                ip=ip,
                action="auth.login_fail",
                args={"locked": locked},
                result="rejected",
            )
            raise AuthError(401, "AUTH_FAILED", GENERIC_LOGIN_ERROR)

        self.rate_limiter.reset(ip, uname)
        now = self._clock()
        sid = secrets.token_urlsafe(32)
        sess = Session(
            sid=sid,
            user=acct.username,
            role=acct.role,
            ip=ip,
            created_at=now,
            last_seen=now,
            expires_at=now + self.config.session_absolute_s,
            created_wall=datetime.now(TZ_VN),
        )
        with self._lock:
            self._sessions[sid] = sess
        self.audit.record(
            user=sess.user,
            role=sess.role,
            ip=ip,
            action="auth.login",
            args={},
            result="ok",
        )
        return sess

    def get_session(self, sid: str | None, touch: bool = True) -> Session | None:
        if not sid:
            return None
        now = self._clock()
        with self._lock:
            sess = self._sessions.get(sid)
            if sess is None:
                return None
            if now >= sess.expires_at or (now - sess.last_seen) >= self.config.session_idle_s:
                del self._sessions[sid]
                return None
            if touch:
                sess.last_seen = now
            return sess

    def logout(self, sid: str | None, ip: str) -> Session | None:
        if not sid:
            return None
        with self._lock:
            sess = self._sessions.pop(sid, None)
        if sess is not None:
            self.audit.record(
                user=sess.user,
                role=sess.role,
                ip=ip,
                action="auth.logout",
                args={},
                result="ok",
            )
        return sess

    def _is_trusted_host(self, hostname: str) -> bool:
        h = hostname.strip().lower().strip("[]")
        if h in self.config.allowed_hosts:
            return True
        # Allow literal private LAN (RFC1918) or Tailscale CGNAT (100.64.0.0/10) IPs — never arbitrary DNS names
        try:
            ip = ipaddress.ip_address(h)
            return ip.is_loopback or ip.is_private or ip in ipaddress.ip_network("100.64.0.0/10")
        except ValueError:
            return False

    def check_origin(self, origin: str | None, host: str | None) -> bool:
        """Strict CSRF + DNS-rebinding Origin validator: requires Origin AND trusted Host."""
        if not origin:
            return False
        norm = origin.strip().rstrip("/")
        if self.config.allowed_origins and norm in self.config.allowed_origins:
            return True
        parsed = urlparse(norm)
        if parsed.scheme not in ("http", "https") or not parsed.netloc or not parsed.hostname:
            return False
        if not self._is_trusted_host(parsed.hostname):
            return False
        if host and parsed.netloc.lower() == host.strip().lower():
            return True
        return False
