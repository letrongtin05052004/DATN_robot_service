"""Focused fake-monotonic tests for repair64 ownerless idle policy."""

from unittest.mock import MagicMock

from src.conversation import session_manager as session_manager_module
from src.conversation.session_manager import SessionManager


class FakeMonotonic:
    def __init__(self, now=1000.0):
        self.now = float(now)

    def __call__(self):
        return self.now


def _install_clock(monkeypatch):
    clock = FakeMonotonic()
    monkeypatch.setattr(session_manager_module.time, "monotonic", clock)
    return clock


def _make_backend(monkeypatch, mgr):
    import threading
    from robot_backend import RobotBackendService
    from src import camera_server

    state = {
        "conversation_active": True,
        "face_detected": False,
        "thinking": False,
        "speaking": False,
        "voice_query": "",
        "voice_query_envelope": None,
    }
    monkeypatch.setattr(camera_server, "STATE", state)
    monkeypatch.setattr(camera_server, "STATE_LOCK", threading.Lock())
    monkeypatch.setattr(camera_server, "publish_audio_status", MagicMock())
    monkeypatch.setattr(camera_server, "get_turn_segments", lambda: [])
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
    backend.speak_text = MagicMock(side_effect=lambda *a, **k: camera_server.set_thinking(False))
    return backend, camera_server


def test_observed_external_busy_thinking_speaking_query_then_idle_45(monkeypatch):
    for kind in ('thinking', 'speaking', 'query'):
        clock = _install_clock(monkeypatch)
        mgr = SessionManager(idle_timeout=45.0)
        mgr.start_session()
        backend, camera_server = _make_backend(monkeypatch, mgr)
        if kind == 'query':
            backend.query_queue.empty.return_value = False
        else:
            camera_server.STATE[kind] = True
        backend.step_run_loop()
        assert mgr.get_state().busy_count == 1, kind
        clock.now += 120.0
        backend.step_run_loop()
        assert mgr.has_active_session() is True, kind
        assert mgr.get_state().busy_count == 1, kind
        backend.step_run_loop()
        assert mgr.get_state().busy_count == 1, kind
        if kind == 'query':
            backend.query_queue.empty.return_value = True
            camera_server.STATE['voice_query'] = ''
        else:
            camera_server.STATE[kind] = False
        backend.step_run_loop()
        assert mgr.get_state().busy_count == 0, kind
        assert mgr.has_active_session() is True, kind
        clock.now += 20.0
        backend.step_run_loop()
        assert mgr.has_active_session() is True, kind
        clock.now += 24.999
        backend.step_run_loop()
        assert mgr.has_active_session() is True, kind
        clock.now += 0.001
        backend.step_run_loop()
        assert mgr.has_active_session() is False, kind


def test_valid_stt_receipt_at_44_touches_and_46_stays_active(monkeypatch):
    clock = _install_clock(monkeypatch)
    mgr = SessionManager(idle_timeout=45.0)
    mgr.start_session()
    backend, camera_server = _make_backend(monkeypatch, mgr)
    original_touch = mgr.touch
    touch = MagicMock(side_effect=original_touch)
    monkeypatch.setattr(mgr, 'touch', touch, raising=False)
    sid = mgr.get_state().session_id
    clock.now += 44.0
    backend._on_listener_feedback({'session_token': ('session_id', sid), 'text': 'xin chào', 'kind': 'stt_receipt'})
    touch.assert_called_once_with(expected_session_id=sid)
    clock.now += 2.0
    backend.step_run_loop()
    assert mgr.has_active_session() is True


def test_ownerless_timeout_segment_not_pending_and_expires(monkeypatch):
    clock = _install_clock(monkeypatch)
    mgr = SessionManager(idle_timeout=45.0)
    mgr.start_session()
    backend, camera_server = _make_backend(monkeypatch, mgr)
    monkeypatch.setattr(camera_server, 'get_turn_segments', lambda: [{'status': 'timeout'}])
    clock.now += 44.999
    backend.step_run_loop()
    assert mgr.get_state().busy_count == 0
    assert mgr.has_active_session() is True
    clock.now += 0.001
    backend.step_run_loop()
    assert mgr.has_active_session() is False


def test_owner_bound_timeout_segment_keeps_pending_busy(monkeypatch):
    clock = _install_clock(monkeypatch)
    mgr = SessionManager(idle_timeout=45.0)
    owner_candidate = {
        "vision_epoch": "epoch_1",
        "identity_status": "ok",
        "face_detected": True,
        "face_count": 1,
        "face_ids": ["owner-face"],
        "captured_at_ms": 1000000,
    }
    state = mgr.start_session(owner_candidate=owner_candidate, now_wall=1000.0)
    assert state.owner_bound
    backend, camera_server = _make_backend(monkeypatch, mgr)
    monkeypatch.setattr(camera_server, 'get_turn_segments', lambda: [{'status': 'timeout'}])
    backend.step_run_loop()
    assert mgr.get_state().busy_count == 1
    # Owner thật vắng 46s; phiên owner-bound giữ policy timeout-pending cũ.
    camera_server.STATE["face_detected"] = False
    clock.now = 1046.0
    backend.step_run_loop()
    assert mgr.get_state().busy_count == 1


def test_stale_missing_and_final_receipts_do_not_touch(monkeypatch):
    clock = _install_clock(monkeypatch)
    mgr = SessionManager(idle_timeout=45.0)
    mgr.start_session()
    stale_sid = mgr.get_state().session_id
    mgr.end_session('switch')
    mgr.start_session()
    current_sid = mgr.get_state().session_id
    backend, camera_server = _make_backend(monkeypatch, mgr)
    touch = MagicMock()
    monkeypatch.setattr(mgr, 'touch', touch, raising=False)
    backend._on_listener_feedback({'session_token': ('session_id', stale_sid), 'text': 'stale', 'kind': 'stt_receipt'})
    backend._on_listener_feedback({'session_token': None, 'text': 'final', 'kind': 'stt_final'})
    touch.assert_not_called()
    assert mgr.get_state().session_id == current_sid


def test_busy_receipt_does_not_touch(monkeypatch):
    clock = _install_clock(monkeypatch)
    mgr = SessionManager(idle_timeout=45.0)
    mgr.start_session()
    backend, camera_server = _make_backend(monkeypatch, mgr)
    touch = MagicMock()
    monkeypatch.setattr(mgr, 'touch', touch, raising=False)
    camera_server.STATE['thinking'] = True
    sid = mgr.get_state().session_id
    backend._on_listener_feedback({'session_token': ('session_id', sid), 'text': 'busy'})
    touch.assert_not_called()


def test_idle_face_packet_does_not_keep_ownerless_session_alive(monkeypatch):
    clock = _install_clock(monkeypatch)
    mgr = SessionManager(idle_timeout=45.0)
    mgr.start_session()
    backend, camera_server = _make_backend(monkeypatch, mgr)
    backend._last_face_detected = True
    camera_server.STATE['face_detected'] = True
    clock.now += 45.001
    backend.step_run_loop()
    assert mgr.has_active_session() is False


def test_current_audio_terminal_played_failed_releases_busy_then_idle_45(monkeypatch):
    for status in ('played', 'failed'):
        clock = _install_clock(monkeypatch)
        mgr = SessionManager(idle_timeout=45.0)
        mgr.start_session()
        backend, camera_server = _make_backend(monkeypatch, mgr)
        backend._playing_segments = {'seg-1'}
        backend.step_run_loop()
        assert mgr.get_state().busy_count == 1, status
        backend._playing_segments = set()
        monkeypatch.setattr(camera_server, 'get_turn_segments', lambda s=status: [{'status': s}])
        clock.now += 15.0
        backend.step_run_loop()
        assert mgr.get_state().busy_count == 0, status
        assert mgr.has_active_session() is True, status
        clock.now += 15.0
        backend.step_run_loop()
        assert mgr.has_active_session() is True, status
        clock.now += 29.999
        backend.step_run_loop()
        assert mgr.has_active_session() is True, status
        clock.now += 0.001
        backend.step_run_loop()
        assert mgr.has_active_session() is False, status


def test_ownerless_boundary_wall_jump_and_no_implicit_delete(monkeypatch):
    clock = _install_clock(monkeypatch)
    mgr = SessionManager(idle_timeout=45.0)
    state = mgr.start_session()
    assert state.owner_bound is False
    clock.now = 1044.999
    assert mgr.is_expired(now_mono=clock.now) is False
    monkeypatch.setattr(session_manager_module.time, "time", lambda: 10**12)
    clock.now = 1045.0
    assert mgr.is_expired(now_mono=clock.now) is True
    assert mgr.has_active_session() is True


def test_ownerless_activity_refresh_and_idle_writes_do_not_refresh(monkeypatch):
    clock = _install_clock(monkeypatch)
    mgr = SessionManager(idle_timeout=45.0)
    state = mgr.start_session()
    start_idle = state.ownerless_idle_since_mono
    clock.now += 10.0
    mgr.ensure_session()
    mgr.mark_face_seen()
    mgr.touch(expected_session_id="stale-session")
    assert state.ownerless_idle_since_mono == start_idle
    mgr.touch(expected_session_id=state.session_id)
    assert state.ownerless_idle_since_mono == clock.now
    clock.now += 44.999
    assert mgr.is_expired(now_mono=clock.now) is False
    clock.now += 0.001
    assert mgr.is_expired(now_mono=clock.now) is True


def test_ownerless_processing_over_45_blocks_then_starts_new_idle(monkeypatch):
    clock = _install_clock(monkeypatch)
    mgr = SessionManager(idle_timeout=45.0)
    state = mgr.start_session()
    assert mgr.begin_busy(expected_session_id=state.session_id) is True
    clock.now += 120.0
    assert mgr.is_expired(now_mono=clock.now) is False
    assert mgr.is_owner_absent_expired(timeout=45.0, now_mono=clock.now) is False
    assert mgr.end_busy(expected_session_id=state.session_id) is True
    assert state.busy_count == 0
    assert state.ownerless_idle_since_mono == clock.now
    clock.now += 44.999
    assert mgr.is_expired(now_mono=clock.now) is False
    clock.now += 0.001
    assert mgr.is_expired(now_mono=clock.now) is True


def test_stale_completion_does_not_extend_new_ownerless_session(monkeypatch):
    clock = _install_clock(monkeypatch)
    mgr = SessionManager(idle_timeout=45.0)
    old = mgr.start_session()
    clock.now += 10.0
    new = mgr.start_session(force_new=True)
    assert new.session_id != old.session_id
    idle_after_new = new.ownerless_idle_since_mono
    mgr.touch(expected_session_id=old.session_id)
    assert mgr.begin_busy(expected_session_id=old.session_id) is False
    mgr.end_busy(expected_session_id=old.session_id)
    assert mgr.get_state().ownerless_idle_since_mono == idle_after_new
    assert mgr.get_state().busy_count == 0


def test_atomic_recheck_uses_ownerless_policy_and_reset_clears(monkeypatch):
    clock = _install_clock(monkeypatch)
    mgr = SessionManager(idle_timeout=45.0)
    state = mgr.start_session()
    clock.now += 46.0
    ended = mgr.try_expire_owner_absence(
        timeout=45.0, reason="ownerless_idle_timeout_45s", now_mono=clock.now
    )
    assert ended == state.session_id
    assert mgr.last_end_reason == "ownerless_idle_timeout_45s"
    assert mgr.has_active_session() is False
    fresh = mgr.start_session()
    assert fresh.ownerless_idle_since_mono == clock.now
    assert fresh.busy_count == 0


def test_bound_owner_still_expires_after_absence_despite_activity(monkeypatch):
    clock = _install_clock(monkeypatch)
    mgr = SessionManager(idle_timeout=45.0)
    state = mgr.start_session()
    state.owner_bound = True
    state.owner_present = False
    state.owner_missing_since_mono = clock.now
    state.last_vision_packet_mono = None
    clock.now += 10.0
    mgr.touch(expected_session_id=state.session_id)
    clock.now += 34.999
    assert mgr.is_owner_absent_expired(timeout=45.0, now_mono=clock.now) is False
    clock.now += 0.001
    assert mgr.is_owner_absent_expired(timeout=45.0, now_mono=clock.now) is True


def test_synchronous_dispatch_success_marks_busy_then_finally(monkeypatch):
    clock = _install_clock(monkeypatch)
    mgr = SessionManager(idle_timeout=45.0)
    mgr.start_session()
    backend, camera_server = _make_backend(monkeypatch, mgr)
    seen = {}

    def process(query):
        st = mgr.get_state()
        seen["query"] = query
        seen["busy"] = st.busy_count
        seen["session_id"] = st.session_id

    backend.process_question = MagicMock(side_effect=process)
    assert camera_server.publish_voice_query("xin chào") is True
    backend.step_run_loop()
    assert seen == {"query": "xin chào", "busy": 1, "session_id": mgr.get_state().session_id}
    st = mgr.get_state()
    assert st.busy_count == 0
    assert st.ownerless_idle_since_mono == clock.now


def test_synchronous_dispatch_error_still_ends_busy(monkeypatch):
    _install_clock(monkeypatch)
    mgr = SessionManager(idle_timeout=45.0)
    mgr.start_session()
    backend, camera_server = _make_backend(monkeypatch, mgr)
    backend.process_question = MagicMock(side_effect=RuntimeError("boom"))
    assert camera_server.publish_voice_query("lỗi") is True
    try:
        backend.step_run_loop()
    except RuntimeError:
        pass
    st = mgr.get_state()
    assert st is not None
    assert st.busy_count == 0


def test_synchronous_dispatch_cancel_ends_busy_for_captured_session(monkeypatch):
    _install_clock(monkeypatch)
    mgr = SessionManager(idle_timeout=45.0)
    mgr.start_session()
    backend, camera_server = _make_backend(monkeypatch, mgr)
    backend.process_question = MagicMock(side_effect=lambda query: mgr.end_session("cancelled"))
    assert camera_server.publish_voice_query("hủy") is True
    backend.step_run_loop()
    assert mgr.has_active_session() is False


def test_no_query_pending_audio_busy_transitions_on_terminal(monkeypatch):
    clock = _install_clock(monkeypatch)
    mgr = SessionManager(idle_timeout=45.0)
    mgr.start_session()
    backend, camera_server = _make_backend(monkeypatch, mgr)
    backend._playing_segments = {"seg-1"}
    backend.step_run_loop()
    st = mgr.get_state()
    assert st.busy_count == 1
    clock.now += 120.0
    backend.step_run_loop()
    assert mgr.has_active_session() is True
    backend._playing_segments.clear()
    backend.step_run_loop()
    st = mgr.get_state()
    assert st is not None
    assert st.busy_count == 0
