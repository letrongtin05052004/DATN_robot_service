"""Unit tests for Task 1: hashpw, config, and audit logger."""

from __future__ import annotations

import json
from pathlib import Path

from cdt14_dashboard.audit import AuditLogger
from cdt14_dashboard.config import load_config
from cdt14_dashboard.hashpw import hash_password, verify_password, write_default_toml


def test_pbkdf2_roundtrip_and_wrong_password():
    encoded = hash_password("123", iterations=1000)
    assert encoded.startswith("pbkdf2_sha256$1000$")
    assert verify_password("123", encoded) is True
    assert verify_password("124", encoded) is False
    assert verify_password("123", "not-a-valid-hash") is False
    assert verify_password("", encoded) is False


def test_load_config_reads_toml_and_env_override(tmp_path: Path):
    toml_path = write_default_toml(tmp_path / "cdt14.toml", iterations=1000)
    assert (toml_path.stat().st_mode & 0o777) == 0o600

    cfg = load_config(toml_path=toml_path, env={})
    assert set(cfg.users.keys()) == {"CDT14", "fmeiuh"}
    assert cfg.users["CDT14"].role == "OPERATOR"
    assert verify_password("123", cfg.users["CDT14"].password_hash)
    assert cfg.users["fmeiuh"].role == "VIEWER"
    assert verify_password("12345", cfg.users["fmeiuh"].password_hash)
    assert (cfg.vx_min, cfg.vx_max) == (-0.15, 0.50)
    assert (cfg.wz_min, cfg.wz_max) == (-0.85, 0.85)

    override_hash = hash_password("custom99", iterations=1000)
    cfg2 = load_config(
        toml_path=toml_path,
        env={"CDT14_USERS_JSON": json.dumps({"admin": {"hash": override_hash, "role": "OPERATOR"}})},
    )
    assert list(cfg2.users.keys()) == ["admin"]
    assert verify_password("custom99", cfg2.users["admin"].password_hash)


def test_audit_logger_appends_jsonl_with_tz(tmp_path: Path):
    logger = AuditLogger(tmp_path)
    e1 = logger.record(
        user="CDT14",
        role="OPERATOR",
        ip="127.0.0.1",
        action="nav.goto",
        args={"name": "diem_1"},
        result="accepted",
        lease="L-1a2b",
    )
    e2 = logger.record(
        user="fmeiuh",
        role="VIEWER",
        ip="127.0.0.1",
        action="control.estop",
        args={"source": "button"},
        result="ok",
    )
    assert "+07:00" in e1["ts"]
    files = list(tmp_path.glob("audit-*.jsonl"))
    assert len(files) == 1
    lines = files[0].read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    parsed = [json.loads(line) for line in lines]
    assert parsed[0]["action"] == "nav.goto"
    assert parsed[1]["action"] == "control.estop"
    assert len(logger.recent()) == 2
