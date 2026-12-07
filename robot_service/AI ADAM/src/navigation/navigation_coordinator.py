"""Unified Session + Navigation Coordinator for ADAM Robot.

Orchestrates:
1. T0/T1 Intent Routing (`NavigationIntentRouter`) before RAG `process_question()`.
2. `CANCELING` handshake & deferred goal dispatch so cancelling an active goal and
   starting a replacement/resumed/homing goal never collides with bridge `BUSY`.
3. In-motion waiting queue (`MissionQueue`, `MAX_QUEUE_SIZE = 5`) with `3B` short
   TTS confirmation rate-limited to `1` spoken ack per `3.0s` + Tablet subtitle,
   and strict filtering of standalone thanks/farewell/stop phrases.
4. Freeze of the `45s` conversation owner-absence timer ONLY during in-session
   `GUIDING_*` and `ARRIVED_REACQUIRE`, plus `FaceIdentity` owner face-template
   pinning (`120s` lease renewed every `30s`) with `pin_status` verification.
5. `45s` `ARRIVED_REACQUIRE` window at room arrival (facing user after `180°` turn),
   fresh-packet Stranger Guard, lock-safe explicit-confirmation owner rebind when
   `vision_epoch` restarted or pin was rejected, 1-per-tick non-blocking `QA` FIFO
   drain, and owner confirmation (`30s` TTL) before chaining queued/inferred `NAV`.
6. Autonomous post-session return to `home` (`[8.0, 10.5, 3.14159]`) with single
   retry on failure, emergency `"Dừng lại"` -> `HOMING_PAUSED`, and instant wake
   preemption (`"Adam ơi"` / Tablet `wake_up`), using thread-safe queued Tablet actions.
"""

from __future__ import annotations

from dataclasses import dataclass
import queue
import time
from typing import Any, Callable, Optional
import uuid

from .intent_router import IntentKind, IntentRouteResult, NavigationIntentRouter
from .mission_queue import MissionQueue, QueuedItem
from .mqtt_nav_client import MqttNavClient
from .room_registry import RoomEntry, RoomRegistry, fold_tokens
from .session_mode_policy import NavMode, SessionModePolicy
from .tablet_nav_adapter import TabletNavAdapter


@dataclass
class ActiveNavGoal:
    goal_id: str
    session_id: str
    room: RoomEntry
    mode: str  # "guide" | "homing"
    dispatched_at_mono: float
    accepted: bool = False
    distance_remaining_m: Optional[float] = None
    eta_s: Optional[float] = None
    cancel_requested: bool = False
    cancel_sent_at_mono: Optional[float] = None
    busy_retries: int = 0


@dataclass
class DeferredGoalSpec:
    mode: str  # "guide" | "homing"
    room: RoomEntry
    announce: bool
    not_before_mono: float = 0.0
    busy_retries: int = 0


class NavigationCoordinator:
    """Single-threaded state machine driven by `RobotBackendService.step_run_loop()`."""

    PIN_LEASE_SECONDS = 120.0
    PIN_RENEW_INTERVAL_S = 30.0
    PIN_ACK_RETRY_S = 2.0
    HOMING_RETRY_DELAY_S = 10.0
    CANCEL_ACK_TIMEOUT_S = 5.0
    CONFIRMATION_TTL_S = 30.0
    BUSY_BACKOFF_S = 0.5
    MAX_BUSY_RETRIES = 4

    _TABLET_HANDLED_ACTIONS = frozenset(
        {"nav_stop", "nav_resume", "nav_cancel", "nav_confirm", "nav_deny", "go_home"}
    )

    def __init__(
        self,
        *,
        registry: RoomRegistry,
        mqtt_client: MqttNavClient,
        session_manager: Any,
        camera_server_mod: Any,
        ws_server: Any,
        speak_fn: Callable[[str], None],
        execute_qa_fn: Callable[[Any], None],
        end_session_fn: Callable[[str], None],
        policy: Optional[SessionModePolicy] = None,
        queue_max_size: int = 5,
        clock_mono: Callable[[], float] = time.monotonic,
        clock_wall: Callable[[], float] = time.time,
    ) -> None:
        self.registry = registry
        self.mqtt_client = mqtt_client
        self.session_manager = session_manager
        self.camera_server = camera_server_mod
        self.tablet = TabletNavAdapter(ws_server)
        self._speak = speak_fn
        self._execute_qa = execute_qa_fn
        self._end_session = end_session_fn
        self.policy = policy or SessionModePolicy(reacquire_window_s=45.0)
        self.mission_queue = MissionQueue(max_size=queue_max_size)
        self.router = NavigationIntentRouter(registry)
        self._clock = clock_mono
        self._wall_clock = clock_wall

        self.mode: NavMode = NavMode.IDLE
        self.active_goal: Optional[ActiveNavGoal] = None
        self._deferred_goal: Optional[DeferredGoalSpec] = None
        self._pending_pause_speech: Optional[str] = None

        self._paused_room: Optional[RoomEntry] = None
        self._paused_since_mono: Optional[float] = None
        self._reacquire_started_mono: Optional[float] = None
        self._draining_arrival_queue: bool = False

        self._pending_confirmation_room: Optional[RoomEntry] = None
        self._pending_confirmation_from_queue: bool = False
        self._pending_confirmation_expires_mono: Optional[float] = None

        self._awaiting_rebind_confirm: bool = False
        self._rebind_confirm_expires_mono: Optional[float] = None

        self._pinned_face_id: Optional[str] = None
        self._pinned_vision_epoch: Optional[str] = None
        self._pinned_session_id: Optional[str] = None
        self._last_pin_renew_mono: float = 0.0
        self._pin_sent_mono: float = 0.0
        self._pin_retry_done: bool = False
        self._owner_pin_status: str = "NONE"  # "NONE" | "PENDING" | "PINNED" | "REJECTED"

        self._last_reached_destination_id: str = "home"
        self._last_known_xy: Optional[tuple[float, float]] = (
            self.registry.home_pose[0],
            self.registry.home_pose[1],
        )
        self._homing_attempts: int = 0
        self._homing_retry_due_mono: Optional[float] = None

        self._tablet_action_queue: queue.Queue[tuple[str, dict[str, Any]]] = queue.Queue(
            maxsize=32
        )

    # ------------------------------------------------------------------
    # Lifecycle & Mode Synchronization
    # ------------------------------------------------------------------
    def start(self) -> None:
        self.mqtt_client.start()

    def on_session_started(self) -> None:
        """Preempt any homing/stuck state, unfreeze timers, and pin bound owner face."""
        now_mono = self._clock()
        self._homing_retry_due_mono = None
        self._homing_attempts = 0
        self._awaiting_rebind_confirm = False
        self._rebind_confirm_expires_mono = None
        self._clear_pending_confirmation()

        if self.mode in {
            NavMode.HOMING_ANNOUNCE,
            NavMode.HOMING,
            NavMode.HOMING_PAUSED,
            NavMode.HOMING_STUCK,
        }:
            if self._deferred_goal is not None and self._deferred_goal.mode == "homing":
                self._deferred_goal = None
            if self.active_goal is not None:
                self._request_cancel_active_goal(
                    reason="wake_preempt_homing",
                    now_mono=now_mono,
                    next_goal=None,
                )
            self._paused_room = None
            self._paused_since_mono = None
            self._set_mode(NavMode.ENGAGED)

        self._pin_owner_if_bound(now_mono)
        if self.mode == NavMode.IDLE:
            self._set_mode(NavMode.ENGAGED)

    def stop(self) -> None:
        self._deferred_goal = None
        self._homing_retry_due_mono = None
        if self.active_goal is not None and not self.active_goal.cancel_requested:
            self.mqtt_client.send_cancel(
                goal_id=self.active_goal.goal_id,
                session_id=self.active_goal.session_id,
                reason="backend_shutdown",
            )
            self.active_goal = None
        self._unpin_owner(purge=True)
        self.mqtt_client.stop()

    def _set_pending_confirmation(
        self,
        room: RoomEntry,
        *,
        from_queue: bool,
        now_mono: float,
    ) -> None:
        self._pending_confirmation_room = room
        self._pending_confirmation_from_queue = bool(from_queue)
        self._pending_confirmation_expires_mono = now_mono + self.CONFIRMATION_TTL_S

    def _clear_pending_confirmation(self) -> None:
        self._pending_confirmation_room = None
        self._pending_confirmation_from_queue = False
        self._pending_confirmation_expires_mono = None

    def _set_mode(self, new_mode: NavMode, *, degraded: bool = False) -> None:
        self.mode = new_mode
        frozen = self.policy.should_freeze_conversation_timer(new_mode)
        set_freeze = getattr(self.session_manager, "set_navigation_freeze", None)
        if callable(set_freeze):
            set_freeze(
                frozen,
                reset_on_unfreeze=(new_mode == NavMode.ENGAGED),
                now_mono=self._clock(),
                now_wall=self._wall_clock(),
            )

        nav_active = self.policy.is_navigation_active(new_mode)
        homing_active = new_mode in {
            NavMode.HOMING_ANNOUNCE,
            NavMode.HOMING,
            NavMode.HOMING_PAUSED,
        }
        set_nav = getattr(self.camera_server, "set_navigation_mode", None)
        if callable(set_nav):
            set_nav(nav_active, homing_active=homing_active)

        state = self.session_manager.get_state()
        sess_id = state.session_id if state is not None else None
        goal_ref = self.active_goal.room if self.active_goal else (
            self._deferred_goal.room if self._deferred_goal else self._paused_room
        )
        dest_id = goal_ref.key if goal_ref else ""
        dest_name = goal_ref.display_name if goal_ref else ""
        self.tablet.broadcast_navigation_state(
            mode=new_mode.value,
            session_id=sess_id,
            destination_id=dest_id,
            destination_name=dest_name,
            distance_remaining_m=(
                self.active_goal.distance_remaining_m if self.active_goal else None
            ),
            eta_s=(self.active_goal.eta_s if self.active_goal else None),
            queue_preview=self.mission_queue.snapshot_preview(),
            awaiting_confirmation=(
                self._pending_confirmation_room is not None or self._awaiting_rebind_confirm
            ),
            degraded=degraded,
        )

    @property
    def is_navigation_busy(self) -> bool:
        """Used by `step_run_loop` to prevent SLEEPY/WELCOMING idle expressions during motion."""
        return self.policy.is_navigation_active(self.mode) or self._draining_arrival_queue

    # ------------------------------------------------------------------
    # Owner Face-Template Pinning & Pin Status Verification
    # ------------------------------------------------------------------
    def _pin_owner_if_bound(self, now_mono: float) -> None:
        state = self.session_manager.get_state()
        if (
            state is None
            or not getattr(state, "owner_bound", False)
            or not getattr(state, "owner_face_id", None)
            or not getattr(state, "vision_epoch", None)
        ):
            self._owner_pin_status = "NONE"
            return
        self._pinned_face_id = str(state.owner_face_id)
        self._pinned_vision_epoch = str(state.vision_epoch)
        self._pinned_session_id = str(state.session_id)
        self._last_pin_renew_mono = now_mono
        self._pin_sent_mono = now_mono
        self._pin_retry_done = False
        self._owner_pin_status = "PENDING"
        self.mqtt_client.send_identity_pin(
            action="pin",
            face_id=self._pinned_face_id,
            vision_epoch=self._pinned_vision_epoch,
            session_id=self._pinned_session_id,
            lease_s=self.PIN_LEASE_SECONDS,
        )

    def _process_pin_status_events(self, now_mono: float) -> None:
        for evt in self.mqtt_client.drain_pin_statuses():
            # Pi 5 `FaceIdentity.handle_pin_command` emits `"state"` (accept `"status"` as fallback)
            st = str(evt.get("state") or evt.get("status") or "").upper()
            fid = str(evt.get("face_id") or "")
            if self._pinned_face_id and fid and fid != self._pinned_face_id:
                continue
            if st in {"PINNED", "RENEWED"}:
                self._owner_pin_status = "PINNED"
            elif st == "REJECTED":
                self._owner_pin_status = "REJECTED"
                # If stationary right now and a fresh single face is visible, refresh owner binding
                if self.mode == NavMode.ENGAGED:
                    fresh = self._get_fresh_single_face_snapshot(now_mono, self._wall_clock())
                    if fresh is not None and self.session_manager.rebind_owner_after_epoch_restart(
                        fresh,
                        now_mono=now_mono,
                        now_wall=self._wall_clock(),
                        allow_pin_fallback=True,
                    ):
                        self._pin_owner_if_bound(now_mono)

        if (
            self._owner_pin_status == "PENDING"
            and self._pinned_face_id
            and not self._pin_retry_done
            and (now_mono - self._pin_sent_mono) >= self.PIN_ACK_RETRY_S
        ):
            self._pin_retry_done = True
            self.mqtt_client.send_identity_pin(
                action="pin",
                face_id=self._pinned_face_id,
                vision_epoch=self._pinned_vision_epoch or "",
                session_id=self._pinned_session_id or "",
                lease_s=self.PIN_LEASE_SECONDS,
            )

    def _maybe_renew_owner_pin(self, now_mono: float) -> None:
        if not self._pinned_face_id or not self._pinned_vision_epoch:
            return
        if (now_mono - self._last_pin_renew_mono) < self.PIN_RENEW_INTERVAL_S:
            return
        self._last_pin_renew_mono = now_mono
        action = "renew" if self._owner_pin_status == "PINNED" else "pin"
        self.mqtt_client.send_identity_pin(
            action=action,
            face_id=self._pinned_face_id,
            vision_epoch=self._pinned_vision_epoch,
            session_id=self._pinned_session_id or "",
            lease_s=self.PIN_LEASE_SECONDS,
        )

    def _unpin_owner(self, *, purge: bool = False) -> None:
        if not self._pinned_face_id:
            self._owner_pin_status = "NONE"
            return
        self.mqtt_client.send_identity_pin(
            action="unpin",
            face_id=self._pinned_face_id,
            vision_epoch=self._pinned_vision_epoch or "",
            session_id=self._pinned_session_id or "",
            purge=purge,
        )
        self._pinned_face_id = None
        self._pinned_vision_epoch = None
        self._pinned_session_id = None
        self._owner_pin_status = "NONE"

    # ------------------------------------------------------------------
    # Goal Dispatch & Cancel-Before-Next-Goal Handshake (`CANCELING`)
    # ------------------------------------------------------------------
    def _request_cancel_active_goal(
        self,
        *,
        reason: str,
        now_mono: float,
        next_goal: Optional[DeferredGoalSpec] = None,
        pause_speech: Optional[str] = None,
    ) -> None:
        self._deferred_goal = next_goal
        if pause_speech:
            self._pending_pause_speech = pause_speech
            self.tablet.show_subtitle("⏸️ Adam đang giảm tốc dừng lại...", color="#00F3FF")
        if self.active_goal is None:
            if self._pending_pause_speech:
                msg = self._pending_pause_speech
                self._pending_pause_speech = None
                self._speak(msg)
            return
        if not self.active_goal.cancel_requested:
            self.active_goal.cancel_requested = True
            self.active_goal.cancel_sent_at_mono = now_mono
            self.mqtt_client.send_cancel(
                goal_id=self.active_goal.goal_id,
                session_id=self.active_goal.session_id,
                reason=reason,
            )

    def _dispatch_guide_goal(
        self,
        room: RoomEntry,
        *,
        announce: bool = True,
        busy_retries: int = 0,
    ) -> bool:
        now_mono = self._clock()
        self._clear_pending_confirmation()
        self._paused_room = None
        self._paused_since_mono = None
        self._homing_retry_due_mono = None
        self._draining_arrival_queue = False
        self._awaiting_rebind_confirm = False

        # If a previous goal is still active/canceling on the bridge, defer until terminal status!
        if self.active_goal is not None:
            spec = DeferredGoalSpec(
                mode="guide",
                room=room,
                announce=announce,
                not_before_mono=now_mono,
                busy_retries=busy_retries,
            )
            self._request_cancel_active_goal(
                reason="preempt_for_new_guide_goal",
                now_mono=now_mono,
                next_goal=spec,
            )
            self._set_mode(NavMode.GUIDING_DEPARTING)
            return True

        state = self.session_manager.ensure_session()
        if self._owner_pin_status == "NONE":
            self._pin_owner_if_bound(now_mono)

        # Mark robot as having departed previous station immediately (`None` -> mid-corridor)
        self._last_known_xy = None
        self._last_reached_destination_id = ""

        goal_id = f"nav_{room.key}_{uuid.uuid4().hex[:8]}"
        self.active_goal = ActiveNavGoal(
            goal_id=goal_id,
            session_id=state.session_id,
            room=room,
            mode="guide",
            dispatched_at_mono=now_mono,
            busy_retries=busy_retries,
        )
        self._set_mode(NavMode.GUIDING_DEPARTING)

        if announce:
            self._speak(
                f"Dạ em sẽ dẫn anh/chị đến {room.display_name}. Anh/chị đi theo sau em nhé ạ!"
            )

        ok, _ = self.mqtt_client.send_goal(
            goal_id=goal_id,
            session_id=state.session_id,
            destination_id=room.key,
            map_id=self.registry.map_id,
            mode="guide",
            orientation_policy="face_user_180",
        )
        if not ok:
            self.active_goal = None
            self._set_mode(NavMode.ENGAGED)
            self._speak(
                "Dạ kết nối bộ điều khiển di chuyển đang tạm gián đoạn, anh/chị thử lại sau ít giây nhé ạ."
            )
            return False

        self._set_mode(NavMode.GUIDING_MOVING)
        return True

    def is_manual_control_mode(self) -> bool:
        """Return True when the robot Dashboard is currently in MANUAL (teleop) mode."""
        getter = getattr(self.mqtt_client, "get_control_mode", None)
        if not callable(getter):
            return False
        try:
            return str(getter() or "").strip().upper() == "MANUAL"
        except Exception:
            return False

    def _refuse_navigation_in_manual_mode(self, q_text: str = "") -> None:
        msg = (
            "Dạ em xin lỗi anh/chị ạ, hiện tại em tạm thời chưa thể dẫn đường giúp "
            "anh/chị được, anh/chị vui lòng thử lại sau nhé ạ. Trong lúc này, em vẫn "
            "rất sẵn lòng hỗ trợ giải đáp các câu hỏi khác về Khoa Công nghệ Cơ khí cho anh/chị ạ!"
        )
        self._set_mode(NavMode.ENGAGED)
        self._speak(msg)
        if q_text:
            self.session_manager.add_message("user", q_text)
        self.session_manager.add_message("assistant", msg)

    def _dispatch_homing_goal(
        self,
        *,
        announce: bool = True,
        busy_retries: int = 0,
    ) -> bool:
        if self.is_manual_control_mode():
            return False
        home_room = self.registry.get_by_key("home")
        if home_room is None:
            return False
        now_mono = self._clock()
        self._homing_retry_due_mono = None

        if self.active_goal is not None:
            spec = DeferredGoalSpec(
                mode="homing",
                room=home_room,
                announce=announce,
                not_before_mono=now_mono,
                busy_retries=busy_retries,
            )
            self._request_cancel_active_goal(
                reason="preempt_for_homing",
                now_mono=now_mono,
                next_goal=spec,
            )
            self._set_mode(NavMode.HOMING_ANNOUNCE)
            return True

        if busy_retries == 0:
            self._homing_attempts += 1

        if announce:
            self._set_mode(NavMode.HOMING_ANNOUNCE)
            self._speak("Dạ phiên hỗ trợ đã kết thúc, em xin phép tự quay về trạm trực ạ.")

        self._last_reached_destination_id = ""
        goal_id = f"homing_{uuid.uuid4().hex[:8]}"
        self.active_goal = ActiveNavGoal(
            goal_id=goal_id,
            session_id="__homing__",
            room=home_room,
            mode="homing",
            dispatched_at_mono=now_mono,
            busy_retries=busy_retries,
        )
        ok, _ = self.mqtt_client.send_goal(
            goal_id=goal_id,
            session_id="__homing__",
            destination_id="home",
            map_id=self.registry.map_id,
            mode="homing",
            orientation_policy="waypoint_default",
        )
        if not ok:
            self.active_goal = None
            self._set_mode(NavMode.HOMING_STUCK)
            return False

        self._set_mode(NavMode.HOMING)
        return True

    def _maybe_dispatch_deferred_goal(self, now_mono: float) -> None:
        if self.active_goal is not None or self._deferred_goal is None:
            return
        if now_mono < self._deferred_goal.not_before_mono:
            return
        spec = self._deferred_goal
        self._deferred_goal = None
        if spec.mode == "homing":
            self._dispatch_homing_goal(announce=spec.announce, busy_retries=spec.busy_retries)
        else:
            self._dispatch_guide_goal(
                spec.room, announce=spec.announce, busy_retries=spec.busy_retries
            )

    # ------------------------------------------------------------------
    # Fresh Vision Snapshot & Arrival Owner Verification
    # ------------------------------------------------------------------
    @staticmethod
    def _extract_query_text(query: Any) -> str:
        if isinstance(query, dict):
            return str(
                query.get("text")
                or query.get("normalized_query")
                or query.get("raw_stt")
                or ""
            ).strip()
        return str(query or "").strip()

    def _get_fresh_vision_snapshot(
        self, now_mono: float, now_wall: float
    ) -> Optional[dict[str, Any]]:
        snap_fn = getattr(self.camera_server, "get_vision_snapshot", None)
        if not callable(snap_fn):
            return None
        snap = snap_fn()
        if not isinstance(snap, dict):
            return None
        pkt_mono = snap.get("last_packet_mono")
        cap_ms = snap.get("captured_at_ms")
        if (
            pkt_mono is None
            or isinstance(pkt_mono, bool)
            or not isinstance(pkt_mono, (int, float))
            or float(pkt_mono) <= 0.0
            or abs(now_mono - float(pkt_mono)) > 2.0
        ):
            return None
        if (
            cap_ms is None
            or isinstance(cap_ms, bool)
            or not isinstance(cap_ms, (int, float))
            or abs(int(now_wall * 1000) - int(cap_ms)) > 2000
        ):
            return None
        return snap

    def _get_fresh_single_face_snapshot(
        self, now_mono: float, now_wall: float
    ) -> Optional[dict[str, Any]]:
        snap = self._get_fresh_vision_snapshot(now_mono, now_wall)
        if snap is None:
            return None
        face_ids = snap.get("face_ids")
        if (
            snap.get("face_detected") is True
            and snap.get("identity_status") == "ok"
            and snap.get("face_count") == 1
            and isinstance(face_ids, list)
            and len(face_ids) == 1
            and isinstance(face_ids[0], str)
            and bool(face_ids[0].strip())
        ):
            return snap
        return None

    def _is_stranger_at_arrival(self, now_mono: float, now_wall: float) -> bool:
        """True if a fresh frame at arrival shows faces and NONE match the pinned owner."""
        state = self.session_manager.get_state()
        if state is None or not getattr(state, "owner_bound", False):
            return False
        if getattr(state, "epoch_retired", False) or self._owner_pin_status != "PINNED":
            return False
        snap = self._get_fresh_vision_snapshot(now_mono, now_wall)
        if snap is None:
            return False
        if snap.get("face_detected") is not True or snap.get("identity_status") != "ok":
            return False
        face_ids = snap.get("face_ids") or []
        return bool(face_ids) and (state.owner_face_id not in face_ids)

    def _is_owner_verified_passively(self, now_mono: float) -> bool:
        state = self.session_manager.get_state()
        if state is None:
            return False
        if not getattr(state, "owner_bound", False):
            return True
        return bool(self.session_manager.is_owner_present(now_mono=now_mono))

    def _needs_degraded_rebind(self) -> bool:
        state = self.session_manager.get_state()
        if state is None or not getattr(state, "owner_bound", False):
            return False
        return bool(getattr(state, "epoch_retired", False)) or (
            self._owner_pin_status != "PINNED"
        )

    # ------------------------------------------------------------------
    # Utterance Interception (Called BEFORE `process_question()`)
    # ------------------------------------------------------------------
    def handle_utterance(self, query: Any) -> bool:
        """Intercept voice/text query on `run_loop` thread.

        Returns True if handled by NavigationCoordinator, or False if caller should
        proceed with standard RAG `process_question(query)`.
        """
        now_mono = self._clock()
        now_wall = self._wall_clock()
        q_text = self._extract_query_text(query)
        if not q_text:
            return False

        # Expire stale pending confirmations (> 30s TTL)
        if (
            self._pending_confirmation_expires_mono is not None
            and now_mono >= self._pending_confirmation_expires_mono
        ):
            self._clear_pending_confirmation()
        if (
            self._rebind_confirm_expires_mono is not None
            and now_mono >= self._rebind_confirm_expires_mono
        ):
            self._awaiting_rebind_confirm = False
            self._rebind_confirm_expires_mono = None

        # 1. Homing / Homing-Paused / Homing-Stuck handling
        if self.mode in {
            NavMode.HOMING_ANNOUNCE,
            NavMode.HOMING,
            NavMode.HOMING_PAUSED,
            NavMode.HOMING_STUCK,
        }:
            with self.camera_server.STATE_LOCK:
                conv_active = bool(self.camera_server.STATE.get("conversation_active", False))
            if not conv_active:
                homing_route = self.router.route(
                    q_text,
                    nav_mode=self.mode,
                    awaiting_confirmation=False,
                    now_mono=now_mono,
                )
                if homing_route.kind == IntentKind.CONTROL_NOOP:
                    return True
                if homing_route.kind == IntentKind.CONTROL_PAUSE:
                    self._homing_retry_due_mono = None
                    if self._deferred_goal is not None and self._deferred_goal.mode == "homing":
                        self._deferred_goal = None
                    if self.mode in {NavMode.HOMING_ANNOUNCE, NavMode.HOMING}:
                        self._paused_room = self.registry.get_by_key("home")
                        self._paused_since_mono = now_mono
                        self._set_mode(NavMode.HOMING_PAUSED)
                        self._request_cancel_active_goal(
                            reason="homing_emergency_pause",
                            now_mono=now_mono,
                            next_goal=None,
                            pause_speech="Dạ em đã tạm dừng. Nếu anh/chị cần hỗ trợ hãy gọi Adam ơi nhé ạ.",
                        )
                    else:
                        self._speak("Dạ em đang tạm dừng tại chỗ rồi ạ.")
                    return True
                if homing_route.kind == IntentKind.CONTROL_RESUME and self.mode == NavMode.HOMING_PAUSED:
                    self._homing_retry_due_mono = None
                    self._paused_room = None
                    self._paused_since_mono = None
                    self._dispatch_homing_goal(announce=False)
                    return True
                # Ignore any other unauthenticated speech while homing without an active session
                return True

            # Active session woke ADAM during homing -> preempt homing cleanly!
            self._homing_retry_due_mono = None
            self._homing_attempts = 0
            if self._deferred_goal is not None and self._deferred_goal.mode == "homing":
                self._deferred_goal = None
            if self.active_goal is not None:
                self._request_cancel_active_goal(
                    reason="wake_preempt_homing",
                    now_mono=now_mono,
                    next_goal=None,
                )
            self._paused_room = None
            self._paused_since_mono = None
            self._set_mode(NavMode.ENGAGED)
            if q_text in {"__greeting__", "__clarify__"}:
                return False

        if q_text in {"__greeting__", "__clarify__"}:
            return False

        # 2. Arrival Reacquire Gate (Strict Stranger Guard + Fresh Rebind Confirmation)
        if self.mode == NavMode.ARRIVED_REACQUIRE:
            # Always allow T0 emergency pause first
            if self.router.is_emergency_stop_phrase(q_text):
                self._speak("Dạ em đang đứng yên tại chỗ rồi ạ.")
                return True

            if self._is_owner_verified_passively(now_mono):
                self._begin_arrival_reacquire_completion(now_mono)
            else:
                if self._is_stranger_at_arrival(now_mono, now_wall):
                    self._speak("Dạ anh/chị đợi em một chút nhé, em đang phục vụ khách hiện tại ạ.")
                    return True

                if self._needs_degraded_rebind():
                    fresh_single = self._get_fresh_single_face_snapshot(now_mono, now_wall)
                    ft_rebind = fold_tokens(q_text)
                    padded_rebind = f" {ft_rebind} "
                    if self._awaiting_rebind_confirm:
                        if any(f" {d} " in padded_rebind for d in ("khong", "khong phai", "nham roi")):
                            self._awaiting_rebind_confirm = False
                            self._rebind_confirm_expires_mono = None
                            self._speak(
                                "Dạ cảm ơn anh/chị, em xin phép đợi khách đi cùng em thêm một chút ạ."
                            )
                            return True
                        if (
                            fresh_single is not None
                            and self.router.is_strict_confirm(q_text, ft_rebind, padded_rebind)
                            and self.session_manager.rebind_owner_after_epoch_restart(
                                fresh_single,
                                now_mono=now_mono,
                                now_wall=now_wall,
                                allow_pin_fallback=(self._owner_pin_status != "PINNED"),
                            )
                        ):
                            self._awaiting_rebind_confirm = False
                            self._rebind_confirm_expires_mono = None
                            self._pin_owner_if_bound(now_mono)
                            self._begin_arrival_reacquire_completion(now_mono)
                            return True
                    if fresh_single is not None:
                        self._awaiting_rebind_confirm = True
                        self._rebind_confirm_expires_mono = now_mono + self.CONFIRMATION_TTL_S
                        self._speak(
                            "Dạ phải anh/chị vừa đi cùng em tới đây không ạ? "
                            "Anh/chị nói 'đồng ý' hoặc 'đúng rồi' để em tiếp tục hỗ trợ nhé ạ."
                        )
                        return True

                # Block out-of-frame / unverified speakers from hijacking RAG or navigation!
                self._speak(
                    "Dạ anh/chị vui lòng bước ra phía trước camera giúp em để em xác nhận và tiếp tục hỗ trợ nhé ạ."
                )
                return True

        route: IntentRouteResult = self.router.route(
            q_text,
            nav_mode=self.mode,
            awaiting_confirmation=(self._pending_confirmation_room is not None),
            now_mono=now_mono,
        )

        # 3. T0 Controls
        if route.kind == IntentKind.CONTROL_NOOP:
            return True

        if route.kind == IntentKind.CONTROL_PAUSE:
            self._homing_retry_due_mono = None
            if self.mode in {NavMode.GUIDING_DEPARTING, NavMode.GUIDING_MOVING}:
                room_ref = (
                    self.active_goal.room
                    if self.active_goal is not None
                    else (self._deferred_goal.room if self._deferred_goal else self._paused_room)
                )
                self._paused_room = room_ref
                self._paused_since_mono = now_mono
                self._set_mode(NavMode.GUIDING_PAUSED)
                self._request_cancel_active_goal(
                    reason="user_pause",
                    now_mono=now_mono,
                    next_goal=None,
                    pause_speech="Dạ em đã tạm dừng. Khi nào đi tiếp anh/chị bảo em đi tiếp nhé ạ.",
                )
                return True
            if self.mode in {NavMode.HOMING_ANNOUNCE, NavMode.HOMING}:
                self._paused_room = self.registry.get_by_key("home")
                self._paused_since_mono = now_mono
                self._set_mode(NavMode.HOMING_PAUSED)
                self._request_cancel_active_goal(
                    reason="homing_pause",
                    now_mono=now_mono,
                    next_goal=None,
                    pause_speech="Dạ em đã tạm dừng ạ.",
                )
                return True
            # Idempotent safe response in ENGAGED / GUIDING_PAUSED / ARRIVED_REACQUIRE / HOMING_PAUSED
            self._speak("Dạ em đang đứng yên tại chỗ rồi ạ. Anh/chị cần em hỗ trợ gì tiếp theo không ạ?")
            return True

        if route.kind == IntentKind.CONTROL_RESUME:
            self._homing_retry_due_mono = None
            if self.mode == NavMode.GUIDING_PAUSED and self._paused_room is not None:
                room = self._paused_room
                self._dispatch_guide_goal(room, announce=True)
                return True
            if self.mode == NavMode.HOMING_PAUSED:
                self._paused_room = None
                self._paused_since_mono = None
                self._dispatch_homing_goal(announce=False)
                return True

        if route.kind == IntentKind.CONTROL_CANCEL_NAV:
            self._homing_retry_due_mono = None
            if not self.session_manager.has_active_session():
                self._paused_room = self.registry.get_by_key("home")
                self._paused_since_mono = now_mono
                self._set_mode(NavMode.HOMING_PAUSED)
                self._request_cancel_active_goal(
                    reason="homing_cancel_mapped_to_pause",
                    now_mono=now_mono,
                    next_goal=None,
                    pause_speech="Dạ em đã tạm dừng ạ.",
                )
                return True
            self._paused_room = None
            self._paused_since_mono = None
            self._clear_pending_confirmation()
            self._request_cancel_active_goal(
                reason="user_cancel",
                now_mono=now_mono,
                next_goal=None,
            )
            self._set_mode(NavMode.ENGAGED)
            self._speak("Dạ em đã hủy lộ trình dẫn đường. Anh/chị cần em hỗ trợ gì thêm không ạ?")
            return True

        if route.kind == IntentKind.CONTROL_CONFIRM and self._pending_confirmation_room is not None:
            room = self._pending_confirmation_room
            from_queue = self._pending_confirmation_from_queue
            self._clear_pending_confirmation()
            if from_queue:
                self.mission_queue.pop_next_nav()
            if self.is_manual_control_mode():
                self._refuse_navigation_in_manual_mode(q_text)
                return True
            if room.key == "home":
                self._end_session("user_requested_go_home")
                self.on_session_ended(reason="user_requested_go_home")
                return True
            self._dispatch_guide_goal(room, announce=True)
            return True

        if route.kind == IntentKind.CONTROL_DENY and self._pending_confirmation_room is not None:
            from_queue = self._pending_confirmation_from_queue
            self._clear_pending_confirmation()
            if from_queue:
                self.mission_queue.pop_next_nav()
                next_nav = self.mission_queue.peek_next_nav()
                if next_nav is not None:
                    cand_room = self.registry.get_by_key(next_nav.destination_id)
                    if cand_room is not None:
                        self._set_pending_confirmation(cand_room, from_queue=True, now_mono=now_mono)
                        self._set_mode(NavMode.ENGAGED)
                        self._speak(
                            f"Dạ vậy còn {cand_room.display_name} trong hàng đợi, anh/chị có muốn đi tiếp không ạ?"
                        )
                        return True
            if self.mode not in {NavMode.GUIDING_DEPARTING, NavMode.GUIDING_MOVING, NavMode.GUIDING_PAUSED}:
                self._set_mode(NavMode.ENGAGED)
            self._speak("Dạ vâng ạ. Anh/chị cần hỏi thêm thông tin gì cứ nói với em nhé ạ.")
            return True

        # 4. Utterances spoken WHILE ADAM IS MOVING / PAUSED -> Enqueue (`MAX_QUEUE_SIZE = 5`) + Option 3B Ack
        if self.mode in {
            NavMode.GUIDING_DEPARTING,
            NavMode.GUIDING_MOVING,
            NavMode.GUIDING_PAUSED,
        }:
            if route.kind == IntentKind.POLITE_THANKS_IN_MOTION:
                self.tablet.show_subtitle(
                    "😊 Dạ không có gì ạ, anh/chị đi theo sau em nhé!", color="#00FF88"
                )
                if self.policy.allow_spoken_queue_ack(now_mono):
                    self._speak("Dạ không có gì ạ!")
                return True

            if route.kind == IntentKind.FAREWELL_DURING_NAV:
                # Pause safely and ask confirmation so an unverified corridor voice cannot
                # immediately destroy the owner's guiding session & queue!
                room_ref = (
                    self.active_goal.room
                    if self.active_goal is not None
                    else (self._deferred_goal.room if self._deferred_goal else self._paused_room)
                )
                self._paused_room = room_ref
                self._paused_since_mono = now_mono
                home_room = self.registry.get_by_key("home")
                if home_room is not None:
                    self._set_pending_confirmation(home_room, from_queue=False, now_mono=now_mono)
                self._set_mode(NavMode.GUIDING_PAUSED)
                self._request_cancel_active_goal(
                    reason="farewell_confirm_pause",
                    now_mono=now_mono,
                    next_goal=None,
                )
                self._speak(
                    "Dạ anh/chị muốn kết thúc phiên hỗ trợ và để em quay về trạm trực đúng không ạ?"
                )
                return True

            state = self.session_manager.ensure_session()
            if route.kind == IntentKind.REPLACE_NAV and route.room is not None:
                self._set_pending_confirmation(route.room, from_queue=False, now_mono=now_mono)
                self.tablet.broadcast_navigation_state(
                    mode=self.mode.value,
                    session_id=state.session_id,
                    destination_id=(self.active_goal.room.key if self.active_goal else ""),
                    destination_name=(self.active_goal.room.display_name if self.active_goal else ""),
                    queue_preview=self.mission_queue.snapshot_preview(),
                    awaiting_confirmation=True,
                )
                self._speak(
                    f"Dạ anh/chị muốn đổi lộ trình sang {route.room.display_name} ngay bây giờ đúng không ạ?"
                )
                return True

            if route.kind in {IntentKind.NAVIGATE, IntentKind.CONFIRM_NAVIGATION} and route.room is not None:
                active_dest = (
                    self.active_goal.room.key
                    if self.active_goal is not None
                    else (self._deferred_goal.room.key if self._deferred_goal else "")
                )
                outcome = self.mission_queue.enqueue_nav(
                    session_id=state.session_id,
                    destination_id=route.room.key,
                    destination_name=route.room.display_name,
                    raw_text=q_text,
                    active_destination_id=active_dest,
                    now_mono=now_mono,
                )
                self._acknowledge_enqueue(outcome, label=route.room.display_name, now_mono=now_mono)
                return True

            if route.kind == IntentKind.NON_NAVIGABLE_ROOM and route.room is not None:
                outcome = self.mission_queue.enqueue_qa(
                    session_id=state.session_id,
                    raw_query=q_text,
                    text=q_text,
                    now_mono=now_mono,
                )
                self._acknowledge_enqueue(outcome, label=q_text, now_mono=now_mono)
                return True

            # Never enqueue farewell/stop utterances into QA queue
            if self.router.is_farewell_or_stop_utterance(q_text):
                return True

            outcome = self.mission_queue.enqueue_qa(
                session_id=state.session_id,
                raw_query=query,
                text=q_text,
                now_mono=now_mono,
            )
            self._acknowledge_enqueue(outcome, label=q_text, now_mono=now_mono)
            return True

        # 5. Stationary / ENGAGED T1 Navigation Dispatch
        if route.kind == IntentKind.CONTROL_GO_HOME:
            if self.is_manual_control_mode():
                self._refuse_navigation_in_manual_mode(q_text)
                return True
            self._end_session("user_requested_go_home")
            self.on_session_ended(reason="user_requested_go_home")
            return True

        if route.kind in {IntentKind.NAVIGATE, IntentKind.REPLACE_NAV} and route.room is not None:
            if self.is_manual_control_mode():
                self._refuse_navigation_in_manual_mode(q_text)
                return True
            if route.room.key == "home":
                self._end_session("user_requested_go_home")
                self.on_session_ended(reason="user_requested_go_home")
                return True
            self._dispatch_guide_goal(route.room, announce=True)
            return True

        if route.kind in {IntentKind.CONFIRM_NAVIGATION, IntentKind.AMBIGUOUS_DIRECTION} and route.room is not None:
            if self.is_manual_control_mode():
                self._refuse_navigation_in_manual_mode(q_text)
                return True
            self._set_pending_confirmation(route.room, from_queue=False, now_mono=now_mono)
            self._set_mode(NavMode.ENGAGED)
            self._speak(route.clarification_prompt)
            self.session_manager.add_message("user", q_text)
            self.session_manager.add_message("assistant", route.clarification_prompt)
            return True

        if route.kind in {IntentKind.NON_NAVIGABLE_ROOM, IntentKind.CLARIFY_ROOM}:
            self._set_mode(NavMode.ENGAGED)
            self._speak(route.clarification_prompt)
            self.session_manager.add_message("user", q_text)
            self.session_manager.add_message("assistant", route.clarification_prompt)
            return True

        # Pure Q&A -> let `RobotBackendService.process_question(query)` run!
        if self.session_manager.has_active_session() and self.mode == NavMode.IDLE:
            self._set_mode(NavMode.ENGAGED)
        return False

    def _acknowledge_enqueue(self, outcome, *, label: str, now_mono: float) -> None:
        """Option 3B: Tablet subtitle + rate-limited (`<= 1.2s`, 1 per `3.0s`) spoken ack."""
        state = self.session_manager.get_state()
        sess_id = state.session_id if state else None
        goal_ref = self.active_goal.room if self.active_goal else (
            self._deferred_goal.room if self._deferred_goal else None
        )
        dest_id = goal_ref.key if goal_ref else ""
        dest_name = goal_ref.display_name if goal_ref else ""

        if not outcome.accepted and outcome.reason == "queue_full":
            msg = "Dạ hàng đợi 5 yêu cầu đã đầy, tới phòng xong anh/chị nói tiếp giúp em nhé ạ."
            self.tablet.show_subtitle(msg, color="#FFB300")
            if self.policy.allow_spoken_queue_ack(now_mono):
                self._speak(msg)
        elif outcome.reason == "duplicate":
            sub = f"📥 Yêu cầu đã có sẵn trong hàng đợi ({outcome.queue_size}/5)."
            self.tablet.show_subtitle(sub, color="#00F3FF")
        else:
            short_label = label if len(label) <= 42 else (label[:39] + "...")
            sub = f"📥 Đã lưu vào hàng đợi ({outcome.queue_size}/5): {short_label}"
            self.tablet.show_subtitle(sub, color="#00FF88")
            if self.policy.allow_spoken_queue_ack(now_mono):
                self._speak("Dạ em đã lưu vào hàng đợi ạ.")

        self.tablet.broadcast_navigation_state(
            mode=self.mode.value,
            session_id=sess_id,
            destination_id=dest_id,
            destination_name=dest_name,
            queue_preview=self.mission_queue.snapshot_preview(),
        )

    # ------------------------------------------------------------------
    # Thread-Safe Non-Blocking Tablet Touch Actions (WS Thread -> Run Loop)
    # ------------------------------------------------------------------
    def handle_tablet_action(self, action: str, data: Optional[dict] = None) -> bool:
        """Enqueue Tablet action without mutating state or blocking the WS asyncio loop."""
        act = (action or "").strip().lower()
        if act != "wake_up" and act not in self._TABLET_HANDLED_ACTIONS:
            return False
        payload = dict(data) if isinstance(data, dict) else {}
        try:
            self._tablet_action_queue.put_nowait((act, payload))
        except queue.Full:
            try:
                self._tablet_action_queue.get_nowait()
                self._tablet_action_queue.put_nowait((act, payload))
            except queue.Empty:
                pass
        return act in self._TABLET_HANDLED_ACTIONS

    def _drain_tablet_actions_on_loop(self, now_mono: float) -> None:
        while True:
            try:
                act, _data = self._tablet_action_queue.get_nowait()
            except queue.Empty:
                break
            if act == "wake_up":
                self._homing_retry_due_mono = None
                self._homing_attempts = 0
                if self.mode in {
                    NavMode.HOMING_ANNOUNCE,
                    NavMode.HOMING,
                    NavMode.HOMING_PAUSED,
                    NavMode.HOMING_STUCK,
                }:
                    if self._deferred_goal is not None and self._deferred_goal.mode == "homing":
                        self._deferred_goal = None
                    if self.active_goal is not None:
                        self._request_cancel_active_goal(
                            reason="tablet_wake_preempt",
                            now_mono=now_mono,
                            next_goal=None,
                        )
                    self._paused_room = None
                    self._paused_since_mono = None
                    self._set_mode(NavMode.ENGAGED)
            elif act == "nav_stop":
                self.handle_utterance("dừng lại")
            elif act == "nav_resume":
                self.handle_utterance("đi tiếp")
            elif act == "nav_cancel":
                self.handle_utterance("hủy dẫn đường")
            elif act == "nav_confirm":
                self.handle_utterance("đồng ý")
            elif act == "nav_deny":
                self.handle_utterance("không")
            elif act == "go_home":
                self._end_session("tablet_go_home")
                self.on_session_ended(reason="tablet_go_home")

    # ------------------------------------------------------------------
    # Periodic Tick (Called every `step_run_loop()` on Single Backend Thread)
    # ------------------------------------------------------------------
    def step(self) -> None:
        now_mono = self._clock()

        # 1. Drain queued Tablet actions on the single coordinator thread
        self._drain_tablet_actions_on_loop(now_mono)

        # 2. Drain MQTT status & pin_status events
        for status_evt in self.mqtt_client.drain_nav_statuses():
            self._handle_bridge_status(status_evt, now_mono)
        self._process_pin_status_events(now_mono)

        # 3. Check cancel-ack timeout fallback & dispatch any ready deferred goal
        if (
            self.active_goal is not None
            and self.active_goal.cancel_requested
            and self.active_goal.cancel_sent_at_mono is not None
            and (now_mono - self.active_goal.cancel_sent_at_mono) >= self.CANCEL_ACK_TIMEOUT_S
        ):
            stale_id = self.active_goal.goal_id
            self._handle_bridge_status(
                {"goal_id": stale_id, "state": "CANCELED", "reason": "cancel_ack_timeout"},
                now_mono,
            )
        self._maybe_dispatch_deferred_goal(now_mono)

        # 4. Drain buffered utterances captured by `camera_server` while busy/moving
        claim_nav_fn = getattr(self.camera_server, "claim_nav_utterances", None)
        if callable(claim_nav_fn):
            for nav_q in claim_nav_fn():
                handled = self.handle_utterance(nav_q)
                if not handled:
                    self._run_single_qa_with_busy_lease(nav_q)

        # 5. Expire stale pending confirmations (> 30s TTL)
        if (
            self._pending_confirmation_expires_mono is not None
            and now_mono >= self._pending_confirmation_expires_mono
        ):
            self._clear_pending_confirmation()
            if self.mode == NavMode.ENGAGED:
                self._set_mode(NavMode.ENGAGED)

        # 6. Renew owner face-template pin every 30s while session is active
        if self.session_manager.has_active_session():
            self._maybe_renew_owner_pin(now_mono)

        # 7. Check dynamic goal deadline (`max(180s, eta_s * 2.5 + 30s)`)
        if self.active_goal is not None and not self.active_goal.cancel_requested:
            deadline_s = self.policy.compute_goal_deadline(self.active_goal.eta_s)
            if (now_mono - self.active_goal.dispatched_at_mono) >= deadline_s:
                timed_out_goal = self.active_goal
                self.mqtt_client.send_cancel(
                    goal_id=timed_out_goal.goal_id,
                    session_id=timed_out_goal.session_id,
                    reason="goal_deadline_timeout",
                )
                self._handle_bridge_status(
                    {
                        "goal_id": timed_out_goal.goal_id,
                        "state": "FAILED",
                        "reason": "goal_deadline_timeout",
                    },
                    now_mono,
                )

        # 8. Check `ARRIVED_REACQUIRE` (`45.0s` unified window) or 1-per-tick arrival QA queue drain
        if self.mode == NavMode.ARRIVED_REACQUIRE and self._reacquire_started_mono is not None:
            if self._is_owner_verified_passively(now_mono):
                self._begin_arrival_reacquire_completion(now_mono)
            elif (now_mono - self._reacquire_started_mono) >= self.policy.reacquire_window_s:
                self._reacquire_started_mono = None
                self._awaiting_rebind_confirm = False
                self._rebind_confirm_expires_mono = None
                self.mission_queue.clear()
                self._end_session("arrived_reacquire_timeout_45s")
                self.on_session_ended(reason="arrived_reacquire_timeout_45s")
        elif self._draining_arrival_queue and self.mode == NavMode.ENGAGED:
            self._drain_one_arrival_queue_step(now_mono)

        # 10. Check `GUIDING_PAUSED` (`60.0s`) and `HOMING_PAUSED` (`45.0s`) timeouts
        if self.mode == NavMode.GUIDING_PAUSED and self._paused_since_mono is not None:
            if (now_mono - self._paused_since_mono) >= self.policy.guiding_pause_timeout_s:
                self._paused_room = None
                self._paused_since_mono = None
                self._reacquire_started_mono = now_mono
                self._set_mode(NavMode.ARRIVED_REACQUIRE)
                self._speak(
                    "Dạ em đã chờ tạm dừng khá lâu, anh/chị còn cần em dẫn đi tiếp không ạ?"
                )

        if self.mode == NavMode.HOMING_PAUSED and self._paused_since_mono is not None:
            if (now_mono - self._paused_since_mono) >= self.policy.homing_pause_timeout_s:
                self._paused_room = None
                self._paused_since_mono = None
                self._dispatch_homing_goal(announce=False)

        # 11. Check scheduled single retry for `HOMING` (only when NOT paused or engaged!)
        if self._homing_retry_due_mono is not None:
            if self.mode in {NavMode.ENGAGED, NavMode.HOMING_PAUSED, NavMode.GUIDING_MOVING, NavMode.GUIDING_PAUSED}:
                self._homing_retry_due_mono = None
            elif now_mono >= self._homing_retry_due_mono:
                self._homing_retry_due_mono = None
                self._dispatch_homing_goal(announce=False)

    def _handle_bridge_status(self, evt: dict[str, Any], now_mono: float) -> None:
        rxy = evt.get("robot_xy")
        if (
            isinstance(rxy, (list, tuple))
            and len(rxy) == 2
            and isinstance(rxy[0], (int, float))
            and isinstance(rxy[1], (int, float))
        ):
            self._last_known_xy = (float(rxy[0]), float(rxy[1]))

        goal_id = str(evt.get("goal_id") or "")
        state_str = str(evt.get("state") or "").upper()
        degraded = bool(evt.get("degraded", False))

        if self.active_goal is None or goal_id != self.active_goal.goal_id:
            return

        goal = self.active_goal
        if state_str in {"ACCEPTED", "RUNNING", "MOVING", "FEEDBACK", "CANCELING"}:
            goal.accepted = True
            if "distance_remaining_m" in evt:
                goal.distance_remaining_m = evt.get("distance_remaining_m")
            if "eta_s" in evt:
                goal.eta_s = evt.get("eta_s")
            if state_str in {"RUNNING", "MOVING", "FEEDBACK"} and not goal.cancel_requested:
                target_mode = NavMode.HOMING if goal.mode == "homing" else NavMode.GUIDING_MOVING
                self._set_mode(target_mode)
            return

        # Terminal states release `self.active_goal`!
        if state_str == "BUSY":
            self.active_goal = None
            retries = goal.busy_retries + 1
            if retries <= self.MAX_BUSY_RETRIES:
                self._deferred_goal = DeferredGoalSpec(
                    mode=goal.mode,
                    room=goal.room,
                    announce=False,
                    not_before_mono=now_mono + self.BUSY_BACKOFF_S,
                    busy_retries=retries,
                )
                return
            state_str = "REJECTED"

        if state_str == "CANCELED":
            self.active_goal = None
            if evt.get("reason") == "cancel_ack_timeout":
                self._pending_pause_speech = None
                self._speak(
                    "Dạ bộ điều khiển di chuyển đang phản hồi chậm, anh/chị giữ khoảng cách an toàn giúp em nhé ạ."
                )
            elif self._pending_pause_speech:
                msg = self._pending_pause_speech
                self._pending_pause_speech = None
                self._speak(msg)
            self._maybe_dispatch_deferred_goal(now_mono)
            return

        if state_str == "SUCCEEDED":
            self.active_goal = None
            self._pending_pause_speech = None
            if self._deferred_goal is not None:
                self._maybe_dispatch_deferred_goal(now_mono)
                return

            self._last_reached_destination_id = goal.room.key
            if self._last_known_xy is None and goal.room.pose is not None:
                self._last_known_xy = (goal.room.pose[0], goal.room.pose[1])

            if goal.mode == "homing":
                self._homing_attempts = 0
                self._last_known_xy = (self.registry.home_pose[0], self.registry.home_pose[1])
                self._set_mode(NavMode.IDLE)
                return

            # Guiding succeeded -> enter ARRIVED_REACQUIRE (`45.0s` window)
            self._reacquire_started_mono = now_mono
            self._set_mode(NavMode.ARRIVED_REACQUIRE, degraded=degraded)
            if degraded:
                self._speak(
                    f"Dạ em đã dẫn anh/chị tới {goal.room.display_name}. "
                    f"Phía sau hơi hẹp nên em xin phép dừng thẳng tại đây ạ."
                )
            else:
                self._speak(f"Dạ em đã dẫn anh/chị tới {goal.room.display_name} rồi ạ!")

            if self._is_owner_verified_passively(now_mono):
                self._begin_arrival_reacquire_completion(now_mono)
            return

        if state_str in {"ABORTED", "FAILED", "REJECTED"}:
            self.active_goal = None
            self._pending_pause_speech = None
            if self._deferred_goal is not None:
                self._maybe_dispatch_deferred_goal(now_mono)
                return

            if goal.mode == "homing":
                if self._homing_attempts < 2:
                    self._homing_retry_due_mono = now_mono + self.HOMING_RETRY_DELAY_S
                else:
                    self._set_mode(NavMode.HOMING_STUCK)
                    self.tablet.show_subtitle(
                        "⚠️ Lối về trạm trực đang vướng vật cản, Adam tạm dừng an toàn tại chỗ.",
                        color="#FFB300",
                    )
                return

            self._reacquire_started_mono = now_mono
            self._set_mode(NavMode.ARRIVED_REACQUIRE)
            if state_str == "REJECTED":
                self._speak(
                    f"Dạ lệnh di chuyển tới {goal.room.display_name} tạm thời chưa thực hiện được, anh/chị thử lại giúp em nhé ạ."
                )
            else:
                self._speak(
                    f"Dạ hành lang tới {goal.room.display_name} đang vướng vật cản nên em tạm dừng an toàn tại đây ạ."
                )
            if self._is_owner_verified_passively(now_mono):
                self._begin_arrival_reacquire_completion(now_mono)

    def _run_single_qa_with_busy_lease(self, raw_query: Any) -> None:
        state = self.session_manager.get_state()
        sid = state.session_id if state is not None else None
        held = False
        if sid is not None:
            held = bool(self.session_manager.begin_busy(expected_session_id=sid))
        try:
            self._execute_qa(raw_query)
        finally:
            if sid is not None and held:
                self.session_manager.end_busy(expected_session_id=sid)

    def _begin_arrival_reacquire_completion(self, now_mono: float) -> None:
        """Transition `ARRIVED_REACQUIRE -> ENGAGED`, reset 45s timer, and start step-by-step drain."""
        self._reacquire_started_mono = None
        self._awaiting_rebind_confirm = False
        self._rebind_confirm_expires_mono = None
        self._set_mode(NavMode.ENGAGED)
        self.session_manager.touch()
        self._draining_arrival_queue = True
        self._drain_one_arrival_queue_step(now_mono)

    def _drain_one_arrival_queue_step(self, now_mono: float) -> None:
        """Drain at most ONE queued `QA` item per `step()` tick, then prompt next `NAV`."""
        if not self.session_manager.has_active_session():
            self.mission_queue.clear()
            self._draining_arrival_queue = False
            return

        while True:
            qa_item: Optional[QueuedItem] = self.mission_queue.pop_next_qa()
            if qa_item is None:
                break
            # Filter out any farewell/thanks/stop phrase so it never kills session or wipes queued NAV!
            if self.router.is_farewell_or_stop_utterance(qa_item.text):
                continue
            route = self.router.route(qa_item.text, nav_mode=NavMode.ENGAGED, now_mono=now_mono)
            if route.kind == IntentKind.NON_NAVIGABLE_ROOM:
                self._speak(route.clarification_prompt)
                self.session_manager.add_message("user", qa_item.text)
                self.session_manager.add_message("assistant", route.clarification_prompt)
            else:
                self._run_single_qa_with_busy_lease(qa_item.raw_query)
            # Yield back to `step_run_loop()` if more QA items remain so T0/Tablet stay responsive!
            if self.mission_queue.has_pending_qa():
                return
            break

        self._draining_arrival_queue = False
        if not self.session_manager.has_active_session():
            return

        next_nav = self.mission_queue.peek_next_nav()
        if next_nav is not None:
            next_room = self.registry.get_by_key(next_nav.destination_id)
            if next_room is not None:
                self._set_pending_confirmation(next_room, from_queue=True, now_mono=now_mono)
                self._set_mode(NavMode.ENGAGED)
                self._speak(
                    f"Dạ tiếp theo trong hàng đợi là {next_room.display_name}. "
                    f"Anh/chị có muốn em dẫn đi tiếp luôn không ạ?"
                )

    # ------------------------------------------------------------------
    # Session End Hook -> Trigger Autonomous Return to Home
    # ------------------------------------------------------------------
    def on_session_ended(self, *, reason: str = "session_ended") -> None:
        """Clean up queue/pins and autonomously return to `home` if away (`> 0.5m`)."""
        now_mono = self._clock()
        self.mission_queue.clear()
        clear_nav_buf = getattr(self.camera_server, "clear_nav_utterances", None)
        if callable(clear_nav_buf):
            clear_nav_buf()
        self.router.clear_context()
        self._clear_pending_confirmation()
        self._awaiting_rebind_confirm = False
        self._rebind_confirm_expires_mono = None
        self._reacquire_started_mono = None
        self._draining_arrival_queue = False
        self._paused_room = None
        self._paused_since_mono = None
        self._pending_pause_speech = None
        self._homing_retry_due_mono = None
        self._unpin_owner(purge=True)

        home_xy = (self.registry.home_pose[0], self.registry.home_pose[1])
        away = self.policy.is_away_from_home(
            self._last_known_xy, home_xy, self._last_reached_destination_id
        )
        if self.active_goal is not None and self.active_goal.mode != "homing":
            away = True

        if away:
            self._homing_attempts = 0
            # `_dispatch_homing_goal` safely cancels any active guide goal via `DeferredGoalSpec`!
            self._dispatch_homing_goal(announce=True)
        else:
            if self.active_goal is not None and self.active_goal.mode != "homing":
                self._request_cancel_active_goal(reason=reason, now_mono=now_mono, next_goal=None)
            self._set_mode(NavMode.IDLE)
