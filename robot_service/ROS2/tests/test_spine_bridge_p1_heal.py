from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from adam_spine_bridge import format_heal_cmd_to_tcp  # noqa: E402


def test_format_heal_cmd_rejects_non_estop_before_handshake():
    lines, err = format_heal_cmd_to_tcp(
        {"cmd": "ACK_AND_RESUME", "cmd_id": "c1", "key": "*", "operator": "CDT14"},
        pi_heal_supported=False,
    )
    assert lines is None and err == "PI_HEAL_UNSUPPORTED"


def test_format_heal_cmd_estop_always_sends_legacy_first_even_before_handshake():
    lines_pre, err_pre = format_heal_cmd_to_tcp(
        {"cmd": "ESTOP", "origin": "human_tablet"},
        pi_heal_supported=False,
    )
    assert err_pre is None and lines_pre == ["ESTOP\n"]

    lines_post, err_post = format_heal_cmd_to_tcp(
        {"cmd": "ESTOP", "origin": "human_tablet"},
        pi_heal_supported=True,
    )
    assert err_post is None and lines_post == ["ESTOP\n", "ESTOP_ORIGIN,human_tablet\n"]


def test_format_heal_cmd_all_p1_verbs_after_handshake():
    assert format_heal_cmd_to_tcp(
        {"cmd": "ACK_AND_RESUME", "cmd_id": "c1", "key": "esp:STALL1", "operator": "CDT14"},
        pi_heal_supported=True,
    ) == (["ACK_AND_RESUME,c1,esp:STALL1,CDT14\n"], None)

    assert format_heal_cmd_to_tcp(
        {"cmd": "RESET_ESTOP", "cmd_id": "c2", "operator": "CDT14"},
        pi_heal_supported=True,
    ) == (["RESET_ESTOP,c2,CDT14\n"], None)

    assert format_heal_cmd_to_tcp(
        {"cmd": "RECOVER_BEGIN", "cmd_id": "c3", "epoch": "new", "reason": "nav_aborted"},
        pi_heal_supported=True,
    ) == (["RECOVER_BEGIN,c3,new,nav_aborted\n"], None)

    assert format_heal_cmd_to_tcp(
        {"cmd": "RECOVER_EXTEND", "cmd_id": "c4", "epoch": "a1b2c3d4-0001"},
        pi_heal_supported=True,
    ) == (["RECOVER_EXTEND,c4,a1b2c3d4-0001\n"], None)

    assert format_heal_cmd_to_tcp(
        {"cmd": "RECOVER_END", "cmd_id": "c5", "epoch": "a1b2c3d4-0001", "outcome": "ok"},
        pi_heal_supported=True,
    ) == (["RECOVER_END,c5,a1b2c3d4-0001,ok\n"], None)

    assert format_heal_cmd_to_tcp(
        {"cmd": "AUTO_CLEAR", "cmd_id": "c6", "epoch": "a1b2c3d4-0001", "fault": 1},
        pi_heal_supported=True,
    ) == (["AUTO_CLEAR,c6,a1b2c3d4-0001,1\n"], None)

    assert format_heal_cmd_to_tcp(
        {"cmd": "LEASE_MIRROR", "active": True},
        pi_heal_supported=True,
    ) == (["LEASE_MIRROR,1\n"], None)
