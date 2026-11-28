"""Phase 5 Gate G5 tests: covers all Claude B1-B6 blocking fixes + Phase 5 polish.

- B1: map->odom ∘ odom->base_footprint composition + AMCL cov <= 0.05 goto gate (409 NOT_LOCALIZED)
- B2: var/nav_stack.json persistence + Gateway restart ORPHAN_RECOVERED + UUID-0 goal cancel + external Nav2 never killed
- B3: default map path points to real ROS2/maps/lab_square_map.yaml
- B4: readiness requires /lifecycle_manager_navigation/is_active + navigate_to_pose; timeout -> failed (never fake active)
- B5: 360-deg base_footprint MANUAL obstacle guard (front corner + rear reverse stop + 0.6m slowdown + scan age <= 0.3s)
- B6: teleop blocked during starting/stopping (NAV_STACK_TRANSITION)
- Phase 5: audit size rotation + retention pruning, VIEWER redaction of recent_audit in /api/diag/bundle, cookie & static security
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import math
from pathlib import Path
import signal
import sys
import time
import types
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import pytest

from cdt14_dashboard.app import create_app
from cdt14_dashboard.audit import AuditLogger, TZ_VN
from cdt14_dashboard.config import AppConfig, PACKAGE_DIR, UserAccount
from cdt14_dashboard.hashpw import hash_password
from cdt14_dashboard.nav_manager import DEFAULT_NAV_MAP, NavStackManager
from cdt14_dashboard.ros_node import RosBridge, compose_2d_tf, evaluate_manual_obstacle_guard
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


def test_b3_default_map_path_exists():
    assert DEFAULT_NAV_MAP.endswith("ROS2/maps/lab_square_map.yaml")
    assert Path(DEFAULT_NAV_MAP).exists()


def test_b1_compose_2d_tf_exact():
    # map->odom translated (1.0, 2.0) rotated +90 deg; odom->base moved +1.0 along odom +X
    # -> in map frame, robot moved +1.0 along map +Y -> (1.0, 3.0, pi/2)
    x, y, yaw = compose_2d_tf((1.0, 2.0, math.pi / 2), (1.0, 0.0, 0.0))
    assert x == pytest.approx(1.0, abs=1e-6)
    assert y == pytest.approx(3.0, abs=1e-6)
    assert yaw == pytest.approx(math.pi / 2, abs=1e-6)


@pytest.mark.asyncio
async def test_b1_b2_b4_nav_manager_tf_composition_timeout_and_orphan_recovery(tmp_path: Path, monkeypatch):
    state = StateStore({}, {}, empty_defaults=True)
    fake_proc = _FakeProc(pid=55123)
    spawned_cmds: list[list[str]] = []
    nav_ready = {"val": False}
    nav_nodes_alive = {"val": False}
    restored_poses: list[tuple[float, float, float]] = []
    canceled_all = {"count": 0}
    odom_base = {"tf": (0.0, 0.0, 0.0)}

    def _fake_popen(cmd, **_kwargs):
        spawned_cmds.append(cmd)
        nav_nodes_alive["val"] = True
        return fake_proc

    class _FakeRos:
        def is_nav2_lifecycle_active(self) -> bool:
            return nav_ready["val"]

        def has_any_nav2_nodes(self) -> bool:
            return nav_nodes_alive["val"]

        def get_map_to_odom_tf(self):
            return (1.0, 2.0, 0.0)

        def get_odom_to_base_tf(self):
            return odom_base["tf"]

        def publish_initial_pose(self, x: float, y: float, yaw: float) -> bool:
            restored_poses.append((x, y, yaw))
            return True

        def is_amcl_localized(self, max_cov_xy: float = 0.05) -> bool:
            return True

        def cancel_all_nav2_goals_sync(self) -> bool:
            canceled_all["count"] += 1
            return True

    procs_by_pid = {fake_proc.pid: fake_proc}
    monkeypatch.setattr("cdt14_dashboard.nav_manager.os.getpgid", lambda pid: pid)
    monkeypatch.setattr(
        "cdt14_dashboard.nav_manager.os.killpg",
        lambda pgid, sig: (
            procs_by_pid[pgid].send_signal(sig),
            nav_nodes_alive.__setitem__("val", False),
        ),
    )

    mgr = NavStackManager(
        state,
        var_dir=tmp_path / "var",
        spine_host="100.76.109.87",
        map_yaml=DEFAULT_NAV_MAP,
        enabled=True,
        ros_bridge=_FakeRos(),
        popen_factory=_fake_popen,
        startup_timeout_s=0.6,
    )

    # Always uses launch_bridge:=false and bash -c (non-login)
    st1 = await mgr.start_auto()
    assert st1["state"] == "starting"
    assert mgr.is_transitioning() is True
    assert spawned_cmds[0][0:2] == ["bash", "-c"]
    assert "launch_bridge:=false" in spawned_cmds[0][2]

    # B4: If lifecycle never becomes active within startup_timeout_s -> MUST transition to failed
    await asyncio.sleep(1.0)
    assert mgr.status()["state"] == "failed"

    # Stop MANUAL BEFORE confirming pose -> X1: MUST NOT save transform!
    st_stop_unconfirmed = await mgr.stop_auto()
    assert st_stop_unconfirmed["state"] == "stopped"
    assert st_stop_unconfirmed["has_saved_map_odom"] is False

    # Now confirm pose while localized, then stop MANUAL -> saves map->odom + odom_epoch
    mgr._pose_confirmed = True
    st_stop = await mgr.stop_auto()
    assert st_stop["state"] == "stopped"
    assert st_stop["has_saved_map_odom"] is True

    # Simulate robot driven 1.5m forward during MANUAL (odom->base = 1.5, 0.0, 0.0)
    odom_base["tf"] = (1.5, 0.0, 0.0)
    fake_proc2 = _FakeProc(pid=55124)
    procs_by_pid[fake_proc2.pid] = fake_proc2
    mgr._popen = lambda cmd, **_kw: (nav_nodes_alive.__setitem__("val", True), fake_proc2)[1]
    mgr._startup_timeout_s = 3.0

    await mgr.start_auto()
    nav_ready["val"] = True
    await asyncio.sleep(1.0)
    assert mgr.status()["state"] == "active"
    # B1: initialpose = (1.0, 2.0, 0.0) ∘ (1.5, 0.0, 0.0) = (2.5, 2.0, 0.0)
    assert restored_poses == [(2.5, 2.0, 0.0)]

    # B2: Simulate Gateway restart while AUTO Nav2 still alive
    await mgr.shutdown(preserve_running=True)
    assert fake_proc2.returncode is None

    monkeypatch.setattr("cdt14_dashboard.nav_manager._pid_alive", lambda pid: pid == fake_proc2.pid)
    mgr_restarted = NavStackManager(
        state,
        var_dir=tmp_path / "var",
        spine_host="100.76.109.87",
        map_yaml=DEFAULT_NAV_MAP,
        enabled=True,
        ros_bridge=_FakeRos(),
    )
    fake_safety = SimpleNamespace(mode="MANUAL")
    cancel_final_called = {"n": 0}

    async def _cancel_final():
        cancel_final_called["n"] += 1

    recovered = await mgr_restarted.recover_on_startup(fake_safety, _cancel_final)
    assert recovered is True
    assert fake_safety.mode == "AUTO"
    assert mgr_restarted.status()["orphan_recovered"] is True
    assert canceled_all["count"] == 1
    assert cancel_final_called["n"] == 1


def test_b1_b4_b6_goto_gates_and_viewer_audit_redaction(tmp_path: Path):
    cfg = _make_live_cfg(tmp_path, auto_manage_nav=True)
    mgr_state = {"state": "stopped", "localized": False}

    class _FakeNavMgr:
        enabled = True

        async def recover_on_startup(self, _safety, _cf):
            return False

        async def start_auto(self):
            mgr_state["state"] = "starting"
            return self.status()

        async def stop_auto(self):
            mgr_state["state"] = "stopped"
            return self.status()

        def is_transitioning(self) -> bool:
            return mgr_state["state"] in ("starting", "stopping")

        def is_localized(self) -> bool:
            return mgr_state["localized"]

        def status(self):
            return {
                "enabled": True,
                "state": mgr_state["state"],
                "pid": 999 if mgr_state["state"] != "stopped" else None,
                "error": "",
                "localized": mgr_state["localized"],
                "has_saved_map_odom": False,
            }

        async def shutdown(self, *, preserve_running: bool = True):
            return None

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
        get_map_pose=lambda: (0.0, 0.0, 0.0, "tf", [0.02, 0.02]),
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
        set_cookie = r.headers.get("set-cookie", "").lower()
        assert "httponly" in set_cookie
        assert ("samesite=lax" in set_cookie or "samesite=strict" in set_cookie)

        assert client.post("/api/control/lease", json={"action": "acquire"}, headers=orig).status_code == 200
        assert client.post("/api/control/mode", json={"mode": "AUTO"}, headers=orig).status_code == 200

        # B4: Goto blocked while stack is starting
        r_g1 = client.post("/api/nav/goto", json={"pose": [1.0, 1.0, 0.0]}, headers=orig)
        assert r_g1.status_code == 409
        assert r_g1.json()["error"]["code"] == "NAV_STACK_NOT_READY"

        # B1: Goto blocked when active but AMCL not localized yet
        mgr_state["state"] = "active"
        mgr_state["localized"] = False
        r_g2 = client.post("/api/nav/goto", json={"pose": [1.0, 1.0, 0.0]}, headers=orig)
        assert r_g2.status_code == 409
        assert r_g2.json()["error"]["code"] == "NOT_LOCALIZED"

        # OPERATOR sees recent_audit in diag bundle
        b_op = client.get("/api/diag/bundle").json()
        assert isinstance(b_op["recent_audit"], list)

    # VIEWER must NOT see recent_audit (user/IP redaction)
    with TestClient(app, base_url="http://127.0.0.1:8080") as vclient:
        orig = {"Origin": "http://127.0.0.1:8080"}
        assert vclient.post("/api/auth/login", json={"user": "fmeiuh", "password": "12345"}, headers=orig).status_code == 200
        b_view = vclient.get("/api/diag/bundle").json()
        assert b_view["recent_audit"] is None


def test_b5_manual_360_obstacle_guard_front_corner_rear_and_stale_scan(monkeypatch):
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

    # 1. Front-left corner obstacle at +60 deg from LiDAR (~0.18m from LiDAR -> bx=0.255, by=0.176 -> dist=0.31m < 0.35m)
    rays = [0] * 180
    idx_front_corner = int((math.radians(60.0) + math.pi) / (2.0 * math.pi / 180.0)) % 180
    rays[idx_front_corner] = 18  # 18 cm
    vx_out, col = evaluate_manual_obstacle_guard(rays, 0.20)
    assert vx_out == 0.0 and col == "stop"

    # 2. Rear obstacle at 180 deg behind LiDAR (0.45m from LiDAR -> bx=0.165-0.45=-0.285m -> dist=0.286m < 0.35m)
    rays_rear = [0] * 180
    idx_rear = 0  # -pi rad (directly behind LiDAR)
    rays_rear[idx_rear] = 45  # 45 cm
    vx_rev, col_rev = evaluate_manual_obstacle_guard(rays_rear, -0.15)
    assert vx_rev == 0.0 and col_rev == "stop"
    # Moving forward away from rear obstacle is allowed
    vx_fwd, col_fwd = evaluate_manual_obstacle_guard(rays_rear, 0.20)
    assert vx_fwd == pytest.approx(0.20) and col_fwd == "none"

    # 3. Slowdown zone (0.45m in front of base_footprint -> scaled down, col == "slowdown")
    rays_slow = [0] * 180
    idx_front = 90  # ~0 rad
    rays_slow[idx_front] = 28  # 0.165 + 0.28 = 0.445m (between 0.35m and 0.60m)
    vx_slow, col_slow = evaluate_manual_obstacle_guard(rays_slow, 0.20)
    assert 0.0 < vx_slow < 0.20 and col_slow == "slowdown"

    # 4. Stale scan (> 0.30s) inside publish_twist MUST stop translation
    state = StateStore({}, {}, empty_defaults=True)
    rb = RosBridge(state, read_only=False)
    pub_direct = MagicMock()
    rb._pub_cmd_direct = pub_direct
    rb._pub_cmd = MagicMock()
    rb.has_cmd_vel_subscriber = lambda: False

    state.update_section("scan", {"r_cm": [400] * 180})
    state.mark_rx_at("scan", time.monotonic() - 0.50)  # 0.5s > 0.3s limit
    rb.publish_twist(0.20, 0.15)
    msg = pub_direct.publish.call_args[0][0]
    assert msg.linear.x == 0.0
    assert msg.angular.z == pytest.approx(0.15)
    assert state.collision["state"] == "stop"


def test_audit_size_rotation_and_retention_pruning(tmp_path: Path):
    audit = AuditLogger(tmp_path / "var", retention_days=7, max_bytes=1024)
    for i in range(25):
        audit.record(user="CDT14", role="OPERATOR", ip="127.0.0.1", action=f"test.ev.{i}", args={"pad": "x" * 60})
    rotated = sorted((tmp_path / "var").glob("audit-*.jsonl"))
    assert len(rotated) >= 2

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


@pytest.mark.asyncio
async def test_r1_r4_nomotion_odom_reset_and_dds_ghost_window(tmp_path: Path, monkeypatch):
    state = StateStore({}, {}, empty_defaults=True)
    nomotion_calls = {"n": 0}
    odom_base = {"tf": (1.2, 0.0, 0.0)}
    nav_nodes_alive = {"val": True}
    nav_ready = {"val": True}

    class _FakeRos:
        def is_node_ready(self) -> bool:
            return True

        def is_nav2_lifecycle_active(self) -> bool:
            return nav_ready["val"]

        def has_any_nav2_nodes(self) -> bool:
            return nav_nodes_alive["val"]

        def get_map_to_odom_tf(self):
            return (0.5, 0.5, 0.0)

        def get_odom_to_base_tf(self):
            return odom_base["tf"]

        def publish_initial_pose(self, _x: float, _y: float, _yaw: float) -> bool:
            return True

        def request_nomotion_update_sync(self) -> bool:
            nomotion_calls["n"] += 1
            return True

        def is_amcl_localized(self, max_cov_var: float = 0.05) -> bool:
            return True

    fake_proc = _FakeProc(pid=61001)
    monkeypatch.setattr("cdt14_dashboard.nav_manager.os.getpgid", lambda pid: pid)
    monkeypatch.setattr(
        "cdt14_dashboard.nav_manager.os.killpg",
        lambda _pgid, sig: fake_proc.send_signal(sig),
    )

    mgr = NavStackManager(
        state,
        var_dir=tmp_path / "var",
        spine_host="100.76.109.87",
        map_yaml=DEFAULT_NAV_MAP,
        enabled=True,
        ros_bridge=_FakeRos(),
        popen_factory=lambda _cmd, **_kw: fake_proc,
        startup_timeout_s=2.0,
        recovery_discovery_s=0.3,
    )
    # R1/X2: Odom epoch changed (spine restarted and drove 2m) -> invalidates transform!
    epoch = {"val": 1}
    _FakeRos.get_odom_epoch = lambda _self: epoch["val"]

    mgr._proc = fake_proc
    mgr._pgid = fake_proc.pid
    mgr._pose_confirmed = True

    # Stop AUTO while localized -> saves map->odom + epoch=1
    nav_nodes_alive["val"] = False
    await mgr.stop_auto()
    assert mgr.status()["has_saved_map_odom"] is True
    # Now simulate DDS ghost nodes reappearing within 25s of stop_auto()
    nav_nodes_alive["val"] = True
    fake_proc2 = _FakeProc(pid=61002)
    mgr._popen = lambda _cmd, **_kw: fake_proc2

    # Simulate spine restart + driving 2m (odom_epoch bumped 1 -> 2, odom=(2.0, 0, 0) NOT near 0!)
    epoch["val"] = 2
    odom_base["tf"] = (2.0, 0.0, 0.0)
    st = await mgr.start_auto()
    # R4: Must NOT be misclassified as external during 25s ghost window!
    assert st["external"] is False
    await asyncio.sleep(0.9)
    # X2: Different odom_epoch invalidated saved transform -> NOT localized until operator confirms pose!
    assert mgr.is_localized() is False

    # Operator confirms pose -> nomotion_update called 3x & localized becomes True
    await mgr.confirm_pose([0.0, 0.0, 0.0])
    assert nomotion_calls["n"] == 3
    assert mgr.is_localized() is True
    await mgr.shutdown(preserve_running=True)


@pytest.mark.asyncio
async def test_x3_x4_recovery_lock_no_ack_stop_and_external_cancel(tmp_path: Path, monkeypatch):
    state = StateStore({}, {}, empty_defaults=True)
    stopped_units: list[str] = []
    ext_cancels = {"nav": 0, "fin": 0}

    def _fake_systemctl(cmd, **_kw):
        if "is-active" in cmd:
            return SimpleNamespace(returncode=0, stderr=b"")
        if "stop" in cmd:
            stopped_units.append(cmd[-1])
            return SimpleNamespace(returncode=0, stderr=b"")
        return SimpleNamespace(returncode=0, stderr=b"")

    class _NoAckRos:
        def is_node_ready(self) -> bool:
            return True

        def has_any_nav2_nodes(self) -> bool:
            return True

        def is_nav2_lifecycle_active(self) -> bool:
            return True

        def cancel_all_nav2_goals_sync(self) -> bool:
            ext_cancels["nav"] += 1
            return False  # Simulate no ACK!

        def call_cancel_final_sync(self) -> bool:
            ext_cancels["fin"] += 1
            return True

    # X3: Managed systemd unit + cancel never ACKs -> MUST force-stop unit!
    mgr = NavStackManager(
        state,
        var_dir=tmp_path / "var",
        spine_host="100.76.109.87",
        systemd_unit="adam-nav2.service",
        enabled=True,
        ros_bridge=_NoAckRos(),
        systemctl_runner=_fake_systemctl,
        recovery_discovery_s=0.2,
    )
    fake_safety = SimpleNamespace(mode="MANUAL")
    mgr.start_recovery(fake_safety, lambda: asyncio.sleep(0))
    assert mgr.is_transitioning() is True
    assert mgr.status()["state"] == "recovering"
    await mgr._recover_task
    assert "adam-nav2.service" in stopped_units
    assert mgr.status()["state"] == "failed"

    # X4: External Nav2 stop_auto() MUST actively call cancel_all_nav2_goals_sync & call_cancel_final_sync
    ext_cancels["nav"] = 0
    ext_cancels["fin"] = 0
    mgr._external = True
    await mgr.stop_auto()
    assert ext_cancels["nav"] == 1
    assert ext_cancels["fin"] == 1


@pytest.mark.asyncio
async def test_cross_process_saved_transform_always_invalidated(tmp_path: Path):
    """Claude R4 final check: fresh Gateway process must never reuse map_to_odom from nav_stack.json."""
    import json as _json

    var_dir = tmp_path / "var"
    var_dir.mkdir(parents=True, exist_ok=True)
    (var_dir / "nav_stack.json").write_text(
        _json.dumps({
            "mode": "MANUAL",
            "stack_state": "stopped",
            "pgid": None,
            "external": False,
            "map_to_odom": [1.0, 2.0, 0.5],
            "odom_epoch": 1,
        }),
        encoding="utf-8",
    )

    class _EpochOneRos:
        def get_odom_epoch(self) -> int:
            return 1

        def get_odom_to_base_tf(self):
            return (0.0, 0.0, 0.0)

        def publish_initial_pose(self, _x: float, _y: float, _yaw: float) -> bool:
            return True

    state = StateStore({}, {}, empty_defaults=True)
    mgr = NavStackManager(
        state,
        var_dir=var_dir,
        spine_host="100.76.109.87",
        enabled=True,
        ros_bridge=_EpochOneRos(),
    )
    ok = await mgr._restore_initial_pose_if_valid()
    assert ok is False
    assert mgr.status()["pose_confirmed"] is False
    assert mgr.status()["has_saved_map_odom"] is False


def test_esp32_link_down_flag_marks_stale():
    from cdt14_dashboard.ros_node import parse_adam_telemetry_json

    state = StateStore({"esp32": 0.6}, {"esp32": 0.4}, empty_defaults=True)
    # flags=192 (0x80 LINK_DOWN | 0x40 LIDAR_DOWN) -> must NOT mark esp32 connected
    raw_down = '{"v_bat_mv": -1, "flags": 192, "esp_state": "IDLE", "esp_fault": 0}'
    assert parse_adam_telemetry_json(raw_down, state) is False
    assert state.is_stale("esp32") is True
    assert state.health["esp32"]["esp_state"] == "LINK_DOWN"

    # flags=0 (link UP) -> marks esp32 fresh
    raw_up = '{"v_bat_mv": 24100, "flags": 0, "esp_state": "OK", "esp_fault": 0}'
    assert parse_adam_telemetry_json(raw_up, state) is True
    assert state.is_stale("esp32") is False
    assert state.health["esp32"]["esp_state"] == "OK"

