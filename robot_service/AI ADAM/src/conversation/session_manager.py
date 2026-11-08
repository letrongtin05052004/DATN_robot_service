"""Quản lý vòng đời và lịch sử ngắn hạn của Conversation Session."""

from copy import deepcopy
from datetime import datetime
import threading
import time
from typing import Any, Dict, List, Optional
import uuid

from .session_state import SessionState


class SessionManager:
    def __init__(self, max_turns: int = 6, idle_timeout: float = 45.0):
        self.max_messages = max(2, int(max_turns) * 2)
        self.idle_timeout = max(1.0, float(idle_timeout))
        self._lock = threading.RLock()
        self._state: Optional[SessionState] = None
        self._navigation_frozen: bool = False
        self.last_ended_session_id = None
        self.last_end_reason = ""

    @property
    def is_navigation_frozen(self) -> bool:
        with self._lock:
            return bool(self._navigation_frozen)

    def set_navigation_freeze(
        self,
        frozen: bool,
        *,
        reset_on_unfreeze: bool = True,
        now_mono: Optional[float] = None,
        now_wall: Optional[float] = None,
    ) -> None:
        """Freeze or unfreeze the 45s owner-absence / idle timer during navigation."""
        mono = float(time.monotonic() if now_mono is None else now_mono)
        wall = float(time.time() if now_wall is None else now_wall)
        with self._lock:
            was_frozen = self._navigation_frozen
            self._navigation_frozen = bool(frozen)
            if was_frozen and not self._navigation_frozen and reset_on_unfreeze and self._state is not None:
                self._state.touch(wall)
                self._state.ownerless_idle_since_mono = mono
                if self._state.owner_bound and not self._state.owner_present:
                    self._state.owner_missing_since_mono = mono

    @staticmethod
    def _new_session_id() -> str:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"session_{stamp}_{uuid.uuid4().hex[:8]}"

    def start_session(
        self,
        force_new: bool = False,
        owner_candidate: Optional[Dict[str, Any]] = None,
        now_wall: Optional[float] = None,
        now_mono: Optional[float] = None,
    ) -> SessionState:
        mono = float(time.monotonic() if now_mono is None else now_mono)
        with self._lock:
            if self._state is not None and self._state.conversation_active and not force_new:
                if self._state.owner_bound:
                    self._state.touch(now_wall)
                return self._state
            if self._state is not None:
                self._end_locked("replaced_by_new_session")
            self._navigation_frozen = False

            state = SessionState(session_id=self._new_session_id())
            state.started_at_mono = mono
            state.ownerless_idle_since_mono = mono
            self._state = state

            # Bind owner only at session start if candidate meets strict criteria
            if owner_candidate and self._is_valid_bind_candidate(owner_candidate, now_wall=now_wall):
                epoch = str(owner_candidate["vision_epoch"]).strip()
                face_ids = owner_candidate["face_ids"]
                state.owner_bound = True
                state.vision_epoch = epoch
                state.owner_face_id = str(face_ids[0]).strip()
                state.owner_present = True
                state.owner_missing_since_mono = None
                state.last_captured_at_ms = int(owner_candidate["captured_at_ms"])
                state.last_vision_packet_mono = mono
            else:
                # Unknown owner: cannot latebind, missing starts immediately at session start
                state.owner_bound = False
                state.owner_present = False
                state.owner_missing_since_mono = state.started_at_mono

            return self._state

    def _is_valid_bind_candidate(
        self, candidate: Dict[str, Any], now_wall: Optional[float] = None
    ) -> bool:
        wall = now_wall if now_wall is not None else time.time()

        # Epoch
        epoch = candidate.get("vision_epoch")
        if not isinstance(epoch, str) or not epoch.strip():
            return False

        # Status
        if candidate.get("identity_status") != "ok":
            return False

        # raw face_detected must be strictly True boolean
        if candidate.get("face_detected") is not True:
            return False

        # face_count must be integer 1 (not bool)
        face_count = candidate.get("face_count")
        if isinstance(face_count, bool) or not isinstance(face_count, int) or face_count != 1:
            return False

        # face_ids must be list with exactly 1 non-empty string ID
        face_ids = candidate.get("face_ids")
        if (
            not isinstance(face_ids, list)
            or len(face_ids) != 1
            or not isinstance(face_ids[0], str)
            or not face_ids[0].strip()
        ):
            return False

        # captured_at_ms validation and freshness
        captured_ms = candidate.get("captured_at_ms")
        if captured_ms is None or isinstance(captured_ms, bool) or not isinstance(captured_ms, (int, float)):
            return False
        try:
            captured_int = int(captured_ms)
        except (ValueError, TypeError, OverflowError):
            return False

        wall_ms = int(wall * 1000)
        if captured_int > wall_ms + 2000 or wall_ms - captured_int > 2000:
            return False

        return True

    def ensure_session(self) -> SessionState:
        return self.start_session(force_new=False)

    def rebind_owner_after_epoch_restart(
        self,
        candidate: Dict[str, Any],
        *,
        now_mono: Optional[float] = None,
        now_wall: Optional[float] = None,
        allow_pin_fallback: bool = False,
    ) -> bool:
        """Thread-safe owner rebind at arrival when vision service restarted or pin failed.

        Requires a strictly fresh (<=2.0s wall & monotonic) single-face snapshot.
        """
        mono = float(time.monotonic() if now_mono is None else now_mono)
        wall = float(time.time() if now_wall is None else now_wall)
        with self._lock:
            if self._state is None or not self._state.conversation_active:
                return False
            if not self._state.owner_bound:
                return False
            if not getattr(self._state, "epoch_retired", False) and not allow_pin_fallback:
                return False
            if not isinstance(candidate, dict):
                return False
            if not self._is_valid_bind_candidate(candidate, now_wall=wall):
                return False
            pkt_mono = candidate.get("last_packet_mono")
            if (
                pkt_mono is None
                or isinstance(pkt_mono, bool)
                or not isinstance(pkt_mono, (int, float))
                or float(pkt_mono) <= 0.0
                or (mono - float(pkt_mono)) > 2.0
                or (float(pkt_mono) - mono) > 2.0
            ):
                return False

            self._state.epoch_retired = False
            self._state.vision_epoch = str(candidate["vision_epoch"]).strip()
            self._state.owner_face_id = str(candidate["face_ids"][0]).strip()
            self._state.owner_present = True
            self._state.owner_missing_since_mono = None
            self._state.last_captured_at_ms = int(candidate["captured_at_ms"])
            self._state.last_vision_packet_mono = mono
            self._state.last_face_seen_at = wall
            return True

    def _end_locked(self, reason: str) -> None:
        self._navigation_frozen = False
        if self._state is None:
            return
        self.last_ended_session_id = self._state.session_id
        self.last_end_reason = reason
        self._state.clear_sensitive_memory()
        self._state = None

    def end_session(self, reason: str = "ended") -> None:
        with self._lock:
            self._end_locked(reason)

    def has_active_session(self) -> bool:
        with self._lock:
            return bool(self._state and self._state.conversation_active)

    def get_state(self) -> Optional[SessionState]:
        with self._lock:
            return self._state

    def snapshot(self) -> Optional[SessionState]:
        with self._lock:
            return deepcopy(self._state)

    def touch(self, timestamp: Optional[float] = None, expected_session_id: Optional[str] = None) -> None:
        with self._lock:
            if self._state is None or not self._state.conversation_active:
                return
            if expected_session_id is not None and self._state.session_id != expected_session_id:
                return
            self._state.touch(timestamp)
            self._refresh_ownerless_idle_locked()

    def _refresh_ownerless_idle_locked(self, now_mono: Optional[float] = None) -> None:
        if self._state is None or not self._state.conversation_active or self._state.owner_bound:
            return
        self._state.ownerless_idle_since_mono = now_mono if now_mono is not None else time.monotonic()

    def _is_ownerless_idle_expired_locked(self, now_mono: float, timeout: Optional[float] = None) -> bool:
        if self._state is None or not self._state.conversation_active:
            return False
        if self._state.busy_count > 0:
            return False
        idle_since = self._state.ownerless_idle_since_mono
        if idle_since is None:
            idle_since = self._state.started_at_mono
            self._state.ownerless_idle_since_mono = idle_since
        limit = self.idle_timeout if timeout is None else float(timeout)
        return (now_mono - idle_since) >= limit

    def begin_busy(self, expected_session_id: Optional[str] = None) -> bool:
        with self._lock:
            if self._state is None or not self._state.conversation_active:
                return False
            if expected_session_id is not None and self._state.session_id != expected_session_id:
                return False
            self._state.busy_count += 1
            return True

    def end_busy(self, expected_session_id: Optional[str] = None) -> bool:
        with self._lock:
            if self._state is None or not self._state.conversation_active:
                return False
            if expected_session_id is not None and self._state.session_id != expected_session_id:
                return False
            was_busy = self._state.busy_count > 0
            if was_busy:
                self._state.busy_count -= 1
            if was_busy and self._state.busy_count == 0:
                self._refresh_ownerless_idle_locked()
            return True

    def mark_face_seen(self, timestamp: Optional[float] = None) -> None:
        with self._lock:
            if self._state is None:
                return
            seen_at = timestamp if timestamp is not None else time.time()
            self._state.last_face_seen_at = seen_at

    def update_vision_presence(
        self,
        payload: Dict[str, Any],
        now_mono: Optional[float] = None,
        now_wall: Optional[float] = None,
    ) -> bool:
        """Process every incoming vision packet with strict fail-closed validation."""
        mono = now_mono if now_mono is not None else time.monotonic()
        wall = now_wall if now_wall is not None else time.time()

        with self._lock:
            if self._state is None or not self._state.conversation_active:
                return False

            if not self._state.owner_bound or not self._state.owner_face_id:
                # Unknown owner session: stays absent, cannot latebind
                self._state.owner_present = False
                if self._state.owner_missing_since_mono is None:
                    self._state.owner_missing_since_mono = self._state.started_at_mono
                return False

            # If epoch has already been retired/latched, fail closed permanently
            if getattr(self._state, "epoch_retired", False):
                self._handle_owner_absent_locked(mono)
                return False

            # Strict validation of captured_at_ms: None or non-numeric must fail-closed
            captured_at_ms = payload.get("captured_at_ms")
            if captured_at_ms is None or isinstance(captured_at_ms, bool) or not isinstance(captured_at_ms, (int, float)):
                self._handle_owner_absent_locked(mono)
                return False

            try:
                captured_at_ms_int = int(captured_at_ms)
            except (ValueError, TypeError, OverflowError):
                self._handle_owner_absent_locked(mono)
                return False

            wall_ms = int(wall * 1000)

            # Reject future timestamps (>2000ms ahead) -> fail-closed (absent)
            if captured_at_ms_int > wall_ms + 2000:
                self._handle_owner_absent_locked(mono)
                return False

            # Reject stale packets (>2000ms old) -> fail-closed (absent)
            if wall_ms - captured_at_ms_int > 2000:
                self._handle_owner_absent_locked(mono)
                return False

            # Duplicate / out-of-order check (<= last_captured_at_ms):
            # Duplicate or older packet must NOT refresh mono or change presence
            if (
                self._state.last_captured_at_ms is not None
                and captured_at_ms_int <= self._state.last_captured_at_ms
            ):
                return False

            # Packet is fresh and valid! Now update packet timestamps:
            self._state.last_captured_at_ms = captured_at_ms_int
            self._state.last_vision_packet_mono = mono

            # Epoch check ON FRESH VALID PACKET:
            epoch = payload.get("vision_epoch")
            if not isinstance(epoch, str) or not epoch.strip():
                # Malformed / missing epoch in fresh packet: absent, do NOT retire epoch
                self._handle_owner_absent_locked(mono)
                return False

            if epoch != self._state.vision_epoch:
                # Valid new process epoch mismatch on fresh packet: retire epoch permanently
                self._state.epoch_retired = True
                self._handle_owner_absent_locked(mono)
                return False

            # Raw face_detected must be strictly True boolean
            raw_face_detected = payload.get("face_detected")
            if raw_face_detected is not True:
                self._handle_owner_absent_locked(mono)
                return False

            # Strict identity_status validation
            identity_status = payload.get("identity_status")
            if identity_status != "ok":
                self._handle_owner_absent_locked(mono)
                return False

            # Strict face_count validation
            raw_fc = payload.get("face_count")
            if isinstance(raw_fc, bool) or not isinstance(raw_fc, int) or raw_fc < 1:
                self._handle_owner_absent_locked(mono)
                return False

            # Strict face_ids validation: list of non-empty str, unique, length == face_count
            face_ids = payload.get("face_ids")
            if (
                not isinstance(face_ids, list)
                or not face_ids
                or not all(isinstance(x, str) and bool(x.strip()) for x in face_ids)
                or len(set(face_ids)) != len(face_ids)
                or len(face_ids) != raw_fc
            ):
                self._handle_owner_absent_locked(mono)
                return False

            # Owner presence is valid if owner_face_id is in face_ids
            if self._state.owner_face_id in face_ids:
                self._state.owner_present = True
                self._state.owner_missing_since_mono = None
                self._state.last_face_seen_at = wall
                return True
            else:
                self._handle_owner_absent_locked(mono)
                return False

    def _handle_owner_absent_locked(self, now_mono: float) -> None:
        if self._state is None:
            return
        self._state.owner_present = False
        if self._state.owner_missing_since_mono is None:
            self._state.owner_missing_since_mono = now_mono

    def is_owner_present(self, now_mono: Optional[float] = None) -> bool:
        mono = now_mono if now_mono is not None else time.monotonic()
        with self._lock:
            if self._state is None or not self._state.conversation_active:
                return False
            if getattr(self._state, "epoch_retired", False):
                return False
            if self._state.last_vision_packet_mono is not None:
                if mono - self._state.last_vision_packet_mono > 2.0:
                    return False
            return bool(self._state.owner_present)

    def try_expire_owner_absence(
        self,
        timeout: float = 45.0,
        reason: str = "owner_absence_timeout_45s",
        now_mono: Optional[float] = None,
    ) -> Optional[str]:
        """Atomically re-check expiration and end session under lock to prevent close race."""
        with self._lock:
            if not self.is_owner_absent_expired(timeout=timeout, now_mono=now_mono):
                return None
            ended_id = self._state.session_id if self._state else self.last_ended_session_id
            self._end_locked(reason)
            return ended_id

    def is_owner_absent_expired(
        self, timeout: float = 45.0, now_mono: Optional[float] = None
    ) -> bool:
        """Central authority: ownerless idle policy; owner-bound absence policy."""
        mono = now_mono if now_mono is not None else time.monotonic()
        with self._lock:
            if self._navigation_frozen:
                return False
            if self._state is None or not self._state.conversation_active:
                return False

            if not self._state.owner_bound:
                return self._is_ownerless_idle_expired_locked(mono, timeout)

            # Check packet stream freshness
            if self._state.last_vision_packet_mono is not None:
                if mono - self._state.last_vision_packet_mono > 2.0:
                    self._state.owner_present = False
                    if self._state.owner_missing_since_mono is None:
                        self._state.owner_missing_since_mono = self._state.last_vision_packet_mono + 2.0
            elif self._state.owner_missing_since_mono is None:
                self._state.owner_present = False
                self._state.owner_missing_since_mono = self._state.started_at_mono

            if self._state.owner_missing_since_mono is None:
                return False

            return (mono - self._state.owner_missing_since_mono) >= float(timeout)

    def get_owner_presence_info(self) -> Dict[str, Any]:
        with self._lock:
            if self._state is None or not self._state.conversation_active:
                return {
                    "session_id": None,
                    "session_face_present": False,
                    "owner_bound": False,
                    "owner_missing_since_mono": None,
                }
            return {
                "session_id": self._state.session_id,
                "session_face_present": self.is_owner_present(),
                "owner_bound": self._state.owner_bound,
                "owner_missing_since_mono": self._state.owner_missing_since_mono,
            }

    def add_message(self, role: str, content: str) -> None:
        if role not in {"user", "assistant"} or not content:
            return
        with self._lock:
            state = self.ensure_session()
            entry = {"role": role, "content": content.strip(), "timestamp": time.time()}
            state.session_transcript.append(entry)
            state.message_history.append(entry)
            if len(state.message_history) > self.max_messages:
                del state.message_history[:-self.max_messages]
            state.touch()
            if not state.owner_bound:
                self._refresh_ownerless_idle_locked()

    def get_transcript(self) -> List[Dict[str, Any]]:
        with self._lock:
            if self._state is None or not self._state.conversation_active:
                return []
            return deepcopy(self._state.session_transcript)

    def is_expired(self, now: Optional[float] = None, now_mono: Optional[float] = None) -> bool:
        """Legacy idle timeout; ownerless sessions use monotonic idle policy."""
        with self._lock:
            if self._navigation_frozen:
                return False
            if self._state is None or not self._state.conversation_active:
                return False
            if not self._state.owner_bound:
                mono = now_mono if now_mono is not None else time.monotonic()
                return self._is_ownerless_idle_expired_locked(mono)
            current_time = now if now is not None else time.time()
            return current_time - self._state.last_activity_at >= self.idle_timeout
