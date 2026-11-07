import time
import pytest

from src.conversation.session_manager import SessionManager


def test_bind_single_owner_at_start():
    mgr = SessionManager()
    candidate = {
        "vision_epoch": "epoch_123",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_abc"],
        "captured_at_ms": 1000000,
    }
    state = mgr.start_session(owner_candidate=candidate, now_wall=1000.0)
    assert state.owner_bound is True
    assert state.vision_epoch == "epoch_123"
    assert state.owner_face_id == "owner_abc"
    assert state.owner_present is True
    assert state.owner_missing_since_mono is None
    assert mgr.is_owner_present() is True


def test_reject_multi_face_or_bad_status_at_start():
    mgr = SessionManager()
    # multi face
    multi_candidate = {
        "vision_epoch": "epoch_123",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 2,
        "face_ids": ["id1", "id2"],
        "captured_at_ms": 1000000,
    }
    state = mgr.start_session(owner_candidate=multi_candidate, now_wall=1000.0)
    assert state.owner_bound is False
    assert state.owner_present is False
    assert state.owner_missing_since_mono is not None

    # ambiguous status
    mgr_amb = SessionManager()
    amb_candidate = {
        "vision_epoch": "epoch_123",
        "identity_status": "ambiguous",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["id1"],
        "captured_at_ms": 1000000,
    }
    state_amb = mgr_amb.start_session(owner_candidate=amb_candidate, now_wall=1000.0)
    assert state_amb.owner_bound is False
    assert state_amb.owner_present is False

    # raw face_detected is False
    mgr_raw = SessionManager()
    raw_candidate = {
        "vision_epoch": "epoch_123",
        "identity_status": "ok",
        "face_detected": False,
        "face_count": 1,
        "face_ids": ["id1"],
        "captured_at_ms": 1000000,
    }
    state_raw = mgr_raw.start_session(owner_candidate=raw_candidate, now_wall=1000.0)
    assert state_raw.owner_bound is False


def test_no_late_bind_for_unknown():
    mgr = SessionManager()
    state = mgr.start_session()  # unknown
    assert state.owner_bound is False
    assert state.owner_present is False

    # Subsequent packets with valid owner cannot bind
    packet = {
        "vision_epoch": "epoch_123",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_abc"],
        "captured_at_ms": 1000000,
    }
    res = mgr.update_vision_presence(packet)
    assert res is False
    assert mgr.is_owner_present() is False
    assert state.owner_bound is False


def test_absence_timer_survives_brief_absence_and_resets_on_return():
    mgr = SessionManager()
    candidate = {
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1000000,
    }
    mgr.start_session(owner_candidate=candidate, now_wall=1000.0)

    t0 = 100.0
    now_wall = 1000.0

    # Owner present
    mgr.update_vision_presence({
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1000100,
    }, now_mono=t0, now_wall=now_wall)
    assert mgr.is_owner_present(now_mono=t0) is True
    assert mgr.is_owner_absent_expired(timeout=45.0, now_mono=t0) is False

    # Owner absent at t0 + 1.0 (0.35s brief absence)
    t_absent = t0 + 1.0
    mgr.update_vision_presence({
        "vision_epoch": "epoch_1",
        "identity_status": "unavailable",
        "face_detected": False,
        "face_count": 0,
        "face_ids": [],
        "captured_at_ms": 1001100,
    }, now_mono=t_absent, now_wall=now_wall + 1.1)
    assert mgr.is_owner_present(now_mono=t_absent) is False
    assert mgr.is_owner_absent_expired(timeout=45.0, now_mono=t_absent + 0.35) is False
    assert mgr.is_owner_absent_expired(timeout=45.0, now_mono=t_absent + 44.99) is False

    # Exactly 45s absent expires
    assert mgr.is_owner_absent_expired(timeout=45.0, now_mono=t_absent + 45.0) is True

    # Owner returns at t_absent + 30.0 -> resets absence timer
    t_return = t_absent + 30.0
    mgr.update_vision_presence({
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1031100,
    }, now_mono=t_return, now_wall=now_wall + 31.1)
    assert mgr.is_owner_present(now_mono=t_return) is True
    assert mgr.is_owner_absent_expired(timeout=45.0, now_mono=t_return + 20.0) is False


def test_stranger_does_not_reset_absence():
    mgr = SessionManager()
    mgr.start_session(owner_candidate={
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1000000,
    }, now_wall=1000.0)

    t_absent = 100.0
    wall = 1000.0
    # Owner absent
    mgr.update_vision_presence({
        "vision_epoch": "epoch_1",
        "identity_status": "unavailable",
        "face_detected": False,
        "face_count": 0,
        "face_ids": [],
        "captured_at_ms": 1000100,
    }, now_mono=t_absent, now_wall=wall + 0.1)

    # Stranger visible at t_absent + 10.0
    mgr.update_vision_presence({
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["stranger_999"],
        "captured_at_ms": 1010100,
    }, now_mono=t_absent + 10.0, now_wall=wall + 10.1)
    assert mgr.is_owner_present(now_mono=t_absent + 10.0) is False

    # Timer still measured from t_absent
    state = mgr.get_state()
    assert state.owner_missing_since_mono == t_absent
    assert mgr.is_owner_absent_expired(timeout=45.0, now_mono=t_absent + 45.0) is True


def test_epoch_retire_only_on_fresh_valid_packet():
    mgr = SessionManager()
    mgr.start_session(owner_candidate={
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1000000,
    }, now_wall=1000.0)

    # 1. Stale packet (>2s old) with new epoch: must NOT retire epoch!
    mgr.update_vision_presence({
        "vision_epoch": "epoch_new_stale",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 995000,  # 5s old
    }, now_mono=10.0, now_wall=1000.5)
    assert mgr.get_state().epoch_retired is False

    # 2. Future packet (>2s ahead) with new epoch: must NOT retire epoch!
    mgr.update_vision_presence({
        "vision_epoch": "epoch_new_future",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1005000,  # 4.5s ahead
    }, now_mono=10.1, now_wall=1000.5)
    assert mgr.get_state().epoch_retired is False

    # 3. Malformed/missing epoch on fresh packet: absent, but does NOT permanently retire!
    mgr.update_vision_presence({
        "vision_epoch": None,
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1001000,
    }, now_mono=11.0, now_wall=1001.0)
    assert mgr.get_state().epoch_retired is False
    assert mgr.is_owner_present(now_mono=11.0) is False

    # Owner returns with original epoch -> succeeds!
    mgr.update_vision_presence({
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1002000,
    }, now_mono=12.0, now_wall=1002.0)
    assert mgr.is_owner_present(now_mono=12.0) is True

    # 4. Fresh, valid packet with genuinely new epoch: permanently latches retired!
    mgr.update_vision_presence({
        "vision_epoch": "epoch_2_reboot",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1003000,
    }, now_mono=13.0, now_wall=1003.0)
    assert mgr.get_state().epoch_retired is True
    assert mgr.is_owner_present(now_mono=13.0) is False


def test_cardinality_and_duplicate_ids_fail_closed():
    mgr = SessionManager()
    mgr.start_session(owner_candidate={
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1000000,
    }, now_wall=1000.0)

    # face_count 0 but face_ids contains owner -> inconsistent, fail closed (absent)
    mgr.update_vision_presence({
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 0,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1001000,
    }, now_mono=10.0, now_wall=1001.0)
    assert mgr.is_owner_present(now_mono=10.0) is False

    # duplicate face_ids ["owner_1", "owner_1"] with face_count 2 -> duplicate IDs, fail closed
    mgr.update_vision_presence({
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 2,
        "face_ids": ["owner_1", "owner_1"],
        "captured_at_ms": 1002000,
    }, now_mono=11.0, now_wall=1002.0)
    assert mgr.is_owner_present(now_mono=11.0) is False

    # face_count 2 but face_ids has 1 ID -> length mismatch, fail closed
    mgr.update_vision_presence({
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 2,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1003000,
    }, now_mono=12.0, now_wall=1003.0)
    assert mgr.is_owner_present(now_mono=12.0) is False


def test_speech_or_touch_does_not_reset_absence():
    mgr = SessionManager()
    mgr.start_session(owner_candidate={
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1000000,
    }, now_wall=1000.0)

    t_absent = 100.0
    mgr.update_vision_presence({
        "vision_epoch": "epoch_1",
        "identity_status": "unavailable",
        "face_detected": False,
        "face_count": 0,
        "face_ids": [],
        "captured_at_ms": 1000100,
    }, now_mono=t_absent, now_wall=1000.1)

    # Add message / touch at t_absent + 20s
    mgr.add_message("assistant", "Adam đang nói câu rất dài...")
    mgr.touch()

    # Absence timer is NOT touched
    state = mgr.get_state()
    assert state.owner_missing_since_mono == t_absent
    assert mgr.is_owner_absent_expired(timeout=45.0, now_mono=t_absent + 45.0) is True


def test_fail_closed_on_malformed_or_missing_or_future_timestamps():
    mgr = SessionManager()
    mgr.start_session(owner_candidate={
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1000000,
    }, now_wall=1000.0)

    now_wall = 1000.0

    # 1. Missing captured_at_ms -> fail closed (absent)
    mgr.update_vision_presence({
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": None,
    }, now_mono=10.0, now_wall=now_wall)
    assert mgr.is_owner_present(now_mono=10.0) is False

    # Return owner
    mgr.update_vision_presence({
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1001000,
    }, now_mono=11.0, now_wall=1001.0)
    assert mgr.is_owner_present(now_mono=11.0) is True

    # 2. Future timestamp (>2000ms ahead) -> fail closed (absent)
    mgr.update_vision_presence({
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1005000,  # 4s ahead of wall 1001.0
    }, now_mono=12.0, now_wall=1001.0)
    assert mgr.is_owner_present(now_mono=12.0) is False

    # 3. raw face_detected False but face_ids contains owner -> fail closed (absent)
    mgr.update_vision_presence({
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": False,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1002000,
    }, now_mono=13.0, now_wall=1002.0)
    assert mgr.is_owner_present(now_mono=13.0) is False


def test_duplicate_timestamp_does_not_refresh_mono():
    mgr = SessionManager()
    mgr.start_session(owner_candidate={
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1000000,
    }, now_wall=1000.0)

    mgr.update_vision_presence({
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1001000,
    }, now_mono=10.0, now_wall=1001.0)

    state = mgr.get_state()
    assert state.last_vision_packet_mono == 10.0

    # Duplicate captured_at_ms = 1001000 arriving at mono 15.0
    res = mgr.update_vision_presence({
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1001000,
    }, now_mono=15.0, now_wall=1001.0)

    assert res is False
    # last_vision_packet_mono remains 10.0
    assert state.last_vision_packet_mono == 10.0


def test_atomic_decision_and_close_prevents_return_race():
    mgr = SessionManager()
    mgr.start_session(owner_candidate={
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1000000,
    }, now_wall=1000.0)

    # Owner absent for 50s
    t_absent = 100.0
    mgr.update_vision_presence({
        "vision_epoch": "epoch_1",
        "identity_status": "unavailable",
        "face_detected": False,
        "face_count": 0,
        "face_ids": [],
        "captured_at_ms": 1000100,
    }, now_mono=t_absent, now_wall=1000.1)

    # Right before try_expire_owner_absence, owner returns!
    mgr.update_vision_presence({
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1050000,
    }, now_mono=150.0, now_wall=1050.0)

    # When try_expire_owner_absence executes at mono 150.1, it must return None (not expired!)
    ended_id = mgr.try_expire_owner_absence(timeout=45.0, now_mono=150.1)
    assert ended_id is None
    assert mgr.has_active_session() is True


def test_backend_step_run_loop_busy_defers_close():
    from unittest.mock import MagicMock
    from robot_backend import RobotBackendService

    backend = RobotBackendService.__new__(RobotBackendService)
    session_mgr = SessionManager()
    backend.assistant = MagicMock()
    backend.assistant.session_manager = session_mgr
    def _emulate_assistant_end_session(reason="ended"):
        backend.assistant._stt_correction_audit = None
        session_mgr.end_session(reason)

    backend.assistant.end_session.side_effect = _emulate_assistant_end_session

    backend.camera_server = MagicMock()
    backend.ws_server = MagicMock()
    backend.emotion_policy = MagicMock()
    backend.gaze_bridge = MagicMock()
    backend.query_queue = MagicMock()
    backend.query_queue.empty.return_value = True
    backend.process_question = MagicMock()
    backend._playing_segments = set()
    backend._last_conversation_active = True
    backend._last_face_detected = False

    # Start session with bound owner
    session_mgr.start_session(owner_candidate={
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner_1"],
        "captured_at_ms": 1000000,
    }, now_wall=1000.0)

    backend.camera_server.claim_voice_query.return_value = ""
    backend.camera_server.STATE = {
        "conversation_active": True,
        "face_detected": False,
        "thinking": True,  # BUSY
        "speaking": False,
        "voice_query": "",
    }
    backend.camera_server.STATE_LOCK = MagicMock()
    backend.camera_server.STATE_LOCK.__enter__.return_value = None
    backend.camera_server.STATE_LOCK.__exit__.return_value = None
    # Legacy HTTP buffer has residual bytes: must NOT prevent close when idle!
    backend.camera_server.AUDIO_QUEUE = [b"residual_legacy_audio_bytes"]
    backend.camera_server.get_turn_segments.return_value = []

    # Owner absent for 50s
    session_mgr.update_vision_presence({
        "vision_epoch": "epoch_1",
        "identity_status": "unavailable",
        "face_detected": False,
        "face_count": 0,
        "face_ids": [],
        "captured_at_ms": 1000100,
    }, now_mono=time.monotonic() - 50.0, now_wall=time.time())

    assert session_mgr.is_owner_absent_expired(timeout=45.0) is True

    # 1. Run step while thinking: must DEFER close!
    backend.step_run_loop()
    assert session_mgr.has_active_session() is True
    assert backend.camera_server.STATE["conversation_active"] is True

    # 2. Run step while claimed query present: must DEFER close!
    backend.camera_server.STATE["thinking"] = False
    backend.camera_server.claim_voice_query.return_value = "chao robot"
    backend.step_run_loop()
    assert session_mgr.has_active_session() is True

    # 3. Run step while playing segment in flight: must DEFER close!
    backend.camera_server.claim_voice_query.return_value = ""
    backend._playing_segments.add("msg_segment_1")
    backend.step_run_loop()
    assert session_mgr.has_active_session() is True

    # 4. Run step while turn segment is non-terminal: must DEFER close!
    backend._playing_segments.clear()
    backend.camera_server.get_turn_segments.return_value = [{"message_id": "seg_2", "status": "playing"}]
    backend.step_run_loop()
    assert session_mgr.has_active_session() is True

    # 5. All busy/pending cleared, legacy AUDIO_QUEUE bytes present:
    # Must NOT be blocked by legacy AUDIO_QUEUE, closes immediately!
    backend.assistant._stt_correction_audit = {"stale_audit_entry": True}
    backend.camera_server.get_turn_segments.return_value = [{"message_id": "seg_2", "status": "played"}]
    backend.step_run_loop()
    assert session_mgr.has_active_session() is False
    assert backend.camera_server.STATE["conversation_active"] is False
    assert backend.assistant._stt_correction_audit is None
    assert session_mgr.last_end_reason == "owner_absence_timeout_45s"
    # Verify exactly one WebSocket notification with ended session ID (no double end WS broadcast)
    backend.ws_server.send_state.assert_called_once_with(
        listening=True,
        conversation_active=False,
        session_id=session_mgr.last_ended_session_id,
    )


def test_repeated_clarify_releases_claim_and_allows_owner_timeout(monkeypatch):
    import threading
    from unittest.mock import MagicMock
    from robot_backend import RobotBackendService
    from src import camera_server

    state = {
        "conversation_active": True, "face_detected": False,
        "thinking": False, "speaking": False,
        "voice_query": "", "voice_query_envelope": None,
    }
    monkeypatch.setattr(camera_server, "STATE", state)
    monkeypatch.setattr(camera_server, "STATE_LOCK", threading.Lock())
    monkeypatch.setattr(camera_server, "publish_audio_status", MagicMock())
    monkeypatch.setattr(camera_server, "get_turn_segments", lambda: [])
    mgr = SessionManager()
    mgr.start_session()
    backend = RobotBackendService.__new__(RobotBackendService)
    backend.assistant = MagicMock()
    backend.assistant.session_manager = mgr
    backend.assistant.end_session.side_effect = lambda reason: mgr.end_session(reason)
    backend.camera_server = camera_server
    backend.ws_server = MagicMock()
    backend.query_queue = MagicMock()
    backend.query_queue.empty.return_value = True
    backend.process_question = MagicMock()
    backend._dispatch_runtime_emotion = MagicMock()
    backend._playing_segments = set()
    backend._last_conversation_active = True
    backend._last_face_detected = False

    def finish_speech(*args, **kwargs):
        assert state["thinking"] is True
        camera_server.set_thinking(False)

    backend.speak_text = MagicMock(side_effect=finish_speech)
    for _ in range(2):
        assert camera_server.publish_voice_query("__clarify__") is True
        backend.step_run_loop()
        assert state["thinking"] is False
        assert state["voice_query"] == ""
    backend.speak_text.assert_called_once()
    backend.process_question.assert_not_called()
    assert backend._clarify_unresolved is True
    assert camera_server.publish_voice_query("Robot cho em hỏi tiếp") is True
    state["voice_query"] = ""
    mgr.get_state().ownerless_idle_since_mono = time.monotonic() - 46.0
    backend.step_run_loop()
    assert state["conversation_active"] is False
    assert mgr.has_active_session() is False
    assert mgr.last_end_reason == "ownerless_idle_timeout_45s"
