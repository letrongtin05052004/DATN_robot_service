from __future__ import annotations

import configparser
from pathlib import Path

DEPLOY_DIR = Path(__file__).resolve().parents[1] / "deploy"


def _load_unit(name: str) -> configparser.ConfigParser:
    cp = configparser.ConfigParser(strict=False, interpolation=None)
    cp.optionxform = str  # preserve case for systemd keys
    cp.read(DEPLOY_DIR / name, encoding="utf-8")
    return cp


def test_auto_restarting_laptop_units_have_startlimit_in_unit_section():
    for unit_name in (
        "adam-base.service",
        "adam-ai.service",
        "cdt14-dashboard.service",
        "adam-supervisor.service",
    ):
        cp = _load_unit(unit_name)
        assert cp["Unit"].get("StartLimitIntervalSec") == "300", f"{unit_name} missing [Unit] StartLimitIntervalSec"
        assert cp["Unit"].get("StartLimitBurst") == "5", f"{unit_name} missing [Unit] StartLimitBurst"
        # B11 guard: StartLimit* MUST NOT be placed in [Service]
        assert "StartLimitIntervalSec" not in cp["Service"], f"{unit_name} put StartLimitIntervalSec in [Service]"
        assert "StartLimitBurst" not in cp["Service"], f"{unit_name} put StartLimitBurst in [Service]"


def test_adam_nav2_keeps_restart_no():
    cp = _load_unit("adam-nav2.service")
    assert cp["Service"].get("Restart") == "no"
