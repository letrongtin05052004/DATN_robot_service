"""Smile, blink and wink gesture detector using MediaPipe blendshapes.

Pure state machine with hysteresis, multi-frame confirmation and per-gesture
cooldown. No OpenCV or MediaPipe dependency — receives blendshape dict.
"""

from __future__ import annotations
import uuid
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional


class GestureType(Enum):
    SMILE = auto()
    BLINK = auto()
    WINK = auto()


@dataclass(frozen=True)
class GestureEvent:
    gesture: GestureType
    seq: int  # monotonic sequence number for dedup
    timestamp: float
    session_id: str = ""


class _HysteresisGate:
    """Dual-threshold gate with minimum frame count."""
    def __init__(self, on_threshold: float, off_threshold: float, min_frames: int = 3):
        self.on_threshold = on_threshold
        self.off_threshold = off_threshold
        self.min_frames = min_frames
        self._state = False
        self._active_frames = 0

    def update(self, value: float) -> bool:
        if self._state:
            if value < self.off_threshold:
                self._state = False
                self._active_frames = 0
        else:
            if value >= self.on_threshold:
                self._active_frames += 1
                if self._active_frames >= self.min_frames:
                    self._state = True
            else:
                self._active_frames = 0
                
        return self._state

    def reset(self):
        self._state = False
        self._active_frames = 0


class GestureDetector:
    def __init__(
        self,
        smile_on: float = 0.55,
        smile_off: float = 0.35,
        smile_min_frames: int = 3,
        smile_cooldown: float = 2.0,
        blink_on: float = 0.50,
        blink_off: float = 0.25,
        blink_min_frames: int = 2,
        blink_cooldown: float = 1.0,
        wink_high: float = 0.50,
        wink_low_max: float = 0.20,
        wink_min_frames: int = 3,
        wink_cooldown: float = 3.0,
        session_id: Optional[str] = None,
    ):
        self.session_id = str(session_id) if session_id else uuid.uuid4().hex[:12]
        self._smile_gate = _HysteresisGate(smile_on, smile_off, smile_min_frames)
        self._blink_gate = _HysteresisGate(blink_on, blink_off, blink_min_frames)
        
        self.wink_high = wink_high
        self.wink_low_max = wink_low_max
        self.wink_min_frames = wink_min_frames
        self._wink_frames = 0
        self._wink_state = False
        
        self.smile_cooldown = smile_cooldown
        self.blink_cooldown = blink_cooldown
        self.wink_cooldown = wink_cooldown
        
        self._last_smile_time = -self.smile_cooldown
        self._last_blink_time = -self.blink_cooldown
        self._last_wink_time = -self.wink_cooldown
        
        self._seq = 0

    def _next_seq(self) -> int:
        self._seq += 1
        return self._seq

    def update(self, blendshapes: dict[str, float], now: float) -> list[GestureEvent]:
        """Process one frame of blendshapes, return list of new gesture events.
        
        Smile: average of mouthSmileLeft + mouthSmileRight sustained
        Blink: both eyeBlinkLeft AND eyeBlinkRight high simultaneously, sustained
        Wink: one eyeBlink high AND other low, sustained (asymmetric)
        
        Each gesture fires at most once per cooldown period.
        Returns empty list most frames.
        """
        events = []
        
        # Extract blendshapes with defaults
        smile_l = blendshapes.get('mouthSmileLeft', 0.0)
        smile_r = blendshapes.get('mouthSmileRight', 0.0)
        blink_l = blendshapes.get('eyeBlinkLeft', 0.0)
        blink_r = blendshapes.get('eyeBlinkRight', 0.0)
        
        # Smile logic
        smile_avg = (smile_l + smile_r) / 2.0
        prev_smile_state = self._smile_gate._state
        curr_smile_state = self._smile_gate.update(smile_avg)
        
        if curr_smile_state and not prev_smile_state:
            if now - self._last_smile_time >= self.smile_cooldown:
                events.append(GestureEvent(GestureType.SMILE, self._next_seq(), now, session_id=self.session_id))
                self._last_smile_time = now
                
        # Blink logic
        blink_val = min(blink_l, blink_r)
        prev_blink_state = self._blink_gate._state
        curr_blink_state = self._blink_gate.update(blink_val)
        
        if curr_blink_state and not prev_blink_state:
            if now - self._last_blink_time >= self.blink_cooldown:
                events.append(GestureEvent(GestureType.BLINK, self._next_seq(), now, session_id=self.session_id))
                self._last_blink_time = now
                
        # Wink logic (asymmetric)
        is_wink = False
        if (blink_l >= self.wink_high and blink_r <= self.wink_low_max) or \
           (blink_r >= self.wink_high and blink_l <= self.wink_low_max):
            self._wink_frames += 1
            if self._wink_frames >= self.wink_min_frames:
                is_wink = True
        else:
            self._wink_frames = 0
            self._wink_state = False
            
        if is_wink and not self._wink_state:
            self._wink_state = True
            if now - self._last_wink_time >= self.wink_cooldown:
                events.append(GestureEvent(GestureType.WINK, self._next_seq(), now, session_id=self.session_id))
                self._last_wink_time = now
                
        return events

    @property
    def last_seq(self) -> int:
        return self._seq

    def reset(self, new_session_id: Optional[str] = None):
        self._smile_gate.reset()
        self._blink_gate.reset()
        self._wink_frames = 0
        self._wink_state = False
        self._last_smile_time = -self.smile_cooldown
        self._last_blink_time = -self.blink_cooldown
        self._last_wink_time = -self.wink_cooldown
        if new_session_id is not None:
            normalized_session_id = str(new_session_id)
            if normalized_session_id != self.session_id:
                self.session_id = normalized_session_id
                self._seq = 0
