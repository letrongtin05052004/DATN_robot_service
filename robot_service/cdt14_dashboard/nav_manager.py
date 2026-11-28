"""Managed Nav2 autonomous stack process lifecycle (Option 1: AUTO=ON, MANUAL=OFF).

When the operator switches CDT14 Dashboard to AUTO, NavStackManager launches
`ros2 launch adam_bringup real_navigation.launch.py` in an isolated POSIX
process group (`start_new_session=True`) without touching the original launch
file. When switching back to MANUAL, it saves the last known AMCL pose and
cleanly tears down the entire Nav2 process group (SIGINT -> SIGTERM -> SIGKILL).

Gate G5 guarantee: `shutdown(preserve_running=True)` leaves an active Nav2
stack untouched when the Gateway itself restarts during AUTO.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
import shlex
import signal
import subprocess
import time
from typing import Any, Callable

from .state import StateStore

DEFAULT_ROS_SETUP = "/opt/ros/jazzy/setup.bash"
DEFAULT_WS_SETUP = "/home/tinle/DATN/robot_service/ROS2/install/setup.bash"
DEFAULT_NAV_MAP = "/home/tinle/DATN/robot_service/ROS2/src/adam_bringup/maps/lab_square_map.yaml"


class NavStackManager:
    """Async process-group manager for the Nav2 + adam_nav_bridge autonomous stack."""

    def __init__(
        self,
        state: StateStore,
        *,
        var_dir: Path,
        spine_host: str,
        map_yaml: str = DEFAULT_NAV_MAP,
        ros_setup: str = DEFAULT_ROS_SETUP,
        ws_setup: str = DEFAULT_WS_SETUP,
        enabled: bool = True,
        ros_bridge: Any = None,
        on_log: Callable[[str, str, str], None] | None = None,
        popen_factory: Callable[..., Any] | None = None,
    ) -> None:
        self.state = state
        self.var_dir = Path(var_dir)
        self.spine_host = spine_host
        self.map_yaml = map_yaml
        self.ros_setup = ros_setup
        self.ws_setup = ws_setup
        self.enabled = enabled
        self.ros_bridge = ros_bridge
        self._on_log = on_log
        self._popen = popen_factory or subprocess.Popen

        self._lock = asyncio.Lock()
        self._proc: Any = None
        self._log_fh: Any = None
        self._watch_task: asyncio.Task[None] | None = None
        self._stack_state: str = "stopped"  # stopped | starting | active | stopping | failed
        self._last_error: str = ""
        self._last_amcl_pose: tuple[float, float, float] | None = None
        self._started_at: float = 0.0

    def _log(self, lv: str, msg: str) -> None:
        if self._on_log is not None:
            self._on_log("NAV2", lv, msg)

    def _set_stack_state(self, st: str, err: str = "") -> None:
        self._stack_state = st
        self._last_error = err
        self.state.update_section(
            "nav",
            {"stack_state": st, "stack_error": err},
        )
        if st == "active":
            self.state.update_section("health", {"nav2_active": True}, subsection="ros")
        elif st in ("stopped", "failed"):
            self.state.update_section("health", {"nav2_active": False}, subsection="ros")

    def status(self) -> dict[str, Any]:
        pid = self._proc.pid if (self._proc is not None and self._proc.poll() is None) else None
        return {
            "enabled": self.enabled,
            "state": self._stack_state,
            "pid": pid,
            "error": self._last_error,
            "has_saved_pose": self._last_amcl_pose is not None,
        }

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def build_launch_command(self, *, launch_bridge: bool) -> list[str]:
        """Build the bash -lc command launching real_navigation.launch.py."""
        lb = "true" if launch_bridge else "false"
        cmd_str = (
            f"source {shlex.quote(self.ros_setup)} && "
            f"source {shlex.quote(self.ws_setup)} && "
            f"exec ros2 launch adam_bringup real_navigation.launch.py "
            f"spine_host:={shlex.quote(self.spine_host)} "
            f"map:={shlex.quote(self.map_yaml)} "
            f"rviz:=false "
            f"launch_bridge:={lb} "
            f"launch_nav_bridge:=true"
        )
        return ["bash", "-lc", cmd_str]

    def _has_existing_spine_bridge(self) -> bool:
        rb = self.ros_bridge
        if rb is None:
            return False
        fn = getattr(rb, "has_node", None)
        if callable(fn):
            try:
                return bool(fn("adam_spine_bridge"))
            except Exception:
                return False
        return False

    def _is_nav2_ready(self) -> bool:
        rb = self.ros_bridge
        if rb is None:
            return False
        if getattr(rb, "has_cmd_vel_subscriber", lambda: False)():
            return True
        fn = getattr(rb, "has_node", None)
        if callable(fn):
            try:
                return bool(fn("bt_navigator") or fn("collision_monitor"))
            except Exception:
                return False
        return False

    def _capture_last_amcl_pose(self) -> None:
        rb = self.ros_bridge
        if rb is None:
            return
        fn = getattr(rb, "get_map_pose", None)
        if not callable(fn):
            return
        try:
            px, py, pyaw, src, _cov = fn()
            if src == "amcl":
                self._last_amcl_pose = (float(px), float(py), float(pyaw))
        except Exception:
            pass

    async def start_auto(self) -> dict[str, Any]:
        """Start the Nav2 autonomous stack when entering AUTO mode."""
        if not self.enabled:
            return self.status()

        async with self._lock:
            if self.is_running():
                return self.status()

            # If an external Nav2 stack is already active (e.g. after Gateway restart), adopt it read-only
            if self._is_nav2_ready():
                self._set_stack_state("active")
                self._log("INFO", "Phát hiện Nav2 đang chạy sẵn — giữ nguyên kết nối tự hành")
                return self.status()

            launch_bridge = not self._has_existing_spine_bridge()
            cmd = self.build_launch_command(launch_bridge=launch_bridge)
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
            except Exception as exc:
                self._set_stack_state("failed", str(exc))
                self._log("ERR", f"Không thể khởi chạy Nav2: {exc}")
                return self.status()

            self._started_at = time.monotonic()
            self._set_stack_state("starting")
            self._log(
                "INFO",
                f"Đang bật Nav2 tự hành (pid={self._proc.pid}, launch_bridge={launch_bridge})...",
            )

            if self._watch_task is not None and not self._watch_task.done():
                self._watch_task.cancel()
            self._watch_task = asyncio.create_task(self._watch_startup(self._proc))
            return self.status()

    async def _watch_startup(self, proc: Any) -> None:
        deadline = time.monotonic() + 25.0
        try:
            while time.monotonic() < deadline:
                if proc is not self._proc:
                    return
                rc = proc.poll()
                if rc is not None:
                    self._set_stack_state("failed", f"Nav2 thoát sớm (exit={rc})")
                    self._log("ERR", f"Nav2 stack thoát sớm (exit={rc}) — xem var/nav2_stack.log")
                    return
                if self._is_nav2_ready():
                    self._set_stack_state("active")
                    self._log("INFO", "Nav2 tự hành đã ACTIVE — sẵn sàng nhận điểm đến")
                    if self._last_amcl_pose is not None and self.ros_bridge is not None:
                        pub_init = getattr(self.ros_bridge, "publish_initial_pose", None)
                        if callable(pub_init):
                            await asyncio.sleep(0.6)
                            px, py, pyaw = self._last_amcl_pose
                            pub_init(px, py, pyaw)
                            self._log("INFO", f"Đã tự khôi phục AMCL pose ({px:.2f}, {py:.2f})")
                    return
                await asyncio.sleep(0.4)
            # Still alive after 25s: keep running, report active if process is healthy
            if proc is self._proc and proc.poll() is None:
                self._set_stack_state("active")
                self._log("WARN", "Nav2 đã chạy > 25s (chưa thấy collision_monitor, kiểm tra var/nav2_stack.log)")
        except asyncio.CancelledError:
            return

    async def stop_auto(self) -> dict[str, Any]:
        """Gracefully stop the managed Nav2 process group when returning to MANUAL."""
        if not self.enabled:
            return self.status()

        async with self._lock:
            self._capture_last_amcl_pose()

            if self._watch_task is not None and not self._watch_task.done():
                self._watch_task.cancel()
                self._watch_task = None

            proc = self._proc
            self._proc = None

            if proc is not None and proc.poll() is None:
                self._set_stack_state("stopping")
                self._log("INFO", f"Đang tắt toàn bộ stack Nav2 (pid={proc.pid})...")
                await self._terminate_process_group(proc)
                self._log("INFO", "Đã tắt sạch stack Nav2 (chế độ MANUAL)")

            if self._log_fh is not None:
                try:
                    self._log_fh.close()
                except Exception:
                    pass
                self._log_fh = None

            self._set_stack_state("stopped")
            self.state.update_section(
                "nav",
                {"state": "IDLE", "goal": None, "path": [], "remaining_m": 0.0},
            )
            return self.status()

    async def _terminate_process_group(self, proc: Any) -> None:
        """Send SIGINT -> wait 4s -> SIGTERM -> wait 2s -> SIGKILL to the POSIX process group."""
        pid = int(proc.pid)

        def _signal_pg(sig: int) -> None:
            try:
                pgid = os.getpgid(pid)
                os.killpg(pgid, sig)
            except ProcessLookupError:
                pass
            except Exception:
                try:
                    proc.send_signal(sig)
                except Exception:
                    pass

        for sig, timeout_s in ((signal.SIGINT, 4.0), (signal.SIGTERM, 2.0), (signal.SIGKILL, 1.0)):
            if proc.poll() is not None:
                return
            _signal_pg(sig)
            end = time.monotonic() + timeout_s
            while time.monotonic() < end:
                if proc.poll() is not None:
                    return
                await asyncio.sleep(0.1)
        try:
            proc.wait(timeout=0.5)
        except Exception:
            pass

    async def shutdown(self, *, preserve_running: bool = True) -> None:
        """Called on Gateway shutdown. preserve_running=True keeps active AUTO Nav2 alive (Gate G5)."""
        if self._watch_task is not None and not self._watch_task.done():
            self._watch_task.cancel()
            self._watch_task = None
        if not preserve_running and self.is_running():
            await self.stop_auto()
        elif self._log_fh is not None:
            try:
                self._log_fh.close()
            except Exception:
                pass
            self._log_fh = None
