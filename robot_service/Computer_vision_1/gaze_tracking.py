"""Pure gaze-target selection and smoothing for ADAM's vision pipeline.

This module intentionally has no OpenCV/MediaPipe dependency so its behaviour
can be unit-tested on both the laptop and Raspberry Pi.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import hypot
from typing import Sequence


Box = tuple[int, int, int, int]


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, float(value)))


class FaceTargetSelector:
    """Select a stable face, with an optional future speaker-direction hint."""

    def __init__(self, continuity_radius: float = 0.42):
        self.continuity_radius = max(0.05, float(continuity_radius))
        self._last_center: tuple[float, float] | None = None

    @staticmethod
    def _normalized_center(box: Box, frame_width: int, frame_height: int) -> tuple[float, float]:
        x, y, width, height = box
        return (
            _clamp(((x + width / 2.0) - frame_width / 2.0) / (frame_width / 2.0), -1.0, 1.0),
            _clamp(((y + height / 2.0) - frame_height / 2.0) / (frame_height / 2.0), -1.0, 1.0),
        )

    def select(
        self,
        boxes: Sequence[Box],
        frame_width: int,
        frame_height: int,
        speaker_x: float | None = None,
    ) -> int | None:
        if not boxes:
            self._last_center = None
            return None

        centers = [self._normalized_center(box, frame_width, frame_height) for box in boxes]

        # Reserved integration point for a microphone-array direction estimate.
        if speaker_x is not None:
            hint = _clamp(speaker_x, -1.0, 1.0)
            selected = min(range(len(boxes)), key=lambda index: abs(centers[index][0] - hint))
        else:
            selected = None
            if self._last_center is not None:
                distances = [
                    hypot(center[0] - self._last_center[0], center[1] - self._last_center[1])
                    for center in centers
                ]
                nearest = min(range(len(boxes)), key=distances.__getitem__)
                if distances[nearest] <= self.continuity_radius:
                    selected = nearest

            if selected is None:
                def acquisition_priority(index: int) -> tuple[float, float]:
                    _, _, width, height = boxes[index]
                    center_distance = hypot(*centers[index]) / (2.0 ** 0.5)
                    # Lexicographic ordering keeps size authoritative and uses
                    # centrality only to break equal-size detections.
                    return float(width * height), -center_distance

                selected = max(range(len(boxes)), key=acquisition_priority)

        self._last_center = centers[selected]
        return selected

    def reset(self) -> None:
        self._last_center = None


@dataclass(frozen=True)
class GazeSample:
    x: float
    y: float
    face_detected: bool
    should_emit: bool


class GazeSignalProcessor:
    """EMA smoothing, dead-zone, amplitude limiting and 10-15 Hz pacing."""

    def __init__(
        self,
        alpha: float = 0.42,
        dead_zone: float = 0.06,
        max_amplitude: float = 0.85,
        send_hz: float = 15.0,
    ):
        self.alpha = _clamp(alpha, 0.01, 1.0)
        self.dead_zone = _clamp(dead_zone, 0.0, 0.45)
        self.max_amplitude = _clamp(max_amplitude, 0.1, 1.0)
        self.send_interval = 1.0 / _clamp(send_hz, 10.0, 15.0)
        self._x = 0.0
        self._y = 0.0
        self._initialized = False
        self._last_emit_at = float("-inf")
        self._last_detected = False

    def _apply_dead_zone(self, value: float) -> float:
        value = _clamp(value, -self.max_amplitude, self.max_amplitude)
        if abs(value) <= self.dead_zone:
            return 0.0
        usable = max(1e-9, self.max_amplitude - self.dead_zone)
        shifted = (abs(value) - self.dead_zone) / usable * self.max_amplitude
        return (-1.0 if value < 0 else 1.0) * shifted

    def update(self, raw_x: float, raw_y: float, now: float) -> GazeSample:
        raw_x = _clamp(raw_x, -1.0, 1.0)
        raw_y = _clamp(raw_y, -1.0, 1.0)
        if not self._initialized:
            self._x, self._y = raw_x, raw_y
            self._initialized = True
        else:
            self._x += self.alpha * (raw_x - self._x)
            self._y += self.alpha * (raw_y - self._y)

        state_changed = not self._last_detected
        should_emit = state_changed or now - self._last_emit_at >= self.send_interval
        if should_emit:
            self._last_emit_at = now
        self._last_detected = True
        return GazeSample(
            x=self._apply_dead_zone(self._x),
            y=self._apply_dead_zone(self._y),
            face_detected=True,
            should_emit=should_emit,
        )

    def missing(self, now: float) -> GazeSample:
        state_changed = self._last_detected
        should_emit = state_changed or now - self._last_emit_at >= self.send_interval
        if should_emit:
            self._last_emit_at = now
        self._last_detected = False
        self._initialized = False
        return GazeSample(0.0, 0.0, False, should_emit)
