"""Zero-dependency Goal Lease Gate shared by `adam_nav_bridge.py` (ROS2) and `HybridGotoCoordinator`.

Lives in `robot_service/ROS2/scripts/` (installed via colcon alongside `adam_nav_bridge.py`)
so `adam_nav_bridge` never depends on `cdt14_dashboard`.

Rollout modes (`ADAM_GOAL_LEASE_MODE`):
- `off` (default): 100% baseline dae927d behavior, no lease gating.
- `advisory`: sends lease requests & logs conflicts, never blocks goal execution.
- `enforce`: gates goals on supervisor lease; fail-closed if supervisor silent > 5.0 s.
"""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Any, Callable
import uuid


class RosLeaseRequester:
    """Thread-safe req_id correlator for `/adam/goal_lease/req` -> `/adam/goal_lease/state`."""

    def __init__(self, publish_req_fn: Callable[[str], None], *, timeout_s: float = 1.0) -> None:
        self._publish_req = publish_req_fn
        self._timeout_s = float(timeout_s)
        self._lock = threading.Lock()
        self._pending: dict[str, tuple[threading.Event, dict[str, Any]]] = {}

    def on_state_msg(self, payload: dict[str, Any]) -> None:
        req_id = str(payload.get("req_id", "")).strip()
        if not req_id:
            return
        with self._lock:
            entry = self._pending.get(req_id)
            if entry is None:
                return
            ev, box = entry
            box.update(payload)
            ev.set()

    def request(self, req: dict[str, Any]) -> dict[str, Any] | None:
        req_id = str(req.get("req_id", "")).strip() or f"gl-{uuid.uuid4().hex[:8]}"
        req["req_id"] = req_id
        ev = threading.Event()
        box: dict[str, Any] = {}
        with self._lock:
            self._pending[req_id] = (ev, box)
        try:
            self._publish_req(json.dumps(req, separators=(",", ":")))
            if ev.wait(timeout=self._timeout_s):
                return dict(box)
            return None
        finally:
            with self._lock:
                self._pending.pop(req_id, None)

VALID_LEASE_MODES = frozenset({"off", "advisory", "enforce"})
SUPERVISOR_SILENT_TIMEOUT_S = 5.0
VISION_FRESH_MAX_AGE_S = 10.0


def read_lease_mode_env(env_var: str = "ADAM_GOAL_LEASE_MODE") -> str:
    raw = os.getenv(env_var, "off").strip().lower()
    return raw if raw in VALID_LEASE_MODES else "off"


class GoalLeaseGate:
    """Lightweight client-side gate for `/adam/goal_lease/req` <-> `/adam/goal_lease/state`."""

    def __init__(
        self,
        owner: str,
        *,
        mode: str = "off",
        request_fn: Callable[[dict[str, Any]], dict[str, Any] | None] | None = None,
        clock: Callable[[], float] = time.monotonic,
        on_log: Callable[[str, str], None] | None = None,
        supervisor_timeout_s: float = SUPERVISOR_SILENT_TIMEOUT_S,
    ) -> None:
        self.owner = str(owner)
        self.mode = mode if mode in VALID_LEASE_MODES else "off"
        self._request_fn = request_fn
        self._clock = clock
        self._on_log = on_log
        self._supervisor_timeout_s = float(supervisor_timeout_s)

        self.active_lease_id: str | None = None
        self.active_goal_id: str | None = None
        self.active_waypoint: str | None = None
        self.active_pose: list[float] | None = None
        self.last_state: dict[str, Any] | None = None
        self._last_supervisor_mono: float | None = None

    def _log(self, lv: str, msg: str) -> None:
        if self._on_log is not None:
            self._on_log(lv, msg)

    def mark_supervisor_alive(self) -> None:
        self._last_supervisor_mono = float(self._clock())

    def is_supervisor_alive(self) -> bool:
        if self._last_supervisor_mono is None:
            return False
        return (float(self._clock()) - self._last_supervisor_mono) <= self._supervisor_timeout_s

    def on_lease_state(self, state_obj: dict[str, Any]) -> None:
        """Process `/adam/goal_lease/state` TRANSIENT_LOCAL update from Supervisor."""
        if not isinstance(state_obj, dict):
            return
        self._last_supervisor_mono = float(self._clock())
        self.last_state = dict(state_obj)
        if state_obj.get("owner") == self.owner and state_obj.get("lease_id"):
            self.active_lease_id = str(state_obj["lease_id"])
            self.active_goal_id = str(state_obj.get("goal_id", "") or self.active_goal_id or "")
            self.active_waypoint = str(state_obj.get("waypoint", "") or self.active_waypoint or "")
            if isinstance(state_obj.get("pose"), list):
                self.active_pose = list(state_obj["pose"])

    def acquire_for_goal(
        self,
        goal_id: str,
        waypoint: str,
        *,
        pose: list[float] | None = None,
        resume_policy: str = "auto",
        max_attempts: int = 2,
        context: dict[str, Any] | None = None,
    ) -> tuple[bool, str]:
        if self.mode == "off":
            return True, "LEASE_OFF"

        if not self.is_supervisor_alive():
            if self.mode == "enforce":
                self._log("WARN", f"GoalLease(enforce) fail-closed: supervisor silent > {self._supervisor_timeout_s}s")
                return False, "SUPERVISOR_UNAVAILABLE"
            self._log("WARN", "GoalLease(advisory): supervisor silent — allowing goal in advisory mode")
            return True, "ADVISORY_SUPERVISOR_SILENT"

        req = {
            "req_id": f"gl-{uuid.uuid4().hex[:8]}",
            "action": "acquire",
            "owner": self.owner,
            "goal_id": str(goal_id),
            "waypoint": str(waypoint),
            "pose": list(pose) if pose is not None else None,
            "resume_policy": resume_policy,
            "max_attempts": int(max_attempts),
            "context": dict(context or {}),
        }
        resp = self._request_fn(req) if self._request_fn is not None else None
        if resp is None:
            if self.mode == "enforce":
                return False, "SUPERVISOR_NO_REPLY"
            self._log("WARN", "GoalLease(advisory): no reply from supervisor — allowing goal")
            return True, "ADVISORY_NO_REPLY"

        self.mark_supervisor_alive()
        if bool(resp.get("ok")):
            lease = resp.get("lease") if isinstance(resp.get("lease"), dict) else {}
            self.active_lease_id = str(lease.get("lease_id", ""))
            self.active_goal_id = str(goal_id)
            self.active_waypoint = str(waypoint)
            self.active_pose = list(pose) if pose is not None else None
            self.last_state = lease
            return True, "GRANTED"

        code = str(resp.get("code", "DENIED"))
        if self.mode == "advisory":
            self._log("WARN", f"GoalLease(advisory) conflict ({code}) for {self.owner}/{waypoint} — allowing")
            return True, f"ADVISORY_{code}"
        self._log("WARN", f"GoalLease(enforce) denied ({code}) for {self.owner}/{waypoint}")
        return False, code

    def renew_active(self, *, refresh_context: bool = False) -> tuple[bool, str]:
        if self.mode == "off" or self._request_fn is None or not self.active_lease_id:
            return True, "LEASE_OFF"
        resp = self._request_fn(
            {
                "req_id": f"gl-{uuid.uuid4().hex[:8]}",
                "action": "renew",
                "lease_id": self.active_lease_id,
                "owner": self.owner,
                "refresh_context": bool(refresh_context),
            }
        )
        if resp is None:
            return False, "SUPERVISOR_NO_REPLY"
        self.mark_supervisor_alive()
        if isinstance(resp.get("lease"), dict):
            self.last_state = resp["lease"]
        return bool(resp.get("ok")), str(resp.get("code", "ERR"))

    def notify_human_pause(self) -> None:
        if self.mode == "off" or self._request_fn is None:
            return
        resp = self._request_fn({"req_id": f"gl-{uuid.uuid4().hex[:8]}", "action": "pause_human", "owner": self.owner})
        if isinstance(resp, dict) and isinstance(resp.get("lease"), dict):
            self.last_state = resp["lease"]

    def notify_voice_pause(self, reason: str = "voice_stop") -> tuple[bool, str]:
        """Pause active lease via voice command ('dừng lại') without latching manual_estop (Spec B6)."""
        if self.mode == "off" or self._request_fn is None:
            return True, "LEASE_OFF"
        resp = self._request_fn(
            {
                "req_id": f"gl-{uuid.uuid4().hex[:8]}",
                "action": "pause_voice",
                "owner": self.owner,
                "reason": str(reason),
            }
        )
        if resp is None:
            return False, "SUPERVISOR_NO_REPLY"
        self.mark_supervisor_alive()
        if isinstance(resp.get("lease"), dict):
            self.last_state = resp["lease"]
        return bool(resp.get("ok")), str(resp.get("code", "ERR"))

    def notify_complete(self, final_state: str = "DONE") -> None:
        if self.mode == "off" or self._request_fn is None or not self.active_lease_id:
            return
        self._request_fn(
            {
                "req_id": f"gl-{uuid.uuid4().hex[:8]}",
                "action": "complete",
                "lease_id": self.active_lease_id,
                "final_state": final_state,
            }
        )

    def check_ready_resume(
        self,
        epoch: str,
        *,
        conv_active: bool = False,
        vision_persons: int = 0,
        vision_age_s: float | None = None,
    ) -> tuple[bool, str, dict[str, Any] | None]:
        """Owner-side check on READY(epoch) before re-sending the interrupted goal.

        Defaults for AI visitor checks are strictly FAIL-CLOSED (False / 0 / None) so
        a caller that forgets to pass live conversation/vision data can NEVER auto-drive.
        """
        if self.mode == "off" or self.last_state is None:
            return False, "NO_ACTIVE_LEASE", None
        st = self.last_state
        if st.get("owner") != self.owner:
            return False, "NOT_OWNER", None
        if st.get("state") == "PAUSED_HUMAN":
            return False, "PAUSED_HUMAN_NO_AUTO_RESUME", None
        if st.get("state") != "PAUSED_RECOVERY":
            return False, f"STATE_{st.get('state')}", None
        if st.get("ready_epoch") != epoch:
            return False, "EPOCH_MISMATCH", None
        if st.get("resume_policy", "auto") != "auto":
            return False, "RESUME_POLICY_BLOCKED", None
        if int(st.get("attempt", 0)) >= int(st.get("max_attempts", 2)):
            return False, "MAX_ATTEMPTS_EXCEEDED", None
        if self.owner == "ai_nav_bridge":
            if not conv_active:
                return False, "CONVERSATION_INACTIVE", None
            if int(vision_persons) <= 0 or vision_age_s is None or vision_age_s > VISION_FRESH_MAX_AGE_S:
                return False, "VISITOR_NOT_PRESENT", None
        if self._request_fn is not None and st.get("lease_id"):
            resp = self._request_fn(
                {
                    "req_id": f"gl-{uuid.uuid4().hex[:8]}",
                    "action": "record_resume_attempt",
                    "lease_id": str(st["lease_id"]),
                }
            )
            if resp is not None and not bool(resp.get("ok")):
                return False, str(resp.get("code", "RESUME_DENIED")), None
        return True, "OK", dict(st)
