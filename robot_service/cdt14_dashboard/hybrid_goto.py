"""Phase 3 Hybrid-B2 Goto Coordinator (1:1 port of adam_teachpoint_dashboard.run_hybrid_b2_goto).

Sequence:
  1. Nav2 NavigateToPose action -> reaches within 0.30 m of goal
  2. Settle wait (>= 0.35 s standstill |vx|<0.02, |wz|<0.04, max 3.0 s)
  3. Pi 5 FinalPoseController via /adam/final_goal -> wait /adam/final_status (22.0 s)
  4. AMCL post-settle 0.40 s -> if 0.025 < dist < 0.25 m or |dyaw| > 1.5 deg, run 1 REFINE_PI5 pass.
"""

from __future__ import annotations

from collections import deque
from datetime import datetime
import math
import threading
import time
from typing import Any, Callable, Protocol
from zoneinfo import ZoneInfo

from .state import StateStore

TZ_VN = ZoneInfo("Asia/Ho_Chi_Minh")

# Exact 1:1 constants from robot_service/ROS2/scripts/adam_teachpoint_dashboard.py:run_hybrid_b2_goto
NAV2_WAIT_SERVER_TIMEOUT_S = 3.0
POLL_SLEEP_S = 0.05
SETTLE_MAX_WAIT_S = 3.0
SETTLE_VX_THRESH_MPS = 0.02
SETTLE_WZ_THRESH_RADPS = 0.04
SETTLE_HOLD_S = 0.35
SETTLE_POLL_SLEEP_S = 0.03
FINAL_MAX_ATTEMPTS = 3
FINAL_TIMEOUT_S = 22.0
AMCL_POST_SETTLE_S = 0.40
REFINE_DIST_MIN_M = 0.025
REFINE_DIST_MAX_M = 0.45
REFINE_YAW_DEG = 1.5


class RosControlPort(Protocol):
    """Minimal ROS 2 control surface required by HybridGotoCoordinator (enables pure unit tests)."""

    def wait_for_nav2_server(self, timeout_s: float) -> bool: ...
    def send_nav2_goal(
        self,
        tx: float,
        ty: float,
        tyaw: float,
        cancel_ev: threading.Event,
        on_feedback: Callable[[float, int], None] | None = None,
    ) -> str:
        """Send NavigateToPose goal and block until terminal.
        Returns one of: 'SUCCEEDED', 'CANCELED', 'REJECTED', 'ABORTED', 'UNAVAILABLE'.
        """
        ...
    def cancel_nav2_goal(self) -> None: ...
    def publish_final_goal(self, tx: float, ty: float, tyaw: float) -> None: ...
    def cancel_final_sync(self) -> bool: ...
    def get_odom_vel(self) -> tuple[float, float]: ...
    def get_map_pose(self) -> tuple[float, float, float, str, list[float]]: ...


class HybridGotoCoordinator:
    """Thread-safe Hybrid-B2 navigation runner with Preempt, Cancel, E-STOP pause, and Resume."""

    def __init__(
        self,
        ros_port: RosControlPort,
        state: StateStore,
        on_log: Callable[[str, str, str], None] | None = None,
        on_nav_result: Callable[[dict[str, Any]], None] | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        lease_gate: Any = None,
    ) -> None:
        self._ros = ros_port
        self.state = state
        self._on_log = on_log
        self._on_nav_result = on_nav_result
        self._sleep = sleep_fn
        self._clock = clock
        self._lease_gate = lease_gate

        self._lock = threading.Lock()
        self._run_id: int = 0
        self._cancel_ev: threading.Event = threading.Event()
        self._worker: threading.Thread | None = None
        self._active_goal: dict[str, Any] | None = None
        self._paused_goal: dict[str, Any] | None = None
        self._recovery_goal: dict[str, Any] | None = None

        self._final_ev = threading.Event()
        self._last_final_status: dict[str, Any] | None = None
        self.history: deque[dict[str, Any]] = deque(maxlen=50)

    def _log(self, lv: str, msg: str) -> None:
        if self._on_log is not None:
            self._on_log("ROS2", lv, msg)

    def _emit_result(self, payload: dict[str, Any]) -> None:
        if self._on_nav_result is not None:
            try:
                self._on_nav_result(payload)
            except Exception:
                pass

    def on_final_status(self, st: dict[str, Any]) -> None:
        """Called by RosBridge when /adam/final_status publishes DONE or FAIL."""
        if st.get("status") in ("DONE", "FAIL"):
            self._last_final_status = dict(st)
            self._final_ev.set()

    def start_goto(self, name: str, pose: list[float], *, _from_recovery: bool = False) -> dict[str, Any]:
        """Start or preempt a Hybrid-B2 goto run. Returns accepted metadata immediately."""
        if len(pose) != 3 or not all(math.isfinite(float(v)) for v in pose):
            raise ValueError("Pose đích phải gồm 3 số hữu hạn [x, y, yaw]")
        tx, ty, tyaw = float(pose[0]), float(pose[1]), float(pose[2])

        if self._lease_gate is not None and not _from_recovery:
            ok_lease, lease_code = self._lease_gate.acquire_for_goal(
                goal_id=f"dash-{self._run_id + 1}",
                waypoint=name,
                pose=[tx, ty, tyaw],
            )
            if not ok_lease:
                raise RuntimeError(f"GOAL_LEASE_DENIED:{lease_code}")

        # Preempt any existing run cleanly before starting new one (Gate G3.5)
        old_worker: threading.Thread | None = None
        with self._lock:
            if self._worker is not None and self._worker.is_alive():
                self._cancel_ev.set()
                self._final_ev.set()
                old_worker = self._worker
            self._run_id += 1
            run_id = self._run_id
            cancel_ev = threading.Event()
            self._cancel_ev = cancel_ev
            self._active_goal = {"name": name, "pose": [tx, ty, tyaw]}
            self._recovery_goal = {"name": name, "pose": [tx, ty, tyaw]}
            self._paused_goal = None

        if old_worker is not None:
            self._ros.cancel_nav2_goal()
            self._ros.cancel_final_sync()
            old_worker.join(timeout=1.0)

        self.state.update_section("nav", {
            "state": "PLANNING",
            "goal": name,
            "remaining_m": 0.0,
            "traveled_m": 0.0,
            "elapsed_s": 0.0,
            "recoveries": 0,
            "path": [],
        })
        self._log("INFO", f"Hybrid-B2 goto start: {name} ({tx:.3f}, {ty:.3f}, {math.degrees(tyaw):+.1f}°)")

        worker = threading.Thread(
            target=self._run_worker,
            args=(run_id, name, tx, ty, tyaw, cancel_ev),
            name=f"cdt14-hybrid-{run_id}",
            daemon=True,
        )
        with self._lock:
            self._worker = worker
        worker.start()
        return {"goal": name, "pose": [tx, ty, tyaw], "state": "PLANNING"}

    def cancel(self, reason: str = "operator", *, call_cancel_final: bool = True) -> None:
        """Cancel active Nav2 + Pi 5 FINAL immediately. Preserves paused_goal on E-STOP."""
        with self._lock:
            self._cancel_ev.set()
            self._final_ev.set()
            had_active = self._active_goal is not None
            if reason == "estop" and self._active_goal is not None:
                self._paused_goal = dict(self._active_goal)
            elif reason != "estop":
                self._paused_goal = None
            self._active_goal = None
            goal_name = self.state.nav.get("goal")

        self._ros.cancel_nav2_goal()
        if call_cancel_final:
            self._ros.cancel_final_sync()
        if self._lease_gate is not None:
            if reason == "estop":
                self._lease_gate.notify_human_pause()
            elif reason != "recovery":
                self._lease_gate.notify_complete("CANCELED")

        new_state = "PAUSED_ESTOP" if (reason == "estop" and had_active) else ("CANCELED" if had_active else self.state.nav.get("state", "IDLE"))
        if had_active:
            cur_traveled = self.state.nav.get("traveled_m")
            cur_elapsed = float(self.state.nav.get("elapsed_s") or 0.0)
            traveled_val = round(max(0.0, float(cur_traveled)), 2) if isinstance(cur_traveled, (int, float)) else None
            self.state.update_section("nav", {"state": new_state, "path": []})
            self._log("WARN", f"Hybrid-B2 canceled ({reason}) -> {new_state}")
            if new_state == "CANCELED":
                self._record_history(
                    goal_name or "custom",
                    "CANCELED",
                    cur_elapsed,
                    None,
                    None,
                    traveled_m=traveled_val,
                )
                self._emit_result({
                    "state": "CANCELED",
                    "goal": goal_name,
                    "elapsed_s": round(cur_elapsed, 1),
                    "traveled_m": traveled_val,
                    "reason": reason,
                })

    def resume(self) -> dict[str, Any]:
        """Resume a goal paused by E-STOP (Gate G3.4)."""
        with self._lock:
            pg = dict(self._paused_goal) if self._paused_goal is not None else None
        if pg is None:
            raise ValueError("Không có hành trình đang tạm dừng sau E-STOP")
        return self.start_goto(str(pg["name"]), list(pg["pose"]))

    def on_recovery_ready(self, epoch: str) -> dict[str, Any] | None:
        """Owner-side READY(epoch) -> resume handler. NEVER auto-resumes PAUSED_HUMAN!"""
        if self._lease_gate is None:
            return None
        ok, code, lease_snap = self._lease_gate.check_ready_resume(epoch)
        if not ok or lease_snap is None:
            self._log("INFO", f"Hybrid-B2 skip auto-resume ({epoch}): {code}")
            return None
        with self._lock:
            rg = dict(self._recovery_goal) if self._recovery_goal is not None else None
        pose = lease_snap.get("pose") or (rg["pose"] if rg else None)
        name = str(lease_snap.get("waypoint") or (rg["name"] if rg else "custom"))
        if not isinstance(pose, list) or len(pose) != 3:
            return None
        self._log("INFO", f"Hybrid-B2 auto-resuming {name} after recovery READY({epoch})")
        return self.start_goto(name, pose, _from_recovery=True)

    def _is_current(self, run_id: int, cancel_ev: threading.Event) -> bool:
        with self._lock:
            return self._run_id == run_id and not cancel_ev.is_set()

    @property
    def has_active_goal(self) -> bool:
        with self._lock:
            return self._active_goal is not None

    def record_external_trip(
        self,
        goal: str,
        result: str,
        elapsed_s: float,
        err_cm: float | None,
        yaw_deg: float | None,
        *,
        traveled_m: float | None = None,
        detail: str = "",
    ) -> None:
        """Record a navigation trip triggered externally (e.g. AI ADAM via adam_nav_bridge)."""
        trav_val = round(max(0.0, float(traveled_m)), 2) if isinstance(traveled_m, (int, float)) else None
        self._record_history(goal, result, elapsed_s, err_cm, yaw_deg, traveled_m=trav_val)
        lv = "INFO" if result == "SUCCEEDED" else "WARN"
        trav_str = f", s={trav_val:.2f}m" if trav_val is not None else ""
        self._log(lv, f"AI-Nav {result} @ {goal} ({elapsed_s:.1f}s{trav_str}) {detail}".strip())
        self._emit_result({
            "state": result,
            "goal": goal,
            "elapsed_s": round(elapsed_s, 1),
            "traveled_m": trav_val,
            "err_cm": round(err_cm, 1) if err_cm is not None else None,
            "yaw_deg": round(yaw_deg, 1) if yaw_deg is not None else None,
            "detail": detail,
        })

    def _record_history(
        self,
        goal: str,
        result: str,
        elapsed_s: float,
        err_cm: float | None,
        yaw_deg: float | None,
        traveled_m: float | None = None,
    ) -> None:
        trav_val = round(max(0.0, float(traveled_m)), 2) if isinstance(traveled_m, (int, float)) else None
        self.history.appendleft({
            "ts": datetime.now(TZ_VN).strftime("%H:%M:%S"),
            "goal": goal,
            "result": result,
            "elapsed_s": round(elapsed_s, 1),
            "traveled_m": trav_val,
            "err_cm": round(err_cm, 1) if err_cm is not None else None,
            "yaw_deg": round(yaw_deg, 1) if yaw_deg is not None else None,
        })

    def _finish_if_current(
        self,
        run_id: int,
        cancel_ev: threading.Event,
        name: str,
        final_state: str,
        t0: float,
        err_cm: float | None = None,
        yaw_deg: float | None = None,
        detail: str = "",
        elapsed_override: float | None = None,
        traveled_m: float | None = None,
    ) -> None:
        with self._lock:
            if self._run_id != run_id or cancel_ev.is_set():
                return
            self._active_goal = None
        elapsed = max(0.0, elapsed_override if elapsed_override is not None else (self._clock() - t0))
        if traveled_m is None:
            raw_trav = self.state.nav.get("traveled_m")
            traveled_m = float(raw_trav) if isinstance(raw_trav, (int, float)) else None
        trav_val = round(max(0.0, float(traveled_m)), 2) if isinstance(traveled_m, (int, float)) else None
        nav_upd: dict[str, Any] = {
            "state": final_state,
            "elapsed_s": round(elapsed, 1),
            "path": [],
        }
        if trav_val is not None:
            nav_upd["traveled_m"] = round(max(0.0, float(traveled_m)), 3)
        self.state.update_section("nav", nav_upd)
        self._record_history(name, final_state, elapsed, err_cm, yaw_deg, traveled_m=trav_val)
        if self._lease_gate is not None:
            try:
                self._lease_gate.notify_complete("DONE" if final_state == "SUCCEEDED" else final_state)
            except Exception:
                pass
        lv = "INFO" if final_state == "SUCCEEDED" else "WARN"
        trav_str = f", s={trav_val:.2f}m" if trav_val is not None else ""
        self._log(lv, f"Hybrid-B2 {final_state} @ {name} ({elapsed:.1f}s{trav_str}) {detail}".strip())
        self._emit_result({
            "state": final_state,
            "goal": name,
            "elapsed_s": round(elapsed, 1),
            "traveled_m": trav_val,
            "err_cm": round(err_cm, 1) if err_cm is not None else None,
            "yaw_deg": round(yaw_deg, 1) if yaw_deg is not None else None,
            "detail": detail,
        })

    def _run_worker(
        self,
        run_id: int,
        name: str,
        tx: float,
        ty: float,
        tyaw: float,
        cancel_ev: threading.Event,
    ) -> None:
        hb_stop = threading.Event()
        if self._lease_gate is not None and hasattr(self._lease_gate, "renew_active"):
            def _lease_heartbeat_loop() -> None:
                while not hb_stop.wait(1.5):
                    if not self._is_current(run_id, cancel_ev):
                        break
                    try:
                        self._lease_gate.renew_active()
                    except Exception:
                        pass

            threading.Thread(
                target=_lease_heartbeat_loop,
                name=f"cdt14-lease-hb-{run_id}",
                daemon=True,
            ).start()
        try:
            self._run_worker_body(run_id, name, tx, ty, tyaw, cancel_ev)
        finally:
            hb_stop.set()

    def _run_worker_body(
        self,
        run_id: int,
        name: str,
        tx: float,
        ty: float,
        tyaw: float,
        cancel_ev: threading.Event,
    ) -> None:
        t0 = self._clock()
        sx, sy, _, _, _ = self._ros.get_map_pose()
        last_xy = (sx, sy)
        traveled = 0.0

        def _update_progress(rem_m: float, recoveries: int) -> None:
            nonlocal last_xy, traveled
            if not self._is_current(run_id, cancel_ev):
                return
            mx, my, _, _, _ = self._ros.get_map_pose()
            step = math.hypot(mx - last_xy[0], my - last_xy[1])
            if 0.002 < step < 1.0:
                traveled += step
                last_xy = (mx, my)
            self.state.update_section("nav", {
                "remaining_m": round(max(0.0, float(rem_m)), 3),
                "traveled_m": round(traveled, 3),
                "elapsed_s": round(max(0.0, self._clock() - t0), 1),
                "recoveries": int(recoveries),
            })

        # Step 1: Nav2 NavigateToPose
        if not self._ros.wait_for_nav2_server(NAV2_WAIT_SERVER_TIMEOUT_S):
            self._finish_if_current(run_id, cancel_ev, name, "ABORTED", t0, detail="NAV2_UNAVAILABLE", traveled_m=traveled)
            return
        if not self._is_current(run_id, cancel_ev):
            return

        self.state.update_section("nav", {"state": "NAVIGATING", "goal": name})
        nav_res = self._ros.send_nav2_goal(tx, ty, tyaw, cancel_ev, on_feedback=_update_progress)
        if not self._is_current(run_id, cancel_ev):
            return
        # Accumulate final pose step into traveled distance upon Nav2 completion
        fx, fy, _, _, _ = self._ros.get_map_pose()
        final_step = math.hypot(fx - last_xy[0], fy - last_xy[1])
        if 0.002 < final_step < 1.0:
            traveled += final_step
            last_xy = (fx, fy)
        if nav_res != "SUCCEEDED":
            self._finish_if_current(run_id, cancel_ev, name, "ABORTED", t0, detail=f"NAV2_{nav_res}", traveled_m=traveled)
            return

        # Freeze travel time and distance upon Nav2 arrival (exclude Pi 5 fine-alignment / refine duration)
        t_arrived_s = max(0.0, self._clock() - t0)
        self.state.update_section("nav", {"elapsed_s": round(t_arrived_s, 1), "traveled_m": round(traveled, 3)})

        # Step 2: Settle >= 0.35 s (max 3.0 s) before Pi 5 FinalPoseController handoff
        t_still: float | None = None
        t_wait0 = self._clock()
        while (self._clock() - t_wait0) < SETTLE_MAX_WAIT_S and self._is_current(run_id, cancel_ev):
            vx, wz = self._ros.get_odom_vel()
            if abs(vx) < SETTLE_VX_THRESH_MPS and abs(wz) < SETTLE_WZ_THRESH_RADPS:
                if t_still is None:
                    t_still = self._clock()
                elif (self._clock() - t_still) >= SETTLE_HOLD_S:
                    break
            else:
                t_still = None
            self._sleep(SETTLE_POLL_SLEEP_S)
        if not self._is_current(run_id, cancel_ev):
            return

        # Step 3: Pi 5 50Hz FinalPoseController (up to 1 AMCL post-settle REFINE_PI5 pass)
        for attempt in range(FINAL_MAX_ATTEMPTS):
            if not self._is_current(run_id, cancel_ev):
                return
            phase_state = "FINAL_PI5" if attempt == 0 else "REFINE_PI5"
            self.state.update_section("nav", {
                "state": phase_state,
                "elapsed_s": round(t_arrived_s, 1),
            })
            self._final_ev.clear()
            self._last_final_status = None
            self._ros.publish_final_goal(tx, ty, tyaw)
            # S1: Post-publish TOCTOU guard — cancel immediately if preempted/canceled mid-publish
            if not self._is_current(run_id, cancel_ev):
                self._ros.cancel_final_sync()
                return

            got = self._final_ev.wait(timeout=FINAL_TIMEOUT_S)
            if not self._is_current(run_id, cancel_ev):
                return
            st = self._last_final_status
            if not got or st is None:
                self._ros.cancel_final_sync()
                self._finish_if_current(
                    run_id, cancel_ev, name, "ABORTED", t0, detail="FINAL_TIMEOUT", elapsed_override=t_arrived_s, traveled_m=traveled
                )
                return
            if st.get("status") != "DONE":
                self._finish_if_current(
                    run_id,
                    cancel_ev,
                    name,
                    "ABORTED",
                    t0,
                    detail=f"FINAL_FAIL:{st.get('reason', '?')}",
                    elapsed_override=t_arrived_s,
                    traveled_m=traveled,
                )
                return

            # AMCL post-settle 0.40 s and residual check
            self._sleep(AMCL_POST_SETTLE_S)
            if not self._is_current(run_id, cancel_ev):
                return
            mx, my, myaw, _, _ = self._ros.get_map_pose()
            dist_m = math.hypot(mx - tx, my - ty)
            dyaw_deg = math.degrees(math.atan2(math.sin(myaw - tyaw), math.cos(myaw - tyaw)))
            if attempt < (FINAL_MAX_ATTEMPTS - 1) and (REFINE_DIST_MIN_M < dist_m < REFINE_DIST_MAX_M or abs(dyaw_deg) > REFINE_YAW_DEG):
                continue
            self._finish_if_current(
                run_id,
                cancel_ev,
                name,
                "SUCCEEDED",
                t0,
                err_cm=dist_m * 100.0,
                yaw_deg=dyaw_deg,
                detail=f"dist={dist_m * 100.0:.1f}cm, yaw={dyaw_deg:+.1f}°",
                elapsed_override=t_arrived_s,
                traveled_m=traveled,
            )
            return
