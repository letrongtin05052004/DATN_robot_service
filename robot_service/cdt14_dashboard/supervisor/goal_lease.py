"""Single Goal Lease Manager living inside adam-supervisor.service.

Survives both `adam-nav2.service` (which restarts `adam_nav_bridge`) and
`cdt14-dashboard.service` restarts. Enforces:
- At most 1 ACTIVE lease at a time.
- Dashboard (human) preempts AI (`PREEMPTED`); AI never preempts Dashboard.
- Split timers:
  - `heartbeat_timeout_s` (6.0 s): PAUSED during `PAUSED_RECOVERY` & `PAUSED_HUMAN`
    so restarting `adam-nav2` never expires an active lease.
  - `context_ttl_s`: 120 s for `ai_nav_bridge`, 600 s for `dashboard_hybrid`.
- `PAUSED_HUMAN` (mapped to HybridGoto `PAUSED_ESTOP`): NEVER auto-resumes after
  `RESET_ESTOP`; only explicit `human_resume()`.
- Cross-process request/response handler for `/adam/goal_lease/req` -> `/adam/goal_lease/state`.
"""

from __future__ import annotations

import time
from typing import Any, Callable
import uuid

OWNER_DASHBOARD = "dashboard_hybrid"
OWNER_AI = "ai_nav_bridge"
VALID_OWNERS = frozenset({OWNER_DASHBOARD, OWNER_AI})

DEFAULT_HEARTBEAT_TIMEOUT_S = 6.0
DEFAULT_AI_CONTEXT_TTL_S = 120.0
DEFAULT_DASH_CONTEXT_TTL_S = 600.0
VISION_FRESH_MAX_AGE_S = 10.0


class GoalLeaseManager:
    """Authoritative single-goal lease state machine in Tier-2 Supervisor."""

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        *,
        heartbeat_timeout_s: float = DEFAULT_HEARTBEAT_TIMEOUT_S,
        ai_context_ttl_s: float = DEFAULT_AI_CONTEXT_TTL_S,
        dash_context_ttl_s: float = DEFAULT_DASH_CONTEXT_TTL_S,
    ) -> None:
        self._clock = clock
        self._heartbeat_timeout_s = float(heartbeat_timeout_s)
        self._ai_context_ttl_s = float(ai_context_ttl_s)
        self._dash_context_ttl_s = float(dash_context_ttl_s)

        self._lease: dict[str, Any] | None = None
        self._last_preempted: dict[str, Any] | None = None
        self._ready_epoch: str | None = None

    def snapshot(self) -> dict[str, Any] | None:
        if self._lease is None:
            return None
        out = dict(self._lease)
        out["ready_epoch"] = self._ready_epoch
        return out

    def acquire(
        self,
        owner: str,
        goal_id: str,
        waypoint: str,
        *,
        resume_policy: str = "auto",
        max_attempts: int = 2,
        context: dict[str, Any] | None = None,
        epoch: str = "",
        pose: list[float] | None = None,
    ) -> tuple[bool, str, dict[str, Any]]:
        if owner not in VALID_OWNERS:
            return False, "INVALID_OWNER", {}
        now = float(self._clock())

        if self._lease is not None and self._lease["state"] in ("ACTIVE", "PAUSED_RECOVERY", "PAUSED_HUMAN"):
            cur_owner = self._lease["owner"]
            if cur_owner == OWNER_DASHBOARD and owner == OWNER_AI:
                return False, "DASHBOARD_HOLDS_LEASE", self.snapshot() or {}
            if cur_owner == OWNER_AI and owner == OWNER_DASHBOARD:
                # Human Dashboard preempts AI
                prev = dict(self._lease)
                prev["state"] = "PREEMPTED"
                self._last_preempted = prev
            # Same owner preempting its own previous goal is allowed

        ttl = self._ai_context_ttl_s if owner == OWNER_AI else self._dash_context_ttl_s
        self._ready_epoch = None
        self._lease = {
            "lease_id": str(uuid.uuid4()),
            "owner": owner,
            "goal_id": str(goal_id),
            "waypoint": str(waypoint),
            "pose": list(pose) if pose is not None else None,
            "epoch": str(epoch),
            "heartbeat_timeout_s": self._heartbeat_timeout_s,
            "heartbeat_paused": False,
            "context_ttl_s": ttl,
            "last_heartbeat_mono": now,
            "last_context_mono": now,
            "resume_policy": resume_policy if resume_policy in ("auto", "ask_owner", "never") else "auto",
            "attempt": 0,
            "max_attempts": max(0, int(max_attempts)),
            "context": dict(context or {}),
            "state": "ACTIVE",
        }
        return True, "GRANTED", self.snapshot() or {}

    def pop_preempted(self) -> dict[str, Any] | None:
        p = self._last_preempted
        self._last_preempted = None
        return p

    def renew(self, lease_id: str, owner: str, *, refresh_context: bool = False) -> tuple[bool, str]:
        if self._lease is None or self._lease["lease_id"] != lease_id:
            return False, "LEASE_NOT_FOUND"
        if self._lease["owner"] != owner:
            return False, "OWNER_MISMATCH"
        if self._lease["state"] in ("PREEMPTED", "EXPIRED", "DONE", "FAILED"):
            return False, f"LEASE_{self._lease['state']}"
        now = float(self._clock())
        self._lease["last_heartbeat_mono"] = now
        if refresh_context:
            self._lease["last_context_mono"] = now
        return True, "OK"

    def pause_recovery(self, epoch: str) -> dict[str, Any] | None:
        if self._lease is None:
            return None
        if self._lease["state"] == "PAUSED_HUMAN":
            # Never downgrade human E-STOP pause to recovery pause
            return self.snapshot()
        if self._lease["state"] in ("ACTIVE", "PAUSED_RECOVERY"):
            self._lease["state"] = "PAUSED_RECOVERY"
            self._lease["heartbeat_paused"] = True
            self._lease["epoch"] = str(epoch)
            self._ready_epoch = None
        return self.snapshot()

    def pause_human(self) -> dict[str, Any] | None:
        """Called on human E-STOP mid-trip (maps 1:1 with HybridGoto PAUSED_ESTOP)."""
        if self._lease is None:
            return None
        if self._lease["state"] in ("ACTIVE", "PAUSED_RECOVERY", "PAUSED_HUMAN"):
            self._lease["state"] = "PAUSED_HUMAN"
            self._lease["heartbeat_paused"] = True
            self._ready_epoch = None
        return self.snapshot()

    def mark_ready_for_resume(self, epoch: str) -> dict[str, Any] | None:
        """Signal owner that recovery succeeded. NEVER auto-resumes PAUSED_HUMAN!"""
        if self._lease is None:
            return None
        if self._lease["state"] != "PAUSED_RECOVERY":
            return self.snapshot()
        self._ready_epoch = str(epoch)
        self._lease["epoch"] = str(epoch)
        return self.snapshot()

    def human_resume(self, lease_id: str) -> tuple[bool, str]:
        """Explicit operator action to resume a PAUSED_HUMAN lease."""
        if self._lease is None or self._lease["lease_id"] != lease_id:
            return False, "LEASE_NOT_FOUND"
        if self._lease["state"] != "PAUSED_HUMAN":
            return False, f"NOT_PAUSED_HUMAN:{self._lease['state']}"
        now = float(self._clock())
        self._lease["state"] = "ACTIVE"
        self._lease["heartbeat_paused"] = False
        self._lease["last_heartbeat_mono"] = now
        self._ready_epoch = None
        return True, "OK"

    def can_owner_resume(
        self,
        lease_id: str,
        *,
        epoch: str,
        conv_active: bool = True,
        conv_last_activity_age_s: float | None = 0.0,
        vision_persons: int = 1,
        vision_age_s: float | None = 0.0,
    ) -> tuple[bool, str]:
        """Owner-side check before re-sending goal after READY(epoch)."""
        if self._lease is None or self._lease["lease_id"] != lease_id:
            return False, "LEASE_NOT_FOUND"
        if self._lease["state"] == "PAUSED_HUMAN":
            return False, "PAUSED_HUMAN_NO_AUTO_RESUME"
        if self._lease["state"] != "PAUSED_RECOVERY":
            return False, f"INVALID_STATE:{self._lease['state']}"
        if self._ready_epoch != epoch:
            return False, "EPOCH_NOT_READY"
        if self._lease["resume_policy"] != "auto":
            return False, f"POLICY_{self._lease['resume_policy'].upper()}"
        if int(self._lease["attempt"]) >= int(self._lease["max_attempts"]):
            return False, "MAX_ATTEMPTS_EXCEEDED"

        now = float(self._clock())
        if (now - float(self._lease["last_context_mono"])) > float(self._lease["context_ttl_s"]):
            return False, "CONTEXT_TTL_EXPIRED"

        if self._lease["owner"] == OWNER_AI:
            if not conv_active:
                return False, "CONVERSATION_INACTIVE"
            if conv_last_activity_age_s is not None and conv_last_activity_age_s > float(self._lease["context_ttl_s"]):
                return False, "CONVERSATION_TTL_EXPIRED"
            if int(vision_persons) <= 0:
                return False, "VISITOR_NOT_PRESENT"
            if vision_age_s is None or vision_age_s > VISION_FRESH_MAX_AGE_S:
                return False, "VISION_STALE"
        return True, "OK"

    def record_resume_attempt(self, lease_id: str) -> tuple[bool, str]:
        if self._lease is None or self._lease["lease_id"] != lease_id:
            return False, "LEASE_NOT_FOUND"
        if int(self._lease["attempt"]) >= int(self._lease["max_attempts"]):
            self._lease["state"] = "FAILED"
            return False, "MAX_ATTEMPTS_EXCEEDED"
        now = float(self._clock())
        self._lease["attempt"] = int(self._lease["attempt"]) + 1
        self._lease["state"] = "ACTIVE"
        self._lease["heartbeat_paused"] = False
        self._lease["last_heartbeat_mono"] = now
        self._ready_epoch = None
        return True, "OK"

    def complete(self, lease_id: str, final_state: str = "DONE") -> bool:
        if self._lease is None or self._lease["lease_id"] != lease_id:
            return False
        if final_state not in ("DONE", "FAILED", "CANCELED", "PREEMPTED", "EXPIRED"):
            final_state = "DONE"
        self._lease["state"] = final_state
        self._lease["heartbeat_paused"] = True
        self._ready_epoch = None
        return True

    def tick(self) -> list[str]:
        """Evaluate heartbeat & context TTL timers. Returns supervisor actions (e.g. cancel_nav_dead_owner)."""
        if self._lease is None:
            return []
        st = self._lease["state"]
        if st in ("DONE", "FAILED", "PREEMPTED", "EXPIRED", "CANCELED"):
            return []
        now = float(self._clock())
        actions: list[str] = []

        # Heartbeat check ONLY when ACTIVE and NOT paused
        if st == "ACTIVE" and not self._lease["heartbeat_paused"]:
            if (now - float(self._lease["last_heartbeat_mono"])) > float(self._lease["heartbeat_timeout_s"]):
                self._lease["state"] = "EXPIRED"
                self._lease["heartbeat_paused"] = True
                actions.append("cancel_nav_dead_owner")
                return actions

        # Context TTL check
        if (now - float(self._lease["last_context_mono"])) > float(self._lease["context_ttl_s"]):
            self._lease["state"] = "EXPIRED"
            self._lease["heartbeat_paused"] = True
            if st == "ACTIVE":
                actions.append("cancel_nav_ttl_expired")
        return actions

    def handle_request(self, req: dict[str, Any]) -> dict[str, Any]:
        """Handle a `/adam/goal_lease/req` JSON payload and return correlated response."""
        req_id = str(req.get("req_id", ""))
        action = str(req.get("action", "")).strip().lower()
        if action == "acquire":
            ok, code, snap = self.acquire(
                owner=str(req.get("owner", "")),
                goal_id=str(req.get("goal_id", "")),
                waypoint=str(req.get("waypoint", "")),
                resume_policy=str(req.get("resume_policy", "auto")),
                max_attempts=int(req.get("max_attempts", 2)),
                context=req.get("context") if isinstance(req.get("context"), dict) else None,
                epoch=str(req.get("epoch", "")),
                pose=req.get("pose") if isinstance(req.get("pose"), list) else None,
            )
            return {"req_id": req_id, "ok": ok, "code": code, "lease": snap, "preempted": self.pop_preempted()}
        if action == "renew":
            ok, code = self.renew(
                str(req.get("lease_id", "")),
                str(req.get("owner", "")),
                refresh_context=bool(req.get("refresh_context", False)),
            )
            return {"req_id": req_id, "ok": ok, "code": code, "lease": self.snapshot()}
        if action == "complete":
            ok = self.complete(str(req.get("lease_id", "")), str(req.get("final_state", "DONE")))
            return {"req_id": req_id, "ok": ok, "code": "OK" if ok else "LEASE_NOT_FOUND", "lease": self.snapshot()}
        if action == "pause_human":
            snap = self.pause_human()
            return {"req_id": req_id, "ok": snap is not None, "code": "OK", "lease": snap}
        if action == "pause_voice":
            req_owner = str(req.get("owner", "")).strip()
            if self._lease is None or (req_owner and self._lease["owner"] != req_owner):
                return {"req_id": req_id, "ok": False, "code": "NO_MATCHING_LEASE", "lease": self.snapshot()}
            snap = self.pause_human()
            if snap is not None and self._lease is not None:
                self._lease["pause_reason"] = str(req.get("reason", "voice_stop") or "voice_stop")
                snap = self.snapshot()
            return {"req_id": req_id, "ok": snap is not None, "code": "OK" if snap is not None else "NO_ACTIVE_LEASE", "lease": snap}
        if action == "human_resume":
            ok, code = self.human_resume(str(req.get("lease_id", "")))
            return {"req_id": req_id, "ok": ok, "code": code, "lease": self.snapshot()}
        if action == "record_resume_attempt":
            ok, code = self.record_resume_attempt(str(req.get("lease_id", "")))
            return {"req_id": req_id, "ok": ok, "code": code, "lease": self.snapshot()}
        return {"req_id": req_id, "ok": False, "code": "UNKNOWN_ACTION", "lease": self.snapshot()}
