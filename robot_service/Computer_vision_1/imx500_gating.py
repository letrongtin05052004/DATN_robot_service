"""Context-aware gating controller for the Sony IMX500 hierarchical vision pipeline."""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
import threading
import time
from typing import Optional

_MOVING_TRUE_TOKENS = frozenset({"1", "true", "yes", "moving"})
_MOVING_FALSE_TOKENS = frozenset({"0", "false", "no", "idle", "stopped"})
_LINEAR_VELOCITY_THRESHOLD = 0.05


@dataclass(frozen=True)
class GatingDecision:
    """Immutable decision produced for each camera frame."""

    is_active: bool
    target_box: Optional[tuple[int, int, int, int]]
    reason: str
    box_ratio: float = 0.0
    confidence: float = 0.0


def parse_navigation_moving_event(
    raw_payload: bytes | str,
) -> tuple[Optional[bool], Optional[float]]:
    """Parse navigation motion payloads into (moving, optional lease_seconds)."""
    if isinstance(raw_payload, bytes):
        try:
            text = raw_payload.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            return None, None
    elif isinstance(raw_payload, str):
        text = raw_payload
    else:
        return None, None

    text = text.strip()
    if not text:
        return None, None

    lowered = text.lower()
    if lowered in _MOVING_TRUE_TOKENS:
        return True, None
    if lowered in _MOVING_FALSE_TOKENS:
        return False, None

    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError, ValueError):
        return None, None

    if not isinstance(data, dict):
        return None, None

    lease_s: Optional[float] = None
    if "lease_s" in data:
        raw_lease = data["lease_s"]
        if (
            isinstance(raw_lease, (int, float))
            and not isinstance(raw_lease, bool)
            and math.isfinite(float(raw_lease))
            and float(raw_lease) > 0.0
        ):
            lease_s = float(raw_lease)

    if "moving" in data:
        moving_val = data["moving"]
        if isinstance(moving_val, bool):
            return moving_val, lease_s
        if (
            isinstance(moving_val, (int, float))
            and not isinstance(moving_val, bool)
            and math.isfinite(moving_val)
            and moving_val in (0, 1)
        ):
            return bool(moving_val), lease_s

    if "linear_velocity" in data:
        vel = data["linear_velocity"]
        if isinstance(vel, (int, float)) and not isinstance(vel, bool):
            fvel = float(vel)
            if math.isfinite(fvel):
                return abs(fvel) > _LINEAR_VELOCITY_THRESHOLD, lease_s

    return None, None


def parse_navigation_moving_payload(raw_payload: bytes | str) -> Optional[bool]:
    """Parse plain-text or JSON navigation motion payloads into a boolean state."""
    moving, _ = parse_navigation_moving_event(raw_payload)
    return moving


class IMX500GatingController:
    """Thread-safe temporal and spatial gating controller backed by IMX500 NPU detections."""

    def __init__(
        self,
        frame_size: tuple[int, int] = (640, 480),
        min_confidence: float = 0.55,
        min_box_ratio: float = 0.06,
        min_dwell_seconds: float = 0.5,
        hold_seconds: float = 1.2,
        npu_active: bool = True,
    ) -> None:
        self._frame_size = (int(frame_size[0]), int(frame_size[1]))
        self._min_confidence = float(min_confidence)
        self._min_box_ratio = float(min_box_ratio)
        self._min_dwell_seconds = float(min_dwell_seconds)
        self._hold_seconds = float(hold_seconds)
        self._npu_active = bool(npu_active)

        self._lock = threading.Lock()
        self._robot_moving: bool = False
        self._moving_lease_until: Optional[float] = None
        self._dwell_started_at: Optional[float] = None
        self._engaged: bool = False
        self._last_valid_at: Optional[float] = None
        self._last_box: Optional[tuple[int, int, int, int]] = None
        self._last_box_ratio: float = 0.0
        self._last_confidence: float = 0.0

    def _clear_tracking_state_unlocked(self) -> None:
        self._dwell_started_at = None
        self._engaged = False
        self._last_valid_at = None
        self._last_box = None
        self._last_box_ratio = 0.0
        self._last_confidence = 0.0

    def set_robot_moving(
        self,
        moving: bool,
        now: Optional[float] = None,
        lease_seconds: Optional[float] = None,
    ) -> None:
        """Update robot motion flag and immediately clear active/hold state when moving."""
        with self._lock:
            self._robot_moving = bool(moving)
            if self._robot_moving:
                if (
                    lease_seconds is not None
                    and math.isfinite(float(lease_seconds))
                    and float(lease_seconds) > 0.0
                ):
                    base_now = float(time.monotonic() if now is None else now)
                    self._moving_lease_until = base_now + float(lease_seconds)
                else:
                    self._moving_lease_until = None
                self._clear_tracking_state_unlocked()
            else:
                self._moving_lease_until = None

    def set_npu_active(self, active: bool) -> None:
        """Enable or bypass NPU-driven gating."""
        with self._lock:
            self._npu_active = bool(active)

    def reset(self) -> None:
        """Reset motion and temporal tracking state."""
        with self._lock:
            self._robot_moving = False
            self._moving_lease_until = None
            self._clear_tracking_state_unlocked()

    def _select_best_person(
        self, metadata: Optional[dict]
    ) -> tuple[Optional[tuple[int, int, int, int]], float, float]:
        if not isinstance(metadata, dict):
            return None, 0.0, 0.0

        results = metadata.get("post_process_results")
        if not isinstance(results, (list, tuple)):
            return None, 0.0, 0.0

        frame_w, frame_h = self._frame_size
        if frame_w <= 0 or frame_h <= 0:
            return None, 0.0, 0.0
        frame_area = float(frame_w * frame_h)

        best_key: Optional[tuple[float, float]] = None
        best_box: Optional[tuple[int, int, int, int]] = None
        best_ratio = 0.0
        best_conf = 0.0

        for item in results:
            if not isinstance(item, dict):
                continue

            category = item.get("category")
            if not isinstance(category, str) or category.strip().lower() != "person":
                continue

            raw_conf = item.get("confidence")
            if not isinstance(raw_conf, (int, float)) or isinstance(raw_conf, bool):
                continue
            conf = float(raw_conf)
            if not math.isfinite(conf) or conf < self._min_confidence:
                continue

            raw_box = item.get("box")
            if not isinstance(raw_box, (list, tuple)) or len(raw_box) != 4:
                continue
            if any(
                not isinstance(c, (int, float))
                or isinstance(c, bool)
                or not math.isfinite(float(c))
                for c in raw_box
            ):
                continue

            x, y, w, h = (float(c) for c in raw_box)
            if w <= 0.0 or h <= 0.0:
                continue

            x1 = min(max(x, 0.0), float(frame_w))
            y1 = min(max(y, 0.0), float(frame_h))
            x2 = min(max(x + w, 0.0), float(frame_w))
            y2 = min(max(y + h, 0.0), float(frame_h))
            if x2 <= x1 or y2 <= y1:
                continue

            ix1 = min(max(int(round(x1)), 0), frame_w)
            iy1 = min(max(int(round(y1)), 0), frame_h)
            ix2 = min(max(int(round(x2)), 0), frame_w)
            iy2 = min(max(int(round(y2)), 0), frame_h)
            if ix2 <= ix1 or iy2 <= iy1:
                continue

            clipped_area = (x2 - x1) * (y2 - y1)
            box_ratio = clipped_area / frame_area

            key = (clipped_area, conf)
            if best_key is None or key > best_key:
                best_key = key
                best_box = (ix1, iy1, ix2 - ix1, iy2 - iy1)
                best_ratio = box_ratio
                best_conf = conf

        return best_box, best_ratio, best_conf

    def evaluate(self, metadata: Optional[dict], now: float) -> GatingDecision:
        """Evaluate current NPU frame metadata and return gating decision."""
        with self._lock:
            meta_npu_active = (
                bool(metadata.get("npu_active", True))
                if isinstance(metadata, dict)
                else True
            )
            if not (self._npu_active and meta_npu_active):
                return GatingDecision(
                    is_active=True,
                    target_box=None,
                    reason="npu_bypass",
                    box_ratio=0.0,
                    confidence=0.0,
                )

            has_inference_tensor = not (
                isinstance(metadata, dict) and metadata.get("raw_has_tensor") is False
            )
            best_box, best_ratio, best_conf = self._select_best_person(metadata)
            now_f = float(now)

            if (
                self._robot_moving
                and self._moving_lease_until is not None
                and now_f >= self._moving_lease_until
            ):
                self._robot_moving = False
                self._moving_lease_until = None

            if self._robot_moving:
                self._clear_tracking_state_unlocked()
                return GatingDecision(
                    is_active=False,
                    target_box=best_box,
                    reason="suppressed_by_robot_movement",
                    box_ratio=best_ratio,
                    confidence=best_conf,
                )
            if best_box is not None and best_ratio >= self._min_box_ratio:
                if self._last_valid_at is not None and (
                    (now_f - self._last_valid_at) > self._hold_seconds
                    or now_f < self._last_valid_at
                ):
                    self._engaged = False
                    self._dwell_started_at = None

                self._last_valid_at = now_f
                self._last_box = best_box
                self._last_box_ratio = best_ratio
                self._last_confidence = best_conf

                if self._engaged:
                    return GatingDecision(
                        is_active=True,
                        target_box=best_box,
                        reason="target_engaged",
                        box_ratio=best_ratio,
                        confidence=best_conf,
                    )

                if self._dwell_started_at is None:
                    self._dwell_started_at = now_f

                if (now_f - self._dwell_started_at) >= self._min_dwell_seconds:
                    self._engaged = True
                    return GatingDecision(
                        is_active=True,
                        target_box=best_box,
                        reason="target_engaged",
                        box_ratio=best_ratio,
                        confidence=best_conf,
                    )

                return GatingDecision(
                    is_active=False,
                    target_box=best_box,
                    reason="waiting_dwell_time",
                    box_ratio=best_ratio,
                    confidence=best_conf,
                )

            if (
                self._engaged
                and self._last_valid_at is not None
                and 0.0 <= (now_f - self._last_valid_at) <= self._hold_seconds
            ):
                return GatingDecision(
                    is_active=True,
                    target_box=self._last_box,
                    reason="holding_target",
                    box_ratio=self._last_box_ratio,
                    confidence=self._last_confidence,
                )

            if (
                not has_inference_tensor
                and not self._engaged
                and self._dwell_started_at is not None
                and self._last_valid_at is not None
                and 0.0 <= (now_f - self._last_valid_at) <= self._hold_seconds
            ):
                return GatingDecision(
                    is_active=False,
                    target_box=self._last_box,
                    reason="waiting_dwell_time",
                    box_ratio=self._last_box_ratio,
                    confidence=self._last_confidence,
                )

            self._clear_tracking_state_unlocked()
            if best_box is not None:
                return GatingDecision(
                    is_active=False,
                    target_box=best_box,
                    reason="target_too_far",
                    box_ratio=best_ratio,
                    confidence=best_conf,
                )

            return GatingDecision(
                is_active=False,
                target_box=None,
                reason="no_target",
                box_ratio=0.0,
                confidence=0.0,
            )
