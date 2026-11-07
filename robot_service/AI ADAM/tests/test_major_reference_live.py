import pytest

from src.conversation.context_resolver import ContextResolver
from src.conversation.session_state import SessionState

M1 = (
    "Cơ điện tử: cơ khí + điện tử + lập trình + điều khiển. Tự động hóa: PLC, "
    "SCADA. Sở thích bạn khớp Cơ điện tử. Kết luận: chọn Cơ điện tử."
)
M2Q = (
    "này bạn vừa khuyên em nên học lập trình và PLC đến mức nào bạn gợi ý "
    "một dự án robot nhỏ cho sinh viên mới bắt đầu"
)
M2A = (
    "Dự án hợp sinh viên mới: robot dò line. Dùng Arduino, 2 motor DC + "
    "driver L298N, 2 cảm biến hồng ngoại, học được PID cơ bản."
)


def _pair(state, user, assistant):
    state.domain_history.append({"role": "user", "content": user})
    state.domain_history.append({"role": "assistant", "content": assistant})


def _state(*pairs):
    s = SessionState(session_id="live-reference-test")
    _pair(s, "so sánh Cơ điện tử và Tự động hóa giúp em chọn ngành", M1)
    for u, a in pairs:
        _pair(s, u, a)
    return s


def test_actual_m1_m2_m3_resolves_co_dien_tu():
    s = _state((M2Q, M2A))
    r = ContextResolver().resolve("ngành bạn vừa khuyên học gì?", s)
    assert r.needs_clarification is False
    assert "Cơ điện tử" in r.resolved_query
    assert r.original_query == "ngành bạn vừa khuyên học gì?"


def test_two_intervening_technical_pairs_allowed():
    s = _state(
        (M2Q, M2A),
        ("lập trình PLC thế nào?", "Bắt đầu lập trình PLC từ ladder cơ bản."),
    )
    r = ContextResolver().resolve("ngành bạn vừa khuyên học gì?", s)
    assert r.needs_clarification is False
    assert "Cơ điện tử" in r.resolved_query


def test_multi_major_intermediate_with_tech_keywords_does_not_revive():
    s = _state(
        (M2Q, M2A),
        (
            "Cơ điện tử và tự động hóa đều ổn",
            "Cơ điện tử và Tự động hóa đều ổn với bạn.",
        ),
    )
    r = ContextResolver().resolve("ngành bạn vừa khuyên học gì?", s)
    assert r.needs_clarification is True


def test_contradictory_named_major_across_two_intermediate_stops():
    s = _state(
        (M2Q, M2A),
        ("Tự động hóa học PLC thế nào?", "PLC học từ ladder cơ bản."),
        ("robot Arduino PID ra sao?", "Học PID với robot dò line."),
    )
    r = ContextResolver().resolve("ngành bạn vừa khuyên học gì?", s)
    assert r.needs_clarification is True


def test_assistant_topic_shift_stops():
    s = _state((M2Q, M2A))
    _pair(s, "thiết kế trục thế nào?", "Bây giờ nói về thiết kế trục nhé.")
    r = ContextResolver().resolve("ngành bạn vừa khuyên học gì?", s)
    assert r.needs_clarification is True


def test_same_major_negative_technical_still_resolves():
    s = _state(
        (M2Q, M2A),
        (
            "Cơ điện tử không cần PLC nâng cao để làm robot mới bắt đầu",
            "Đúng, robot mới bắt đầu không cần PLC nâng cao.",
        ),
    )
    r = ContextResolver().resolve("ngành bạn vừa khuyên học gì?", s)
    assert r.needs_clarification is False
    assert "Cơ điện tử" in r.resolved_query


def test_max_three_pairs_ignores_older():
    s = _state(
        (M2Q, M2A),
        ("lập trình PLC thế nào?", "Ladder cơ bản."),
        ("robot Arduino?", "Robot dò line dùng PID."),
        ("vi điều khiển?", "Dùng Arduino Uno."),
    )
    r = ContextResolver().resolve("ngành bạn vừa khuyên học gì?", s)
    assert r.needs_clarification is True


def test_no_history_needs_clarification():
    s = SessionState(session_id="live-reference-test")
    r = ContextResolver().resolve("ngành bạn vừa khuyên học gì?", s)
    assert r.needs_clarification is True


def test_reset_after_social_needs_clarification():
    s = _state((M2Q, M2A))
    _pair(s, "xin chào", "Chào bạn, mình có thể giúp gì?")
    r = ContextResolver().resolve("ngành bạn vừa khuyên học gì?", s)
    assert r.needs_clarification is True


def test_latest_refusal_stops():
    s = _state((M2Q, M2A))
    _pair(s, "tư vấn ngành giúp", "Xin lỗi, mình không thể tư vấn ngành.")
    r = ContextResolver().resolve("ngành bạn vừa khuyên học gì?", s)
    assert r.needs_clarification is True


def test_withdrawal_stops():
    s = _state((M2Q, M2A))
    _pair(s, "sao vậy", "Mình rút lại khuyên Cơ điện tử nhé.")
    r = ContextResolver().resolve("ngành bạn vừa khuyên học gì?", s)
    assert r.needs_clarification is True


def test_latest_conditional_blocks_old():
    s = _state((M2Q, M2A))
    _pair(
        s,
        "lập trình robot thế nào",
        "Nếu thích robot thì chọn Cơ điện tử và học lập trình PLC.",
    )
    r = ContextResolver().resolve("ngành bạn vừa khuyên học gì?", s)
    assert r.needs_clarification is True


def test_latest_ambiguous_two_majors_stops():
    s = _state((M2Q, M2A))
    _pair(
        s,
        "nên chọn gì",
        "Bạn có thể chọn Cơ điện tử hoặc Tự động hóa.",
    )
    r = ContextResolver().resolve("ngành bạn vừa khuyên học gì?", s)
    assert r.needs_clarification is True


def test_topic_shift_stops():
    s = _state((M2Q, M2A))
    _pair(s, "bây giờ nói về thiết kế trục", "Thiết kế trục cần tính bền.")
    r = ContextResolver().resolve("ngành bạn vừa khuyên học gì?", s)
    assert r.needs_clarification is True


def test_different_major_intermediate_blocks():
    s = _state(
        (M2Q, M2A),
        ("Tự động hóa học PLC thế nào?", "PLC học từ ladder cơ bản."),
    )
    r = ContextResolver().resolve("ngành bạn vừa khuyên học gì?", s)
    assert r.needs_clarification is True


def test_newest_explicit_recommendation_wins():
    s = _state(
        (M2Q, M2A),
        ("lập trình PLC thêm", "Học ladder cơ bản."),
        ("so sánh lại giúp em", "Kết luận: chọn Tự động hóa."),
    )
    r = ContextResolver().resolve("ngành bạn vừa khuyên học gì?", s)
    assert r.needs_clarification is False
    assert "Tự động hóa" in r.resolved_query