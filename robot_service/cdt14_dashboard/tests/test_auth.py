"""Unit tests for Task 2: AuthService, sessions, rate-limit, and Origin/CSRF check."""

from __future__ import annotations

from pathlib import Path
import pytest

from cdt14_dashboard.audit import AuditLogger
from cdt14_dashboard.auth import AuthError, AuthService, GENERIC_LOGIN_ERROR
from cdt14_dashboard.config import load_config
from cdt14_dashboard.hashpw import write_default_toml


class FakeClock:
    def __init__(self, t: float = 1000.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def _make_auth(tmp_path: Path):
    clock = FakeClock()
    toml_path = write_default_toml(tmp_path / "cdt14.toml", iterations=1000)
    cfg = load_config(toml_path=toml_path, env={"CDT14_ALLOWED_ORIGINS": "http://100.64.1.5:8080"})
    audit = AuditLogger(tmp_path / "var")
    return AuthService(cfg, audit, clock=clock), clock


def test_login_success_and_session_idle_and_absolute_expiry(tmp_path: Path):
    auth, clock = _make_auth(tmp_path)
    s_op = auth.login("CDT14", "123", "127.0.0.1")
    assert s_op.role == "OPERATOR"
    s_v = auth.login("fmeiuh", "12345", "127.0.0.1")
    assert s_v.role == "VIEWER"

    # Idle > 30 min invalidates s_v
    clock.advance(29 * 60)
    assert auth.get_session(s_op.sid, touch=True) is not None
    clock.advance(2 * 60)
    assert auth.get_session(s_v.sid) is None
    assert auth.get_session(s_op.sid, touch=True) is not None

    # Keep touching until past 8h absolute timeout
    for _ in range(20):
        clock.advance(25 * 60)
        res = auth.get_session(s_op.sid, touch=True)
        if res is None:
            break
    assert auth.get_session(s_op.sid) is None


def test_login_wrong_user_and_wrong_password_return_identical_message(tmp_path: Path):
    auth, _ = _make_auth(tmp_path)
    with pytest.raises(AuthError) as e1:
        auth.login("nonexistent", "123", "127.0.0.1")
    with pytest.raises(AuthError) as e2:
        auth.login("CDT14", "wrong", "127.0.0.1")
    assert e1.value.status == 401
    assert e2.value.status == 401
    assert e1.value.message == GENERIC_LOGIN_ERROR
    assert e2.value.message == GENERIC_LOGIN_ERROR


def test_rate_limit_5_failures_locks_for_5_minutes(tmp_path: Path):
    auth, clock = _make_auth(tmp_path)
    for _ in range(5):
        with pytest.raises(AuthError) as exc:
            auth.login("CDT14", "bad", "10.0.0.2")
        assert exc.value.status == 401

    # 6th attempt is rate-limited even with correct password
    with pytest.raises(AuthError) as exc6:
        auth.login("CDT14", "123", "10.0.0.2")
    assert exc6.value.status == 429

    # Different IP is not locked
    assert auth.login("CDT14", "123", "10.0.0.9").role == "OPERATOR"

    # After 5 minutes lock expires
    clock.advance(301.0)
    assert auth.login("CDT14", "123", "10.0.0.2").role == "OPERATOR"


def test_origin_check_allows_same_host_and_configured_origins_blocks_foreign(tmp_path: Path):
    auth, _ = _make_auth(tmp_path)
    assert auth.check_origin("http://127.0.0.1:8080", "127.0.0.1:8080") is True
    assert auth.check_origin("http://100.64.1.5:8080", "other:8080") is True
    assert auth.check_origin("https://evil.example", "127.0.0.1:8080") is False
    assert auth.check_origin(None, "127.0.0.1:8080") is False
