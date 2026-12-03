"""Rate-limited MQTT-vision to tablet-WebSocket gaze bridge with owner presence forwarding."""

from __future__ import annotations

import time
from typing import Optional


class GazeBridge:
    def __init__(self, websocket_server, send_hz: float = 15.0, clock=time.monotonic):
        self.websocket_server = websocket_server
        self.send_interval = 1.0 / max(10.0, min(15.0, float(send_hz)))
        self.clock = clock
        self.last_sent_at = float("-inf")
        self.last_face_detected = False
        self._last_gesture_seq = -1
        self._last_gesture_session_id = None
        self.last_session_face_present: Optional[bool] = None
        self._center_hold: bool = False

    def set_center_hold(self, active: bool) -> None:
        """Hold tablet gaze horizontally centered while robot body rotates to prevent double compensation."""
        self._center_hold = bool(active)

    def handle(self, payload: dict) -> bool:
        detected = bool(payload.get("face_detected", False))
        session_face_present = payload.get("session_face_present")
        session_id = payload.get("session_id")
        now = self.clock()
        state_changed = detected != self.last_face_detected
        owner_changed = (
            session_face_present is not None
            and session_face_present != self.last_session_face_present
        )
        backend_due = now - self.last_sent_at >= self.send_interval

        # Check for new gesture event (bypass rate limit)
        gesture = payload.get("gesture")
        gesture_seq = payload.get("gesture_seq")
        gesture_session_id = payload.get("gesture_session_id")
        has_new_gesture = False

        if gesture is not None and gesture_seq is not None:
            if gesture_session_id is not None and str(gesture_session_id).strip():
                curr_session = str(gesture_session_id).strip()
                if curr_session != self._last_gesture_session_id:
                    self._last_gesture_session_id = curr_session
                    self._last_gesture_seq = -1
                has_new_gesture = (gesture_seq > self._last_gesture_seq)
            else:
                # Legacy fallback for sequence regression
                if self._last_gesture_seq != -1 and gesture_seq < self._last_gesture_seq:
                    self._last_gesture_seq = -1
                has_new_gesture = (gesture_seq > self._last_gesture_seq)

        if not state_changed and not owner_changed and not backend_due and not has_new_gesture:
            return False

        raw_x = float(payload.get("face_x", 0.0))
        raw_y = float(payload.get("face_y", 0.0))
        out_x = 0.0 if self._center_hold else max(-1.0, min(1.0, -raw_x))
        out_y = max(-1.0, min(1.0, raw_y))
        user_emotion = payload.get("user_emotion")

        self.websocket_server.send_gaze(
            out_x,
            out_y,
            detected,
            confidence=payload.get("face_quality", 0.0),
            source_timestamp_ms=payload.get("captured_at_ms"),
            user_emotion=user_emotion,
            gesture=gesture if has_new_gesture else None,
            gesture_seq=gesture_seq if has_new_gesture else None,
            gesture_session_id=gesture_session_id if has_new_gesture else None,
            session_face_present=session_face_present,
            session_id=session_id,
        )

        if has_new_gesture:
            self._last_gesture_seq = gesture_seq

        self.last_sent_at = now
        self.last_face_detected = detected
        self.last_session_face_present = session_face_present
        return True
