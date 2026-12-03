from __future__ import annotations

import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from adam_spine_bridge import (  # noqa: E402
    BridgeHealProtocolState,
    dispatch_tcp_line,
    parse_heal_ack_line,
    parse_heal_line,
)


def _simulate_old_spine_handle_line(line: str) -> bool:
    """Exact replica of dae927d adam_spine.py:1914 strict ESTOP matching."""
    s = line.strip()
    return s == "!" or s == "ESTOP"


def test_new_bridge_with_old_spine_estop_still_stops_robot():
    proto = BridgeHealProtocolState()

    # Before handshake (old spine never emits HEAL,)
    lines_pre = proto.build_estop_lines(origin="human_dash", heal_enabled=True)
    assert lines_pre == ["ESTOP\n"]
    assert any(_simulate_old_spine_handle_line(ln) for ln in lines_pre)

    # Even AFTER handshake, first line MUST STILL be exact legacy "ESTOP\n"
    assert proto.on_heal_line('HEAL,{"v":1,"boot_id":"a1b2c3d4","seq":1}') is not None
    lines_post = proto.build_estop_lines(origin="human_dash", heal_enabled=True)
    assert lines_post == ["ESTOP\n", "ESTOP_ORIGIN,human_dash\n"]
    assert _simulate_old_spine_handle_line(lines_post[0]) is True


def test_flag_off_estop_is_byte_identical_to_dae927d():
    proto = BridgeHealProtocolState()
    proto.on_heal_line('HEAL,{"v":1,"boot_id":"a1b2c3d4","seq":1}')
    assert proto.build_estop_lines(origin="human_dash", heal_enabled=False) == ["ESTOP\n"]


def test_handshake_resets_on_reconnect_and_requires_valid_heal_line():
    proto = BridgeHealProtocolState()
    assert proto.pi_heal_supported is False
    assert proto.on_heal_line("HEAL,not-json") is None
    assert proto.pi_heal_supported is False

    parsed = proto.on_heal_line('HEAL,{"v":1,"boot_id":"deadbeef","seq":3}')
    assert parsed is not None and parsed["seq"] == 3
    assert proto.pi_heal_supported is True

    proto.on_connect()
    assert proto.pi_heal_supported is False
    assert proto.build_estop_lines("human_dash", heal_enabled=True) == ["ESTOP\n"]


def test_parse_heal_and_heal_ack_lines():
    h = parse_heal_line('HEAL,{"v":1,"heal_state":"NORMAL"}\n')
    assert h == {"v": 1, "heal_state": "NORMAL"}
    assert parse_heal_line("ODOM,1,2,3") is None
    assert parse_heal_line("HEAL,{broken") is None

    ack = parse_heal_ack_line("HEAL_ACK,cmd-42,0,MANUAL_ESTOP_LATCHED,a1b2c3d4-0001\n")
    assert ack == {
        "cmd_id": "cmd-42",
        "ok": False,
        "code": "MANUAL_ESTOP_LATCHED",
        "epoch": "a1b2c3d4-0001",
    }
    assert parse_heal_ack_line("HEAL_ACK,short") is None


def test_dispatch_tcp_line_routes_known_and_ignores_unknown_safely():
    called: list[tuple[str, str]] = []
    handlers = {
        "odom": lambda ln: called.append(("odom", ln)),
        "scan2": lambda ln: called.append(("scan2", ln)),
        "state": lambda ln: called.append(("state", ln)),
        "scan": lambda ln: called.append(("scan", ln)),
        "final": lambda ln: called.append(("final", ln)),
        "face": lambda ln: called.append(("face", ln)),
    }

    # Simulate old bridge (no heal/heal_ack handlers registered): must not raise or call any handler
    assert dispatch_tcp_line('HEAL,{"v":1}', handlers) is False
    assert dispatch_tcp_line("HEAL_ACK,c1,1,OK,e1", handlers) is False
    assert called == []

    # With heal handlers registered
    handlers["heal"] = lambda ln: called.append(("heal", ln))
    handlers["heal_ack"] = lambda ln: called.append(("heal_ack", ln))
    assert dispatch_tcp_line('HEAL,{"v":1}', handlers) is True
    assert dispatch_tcp_line("HEAL_ACK,c1,1,OK,e1", handlers) is True
    assert [c[0] for c in called] == ["heal", "heal_ack"]
