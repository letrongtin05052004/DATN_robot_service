#!/usr/bin/env python3
"""Pure-Python core logic for the ADAM ROS 2 <-> MQTT Navigation Bridge.

Contains zero ROS 2 (`rclpy`) imports so waypoint validation, idempotency,
single-flight goal gating, corridor-quantized 180-degree user-facing arrival yaw,
and degraded arrival classification can be unit-tested deterministically.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import re
import threading
import time
from typing import Any, Optional, Sequence
import yaml


PROTOCOL_VERSION = 1
DEFAULT_TTL_MS = 5000
MAX_IDEMPOTENCY_CACHE = 256
DEGRADED_ARRIVAL_RADIUS_M = 0.15
DEFAULT_LOOKBACK_M = 1.5
MIN_PATH_LENGTH_FOR_FLIP_M = 1.0

VALID_ORIENTATION_POLICIES = frozenset({"face_user_180", "waypoint_default"})
VALID_GOAL_MODES = frozenset({"guide", "homing"})


def wrap_pi(angle: float) -> float:
    """Wrap angle in radians into (-pi, pi]."""
    wrapped = (float(angle) + math.pi) % (2.0 * math.pi) - math.pi
    if wrapped <= -math.pi:
        return math.pi
    return wrapped


def yaw_to_quaternion_zw(yaw: float) -> tuple[float, float]:
    """Convert planar yaw (rad) into quaternion (z, w) components."""
    half = 0.5 * float(yaw)
    return math.sin(half), math.cos(half)


def compute_path_length(path_xy: Sequence[tuple[float, float]]) -> float:
    """Compute cumulative Euclidean arc length of a 2D polyline."""
    if len(path_xy) < 2:
        return 0.0
    total = 0.0
    for idx in range(1, len(path_xy)):
        x0, y0 = path_xy[idx - 1]
        x1, y1 = path_xy[idx]
        total += math.hypot(float(x1) - float(x0), float(y1) - float(y0))
    return total


def _sample_point_from_end(
    path_xy: Sequence[tuple[float, float]], lookback_m: float
) -> tuple[float, float]:
    """Sample a 2D point `lookback_m` arc-length before the end of `path_xy`."""
    remaining = max(0.0, float(lookback_m))
    for idx in range(len(path_xy) - 1, 0, -1):
        x1, y1 = float(path_xy[idx][0]), float(path_xy[idx][1])
        x0, y0 = float(path_xy[idx - 1][0]), float(path_xy[idx - 1][1])
        seg_len = math.hypot(x1 - x0, y1 - y0)
        if seg_len <= 1e-9:
            continue
        if remaining <= seg_len:
            ratio = remaining / seg_len
            return (x1 - ratio * (x1 - x0), y1 - ratio * (y1 - y0))
        remaining -= seg_len
    return float(path_xy[0][0]), float(path_xy[0][1])


def snap_yaw_to_corridor_axis(raw_yaw: float, corridor: str) -> Optional[float]:
    """Snap an approach vector angle to the canonical axis of the room's corridor.

    - `north` / `south` corridors run East-West -> snap to `{0.0, pi}`.
    - `west` / `east` corridors run North-South -> snap to `{+pi/2, -pi/2}`.
    Returns None if `corridor` is unknown/missing.
    """
    corr = (corridor or "").strip().lower()
    if corr in {"north", "south"}:
        return 0.0 if math.cos(raw_yaw) >= 0.0 else math.pi
    if corr in {"west", "east"}:
        return (0.5 * math.pi) if math.sin(raw_yaw) >= 0.0 else (-0.5 * math.pi)
    return None


def compute_user_facing_yaw(
    waypoint: dict[str, Any],
    destination_id: str,
    path_xy: Sequence[tuple[float, float]],
    lookback_m: float = DEFAULT_LOOKBACK_M,
    min_path_length_m: float = MIN_PATH_LENGTH_FOR_FLIP_M,
) -> float:
    """Compute arrival yaw facing the user walking behind ADAM (`+pi` from approach).

    Rules locked in architecture:
    1. `home` ALWAYS preserves its exact YAML pose yaw (`3.14159`).
    2. If path has `< 2` points, total length `< min_path_length_m`, or waypoint
       has no recognized `corridor` axis, fall back safely to `waypoint["pose"][2]`.
    3. Otherwise compute approach vector from `lookback_m` before goal to goal,
       quantize to the corridor axis, and add `pi` (`wrap_pi(snapped + pi)`).
    """
    pose = waypoint.get("pose") or [0.0, 0.0, 0.0]
    base_yaw = float(pose[2])
    if destination_id == "home":
        return base_yaw

    corridor = str(waypoint.get("corridor") or "").strip().lower()
    if corridor not in {"north", "south", "west", "east"}:
        return wrap_pi(base_yaw)

    total_len = compute_path_length(path_xy)
    if len(path_xy) < 2 or total_len < float(min_path_length_m):
        return wrap_pi(base_yaw)

    gx, gy = float(path_xy[-1][0]), float(path_xy[-1][1])
    px, py = _sample_point_from_end(path_xy, lookback_m=min(float(lookback_m), total_len))
    dx = gx - px
    dy = gy - py
    if math.hypot(dx, dy) < 1e-4:
        return wrap_pi(base_yaw)

    raw_approach = math.atan2(dy, dx)
    snapped_approach = snap_yaw_to_corridor_axis(raw_approach, corridor)
    if snapped_approach is None:
        return wrap_pi(base_yaw)

    return wrap_pi(snapped_approach + math.pi)


def classify_terminal_result(
    nav2_status: str,
    dist_to_goal_m: Optional[float],
    degraded_radius_m: float = DEGRADED_ARRIVAL_RADIUS_M,
) -> tuple[str, str, bool]:
    """Map Nav2 terminal status + final Euclidean distance to MQTT contract status.

    If Nav2 aborts/fails within `<= 0.15m` of `(gx, gy)` (e.g., user standing right
    behind ADAM blocking the final 180-degree rotation), classify as `SUCCEEDED`
    with `degraded=True` and `reason="arrived_degraded_turn_blocked"` instead of
    retrying into the user.
    """
    norm = (nav2_status or "").strip().upper()
    if norm == "SUCCEEDED":
        return "SUCCEEDED", "arrived", False
    if norm == "CANCELED":
        return "CANCELED", "goal_canceled", False
    if norm in {"ABORTED", "FAILED", "UNKNOWN"}:
        if (
            dist_to_goal_m is not None
            and math.isfinite(float(dist_to_goal_m))
            and float(dist_to_goal_m) <= float(degraded_radius_m)
        ):
            return "SUCCEEDED", "arrived_degraded_turn_blocked", True
        out_state = "ABORTED" if norm == "ABORTED" else "FAILED"
        return out_state, f"nav2_{norm.lower()}", False
    return "FAILED", f"unexpected_status_{norm.lower() or 'empty'}", False


@dataclass
class ActiveGoalRecord:
    request_id: str
    goal_id: str
    session_id: str
    destination_id: str
    waypoint_name: str
    target_x: float
    target_y: float
    base_yaw: float
    orientation_policy: str
    mode: str
    accepted_at_ms: int
    cancel_requested: bool = False
    cancel_reason: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class CommandDecision:
    action: str  # "IGNORE" | "ACCEPT" | "REJECT" | "BUSY" | "REPLAY" | "CANCEL_ACTIVE"
    status_payload: Optional[dict[str, Any]] = None
    goal: Optional[ActiveGoalRecord] = None


def load_waypoint_registry(yaml_path: str | Path) -> tuple[str, str, dict[str, dict[str, Any]]]:
    """Load `iuh_x03_waypoints.yaml` read-only and validate pose triples."""
    path = Path(yaml_path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Invalid waypoint YAML root in {path}")
    map_id = str(data.get("map_id") or "").strip()
    frame_id = str(data.get("frame_id") or "map").strip()
    raw_wps = data.get("waypoints")
    if not map_id or not isinstance(raw_wps, dict) or not raw_wps:
        raise ValueError(f"Missing map_id or waypoints in {path}")

    cleaned: dict[str, dict[str, Any]] = {}
    room_code_pat = re.compile(r"\bX\d{2}\.\d{2}[A-Z]?\b", re.IGNORECASE)
    for key, val in raw_wps.items():
        if not isinstance(val, dict):
            continue
        key_str = str(key)
        wp_name = str(val.get("name") or "")
        # Strict allowlist: only 'home' + verified Floor-3 room waypoints (exclude utility points like balcony)
        if key_str != "home" and not (room_code_pat.search(key_str) or room_code_pat.search(wp_name)):
            continue
        pose = val.get("pose")
        if (
            not isinstance(pose, (list, tuple))
            or len(pose) != 3
            or not all(
                isinstance(v, (int, float))
                and not isinstance(v, bool)
                and math.isfinite(float(v))
                for v in pose
            )
        ):
            raise ValueError(f"Invalid pose for waypoint '{key}' in {path}")
        entry = dict(val)
        entry["pose"] = [float(pose[0]), float(pose[1]), float(pose[2])]
        cleaned[key_str] = entry

    if "home" not in cleaned:
        raise ValueError(f"Mandatory 'home' waypoint missing in {path}")
    return map_id, frame_id, cleaned


@dataclass
class FaceTurnDecision:
    action: str  # ACCEPT | REJECT | CANCEL | IGNORE
    req_id: str = ""
    delta_yaw_rad: float = 0.0
    reason: str = ""
    status_payload: Optional[dict[str, Any]] = None


def match_final_status_for_seq(
    status_dict: Any,
    expected_seq: Optional[int],
) -> tuple[bool, Optional[int]]:
    """Filter `/adam/final_status` messages by seq so stale or mismatched events cannot complete FINAL.

    Returns `(is_terminal_match, updated_expected_seq)`.
    - When `ACTIVE` arrives with an integer `seq`, updates `expected_seq` (when unset) and returns `(False, seq)`.
    - When `DONE` or `FAIL` arrives:
      - If `seq` is present and `expected_seq` is known, ONLY matches when `int(seq) == expected_seq`.
      - If `status == "FAIL"` and `seq` is absent (e.g. `tf_unavailable` / `tf_stale` emitted before seq assignment),
        matches immediately as terminal failure.
    """
    if not isinstance(status_dict, dict):
        return False, expected_seq
    st = status_dict.get("status")
    raw_seq = status_dict.get("seq")
    parsed_seq: Optional[int] = None
    if raw_seq is not None:
        try:
            parsed_seq = int(raw_seq)
        except (TypeError, ValueError):
            parsed_seq = None

    if st == "ACTIVE":
        if parsed_seq is not None:
            return False, parsed_seq
        return False, expected_seq

    if st in ("DONE", "FAIL"):
        if parsed_seq is None:
            # Pre-seq FAIL (e.g., tf_unavailable / tf_stale)
            return (st == "FAIL"), expected_seq
        if expected_seq is None:
            return False, expected_seq
        return (parsed_seq == expected_seq), expected_seq

    return False, expected_seq


class NavBridgeCore:
    """Thread-safe validator, idempotency cache, and single-goal gate."""

    def __init__(self, yaml_path: str | Path) -> None:
        self.map_id, self.frame_id, self.waypoints = load_waypoint_registry(yaml_path)
        self._lock = threading.RLock()
        self._active_goal: Optional[ActiveGoalRecord] = None
        self._seen_requests: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._seen_face_requests: OrderedDict[str, int] = OrderedDict()
        self.face_turn_max_age_ms: int = 1000
        self.face_turn_dedup_cache_size: int = 64

    @property
    def active_goal(self) -> Optional[ActiveGoalRecord]:
        with self._lock:
            return self._active_goal

    def _remember_request_unlocked(self, request_id: str, status: dict[str, Any]) -> None:
        if not request_id:
            return
        self._seen_requests[request_id] = dict(status)
        self._seen_requests.move_to_end(request_id)
        while len(self._seen_requests) > MAX_IDEMPOTENCY_CACHE:
            self._seen_requests.popitem(last=False)

    def build_status_payload(
        self,
        *,
        goal_id: str,
        session_id: str,
        destination_id: str,
        state: str,
        reason: str = "",
        request_id: str = "",
        distance_remaining_m: Optional[float] = None,
        eta_s: Optional[float] = None,
        degraded: bool = False,
        target_yaw: Optional[float] = None,
        robot_xy: Optional[tuple[float, float]] = None,
        now_ms: Optional[int] = None,
    ) -> dict[str, Any]:
        ts = int(time.time() * 1000) if now_ms is None else int(now_ms)
        payload: dict[str, Any] = {
            "v": PROTOCOL_VERSION,
            "request_id": request_id,
            "goal_id": goal_id,
            "session_id": session_id,
            "destination_id": destination_id,
            "map_id": self.map_id,
            "state": state,
            "reason": reason,
            "degraded": bool(degraded),
            "ts_ms": ts,
        }
        if distance_remaining_m is not None and math.isfinite(float(distance_remaining_m)):
            payload["distance_remaining_m"] = round(float(distance_remaining_m), 3)
        if eta_s is not None and math.isfinite(float(eta_s)):
            payload["eta_s"] = round(float(eta_s), 2)
        if target_yaw is not None and math.isfinite(float(target_yaw)):
            payload["target_yaw"] = round(float(target_yaw), 4)
        if (
            robot_xy is not None
            and len(robot_xy) == 2
            and math.isfinite(float(robot_xy[0]))
            and math.isfinite(float(robot_xy[1]))
        ):
            payload["robot_xy"] = [round(float(robot_xy[0]), 3), round(float(robot_xy[1]), 3)]
        return payload

    def handle_goal_command(
        self,
        raw_payload: bytes | str | dict[str, Any],
        *,
        retain: bool = False,
        now_ms: Optional[int] = None,
    ) -> CommandDecision:
        """Validate an incoming `robot/navigation/goal` command."""
        if retain is True:
            return CommandDecision(action="IGNORE")

        ts_now = int(time.time() * 1000) if now_ms is None else int(now_ms)
        if isinstance(raw_payload, (bytes, bytearray)):
            try:
                data = json.loads(raw_payload.decode("utf-8", errors="strict"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return CommandDecision(
                    action="REJECT",
                    status_payload=self.build_status_payload(
                        goal_id="",
                        session_id="",
                        destination_id="",
                        state="REJECTED",
                        reason="invalid_json",
                        now_ms=ts_now,
                    ),
                )
        elif isinstance(raw_payload, str):
            try:
                data = json.loads(raw_payload)
            except json.JSONDecodeError:
                return CommandDecision(
                    action="REJECT",
                    status_payload=self.build_status_payload(
                        goal_id="",
                        session_id="",
                        destination_id="",
                        state="REJECTED",
                        reason="invalid_json",
                        now_ms=ts_now,
                    ),
                )
        elif isinstance(raw_payload, dict):
            data = raw_payload
        else:
            return CommandDecision(
                action="REJECT",
                status_payload=self.build_status_payload(
                    goal_id="",
                    session_id="",
                    destination_id="",
                    state="REJECTED",
                    reason="invalid_payload_type",
                    now_ms=ts_now,
                ),
            )

        req_id = str(data.get("request_id") or "").strip()
        goal_id = str(data.get("goal_id") or "").strip()
        session_id = str(data.get("session_id") or "").strip()
        dest_id = str(data.get("destination_id") or "").strip()
        req_map_id = str(data.get("map_id") or self.map_id).strip()
        mode = str(data.get("mode") or ("homing" if dest_id == "home" else "guide")).strip().lower()
        default_orient = "waypoint_default" if dest_id == "home" else "face_user_180"
        orientation_policy = str(data.get("orientation_policy") or default_orient).strip()

        with self._lock:
            if req_id and req_id in self._seen_requests:
                cached = dict(self._seen_requests[req_id])
                cached["ts_ms"] = ts_now
                return CommandDecision(action="REPLAY", status_payload=cached)

            version = data.get("v", PROTOCOL_VERSION)
            if version != PROTOCOL_VERSION:
                status = self.build_status_payload(
                    request_id=req_id,
                    goal_id=goal_id,
                    session_id=session_id,
                    destination_id=dest_id,
                    state="REJECTED",
                    reason="unsupported_version",
                    now_ms=ts_now,
                )
                self._remember_request_unlocked(req_id, status)
                return CommandDecision(action="REJECT", status_payload=status)

            if not req_id or not goal_id or not dest_id or (not session_id and mode != "homing"):
                status = self.build_status_payload(
                    request_id=req_id,
                    goal_id=goal_id,
                    session_id=session_id,
                    destination_id=dest_id,
                    state="REJECTED",
                    reason="missing_required_fields",
                    now_ms=ts_now,
                )
                self._remember_request_unlocked(req_id, status)
                return CommandDecision(action="REJECT", status_payload=status)

            raw_ts = data.get("ts_ms")
            raw_ttl = data.get("ttl_ms", DEFAULT_TTL_MS)
            if (
                isinstance(raw_ts, (int, float))
                and not isinstance(raw_ts, bool)
                and isinstance(raw_ttl, (int, float))
                and not isinstance(raw_ttl, bool)
                and float(raw_ttl) > 0
            ):
                if (ts_now - int(raw_ts)) > int(raw_ttl):
                    status = self.build_status_payload(
                        request_id=req_id,
                        goal_id=goal_id,
                        session_id=session_id,
                        destination_id=dest_id,
                        state="REJECTED",
                        reason="ttl_expired",
                        now_ms=ts_now,
                    )
                    self._remember_request_unlocked(req_id, status)
                    return CommandDecision(action="REJECT", status_payload=status)

            if req_map_id != self.map_id:
                status = self.build_status_payload(
                    request_id=req_id,
                    goal_id=goal_id,
                    session_id=session_id,
                    destination_id=dest_id,
                    state="REJECTED",
                    reason="map_id_mismatch",
                    now_ms=ts_now,
                )
                self._remember_request_unlocked(req_id, status)
                return CommandDecision(action="REJECT", status_payload=status)

            if dest_id not in self.waypoints:
                status = self.build_status_payload(
                    request_id=req_id,
                    goal_id=goal_id,
                    session_id=session_id,
                    destination_id=dest_id,
                    state="REJECTED",
                    reason="unknown_destination",
                    now_ms=ts_now,
                )
                self._remember_request_unlocked(req_id, status)
                return CommandDecision(action="REJECT", status_payload=status)

            if orientation_policy not in VALID_ORIENTATION_POLICIES or mode not in VALID_GOAL_MODES:
                status = self.build_status_payload(
                    request_id=req_id,
                    goal_id=goal_id,
                    session_id=session_id,
                    destination_id=dest_id,
                    state="REJECTED",
                    reason="invalid_policy_or_mode",
                    now_ms=ts_now,
                )
                self._remember_request_unlocked(req_id, status)
                return CommandDecision(action="REJECT", status_payload=status)

            if self._active_goal is not None:
                if self._active_goal.goal_id == goal_id:
                    status = self.build_status_payload(
                        request_id=req_id,
                        goal_id=goal_id,
                        session_id=self._active_goal.session_id,
                        destination_id=self._active_goal.destination_id,
                        state="ACCEPTED",
                        reason="already_active",
                        now_ms=ts_now,
                    )
                    self._remember_request_unlocked(req_id, status)
                    return CommandDecision(action="REPLAY", status_payload=status)

                status = self.build_status_payload(
                    request_id=req_id,
                    goal_id=goal_id,
                    session_id=session_id,
                    destination_id=dest_id,
                    state="BUSY",
                    reason=f"busy_with_{self._active_goal.goal_id}",
                    now_ms=ts_now,
                )
                self._remember_request_unlocked(req_id, status)
                return CommandDecision(action="BUSY", status_payload=status)

            wp = self.waypoints[dest_id]
            pose = wp["pose"]
            goal_rec = ActiveGoalRecord(
                request_id=req_id,
                goal_id=goal_id,
                session_id=session_id or "__homing__",
                destination_id=dest_id,
                waypoint_name=str(wp.get("name") or dest_id),
                target_x=float(pose[0]),
                target_y=float(pose[1]),
                base_yaw=float(pose[2]),
                orientation_policy=("waypoint_default" if dest_id == "home" else orientation_policy),
                mode=mode,
                accepted_at_ms=ts_now,
            )
            self._active_goal = goal_rec
            accepted_status = self.build_status_payload(
                request_id=req_id,
                goal_id=goal_rec.goal_id,
                session_id=goal_rec.session_id,
                destination_id=goal_rec.destination_id,
                state="ACCEPTED",
                reason="goal_accepted",
                now_ms=ts_now,
            )
            self._remember_request_unlocked(req_id, accepted_status)
            return CommandDecision(
                action="ACCEPT",
                status_payload=accepted_status,
                goal=goal_rec,
            )

    def handle_cancel_command(
        self,
        raw_payload: bytes | str | dict[str, Any],
        *,
        retain: bool = False,
        now_ms: Optional[int] = None,
    ) -> CommandDecision:
        """Validate an incoming `robot/navigation/cancel` command."""
        if retain is True:
            return CommandDecision(action="IGNORE")

        ts_now = int(time.time() * 1000) if now_ms is None else int(now_ms)
        if isinstance(raw_payload, (bytes, bytearray)):
            try:
                data = json.loads(raw_payload.decode("utf-8", errors="strict"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return CommandDecision(
                    action="REJECT",
                    status_payload=self.build_status_payload(
                        goal_id="",
                        session_id="",
                        destination_id="",
                        state="REJECTED",
                        reason="invalid_json",
                        now_ms=ts_now,
                    ),
                )
        elif isinstance(raw_payload, str):
            try:
                data = json.loads(raw_payload)
            except json.JSONDecodeError:
                return CommandDecision(
                    action="REJECT",
                    status_payload=self.build_status_payload(
                        goal_id="",
                        session_id="",
                        destination_id="",
                        state="REJECTED",
                        reason="invalid_json",
                        now_ms=ts_now,
                    ),
                )
        elif isinstance(raw_payload, dict):
            data = raw_payload
        else:
            return CommandDecision(
                action="REJECT",
                status_payload=self.build_status_payload(
                    goal_id="",
                    session_id="",
                    destination_id="",
                    state="REJECTED",
                    reason="invalid_payload_type",
                    now_ms=ts_now,
                ),
            )

        req_id = str(data.get("request_id") or "").strip()
        goal_id = str(data.get("goal_id") or "").strip()
        reason = str(data.get("reason") or "user_cancel").strip()

        with self._lock:
            if req_id and req_id in self._seen_requests:
                cached = dict(self._seen_requests[req_id])
                cached["ts_ms"] = ts_now
                return CommandDecision(action="REPLAY", status_payload=cached)

            if not req_id or not goal_id:
                status = self.build_status_payload(
                    request_id=req_id,
                    goal_id=goal_id,
                    session_id="",
                    destination_id="",
                    state="REJECTED",
                    reason="missing_required_fields",
                    now_ms=ts_now,
                )
                self._remember_request_unlocked(req_id, status)
                return CommandDecision(action="REJECT", status_payload=status)

            if self._active_goal is None:
                status = self.build_status_payload(
                    request_id=req_id,
                    goal_id=goal_id,
                    session_id=str(data.get("session_id") or ""),
                    destination_id="",
                    state="REJECTED",
                    reason="no_active_goal",
                    now_ms=ts_now,
                )
                self._remember_request_unlocked(req_id, status)
                return CommandDecision(action="REJECT", status_payload=status)

            if goal_id != "*" and self._active_goal.goal_id != goal_id:
                status = self.build_status_payload(
                    request_id=req_id,
                    goal_id=goal_id,
                    session_id=self._active_goal.session_id,
                    destination_id=self._active_goal.destination_id,
                    state="REJECTED",
                    reason="goal_id_mismatch",
                    now_ms=ts_now,
                )
                self._remember_request_unlocked(req_id, status)
                return CommandDecision(action="REJECT", status_payload=status)

            self._active_goal.cancel_requested = True
            self._active_goal.cancel_reason = reason
            ack = self.build_status_payload(
                request_id=req_id,
                goal_id=self._active_goal.goal_id,
                session_id=self._active_goal.session_id,
                destination_id=self._active_goal.destination_id,
                state="CANCELING",
                reason="cancel_requested",
                now_ms=ts_now,
            )
            self._remember_request_unlocked(req_id, ack)
            return CommandDecision(
                action="CANCEL_ACTIVE",
                status_payload=ack,
                goal=self._active_goal,
            )

    def complete_active_goal(
        self,
        goal_id: str,
        *,
        nav2_status: str,
        dist_to_goal_m: Optional[float],
        target_yaw: Optional[float] = None,
        robot_xy: Optional[tuple[float, float]] = None,
        now_ms: Optional[int] = None,
    ) -> Optional[dict[str, Any]]:
        """Finalize `goal_id`, clear active slot if matching, and build terminal status."""
        with self._lock:
            if self._active_goal is None or self._active_goal.goal_id != goal_id:
                return None
            goal = self._active_goal
            self._active_goal = None

        state, reason, degraded = classify_terminal_result(nav2_status, dist_to_goal_m)
        if state == "CANCELED" and goal.cancel_reason:
            reason = goal.cancel_reason

        status = self.build_status_payload(
            request_id=goal.request_id,
            goal_id=goal.goal_id,
            session_id=goal.session_id,
            destination_id=goal.destination_id,
            state=state,
            reason=reason,
            distance_remaining_m=dist_to_goal_m,
            degraded=degraded,
            target_yaw=target_yaw,
            robot_xy=robot_xy,
            now_ms=now_ms,
        )
        with self._lock:
            self._remember_request_unlocked(goal.request_id, status)
        return status

    def handle_face_turn_command(
        self,
        raw_payload: Any,
        *,
        retain: bool = False,
        final_pose_active: bool = False,
        now_ms: Optional[int] = None,
    ) -> FaceTurnDecision:
        """Validate and arbitrate an MQTT `robot/navigation/face_turn` command.

        Rejects immediately with `nav_active` if Nav2 has an active goal or FINAL pose is running.
        """
        if retain:
            return FaceTurnDecision(action="IGNORE", reason="retained_message")
        ts_now = int(time.time() * 1000) if now_ms is None else int(now_ms)
        try:
            if isinstance(raw_payload, (bytes, bytearray)):
                data = json.loads(raw_payload.decode("utf-8"))
            elif isinstance(raw_payload, str):
                data = json.loads(raw_payload)
            elif isinstance(raw_payload, dict):
                data = dict(raw_payload)
            else:
                return FaceTurnDecision(action="IGNORE", reason="invalid_payload")
        except Exception:
            return FaceTurnDecision(action="IGNORE", reason="invalid_json")

        if not isinstance(data, dict):
            return FaceTurnDecision(action="IGNORE", reason="invalid_payload")

        req_id = str(data.get("req_id") or data.get("request_id") or "").strip()
        if not req_id:
            return FaceTurnDecision(
                action="REJECT",
                req_id="",
                reason="bad_arg",
                status_payload={
                    "status": "FAIL",
                    "req_id": "",
                    "reason": "bad_arg",
                    "ts_ms": ts_now,
                },
            )
        try:
            delta_yaw = float(data["delta_yaw_rad"])
        except (KeyError, TypeError, ValueError):
            return FaceTurnDecision(
                action="REJECT",
                req_id=req_id,
                reason="bad_arg",
                status_payload={
                    "status": "FAIL",
                    "req_id": req_id,
                    "reason": "bad_arg",
                    "ts_ms": ts_now,
                },
            )
        if not math.isfinite(delta_yaw):
            return FaceTurnDecision(
                action="REJECT",
                req_id=req_id,
                reason="bad_arg",
                status_payload={
                    "status": "FAIL",
                    "req_id": req_id,
                    "reason": "bad_arg",
                    "ts_ms": ts_now,
                },
            )

        raw_ts = data.get("ts_ms")
        try:
            cmd_ts_ms = int(raw_ts)
        except (TypeError, ValueError):
            return FaceTurnDecision(
                action="REJECT",
                req_id=req_id,
                reason="bad_arg",
                status_payload={
                    "status": "FAIL",
                    "req_id": req_id,
                    "reason": "bad_arg",
                    "ts_ms": ts_now,
                },
            )
        if (ts_now - cmd_ts_ms) > self.face_turn_max_age_ms:
            return FaceTurnDecision(
                action="REJECT",
                req_id=req_id,
                delta_yaw_rad=delta_yaw,
                reason="stale",
                status_payload={
                    "status": "FAIL",
                    "req_id": req_id,
                    "reason": "stale",
                    "ts_ms": ts_now,
                },
            )

        with self._lock:
            if req_id in self._seen_face_requests:
                return FaceTurnDecision(
                    action="REJECT",
                    req_id=req_id,
                    delta_yaw_rad=delta_yaw,
                    reason="duplicate",
                    status_payload={
                        "status": "FAIL",
                        "req_id": req_id,
                        "reason": "duplicate",
                        "ts_ms": ts_now,
                    },
                )
            nav_busy = (self._active_goal is not None) or bool(final_pose_active)
            if nav_busy:
                return FaceTurnDecision(
                    action="REJECT",
                    req_id=req_id,
                    delta_yaw_rad=delta_yaw,
                    reason="nav_active",
                    status_payload={
                        "status": "FAIL",
                        "req_id": req_id,
                        "reason": "nav_active",
                        "ts_ms": ts_now,
                    },
                )
            self._seen_face_requests[req_id] = ts_now
            self._seen_face_requests.move_to_end(req_id)
            while len(self._seen_face_requests) > self.face_turn_dedup_cache_size:
                self._seen_face_requests.popitem(last=False)
        return FaceTurnDecision(
            action="ACCEPT",
            req_id=req_id,
            delta_yaw_rad=delta_yaw,
        )

    def handle_face_turn_cancel(self, raw_payload: Any, *, retain: bool = False) -> FaceTurnDecision:
        if retain:
            return FaceTurnDecision(action="IGNORE", reason="retained_message")
        return FaceTurnDecision(action="CANCEL")
