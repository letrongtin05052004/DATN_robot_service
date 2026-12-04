from __future__ import annotations

import ast
from pathlib import Path

from robot_service.cdt14_dashboard.ros_node import RosBridge
from robot_service.cdt14_dashboard.state import StateStore

SUPERVISOR_DIR = Path(__file__).resolve().parent.parent / "supervisor"

FORBIDDEN_CALLS = {
    "reset_estop",
    "call_reset_estop_sync",
    "call_estop_sync",
    "publish_twist",
    "send_cmd",
    "send_nav2_goal",
    "publish_final_goal",
    "start_goto",
    "reinitialize_global_localization",
    "reinitialize_global_localization_sync",
    "global_localize",
}

FORBIDDEN_TOPICS_OR_SERVICES = {
    "/cmd_vel",
    "/cmd_vel_smoothed",
    "/adam/estop",
    "/adam/reset_estop",
    "/adam/final_goal",
    "/reinitialize_global_localization",
    "RESET_ESTOP",
}


def test_supervisor_package_has_zero_forbidden_authority_calls_or_topics():
    py_files = sorted(SUPERVISOR_DIR.glob("*.py"))
    assert py_files, "supervisor/ package must contain Python files"

    violations: list[str] = []
    for path in py_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                fn = node.func
                name = fn.attr if isinstance(fn, ast.Attribute) else (fn.id if isinstance(fn, ast.Name) else "")
                if name in FORBIDDEN_CALLS:
                    violations.append(f"{path.name}:{node.lineno}: forbidden call `{name}`")
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if node.value in FORBIDDEN_TOPICS_OR_SERVICES:
                    violations.append(f"{path.name}:{node.lineno}: forbidden topic/service literal `{node.value}`")

    assert violations == [], "Supervisor authority boundary violations:\n" + "\n".join(violations)


def test_ros_bridge_recovery_only_refuses_estop_reset_and_twist():
    bridge = RosBridge(
        StateStore(empty_defaults=True),
        read_only=False,
        recovery_only=True,
        node_name="adam_supervisor_gw",
    )
    assert bridge.recovery_only is True
    assert bridge.node_name == "adam_supervisor_gw"
    assert bridge.call_estop_sync() is False
    ok_r, msg_r = bridge.call_reset_estop_sync()
    assert ok_r is False and "recovery_only" in msg_r
    import threading

    assert bridge.send_nav2_goal(1.0, 2.0, 0.0, threading.Event()) == "RECOVERY_ONLY_FORBIDDEN"
    # publish_twist and publish_final_goal must be safe no-ops
    bridge.publish_twist(0.2, 0.0)
    bridge.publish_final_goal(1.0, 2.0, 0.0)
    assert bridge._pub_cmd is None
    assert bridge._pub_cmd_direct is None
    assert bridge._pub_final is None
    assert bridge._estop_cli is None
    assert bridge._reset_estop_cli is None
    assert bridge._global_loc_cli is None
