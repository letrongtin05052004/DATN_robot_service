"""FastAPI Gateway for CDT14 Dashboard (Spec §5.2 REST + §5.3 WebSocket)."""

from __future__ import annotations

import asyncio
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime
import json
import math
import os
from pathlib import Path
import threading
import time
from typing import Any, Literal
import uuid
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__
from .ai_client import AiStatusPoller, AiUpstreamError
from .audit import AuditLogger
from .auth import AuthError, AuthService, Session
from .camera_proxy import CameraProxyError, PiCameraProxy
from .config import AppConfig, PACKAGE_DIR, load_config
from .hybrid_goto import HybridGotoCoordinator
from .lease import ControlLeaseManager, LeaseError, probe_tcp_port
from .mock import MockRobotBackend
from .mqtt_client import MqttTelemetryClient
from .nav_manager import NavStackManager
from .ros_node import RosBridge
from .safety import SafetyController, SafetyError
from .state import StateStore
from .waypoints import TeachpointExistsError, load_static_map_png, load_waypoints_yaml, save_waypoint_atomic
from .ws import WebSocketHub

TZ_VN = ZoneInfo("Asia/Ho_Chi_Minh")
STATIC_DIR = PACKAGE_DIR / "static"


# ---- Request Schemas ----
class LoginBody(BaseModel):
    user: str
    password: str


class LeaseBody(BaseModel):
    action: Literal["acquire", "release", "takeover"]
    confirm: bool = False


class ModeBody(BaseModel):
    mode: Literal["MANUAL", "AUTO"]


class EStopBody(BaseModel):
    source: Literal["button", "key"] = "button"


class EStopResetBody(BaseModel):
    hold_ms: int


class GotoBody(BaseModel):
    name: str | None = None
    pose: list[float] | None = None
    frame: str = "map"


class TeachpointBody(BaseModel):
    name: str
    overwrite: bool = False


class MicBody(BaseModel):
    enabled: bool


class SpeakerBody(BaseModel):
    enabled: bool | None = None
    volume: int | None = Field(default=None, ge=0, le=100)


class VadBody(BaseModel):
    threshold_dbfs: int = Field(ge=-50, le=-25)


class CameraControlBody(BaseModel):
    stream: bool


class TtsBody(BaseModel):
    text: str = Field(min_length=1, max_length=200)


class DiagActionBody(BaseModel):
    action: Literal["ping_esp32", "reset_costmap", "test_tts", "reconnect_mqtt", "calibrate_imu"]


class HealAckBody(BaseModel):
    key: str = Field(default="*", min_length=1, max_length=64)


class AiInjectBody(BaseModel):
    text: str = Field(min_length=1, max_length=300)


class AiRoutingBody(BaseModel):
    mode: Literal["local_first", "local_only", "cloud_first"]


class AiBudgetBody(BaseModel):
    daily_budget_usd: float = Field(ge=0.005, le=50.0)
    auto_fallback_local_only: bool


class ConfirmBody(BaseModel):
    confirm: bool = False


class ConfirmPoseBody(BaseModel):
    pose: list[float] | None = None


def _err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"ok": False, "error": {"code": code, "message": message}})


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def create_app(
    config: AppConfig | None = None,
    *,
    backup_check=None,
    ros_bridge_override: Any = None,
    nav_manager_override: Any = None,
    waypoints_paths: tuple[Path, ...] | None = None,
) -> FastAPI:
    cfg = config if config is not None else load_config()
    is_read_only = (not cfg.mock) and cfg.read_only
    audit = AuditLogger(cfg.var_dir)
    auth = AuthService(cfg, audit)
    state = StateStore(cfg.stale_thresholds_s, cfg.warn_thresholds_s, empty_defaults=not cfg.mock)
    backend = MockRobotBackend(state, audit) if cfg.mock else None
    hub = WebSocketHub()

    logs_lock = threading.Lock()
    live_logs: list[dict[str, Any]] = []
    pending_live_logs: list[dict[str, Any]] = []

    def push_log(src: str, lv: str, msg: str) -> None:
        if backend is not None:
            backend.push_log(src, lv, msg)
            return
        item = {"ts": datetime.now(TZ_VN).strftime("%H:%M:%S.%f")[:-3], "src": src, "lv": lv, "msg": msg}
        with logs_lock:
            live_logs.append(item)
            if len(live_logs) > 2000:
                del live_logs[:-2000]
            pending_live_logs.append(item)

    def drain_logs(limit: int = 50) -> list[dict[str, Any]]:
        if backend is not None:
            return backend.drain_pending_logs(limit)
        with logs_lock:
            out = pending_live_logs[:limit]
            del pending_live_logs[:limit]
            return out

    loop_box: dict[str, asyncio.AbstractEventLoop | None] = {"loop": None}

    def _on_nav_result(payload: dict[str, Any]) -> None:
        lp = loop_box.get("loop")
        if lp is not None and lp.is_running():
            lp.call_soon_threadsafe(asyncio.create_task, hub.broadcast_event("nav_result", payload))

    ros_bridge: Any = None
    hybrid_goto: HybridGotoCoordinator | None = None
    mqtt_ro: MqttTelemetryClient | None = None
    ai_poller: AiStatusPoller | None = None
    cam_proxy: PiCameraProxy | None = None
    live_waypoints: dict[str, Any] = {}
    static_map_fallback: tuple[bytes, dict[str, Any]] | None = None
    if not cfg.mock:
        wp_read_path = waypoints_paths[-1] if waypoints_paths else None
        live_waypoints = load_waypoints_yaml(wp_read_path)
        static_map_fallback = load_static_map_png(cfg.nav_map_path)
        if ros_bridge_override is not None:
            ros_bridge = ros_bridge_override
        else:
            ros_bridge = RosBridge(state, read_only=is_read_only, on_log=push_log)
        if not is_read_only:
            dash_lease_gate = None
            lease_mode = os.getenv("ADAM_GOAL_LEASE_MODE", "off").strip().lower()
            if lease_mode in ("advisory", "enforce"):
                import sys as _sys

                ros_scripts = str(PACKAGE_DIR.parent / "ROS2" / "scripts")
                if ros_scripts not in _sys.path:
                    _sys.path.insert(0, ros_scripts)
                from goal_lease_gate import GoalLeaseGate  # type: ignore

                dash_lease_gate = GoalLeaseGate(
                    "dashboard_hybrid",
                    mode=lease_mode,
                    request_fn=getattr(ros_bridge, "send_lease_request_sync", None),
                    on_log=lambda lv, m: push_log("LEASE", lv, m),
                )
            hybrid_goto = HybridGotoCoordinator(
                ros_bridge,
                state,
                on_log=push_log,
                on_nav_result=_on_nav_result,
                lease_gate=dash_lease_gate,
            )
            if dash_lease_gate is not None:
                def _on_dash_lease_state(st_obj: dict[str, Any]) -> None:
                    dash_lease_gate.on_lease_state(st_obj)
                    ready_ep = st_obj.get("ready_epoch")
                    if ready_ep and st_obj.get("owner") == "dashboard_hybrid":
                        hybrid_goto.on_recovery_ready(str(ready_ep))

                ros_bridge._on_lease_state_cb = _on_dash_lease_state
            if hasattr(ros_bridge, "set_final_status_callback"):
                ros_bridge.set_final_status_callback(hybrid_goto.on_final_status)
        if ros_bridge_override is None:
            _seen_ai_nav_goals: deque[str] = deque(maxlen=100)
            _ai_nav_start_ts: dict[str, float] = {}
            _ai_nav_traveled: dict[str, tuple[float, float, float]] = {}

            def _accum_ai_traveled(gid: str) -> float | None:
                if not gid:
                    return None
                px = float(state.pose.get("x") or 0.0)
                py = float(state.pose.get("y") or 0.0)
                prev = _ai_nav_traveled.get(gid)
                if prev is None:
                    _ai_nav_traveled[gid] = (px, py, 0.0)
                    if len(_ai_nav_traveled) > 50:
                        _ai_nav_traveled.pop(next(iter(_ai_nav_traveled)), None)
                    return 0.0
                lx, ly, acc = prev
                step = math.hypot(px - lx, py - ly)
                if 0.002 < step < 1.0:
                    acc += step
                    _ai_nav_traveled[gid] = (px, py, acc)
                return acc

            def _on_ai_nav_status(data: dict[str, Any]) -> None:
                st_raw = str(data.get("state") or "").strip().upper()
                if not st_raw:
                    return
                goal_id = str(data.get("goal_id") or "")
                dest = str(data.get("destination_id") or "custom").strip() or "custom"
                label = f"[AI] {dest}"
                if hybrid_goto is not None and hybrid_goto.has_active_goal:
                    return
                if st_raw in ("ACCEPTED", "RUNNING"):
                    if goal_id and goal_id not in _ai_nav_start_ts:
                        _ai_nav_start_ts[goal_id] = time.monotonic()
                        if len(_ai_nav_start_ts) > 50:
                            _ai_nav_start_ts.pop(next(iter(_ai_nav_start_ts)), None)
                    nav_upd: dict[str, Any] = {
                        "state": "PLANNING" if st_raw == "ACCEPTED" else "NAVIGATING",
                        "goal": label,
                    }
                    dist_rem = data.get("distance_remaining_m")
                    if isinstance(dist_rem, (int, float)):
                        nav_upd["remaining_m"] = round(max(0.0, float(dist_rem)), 3)
                    raw_trav = data.get("traveled_m")
                    if isinstance(raw_trav, (int, float)):
                        nav_upd["traveled_m"] = round(max(0.0, float(raw_trav)), 3)
                    else:
                        acc = _accum_ai_traveled(goal_id)
                        if acc is not None:
                            nav_upd["traveled_m"] = round(acc, 3)
                    if goal_id and goal_id in _ai_nav_start_ts:
                        nav_upd["elapsed_s"] = round(max(0.0, time.monotonic() - _ai_nav_start_ts[goal_id]), 1)
                    state.update_section("nav", nav_upd)
                    return
                if st_raw in ("ARRIVED", "SUCCEEDED", "FAILED", "ABORTED", "CANCELED", "REJECTED"):
                    if goal_id and goal_id in _seen_ai_nav_goals:
                        return
                    if goal_id:
                        _seen_ai_nav_goals.append(goal_id)
                    mapped = "SUCCEEDED" if st_raw in ("ARRIVED", "SUCCEEDED") else ("CANCELED" if st_raw == "CANCELED" else "ABORTED")
                    t0 = _ai_nav_start_ts.pop(goal_id, None) if goal_id else None
                    final_acc = _accum_ai_traveled(goal_id)
                    if goal_id:
                        _ai_nav_traveled.pop(goal_id, None)
                    raw_trav = data.get("traveled_m")
                    if isinstance(raw_trav, (int, float)):
                        traveled_m: float | None = max(0.0, float(raw_trav))
                    elif final_acc is not None:
                        traveled_m = final_acc
                    elif isinstance(state.nav.get("traveled_m"), (int, float)):
                        traveled_m = max(0.0, float(state.nav["traveled_m"]))
                    else:
                        traveled_m = None
                    raw_elapsed = data.get("elapsed_s")
                    if isinstance(raw_elapsed, (int, float)):
                        elapsed_s = max(0.0, float(raw_elapsed))
                    elif t0 is not None:
                        elapsed_s = max(0.0, time.monotonic() - t0)
                    else:
                        elapsed_s = 0.0
                    raw_err = data.get("err_cm")
                    if isinstance(raw_err, (int, float)):
                        err_cm: float | None = float(raw_err)
                    elif isinstance(data.get("distance_remaining_m"), (int, float)):
                        err_cm = float(data["distance_remaining_m"]) * 100.0
                    else:
                        err_cm = None
                    raw_yaw = data.get("yaw_deg")
                    yaw_deg: float | None = float(raw_yaw) if isinstance(raw_yaw, (int, float)) else None
                    nav_fin: dict[str, Any] = {
                        "state": mapped,
                        "goal": label,
                        "elapsed_s": round(elapsed_s, 1),
                        "path": [],
                    }
                    if traveled_m is not None:
                        nav_fin["traveled_m"] = round(traveled_m, 3)
                    state.update_section("nav", nav_fin)
                    detail = str(data.get("reason") or "")
                    if err_cm is not None and yaw_deg is not None:
                        detail = f"dist={err_cm:.1f}cm, err_yaw={yaw_deg:+.1f}°"
                        raw_target_yaw = data.get("target_yaw")
                        if (
                            isinstance(raw_target_yaw, (int, float))
                            and not isinstance(raw_target_yaw, bool)
                            and math.isfinite(float(raw_target_yaw))
                        ):
                            detail += f", target={math.degrees(float(raw_target_yaw)):+.1f}°"
                        yaw_src = str(data.get("yaw_source") or "").strip()
                        if yaw_src:
                            detail += f" [{yaw_src}]"
                    if hybrid_goto is not None:
                        hybrid_goto.record_external_trip(
                            label, mapped, elapsed_s, err_cm, yaw_deg, traveled_m=traveled_m, detail=detail
                        )

            mqtt_ro = MqttTelemetryClient(
                cfg.mqtt_host,
                cfg.mqtt_port,
                state,
                on_log=push_log,
                read_only=is_read_only,
                on_external_nav_status=_on_ai_nav_status,
            )
            ai_poller = AiStatusPoller(cfg.ai_backend_url, state, internal_token=cfg.internal_token)
            cam_proxy = PiCameraProxy(cfg.pi_camera_url, internal_token=cfg.internal_token)

    nav_manager: NavStackManager | None = None
    if nav_manager_override is not None:
        nav_manager = nav_manager_override
    elif backend is None and not is_read_only:
        nav_manager = NavStackManager(
            state,
            var_dir=cfg.var_dir,
            spine_host=cfg.spine_host,
            map_yaml=cfg.nav_map_path,
            systemd_unit=cfg.nav_systemd_unit,
            enabled=cfg.auto_manage_nav,
            ros_bridge=ros_bridge,
            on_log=push_log,
        )

    probe_fn = (
        backup_check
        if backup_check is not None
        else (lambda: probe_tcp_port(cfg.backup_dashboard_host, cfg.backup_dashboard_port))
    )
    backup_8899_cached = {"running": False}

    safety_box: dict[str, SafetyController] = {}

    def _on_before_takeover(prev_sid: str) -> None:
        if "s" in safety_box:
            safety_box["s"].on_before_takeover(prev_sid)

    lease = ControlLeaseManager(
        audit=audit,
        ttl_s=cfg.lease_ttl_s,
        backup_check=probe_fn,
        on_before_takeover=_on_before_takeover,
    )

    # Honest read-only callbacks when CDT14_READ_ONLY=1 (P2)
    async def _ro_estop() -> bool:
        push_log("SYS", "WARN", "P2 chỉ đọc — E-STOP phần mềm chưa nối robot, dùng nút vật lý")
        return False

    async def _ro_reset_estop() -> tuple[bool, str]:
        return False, "READ_ONLY_P2: E-STOP phần mềm chưa nối robot, dùng nút vật lý"

    async def _ro_noop_cancel(*_args: Any) -> None:
        return None

    # Live P3 callbacks wired to ROS 2 services + HybridGotoCoordinator
    async def _live_estop() -> bool:
        return await asyncio.to_thread(ros_bridge.call_estop_sync)

    async def _live_reset_estop() -> tuple[bool, str]:
        return await asyncio.to_thread(ros_bridge.call_reset_estop_sync)

    async def _live_cancel_nav(reason: str) -> None:
        if hybrid_goto is not None:
            # S3: avoid duplicate /adam/cancel_final on estop (SafetyController already calls cancel_final)
            await asyncio.to_thread(hybrid_goto.cancel, reason, call_cancel_final=(reason != "estop"))

    async def _live_cancel_final() -> None:
        await asyncio.to_thread(ros_bridge.call_cancel_final_sync)

    if backend is not None:
        pub_twist_cb = backend.publish_twist
        robot_estop_cb = backend.robot_estop
        robot_reset_cb = backend.robot_reset_estop
        cancel_nav_cb = backend.cancel_nav
        cancel_final_cb = backend.cancel_final
    elif is_read_only:
        pub_twist_cb = lambda _vx, _wz: None
        robot_estop_cb = _ro_estop
        robot_reset_cb = _ro_reset_estop
        cancel_nav_cb = _ro_noop_cancel
        cancel_final_cb = _ro_noop_cancel
    else:
        pub_twist_cb = ros_bridge.publish_twist
        robot_estop_cb = _live_estop
        robot_reset_cb = _live_reset_estop
        cancel_nav_cb = _live_cancel_nav
        cancel_final_cb = _live_cancel_final

    safety = SafetyController(
        config=cfg,
        lease=lease,
        audit=audit,
        publish_twist=pub_twist_cb,
        robot_estop=robot_estop_cb,
        robot_reset_estop=robot_reset_cb,
        cancel_nav=cancel_nav_cb,
        cancel_final=cancel_final_cb,
    )
    safety_box["s"] = safety

    seq_counter = {"n": 0}

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        stop_ev = asyncio.Event()
        loop_box["loop"] = asyncio.get_running_loop()

        async def watchdog_loop() -> None:
            while not stop_ev.is_set():
                if not is_read_only:
                    safety.step_watchdog()
                await asyncio.sleep(1.0 / cfg.watchdog_hz)

        # R7: Dedicated 1 Hz AI poller task so slow :8008 NEVER stalls 10 Hz telemetry
        async def ai_poll_loop() -> None:
            while not stop_ev.is_set():
                if ai_poller is not None:
                    await ai_poller.poll_once()
                await asyncio.sleep(1.0)

        async def telemetry_loop() -> None:
            tick = 0
            no_holder_auto_since: float | None = None
            while not stop_ev.is_set():
                if backend is not None:
                    backend.step_physics(0.1)
                seq_counter["n"] += 1
                frame = state.build_telemetry_frame(
                    seq=seq_counter["n"],
                    state_meta={
                        "mode": safety.mode,
                        "estop": safety.estop,
                        "estop_robot_ack": safety.estop_robot_ack,
                        "lease": {
                            "holder": lease.current.holder if lease.current else None,
                            "lease_id": lease.current.lease_id if lease.current else None,
                        },
                        "backup_8899": backup_8899_cached["running"],
                        "read_only_p2": is_read_only,
                    },
                )
                await hub.broadcast(frame)
                tick += 1
                if tick % 2 == 0:
                    logs = drain_logs(50)
                    if logs:
                        await hub.broadcast({"t": "log", "items": logs})
                if tick % 10 == 0:
                    if lease.tick():
                        await hub.broadcast_event("lease_changed", lease.snapshot())
                    if tick % 50 == 0:
                        backup_8899_cached["running"] = await asyncio.to_thread(lease.is_backup_running, True)
                    if tick % 864000 == 0:
                        await asyncio.to_thread(audit.prune_old_files)
                    # Spec §4.4: AUTO_CANCEL_ON_OPERATOR_LOSS_S (both mock & P3 live)
                    nav_active = state.nav["state"] in ("PLANNING", "NAVIGATING", "FINAL_PI5", "REFINE_PI5")
                    if (not is_read_only) and cfg.auto_cancel_on_operator_loss_s > 0 and safety.mode == "AUTO" and nav_active and lease.current is None:
                        now_m = asyncio.get_running_loop().time()
                        if no_holder_auto_since is None:
                            no_holder_auto_since = now_m
                        elif (now_m - no_holder_auto_since) >= cfg.auto_cancel_on_operator_loss_s:
                            no_holder_auto_since = None
                            await cancel_nav_cb("operator_loss")
                            await cancel_final_cb()
                            audit.record(
                                user="system",
                                role="SYSTEM",
                                ip="",
                                action="nav.auto_cancel_operator_loss",
                                args={"timeout_s": cfg.auto_cancel_on_operator_loss_s},
                                result="canceled",
                            )
                            await hub.broadcast_event("nav_result", {"state": "CANCELED", "reason": "operator_loss"})
                    else:
                        no_holder_auto_since = None
                if mqtt_ro is not None:
                    try:
                        cur_mode = str(safety.mode or "MANUAL").strip().upper()
                        if cur_mode in ("MANUAL", "AUTO") and cur_mode != mqtt_ro._last_control_mode:
                            mqtt_ro.publish_control_mode(cur_mode)
                    except Exception:
                        pass
                await asyncio.sleep(0.1)

        audit.prune_old_files()
        if ros_bridge is not None and ros_bridge_override is None:
            ros_bridge.start()
        if mqtt_ro is not None:
            mqtt_ro.start()
        if nav_manager is not None and nav_manager.enabled:
            if hasattr(nav_manager, "start_recovery"):
                nav_manager.start_recovery(safety, cancel_final_cb)
            else:
                await nav_manager.recover_on_startup(safety, cancel_final_cb)
        t_wd = asyncio.create_task(watchdog_loop())
        t_tel = asyncio.create_task(telemetry_loop())
        t_ai = asyncio.create_task(ai_poll_loop()) if ai_poller is not None else None
        try:
            yield
        finally:
            stop_ev.set()
            loop_box["loop"] = None
            t_wd.cancel()
            t_tel.cancel()
            if t_ai is not None:
                t_ai.cancel()
            tasks = [t for t in (t_wd, t_tel, t_ai) if t is not None]
            await asyncio.gather(*tasks, return_exceptions=True)
            if nav_manager is not None:
                # Gate G5: preserve active AUTO Nav2 stack on Gateway restart
                await nav_manager.shutdown(preserve_running=True)
            if ros_bridge is not None and ros_bridge_override is None:
                ros_bridge.stop()
            if mqtt_ro is not None:
                mqtt_ro.stop()
            if ai_poller is not None:
                await ai_poller.close()
            if cam_proxy is not None:
                await cam_proxy.close()

    app = FastAPI(title="CDT14 Dashboard Gateway", version=__version__, lifespan=lifespan)
    app.state.cfg = cfg
    app.state.auth = auth
    app.state.lease = lease
    app.state.safety = safety
    app.state.state_store = state
    app.state.backend = backend
    app.state.ros_bridge = ros_bridge
    app.state.hybrid_goto = hybrid_goto
    app.state.audit = audit
    app.state.hub = hub

    # ---- Exception Handlers ----
    @app.exception_handler(AuthError)
    async def _handle_auth_err(_req: Request, exc: AuthError):
        return _err(exc.status, exc.code, exc.message)

    @app.exception_handler(LeaseError)
    async def _handle_lease_err(_req: Request, exc: LeaseError):
        return _err(exc.status, exc.code, exc.message)

    @app.exception_handler(SafetyError)
    async def _handle_safety_err(_req: Request, exc: SafetyError):
        return _err(exc.status, exc.code, exc.message)

    @app.exception_handler(AiUpstreamError)
    async def _handle_ai_err(_req: Request, exc: AiUpstreamError):
        return _err(exc.status, exc.code, exc.message)

    @app.exception_handler(CameraProxyError)
    async def _handle_cam_err(_req: Request, exc: CameraProxyError):
        return _err(exc.status, exc.code, exc.message)

    # ---- Auth & CSRF Helpers ----
    def _check_csrf(request: Request, require_json: bool = True) -> None:
        origin = request.headers.get("origin")
        host = request.headers.get("host")
        if not auth.check_origin(origin, host):
            raise AuthError(403, "CSRF_ORIGIN_BLOCKED", "Origin không hợp lệ hoặc thiếu header Origin")
        if require_json:
            ctype = request.headers.get("content-type", "")
            if "application/json" not in ctype.lower():
                raise AuthError(400, "VALIDATION", "Yêu cầu Content-Type: application/json")

    def _require_session(request: Request) -> Session:
        sid = request.cookies.get(AuthService.COOKIE_NAME)
        sess = auth.get_session(sid, touch=True)
        if sess is None:
            raise AuthError(401, "AUTH_REQUIRED", "Chưa đăng nhập hoặc phiên đã hết hạn")
        return sess

    def _require_op(request: Request, *, need_lease: bool = False) -> Session:
        sess = _require_session(request)
        if sess.role != "OPERATOR":
            raise AuthError(403, "FORBIDDEN_ROLE", "Chức năng này chỉ dành cho OPERATOR")
        if need_lease and not lease.is_holder(sess.sid):
            raise LeaseError(403, "LEASE_REQUIRED", "Cần nhận quyền điều khiển (Control Lease) trước")
        return sess

    def _require_control_writable() -> None:
        """Block control writes when running in P2 read-only mode (CDT14_READ_ONLY=1)."""
        if is_read_only:
            raise SafetyError(503, "READ_ONLY_P2", "Pha 2 đang ở chế độ chỉ đọc — tắt CDT14_READ_ONLY để điều khiển")

    def _require_p4_writable() -> None:
        """Block Media/AI/Cost writes until P4 when running in live mode."""
        if is_read_only:
            raise SafetyError(503, "READ_ONLY_P2", "Pha 2 đang ở chế độ chỉ đọc — tính năng ghi sẽ mở ở Pha 3/4")
        if backend is None:
            raise SafetyError(503, "UPSTREAM_UNAVAILABLE", "Tính năng Camera/Media/AI sẽ nối ở Pha 4")

    # ---- Public Health ----
    @app.get("/api/health")
    async def api_health():
        return {"ok": True, "version": __version__}

    # ---- Auth ----
    @app.post("/api/auth/login")
    async def api_login(body: LoginBody, request: Request, response: Response):
        _check_csrf(request, require_json=True)
        sess = auth.login(body.user, body.password, _client_ip(request))
        response.set_cookie(
            key=AuthService.COOKIE_NAME,
            value=sess.sid,
            httponly=True,
            samesite="lax",
            secure=cfg.tls,
            path="/",
            max_age=int(cfg.session_absolute_s),
        )
        return {"ok": True, "user": sess.user, "role": sess.role}

    @app.post("/api/auth/logout")
    async def api_logout(request: Request, response: Response):
        _check_csrf(request, require_json=False)
        sess = _require_session(request)
        lease.release(sess.sid, reason="logout", ip=_client_ip(request))
        auth.logout(sess.sid, _client_ip(request))
        response.delete_cookie(AuthService.COOKIE_NAME, path="/")
        await hub.broadcast_event("lease_changed", lease.snapshot())
        return {"ok": True}

    @app.get("/api/auth/me")
    async def api_me(request: Request):
        sess = _require_session(request)
        return {
            "ok": True,
            "user": sess.user,
            "role": sess.role,
            "lease": lease.snapshot(sess.sid),
            "session_expires": sess.expires_iso(),
        }

    # ---- Control, Lease, Mode, E-STOP ----
    @app.post("/api/control/lease")
    async def api_lease(body: LeaseBody, request: Request):
        _check_csrf(request)
        sess = _require_op(request)
        ip = _client_ip(request)
        if body.action == "acquire":
            info = lease.acquire(sess, ip)
            await hub.broadcast_event("lease_changed", lease.snapshot())
            return {"ok": True, "lease_id": info.lease_id, "holder": info.holder}
        if body.action == "takeover":
            info = lease.takeover(sess, body.confirm, ip)
            await hub.broadcast_event("lease_changed", lease.snapshot())
            return {"ok": True, "lease_id": info.lease_id, "holder": info.holder}
        lease.release(sess.sid, reason="explicit", ip=ip)
        await hub.broadcast_event("lease_changed", lease.snapshot())
        return {"ok": True, "lease_id": None, "holder": None}

    @app.post("/api/control/mode")
    async def api_mode(body: ModeBody, request: Request):
        _check_csrf(request)
        sess = _require_op(request, need_lease=True)
        _require_control_writable()
        if nav_manager is not None and nav_manager.enabled and nav_manager.is_transitioning():
            return _err(409, "NAV_STACK_TRANSITION", "Nav2 đang khởi động/tắt/khôi phục — chờ hoàn tất rồi đổi chế độ")
        new_mode = await safety.set_mode(body.mode, sess, _client_ip(request))
        if mqtt_ro is not None:
            mqtt_ro.publish_control_mode(new_mode)
        nav_stack: dict[str, Any] | None = None
        if nav_manager is not None and nav_manager.enabled:
            if new_mode == "AUTO":
                nav_stack = await nav_manager.start_auto()
            else:
                nav_stack = await nav_manager.stop_auto()
        return {"ok": True, "mode": new_mode, "nav_stack": nav_stack}

    @app.post("/api/control/estop")
    async def api_estop(body: EStopBody, request: Request):
        _check_csrf(request)
        sess = _require_session(request)  # ANY role (including VIEWER) allowed!
        res = await safety.trigger_estop(sess, body.source, _client_ip(request))
        await hub.broadcast_event("estop", {**res, "by": sess.user})
        return {"ok": True, **res}

    @app.post("/api/control/estop/reset")
    async def api_estop_reset(body: EStopResetBody, request: Request):
        _check_csrf(request)
        sess = _require_op(request, need_lease=False)
        res = await safety.reset_estop(sess, body.hold_ms, _client_ip(request))
        recovery: dict[str, Any] | None = None
        if backend is None and not is_read_only and ros_bridge is not None:
            if hybrid_goto is not None:
                await asyncio.to_thread(hybrid_goto.cancel, "full_recovery", call_cancel_final=False)
            sup_act = os.getenv("ADAM_SUPERVISOR_ACT", "false").strip().lower() in ("1", "true", "yes")
            if sup_act:
                # Spec §6.2: when ADAM_SUPERVISOR_ACT=true, MUST delegate and NEVER silently fall back to parallel full_recovery_sync
                recovery = await asyncio.to_thread(ros_bridge.send_supervisor_request_sync, "full_recovery", sess.user)
            else:
                recovery = await asyncio.to_thread(ros_bridge.full_recovery_sync)
        payload = {"ok": True, **res}
        if recovery is not None:
            payload["recovery_msg"] = recovery.get("msg", "")
            payload["recovery_warn"] = bool(recovery.get("warn", False))
        await hub.broadcast_event("estop_reset", {**res, "by": sess.user})
        return payload

    # ---- Navigation ----
    @app.get("/api/nav/map")
    async def api_nav_map(request: Request):
        _require_session(request)
        if ros_bridge is not None:
            meta = ros_bridge.map_metadata()
            if not meta.get("width") and static_map_fallback is not None:
                return {"ok": True, **static_map_fallback[1]}
            return {"ok": True, **meta}
        return {"ok": True, **backend.map_metadata()}

    @app.get("/api/nav/map.png")
    async def api_nav_map_png(request: Request):
        _require_session(request)
        if ros_bridge is not None:
            png = ros_bridge.map_png_bytes()
            if not png and static_map_fallback is not None:
                png = static_map_fallback[0]
            if not png:
                return _err(503, "UPSTREAM_UNAVAILABLE", "Chưa nhận được /map từ ROS 2")
            return Response(content=png, media_type="image/png")
        return Response(content=backend.map_png_bytes(), media_type="image/png")

    @app.get("/api/nav/teachpoints")
    async def api_get_teachpoints(request: Request):
        _require_session(request)
        if not cfg.mock:
            return {
                "ok": True,
                "map_id": live_waypoints.get("map_id", "floor_x3_map"),
                "source_map_sha256": live_waypoints.get("source_map_sha256", ""),
                "waypoints": live_waypoints.get("waypoints", {}),
                "history": list(hybrid_goto.history)[:10] if hybrid_goto is not None else [],
            }
        return {
            "ok": True,
            "map_id": getattr(backend, "map_id", "floor_x3_map"),
            "source_map_sha256": backend.map_metadata()["sha256"],
            "waypoints": backend.waypoints,
            "history": backend.nav_history[:10],
        }

    @app.post("/api/nav/teachpoints")
    async def api_save_teachpoint(body: TeachpointBody, request: Request):
        _check_csrf(request)
        sess = _require_op(request, need_lease=True)
        _require_control_writable()
        try:
            if backend is not None:
                saved = backend.save_teachpoint(body.name)
            else:
                if state.is_stale("tf"):
                    return _err(409, "POSE_STALE", "TF map->base_footprint đang STALE — không lưu teachpoint")
                vx, wz = ros_bridge.get_odom_vel()
                if abs(vx) >= 0.02 or abs(wz) >= 0.05:
                    return _err(409, "ROBOT_MOVING", f"Robot đang chuyển động (v={vx:.2f}, w={wz:.2f}) — dừng hẳn trước khi lưu")
                mx, my, myaw, src, cov = ros_bridge.get_map_pose()
                if cov and max(abs(float(c)) for c in cov) > 0.05:
                    return _err(409, "AMCL_COV_HIGH", f"Độ lệch AMCL cov quá cao ({max(cov):.4f} > 0.05) — định vị lại trước khi lưu")
                saved = save_waypoint_atomic(
                    body.name, (mx, my, myaw), cov, overwrite=body.overwrite, paths=waypoints_paths
                )
                saved["src"] = src
                wp_read_path = waypoints_paths[-1] if waypoints_paths else None
                live_waypoints.clear()
                live_waypoints.update(load_waypoints_yaml(wp_read_path))
                push_log("ROS2", "INFO", f"Saved teachpoint [{saved['name']}] at {saved['pose']} ({src})")
        except TeachpointExistsError as exc:
            return _err(409, "TEACHPOINT_EXISTS", str(exc))
        except ValueError as exc:
            return _err(400, "VALIDATION", str(exc))
        audit.record(
            user=sess.user,
            role=sess.role,
            ip=_client_ip(request),
            action="nav.teachpoint_save",
            args=saved,
            result="ok",
            lease=lease.current.lease_id if lease.current else None,
        )
        return {"ok": True, **saved}

    @app.post("/api/nav/goto")
    async def api_nav_goto(body: GotoBody, request: Request):
        _check_csrf(request)
        sess = _require_op(request, need_lease=True)
        _require_control_writable()
        if safety.estop:
            return _err(409, "ESTOP_ACTIVE", "Không thể điều hướng khi E-STOP đang khóa")
        if safety.mode != "AUTO":
            return _err(409, "MODE_MISMATCH", "Chuyển sang chế độ AUTO trước khi gửi điểm đến")
        if backend is None and nav_manager is not None and nav_manager.enabled:
            ns = nav_manager.status()
            if ns.get("state") != "active":
                return _err(409, "NAV_STACK_NOT_READY", "Nav2 tự hành chưa ACTIVE — chờ khởi động xong")
            if not nav_manager.is_localized():
                return _err(409, "NOT_LOCALIZED", "AMCL chưa hội tụ (cov > 0.25) — đặt 2D Pose Estimate trước khi tự hành")
        try:
            if backend is not None:
                res = await backend.goto(name=body.name, pose=body.pose)
            else:
                if body.name:
                    wp = (live_waypoints.get("waypoints") or {}).get(body.name)
                    if not wp:
                        raise KeyError(f"Không tìm thấy teachpoint '{body.name}'")
                    goal_name = body.name
                    goal_pose = [float(v) for v in wp["pose"]]
                elif body.pose and len(body.pose) == 3:
                    goal_name = "custom"
                    goal_pose = [float(v) for v in body.pose]
                else:
                    raise ValueError("Cần cung cấp 'name' hoặc 'pose=[x, y, yaw]'")
                assert hybrid_goto is not None
                res = await asyncio.to_thread(hybrid_goto.start_goto, goal_name, goal_pose)
        except (KeyError, ValueError) as exc:
            return _err(400, "VALIDATION", str(exc))
        audit.record(
            user=sess.user,
            role=sess.role,
            ip=_client_ip(request),
            action="nav.goto",
            args={"name": body.name, "pose": body.pose},
            result="accepted",
            lease=lease.current.lease_id if lease.current else None,
        )
        return {"ok": True, **res}

    @app.post("/api/nav/confirm_pose")
    async def api_nav_confirm_pose(body: ConfirmPoseBody, request: Request):
        _check_csrf(request)
        sess = _require_op(request, need_lease=True)
        _require_control_writable()
        if body.pose is not None and len(body.pose) != 3:
            return _err(400, "VALIDATION", "pose phải có đúng 3 phần tử [x, y, yaw]")
        st = None
        if nav_manager is not None:
            st = await nav_manager.confirm_pose(body.pose)
        audit.record(
            user=sess.user,
            role=sess.role,
            ip=_client_ip(request),
            action="nav.confirm_pose",
            args={"pose": body.pose},
            result="ok",
            lease=lease.current.lease_id if lease.current else None,
        )
        return {"ok": True, "nav_stack": st}

    @app.post("/api/nav/global_localize")
    async def api_nav_global_localize(request: Request):
        _check_csrf(request, require_json=False)
        sess = _require_op(request, need_lease=True)
        _require_control_writable()
        if safety.estop:
            return _err(409, "ESTOP_ACTIVE", "Reset E-STOP trước khi tự dò vị trí AMCL")
        await cancel_nav_cb("global_localize")
        await cancel_final_cb()
        if nav_manager is None:
            return _err(503, "NAV_UNAVAILABLE", "NavManager chưa sẵn sàng")
        res = await nav_manager.global_localize(stop_check=lambda: bool(safety.estop))
        audit.record(
            user=sess.user,
            role=sess.role,
            ip=_client_ip(request),
            action="nav.global_localize",
            args={},
            result="ok" if res.get("ok") else "fail",
            lease=lease.current.lease_id if lease.current else None,
        )
        if not res.get("ok"):
            return _err(503, "GLOBAL_LOC_FAIL", str(res.get("error", "Không gọi được /reinitialize_global_localization")))
        return res

    @app.post("/api/nav/cancel")
    async def api_nav_cancel(request: Request):
        _check_csrf(request, require_json=False)
        sess = _require_op(request, need_lease=True)
        _require_control_writable()
        await cancel_nav_cb("operator")
        await cancel_final_cb()
        audit.record(
            user=sess.user,
            role=sess.role,
            ip=_client_ip(request),
            action="nav.cancel",
            args={},
            result="ok",
            lease=lease.current.lease_id if lease.current else None,
        )
        return {"ok": True, "state": state.nav["state"]}

    @app.post("/api/nav/resume")
    async def api_nav_resume(request: Request):
        _check_csrf(request, require_json=False)
        sess = _require_op(request, need_lease=True)
        _require_control_writable()
        if safety.estop:
            return _err(409, "ESTOP_ACTIVE", "Reset E-STOP trước khi tiếp tục hành trình")
        try:
            if backend is not None:
                res = await backend.resume_nav()
            else:
                assert hybrid_goto is not None
                res = await asyncio.to_thread(hybrid_goto.resume)
        except ValueError as exc:
            return _err(400, "VALIDATION", str(exc))
        audit.record(
            user=sess.user,
            role=sess.role,
            ip=_client_ip(request),
            action="nav.resume",
            args={"goal": res.get("goal")},
            result="ok",
            lease=lease.current.lease_id if lease.current else None,
        )
        return {"ok": True, **res}

    # ---- Media & Camera ----
    @app.get("/api/media/camera.mjpg")
    async def api_media_camera_mjpg(request: Request):
        from starlette.background import BackgroundTask
        _require_session(request)
        if cam_proxy is None:
            return _err(503, "UPSTREAM_UNAVAILABLE", "Camera MJPEG proxy chỉ khả dụng ở chế độ live")
        stream_iter, close_cb = await cam_proxy.open_mjpeg_stream()
        return StreamingResponse(
            stream_iter,
            media_type="multipart/x-mixed-replace; boundary=frame",
            headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
            background=BackgroundTask(close_cb),
        )

    @app.get("/api/media/camera.jpg")
    async def api_media_camera_jpg(request: Request):
        _require_session(request)
        if cam_proxy is None:
            return _err(503, "UPSTREAM_UNAVAILABLE", "Camera snapshot chỉ khả dụng ở chế độ live")
        jpg = await cam_proxy.get_snapshot()
        return Response(content=jpg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.post("/api/media/mic")
    async def api_media_mic(body: MicBody, request: Request):
        _check_csrf(request)
        sess = _require_op(request)
        _require_control_writable()
        if backend is None:
            if mqtt_ro is None or not mqtt_ro.publish_audio_control("mic", body.enabled):
                return _err(503, "UPSTREAM_UNAVAILABLE", "MQTT audio control chưa sẵn sàng")
        state.update_section("audio", {"mic": body.enabled, "vad_state": "listening" if body.enabled else "muted"})
        audit.record(user=sess.user, role=sess.role, ip=_client_ip(request), action="media.mic", args={"enabled": body.enabled}, result="ok")
        return {"ok": True, "mic": body.enabled}

    @app.post("/api/media/speaker")
    async def api_media_speaker(body: SpeakerBody, request: Request):
        _check_csrf(request)
        sess = _require_op(request)
        _require_control_writable()
        if backend is None:
            if mqtt_ro is None:
                return _err(503, "UPSTREAM_UNAVAILABLE", "MQTT audio control chưa sẵn sàng")
            if body.enabled is not None and not mqtt_ro.publish_audio_control("speaker", body.enabled):
                return _err(503, "UPSTREAM_UNAVAILABLE", "Gửi lệnh MQTT speaker thất bại")
            if body.volume is not None and not mqtt_ro.publish_audio_control("volume", body.volume):
                return _err(503, "UPSTREAM_UNAVAILABLE", "Gửi lệnh MQTT volume thất bại")
        upd: dict[str, Any] = {}
        if body.enabled is not None:
            upd["speaker"] = body.enabled
        if body.volume is not None:
            upd["volume"] = body.volume
        if upd:
            state.update_section("audio", upd)
        audit.record(user=sess.user, role=sess.role, ip=_client_ip(request), action="media.speaker", args=body.model_dump(exclude_none=True), result="ok")
        return {"ok": True, "speaker": state.audio["speaker"], "volume": state.audio["volume"]}

    @app.post("/api/media/vad")
    async def api_media_vad(body: VadBody, request: Request):
        _check_csrf(request)
        sess = _require_op(request)
        _require_control_writable()
        if backend is None:
            if mqtt_ro is None or not mqtt_ro.publish_audio_control("vad", body.threshold_dbfs):
                return _err(503, "UPSTREAM_UNAVAILABLE", "MQTT audio control chưa sẵn sàng")
        state.update_section("audio", {"vad_threshold_dbfs": body.threshold_dbfs})
        audit.record(user=sess.user, role=sess.role, ip=_client_ip(request), action="media.vad", args={"threshold_dbfs": body.threshold_dbfs}, result="ok")
        return {"ok": True, "vad_threshold_dbfs": body.threshold_dbfs}

    @app.post("/api/media/camera")
    async def api_media_camera(body: CameraControlBody, request: Request):
        _check_csrf(request)
        sess = _require_op(request)
        _require_control_writable()
        if backend is not None:
            backend.camera_stream_enabled = body.stream
        else:
            if cam_proxy is None:
                return _err(503, "UPSTREAM_UNAVAILABLE", "Camera proxy chưa sẵn sàng")
            await cam_proxy.set_stream(body.stream)
        audit.record(user=sess.user, role=sess.role, ip=_client_ip(request), action="media.camera", args={"stream": body.stream}, result="ok")
        return {"ok": True, "stream": body.stream}

    @app.post("/api/media/face_orient")
    async def api_media_face_orient(body: MicBody, request: Request):
        _check_csrf(request)
        sess = _require_op(request)
        _require_control_writable()
        want = bool(body.enabled)
        if backend is not None:
            state.update_section("vision", {"face_orient_enabled": want})
            res = {"ok": True, "enabled": want}
        else:
            if ai_poller is None:
                return _err(503, "UPSTREAM_UNAVAILABLE", "AI ADAM client chưa sẵn sàng")
            try:
                res = await ai_poller.set_face_orient(want)
            except AiUpstreamError as exc:
                return _err(exc.status_code, exc.code, exc.message)
        audit.record(
            user=sess.user,
            role=sess.role,
            ip=_client_ip(request),
            action="media.face_orient",
            args={"enabled": bool(res.get("enabled", want))},
            result="ok",
        )
        return {"ok": True, "enabled": bool(res.get("enabled", want))}

    @app.post("/api/media/tts")
    async def api_media_tts(body: TtsBody, request: Request):
        _check_csrf(request)
        sess = _require_op(request)
        _require_control_writable()
        if backend is not None:
            msg_id = f"tts_{int(datetime.now(TZ_VN).timestamp() * 1000) % 100000}"
            push_log("AUDIO", "INFO", f"TTS test queued ({msg_id}): {body.text}")
        else:
            if ai_poller is None:
                return _err(503, "UPSTREAM_UNAVAILABLE", "AI ADAM TTS chưa sẵn sàng")
            res = await ai_poller.send_tts(body.text)
            msg_id = str(res.get("message_id", ""))
            push_log("AUDIO", "INFO", f"TTS live queued ({msg_id}): {body.text}")
        audit.record(user=sess.user, role=sess.role, ip=_client_ip(request), action="media.tts", args={"len": len(body.text)}, result="ok")
        return {"ok": True, "message_id": msg_id}

    # ---- Diagnostics ----
    @app.post("/api/diag/action")
    async def api_diag_action(body: DiagActionBody, request: Request):
        _check_csrf(request)
        sess = _require_session(request)
        if body.action != "ping_esp32" and sess.role != "OPERATOR":
            raise AuthError(403, "FORBIDDEN_ROLE", "Thao tác chẩn đoán này chỉ dành cho OPERATOR")
        _require_control_writable()
        if backend is None:
            if body.action == "ping_esp32":
                esp = state.health["esp32"]
                out = f"ESP32 {state.source_status('esp32').upper()} (telem={esp.get('t_rate_hz')} Hz, odom={esp.get('odom_hz')} Hz, fault={esp.get('esp_fault')})"
            elif body.action == "reset_costmap":
                ok, msg = await asyncio.to_thread(ros_bridge.clear_costmaps_sync)
                if not ok:
                    return _err(503, "UPSTREAM_UNAVAILABLE", f"Clear costmap thất bại: {msg}")
                out = f"Cleared costmaps ({msg})"
            else:
                return _err(503, "UPSTREAM_UNAVAILABLE", f"Thao tác {body.action} sẽ nối ở Pha 4")
        else:
            outputs = {
                "ping_esp32": "PONG from DUAL-C8-A1 (RTT 6.4 ms, esp_fault=0x00)",
                "reset_costmap": "Cleared /global_costmap and /local_costmap OK",
                "test_tts": "Queued test phrase -> ACK playing -> played (1.2 s)",
                "reconnect_mqtt": "Mosquitto paho reconnected & resubscribed robot/#",
                "calibrate_imu": "MPU6050 gyro bias calibrated (standstill 2.0 s)",
            }
            out = outputs[body.action]
        push_log("SYS", "INFO", f"diag.{body.action}: {out}")
        audit.record(user=sess.user, role=sess.role, ip=_client_ip(request), action="diag.action", args={"action": body.action}, result="ok")
        return {"ok": True, "action": body.action, "output": out}

    @app.post("/api/heal/ack")
    async def api_heal_ack(body: HealAckBody, request: Request):
        _check_csrf(request)
        sess = _require_op(request, need_lease=True)
        _require_control_writable()
        cmd_id = f"ack-{uuid.uuid4().hex[:8]}"
        if backend is not None:
            res = {"cmd_id": cmd_id, "ok": True, "code": "OK", "epoch": "mock-0001"}
        elif ros_bridge is not None and hasattr(ros_bridge, "send_heal_ack_sync"):
            res = await asyncio.to_thread(ros_bridge.send_heal_ack_sync, cmd_id, body.key, sess.user)
        else:
            res = {"cmd_id": cmd_id, "ok": False, "code": "BRIDGE_UNAVAILABLE", "epoch": ""}
        ok = bool(res.get("ok", False))
        code = str(res.get("code", "UNKNOWN"))
        audit.record(
            user=sess.user,
            role=sess.role,
            ip=_client_ip(request),
            action="heal.ack",
            args={"key": body.key, "cmd_id": cmd_id, "code": code},
            result="ok" if ok else "rejected",
            lease=lease.current.lease_id if lease.current else None,
        )
        push_log("HEAL", "INFO" if ok else "WARN", f"ACK_AND_RESUME({body.key}) -> {code} ({cmd_id})")
        if not ok:
            return _err(409 if code in ("MANUAL_ESTOP_LATCHED", "HARD_CONDITION_ACTIVE") else 503, code, f"ACK thất bại: {code}")
        return {"ok": True, "cmd_id": cmd_id, "code": code, "epoch": res.get("epoch", "")}

    @app.get("/api/diag/bundle")
    async def api_diag_bundle(request: Request):
        sess = _require_session(request)
        audit.record(user=sess.user, role=sess.role, ip=_client_ip(request), action="diag.bundle", args={}, result="ok")
        if backend is None:
            with logs_lock:
                logs_snap = list(live_logs)
            return {
                "ok": True,
                "source": "live_ro_p2" if is_read_only else "live_p5",
                "version": __version__,
                "exported_at": datetime.now(TZ_VN).isoformat(timespec="seconds"),
                "health": state.health,
                "nav_stack": nav_manager.status() if nav_manager is not None else None,
                "cost": dict(state.cost),
                "logs": logs_snap,
                "recent_audit": audit.recent(100) if sess.role == "OPERATOR" else None,
                "nav_history": list(hybrid_goto.history) if hybrid_goto is not None else [],
                "ai_turns": None,
            }
        return {
            "ok": True,
            "source": "mock",
            "version": __version__,
            "exported_at": datetime.now(TZ_VN).isoformat(timespec="seconds"),
            "health": state.health,
            "logs": list(backend.logs),
            "nav_history": backend.nav_history,
            "ai_turns": backend.turns[:50],
            "cost": backend.cost_summary(),
        }

    # ---- AI Pipeline & DeepSeek Cost ----
    @app.get("/api/ai/turns")
    async def api_ai_turns(request: Request, since_id: int = 0):
        _require_session(request)
        if backend is None:
            if is_read_only or ai_poller is None:
                return _err(503, "UPSTREAM_UNAVAILABLE", "AI turns chưa khả dụng ở chế độ hiện tại")
            return await ai_poller.get_turns(since_id=since_id)
        items = [t for t in backend.turns if t["id"] > since_id]
        return {"ok": True, "turns": items}

    @app.post("/api/ai/inject")
    async def api_ai_inject(body: AiInjectBody, request: Request):
        _check_csrf(request)
        sess = _require_op(request)
        _require_control_writable()
        if backend is not None:
            turn = backend.inject_ai_text(body.text)
        else:
            if ai_poller is None:
                return _err(503, "UPSTREAM_UNAVAILABLE", "AI ADAM chưa sẵn sàng")
            res = await ai_poller.inject_text(body.text)
            turn = res.get("turn", {})
        audit.record(user=sess.user, role=sess.role, ip=_client_ip(request), action="ai.inject", args={"turn_id": turn.get("id")}, result="ok")
        await hub.broadcast_event("ai_turn", turn)
        return {"ok": True, "turn": turn}

    @app.get("/api/ai/routing")
    async def api_ai_routing_get(request: Request):
        _require_session(request)
        if backend is None:
            if is_read_only or ai_poller is None:
                return _err(503, "UPSTREAM_UNAVAILABLE", "AI routing chưa khả dụng")
            return await ai_poller.get_routing()
        return {"ok": True, "mode": backend.routing_mode, "locked": backend.is_cost_locked()}

    @app.post("/api/ai/routing")
    async def api_ai_routing_post(body: AiRoutingBody, request: Request):
        _check_csrf(request)
        sess = _require_op(request)
        _require_control_writable()
        if backend is not None:
            res = backend.set_routing_mode(body.mode)
        else:
            if ai_poller is None:
                return _err(503, "UPSTREAM_UNAVAILABLE", "AI ADAM chưa sẵn sàng")
            res = await ai_poller.set_routing(body.mode)
        audit.record(user=sess.user, role=sess.role, ip=_client_ip(request), action="ai.routing", args={"mode": body.mode}, result="ok")
        return {"ok": True, **res}

    @app.get("/api/ai/cost")
    async def api_ai_cost(request: Request):
        _require_session(request)
        if backend is None:
            if is_read_only or ai_poller is None:
                return _err(503, "UPSTREAM_UNAVAILABLE", "DeepSeek cost ledger chưa khả dụng")
            return await ai_poller.get_cost()
        return {"ok": True, **backend.cost_summary()}

    @app.post("/api/ai/cost/budget")
    async def api_ai_budget(body: AiBudgetBody, request: Request):
        _check_csrf(request)
        sess = _require_op(request)
        _require_control_writable()
        if backend is not None:
            res = backend.set_budget(body.daily_budget_usd, body.auto_fallback_local_only)
        else:
            if ai_poller is None:
                return _err(503, "UPSTREAM_UNAVAILABLE", "AI ADAM chưa sẵn sàng")
            res = await ai_poller.set_budget(body.daily_budget_usd, body.auto_fallback_local_only)
        audit.record(user=sess.user, role=sess.role, ip=_client_ip(request), action="ai.budget", args=body.model_dump(), result="ok")
        return {"ok": True, **res}

    @app.post("/api/ai/cost/reset_day")
    async def api_ai_reset_day(body: ConfirmBody, request: Request):
        _check_csrf(request)
        sess = _require_op(request)
        _require_control_writable()
        if not body.confirm:
            return _err(400, "VALIDATION", "Cần confirm=true để reset bộ đếm ngày")
        if backend is not None:
            res = backend.reset_day_cost()
        else:
            if ai_poller is None:
                return _err(503, "UPSTREAM_UNAVAILABLE", "AI ADAM chưa sẵn sàng")
            res = await ai_poller.reset_day_cost()
        audit.record(user=sess.user, role=sess.role, ip=_client_ip(request), action="ai.reset_day", args={}, result="ok")
        return {"ok": True, **res}

    @app.post("/api/ai/balance/refresh")
    async def api_ai_balance_refresh(request: Request):
        _check_csrf(request, require_json=False)
        sess = _require_session(request)
        _require_control_writable()
        if backend is not None:
            res = backend.refresh_balance()
        else:
            if ai_poller is None:
                return _err(503, "UPSTREAM_UNAVAILABLE", "AI ADAM chưa sẵn sàng")
            res = await ai_poller.refresh_balance()
        audit.record(user=sess.user, role=sess.role, ip=_client_ip(request), action="ai.balance_refresh", args={}, result="ok")
        return {"ok": True, **res}

    @app.get("/api/ai/cost/export.csv")
    async def api_ai_cost_csv(request: Request):
        _require_session(request)
        if backend is None:
            if is_read_only or ai_poller is None:
                return _err(503, "UPSTREAM_UNAVAILABLE", "DeepSeek cost CSV chưa khả dụng")
            csv_text = await ai_poller.export_cost_csv()
        else:
            csv_text = backend.export_cost_csv()
        return PlainTextResponse(
            content=csv_text,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="cdt14_deepseek_cost.csv"'},
        )

    # ---- WebSocket /ws ----
    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket):
        origin = ws.headers.get("origin")
        host = ws.headers.get("host")
        if not auth.check_origin(origin, host):
            await ws.close(code=4403)
            return
        sid = ws.cookies.get(AuthService.COOKIE_NAME)
        sess = auth.get_session(sid, touch=True)
        if sess is None:
            await ws.close(code=4401)
            return

        await ws.accept()
        hub.register(ws, sess)
        safety.reset_teleop_seq(sess.sid)
        ip = ws.client.host if ws.client else "unknown"
        await ws.send_json({
            "t": "hello",
            "server_time": datetime.now(TZ_VN).isoformat(timespec="milliseconds"),
            "user": sess.user,
            "role": sess.role,
            "estop": safety.estop,
            "estop_robot_ack": safety.estop_robot_ack,
            "mode": safety.mode,
            "limits": {"vx": [cfg.vx_min, cfg.vx_max], "wz": [cfg.wz_min, cfg.wz_max]},
            "stale_thresholds_s": cfg.stale_thresholds_s,
            "lease": lease.snapshot(sess.sid),
        })
        try:
            while True:
                try:
                    msg = await ws.receive_json()
                except (json.JSONDecodeError, ValueError):
                    continue
                if not isinstance(msg, dict):
                    continue
                # B4: verify session is still alive on every WS frame
                if auth.get_session(sess.sid, touch=True) is None:
                    safety.force_zero_tail("session_expired", user=sess.user, role=sess.role, ip=ip)
                    if lease.release(sess.sid, reason="session_expired", ip=ip):
                        await hub.broadcast_event("lease_changed", lease.snapshot())
                    await ws.close(code=4401)
                    return
                lease.touch_ws(sess.sid)
                mtype = msg.get("t")
                if mtype == "ping":
                    await ws.send_json({
                        "t": "pong",
                        "id": msg.get("id"),
                        "server_time": datetime.now(TZ_VN).isoformat(timespec="milliseconds"),
                    })
                elif mtype == "estop":
                    res = await safety.trigger_estop(sess, str(msg.get("source", "key")), ip)
                    await hub.broadcast_event("estop", {**res, "by": sess.user})
                elif mtype == "teleop_cmd":
                    if is_read_only:
                        if hub.should_send_lease_toast(sess.sid):
                            await ws.send_json({
                                "t": "event",
                                "kind": "toast",
                                "data": {"code": "READ_ONLY_P2", "message": "Pha 2 chỉ đọc — tắt CDT14_READ_ONLY để lái"},
                            })
                        continue
                    try:
                        vx = float(msg.get("vx", 0.0))
                        wz = float(msg.get("wz", 0.0))
                        seq = int(msg.get("seq", 0))
                    except (TypeError, ValueError):
                        continue
                    # B6 + B2: block teleop during Nav2 start/stop transitions & require fresh sensors
                    if backend is None and (abs(vx) > 1e-6 or abs(wz) > 1e-6):
                        block_code: str | None = None
                        block_msg = ""
                        if nav_manager is not None and nav_manager.is_transitioning():
                            block_code = "NAV_STACK_TRANSITION"
                            block_msg = "Nav2 đang bật/tắt — tạm khóa lái tay an toàn"
                        else:
                            has_cm = ros_bridge is not None and ros_bridge.has_cmd_vel_subscriber()
                            has_direct = (
                                cfg.auto_manage_nav
                                and ros_bridge is not None
                                and getattr(ros_bridge, "has_direct_cmd_vel_subscriber", lambda: False)()
                            )
                            if not has_cm and not has_direct:
                                block_code = "COLLISION_MONITOR_MISSING"
                                block_msg = (
                                    "adam_spine_bridge / collision_monitor chưa sẵn sàng"
                                    if cfg.auto_manage_nav
                                    else "collision_monitor chưa sẵn sàng trên /cmd_vel_smoothed"
                                )
                            elif state.is_stale("esp32"):
                                block_code = "ESP32_STALE"
                                block_msg = "Mất tín hiệu ESP32 — khóa lái tay an toàn"
                            elif state.is_stale("odom"):
                                block_code = "ODOM_STALE"
                                block_msg = "Mất tín hiệu /odom (> 0.5s) — khóa lái tay an toàn"
                            elif state.is_stale("scan"):
                                block_code = "SCAN_STALE"
                                block_msg = "Mất tín hiệu LiDAR /scan_filtered (> 1.0s) — khóa lái tay an toàn"
                        if block_code is not None:
                            safety.force_zero_tail(block_code.lower(), user=sess.user, role=sess.role, ip=ip)
                            if hub.should_send_lease_toast(sess.sid):
                                await ws.send_json({
                                    "t": "event",
                                    "kind": "toast",
                                    "data": {"code": block_code, "message": block_msg},
                                })
                            continue
                    ok, err_code = safety.submit_teleop(sess, vx, wz, seq, ip=ip)
                    if not ok and err_code == "LEASE_REQUIRED" and hub.should_send_lease_toast(sess.sid):
                        await ws.send_json({
                            "t": "event",
                            "kind": "toast",
                            "data": {"code": "LEASE_REQUIRED", "message": "Cần nhận quyền điều khiển trước khi lái"},
                        })
        except WebSocketDisconnect:
            pass
        finally:
            hub.unregister(ws)
            safety.on_holder_disconnect(sess.sid)

    # ---- Static Frontend (always revalidate so browser never serves stale JS/CSS) ----
    class _NoCacheStaticFiles(StaticFiles):
        async def get_response(self, path: str, scope):  # type: ignore[override]
            resp = await super().get_response(path, scope)
            resp.headers["Cache-Control"] = "no-cache"
            return resp

    if STATIC_DIR.exists():
        app.mount("/static", _NoCacheStaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/")
    async def root_index():
        idx = STATIC_DIR / "index.html"
        if idx.exists():
            return FileResponse(idx, headers={"Cache-Control": "no-cache"})
        return PlainTextResponse("CDT14 Dashboard UI not built yet", status_code=404)

    return app


app = create_app()
