"""Deterministic unit tests for `NavigationCoordinator`, `MissionQueue`,
cancel-before-next-goal (`CANCELING`) bridge handshake, 45s timer freeze,
owner face-template pinning + real Pi `pin_status["state"]` verification,
fresh Stranger Guard, degraded rebind confirmation (`"Đúng rồi"`),
1-per-tick `QA` drain (`has_pending_qa()`), `3B` queue ack,
accent-safe `"dùng"` / `"Dung"` / `"kết thúc"` handling, `BUSY` retry bound,
non-blocking Tablet action queue, and post-session autonomous `HOMING`.
"""

from __future__ import annotations

from pathlib import Path
import sys
import threading
from typing import Any, Optional

AI_ADAM_DIR = Path(__file__).resolve().parents[1]
ROS2_SCRIPTS_DIR = AI_ADAM_DIR.parent / "ROS2" / "scripts"
CV1_DIR = AI_ADAM_DIR.parent / "Computer_vision_1"
WAYPOINTS_YAML = (
    AI_ADAM_DIR.parent / "ROS2" / "src" / "adam_bringup" / "config" / "iuh_x03_waypoints.yaml"
)
for _p in (str(AI_ADAM_DIR), str(ROS2_SCRIPTS_DIR), str(CV1_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from adam_nav_bridge_core import NavBridgeCore
from src.conversation.session_manager import SessionManager
from src.navigation.mqtt_nav_client import MqttNavClient
from src.navigation.navigation_coordinator import NavigationCoordinator
from src.navigation.room_registry import RoomRegistry
from src.navigation.session_mode_policy import NavMode, SessionModePolicy

try:
    from face_identity import FaceIdentity as _RealFaceIdentity
except Exception:  # pragma: no cover - fallback only if cv2 missing
    _RealFaceIdentity = None


class FakeClock:
    def __init__(self, start_mono: float = 100.0, start_wall: float = 1_700_000_000.0) -> None:
        self.mono = start_mono
        self.wall = start_wall

    def advance(self, seconds: float) -> None:
        self.mono += seconds
        self.wall += seconds


class FakeCameraServer:
    def __init__(self) -> None:
        self.STATE_LOCK = threading.Lock()
        self.STATE: dict[str, Any] = {
            "conversation_active": False,
            "navigation_active": False,
            "homing_active": False,
        }
        self._vision_snapshot: dict[str, Any] = {
            "face_detected": False,
            "vision_epoch": "epoch_alpha",
            "identity_status": "unavailable",
            "face_count": 0,
            "face_ids": [],
            "captured_at_ms": None,
            "last_packet_mono": 0.0,
        }
        self._buffered: list[Any] = []

    def set_vision_snapshot(self, snap: dict[str, Any]) -> None:
        self._vision_snapshot = dict(snap)

    def get_vision_snapshot(self) -> dict[str, Any]:
        return dict(self._vision_snapshot)

    def set_navigation_mode(self, active: bool, homing_active: bool = False) -> None:
        with self.STATE_LOCK:
            self.STATE["navigation_active"] = bool(active)
            self.STATE["homing_active"] = bool(homing_active)

    def claim_nav_utterances(self) -> list[Any]:
        with self.STATE_LOCK:
            items = list(self._buffered)
            self._buffered.clear()
            return items

    def clear_nav_utterances(self) -> None:
        with self.STATE_LOCK:
            self._buffered.clear()


class FakeWsServer:
    def __init__(self) -> None:
        self.broadcasts: list[dict[str, Any]] = []
        self.subtitles: list[str] = []

    def broadcast_sync(self, payload: dict[str, Any]) -> None:
        self.broadcasts.append(dict(payload))

    def send_subtitle(self, text: str, **kwargs: Any) -> None:
        self.subtitles.append(text)


def _make_pin_responder(clock: FakeClock, initial_epoch: str = "epoch_alpha", seeded_faces: tuple[str, ...] = ("face_owner_1",)):
    """Create a real `FaceIdentity` (without camera hardware) or schema-identical Pi 5 pin responder."""
    if _RealFaceIdentity is not None:
        fi = _RealFaceIdentity.__new__(_RealFaceIdentity)
        fi.epoch = initial_epoch
        fi.recognizer = None
        fi.templates = {fid: ("dummy_tpl", clock.mono) for fid in seeded_faces}
        fi._lock = threading.RLock()
        fi._pinned_face_id = None
        fi._pinned_session_id = None
        fi._pinned_until_mono = None
        return fi, lambda pkt: fi.handle_pin_command(pkt, now=clock.mono)

    state = {"epoch": initial_epoch, "templates": set(seeded_faces), "pinned": None}

    def _fallback_handle(pkt: dict[str, Any]) -> dict[str, Any]:
        act = str(pkt.get("action") or "").lower()
        fid = str(pkt.get("face_id") or "")
        req_id = str(pkt.get("request_id") or "")
        if pkt.get("vision_epoch") != state["epoch"]:
            return {"request_id": req_id, "face_id": fid, "vision_epoch": state["epoch"], "state": "REJECTED", "reason": "epoch_mismatch"}
        if act == "pin":
            if fid not in state["templates"]:
                return {"request_id": req_id, "face_id": fid, "vision_epoch": state["epoch"], "state": "REJECTED", "reason": "face_id_not_found"}
            state["pinned"] = fid
            return {"request_id": req_id, "face_id": fid, "vision_epoch": state["epoch"], "state": "PINNED", "lease_s": float(pkt.get("lease_s", 120.0))}
        if act == "renew":
            if state["pinned"] != fid:
                return {"request_id": req_id, "face_id": fid, "vision_epoch": state["epoch"], "state": "REJECTED", "reason": "not_currently_pinned"}
            return {"request_id": req_id, "face_id": fid, "vision_epoch": state["epoch"], "state": "RENEWED", "lease_s": float(pkt.get("lease_s", 120.0))}
        state["pinned"] = None
        return {"request_id": req_id, "face_id": fid, "vision_epoch": state["epoch"], "state": "UNPINNED"}

    return state, _fallback_handle


def _build_harness(*, couple_real_bridge: bool = True, auto_ack_pin: bool = True):
    clock = FakeClock()
    registry = RoomRegistry.from_defaults()
    bridge = NavBridgeCore(WAYPOINTS_YAML)
    pin_obj, pin_handler = _make_pin_responder(clock)
    published: list[tuple[str, dict[str, Any]]] = []
    bridge_statuses: list[dict[str, Any]] = []
    mqtt_holder: dict[str, MqttNavClient] = {}

    def _pub(topic: str, payload: dict[str, Any]) -> bool:
        pkt = dict(payload)
        if "ts_ms" in pkt:
            pkt["ts_ms"] = int(clock.wall * 1000)
        published.append((topic, pkt))
        client = mqtt_holder.get("client")
        if client is None:
            return True
        now_ms = int(clock.wall * 1000)
        if couple_real_bridge and topic == "robot/navigation/goal":
            dec = bridge.handle_goal_command(pkt, now_ms=now_ms)
            if dec.status_payload is not None:
                bridge_statuses.append(dict(dec.status_payload))
                client.inject_nav_status(dec.status_payload)
        elif couple_real_bridge and topic == "robot/navigation/cancel":
            dec = bridge.handle_cancel_command(pkt, now_ms=now_ms)
            if dec.status_payload is not None:
                bridge_statuses.append(dict(dec.status_payload))
                client.inject_nav_status(dec.status_payload)
        elif auto_ack_pin and topic == "robot/vision/identity/pin":
            # Uses real Pi 5 `FaceIdentity.handle_pin_command` payload (`"state"`, NOT `"status"`)!
            resp = pin_handler(pkt)
            client.inject_pin_status(resp)
        return True

    mqtt_client = MqttNavClient(publish_override=_pub)
    mqtt_holder["client"] = mqtt_client
    mqtt_client.start()

    session_mgr = SessionManager(idle_timeout=45.0)
    cam = FakeCameraServer()
    ws = FakeWsServer()
    spoken: list[str] = []
    executed_qa: list[tuple[Any, bool]] = []
    ended_reasons: list[str] = []

    def _end_session(reason: str) -> None:
        ended_reasons.append(reason)
        session_mgr.end_session(reason=reason)
        with cam.STATE_LOCK:
            cam.STATE["conversation_active"] = False

    def _exec_qa(q: Any) -> None:
        st = session_mgr.get_state()
        busy_held = bool(st is not None and st.busy_count > 0)
        executed_qa.append((q, busy_held))

    coord = NavigationCoordinator(
        registry=registry,
        mqtt_client=mqtt_client,
        session_manager=session_mgr,
        camera_server_mod=cam,
        ws_server=ws,
        speak_fn=lambda txt: spoken.append(txt),
        execute_qa_fn=_exec_qa,
        end_session_fn=_end_session,
        policy=SessionModePolicy(reacquire_window_s=45.0, ack_tts_cooldown_s=3.0),
        queue_max_size=5,
        clock_mono=lambda: clock.mono,
        clock_wall=lambda: clock.wall,
    )

    def _complete_bridge_goal(
        goal_id: str,
        nav2_status: str,
        *,
        dist_to_goal_m: float = 0.05,
        robot_xy: Optional[tuple[float, float]] = None,
    ) -> dict[str, Any]:
        term = bridge.complete_active_goal(
            goal_id,
            nav2_status=nav2_status,
            dist_to_goal_m=dist_to_goal_m,
            robot_xy=robot_xy,
            now_ms=int(clock.wall * 1000),
        )
        assert term is not None, f"Active goal {goal_id} not found on NavBridgeCore"
        bridge_statuses.append(dict(term))
        mqtt_client.inject_nav_status(term)
        return term

    return {
        "clock": clock,
        "registry": registry,
        "bridge": bridge,
        "pin_obj": pin_obj,
        "bridge_statuses": bridge_statuses,
        "complete_goal": _complete_bridge_goal,
        "published": published,
        "mqtt": mqtt_client,
        "session_mgr": session_mgr,
        "cam": cam,
        "ws": ws,
        "spoken": spoken,
        "executed_qa": executed_qa,
        "ended_reasons": ended_reasons,
        "coord": coord,
    }


def _fresh_owner_packet(
    clock: FakeClock, face_id: str = "face_owner_1", epoch: str = "epoch_alpha"
) -> dict[str, Any]:
    return {
        "face_detected": True,
        "vision_epoch": epoch,
        "identity_status": "ok",
        "face_count": 1,
        "face_ids": [face_id],
        "captured_at_ms": int(clock.wall * 1000),
        "last_packet_mono": clock.mono,
    }


def test_owner_pin_timer_freeze_queue_cap_5_stepwise_qa_drain_and_nav_confirm():
    h = _build_harness(couple_real_bridge=True, auto_ack_pin=True)
    clock: FakeClock = h["clock"]
    session_mgr: SessionManager = h["session_mgr"]
    cam: FakeCameraServer = h["cam"]
    coord: NavigationCoordinator = h["coord"]
    published: list[tuple[str, dict[str, Any]]] = h["published"]
    spoken: list[str] = h["spoken"]
    executed_qa: list[tuple[Any, bool]] = h["executed_qa"]
    complete_goal = h["complete_goal"]

    owner_pkt = _fresh_owner_packet(clock)
    cam.set_vision_snapshot(owner_pkt)
    cam.STATE["conversation_active"] = True
    session_mgr.start_session(
        force_new=True, owner_candidate=owner_pkt, now_mono=clock.mono, now_wall=clock.wall
    )
    coord.on_session_started()
    coord.step()

    # 1. Owner face template pinned immediately and verified via Pi's `state == "PINNED"`!
    pin_msgs = [p for t, p in published if t == "robot/vision/identity/pin"]
    assert len(pin_msgs) == 1
    assert pin_msgs[0]["action"] == "pin"
    assert pin_msgs[0]["face_id"] == "face_owner_1"
    assert coord._owner_pin_status == "PINNED"

    # N3 check in ENGAGED: "Phòng nào dùng máy CNC?" & "Cô Dung ở đâu?" pass straight to RAG (`False`)!
    assert coord.handle_utterance("Phòng nào dùng máy CNC?") is False
    assert coord.handle_utterance("Cô Dung ở đâu?") is False
    assert coord.mode == NavMode.ENGAGED

    # 2. User asks to be guided to X03.08 -> freezes 45s conversation timer
    assert coord.handle_utterance("Dẫn mình tới phòng X03.08") is True
    assert coord.mode == NavMode.GUIDING_MOVING
    goal_msgs = [p for t, p in published if t == "robot/navigation/goal"]
    assert len(goal_msgs) == 1
    assert goal_msgs[0]["destination_id"] == "pth_cad_cam_cae"
    assert goal_msgs[0]["orientation_policy"] == "face_user_180"
    active_goal_id = goal_msgs[0]["goal_id"]

    # Advance 90s with NO owner face seen (user walking behind robot!)
    cam.set_vision_snapshot(
        {
            "face_detected": False,
            "vision_epoch": "epoch_alpha",
            "identity_status": "ok",
            "face_count": 0,
            "face_ids": [],
            "captured_at_ms": int(clock.wall * 1000),
            "last_packet_mono": clock.mono,
        }
    )
    for _ in range(3):
        clock.advance(30.0)
        coord.step()
    assert session_mgr.is_owner_absent_expired(timeout=45.0, now_mono=clock.mono) is False

    # Pin renewal was sent every 30s (`action == "renew"` because `_owner_pin_status == "PINNED"`!)
    renew_msgs = [p for t, p in published if t == "robot/vision/identity/pin" and p["action"] == "renew"]
    assert len(renew_msgs) >= 2

    # Standalone "cảm ơn em" while moving -> POLITE_THANKS_IN_MOTION (NOT queued, does NOT end session!)
    clock.advance(4.0)
    spoken.clear()
    assert coord.handle_utterance("Cảm ơn em nhé") is True
    assert len(coord.mission_queue) == 0
    assert session_mgr.has_active_session() is True

    # 3. Enqueue 5 items while moving (including N3/N4 edge phrases: "dùng máy CNC", "Cô Dung", "kết thúc khi nào"):
    clock.advance(4.0)
    spoken.clear()
    assert coord.handle_utterance("Phòng nào dùng máy CNC?") is True  # item 1 (QA) -> speaks 3B ack
    assert coord.mode == NavMode.GUIDING_MOVING
    assert len(spoken) == 1 and "hàng đợi" in spoken[-1]

    clock.advance(1.0)  # within 3.0s cooldown -> subtitle only, NO TTS!
    assert coord.handle_utterance("Cô Dung ở đâu?") is True  # item 2 (QA)
    assert coord.mode == NavMode.GUIDING_MOVING
    assert len(spoken) == 1

    clock.advance(3.5)  # past 3.0s cooldown -> speaks 3B ack again
    assert coord.handle_utterance("Dẫn mình qua phòng X03.01A nữa nhé") is True  # item 3 (NAV)
    assert len(spoken) == 2

    clock.advance(0.5)
    assert coord.handle_utterance("Đợt đăng ký kết thúc khi nào?") is True  # item 4 (QA with "kết thúc")
    assert session_mgr.has_active_session() is True
    assert coord.mode == NavMode.GUIDING_MOVING

    clock.advance(0.5)
    assert coord.handle_utterance("Dẫn mình qua phòng X03.05") is True  # item 5 (NAV)
    assert len(coord.mission_queue) == 5

    clock.advance(4.0)
    spoken.clear()
    assert coord.handle_utterance("Câu hỏi thứ sáu bị đầy") is True  # 6th item rejected!
    assert len(coord.mission_queue) == 5
    assert any("đã đầy" in s for s in spoken)

    # 4. Robot arrives at X03.08 -> enters ARRIVED_REACQUIRE
    complete_goal(active_goal_id, "SUCCEEDED", dist_to_goal_m=0.04, robot_xy=(-7.0, 22.8))
    coord.step()
    assert coord.mode == NavMode.ARRIVED_REACQUIRE

    # 4a. Out-of-frame speaker (`face_detected=False`) MUST be blocked from hijacking queue/RAG
    spoken.clear()
    assert coord.handle_utterance("Trả lời câu hỏi đi Adam") is True
    assert any("bước ra phía trước camera" in s for s in spoken)
    assert len(executed_qa) == 0

    # 4b. Stranger steps in front of Adam -> Stranger Guard ACTIVE (`_owner_pin_status == "PINNED"`)!
    clock.advance(1.0)
    stranger_pkt = _fresh_owner_packet(clock, face_id="face_stranger_99")
    cam.set_vision_snapshot(stranger_pkt)
    session_mgr.update_vision_presence(stranger_pkt, now_mono=clock.mono, now_wall=clock.wall)
    spoken.clear()
    assert coord.handle_utterance("Trả lời cho tôi nghe đi") is True
    assert any("đang phục vụ khách hiện tại" in s for s in spoken)
    assert len(executed_qa) == 0

    # 4c. Real owner steps in front of Adam -> drains 3 QA items ONE PER TICK via `has_pending_qa()`,
    # then prompts confirmation for queued NAV `X03.01A` (`giao_vu_khoa`)!
    clock.advance(1.5)
    owner_back = _fresh_owner_packet(clock, face_id="face_owner_1")
    cam.set_vision_snapshot(owner_back)
    session_mgr.update_vision_presence(owner_back, now_mono=clock.mono, now_wall=clock.wall)
    spoken.clear()

    coord.step()  # Tick 1: verifies owner + executes QA #1 ONLY
    assert coord.mode == NavMode.ENGAGED
    assert len(executed_qa) == 1
    assert executed_qa[0] == ("Phòng nào dùng máy CNC?", True)

    coord.step()  # Tick 2: executes QA #2 ONLY
    assert len(executed_qa) == 2
    assert executed_qa[1] == ("Cô Dung ở đâu?", True)

    coord.step()  # Tick 3: executes QA #3 + prompts confirmation for queued NAV `X03.01A`
    assert len(executed_qa) == 3
    assert executed_qa[2] == ("Đợt đăng ký kết thúc khi nào?", True)
    assert any("tiếp theo trong hàng đợi" in s.lower() and "x03.01a" in s.lower() for s in spoken)

    # 4d. Owner confirms with `"Đúng rồi"` -> dispatches `giao_vu_khoa` (`X03.01A`)!
    assert coord.handle_utterance("Đúng rồi") is True
    coord.step()
    assert coord.mode == NavMode.GUIDING_MOVING
    goal_msgs = [p for t, p in published if t == "robot/navigation/goal"]
    assert goal_msgs[-1]["destination_id"] == "giao_vu_khoa"
    assert h["bridge"].active_goal is not None
    assert h["bridge"].active_goal.destination_id == "giao_vu_khoa"


def test_cancel_handshake_prevents_bridge_busy_and_caps_busy_retries():
    h = _build_harness(couple_real_bridge=True)
    clock: FakeClock = h["clock"]
    coord: NavigationCoordinator = h["coord"]
    cam: FakeCameraServer = h["cam"]
    session_mgr: SessionManager = h["session_mgr"]
    published: list[tuple[str, dict[str, Any]]] = h["published"]
    bridge_statuses: list[dict[str, Any]] = h["bridge_statuses"]
    complete_goal = h["complete_goal"]

    cam.STATE["conversation_active"] = True
    session_mgr.start_session(force_new=True, now_mono=clock.mono, now_wall=clock.wall)
    coord.on_session_started()

    # Start guiding to X03.08
    assert coord.handle_utterance("Dẫn mình tới phòng X03.08") is True
    coord.step()
    goal_1 = [p for t, p in published if t == "robot/navigation/goal"][-1]["goal_id"]
    assert h["bridge"].active_goal is not None and h["bridge"].active_goal.goal_id == goal_1

    # Case A: REPLACE_NAV ("Đổi sang phòng X03.05") while goal_1 is active -> asks confirmation ->
    # user confirms `"Đúng rồi"` -> cancels goal_1 first and waits for CANCELED (zero BUSY statuses!).
    clock.advance(2.5)
    assert coord.handle_utterance("Đổi sang phòng X03.05") is True
    assert coord._pending_confirmation_room is not None
    assert coord.handle_utterance("Đúng rồi") is True
    coord.step()
    assert not any(st.get("state") == "BUSY" for st in bridge_statuses)
    assert h["bridge"].active_goal is not None and h["bridge"].active_goal.cancel_requested is True

    complete_goal(goal_1, "CANCELED", dist_to_goal_m=6.0, robot_xy=(4.0, 15.0))
    coord.step()
    assert not any(st.get("state") == "BUSY" for st in bridge_statuses)
    goal_2 = [p for t, p in published if t == "robot/navigation/goal"][-1]["goal_id"]
    assert h["bridge"].active_goal is not None
    assert h["bridge"].active_goal.goal_id == goal_2
    assert h["bridge"].active_goal.destination_id == "khi_nen_thuy_luc_1"

    # Case B: "Dừng lại" -> "Đi tiếp" BEFORE Nav2 finishes canceling goal_2!
    clock.advance(2.5)
    assert coord.handle_utterance("Dừng lại") is True
    assert coord.mode == NavMode.GUIDING_PAUSED
    clock.advance(0.4)
    assert coord.handle_utterance("Đi tiếp") is True
    coord.step()
    assert not any(st.get("state") == "BUSY" for st in bridge_statuses)

    complete_goal(goal_2, "CANCELED", dist_to_goal_m=4.5, robot_xy=(1.5, 18.0))
    coord.step()
    assert not any(st.get("state") == "BUSY" for st in bridge_statuses)
    goal_3 = [p for t, p in published if t == "robot/navigation/goal"][-1]["goal_id"]
    assert h["bridge"].active_goal is not None and h["bridge"].active_goal.goal_id == goal_3

    # Case C: Standalone farewell ("Tạm biệt Adam") while moving pauses & asks confirmation first;
    # confirming `"Đúng rồi"` ends session and dispatches HOMING after goal_3 CANCELED!
    clock.advance(2.5)
    assert coord.handle_utterance("Tạm biệt Adam") is True
    assert coord.mode == NavMode.GUIDING_PAUSED
    assert session_mgr.has_active_session() is True  # Not destroyed before confirmation!
    assert coord.handle_utterance("Đúng rồi") is True
    coord.step()
    assert not any(st.get("state") == "BUSY" for st in bridge_statuses)

    complete_goal(goal_3, "CANCELED", dist_to_goal_m=3.0, robot_xy=(0.0, 20.0))
    coord.step()
    assert coord.mode == NavMode.HOMING
    homing_goal = [p for t, p in published if t == "robot/navigation/goal"][-1]["goal_id"]
    assert h["bridge"].active_goal is not None
    assert h["bridge"].active_goal.goal_id == homing_goal
    assert h["bridge"].active_goal.destination_id == "home"

    # Case D: User wakes Adam during HOMING and asks for X03.10 BEFORE homing cancel completes!
    clock.advance(2.5)
    cam.STATE["conversation_active"] = True
    session_mgr.start_session(force_new=True, now_mono=clock.mono, now_wall=clock.wall)
    coord.on_session_started()
    assert coord.handle_utterance("Dẫn mình tới phòng X03.10") is True
    coord.step()
    assert not any(st.get("state") == "BUSY" for st in bridge_statuses)

    complete_goal(homing_goal, "CANCELED", dist_to_goal_m=5.0, robot_xy=(3.0, 14.0))
    coord.step()
    assert coord.mode == NavMode.GUIDING_MOVING
    assert h["bridge"].active_goal is not None
    assert h["bridge"].active_goal.destination_id == "ptn_do_luong"

    # Case E: Bounded BUSY retries (`MAX_BUSY_RETRIES = 4`) stop cleanly instead of looping forever!
    h_busy = _build_harness(couple_real_bridge=False, auto_ack_pin=False)
    b_clock: FakeClock = h_busy["clock"]
    b_coord: NavigationCoordinator = h_busy["coord"]
    b_cam: FakeCameraServer = h_busy["cam"]
    b_sess: SessionManager = h_busy["session_mgr"]
    b_pub: list[tuple[str, dict[str, Any]]] = h_busy["published"]

    b_cam.STATE["conversation_active"] = True
    b_sess.start_session(force_new=True, now_mono=b_clock.mono, now_wall=b_clock.wall)
    b_coord.on_session_started()
    assert b_coord.handle_utterance("Dẫn mình tới phòng X03.08") is True
    for attempt in range(5):
        cur_gid = [p for t, p in b_pub if t == "robot/navigation/goal"][-1]["goal_id"]
        h_busy["mqtt"].inject_nav_status({"goal_id": cur_gid, "state": "BUSY"})
        b_coord.step()
        b_clock.advance(0.6)
        b_coord.step()
    # Initial send (1) + 4 retries = 5 total sends, then falls back cleanly to REJECTED -> ENGAGED
    total_goals_sent = len([p for t, p in b_pub if t == "robot/navigation/goal"])
    assert total_goals_sent == 5
    assert b_coord.active_goal is None
    assert b_coord._deferred_goal is None
    assert b_coord.mode == NavMode.ENGAGED


def test_t0_stop_safety_mid_corridor_homing_pause_cancels_retry_and_stuck_wake():
    h = _build_harness(couple_real_bridge=True)
    clock: FakeClock = h["clock"]
    coord: NavigationCoordinator = h["coord"]
    cam: FakeCameraServer = h["cam"]
    session_mgr: SessionManager = h["session_mgr"]
    published: list[tuple[str, dict[str, Any]]] = h["published"]
    complete_goal = h["complete_goal"]

    cam.STATE["conversation_active"] = True
    session_mgr.start_session(force_new=True, now_mono=clock.mono, now_wall=clock.wall)
    coord.on_session_started()

    # 1. "Dừng lại" in ENGAGED is intercepted safely (returns True, never ends session!)
    assert coord.handle_utterance("Dừng lại") is True
    assert session_mgr.has_active_session() is True
    assert coord.mode == NavMode.ENGAGED

    # 2. Depart from `home` towards X03.08, then cancel mid-corridor BEFORE reaching X03.08
    clock.advance(3.0)
    assert coord.handle_utterance("Dẫn mình tới phòng X03.08") is True
    coord.step()
    g_mid = [p for t, p in published if t == "robot/navigation/goal"][-1]["goal_id"]
    clock.advance(3.0)
    assert coord.handle_utterance("Hủy dẫn đường") is True
    complete_goal(g_mid, "CANCELED", dist_to_goal_m=9.0, robot_xy=(8.0, 15.2))
    coord.step()
    assert coord.mode == NavMode.ENGAGED

    # Session ends mid-corridor -> MUST trigger HOMING (never stranded in IDLE!)
    cam.STATE["conversation_active"] = False
    session_mgr.end_session(reason="idle_45s")
    coord.on_session_ended(reason="idle_45s")
    coord.step()
    assert coord.mode == NavMode.HOMING
    h_goal_1 = [p for t, p in published if t == "robot/navigation/goal" and p["mode"] == "homing"][-1][
        "goal_id"
    ]

    # 3. Homing attempt 1 ABORTS -> schedules 10s retry -> user says "Không đi nữa" while conv_active=False:
    #    MUST enter HOMING_PAUSED (not ENGAGED!) and clear the 10s retry timer!
    complete_goal(h_goal_1, "ABORTED", dist_to_goal_m=4.0, robot_xy=(8.0, 13.5))
    coord.step()
    assert coord._homing_retry_due_mono is not None

    clock.advance(3.0)
    assert coord.handle_utterance("Không đi nữa") is True
    assert coord.mode == NavMode.HOMING_PAUSED
    assert coord._homing_retry_due_mono is None

    # Advancing 15s MUST NOT auto-resume homing (45s homing_pause_timeout_s has not elapsed!)
    homing_count_before = len(
        [p for t, p in published if t == "robot/navigation/goal" and p["mode"] == "homing"]
    )
    clock.advance(15.0)
    coord.step()
    homing_count_after_15s = len(
        [p for t, p in published if t == "robot/navigation/goal" and p["mode"] == "homing"]
    )
    assert homing_count_after_15s == homing_count_before
    assert coord.mode == NavMode.HOMING_PAUSED

    # Advancing past 45s homing_pause_timeout_s resumes homing attempt 2
    clock.advance(31.0)
    coord.step()
    assert coord.mode == NavMode.HOMING
    h_goal_2 = [p for t, p in published if t == "robot/navigation/goal" and p["mode"] == "homing"][-1][
        "goal_id"
    ]

    # 4. Second homing attempt ABORTS -> enters HOMING_STUCK -> wake preempts to ENGAGED with UNFROZEN 45s timer!
    complete_goal(h_goal_2, "ABORTED", dist_to_goal_m=4.0, robot_xy=(8.0, 13.5))
    coord.step()
    assert coord.mode == NavMode.HOMING_STUCK

    clock.advance(2.0)
    owner_pkt = _fresh_owner_packet(clock, face_id="face_new_user")
    cam.set_vision_snapshot(owner_pkt)
    cam.STATE["conversation_active"] = True
    session_mgr.start_session(
        force_new=True, owner_candidate=owner_pkt, now_mono=clock.mono, now_wall=clock.wall
    )
    coord.on_session_started()
    assert coord.mode == NavMode.ENGAGED
    assert session_mgr.is_navigation_frozen is False

    # Verify 45s owner-absence timer is genuinely unfrozen after waking from HOMING_STUCK
    clock.advance(48.0)
    assert session_mgr.is_owner_absent_expired(timeout=45.0, now_mono=clock.mono) is True


def test_degraded_epoch_or_pin_rejected_requires_fresh_single_face_and_dung_roi_confirm_plus_tablet_queue():
    h = _build_harness(couple_real_bridge=True, auto_ack_pin=False)
    clock: FakeClock = h["clock"]
    coord: NavigationCoordinator = h["coord"]
    cam: FakeCameraServer = h["cam"]
    session_mgr: SessionManager = h["session_mgr"]
    published: list[tuple[str, dict[str, Any]]] = h["published"]
    spoken: list[str] = h["spoken"]
    executed_qa: list[tuple[Any, bool]] = h["executed_qa"]
    complete_goal = h["complete_goal"]

    owner_pkt = _fresh_owner_packet(clock, face_id="face_owner_a", epoch="epoch_1")
    cam.set_vision_snapshot(owner_pkt)
    cam.STATE["conversation_active"] = True
    session_mgr.start_session(
        force_new=True, owner_candidate=owner_pkt, now_mono=clock.mono, now_wall=clock.wall
    )
    coord.on_session_started()

    # No pin_status ack within 2.0s -> coordinator retries `pin` once automatically
    clock.advance(2.5)
    coord.step()
    pin_msgs = [p for t, p in published if t == "robot/vision/identity/pin" and p["action"] == "pin"]
    assert len(pin_msgs) == 2

    # Start guiding + enqueue 1 QA item
    assert coord.handle_utterance("Dẫn mình tới phòng X03.08") is True
    coord.step()
    g_id = [p for t, p in published if t == "robot/navigation/goal"][-1]["goal_id"]
    clock.advance(3.5)
    assert coord.handle_utterance("Phòng X03.08 học môn gì?") is True

    # Simulate Pi 5 rejecting pin with real `"state": "REJECTED"` key AND restarting vision_epoch (`epoch_2`)
    h["mqtt"].inject_pin_status(
        {"state": "REJECTED", "face_id": "face_owner_a", "reason": "face_id_not_found"}
    )
    clock.advance(5.0)
    restarted_pkt = _fresh_owner_packet(clock, face_id="face_owner_rebound", epoch="epoch_2")
    session_mgr.update_vision_presence(restarted_pkt, now_mono=clock.mono, now_wall=clock.wall)

    complete_goal(g_id, "SUCCEEDED", dist_to_goal_m=0.05, robot_xy=(-7.0, 22.8))
    coord.step()
    assert coord.mode == NavMode.ARRIVED_REACQUIRE
    assert coord._owner_pin_status == "REJECTED"

    # 1. Stale snapshot (10s old) MUST NOT allow rebind or prompt confirmation!
    clock.advance(10.0)
    cam.set_vision_snapshot(restarted_pkt)  # captured 10s ago!
    spoken.clear()
    assert coord.handle_utterance("Trả lời giúp mình") is True
    assert coord.mode == NavMode.ARRIVED_REACQUIRE
    assert coord._awaiting_rebind_confirm is False
    assert len(executed_qa) == 0

    # 2. Fresh single-face snapshot (`<= 2.0s`) prompts explicit rebind confirmation first
    clock.advance(1.0)
    fresh_rebind_pkt = _fresh_owner_packet(clock, face_id="face_owner_rebound", epoch="epoch_2")
    cam.set_vision_snapshot(fresh_rebind_pkt)
    spoken.clear()
    assert coord.handle_utterance("Trả lời giúp mình") is True
    assert coord._awaiting_rebind_confirm is True
    assert any("vừa đi cùng em tới đây không" in s for s in spoken)
    assert len(executed_qa) == 0

    # 3. Explicit `"Đúng rồi"` (N3 regression check!) with fresh single-face frame rebinds owner & drains QA!
    clock.advance(0.5)
    fresh_rebind_pkt2 = _fresh_owner_packet(clock, face_id="face_owner_rebound", epoch="epoch_2")
    cam.set_vision_snapshot(fresh_rebind_pkt2)
    assert coord.handle_utterance("Đúng rồi") is True
    assert coord.mode == NavMode.ENGAGED
    st_after = session_mgr.get_state()
    assert st_after is not None and st_after.owner_face_id == "face_owner_rebound"
    assert st_after.vision_epoch == "epoch_2"
    assert len(executed_qa) == 1

    # 4. Non-blocking Tablet action queue: `handle_tablet_action("nav_stop")` MUST NOT mutate `coord.mode`
    #    on the caller (WS) thread until `coord.step()` runs on the coordinator thread!
    clock.advance(3.0)
    assert coord.handle_utterance("Dẫn mình tới phòng X03.04") is True
    coord.step()
    assert coord.mode == NavMode.GUIDING_MOVING

    clock.advance(3.0)
    assert coord.handle_tablet_action("nav_stop") is True
    assert coord.mode == NavMode.GUIDING_MOVING  # Unchanged before step()!
    coord.step()
    assert coord.mode == NavMode.GUIDING_PAUSED  # Applied deterministically on step()!


if __name__ == "__main__":
    test_owner_pin_timer_freeze_queue_cap_5_stepwise_qa_drain_and_nav_confirm()
    test_cancel_handshake_prevents_bridge_busy_and_caps_busy_retries()
    test_t0_stop_safety_mid_corridor_homing_pause_cancels_retry_and_stuck_wake()
    test_degraded_epoch_or_pin_rejected_requires_fresh_single_face_and_dung_roi_confirm_plus_tablet_queue()
    print("ALL test_navigation_queue_and_coordinator TESTS PASSED")
