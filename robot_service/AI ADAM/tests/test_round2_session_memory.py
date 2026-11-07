"""Round-2 tests for session speech context helpers."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from session_speech_context import (  # noqa: E402
    capture_pending,
    local_archive_recall,
    resolve_pending_correction,
)
from conversation.session_state import SessionState  # noqa: E402
from conversation.session_manager import SessionManager  # noqa: E402


def _state(session_id: str = "s1") -> SessionState:
    return SessionState(session_id=session_id)


def _plain_safe(allow: bool):
    def safe(_text: str) -> bool:
        return allow

    return safe


def _make_safe_text(allow: bool):
    return _plain_safe(allow)


def test_capture_requires_term_and_request():
    st = _state()
    user_q = "thuật ngữ PLC là gì"
    assist = "Adam chưa rõ thuật ngữ PLC, bạn nói lại giúp Adam nhé."
    assert capture_pending(st, user_q, assist) is not None
    st2 = _state("s2")
    assert capture_pending(st2, user_q, "Đây là một khẳng định.") is None
    st3 = _state("s3")
    assert capture_pending(st3, user_q, assist) is None or st3.pending_clarification["heard_term"] == "PLC"


def test_capture_titan_robot_case_without_manual_pending_override():
    st = _state()
    user_q = "Lập trình Titan cho robot bắt đầu thế nào?"
    assist = (
        "Adam chưa rõ thuật ngữ Titan, bạn nói lại giúp Adam nhé."
    )
    pending = capture_pending(st, user_q, assist)
    assert pending is not None
    assert pending["heard_term"] == "Titan"
    assert pending["original_user_question"] == user_q


def test_repeated_clarification_keeps_original():
    st = _state()
    user_q = "thuật ngữ Python là gì"
    assist = "Adam chưa rõ thuật ngữ Python, bạn nói lại giúp Adam nhé."
    first = capture_pending(st, user_q, assist)
    assert first is not None
    original = first["original_user_question"]
    second = capture_pending(st, user_q, assist)
    assert second is not None
    assert second["original_user_question"] == original


def test_resolve_anchored_correction_replaces_bounded_term():
    st = _state()
    user_q = "titan là gì"
    assist = "Adam chưa rõ thuật ngữ titan, bạn nói lại giúp Adam nhé."
    assert capture_pending(st, user_q, assist) is not None
    cand = resolve_pending_correction(st, "không phải titan, ý mình nói là Python")
    assert cand == "Python là gì"


def test_resolve_rejects_extra_clauses():
    st = _state()
    st.pending_clarification = {
        "session_id": "s1",
        "original_user_question": "titan là gì",
        "assistant_question": "?",
        "heard_term": "titan",
    }
    assert resolve_pending_correction(st, "ý mình nói là Java và còn nữa") is None
    assert resolve_pending_correction(st, "ý mình nói là Java,") is None


def test_resolve_anchored_rejects_mismatched_heard_term():
    st = _state()
    st.pending_clarification = {
        "session_id": "s1",
        "original_user_question": "titan là gì",
        "assistant_question": "?",
        "heard_term": "titan",
    }
    assert resolve_pending_correction(st, "không phải aiot, ý mình nói là Python") is None


def test_resolve_bare_term_any_known_technical_when_pending_clear():
    st = _state()
    st.pending_clarification = {
        "session_id": "s1",
        "original_user_question": "aiot là gì",
        "assistant_question": "?",
        "heard_term": "aiot",
    }
    assert resolve_pending_correction(st, "AIoT") == "AIoT là gì"
    assert resolve_pending_correction(st, "Python") == "Python là gì"
    assert resolve_pending_correction(st, "NotATerm") is None


def test_resolve_ignores_stale_session():
    st = _state("new")
    st.pending_clarification = {
        "session_id": "old",
        "original_user_question": "titan là gì",
        "assistant_question": "?",
        "heard_term": "titan",
    }
    assert resolve_pending_correction(st, "ý mình nói là Python") is None


def test_local_recall_first_user_turn_via_manager():
    mgr = SessionManager(max_turns=6)
    state = mgr.start_session()
    for i in range(50):
        mgr.add_message("user", "câu hỏi " + str(i))
        mgr.add_message("assistant", "trả lời " + str(i))
    st = mgr.get_state()
    assert st is not None and st.session_id == state.session_id
    recalled = local_archive_recall(st, "câu đầu tiên tôi hỏi gì", _make_safe_text(True))
    assert recalled == "câu hỏi 0"


def test_local_recall_last_user_turn():
    mgr = SessionManager(max_turns=6)
    mgr.start_session()
    for i in range(50):
        mgr.add_message("user", "hỏi " + str(i))
        mgr.add_message("assistant", "đáp " + str(i))
    st = mgr.get_state()
    recalled = local_archive_recall(st, "tôi vừa hỏi gì", _make_safe_text(True))
    assert recalled == "hỏi 49"


def test_local_recall_assistant_role_adam():
    mgr = SessionManager(max_turns=6)
    mgr.start_session()
    mgr.add_message("user", "câu người dùng")
    mgr.add_message("assistant", "câu trợ lý")
    st = mgr.get_state()
    recalled = local_archive_recall(st, "Adam vừa hỏi gì", _make_safe_text(True))
    assert recalled == "câu trợ lý"


def test_local_recall_middle_user_turn():
    mgr = SessionManager(max_turns=6)
    mgr.start_session()
    for i in range(50):
        mgr.add_message("user", "câu hỏi " + str(i))
        mgr.add_message("assistant", "trả lời " + str(i))
    st = mgr.get_state()
    recalled = local_archive_recall(st, "câu thứ 20 tôi hỏi gì", _make_safe_text(True))
    assert recalled == "câu hỏi 19"


def test_local_recall_middle_assistant_turn():
    mgr = SessionManager(max_turns=6)
    mgr.start_session()
    for i in range(50):
        mgr.add_message("user", "câu hỏi " + str(i))
        mgr.add_message("assistant", "trả lời " + str(i))
    st = mgr.get_state()
    recalled = local_archive_recall(st, "Adam trả lời câu thứ 20 thế nào", _make_safe_text(True))
    assert recalled == "trả lời 19"


def test_local_recall_unsafe_ordinal_does_not_renumber():
    def selective_safe(content: str) -> bool:
        return content != "câu hỏi 1"

    mgr = SessionManager(max_turns=6)
    mgr.start_session()
    for i in range(20):
        mgr.add_message("user", "câu hỏi " + str(i))
        mgr.add_message("assistant", "trả lời " + str(i))
    st = mgr.get_state()
    assert local_archive_recall(st, "câu thứ 1 tôi hỏi gì", selective_safe) == "câu hỏi 0"
    assert local_archive_recall(st, "câu thứ 2 tôi hỏi gì", selective_safe) is None
    assert local_archive_recall(st, "câu thứ 3 tôi hỏi gì", selective_safe) == "câu hỏi 2"


def test_local_recall_ordinal_out_of_range_returns_none():
    mgr = SessionManager(max_turns=6)
    mgr.start_session()
    for i in range(3):
        mgr.add_message("user", "u" + str(i))
        mgr.add_message("assistant", "a" + str(i))
    st = mgr.get_state()
    assert local_archive_recall(st, "câu thứ 10 tôi hỏi gì", _make_safe_text(True)) is None


def test_local_recall_missing_callback_fails_closed():
    st = _state()
    st.session_transcript = [{"role": "user", "content": "câu cũ"}]
    assert local_archive_recall(st, "tôi vừa hỏi gì", None) is None


def test_local_recall_blocked_entry_excluded():
    st = _state()
    st.session_transcript = [
        {"role": "user", "content": "câu bị chặn"},
        {"role": "user", "content": "câu an toàn"},
    ]

    def safe(text: str) -> bool:
        return "bị chặn" not in text

    recalled = local_archive_recall(st, "tôi vừa hỏi gì", safe)
    assert recalled == "câu an toàn"


def test_local_recall_no_antecedent_returns_none():
    st = _state()
    st.session_transcript = []
    assert local_archive_recall(st, "câu đầu tiên tôi hỏi gì", _make_safe_text(True)) is None


def test_local_recall_new_topic_not_matched():
    st = _state()
    st.session_transcript = [{"role": "user", "content": "hỏi cũ"}]
    assert local_archive_recall(st, "thuật ngữ PLC là gì", _make_safe_text(True)) is None


def test_local_recall_skips_previous_recall_question():
    st = _state()
    st.session_transcript = [
        {"role": "user", "content": "tôi vừa hỏi gì"},
        {"role": "user", "content": "câu hỏi thật"},
    ]
    assert local_archive_recall(st, "tôi vừa hỏi gì", _make_safe_text(True)) == "câu hỏi thật"


def test_assistant_recall_includes_followup_but_stops_at_raw_boundaries():
    st = _state()
    st.session_transcript = [
        {'role': 'user', 'content': 'Câu trước'},
        {'role': 'assistant', 'content': 'Không ghép câu cũ.'},
        {'role': 'user', 'content': 'Câu bị chặn'},
        {'role': 'assistant', 'content': 'Ngành Cơ khí học 4,5 năm.'},
        {'role': 'assistant', 'content': 'Bạn cứ hỏi thêm nhé.'},
    ]
    def safe(text):
        return text != 'Câu bị chặn' and text != 'Nội dung không an toàn.'
    expected = 'Ngành Cơ khí học 4,5 năm. Bạn cứ hỏi thêm nhé.'
    assert local_archive_recall(st, 'Adam vừa nói gì?', safe) == expected
    assert len(st.session_transcript) == 5
    st.session_transcript.insert(4, {'role': 'assistant', 'content': 'Nội dung không an toàn.'})
    assert local_archive_recall(st, 'Adam vừa nói gì?', safe) == 'Bạn cứ hỏi thêm nhé.'
    st.session_transcript[4] = {'role': 'assistant', 'content': 'Nhắc lại cũ', 'kind': 'recall_meta'}
    assert local_archive_recall(st, 'Adam vừa nói gì?', safe) == 'Bạn cứ hỏi thêm nhé.'


def test_grouped_assistant_recall_rechecks_combined_safety():
    st = _state()
    st.session_transcript = [
        {'role': 'assistant', 'content': 'Đoạn đầu'},
        {'role': 'assistant', 'content': 'Đoạn sau'},
    ]
    def safe(text):
        return text != 'Đoạn đầu Đoạn sau'
    assert local_archive_recall(st, 'Adam vừa nói gì?', safe) is None


def test_assistant_recall_ignores_followup_of_recall_meta_turn():
    st = _state()
    st.session_transcript = [
        {'role': 'user', 'content': 'Ngành Cơ khí học mấy năm?'},
        {'role': 'assistant', 'content': 'Học 4,5 năm.'},
        {'role': 'user', 'content': 'Câu đầu tiên tôi hỏi gì?', 'kind': 'recall_meta'},
        {'role': 'assistant', 'content': 'Bạn đã hỏi: Ngành Cơ khí học mấy năm?', 'kind': 'recall_meta'},
        {'role': 'assistant', 'content': 'Bạn cứ hỏi thêm nhé.'},
    ]
    assert local_archive_recall(st, 'Adam vừa nói gì?', _make_safe_text(True)) == 'Học 4,5 năm.'
    st.session_transcript.extend([
        {'role': 'user', 'content': 'Câu hỏi mới'},
        {'role': 'assistant', 'content': 'Câu trả lời mới'},
    ])
    assert local_archive_recall(st, 'Adam vừa nói gì?', _make_safe_text(True)) == 'Câu trả lời mới'
