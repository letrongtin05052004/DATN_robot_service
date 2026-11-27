"""Safety layer: 20 Hz TeleopWatchdog (300 ms deadman) & global EStopCoordinator."""

from __future__ import annotations

import asyncio
import math
import threading
import time
from typing import Awaitable, Callable, Literal

from .audit import AuditLogger
from .auth import Session
from .config import AppConfig
from .lease import ControlLeaseManager

Mode = Literal["MANUAL", "AUTO"]


class SafetyError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class SafetyController:
    """Enforces MANUAL/AUTO mode isolation, deadman watchdog, and global E-STOP."""

    def __init__(
        self,
        config: AppConfig,
        lease: ControlLeaseManager,
        audit: AuditLogger,
        publish_twist: Callable[[float, float], None],
        robot_estop: Callable[[], Awaitable[bool]],
        robot_reset_estop: Callable[[], Awaitable[tuple[bool, str]]],
        cancel_nav: Callable[[str], Awaitable[None]],
        cancel_final: Callable[[], Awaitable[None]],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config
        self.lease = lease
        self.audit = audit
        self._publish_twist = publish_twist
        self._robot_estop = robot_estop
        self._robot_reset_estop = robot_reset_estop
        self._cancel_nav = cancel_nav
        self._cancel_final = cancel_final
        self._clock = clock

        self._lock = threading.Lock()
        self.mode: Mode = "MANUAL"
        self.estop: bool = False
        self.estop_robot_ack: bool = False

        # Teleop watchdog state
        self._active: bool = False
        self._vx: float = 0.0
        self._wz: float = 0.0
        self._last_rx: float = -1e9
        self._last_seq: int = -1
        self._holder_sid: str | None = None
        self._zero_tail_remaining: int = 0

    def _clamp(self, vx: float, wz: float) -> tuple[float, float]:
        if not (math.isfinite(vx) and math.isfinite(wz)):
            return 0.0, 0.0
        cvx = max(self.config.vx_min, min(self.config.vx_max, float(vx)))
        cwz = max(self.config.wz_min, min(self.config.wz_max, float(wz)))
        return cvx, cwz

    def force_zero_tail(self, reason: str, user: str = "system", role: str = "SYSTEM", ip: str = "") -> None:
        """Immediately halt teleop and queue zero-velocity tail packets."""
        should_audit = False
        lease_id = self.lease.current.lease_id if self.lease.current else None
        with self._lock:
            if self._active or abs(self._vx) > 1e-6 or abs(self._wz) > 1e-6:
                should_audit = True
            self._active = False
            self._vx = 0.0
            self._wz = 0.0
            self._zero_tail_remaining = self.config.watchdog_zero_tail_packets
        if should_audit:
            self.audit.record(
                user=user,
                role=role,
                ip=ip,
                action="watchdog.trip",
                args={"reason": reason},
                result="stopped",
                lease=lease_id,
            )

    def reset_teleop_seq(self, session_id: str) -> None:
        """Reset monotonic teleop seq counter when a holder opens a fresh WebSocket (e.g. after F5)."""
        with self._lock:
            if self._holder_sid == session_id:
                self._last_seq = -1

    def on_holder_disconnect(self, session_id: str) -> None:
        with self._lock:
            is_active_holder = self._holder_sid == session_id and self._active
            if self._holder_sid == session_id:
                self._last_seq = -1
        if is_active_holder or self.lease.is_holder(session_id):
            self.force_zero_tail(reason="ws_disconnect")

    def on_before_takeover(self, previous_sid: str) -> None:
        self.force_zero_tail(reason="lease_takeover")
        self._publish_twist(0.0, 0.0)

    def submit_teleop(
        self,
        session: Session,
        vx: float,
        wz: float,
        seq: int,
        ip: str = "",
    ) -> tuple[bool, str | None]:
        """Accept a client 10 Hz teleop_cmd frame. Returns (accepted, error_code)."""
        if self.estop:
            return False, "ESTOP_ACTIVE"
        if self.mode != "MANUAL":
            return False, "MODE_MISMATCH"
        if not self.lease.is_holder(session.sid):
            return False, "LEASE_REQUIRED"

        cvx, cwz = self._clamp(vx, wz)
        now = self._clock()
        started = False
        stopped = False
        with self._lock:
            if self._holder_sid != session.sid:
                self._holder_sid = session.sid
                self._last_seq = -1
            if seq <= self._last_seq:
                return False, "STALE_SEQ"
            self._last_seq = seq
            self._last_rx = now
            self._vx = cvx
            self._wz = cwz
            if abs(cvx) > 1e-6 or abs(cwz) > 1e-6:
                if not self._active:
                    started = True
                self._active = True
                self._zero_tail_remaining = 0
            else:
                if self._active:
                    stopped = True
                    self._active = False
                    self._zero_tail_remaining = self.config.watchdog_zero_tail_packets

        lease_id = self.lease.current.lease_id if self.lease.current else None
        if started:
            self.audit.record(
                user=session.user,
                role=session.role,
                ip=ip,
                action="teleop.start",
                args={"vx": round(cvx, 3), "wz": round(cwz, 3)},
                result="ok",
                lease=lease_id,
            )
        elif stopped:
            self.audit.record(
                user=session.user,
                role=session.role,
                ip=ip,
                action="teleop.stop",
                args={"reason": "release"},
                result="ok",
                lease=lease_id,
            )
        return True, None

    def step_watchdog(self) -> tuple[bool, float, float]:
        """Execute one 20 Hz watchdog tick. Returns (published, vx, wz)."""
        now = self._clock()
        tripped_reason: str | None = None
        pub = False
        out_vx = 0.0
        out_wz = 0.0

        with self._lock:
            if self._active:
                if self.estop:
                    tripped_reason = "estop"
                elif self.mode != "MANUAL":
                    tripped_reason = "mode_change"
                elif not self.lease.is_holder(self._holder_sid):
                    tripped_reason = "lease_lost"
                elif (now - self._last_rx) > self.config.deadman_timeout_s:
                    tripped_reason = "deadman_timeout"

                if tripped_reason is not None:
                    self._active = False
                    self._vx = 0.0
                    self._wz = 0.0
                    self._zero_tail_remaining = self.config.watchdog_zero_tail_packets
                else:
                    pub = True
                    out_vx = self._vx
                    out_wz = self._wz

            if not pub and self._zero_tail_remaining > 0:
                self._zero_tail_remaining -= 1
                pub = True
                out_vx = 0.0
                out_wz = 0.0

        if tripped_reason is not None:
            lease_id = self.lease.current.lease_id if self.lease.current else None
            self.audit.record(
                user=self.lease.current.holder if self.lease.current else "system",
                role="OPERATOR" if self.lease.current else "SYSTEM",
                ip="",
                action="watchdog.trip",
                args={"reason": tripped_reason},
                result="stopped",
                lease=lease_id,
            )

        if pub:
            self._publish_twist(out_vx, out_wz)
        return pub, out_vx, out_wz

    async def set_mode(self, mode: Mode, session: Session, ip: str) -> Mode:
        if session.role != "OPERATOR":
            raise SafetyError(403, "FORBIDDEN_ROLE", "Chỉ OPERATOR mới được đổi chế độ")
        if not self.lease.is_holder(session.sid):
            raise SafetyError(403, "LEASE_REQUIRED", "Cần giữ quyền điều khiển trước khi đổi chế độ")
        if mode not in ("MANUAL", "AUTO"):
            raise SafetyError(400, "VALIDATION", "Chế độ chỉ chấp nhận MANUAL hoặc AUTO")

        prev = self.mode
        if mode == prev:
            return mode

        if mode == "AUTO":
            self.force_zero_tail("mode_to_auto", user=session.user, role=session.role, ip=ip)
        else:
            await self._cancel_nav("mode_to_manual")
            await self._cancel_final()

        self.mode = mode
        self.audit.record(
            user=session.user,
            role=session.role,
            ip=ip,
            action="control.mode",
            args={"from": prev, "to": mode},
            result="ok",
            lease=self.lease.current.lease_id if self.lease.current else None,
        )
        return mode

    async def _call_robot_estop_with_retry(self) -> bool:
        for _ in range(2):
            try:
                ok = await asyncio.wait_for(self._robot_estop(), timeout=0.5)
                if ok:
                    return True
            except Exception:
                pass
        return False

    async def trigger_estop(self, session: Session, source: str, ip: str) -> dict:
        """Global software E-STOP — allowed for ANY authenticated role (including VIEWER)."""
        self.estop = True
        self.force_zero_tail("estop", user=session.user, role=session.role, ip=ip)
        self._publish_twist(0.0, 0.0)

        robot_ack, _, _ = await asyncio.gather(
            self._call_robot_estop_with_retry(),
            self._cancel_nav("estop"),
            self._cancel_final(),
        )
        self.estop_robot_ack = bool(robot_ack)
        self.audit.record(
            user=session.user,
            role=session.role,
            ip=ip,
            action="control.estop",
            args={"source": source, "robot_ack": self.estop_robot_ack},
            result="ok" if self.estop_robot_ack else "robot_unacked",
            lease=self.lease.current.lease_id if self.lease.current else None,
        )
        return {"estop": True, "robot_ack": self.estop_robot_ack}

    async def reset_estop(self, session: Session, hold_ms: int, ip: str) -> dict:
        """Reset E-STOP — OPERATOR only, requires hold_ms >= 1000, no auto-resume."""
        if session.role != "OPERATOR":
            raise SafetyError(403, "FORBIDDEN_ROLE", "Chỉ tài khoản OPERATOR mới được reset E-STOP")
        if not isinstance(hold_ms, int) or hold_ms < 1000:
            raise SafetyError(400, "VALIDATION", "Phải giữ nút Reset tối thiểu 1000 ms")

        ok, msg = await self._robot_reset_estop()
        if not ok:
            self.audit.record(
                user=session.user,
                role=session.role,
                ip=ip,
                action="control.estop_reset",
                args={"hold_ms": hold_ms, "robot_msg": msg},
                result="rejected",
                lease=self.lease.current.lease_id if self.lease.current else None,
            )
            raise SafetyError(409, "ESTOP_RESET_BLOCKED", msg or "Robot từ chối reset E-STOP")

        self.estop = False
        self.estop_robot_ack = False
        self.audit.record(
            user=session.user,
            role=session.role,
            ip=ip,
            action="control.estop_reset",
            args={"hold_ms": hold_ms},
            result="ok",
            lease=self.lease.current.lease_id if self.lease.current else None,
        )
        return {"estop": False}
