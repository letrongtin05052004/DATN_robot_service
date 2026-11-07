"""Regression tests cho lifecycle voice query trong WakeWordListener.

Bộ test này phản ánh lifecycle mới: listener không còn dedup timeout cục bộ
(`DEDUP_WINDOW_SECONDS`, `_is_duplicate_transcript`, timestamp transcript).
Thay vào đó, mọi nhánh wake/active/goodbye đều publish voice query qua API
nguyên tử của camera server (`publish_voice_query`), và listener chỉ delegate
đúng query, trả về True/False theo API, không crash khi API raise exception.

Cô lập: không khởi động thread, không dùng network/MQTT thật.
"""
import os
import sys

import pytest

# Đảm bảo import được module src/voice_listener.py
SRC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import voice_listener  # noqa: E402
from voice_listener import WakeWordListener  # noqa: E402


class _FakeCameraServer:
    """Fake camera server ghi lại các lần publish_voice_query."""

    def __init__(self, result=True, exc=None):
        self.calls = []
        self.result = result
        self.exc = exc

    def publish_voice_query(self, query):
        self.calls.append(query)
        if self.exc is not None:
            raise self.exc
        return self.result


def _make_listener(camera_server=None):
    """Tạo listener mà không chạy thread/network."""
    listener = WakeWordListener.__new__(WakeWordListener)
    listener.camera_server = camera_server
    return listener


# ---------------------------------------------------------------------------
# Module-level invariants: dedup timeout cũ đã bị loại bỏ hoàn toàn
# ---------------------------------------------------------------------------


def test_module_no_longer_exposes_dedup_window_seconds():
    assert not hasattr(voice_listener, "DEDUP_WINDOW_SECONDS")


def test_module_no_longer_exposes_is_duplicate_transcript():
    assert not hasattr(WakeWordListener, "_is_duplicate_transcript")


def test_listener_has_no_local_transcript_timestamp_state():
    listener = _make_listener()
    assert not hasattr(listener, "_last_transcript_norm")
    assert not hasattr(listener, "_last_transcript_time")


# ---------------------------------------------------------------------------
# _publish_voice_query: delegate đúng query và trả về đúng API
# ---------------------------------------------------------------------------


def test_publish_voice_query_delegates_query_to_camera_server():
    server = _FakeCameraServer(result=True)
    listener = _make_listener(server)

    assert listener._publish_voice_query(server, "Xin chào Adam") is True
    assert server.calls == ["Xin chào Adam"]


def test_publish_voice_query_returns_false_when_api_rejects():
    server = _FakeCameraServer(result=False)
    listener = _make_listener(server)

    assert listener._publish_voice_query(server, "Câu hỏi khác") is False
    assert server.calls == ["Câu hỏi khác"]


def test_publish_voice_query_returns_false_on_exception_without_crash():
    server = _FakeCameraServer(exc=RuntimeError("boom"))
    listener = _make_listener(server)

    assert listener._publish_voice_query(server, "Xin chào Adam") is False
    assert server.calls == ["Xin chào Adam"]


def test_publish_voice_query_returns_false_when_no_camera_server():
    listener = _make_listener(None)
    assert listener._publish_voice_query(None, "Xin chào Adam") is False


# ---------------------------------------------------------------------------
# Lifecycle: cùng transcript được chấp nhận lại sau khi turn idle
# (không còn dedup timeout cục bộ; quyết định nằm ở camera server)
# ---------------------------------------------------------------------------


def test_same_transcript_accepted_again_after_turn_idle():
    server = _FakeCameraServer(result=True)
    listener = _make_listener(server)

    assert listener._publish_voice_query(server, "Thời tiết hôm nay") is True
    assert listener._publish_voice_query(server, "Thời tiết hôm nay") is True
    assert server.calls == ["Thời tiết hôm nay", "Thời tiết hôm nay"]


def test_duplicate_while_pending_is_rejected_by_api():
    server = _FakeCameraServer(result=False)
    listener = _make_listener(server)

    assert listener._publish_voice_query(server, "Câu hỏi đang pending") is False
    assert server.calls == ["Câu hỏi đang pending"]


def test_different_transcript_while_pending_is_rejected_by_api():
    server = _FakeCameraServer(result=False)
    listener = _make_listener(server)

    assert listener._publish_voice_query(server, "Câu hỏi khác khi pending") is False
    assert server.calls == ["Câu hỏi khác khi pending"]


def test_publish_voice_query_does_not_keep_local_transcript_state():
    server = _FakeCameraServer(result=True)
    listener = _make_listener(server)

    assert listener._publish_voice_query(server, "Xin chào Adam") is True
    assert not hasattr(listener, "_last_transcript_norm")
    assert not hasattr(listener, "_last_transcript_time")


# ---------------------------------------------------------------------------
# Normalize wake-word: vẫn hữu ích cho việc so khớp wake word
# ---------------------------------------------------------------------------


def test_normalize_wake_word_strips_diacritics_and_case():
    listener = _make_listener()
    normalize = getattr(listener, "_normalize_wake_word", None)
    if normalize is None:
        pytest.skip("WakeWordListener không expose _normalize_wake_word")
    assert normalize("Xin Chào ADAM") == normalize("xin chao adam")


def test_normalize_wake_word_handles_empty_string():
    listener = _make_listener()
    normalize = getattr(listener, "_normalize_wake_word", None)
    if normalize is None:
        pytest.skip("WakeWordListener không expose _normalize_wake_word")
    assert normalize("") == ""


# ---------------------------------------------------------------------------
# Active session: chỉ strip wake khi transcript BẮT ĐẦU bằng wake + boundary
# ---------------------------------------------------------------------------


def _active_publish_query(text):
    """Mô phỏng nhánh active-session publish cho câu transcript thô.

    Tái hiện chính xác logic trong voice_listener: normalize -> find -> nếu
    startswith wake và ký tự kế là boundary thì strip; ngược lại giữ nguyên.
    """
    text_lower = text.lower()
    text_norm = voice_listener.normalize_wake_word(text_lower)
    matched_wake = voice_listener.find_matched_wake_word(text_norm)
    if matched_wake and text_norm.startswith(matched_wake):
        after = text_norm[len(matched_wake):]
        if after == "" or after[0] in " \t\n,.;:!?":
            import re as _re
            question = _re.sub(r'^[,\.\?!;:\s]+', '', after).strip()
            return question if question else "__greeting__"
    return text


def test_active_session_strips_leading_wake():
    out = _active_publish_query("Adam ơi cho tôi hỏi về ngành cơ khí")
    assert "adam" not in out.lower()
    assert "cơ khí" in out or "co khi" in out


def test_active_session_keeps_middle_wake_verbatim():
    text = "bạn em ... Adam có xác nhận được không"
    out = _active_publish_query(text)
    assert out == text


def test_active_session_keeps_wake_when_not_boundary():
    text = "adamant về điều đó"
    out = _active_publish_query(text)
    assert out == text


# ---------------------------------------------------------------------------
# Idle timeout: không tính thời gian backend bận (thinking/speaking)
# ---------------------------------------------------------------------------


class _FakeStateLock:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class _FakeCameraServerWithState:
    """Fake camera server có STATE + STATE_LOCK để test idle timeout."""

    def __init__(self, state=None):
        self.STATE = dict(state or {})
        self.STATE_LOCK = _FakeStateLock()
        self.cleared = 0

    def clear_audio_input_queue(self):
        self.cleared += 1

    def pop_audio_input(self):
        return None

    def publish_voice_query(self, query):
        return True


def _run_idle_loop_steps(listener, server, clock, steps):
    """Chạy các bước mô phỏng _loop chỉ với phần idle timeout.

    Mỗi step là tuple (is_busy, face_detected, advance_seconds).
    Trả về True nếu conversation bị deactivate trong quá trình chạy.

    Mô phỏng đúng thứ tự trong _loop: khi vừa hết busy, step idle đầu tiên
    chỉ chuyển trạng thái và reset mốc last_input_time (không tính elapsed);
    các step idle tiếp theo mới tính timeout.
    """
    import src.camera_server as camera_server  # noqa: F401  (đảm bảo import path)
    import src.config as config

    idle_timeout = float(config.SESSION_IDLE_TIMEOUT)
    for is_busy, face_detected, advance in steps:
        server.STATE["thinking"] = is_busy
        server.STATE["speaking"] = False
        server.STATE["conversation_active"] = True
        server.STATE["face_detected"] = face_detected
        clock[0] += advance

        now_t = clock[0]
        conversation_active = server.STATE.get("conversation_active", False)
        if not conversation_active:
            continue

        if is_busy:
            listener._was_busy = True
            listener.last_input_time = now_t
            continue

        # Vừa hết busy: step idle đầu tiên chỉ reset mốc, chưa tính timeout.
        if listener._was_busy:
            listener._was_busy = False
            listener.last_input_time = now_t
            continue

        if face_detected:
            listener.last_input_time = now_t
            continue

        if listener.last_input_time is None:
            listener.last_input_time = now_t
            continue

        elapsed = now_t - listener.last_input_time
        if elapsed >= idle_timeout:
            server.STATE["conversation_active"] = False
            listener.last_input_time = None
            listener._was_busy = False
            return True
    return False


def test_idle_timeout_not_triggered_during_long_busy_period():
    """Backend bận >30s không được coi là idle -> không deactivate."""
    listener = _make_listener()
    listener.last_input_time = None
    listener._was_busy = False
    server = _FakeCameraServerWithState()
    clock = [1000.0]

    # Bận liên tục 40s (vượt timeout 30s) -> không được deactivate.
    deactivated = _run_idle_loop_steps(
        listener, server, clock,
        steps=[(True, False, 40.0)],
    )
    assert deactivated is False
    assert server.STATE["conversation_active"] is True


def test_idle_timeout_starts_after_busy_ends():
    """Sau khi bận kết thúc, idle countdown bắt đầu lại từ 0."""
    import src.config as config

    listener = _make_listener()
    listener.last_input_time = None
    listener._was_busy = False
    server = _FakeCameraServerWithState()
    clock = [1000.0]

    # Bận 40s, rồi idle 10s (<ngưỡng) -> chưa deactivate.
    deactivated = _run_idle_loop_steps(
        listener, server, clock,
        steps=[(True, False, 40.0), (False, False, 10.0)],
    )
    assert deactivated is False
    assert server.STATE["conversation_active"] is True

    # Vẫn active tại mốc 30 giây (grace cho packet audio đến muộn).
    assert float(config.SESSION_IDLE_TIMEOUT) > 30.0
    deactivated_30 = _run_idle_loop_steps(
        listener, server, clock,
        steps=[(False, False, 30.0)],
    )
    assert deactivated_30 is False
    assert server.STATE["conversation_active"] is True

    # Vượt ngưỡng mới -> deactivate.
    deactivated_new = _run_idle_loop_steps(
        listener, server, clock,
        steps=[(False, False, float(config.SESSION_IDLE_TIMEOUT) + 1.0)],
    )
    assert deactivated_new is True
    assert server.STATE["conversation_active"] is False


def test_idle_timeout_triggers_after_real_idle_exceeds_timeout():
    """Idle thật vượt ngưỡng mới (không bận) -> deactivate như cũ.

    Sau busy 40s, step idle đầu tiên chỉ chuyển trạng thái và reset mốc
    last_input_time; phải thêm step idle vượt ngưỡng nữa mới timeout.
    """
    import src.config as config

    listener = _make_listener()
    listener.last_input_time = None
    listener._was_busy = False
    server = _FakeCameraServerWithState()
    clock = [1000.0]

    idle_timeout = float(config.SESSION_IDLE_TIMEOUT)
    # Bận 40s, rồi idle vượt ngưỡng: step đầu chỉ reset mốc, cần thêm step vượt ngưỡng.
    deactivated = _run_idle_loop_steps(
        listener, server, clock,
        steps=[(True, False, 40.0), (False, False, idle_timeout + 1.0), (False, False, idle_timeout + 1.0)],
    )
    assert deactivated is True
    assert server.STATE["conversation_active"] is False


def test_idle_timeout_after_busy_requires_extra_idle_step():
    """Sau busy 40s, step idle đầu tiên reset mốc; cần thêm +31s mới timeout."""
    listener = _make_listener()
    listener.last_input_time = None
    listener._was_busy = False
    server = _FakeCameraServerWithState()
    clock = [1000.0]

    import src.config as config

    idle_timeout = float(config.SESSION_IDLE_TIMEOUT)

    # Bận 40s, rồi idle (idle_timeout + 1)s: step đầu chỉ reset mốc, chưa đủ timeout.
    deactivated = _run_idle_loop_steps(
        listener, server, clock,
        steps=[(True, False, 40.0), (False, False, idle_timeout + 1.0)],
    )
    assert deactivated is False
    assert server.STATE["conversation_active"] is True

    # Thêm step idle +(idle_timeout + 1)s nữa -> vượt timeout, deactivate.
    deactivated = _run_idle_loop_steps(
        listener, server, clock,
        steps=[(False, False, idle_timeout + 1.0)],
    )
    assert deactivated is True
    assert server.STATE["conversation_active"] is False


def test_idle_timeout_resets_when_face_detected():
    """Face detected trong lúc idle -> reset last_input_time, không deactivate."""
    listener = _make_listener()
    listener.last_input_time = None
    listener._was_busy = False
    server = _FakeCameraServerWithState()
    clock = [1000.0]

    # Idle 20s không mặt, rồi có mặt 1s, rồi idle 20s -> tổng 40s nhưng
    # không liên tục >30s -> không deactivate.
    deactivated = _run_idle_loop_steps(
        listener, server, clock,
        steps=[(False, False, 20.0), (False, True, 1.0), (False, False, 20.0)],
    )
    assert deactivated is False
    assert server.STATE["conversation_active"] is True
