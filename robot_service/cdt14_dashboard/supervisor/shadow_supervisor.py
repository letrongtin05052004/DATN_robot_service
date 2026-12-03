"""Phase P1 Shadow Supervisor: observes robot state & logs recommendations without acting."""

from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Any, Callable

from .config import SupervisorConfig


@dataclass(frozen=True)
class ShadowDecision:
    action: str
    reason: str
    severity: str = "INFO"


class ShadowSupervisor:
    """Evaluates Pi HEAL + ROS/Nav2 telemetry and emits shadow recommendations (never actuates in P1)."""

    def __init__(
        self,
        config: SupervisorConfig,
        *,
        on_log: Callable[[str, str, str], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
        passive_hold_s: float = 60.0,
    ) -> None:
        self.config = config
        self._on_log = on_log
        self._clock = clock
        self._passive_hold_s = float(passive_hold_s)
        self._passive_until: float = -1e9
        self.decisions: list[ShadowDecision] = []

    def _log(self, lv: str, msg: str) -> None:
        if self._on_log is not None:
            self._on_log("SUPERVISOR", lv, msg)

    def notify_human_action(self, action: str) -> None:
        """Human precedence rule (m6): any manual action puts supervisor PASSIVE for >= 60s."""
        self._passive_until = float(self._clock()) + self._passive_hold_s
        self._log("INFO", f"Human action '{action}' -> PASSIVE for {self._passive_hold_s:.0f}s")

    def is_passive(self) -> bool:
        return float(self._clock()) < self._passive_until

    def evaluate(
        self,
        *,
        heal: dict[str, Any],
        nav: dict[str, Any],
        mode: str = "AUTO",
    ) -> ShadowDecision:
        if mode != "AUTO" or self.is_passive():
            dec = ShadowDecision("passive_human_active", f"mode={mode} passive={self.is_passive()}")
            self._record(dec)
            return dec

        # Cross-host mutual exclusion check (Claude P1 #1): Pi advertises flags.standalone_release
        pi_flags = heal.get("flags") if isinstance(heal.get("flags"), dict) else {}
        if self.config.act and bool(pi_flags.get("standalone_release", False)):
            dec = ShadowDecision(
                "conflict_standalone_release",
                "Pi reports standalone_release=true while ADAM_SUPERVISOR_ACT=true; refusing to act",
                severity="ERR",
            )
            self._record(dec)
            return dec

        heal_state = str(heal.get("heal_state", "UNKNOWN"))
        breakers = heal.get("breakers") if isinstance(heal.get("breakers"), dict) else {}
        open_keys = [k for k, v in breakers.items() if isinstance(v, dict) and v.get("st") == "OPEN"]
        if open_keys or heal_state in ("HARD_STOP", "NEEDS_HUMAN"):
            dec = ShadowDecision(
                "would_escalate_hard",
                f"heal_state={heal_state} open_breakers={open_keys}",
                severity="WARN",
            )
            self._record(dec)
            return dec

        esp = heal.get("esp") if isinstance(heal.get("esp"), dict) else {}
        if heal_state == "HOLD" and int(esp.get("fault", 0) or 0) != 0:
            dec = ShadowDecision(
                "would_auto_clear",
                f"esp_fault={esp.get('fault')} class={esp.get('class')} epoch={heal.get('recovery_epoch')}",
            )
            self._record(dec)
            return dec

        nav_state = str(nav.get("state", "IDLE"))
        stack_state = str(nav.get("stack_state", "stopped"))
        if stack_state == "failed":
            dec = ShadowDecision("would_restart_nav2", f"stack_state={stack_state}", severity="WARN")
            self._record(dec)
            return dec
        if nav_state == "ABORTED":
            dec = ShadowDecision("would_clear_costmap", f"nav_state={nav_state} goal={nav.get('goal')}")
            self._record(dec)
            return dec

        return ShadowDecision("monitor_ok", "healthy")

    def _record(self, dec: ShadowDecision) -> None:
        self.decisions.append(dec)
        prefix = "SHADOW" if not self.config.act else "ACT"
        self._log(dec.severity, f"{prefix}: {dec.action} ({dec.reason})")
