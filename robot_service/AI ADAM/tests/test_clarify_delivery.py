"""Test nhánh __clarify__ trong RobotBackend.step_run_loop.

Mục tiêu: khi Voice Listener gửi marker __clarify__ (STT mơ hồ giữa nhiều
lựa chọn), backend phải phát câu hỏi lại ngắn bằng tiếng Việt, giữ nguyên
session và trạng thái listening, KHÔNG gọi process_question và KHÔNG tạo
lượt người dùng giả.

Test này không phụ thuộc transcript cụ thể; chỉ kiểm tra hành vi routing.
"""

from __future__ import annotations

import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest


# Đảm bảo import được robot_backend từ thư mục AI ADAM.
AI_ADAM_DIR = Path(__file__).resolve().parents[1]
if str(AI_ADAM_DIR) not in sys.path:
    sys.path.insert(0, str(AI_ADAM_DIR))


@pytest.fixture()
def backend_stub(monkeypatch):
    """Tạo RobotBackend tối giản, không khởi động dịch vụ thật."""
    import robot_backend as rb
    from queue import Queue

    # Tránh mọi side effect khi khởi tạo RobotBackend.
    monkeypatch.setattr(rb, "log", lambda *a, **k: None, raising=False)

    backend = rb.RobotBackendService.__new__(rb.RobotBackendService)

    # Session manager giả.
    session_manager = MagicMock()
    session_manager.is_owner_absent_expired.return_value = False
    backend.assistant = MagicMock()
    backend.assistant.session_manager = session_manager

    # WebSocket server giả.
    backend.ws_server = MagicMock()

    # Camera server giả với STATE_LOCK và STATE.
    import threading

    camera_server = MagicMock()
    camera_server.STATE_LOCK = threading.Lock()
    camera_server.STATE = {
        "conversation_active": True,
        "face_detected": False,
        "thinking": False,
        "speaking": False,
    }
    camera_server.get_turn_segments.return_value = []
    backend.camera_server = camera_server

    # Ghi lại các lời gọi quan trọng.
    backend.speak_text = MagicMock()
    backend.process_question = MagicMock()
    backend._dispatch_runtime_emotion = MagicMock()

    # Trạng thái nội bộ cần cho step_run_loop.
    backend._last_face_detected = False
    backend._last_conversation_active = True

    # Hàng đợi truy vấn và trạng thái phát TTS/segment.
    backend.query_queue = Queue()
    backend._playing_segments = set()

    return backend


def _run_step(backend, query):
    """Gọi step_run_loop với các tham số tối thiểu."""
    backend.camera_server.claim_voice_query.return_value = query
    backend.step_run_loop()


def test_clarify_streak_bounded_after_second_marker(backend_stub):
    """Marker __clarify__ lặp lại lần hai không phát TTS vô hạn."""
    backend = backend_stub

    _run_step(backend, "__clarify__")
    _run_step(backend, "__clarify__")

    backend.process_question.assert_not_called()
    # Chỉ hỏi lại đúng một lần cho chuỗi marker liên tiếp.
    assert backend.speak_text.call_count == 1
    backend.assistant.session_manager.ensure_session.assert_called()
    backend.assistant.session_manager.touch.assert_called()
    # Trạng thái listening vẫn được phát cho cả hai marker.
    assert backend.ws_server.send_state.call_count >= 2
    _, kwargs = backend.ws_server.send_state.call_args
    assert kwargs.get("listening") is True
    assert kwargs.get("conversation_active") is True


def test_clarify_second_marker_emits_unresolved_state(backend_stub):
    """Marker lặp phát trạng thái chưa giải quyết, không tạo lượt giả."""
    backend = backend_stub

    _run_step(backend, "__clarify__")
    _run_step(backend, "__clarify__")

    assert getattr(backend, "_clarify_unresolved", False) is True
    last_kwargs = backend.ws_server.send_state.call_args.kwargs
    assert last_kwargs.get("clarify_unresolved") is True
    backend.process_question.assert_not_called()


def test_clarify_streak_resets_on_greeting(backend_stub):
    """Lời chào đặt lại chuỗi clarify để hỏi lại được lần nữa."""
    backend = backend_stub

    _run_step(backend, "__clarify__")
    _run_step(backend, "__clarify__")
    assert getattr(backend, "_clarify_streak", 0) == 2

    _run_step(backend, "__greeting__")
    assert getattr(backend, "_clarify_streak", 0) == 0

    _run_step(backend, "__clarify__")
    assert getattr(backend, "_clarify_streak", 0) == 1


def test_clarify_streak_resets_on_normal_query(backend_stub):
    """Truy vấn bình thường đặt lại chuỗi clarify."""
    backend = backend_stub

    _run_step(backend, "__clarify__")
    _run_step(backend, "__clarify__")
    assert getattr(backend, "_clarify_streak", 0) == 2

    _run_step(backend, "Xin chào Adam")
    assert getattr(backend, "_clarify_streak", 0) == 0
    backend.process_question.assert_called_once()


def test_clarify_marker_speaks_repeat_request(backend_stub):
    """__clarify__ phải phát câu hỏi lại, không gọi process_question."""
    backend = backend_stub


def _make_normalizer_backend():
    """Tạo backend tối giản chỉ để test _normalize_stt_query."""
    import robot_backend as rb

    backend = rb.RobotBackendService.__new__(rb.RobotBackendService)
    return backend


def test_normalize_cad_variant_with_domain_context():
    """"vẽ két" + domain marker -> "vẽ CAD"."""
    backend = _make_normalizer_backend()
    assert backend._normalize_stt_query("vẽ két") == "vẽ CAD"
    assert backend._normalize_stt_query("lập trình PLC và vẽ ket") == "lập trình PLC và vẽ CAD"
    assert backend._normalize_stt_query("ngành Cơ khí dạy vẽ cát") == "ngành Cơ khí dạy vẽ CAD"


def test_normalize_keeps_raw_without_domain_context():
    """Không có domain marker thì giữ nguyên văn."""
    backend = _make_normalizer_backend()
    assert backend._normalize_stt_query("cho tôi một cái két sắt") == "cho tôi một cái két sắt"
    assert backend._normalize_stt_query("con mèo kêu meo meo") == "con mèo kêu meo meo"


def test_normalize_does_not_touch_unrelated_tokens():
    """Không thay token không phải biến thể CAD."""
    backend = _make_normalizer_backend()
    assert backend._normalize_stt_query("vẽ hình tròn") == "vẽ hình tròn"
    assert backend._normalize_stt_query("lập trình PLC") == "lập trình PLC"


def test_normalize_preserves_existing_cad():
    """CAD đã đúng thì giữ nguyên."""
    backend = _make_normalizer_backend()
    assert backend._normalize_stt_query("vẽ CAD") == "vẽ CAD"
    assert backend._normalize_stt_query("học CAD và PLC") == "học CAD và PLC"


def test_normalize_empty_and_none_safe():
    """Đầu vào rỗng/None không lỗi."""
    backend = _make_normalizer_backend()
    assert backend._normalize_stt_query("") == ""
    assert backend._normalize_stt_query(None) is None


def test_clarify_marker_speaks_repeat_request_body(backend_stub):
    """__clarify__ phải phát câu hỏi lại, không gọi process_question."""
    backend = backend_stub

    _run_step(backend, "__clarify__")

    # Không được route sang process_question.
    backend.process_question.assert_not_called()

    # Phải phát TTS đúng một lần với nội dung hỏi lại tiếng Việt.
    assert backend.speak_text.call_count == 1
    spoken = backend.speak_text.call_args[0][0]
    assert isinstance(spoken, str) and spoken.strip()
    lowered = spoken.lower()
    assert "nói lại" in lowered or "nghe rõ" in lowered or "nhắc lại" in lowered

    # Session phải được giữ và touch.
    backend.assistant.session_manager.ensure_session.assert_called()
    backend.assistant.session_manager.touch.assert_called()

    # Trạng thái listening vẫn bật, conversation vẫn active.
    backend.ws_server.send_state.assert_called()
    _, kwargs = backend.ws_server.send_state.call_args
    assert kwargs.get("listening") is True
    assert kwargs.get("conversation_active") is True


def test_clarify_marker_does_not_create_fake_user_turn(backend_stub):
    """__clarify__ không được ghi lượt người dùng giả vào session."""
    backend = backend_stub

    _run_step(backend, "__clarify__")

    # Không có API nào ghi user turn được gọi trên assistant.
    for attr in ("add_user_message", "append_user", "record_user_turn"):
        if hasattr(backend.assistant, attr):
            getattr(backend.assistant, attr).assert_not_called()

    # process_question là đường duy nhất tạo lượt người dùng thật.
    backend.process_question.assert_not_called()


def test_session_activation_emits_state_transition(backend_stub):
    """Khi phiên chuyển sang active, backend phải phát state transition.

    Regression: wake+query trong cùng một gói STT mở conversation_active=true
    nhưng tablet không nhận được state(listening=true, conversation_active=true)
    nên giữ _isConversationActive=false và reset idle timer sai.
    """
    backend = backend_stub
    # Mô phỏng phiên vừa được mở bởi wake+query trong cùng gói STT.
    backend._last_conversation_active = False
    backend.camera_server.STATE["conversation_active"] = True

    _run_step(backend, "Xin chào Adam")

    # Phải có ít nhất một lần gửi state với conversation_active=True.
    active_calls = [
        call
        for call in backend.ws_server.send_state.call_args_list
        if call.kwargs.get("conversation_active") is True
        and call.kwargs.get("listening") is True
    ]
    assert active_calls, "Thiếu state transition conversation_active=True"


def test_session_activation_state_not_spammed(backend_stub):
    """State transition chỉ phát khi phiên chuyển từ inactive sang active."""
    backend = backend_stub
    backend._last_conversation_active = False
    backend.camera_server.STATE["conversation_active"] = True

    _run_step(backend, "Xin chào Adam")
    first_count = len(
        [
            call
            for call in backend.ws_server.send_state.call_args_list
            if call.kwargs.get("conversation_active") is True
        ]
    )
    assert first_count >= 1

    # Lượt kế tiếp khi phiên vẫn active không được phát lại state transition.
    backend.camera_server.claim_voice_query.return_value = None
    backend.step_run_loop()
    second_count = len(
        [
            call
            for call in backend.ws_server.send_state.call_args_list
            if call.kwargs.get("conversation_active") is True
        ]
    )
    assert second_count == first_count


def test_greeting_marker_still_routes_to_greeting(backend_stub):
    """Đảm bảo nhánh __greeting__ không bị ảnh hưởng bởi thay đổi."""
    backend = backend_stub

    _run_step(backend, "__greeting__")

    backend.process_question.assert_not_called()
    assert backend.speak_text.call_count == 1
    spoken = backend.speak_text.call_args[0][0]
    assert "Adam" in spoken


def test_normal_query_still_routes_to_process_question(backend_stub):
    """Câu hỏi thường vẫn phải đi qua process_question."""
    backend = backend_stub

    _run_step(backend, "Cơ điện tử là gì?")

    backend.process_question.assert_called_once_with("Cơ điện tử là gì?")
    backend.speak_text.assert_not_called()
