"""Phase 3 Live Control tests: Hybrid-B2 AST parity, Preempt/Cancel/Resume, Teleop guards, E-STOP, Atomic Teachpoints."""

from __future__ import annotations

import ast
import math
from pathlib import Path
import threading
import time
from typing import Any

from fastapi.testclient import TestClient
import yaml

from cdt14_dashboard.app import create_app
from cdt14_dashboard.config import AppConfig, DEFAULT_STALE_THRESHOLDS_S, DEFAULT_WARN_THRESHOLDS_S, UserAccount
from cdt14_dashboard.hashpw import hash_password
from cdt14_dashboard.hybrid_goto import (
    AMCL_POST_SETTLE_S,
    FINAL_MAX_ATTEMPTS,
    FINAL_TIMEOUT_S,
    HybridGotoCoordinator,
    NAV2_WAIT_SERVER_TIMEOUT_S,
    REFINE_DIST_MAX_M,
    REFINE_DIST_MIN_M,
    REFINE_YAW_DEG,
    SETTLE_HOLD_S,
    SETTLE_MAX_WAIT_S,
    SETTLE_VX_THRESH_MPS,
    SETTLE_WZ_THRESH_RADPS,
)
from cdt14_dashboard.state import StateStore


class FakeRosControlBridge:
    """In-memory fake implementing RosControlPort + RosBridge control hooks for P3 tests."""

    def __init__(self) -> None:
        self.twists: list[tuple[float, float]] = []
        self.final_goals: list[tuple[float, float, float]] = []
        self.estop_calls = 0
        self.reset_estop_calls = 0
        self.cancel_nav2_calls = 0
        self.cancel_final_calls = 0
        self.nav2_goals: list[tuple[float, float, float]] = []
        self.cmd_vel_sub_ok = True
        self.nav2_available = True
        self.nav2_block_ev: threading.Event | None = None
        self.nav2_result = "SUCCEEDED"
        self.odom_vel = (0.0, 0.0)
        self.map_pose = (0.0, 0.0, 0.0, "tf", [0.001, 0.001])
        self.on_final_published: Any = None
        self._final_cb: Any = None

    def set_final_status_callback(self, cb: Any) -> None:
        self._final_cb = cb

    def has_cmd_vel_subscriber(self) -> bool:
        return self.cmd_vel_sub_ok

    def publish_twist(self, vx: float, wz: float) -> None:
        self.twists.append((vx, wz))

    def call_estop_sync(self) -> bool:
        self.estop_calls += 1
        return True

    def call_reset_estop_sync(self) -> tuple[bool, str]:
        self.reset_estop_calls += 1
        return True, "RESET_OK"

    def call_cancel_final_sync(self) -> bool:
        self.cancel_final_calls += 1
        return True

    def cancel_final_sync(self) -> bool:
        return self.call_cancel_final_sync()

    def clear_costmaps_sync(self) -> tuple[bool, str]:
        return True, "global:ok, local:ok"

    def wait_for_nav2_server(self, timeout_s: float) -> bool:
        return self.nav2_available

    def send_nav2_goal(
        self,
        tx: float,
        ty: float,
        tyaw: float,
        cancel_ev: threading.Event,
        on_feedback: Any = None,
    ) -> str:
        self.nav2_goals.append((tx, ty, tyaw))
        if on_feedback:
            on_feedback(1.2, 0)
        blk = self.nav2_block_ev
        if blk is not None:
            while not blk.is_set() and not cancel_ev.is_set():
                time.sleep(0.01)
            if cancel_ev.is_set():
                return "CANCELED"
        return self.nav2_result

    def cancel_nav2_goal(self) -> None:
        self.cancel_nav2_calls += 1

    def publish_final_goal(self, tx: float, ty: float, tyaw: float) -> None:
        self.final_goals.append((tx, ty, tyaw))
        if self.on_final_published is not None:
            self.on_final_published(len(self.final_goals), tx, ty, tyaw)

    def get_odom_vel(self) -> tuple[float, float]:
        return self.odom_vel

    def get_map_pose(self) -> tuple[float, float, float, str, list[float]]:
        return self.map_pose

    def map_metadata(self) -> dict[str, Any]:
        return {"image": "/api/nav/map.png", "resolution": 0.05, "origin": [0.0, 0.0, 0.0], "width": 10, "height": 10, "sha256": "abc"}

    def map_png_bytes(self) -> bytes:
        return b"\x89PNG\r\n\x1a\n"


def test_hybrid_b2_constants_parity_with_backup_dashboard_ast() -> None:
    """Spec §6.4: Verify 1:1 constants parity against adam_teachpoint_dashboard.py:run_hybrid_b2_goto."""
    ref_path = Path(__file__).resolve().parents[2] / "ROS2" / "scripts" / "adam_teachpoint_dashboard.py"
    assert ref_path.exists(), f"Missing reference file {ref_path}"
    tree = ast.parse(ref_path.read_text(encoding="utf-8"))

    fn_node = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "run_hybrid_b2_goto":
            fn_node = node
            break
    assert fn_node is not None, "run_hybrid_b2_goto not found in reference file"

    # Extract all numeric literals inside run_hybrid_b2_goto
    nums: set[float | int] = set()
    for n in ast.walk(fn_node):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            nums.add(n.value)

    expected_constants = [
        NAV2_WAIT_SERVER_TIMEOUT_S,  # 3.0
        SETTLE_MAX_WAIT_S,           # 3.0
        SETTLE_VX_THRESH_MPS,        # 0.02
        SETTLE_WZ_THRESH_RADPS,      # 0.04
        SETTLE_HOLD_S,               # 0.35
        FINAL_MAX_ATTEMPTS,          # 2
        FINAL_TIMEOUT_S,             # 22.0
        AMCL_POST_SETTLE_S,          # 0.40
        REFINE_DIST_MIN_M,           # 0.025
        REFINE_DIST_MAX_M,           # 0.25
        REFINE_YAW_DEG,              # 1.5
    ]
    for c in expected_constants:
        assert c in nums, f"Constant {c} diverged from adam_teachpoint_dashboard.run_hybrid_b2_goto (found: {sorted(nums)})"


def test_hybrid_goto_refine_pass_and_preempt_and_estop_resume() -> None:
    st = StateStore(DEFAULT_STALE_THRESHOLDS_S, DEFAULT_WARN_THRESHOLDS_S, empty_defaults=True)
    ros = FakeRosControlBridge()
    results: list[dict[str, Any]] = []
    coord = HybridGotoCoordinator(ros, st, on_nav_result=results.append, sleep_fn=lambda _s: None)

    # 1) First FINAL leaves 8 cm residual -> triggers 2nd REFINE_PI5 pass -> 1 cm residual -> SUCCEEDED
    def _on_final(attempt_n: int, tx: float, ty: float, tyaw: float) -> None:
        if attempt_n == 1:
            ros.map_pose = (tx + 0.08, ty, tyaw, "tf", [0.001, 0.001])
        else:
            ros.map_pose = (tx + 0.01, ty, tyaw, "tf", [0.001, 0.001])
        coord.on_final_status({"status": "DONE"})

    ros.on_final_published = _on_final
    coord.start_goto("diem_1", [2.0, 1.0, 0.0])
    deadline = time.monotonic() + 3.0
    while st.nav["state"] != "SUCCEEDED" and time.monotonic() < deadline:
        time.sleep(0.01)
    assert st.nav["state"] == "SUCCEEDED"
    assert len(ros.final_goals) == 2
    assert results and results[-1]["state"] == "SUCCEEDED"

    # 2) Preempt: start A (blocked in Nav2), then immediately preempt with B
    ros.nav2_block_ev = threading.Event()
    coord.start_goto("diem_1", [2.0, 1.0, 0.0])
    time.sleep(0.05)
    assert st.nav["state"] == "NAVIGATING"

    # Now release block for B and preempt
    ros.final_goals.clear()
    ros.on_final_published = lambda _n, tx, ty, tyaw: (
        setattr(ros, "map_pose", (tx, ty, tyaw, "tf", [0.0, 0.0])),
        coord.on_final_status({"status": "DONE"}),
    )
    ros.nav2_block_ev = None
    coord.start_goto("diem_2", [3.0, -1.0, 1.57])
    deadline = time.monotonic() + 3.0
    while st.nav["state"] != "SUCCEEDED" and time.monotonic() < deadline:
        time.sleep(0.01)
    assert st.nav["goal"] == "diem_2"
    assert st.nav["state"] == "SUCCEEDED"
    assert ros.cancel_nav2_calls >= 1
    assert ros.cancel_final_calls >= 1

    # 3) E-STOP pause -> PAUSED_ESTOP -> resume() -> SUCCEEDED
    ros.nav2_block_ev = threading.Event()
    coord.start_goto("home", [0.0, 0.0, 0.0])
    time.sleep(0.05)
    coord.cancel("estop")
    assert st.nav["state"] == "PAUSED_ESTOP"
    ros.nav2_block_ev = None
    coord.resume()
    deadline = time.monotonic() + 3.0
    while st.nav["state"] != "SUCCEEDED" and time.monotonic() < deadline:
        time.sleep(0.01)
    assert st.nav["goal"] == "home"
    assert st.nav["state"] == "SUCCEEDED"


def test_p3_live_api_teleop_guards_estop_and_atomic_teachpoint(tmp_path: Path) -> None:
    wp_maps = tmp_path / "maps_wp.yaml"
    wp_cfg = tmp_path / "cfg_wp.yaml"
    init_doc = {
        "schema_version": 2,
        "map_id": "lab_square_map",
        "source_map_sha256": "deadbeef",
        "waypoints": {"home": {"name": "Home", "pose": [0.0, 0.0, 0.0]}},
    }
    wp_maps.write_text(yaml.safe_dump(init_doc), encoding="utf-8")
    wp_cfg.write_text(yaml.safe_dump(init_doc), encoding="utf-8")

    cfg = AppConfig(
        mock=False,
        read_only=False,
        var_dir=tmp_path / "var",
        users={
            "CDT14": UserAccount("CDT14", hash_password("123"), "OPERATOR"),
            "fmeiuh": UserAccount("fmeiuh", hash_password("12345"), "VIEWER"),
        },
        allowed_hosts=("127.0.0.1", "localhost", "testserver"),
    )
    ros = FakeRosControlBridge()
    ros.map_pose = (1.2345, -2.3456, 0.7854, "tf", [0.002, 0.003])
    app = create_app(cfg, backup_check=lambda: False, ros_bridge_override=ros, waypoints_paths=(wp_maps, wp_cfg))
    hdr = {"Origin": "http://testserver"}

    with TestClient(app) as c_op, TestClient(app) as c_vw:
        assert c_op.post("/api/auth/login", json={"user": "CDT14", "password": "123"}, headers=hdr).status_code == 200
        assert c_vw.post("/api/auth/login", json={"user": "fmeiuh", "password": "12345"}, headers=hdr).status_code == 200
        assert c_op.post("/api/control/lease", json={"action": "acquire"}, headers=hdr).status_code == 200

        # Teleop blocked if collision_monitor subscriber missing, or esp32/odom/scan stale (B2)
        ros.cmd_vel_sub_ok = False
        app.state.state_store.mark_rx("esp32")
        app.state.state_store.mark_rx("odom")
        app.state.state_store.mark_rx("scan")
        with c_op.websocket_connect("/ws", headers=hdr) as ws:
            ws.receive_json()  # hello
            ws.send_json({"t": "teleop_cmd", "vx": 0.2, "wz": 0.0, "seq": 1})
            toast = ws.receive_json()
            while toast.get("t") != "event":
                toast = ws.receive_json()
            assert toast["data"]["code"] == "COLLISION_MONITOR_MISSING"

            # Enable subscriber -> teleop accepted and watchdog publishes clamped Twist to /cmd_vel_smoothed
            ros.cmd_vel_sub_ok = True
            ws.send_json({"t": "teleop_cmd", "vx": 0.9, "wz": 0.1, "seq": 2})
            time.sleep(0.12)
            assert any(abs(vx - 0.30) < 1e-6 and abs(wz - 0.1) < 1e-6 for vx, wz in ros.twists)

        # Verify odom stale & scan stale block teleop (B2)
        app.state.state_store.mark_rx_at("odom", time.monotonic() - 2.0)
        app.state.hub._last_toast_at.clear()
        with c_op.websocket_connect("/ws", headers=hdr) as ws:
            ws.receive_json()
            ws.send_json({"t": "teleop_cmd", "vx": 0.15, "wz": 0.0, "seq": 10})
            toast = ws.receive_json()
            while toast.get("t") != "event":
                toast = ws.receive_json()
            assert toast["data"]["code"] == "ODOM_STALE"

        app.state.state_store.mark_rx("odom")
        app.state.state_store.mark_rx_at("scan", time.monotonic() - 3.0)
        app.state.hub._last_toast_at.clear()
        with c_op.websocket_connect("/ws", headers=hdr) as ws:
            ws.receive_json()
            ws.send_json({"t": "teleop_cmd", "vx": 0.15, "wz": 0.0, "seq": 11})
            toast = ws.receive_json()
            while toast.get("t") != "event":
                toast = ws.receive_json()
            assert toast["data"]["code"] == "SCAN_STALE"

        # Teachpoint save guards (B3): TF stale, robot moving, AMCL cov high, regex, overwrite protection + .bak
        r_stale = c_op.post("/api/nav/teachpoints", json={"name": "diem_test"}, headers=hdr)
        assert r_stale.status_code == 409
        assert r_stale.json()["error"]["code"] == "POSE_STALE"

        app.state.state_store.mark_rx("tf")
        ros.odom_vel = (0.10, 0.0)
        r_mov = c_op.post("/api/nav/teachpoints", json={"name": "diem_test"}, headers=hdr)
        assert r_mov.status_code == 409 and r_mov.json()["error"]["code"] == "ROBOT_MOVING"
        ros.odom_vel = (0.0, 0.0)

        ros.map_pose = (1.2345, -2.3456, 0.7854, "tf", [0.08, 0.01])
        r_cov = c_op.post("/api/nav/teachpoints", json={"name": "diem_test"}, headers=hdr)
        assert r_cov.status_code == 409 and r_cov.json()["error"]["code"] == "AMCL_COV_HIGH"
        ros.map_pose = (1.2345, -2.3456, 0.7854, "tf", [0.002, 0.003])

        # Spec regex ^[a-z][a-z0-9_]{1,23}$ rejects hyphen or leading digit
        assert c_op.post("/api/nav/teachpoints", json={"name": "1bad"}, headers=hdr).status_code == 400
        assert c_op.post("/api/nav/teachpoints", json={"name": "bad-name"}, headers=hdr).status_code == 400

        # Existing 'home' blocked without overwrite=True (409 TEACHPOINT_EXISTS)
        r_ex = c_op.post("/api/nav/teachpoints", json={"name": "home"}, headers=hdr)
        assert r_ex.status_code == 409 and r_ex.json()["error"]["code"] == "TEACHPOINT_EXISTS"

        # Overwrite=True succeeds, creates .bak, and returns old_pose
        r_ov = c_op.post("/api/nav/teachpoints", json={"name": "home", "overwrite": True}, headers=hdr)
        assert r_ov.status_code == 200 and r_ov.json()["old_pose"] == [0.0, 0.0, 0.0]
        assert wp_maps.with_suffix(".yaml.bak").exists()
        assert wp_cfg.with_suffix(".yaml.bak").exists()

        # New teachpoint atomic dual-file save succeeds
        r_save = c_op.post("/api/nav/teachpoints", json={"name": "diem_test"}, headers=hdr)
        assert r_save.status_code == 200
        for f in (wp_maps, wp_cfg):
            doc = yaml.safe_load(f.read_text(encoding="utf-8"))
            assert "diem_test" in doc["waypoints"]
            assert doc["waypoints"]["diem_test"]["pose"] == [1.2345, -2.3456, 0.7854]

        # Switch to AUTO -> Goto -> VIEWER triggers E-STOP -> OPERATOR resets -> Resume
        assert c_op.post("/api/control/mode", json={"mode": "AUTO"}, headers=hdr).status_code == 200
        ros.nav2_block_ev = threading.Event()
        assert c_op.post("/api/nav/goto", json={"name": "home"}, headers=hdr).status_code == 200
        time.sleep(0.05)

        r_estop = c_vw.post("/api/control/estop", json={"source": "button"}, headers=hdr)
        assert r_estop.status_code == 200
        assert r_estop.json()["robot_ack"] is True
        assert ros.estop_calls == 1
        assert app.state.state_store.nav["state"] == "PAUSED_ESTOP"

        assert c_vw.post("/api/control/estop/reset", json={"hold_ms": 1200}, headers=hdr).status_code == 403
        r_rst = c_op.post("/api/control/estop/reset", json={"hold_ms": 1200}, headers=hdr)
        assert r_rst.status_code == 200
        assert r_rst.json()["estop"] is False
        assert ros.reset_estop_calls == 1

        # Resume after E-STOP reset
        ros.nav2_block_ev = None
        ros.on_final_published = lambda _n, tx, ty, tyaw: (
            setattr(ros, "map_pose", (tx, ty, tyaw, "tf", [0.0, 0.0])),
            app.state.hybrid_goto.on_final_status({"status": "DONE"}),
        )
        assert c_op.post("/api/nav/resume", headers=hdr).status_code == 200
        deadline = time.monotonic() + 3.0
        while app.state.state_store.nav["state"] != "SUCCEEDED" and time.monotonic() < deadline:
            time.sleep(0.01)
        assert app.state.state_store.nav["state"] == "SUCCEEDED"

        # P4 Media/AI write routes still return 503 UPSTREAM_UNAVAILABLE in P3
        r_p4 = c_op.post("/api/media/mic", json={"enabled": False}, headers=hdr)
        assert r_p4.status_code == 503
        assert r_p4.json()["error"]["code"] == "UPSTREAM_UNAVAILABLE"


def test_b1_inflight_nav2_goal_canceled_when_accepted_after_cancel() -> None:
    """B1: Goal accepted AFTER cancel_ev fires must still invoke cancel_goal_async()."""
    from cdt14_dashboard.ros_node import RosBridge, cancel_inflight_goal_future

    class _FakeGoalHandle:
        def __init__(self, accepted: bool = True) -> None:
            self.accepted = accepted
            self.canceled = 0

        def cancel_goal_async(self) -> None:
            self.canceled += 1

    class _FakeFuture:
        def __init__(self) -> None:
            self._done = False
            self._res: Any = None
            self._cbs: list[Any] = []

        def done(self) -> bool:
            return self._done

        def result(self) -> Any:
            return self._res

        def add_done_callback(self, cb: Any) -> None:
            self._cbs.append(cb)

        def resolve(self, res: Any) -> None:
            self._done = True
            self._res = res
            for cb in list(self._cbs):
                cb(self)

    fut = _FakeFuture()
    cancel_inflight_goal_future(fut)
    gh = _FakeGoalHandle(accepted=True)
    # Nav2 accepts the goal 200ms AFTER operator pressed Cancel/E-STOP
    fut.resolve(gh)
    assert gh.canceled == 1

    # Also verify B2 node_name check rejects `ros2 topic echo` and requires `collision_monitor`
    class _FakeSubInfo:
        def __init__(self, node_name: str) -> None:
            self.node_name = node_name

    class _FakeNode:
        def __init__(self, names: list[str]) -> None:
            self._names = names

        def get_subscriptions_info_by_topic(self, _topic: str) -> list[Any]:
            return [_FakeSubInfo(n) for n in self._names]

    st = StateStore(DEFAULT_STALE_THRESHOLDS_S, DEFAULT_WARN_THRESHOLDS_S, empty_defaults=True)
    rb = RosBridge(st, read_only=False)
    rb._node = _FakeNode(["_ros2cli_12345"])
    assert rb.has_cmd_vel_subscriber() is False
    rb._node = _FakeNode(["_ros2cli_12345", "collision_monitor"])
    assert rb.has_cmd_vel_subscriber() is True

