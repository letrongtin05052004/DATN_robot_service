"""Phase 5 tests: Option 1 NavStackManager (AUTO=ON, MANUAL=OFF), MANUAL obstacle guard,
audit size rotation & pruning, diagnostic bundle, and Gate G5 security invariants.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from pathlib import Path
import signal
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import pytest

from cdt14_dashboard.app import create_app
from cdt14_dashboard.audit import AuditLogger, TZ_VN
from cdt14_dashboard.hashpw import hash_password
from cdt14_dashboard.config import AppConfig, PACKAGE_DIR, UserAccount
from cdt14_dashboard.nav_manager import NavStackManager
from cdt14_dashboard.ros_node import RosBridge
from cdt14_dashboard.state import StateStore


def _make_live_cfg(tmp_path: Path, *, auto_manage_nav: bool = True) -> AppConfig:
    return AppConfig(
        mock=False,
        read_only=False,
        var_dir=tmp_path / "var",
        users={
            "CDT14": UserAccount("CDT14", hash_password("123"), "OPERATOR"),
            "fmeiuh": UserAccount("fmeiuh", hash_password("12345"), "VIEWER"),
        },
        auto_manage_nav=auto_manage_nav,
        spine_host="100.76.109.87",
    )


class _FakeProc:
    def __init__(self, pid: int = 42424) -> None:
        self.pid = pid
        self.returncode: int | None = None
        self.signals: list[int] = []

    def poll(self) -> int | None:
        return self.returncode

    def send_signal(self, sig: int) -> None:
        self.signals.append(sig)
        if sig in (signal.SIGINT, signal.SIGTERM, signal.SIGKILL):
            self.returncode = 0

    def wait(self, timeout: float | None = None) -> int:
        return 0 if self.returncode is None else self.returncode


@pytest.mark.asyncio
async def test_nav_stack_manager_auto_start_manual_stop_and_pose_restore(tmp_path: Path, monkeypatch):
    state = StateStore({}, {}, empty_defaults=True)
    fake_proc = _FakeProc(pid=55123)
    spawned_cmds: list[list[str]] = []

    def _fake_popen(cmd, **_kwargs):
        spawned_cmds.append(cmd)
        return fake_proc

    # Fake ROS bridge: bridge already running -> launch_bridge:=false; nav2 becomes ready on 2nd poll
    nav_ready = {"val": False}
    restored_poses: list[tuple[float, float, float]] = []

    class _FakeRos:
        def has_node(self, name: str) -> bool:
            return name == "adam_spine_bridge"

        def has_cmd_vel_subscriber(self) -> bool:
            return nav_ready["val"]

        def get_map_pose(self):
            return (1.25, -0.45, 0.78, "amcl", [0.02, 0.02])

        def publish_initial_pose(self, x: float, y: float, yaw: float) -> bool:
            restored_poses.append((x, y, yaw))
            return True

    # Intercept os.getpgid / os.killpg so _terminate_process_group signals our fake process
    monkeypatch.setattr("cdt14_dashboard.nav_manager.os.getpgid", lambda pid: pid)
    procs_by_pid = {fake_proc.pid: fake_proc}
    monkeypatch.setattr(
        "cdt14_dashboard.nav_manager.os.killpg",
        lambda pgid, sig: procs_by_pid[pgid].send_signal(sig) if pgid in procs_by_pid else None,
    )

    mgr = NavStackManager(
        state,
        var_dir=tmp_path / "var",
        spine_host="100.76.109.87",
        enabled=True,
        ros_bridge=_FakeRos(),
        popen_factory=_fake_popen,
    )

    st1 = await mgr.start_auto()
    assert st1["state"] == "starting"
    assert len(spawned_cmds) == 1
    assert "launch_bridge:=false" in spawned_cmds[0][2]
    assert "launch_nav_bridge:=true" in spawned_cmds[0][2]
    assert "rviz:=false" in spawned_cmds[0][2]

    # Nav2 comes up -> active
    nav_ready["val"] = True
    await asyncio.sleep(0.5)
    assert mgr.status()["state"] == "active"

    # Switch back to MANUAL -> saves AMCL pose & stops Nav2 cleanly
    st2 = await mgr.stop_auto()
    assert st2["state"] == "stopped"
    assert st2["has_saved_pose"] is True
    assert fake_proc.returncode == 0
    assert state.nav["stack_state"] == "stopped"

    # Gate G5: shutdown(preserve_running=True) must NOT kill an active AUTO stack
    fake_proc2 = _FakeProc(pid=55124)
    procs_by_pid[fake_proc2.pid] = fake_proc2
    nav_ready["val"] = False

    def _fake_popen2(cmd, **_kwargs):
        return fake_proc2

    mgr._popen = _fake_popen2
    await mgr.start_auto()
    nav_ready["val"] = True
    await asyncio.sleep(1.1)
    assert restored_poses == [(1.25, -0.45, 0.78)]
    await mgr.shutdown(preserve_running=True)
    assert fake_proc2.returncode is None  # Still alive across Gateway restart!


def test_mode_endpoint_triggers_nav_manager_and_diag_bundle_clean(tmp_path: Path):
    cfg = _make_live_cfg(tmp_path, auto_manage_nav=True)
    calls: list[str] = []

    class _FakeNavMgr:
        enabled = True

        async def start_auto(self):
            calls.append("start_auto")
            return {"enabled": True, "state": "starting", "pid": 999, "error": "", "has_saved_pose": False}

        async def stop_auto(self):
            calls.append("stop_auto")
            return {"enabled": True, "state": "stopped", "pid": None, "error": "", "has_saved_pose": False}

        def status(self):
            return {"enabled": True, "state": "stopped", "pid": None, "error": "", "has_saved_pose": False}

        async def shutdown(self, *, preserve_running: bool = True):
            calls.append(f"shutdown:{preserve_running}")

    fake_ros = SimpleNamespace(
        publish_twist=lambda _vx, _wz: None,
        call_estop_sync=lambda: True,
        call_reset_estop_sync=lambda: (True, "ok"),
        call_cancel_final_sync=lambda: True,
        cancel_final_sync=lambda: True,
        cancel_nav2_goal=lambda: None,
        has_cmd_vel_subscriber=lambda: False,
        has_direct_cmd_vel_subscriber=lambda: True,
        map_metadata=lambda: {"width": 0, "height": 0},
        map_png_bytes=lambda: b"",
        get_odom_vel=lambda: (0.0, 0.0),
        get_map_pose=lambda: (0.0, 0.0, 0.0, "unknown", [0.0, 0.0]),
        set_final_status_callback=lambda _cb: None,
    )

    app = create_app(
        cfg,
        backup_check=lambda: False,
        ros_bridge_override=fake_ros,
        nav_manager_override=_FakeNavMgr(),
    )

    with TestClient(app, base_url="http://127.0.0.1:8080") as client:
        orig = {"Origin": "http://127.0.0.1:8080"}
        r = client.post("/api/auth/login", json={"user": "CDT14", "password": "123"}, headers=orig)
        assert r.status_code == 200
        # Gate G5 cookie security check
        set_cookie = r.headers.get("set-cookie", "").lower()
        assert "httponly" in set_cookie
        assert ("samesite=lax" in set_cookie or "samesite=strict" in set_cookie)
        hdrs = dict(orig)

        assert client.post("/api/control/lease", json={"action": "acquire"}, headers=hdrs).status_code == 200
        r_auto = client.post("/api/control/mode", json={"mode": "AUTO"}, headers=hdrs)
        assert r_auto.status_code == 200
        assert r_auto.json()["nav_stack"]["state"] == "starting"

        r_man = client.post("/api/control/mode", json={"mode": "MANUAL"}, headers=hdrs)
        assert r_man.status_code == 200
        assert r_man.json()["nav_stack"]["state"] == "stopped"

        bundle = client.get("/api/diag/bundle").json()
        assert bundle["ok"] is True
        assert "nav_stack" in bundle
        assert "recent_audit" in bundle
        assert "DEEPSEEK_API_KEY" not in str(bundle)

    assert "start_auto" in calls
    assert "stop_auto" in calls
    assert "shutdown:True" in calls


def test_manual_direct_cmd_vel_lidar_obstacle_stop(monkeypatch):
    import sys
    import types

    class _FakeVec3:
        def __init__(self) -> None:
            self.x = 0.0
            self.y = 0.0
            self.z = 0.0

    class _FakeTwist:
        def __init__(self) -> None:
            self.linear = _FakeVec3()
            self.angular = _FakeVec3()

    fake_gm = types.ModuleType("geometry_msgs")
    fake_gm_msg = types.ModuleType("geometry_msgs.msg")
    fake_gm_msg.Twist = _FakeTwist  # type: ignore[attr-defined]
    fake_gm.msg = fake_gm_msg  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "geometry_msgs", fake_gm)
    monkeypatch.setitem(sys.modules, "geometry_msgs.msg", fake_gm_msg)

    state = StateStore({}, {}, empty_defaults=True)
    rb = RosBridge(state, read_only=False)
    pub_direct = MagicMock()
    rb._pub_cmd_direct = pub_direct
    rb._pub_cmd = MagicMock()
    rb.has_cmd_vel_subscriber = lambda: False  # collision_monitor OFF (MANUAL mode)

    # Obstacle at 0.25m (< 0.35m) -> forward vx clamped to 0.0, wz preserved
    state.update_section("scan", {"front_min_m": 0.25})
    rb.publish_twist(0.20, 0.30)
    assert pub_direct.publish.called
    msg = pub_direct.publish.call_args[0][0]
    assert msg.linear.x == 0.0
    assert msg.angular.z == pytest.approx(0.30)
    assert state.collision["state"] == "stop"

    # Reverse motion still allowed to back away from obstacle
    rb.publish_twist(-0.10, 0.0)
    msg_rev = pub_direct.publish.call_args[0][0]
    assert msg_rev.linear.x == pytest.approx(-0.10)


def test_audit_size_rotation_and_retention_pruning(tmp_path: Path):
    audit = AuditLogger(tmp_path / "var", retention_days=7, max_bytes=1024)
    for i in range(25):
        audit.record(user="CDT14", role="OPERATOR", ip="127.0.0.1", action=f"test.ev.{i}", args={"pad": "x" * 60})
    rotated = sorted((tmp_path / "var").glob("audit-*.jsonl"))
    assert len(rotated) >= 2

    # Create an old rotated file (older than 7 days) and ensure prune removes it
    old_day = (datetime.now(TZ_VN) - timedelta(days=10)).strftime("%Y%m%d")
    old_file = tmp_path / "var" / f"audit-{old_day}.1.jsonl"
    old_file.write_text("{}\n", encoding="utf-8")
    removed = audit.prune_old_files()
    assert removed >= 1
    assert not old_file.exists()


def test_gate_g5_static_assets_contain_no_secrets_or_hashes():
    static_dir = PACKAGE_DIR / "static"
    for p in static_dir.iterdir():
        if not p.is_file():
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        assert "$argon2id$" not in text
        assert "sk-" not in text
        assert "DEEPSEEK_API_KEY" not in text
        assert "CDT14_INTERNAL_TOKEN" not in text
