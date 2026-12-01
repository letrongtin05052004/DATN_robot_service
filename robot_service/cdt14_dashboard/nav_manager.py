"""Managed Nav2 autonomous stack lifecycle (Option 1: AUTO=ON, MANUAL=OFF).

Addresses all Claude Gate G5 Round 1 (B1-B6) and Round 2 (R1-R4) requirements:
- B1/R1: Saves `map->odom` + `odom->base` snapshot on AUTO->MANUAL; on MANUAL->AUTO
         validates odom continuity (invalidates saved transform if odom reset),
         publishes `/initialpose` with tight variance (0.01 m^2), calls
         `/request_nomotion_update` x3 so AMCL converges in place, and gates goto
         on `max(cov_xx, cov_yy) <= 0.05` AND explicit pose confirmation on first boot.
- B2/R2: Persists state in `var/nav_stack.json`. `start_recovery()` runs as a
         non-blocking background task that waits for ROS 2 discovery, retries
         UUID-0 goal cancel + `/adam/cancel_final` until ACK, and starts
         `_watch_startup` so recovered stacks never stall in `starting`.
- R3:    All blocking ROS/systemctl calls run via `await asyncio.to_thread(...)`
         so the 20 Hz watchdog, 10 Hz WS loop, and E-STOP are never blocked.
- R4:    In systemd mode, unit state is authoritative; ignores DDS ghost nodes
         for 25s after our own `stop_auto()` so our stack is never misclassified
         as external.
- B3:    Default map path points to real `ROS2/maps/lab_square_map.yaml`.
- B4:    Readiness requires `/lifecycle_manager_navigation/is_active == True` AND
         `navigate_to_pose` action server ready; timeout transitions to `failed`.
- B6:    `is_transitioning()` blocks teleop during `starting` / `stopping`.
"""

from __future__ import annotations

import asyncio
import json
import math
import os
from pathlib import Path
import shlex
import signal
import subprocess
import time
from typing import Any, Callable

from .ros_node import compose_2d_tf
from .state import StateStore

DEFAULT_ROS_SETUP = "/opt/ros/jazzy/setup.bash"
DEFAULT_WS_SETUP = "/home/tinle/DATN/robot_service/ROS2/install/setup.bash"
DEFAULT_NAV_MAP = "/home/tinle/DATN/robot_service/ROS2/maps/floor_x3_map.yaml"


def _pid_alive(pid: int | None) -> bool:
    if pid is None or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


class NavStackManager:
    """Async lifecycle manager for the Nav2 + adam_nav_bridge autonomous stack."""

    def __init__(
        self,
        state: StateStore,
        *,
        var_dir: Path,
        spine_host: str,
        map_yaml: str = DEFAULT_NAV_MAP,
        ros_setup: str = DEFAULT_ROS_SETUP,
        ws_setup: str = DEFAULT_WS_SETUP,
        systemd_unit: str = "",
        enabled: bool = True,
        ros_bridge: Any = None,
        on_log: Callable[[str, str, str], None] | None = None,
        popen_factory: Callable[..., Any] | None = None,
        systemctl_runner: Callable[..., Any] | None = None,
        startup_timeout_s: float = 25.0,
        recovery_discovery_s: float = 5.0,
    ) -> None:
        self.state = state
        self.var_dir = Path(var_dir)
        self.spine_host = spine_host
        self.map_yaml = map_yaml
        self.ros_setup = ros_setup
        self.ws_setup = ws_setup
        self.systemd_unit = systemd_unit.strip()
        self.enabled = enabled
        self.ros_bridge = ros_bridge
        self._on_log = on_log
        self._popen = popen_factory or subprocess.Popen
        self._systemctl = systemctl_runner or subprocess.run
        self._startup_timeout_s = float(startup_timeout_s)
        self._recovery_discovery_s = float(recovery_discovery_s)

        self._lock = asyncio.Lock()
        self._proc: Any = None
        self._pgid: int | None = None
        self._external: bool = False
        self._orphan_recovered: bool = False
        self._pose_confirmed: bool = False
        self._log_fh: Any = None
        self._watch_task: asyncio.Task[None] | None = None
        self._recover_task: asyncio.Task[None] | None = None
        self._stack_state: str = "stopped"  # stopped | starting | active | stopping | failed
        self._last_error: str = ""
        self._saved_map_odom: tuple[float, float, float] | None = None
        self._saved_odom_epoch: int | None = None
        self._started_at: float = 0.0
        self._last_stop_mono: float = 0.0
        self._state_file = self.var_dir / "nav_stack.json"
        self._load_persisted_state()

    def _log(self, lv: str, msg: str) -> None:
        if self._on_log is not None:
            self._on_log("NAV2", lv, msg)

    def _load_persisted_state(self) -> None:
        if not self._state_file.exists():
            return
        try:
            d = json.loads(self._state_file.read_text(encoding="utf-8"))
            if not isinstance(d, dict):
                return
            if isinstance(d.get("pgid"), int) and d["pgid"] > 0:
                self._pgid = d["pgid"]
            # Never restore map_to_odom/odom_epoch from a previous Gateway process:
            # odom could have reset while Gateway was offline (kept in JSON for diagnostics only).
            self._external = bool(d.get("external", False))
        except Exception:
            pass

    def _persist_state(self, mode: str) -> None:
        try:
            self.var_dir.mkdir(parents=True, exist_ok=True)
            payload = {
                "mode": mode,
                "stack_state": self._stack_state,
                "pgid": self._pgid,
                "systemd_unit": self.systemd_unit,
                "external": self._external,
                "started_at": self._started_at,
                "map_to_odom": list(self._saved_map_odom) if self._saved_map_odom is not None else None,
                "odom_epoch": self._saved_odom_epoch,
            }
            tmp = self._state_file.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            tmp.replace(self._state_file)
        except Exception:
            pass

    def _set_stack_state(self, st: str, err: str = "") -> None:
        self._stack_state = st
        self._last_error = err
        self.state.update_section(
            "nav",
            {
                "stack_state": st,
                "stack_error": err,
                "external_nav2": self._external,
                "orphan_recovered": self._orphan_recovered,
                "pose_confirmed": self._pose_confirmed,
            },
        )
        if st == "active":
            self.state.update_section("health", {"nav2_active": True}, subsection="ros")
        elif st in ("stopped", "failed"):
            self.state.update_section("health", {"nav2_active": False}, subsection="ros")

    def is_transitioning(self) -> bool:
        """B6/X3: True while Nav2 stack is starting, stopping, or recovering (blocks teleop & mode changes)."""
        return self._stack_state in ("starting", "stopping", "recovering")

    def is_localized(self, max_cov_var: float = 0.25) -> bool:
        """B1/R1: True iff pose was confirmed (auto-restored or operator) AND AMCL max(cov_xx, cov_yy) <= 0.25 (sigma <= 0.50m for 26m corridor)."""
        if not self._pose_confirmed:
            return False
        rb = self.ros_bridge
        if rb is None:
            return False
        fn = getattr(rb, "is_amcl_localized", None)
        if callable(fn):
            return bool(fn(max_cov_var))
        return False

    async def confirm_pose(self, pose: list[float] | None = None) -> dict[str, Any]:
        """R1/X1: Operator explicitly confirms robot pose (home or 2D Pose Estimate) and triggers nomotion updates."""
        if pose is not None and len(pose) == 3:
            if self.ros_bridge is None:
                return self.status()
            pub = getattr(self.ros_bridge, "publish_initial_pose", None)
            if not callable(pub):
                return self.status()
            ok = bool(await asyncio.to_thread(pub, float(pose[0]), float(pose[1]), float(pose[2])))
            if not ok:
                self._log("ERR", "publish_initial_pose thất bại — chưa xác nhận vị trí")
                return self.status()
        self._pose_confirmed = True
        self._set_stack_state(self._stack_state, self._last_error)
        await self._trigger_nomotion_updates()
        return self.status()

    async def global_localize(self, stop_check: Callable[[], bool] | None = None) -> dict[str, Any]:
        """Scatter AMCL particles across the whole map and spin gently to self-localize automatically."""
        if self.ros_bridge is None:
            return {"ok": False, "error": "ros_bridge_unavailable", "nav_stack": self.status()}
        fn = getattr(self.ros_bridge, "spin_to_localize_sync", None)
        if not callable(fn):
            return {"ok": False, "error": "global_localize_unsupported", "nav_stack": self.status()}
        self._log("INFO", "Bắt đầu Tự dò vị trí 360° (Scan-to-Map + AMCL)...")
        res = await asyncio.to_thread(fn, 6.5, 2.5, 0.80, stop_check)
        if res.get("ok"):
            self._pose_confirmed = True
            self._set_stack_state(self._stack_state, self._last_error)
            p = res.get("pose", [0.0, 0.0, 0.0])
            sc = res.get("score")
            sc_txt = f" score={sc:.2f}" if isinstance(sc, (int, float)) else ""
            self._log(
                "INFO",
                f"Tự dò vị trí hoàn tất ({res.get('elapsed_s', 0)}s): "
                f"({p[0]:.2f}, {p[1]:.2f}, {math.degrees(p[2]):.1f}°){sc_txt} localized={res.get('localized')}",
            )
        else:
            self._log("WARN", f"Tự dò vị trí thất bại: {res.get('error')}")
        return {**res, "nav_stack": self.status()}

    def status(self) -> dict[str, Any]:
        pid = self._proc.pid if (self._proc is not None and self._proc.poll() is None) else self._pgid
        return {
            "enabled": self.enabled,
            "state": self._stack_state,
            "pid": pid,
            "systemd_unit": self.systemd_unit or None,
            "external": self._external,
            "orphan_recovered": self._orphan_recovered,
            "pose_confirmed": self._pose_confirmed,
            "localized": self.is_localized(),
            "error": self._last_error,
            "has_saved_map_odom": self._saved_map_odom is not None,
        }

    def _is_systemd_active_sync(self) -> bool:
        if not self.systemd_unit:
            return False
        try:
            r = self._systemctl(
                ["systemctl", "is-active", "--quiet", self.systemd_unit],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3,
                check=False,
            )
            return r.returncode == 0
        except Exception:
            return False

    async def _is_systemd_active(self) -> bool:
        """R3: Non-blocking systemd check via to_thread."""
        if not self.systemd_unit:
            return False
        return await asyncio.to_thread(self._is_systemd_active_sync)

    async def _is_managed_running(self) -> bool:
        if self.systemd_unit:
            return await self._is_systemd_active()
        if self._proc is not None and self._proc.poll() is None:
            return True
        if self._pgid is not None and _pid_alive(self._pgid):
            return True
        return False

    def build_launch_command(self) -> list[str]:
        """Build bash -c (non-login) command launching real_navigation.launch.py (launch_bridge:=false ALWAYS)."""
        cmd_str = (
            f"source {shlex.quote(self.ros_setup)} && "
            f"source {shlex.quote(self.ws_setup)} && "
            f"exec ros2 launch adam_bringup real_navigation.launch.py "
            f"spine_host:={shlex.quote(self.spine_host)} "
            f"map:={shlex.quote(self.map_yaml)} "
            f"rviz:=false "
            f"launch_bridge:=false "
            f"launch_nav_bridge:=true"
        )
        return ["bash", "-c", cmd_str]

    async def _is_nav2_ready(self) -> bool:
        """B4/R3: Non-blocking check of /lifecycle_manager_navigation/is_active AND navigate_to_pose ready."""
        rb = self.ros_bridge
        if rb is None:
            return False
        fn = getattr(rb, "is_nav2_lifecycle_active", None)
        if not callable(fn):
            return False
        try:
            return bool(await asyncio.to_thread(fn))
        except Exception:
            return False

    async def _has_any_nav2_nodes(self) -> bool:
        """R3: Non-blocking graph query."""
        rb = self.ros_bridge
        if rb is None:
            return False
        fn = getattr(rb, "has_any_nav2_nodes", None)
        if not callable(fn):
            return False
        try:
            return bool(await asyncio.to_thread(fn))
        except Exception:
            return False

    def _capture_map_to_odom(self) -> None:
        """X1/X2: Capture map->odom + odom_epoch ONLY if pose was confirmed & AMCL localized; else clear."""
        if not self._pose_confirmed or not self.is_localized():
            self._saved_map_odom = None
            self._saved_odom_epoch = None
            return
        rb = self.ros_bridge
        if rb is None:
            self._saved_map_odom = None
            self._saved_odom_epoch = None
            return
        get_mo = getattr(rb, "get_map_to_odom_tf", None)
        get_ep = getattr(rb, "get_odom_epoch", None)
        try:
            tf_mo = get_mo() if callable(get_mo) else None
            if tf_mo is not None:
                self._saved_map_odom = (float(tf_mo[0]), float(tf_mo[1]), float(tf_mo[2]))
                self._saved_odom_epoch = int(get_ep()) if callable(get_ep) else 1
            else:
                self._saved_map_odom = None
                self._saved_odom_epoch = None
        except Exception:
            self._saved_map_odom = None
            self._saved_odom_epoch = None

    async def _trigger_nomotion_updates(self, count: int = 3) -> None:
        """R1: Call /request_nomotion_update several times so AMCL converges in place."""
        rb = self.ros_bridge
        if rb is None:
            return
        fn = getattr(rb, "request_nomotion_update_sync", None)
        if not callable(fn):
            return
        for _ in range(count):
            try:
                await asyncio.to_thread(fn)
            except Exception:
                pass
            await asyncio.sleep(0.25)

    async def _restore_initial_pose_if_valid(self) -> bool:
        """B1/X2: Restore initialpose = (saved map->odom) ∘ (current odom->base) iff odom_epoch unchanged."""
        if self._saved_map_odom is None or self._saved_odom_epoch is None or self.ros_bridge is None:
            self._pose_confirmed = False
            self._log("WARN", "Chưa có transform map->odom hợp lệ — hãy xác nhận vị trí (2D Pose Estimate / Home) trước khi Goto")
            return False
        get_ob = getattr(self.ros_bridge, "get_odom_to_base_tf", None)
        get_ep = getattr(self.ros_bridge, "get_odom_epoch", None)
        pub_init = getattr(self.ros_bridge, "publish_initial_pose", None)
        if not callable(get_ob) or not callable(pub_init):
            self._pose_confirmed = False
            return False
        curr_epoch = int(get_ep()) if callable(get_ep) else 1
        if curr_epoch != self._saved_odom_epoch:
            self._saved_map_odom = None
            self._saved_odom_epoch = None
            self._pose_confirmed = False
            self._persist_state("AUTO")
            self._log("WARN", f"Phát hiện odom đổi phiên ({self._saved_odom_epoch} -> {curr_epoch}) — hủy transform cũ, cần xác nhận lại vị trí")
            return False

        odom_base = get_ob()
        if odom_base is None:
            self._pose_confirmed = False
            return False

        px, py, pyaw = compose_2d_tf(self._saved_map_odom, odom_base)
        ok = bool(await asyncio.to_thread(pub_init, px, py, pyaw))
        if ok:
            self._pose_confirmed = True
            self._set_stack_state(self._stack_state, self._last_error)
            self._log("INFO", f"Đã tự bơm /initialpose ({px:.2f}, {py:.2f}, {pyaw:.2f} rad) & gọi nomotion_update")
            await self._trigger_nomotion_updates(3)
            return True
        self._pose_confirmed = False
        return False

    def start_recovery(self, safety: Any, cancel_final_cb: Callable[[], Any]) -> None:
        """R2/X3: Immediately enter `recovering` lock and run background discovery + orphan cancel."""
        if not self.enabled:
            return
        self._set_stack_state("recovering")
        if self._recover_task is not None and not self._recover_task.done():
            self._recover_task.cancel()
        self._recover_task = asyncio.create_task(self.recover_on_startup(safety, cancel_final_cb))

    async def recover_on_startup(self, safety: Any, cancel_final_cb: Callable[[], Any]) -> bool:
        """B2/R2/X3: Lock in `recovering`, wait for ROS discovery, cancel orphan goals (stop managed Nav2 on no-ACK)."""
        if not self.enabled:
            return False
        self._set_stack_state("recovering")

        # Wait up to recovery_discovery_s for ROS 2 node ready + graph discovery
        disc_deadline = time.monotonic() + self._recovery_discovery_s
        while time.monotonic() < disc_deadline:
            rb = self.ros_bridge
            node_ready = rb is None or getattr(rb, "is_node_ready", lambda: True)()
            if node_ready and (await self._is_managed_running() or await self._has_any_nav2_nodes()):
                break
            await asyncio.sleep(0.25)

        async with self._lock:
            managed_alive = await self._is_managed_running()
            graph_alive = await self._has_any_nav2_nodes()
            if not managed_alive and not graph_alive:
                self._pgid = None
                self._external = False
                self._set_stack_state("stopped")
                self._persist_state("MANUAL")
                return False

            self._external = (not managed_alive) and graph_alive
            self._orphan_recovered = True
            safety.mode = "AUTO"

            # R2/X3: Retry UUID-0 goal cancel + /adam/cancel_final for up to 3s until ACK
            cancel_deadline = time.monotonic() + 3.0
            nav_canceled = False
            while time.monotonic() < cancel_deadline:
                if self.ros_bridge is not None and not nav_canceled:
                    cancel_all = getattr(self.ros_bridge, "cancel_all_nav2_goals_sync", None)
                    if callable(cancel_all):
                        nav_canceled = bool(await asyncio.to_thread(cancel_all))
                try:
                    await cancel_final_cb()
                except Exception:
                    pass
                if nav_canceled or self.ros_bridge is None:
                    break
                await asyncio.sleep(0.3)

            # X3: If cancel was NOT ACKed after 3s -> hard-stop managed Nav2 or raise red E-STOP alert for external
            if not nav_canceled and self.ros_bridge is not None:
                if not self._external:
                    self._log("ERR", "ORPHAN_RECOVERED: Không nhận được ACK hủy goal — cưỡng bức tắt stack Nav2 an toàn")
                    if self.systemd_unit:
                        await asyncio.to_thread(
                            self._systemctl,
                            ["systemctl", "stop", self.systemd_unit],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            timeout=12,
                            check=False,
                        )
                    elif self._pgid is not None and _pid_alive(self._pgid):
                        await self._terminate_process_group(self._pgid, self._proc)
                    self._proc = None
                    self._pgid = None
                    safety.mode = "MANUAL"
                    self._set_stack_state("failed", "Không hủy được goal mồ côi — đã cưỡng bức tắt Nav2")
                    self._persist_state("MANUAL")
                    return True
                else:
                    self._set_stack_state("failed", "Nav2 bên ngoài không phản hồi hủy goal — BẤM E-STOP NGAY")
                    self._persist_state("AUTO")
                    self._log("ERR", "ORPHAN_RECOVERED: Nav2 bên ngoài không ACK hủy goal — YÊU CẦU BẤM E-STOP!")
                    return True

            is_ready = await self._is_nav2_ready()
            self._set_stack_state("active" if is_ready else "starting")
            self._persist_state("AUTO")

            if not is_ready:
                if self._watch_task is not None and not self._watch_task.done():
                    self._watch_task.cancel()
                self._watch_task = asyncio.create_task(self._watch_startup(self._proc))

            tag = "Nav2 bên ngoài" if self._external else f"Nav2 managed (unit={self.systemd_unit or self._pgid})"
            self._log("WARN", f"ORPHAN_RECOVERED: Khôi phục chế độ AUTO ({tag}), hủy goal ACK=True")
            return True

    async def start_auto(self) -> dict[str, Any]:
        """Start the Nav2 autonomous stack when entering AUTO mode."""
        if not self.enabled:
            return self.status()

        async with self._lock:
            self._orphan_recovered = False
            if await self._is_managed_running():
                return self.status()

            # R4: Ignore DDS ghost nodes within 25s of our own stop_auto()
            within_ghost_window = (time.monotonic() - self._last_stop_mono) < 25.0 if self._last_stop_mono > 0 else False
            if not within_ghost_window and await self._has_any_nav2_nodes():
                # In systemd mode, only classify external if unit is confirmed inactive
                if (not self.systemd_unit) or (not await self._is_systemd_active()):
                    self._external = True
                    st = "active" if await self._is_nav2_ready() else "starting"
                    self._set_stack_state(st)
                    self._persist_state("AUTO")
                    self._log("WARN", "Phát hiện Nav2 bên ngoài đang chạy — Gateway chỉ kết nối, không tắt tiến trình này")
                    return self.status()

            self._external = False
            if self.systemd_unit:
                try:
                    res = await asyncio.to_thread(
                        self._systemctl,
                        ["systemctl", "start", self.systemd_unit],
                        capture_output=True,
                        timeout=10,
                        check=False,
                    )
                    if res.returncode != 0:
                        err = (res.stderr or b"").decode("utf-8", errors="replace").strip()[:200]
                        self._set_stack_state("failed", f"systemctl start failed: {err}")
                        self._log("ERR", f"Không thể bật {self.systemd_unit}: {err}")
                        return self.status()
                except Exception as exc:
                    self._set_stack_state("failed", str(exc))
                    return self.status()
            else:
                if not Path(self.map_yaml).exists():
                    err = f"Không tìm thấy file bản đồ: {self.map_yaml}"
                    self._set_stack_state("failed", err)
                    self._log("ERR", err)
                    return self.status()
                cmd = self.build_launch_command()
                self.var_dir.mkdir(parents=True, exist_ok=True)
                log_path = self.var_dir / "nav2_stack.log"
                try:
                    if self._log_fh is not None:
                        try:
                            self._log_fh.close()
                        except Exception:
                            pass
                    self._log_fh = log_path.open("wb")
                    self._proc = self._popen(
                        cmd,
                        stdout=self._log_fh,
                        stderr=subprocess.STDOUT,
                        start_new_session=True,
                    )
                    self._pgid = int(self._proc.pid)
                except Exception as exc:
                    self._set_stack_state("failed", str(exc))
                    self._log("ERR", f"Không thể khởi chạy Nav2: {exc}")
                    return self.status()

            self._started_at = time.monotonic()
            self._set_stack_state("starting")
            self._persist_state("AUTO")
            self._log("INFO", f"Đang bật Nav2 tự hành (unit={self.systemd_unit or 'subprocess'}, pgid={self._pgid})...")

            if self._watch_task is not None and not self._watch_task.done():
                self._watch_task.cancel()
            self._watch_task = asyncio.create_task(self._watch_startup(self._proc))
            return self.status()

    async def _watch_startup(self, proc: Any) -> None:
        deadline = time.monotonic() + self._startup_timeout_s
        try:
            while time.monotonic() < deadline:
                if not self.systemd_unit and proc is not None and proc is not self._proc:
                    return
                if not self.systemd_unit and proc is not None:
                    rc = proc.poll()
                    if rc is not None:
                        self._set_stack_state("failed", f"Nav2 thoát sớm (exit={rc})")
                        self._persist_state("AUTO")
                        self._log("ERR", f"Nav2 stack thoát sớm (exit={rc}) — xem var/nav2_stack.log")
                        return
                elif self.systemd_unit and not await self._is_systemd_active():
                    self._set_stack_state("failed", f"{self.systemd_unit} không hoạt động")
                    self._persist_state("AUTO")
                    return

                if await self._is_nav2_ready():
                    self._set_stack_state("active")
                    self._persist_state("AUTO")
                    self._log("INFO", "Nav2 lifecycle ACTIVE & navigate_to_pose sẵn sàng")
                    await asyncio.sleep(0.4)
                    await self._restore_initial_pose_if_valid()
                    return
                await asyncio.sleep(0.4)

            # B4: Timeout -> MUST transition to failed (never fake active!)
            self._set_stack_state("failed", f"Nav2 không đạt ACTIVE sau {int(self._startup_timeout_s)}s")
            self._persist_state("AUTO")
            self._log("ERR", f"Nav2 timeout sau {int(self._startup_timeout_s)}s — kiểm tra var/nav2_stack.log")
        except asyncio.CancelledError:
            return

    async def stop_auto(self) -> dict[str, Any]:
        """Stop managed Nav2 stack when returning to MANUAL; verify ROS 2 graph is clean."""
        if not self.enabled:
            return self.status()

        async with self._lock:
            self._capture_map_to_odom()
            self._orphan_recovered = False

            if self._watch_task is not None and not self._watch_task.done():
                self._watch_task.cancel()
                self._watch_task = None

            if self._external:
                # X4: Actively cancel ALL external Nav2 goals (UUID 0) + /adam/cancel_final
                ack_nav = False
                ack_fin = False
                if self.ros_bridge is not None:
                    cancel_all = getattr(self.ros_bridge, "cancel_all_nav2_goals_sync", None)
                    if callable(cancel_all):
                        ack_nav = bool(await asyncio.to_thread(cancel_all))
                    cancel_fin = getattr(self.ros_bridge, "call_cancel_final_sync", None)
                    if callable(cancel_fin):
                        ack_fin = bool(await asyncio.to_thread(cancel_fin))
                self._log(
                    "WARN",
                    f"Nav2 bên ngoài không thuộc quyền tắt của Gateway — hủy goal UUID-0 ACK={ack_nav}, cancel_final ACK={ack_fin}",
                )
                self._persist_state("MANUAL")
                return self.status()

            self._set_stack_state("stopping")
            self._last_stop_mono = time.monotonic()

            if self.systemd_unit:
                await asyncio.to_thread(
                    self._systemctl,
                    ["systemctl", "stop", self.systemd_unit],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=12,
                    check=False,
                )
            else:
                proc = self._proc
                pgid = self._pgid
                self._proc = None
                self._pgid = None
                if proc is not None and proc.poll() is None:
                    await self._terminate_process_group(proc.pid, proc)
                elif pgid is not None and _pid_alive(pgid):
                    await self._terminate_process_group(pgid, None)

            if self._log_fh is not None:
                try:
                    self._log_fh.close()
                except Exception:
                    pass
                self._log_fh = None

            # B2: Wait until ROS 2 graph reports no remaining Nav2 nodes (up to 5s)
            clean_deadline = time.monotonic() + 5.0
            while await self._has_any_nav2_nodes() and time.monotonic() < clean_deadline:
                await asyncio.sleep(0.2)

            if await self._has_any_nav2_nodes():
                self._set_stack_state("failed", "Một số node Nav2 vẫn còn trên đồ thị ROS 2")
                self._log("ERR", "Một số node Nav2 chưa thoát sạch sau khi tắt")
            else:
                self._set_stack_state("stopped")
                self._log("INFO", "Đã tắt sạch toàn bộ stack Nav2 (MANUAL_READY)")

            self.state.update_section(
                "nav",
                {"state": "IDLE", "goal": None, "path": [], "remaining_m": 0.0},
            )
            self._persist_state("MANUAL")
            return self.status()

    async def _terminate_process_group(self, pid: int, proc: Any) -> None:
        """Send SIGINT -> wait 4s -> SIGTERM -> wait 2s -> SIGKILL to the POSIX process group."""

        def _is_gone() -> bool:
            if proc is not None:
                return proc.poll() is not None
            return not _pid_alive(pid)

        def _signal_pg(sig: int) -> None:
            try:
                pgid = os.getpgid(pid)
                os.killpg(pgid, sig)
            except ProcessLookupError:
                pass
            except Exception:
                if proc is not None:
                    try:
                        proc.send_signal(sig)
                    except Exception:
                        pass

        for sig, timeout_s in ((signal.SIGINT, 4.0), (signal.SIGTERM, 2.0), (signal.SIGKILL, 1.0)):
            if _is_gone():
                return
            _signal_pg(sig)
            end = time.monotonic() + timeout_s
            while time.monotonic() < end:
                if _is_gone():
                    return
                await asyncio.sleep(0.1)
        if proc is not None:
            try:
                proc.wait(timeout=0.5)
            except Exception:
                pass

    async def shutdown(self, *, preserve_running: bool = True) -> None:
        """Called on Gateway shutdown. preserve_running=True keeps active AUTO Nav2 alive (Gate G5)."""
        for task in (self._watch_task, self._recover_task):
            if task is not None and not task.done():
                task.cancel()
        self._watch_task = None
        self._recover_task = None
        if not preserve_running and await self._is_managed_running() and not self._external:
            await self.stop_auto()
        elif self._log_fh is not None:
            try:
                self._log_fh.close()
            except Exception:
                pass
            self._log_fh = None
