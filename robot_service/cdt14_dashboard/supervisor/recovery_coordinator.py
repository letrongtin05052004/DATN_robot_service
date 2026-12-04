"""Tier-2 Acting Recovery Coordinator implementing all Design Doc §6.4 ladders."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import time
from typing import Any, Callable, Protocol
import uuid

from .announcer import Announcer
from .config import SupervisorConfig
from .goal_lease import GoalLeaseManager

AMCL_MAX_COV_VAR_M2 = 0.25  # sigma <= 0.50 m
VPR_MIN_CONF = 0.75
VPR_MIN_MARGIN = 0.15
NAV2_RESTART_BACKOFF_S: tuple[float, ...] = (10.0, 30.0, 90.0)


class RecoveryPort(Protocol):
    """Actuator interface injected into RecoveryCoordinator (real ROS2/systemd or fake in tests)."""

    def send_heal_cmd(self, cmd_obj: dict[str, Any]) -> dict[str, Any]: ...
    def cancel_nav2(self) -> bool: ...
    def cancel_final(self) -> bool: ...
    def clear_costmaps(self) -> bool: ...
    def amcl_nomotion_x3(self) -> bool: ...
    def get_amcl_max_cov_var(self) -> float | None: ...
    def vpr_reinit(self) -> tuple[bool, float, float]: ...  # (ok, conf, margin)
    def retry_final_pose(self) -> bool: ...
    def restart_nav2(self, on_tick_extend: Callable[[], None] | None = None) -> bool: ...
    def publish_initial_pose(self, pose: tuple[float, float, float]) -> bool: ...
    def restart_adam_base(self) -> bool: ...
    def ping_pi(self) -> bool: ...


@dataclass(frozen=True)
class RecoveryOutcome:
    fsm_state: str  # MONITOR | DEGRADED | NEEDS_HUMAN | PASSIVE
    action: str
    detail: str
    epoch: str = ""


class _SlidingBudget:
    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._events: dict[str, list[float]] = {}

    def record_and_check(self, key: str, limit: int, win_s: float) -> tuple[bool, int]:
        now = float(self._clock())
        arr = [t for t in self._events.get(key, []) if (now - t) <= win_s]
        arr.append(now)
        self._events[key] = arr
        return (len(arr) <= limit), len(arr)

    def count(self, key: str, win_s: float) -> int:
        now = float(self._clock())
        arr = [t for t in self._events.get(key, []) if (now - t) <= win_s]
        self._events[key] = arr
        return len(arr)


class RecoveryCoordinator:
    """Tier-2 FSM: MONITOR -> DIAGNOSE -> RECOVERING -> VERIFY -> MONITOR|DEGRADED|NEEDS_HUMAN|PASSIVE."""

    def __init__(
        self,
        config: SupervisorConfig,
        lease_mgr: GoalLeaseManager,
        announcer: Announcer,
        port: RecoveryPort,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep_fn: Callable[[float], None] = time.sleep,
        on_log: Callable[[str, str, str], None] | None = None,
        passive_hold_s: float = 60.0,
        metrics_path: str | Path | None = None,
    ) -> None:
        self.config = config
        self.lease_mgr = lease_mgr
        self.announcer = announcer
        self.port = port
        self._clock = clock
        self._sleep = sleep_fn
        self._on_log = on_log
        self._passive_hold_s = float(passive_hold_s)
        self._metrics_path: Path | None = Path(metrics_path) if metrics_path else None

        self.fsm_state: str = "MONITOR"
        self._passive_until: float = -1e9
        self._budgets = _SlidingBudget(clock)
        self._last_good_pose: tuple[float, float, float] | None = None
        self._link_hold_suppress_until: float = -1e9
        self._last_nav2_restart_mono: float = -1e9
        self._tcp_dead_since: float | None = None
        self._mqtt_dead_since: float | None = None
        self._link_ok_since: float | None = None
        self._link_lost_detected_ts: float | None = None
        self._link_restore_epoch: str | None = None
        self._link_restore_retries: int = 0
        self._link_restore_next_try: float = -1e9
        self._incident_detected_ts: dict[str, float] = {}
        self._written_metric_keys: set[tuple[str, str]] = set()
        self.last_outcome: RecoveryOutcome | None = None

    def _record_incident_metric(
        self,
        *,
        epoch: str,
        key: str,
        fault_class: str,
        detected_ts: float,
        outcome: str,
        manual_required: bool = False,
        breaker_opened: bool = False,
    ) -> None:
        """Append exactly one `incident_closed` JSONL record per (epoch, key) for thesis metrics."""
        if self._metrics_path is None:
            return
        ep_key = str(epoch or "").strip()
        if not ep_key:
            return
        dedup_key = (ep_key, str(key))
        if dedup_key in self._written_metric_keys:
            return
        self._written_metric_keys.add(dedup_key)
        self._incident_detected_ts.pop(ep_key, None)
        closed_ts = float(self._clock())
        rec = {
            "event": "incident_closed",
            "epoch": ep_key,
            "key": str(key),
            "fault_class": str(fault_class).upper(),
            "detected_ts": round(float(detected_ts), 3),
            "closed_ts": round(closed_ts, 3),
            "mttr_s": round(max(0.0, closed_ts - float(detected_ts)), 3),
            "outcome": str(outcome).upper(),
            "manual_required": bool(manual_required),
            "breaker_opened": bool(breaker_opened),
        }
        try:
            self._metrics_path.parent.mkdir(parents=True, exist_ok=True)
            with self._metrics_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, separators=(",", ":")) + "\n")
        except Exception as exc:
            self._log("WARN", f"metrics write failed: {exc}")

    def _log(self, lv: str, msg: str) -> None:
        if self._on_log is not None:
            self._on_log("SUPERVISOR", lv, msg)

    def _cmd_id(self, prefix: str) -> str:
        return f"{prefix}-{uuid.uuid4().hex[:8]}"

    def record_good_pose(self, x: float, y: float, yaw: float) -> None:
        self._last_good_pose = (float(x), float(y), float(yaw))

    def notify_human_action(self, action: str) -> None:
        self._passive_until = float(self._clock()) + self._passive_hold_s
        self.fsm_state = "PASSIVE"
        self._log("INFO", f"Human action '{action}' -> PASSIVE for {self._passive_hold_s:.0f}s")

    def is_passive(self) -> bool:
        return float(self._clock()) < self._passive_until

    def _begin_recover(self, epoch_arg: str, reason: str) -> tuple[bool, str, str]:
        ack = self.port.send_heal_cmd(
            {"cmd": "RECOVER_BEGIN", "cmd_id": self._cmd_id("rb"), "epoch": epoch_arg, "reason": reason}
        )
        return bool(ack.get("ok")), str(ack.get("code", "ERR")), str(ack.get("epoch", ""))

    def _extend_recover(self, epoch: str) -> bool:
        ack = self.port.send_heal_cmd(
            {"cmd": "RECOVER_EXTEND", "cmd_id": self._cmd_id("rx"), "epoch": epoch}
        )
        return bool(ack.get("ok"))

    def _end_recover(self, epoch: str, outcome: str) -> bool:
        ack = self.port.send_heal_cmd(
            {"cmd": "RECOVER_END", "cmd_id": self._cmd_id("re"), "epoch": epoch, "outcome": outcome}
        )
        return bool(ack.get("ok"))

    def _escalate_human(
        self,
        key: str,
        fault_class: str,
        detail: str,
        *,
        moving: bool = False,
        audio_speaking: bool = False,
        epoch: str = "",
        detected_ts: float | None = None,
        breaker_opened: bool = False,
    ) -> RecoveryOutcome:
        self.fsm_state = "NEEDS_HUMAN"
        self.announcer.notify(key, fault_class, moving=moving, audio_speaking=audio_speaking)
        ep_clean = str(epoch or "").strip()
        det = (
            float(detected_ts)
            if detected_ts is not None
            else self._incident_detected_ts.get(ep_clean, float(self._clock()))
        )
        self._record_incident_metric(
            epoch=ep_clean,
            key=key,
            fault_class=fault_class,
            detected_ts=det,
            outcome="HARD_STOP" if str(fault_class).upper() == "HARD" else "NEEDS_HUMAN",
            manual_required=True,
            breaker_opened=breaker_opened,
        )
        out = RecoveryOutcome("NEEDS_HUMAN", f"escalate:{key}", detail, epoch=ep_clean)
        self.last_outcome = out
        self._log("WARN", f"NEEDS_HUMAN {key}: {detail}")
        return out

    def step(
        self,
        *,
        mode: str,
        heal: dict[str, Any],
        nav: dict[str, Any],
        moving: bool = False,
        final_active: bool = False,
        audio_speaking: bool = False,
        amcl_max_cov_var: float | None = None,
        tcp_pi_ok: bool = True,
        pi_health_fresh: bool = True,
        mqtt_connected: bool = True,
        reroute_exhausted: bool = True,
        final_failed: bool = False,
        final_pos_err_m: float = 0.0,
    ) -> RecoveryOutcome:
        """Execute one Tier-2 diagnosis & recovery tick."""
        now = float(self._clock())

        # 0. Tick Single Goal Lease timers (dead owner cancel works even in MONITOR)
        lease_actions = self.lease_mgr.tick()
        if "cancel_nav_dead_owner" in lease_actions or "cancel_nav_ttl_expired" in lease_actions:
            if self.config.act:
                self.port.cancel_nav2()
                self.port.cancel_final()
            self._log("WARN", f"Lease timer action: {lease_actions}")

        # 1. Human precedence / MANUAL mode -> PASSIVE
        if mode != "AUTO" or self.is_passive():
            self.fsm_state = "PASSIVE"
            out = RecoveryOutcome("PASSIVE", "passive", f"mode={mode}")
            self.last_outcome = out
            return out

        # 2. Cross-host standalone_release mutual exclusion guard
        pi_flags = heal.get("flags") if isinstance(heal.get("flags"), dict) else {}
        if self.config.act and bool(pi_flags.get("standalone_release", False)):
            out = RecoveryOutcome("DEGRADED", "conflict_standalone_release", "Pi standalone_release=true")
            self.fsm_state = "DEGRADED"
            self.last_outcome = out
            self._log("ERR", "CONFLICT: Pi standalone_release=true while ADAM_SUPERVISOR_ACT=true")
            return out

        # 3. Shadow-only mode guard
        if not self.config.act:
            out = RecoveryOutcome("MONITOR", "shadow_no_act", "ADAM_SUPERVISOR_ACT=false")
            self.last_outcome = out
            return out

        # 4. Pi 5 TCP link loss diagnosis (software bridge vs hardware Pi power loss)
        if not tcp_pi_ok:
            if self._link_lost_detected_ts is None:
                self._link_lost_detected_ts = now
            if self._tcp_dead_since is None:
                self._tcp_dead_since = now
            if not pi_health_fresh and not self.port.ping_pi():
                return self._escalate_human(
                    "HARDWARE_SUSPECT", "HARD", "Pi 5 unreachable (TCP + pi_health + ping failed)",
                    moving=moving, audio_speaking=audio_speaking,
                )
            if pi_health_fresh and (now - self._tcp_dead_since) >= 30.0:
                ok_b, _ = self._budgets.record_and_check("link:spine", 1, 1800.0)
                if ok_b:
                    self.port.restart_adam_base()
                    self._tcp_dead_since = now
                    out = RecoveryOutcome("MONITOR", "restarted_adam_base", "TCP dead >=30s while pi_health alive")
                    self.last_outcome = out
                    return out
                return self._escalate_human(
                    "link:spine", "NEEDS_HUMAN", "adam-base restart exhausted",
                    moving=moving, audio_speaking=audio_speaking,
                )
            return RecoveryOutcome("DEGRADED", "wait_spine_reconnect", f"dead_s={now - self._tcp_dead_since:.1f}")
        self._tcp_dead_since = None

        # 5. MQTT link degradation (> 60s -> DEGRADED, never restarts Pi broker)
        if not mqtt_connected:
            if self._mqtt_dead_since is None:
                self._mqtt_dead_since = now
            if (now - self._mqtt_dead_since) >= 60.0:
                self.fsm_state = "DEGRADED"
                out = RecoveryOutcome("DEGRADED", "mqtt_degraded", "MQTT disconnected >= 60s")
                self.last_outcome = out
                return out
        else:
            self._mqtt_dead_since = None

        heal_state = str(heal.get("heal_state", "NORMAL"))

        # 6. Link-restore priority (HOLD_NO_SUPERVISOR) + suppress Nav2 abort during hold window
        link_info = heal.get("link") if isinstance(heal.get("link"), dict) else {}
        link_laptop_ok = str(link_info.get("laptop", "LOST")).upper() == "OK"
        if link_laptop_ok and tcp_pi_ok:
            if self._link_ok_since is None:
                self._link_ok_since = now
        else:
            self._link_ok_since = None
            if self._link_lost_detected_ts is None:
                self._link_lost_detected_ts = now
            if self._link_lost_detected_ts is None:
                self._link_lost_detected_ts = now

        if heal_state == "HOLD_NO_SUPERVISOR":
            self._link_hold_suppress_until = now + 5.0
            if self._link_lost_detected_ts is None:
                lost_s_hint = float(link_info.get("lost_s", 0.0) or 0.0)
                self._link_lost_detected_ts = now - max(0.0, lost_s_hint)
            # Wait until link has been continuously healthy >= 2.0s before sending RECOVER_BEGIN
            if self._link_ok_since is None or (now - self._link_ok_since) < 2.0:
                self.fsm_state = "RECOVERING"
                out = RecoveryOutcome("RECOVERING", "wait_link_stable_2s", "Waiting >=2s continuous healthy link")
                self.last_outcome = out
                return out

            if self._link_restore_epoch is None:
                ok_rb, code_rb, ep = self._begin_recover("new", "link_restore")
                if not ok_rb:
                    return RecoveryOutcome("DEGRADED", "link_restore_rejected", code_rb)
                self._link_restore_epoch = ep
                self._link_restore_retries = 0
                self._link_restore_next_try = now
                self._incident_detected_ts.setdefault(ep, self._link_lost_detected_ts)
                self.port.clear_costmaps()

            ep = self._link_restore_epoch
            if now < self._link_restore_next_try:
                return RecoveryOutcome("RECOVERING", "link_restore_retry_wait", f"epoch={ep}")

            if self._end_recover(ep, "ok"):
                det_ts = self._incident_detected_ts.get(ep, self._link_lost_detected_ts or now)
                self._link_restore_epoch = None
                self._link_restore_retries = 0
                self._link_lost_detected_ts = None
                self.lease_mgr.mark_ready_for_resume(ep)
                self.fsm_state = "MONITOR"
                self._record_incident_metric(
                    epoch=ep,
                    key="link:supervisor",
                    fault_class="SOFT",
                    detected_ts=det_ts,
                    outcome="RECOVERED",
                )
                out = RecoveryOutcome("MONITOR", "link_restored", "HOLD_NO_SUPERVISOR released", epoch=ep)
                self.last_outcome = out
                return out

            self._link_restore_retries += 1
            if self._link_restore_retries >= 5:
                det_ts = self._incident_detected_ts.get(ep, self._link_lost_detected_ts or now)
                self._link_restore_epoch = None
                self._link_restore_retries = 0
                self._link_lost_detected_ts = None
                return self._escalate_human(
                    "link:supervisor", "SOFT", "RECOVER_END rejected 5 times during link_restore",
                    moving=moving, audio_speaking=audio_speaking, epoch=ep, detected_ts=det_ts,
                )
            self._link_restore_next_try = now + 1.0
            self.fsm_state = "RECOVERING"
            out = RecoveryOutcome("RECOVERING", "link_restore_end_pending", f"retry={self._link_restore_retries}", epoch=ep)
            self.last_outcome = out
            return out
        else:
            self._link_restore_epoch = None
            self._link_restore_retries = 0
            if link_laptop_ok and tcp_pi_ok:
                self._link_lost_detected_ts = None

        # 7. HARD_STOP / NEEDS_HUMAN / OPEN breakers from Pi
        breakers = heal.get("breakers") if isinstance(heal.get("breakers"), dict) else {}
        open_keys = [k for k, v in breakers.items() if isinstance(v, dict) and v.get("st") == "OPEN"]
        if open_keys or heal_state in ("HARD_STOP", "NEEDS_HUMAN"):
            primary_key = open_keys[0] if open_keys else "global"
            pi_ep = str(heal.get("recovery_epoch", "") or "").strip()
            return self._escalate_human(
                primary_key, "HARD", f"Pi breaker OPEN: {open_keys}",
                moving=moving, audio_speaking=audio_speaking, epoch=pi_ep, breaker_opened=bool(open_keys),
            )

        # 8. ESP SOFT / AMBIGUOUS (Pi in HOLD with fault != 0)
        esp = heal.get("esp") if isinstance(heal.get("esp"), dict) else {}
        esp_fault = int(esp.get("fault", 0) or 0)
        esp_class = str(esp.get("class") or "SOFT").strip().upper()
        if heal_state == "HOLD" and esp_fault != 0:
            ep = str(heal.get("recovery_epoch", "")) or "new"
            fault_age_s = float(esp.get("fault_age_s", 0.0) or 0.0)
            det_ts = self._incident_detected_ts.setdefault(ep, now - max(0.0, fault_age_s))
            self.fsm_state = "RECOVERING"
            ok_rb, code_rb, ep_ack = self._begin_recover(ep, f"esp_fault_{esp_fault}")
            if not ok_rb:
                return RecoveryOutcome("DEGRADED", "esp_recover_begin_failed", code_rb)
            ep_use = ep_ack or ep
            det_ts = self._incident_detected_ts.setdefault(ep_use, det_ts)
            self.lease_mgr.pause_recovery(ep_use)
            self.port.cancel_final()
            if not self.port.clear_costmaps():
                self._end_recover(ep_use, "fail")
                return self._escalate_human(
                    f"esp:FAULT_{esp_fault}", esp_class, "clear_costmaps failed during ESP recovery",
                    moving=moving, audio_speaking=audio_speaking, epoch=ep_use, detected_ts=det_ts,
                )
            self.port.amcl_nomotion_x3()
            ack_clr = self.port.send_heal_cmd(
                {"cmd": "AUTO_CLEAR", "cmd_id": self._cmd_id("ac"), "epoch": ep_use, "fault": esp_fault}
            )
            if bool(ack_clr.get("ok")):
                self._end_recover(ep_use, "ok")
                self.lease_mgr.mark_ready_for_resume(ep_use)
                self.fsm_state = "MONITOR"
                self._record_incident_metric(
                    epoch=ep_use,
                    key=f"esp:FAULT_{esp_fault}",
                    fault_class=esp_class,
                    detected_ts=det_ts,
                    outcome="RECOVERED",
                )
                out = RecoveryOutcome("MONITOR", "esp_recovered", str(ack_clr.get("code", "OK")), epoch=ep_use)
                self.last_outcome = out
                return out
            self._end_recover(ep_use, "fail")
            return self._escalate_human(
                f"esp:FAULT_{esp_fault}", esp_class, f"AUTO_CLEAR rejected: {ack_clr.get('code')}",
                moving=moving, audio_speaking=audio_speaking, epoch=ep_use, detected_ts=det_ts,
                breaker_opened=str(ack_clr.get("code", "")) == "BREAKER_OPEN_NEED_ACK",
            )

        # 9. Nav2 lifecycle dead / stack_state == failed (gated by restart_nav2, standstill & not FINAL!)
        stack_state = str(nav.get("stack_state", "active"))
        if stack_state == "failed":
            if not self.config.restart_nav2:
                return RecoveryOutcome("DEGRADED", "nav2_failed_restart_disabled", "ADAM_SUPERVISOR_RESTART_NAV2=false")
            if moving or final_active:
                return RecoveryOutcome("DEGRADED", "nav2_restart_deferred_moving", "Refusing restart while moving/FINAL")
            ok_b, count = self._budgets.record_and_check("svc:nav2", 3, 1800.0)
            if not ok_b:
                return self._escalate_human(
                    "svc:nav2", "NEEDS_HUMAN", "adam-nav2 restart budget (3/30min) exceeded",
                    moving=moving, audio_speaking=audio_speaking,
                )
            backoff = NAV2_RESTART_BACKOFF_S[min(max(0, count - 1), len(NAV2_RESTART_BACKOFF_S) - 1)]
            if (now - self._last_nav2_restart_mono) < backoff and count > 1:
                return RecoveryOutcome("DEGRADED", "nav2_restart_backoff", f"backoff={backoff}s")
            ok_rb, code_rb, ep = self._begin_recover("new", "restart_nav2")
            if not ok_rb:
                return RecoveryOutcome("DEGRADED", "nav2_recover_begin_failed", code_rb)
            self.lease_mgr.pause_recovery(ep)
            self._last_nav2_restart_mono = now
            restarted = self.port.restart_nav2(on_tick_extend=lambda: self._extend_recover(ep))
            if not restarted:
                self._end_recover(ep, "fail")
                return self._escalate_human(
                    "svc:nav2", "NEEDS_HUMAN", "systemctl restart adam-nav2 failed",
                    moving=False, audio_speaking=audio_speaking,
                )
            if self._last_good_pose is not None:
                self.port.publish_initial_pose(self._last_good_pose)
            self.port.amcl_nomotion_x3()
            self._end_recover(ep, "ok")
            self.lease_mgr.mark_ready_for_resume(ep)
            self.fsm_state = "MONITOR"
            out = RecoveryOutcome("MONITOR", "nav2_restarted", "Nav2 restarted + pose restored", epoch=ep)
            self.last_outcome = out
            return out

        # 10. AMCL poor localization (max_cov_var > 0.25 m^2) — NEVER calls global_localize!
        if amcl_max_cov_var is not None and amcl_max_cov_var > AMCL_MAX_COV_VAR_M2:
            ok_b, _ = self._budgets.record_and_check("nav:loc", 2, 600.0)
            if not ok_b:
                return self._escalate_human(
                    "LOCALIZATION_LOST", "NEEDS_HUMAN", "AMCL localization budget exceeded",
                    moving=moving, audio_speaking=audio_speaking,
                )
            ok_rb, _, ep = self._begin_recover("new", "amcl_poor")
            if ok_rb:
                self.lease_mgr.pause_recovery(ep)
            self.port.amcl_nomotion_x3()
            post_cov = self.port.get_amcl_max_cov_var()
            if post_cov is not None and post_cov <= AMCL_MAX_COV_VAR_M2:
                if ok_rb:
                    self._end_recover(ep, "ok")
                    self.lease_mgr.mark_ready_for_resume(ep)
                return RecoveryOutcome("MONITOR", "amcl_recovered_nomotion", f"cov={post_cov:.3f}", epoch=ep)
            if self.config.vpr_reinit:
                v_ok, conf, margin = self.port.vpr_reinit()
                if v_ok and conf >= VPR_MIN_CONF and margin >= VPR_MIN_MARGIN:
                    if ok_rb:
                        self._end_recover(ep, "ok")
                        self.lease_mgr.mark_ready_for_resume(ep)
                    return RecoveryOutcome("MONITOR", "amcl_recovered_vpr", f"conf={conf:.2f} margin={margin:.2f}", epoch=ep)
            if ok_rb:
                self._end_recover(ep, "fail")
            return self._escalate_human(
                "LOCALIZATION_LOST", "NEEDS_HUMAN", "AMCL did not converge; manual anchor placement required",
                moving=moving, audio_speaking=audio_speaking,
            )

        # 11. FinalPoseController timeout/fail
        if final_failed:
            self.port.cancel_final()
            if final_pos_err_m <= 0.35:
                if self.port.retry_final_pose():
                    return RecoveryOutcome("MONITOR", "final_retried_ok", "FinalPoseController retry succeeded")
            return RecoveryOutcome("MONITOR", "final_accepted_yaw_warn", "Arrived with yaw warning (non-blocking)")

        # 12. Nav2 ABORTED (only after bridge reroute exhausted & outside link-hold suppression window)
        if str(nav.get("state", "IDLE")) == "ABORTED" and reroute_exhausted:
            if now < self._link_hold_suppress_until:
                return RecoveryOutcome("MONITOR", "nav_abort_suppressed_link_hold", "Ignored abort during link-hold window")
            ok_b, _ = self._budgets.record_and_check("nav:aborted", 3, 600.0)
            if not ok_b:
                return self._escalate_human(
                    "nav:aborted", "NEEDS_HUMAN", "Nav2 ABORTED budget (3/10min) exceeded — corridor blocked",
                    moving=moving, audio_speaking=audio_speaking,
                )
            ok_rb, code_rb, ep = self._begin_recover("new", "nav_aborted")
            if not ok_rb:
                return RecoveryOutcome("DEGRADED", "nav_abort_recover_begin_failed", code_rb)
            det_ts = self._incident_detected_ts.setdefault(ep, now)
            self.lease_mgr.pause_recovery(ep)
            if not self.port.clear_costmaps():
                self._end_recover(ep, "fail")
                return self._escalate_human(
                    "nav:aborted", "SOFT", "clear_costmaps failed during Nav2 ABORTED recovery",
                    moving=moving, audio_speaking=audio_speaking, epoch=ep, detected_ts=det_ts,
                )
            self._sleep(2.0)
            self._end_recover(ep, "ok")
            self.lease_mgr.mark_ready_for_resume(ep)
            self.fsm_state = "MONITOR"
            self._record_incident_metric(
                epoch=ep,
                key="nav:aborted",
                fault_class="SOFT",
                detected_ts=det_ts,
                outcome="RECOVERED",
            )
            out = RecoveryOutcome("MONITOR", "nav_aborted_recovered", "Cleared costmaps + READY", epoch=ep)
            self.last_outcome = out
            return out

        self.fsm_state = "MONITOR"
        return RecoveryOutcome("MONITOR", "monitor_ok", "healthy")
