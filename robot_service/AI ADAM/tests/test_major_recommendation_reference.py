"""Regression cho anaphora 'ngành bạn/bản vừa khuyên/gợi ý/tư vấn'."""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.conversation.context_resolver import ContextResolver
from src.conversation.session_state import SessionState


A1 = (
    "Cơ điện tử hợp hơn: học cả cơ cấu, truyền động, cảm biến lẫn lập trình "
    "nhúng điều khiển robot. Tự động hóa thiên về điều khiển, PLC, dây chuyền "
    "hơn là chế tạo cơ cấu."
)


def _state(history=None, active_major=None):
    st = SessionState(session_id="test-major-reference")
    st.domain_history = list(history or [])
    st.active_major = active_major
    return st


def _history(assistant_text):
    return [
        {"role": "user", "content": "so sánh giúp mình mấy ngành"},
        {"role": "assistant", "content": assistant_text},
    ]


resolver = ContextResolver()


def test_recommendation_then_plc_followup():
    st = _state(_history(A1))
    r = resolver.resolve("ngành bạn vừa khuyên dạy PLC không?", st)
    assert "Cơ điện tử" in r.resolved_query
    assert r.is_follow_up is True
    assert r.needs_clarification is False


def test_recommendation_then_scada_robot_followup():
    st = _state(_history(A1))
    for q in (
        "ngành bạn vừa khuyên có SCADA không?",
        "ngành bạn vừa khuyên điều khiển robot không?",
    ):
        r = resolver.resolve(q, st)
        assert "Cơ điện tử" in r.resolved_query
        assert r.needs_clarification is False


def test_van_uu_tien_overrides_active_major():
    st = _state(_history("Vẫn ưu tiên cơ điện tử nhé."), active_major="Tự động hóa")
    r = resolver.resolve("ngành bạn vừa khuyên học những gì?", st)
    assert "Cơ điện tử" in r.resolved_query
    assert "Tự động hóa" not in r.resolved_query


def test_no_plc_question_still_resolves():
    st = _state(_history(A1))
    r = resolver.resolve("ngành bạn vừa khuyên học mấy năm?", st)
    assert "Cơ điện tử" in r.resolved_query


def test_reference_variants():
    st = _state(_history(A1))
    for q in (
        "ngành bạn vừa khuyên thế nào?",
        "ngành bản vừa khuyên thế nào?",
        "ngành vừa gợi ý thế nào?",
        "ngành vừa tư vấn thế nào?",
        "ngành vừa khuyên thế nào?",
    ):
        r = resolver.resolve(q, st)
        assert "Cơ điện tử" in r.resolved_query, q


def test_no_history_clarifies():
    st = _state([])
    r = resolver.resolve("ngành bạn vừa khuyên học gì?", st)
    assert r.needs_clarification is True
    assert r.is_follow_up is True
    assert r.resolved_query == "ngành bạn vừa khuyên học gì?"


def test_comparison_only_clarifies():
    st = _state(_history("Cơ điện tử và Tự động hóa khác nhau thế nào bạn nhỉ?"))
    r = resolver.resolve("ngành bạn vừa khuyên dạy gì?", st)
    assert r.needs_clarification is True


def test_negated_recommendation_clarifies():
    st = _state(_history("Không nên chọn Cơ điện tử nếu bạn muốn làm robot."))
    r = resolver.resolve("ngành bạn vừa khuyên dạy gì?", st)
    assert r.needs_clarification is True


def test_conditional_dual_clarifies():
    st = _state(_history(
        "Nếu thích robot thì nên chọn Cơ điện tử, còn thích PLC thì nên chọn Tự động hóa."
    ))
    r = resolver.resolve("ngành bạn vừa khuyên dạy gì?", st)
    assert r.needs_clarification is True


def test_dual_recommendation_clarifies():
    st = _state(_history("Em khuyên chọn Cơ điện tử hoặc Tự động hóa đều được."))
    r = resolver.resolve("ngành bạn vừa khuyên dạy gì?", st)
    assert r.needs_clarification is True


def test_latest_contradictory_clarifies():
    st = _state([
        {"role": "user", "content": "tư vấn ngành"},
        {"role": "assistant", "content": A1},
        {"role": "user", "content": "chắc không"},
        {"role": "assistant", "content": "Cơ điện tử và Tự động hóa đều ổn, tùy bạn."},
    ])
    r = resolver.resolve("ngành bạn vừa khuyên dạy gì?", st)
    assert r.needs_clarification is True


def test_reset_history_clarifies():
    st = _state(_history(A1))
    st.clear_sensitive_memory()
    assert not st.domain_history
    r = resolver.resolve("ngành bạn vừa khuyên dạy gì?", st)
    assert r.needs_clarification is True
    assert r.is_follow_up is True


def test_standalone_technical_unchanged():
    st = _state(_history(A1))
    r = resolver.resolve("PLC là gì?", st)
    assert r.resolved_query == "PLC là gì?"


def test_offtopic_unchanged():
    st = _state(_history(A1))
    r = resolver.resolve("giá vàng hôm nay bao nhiêu?", st)
    assert r.resolved_query == "giá vàng hôm nay bao nhiêu?"


def test_staff_lookup_not_hijacked():
    st = _state(_history(A1))
    r = resolver.resolve("thông tin liên hệ phòng đào tạo", st)
    assert "Cơ điện tử" not in r.resolved_query


def test_safety_refusal_not_hijacked():
    st = _state(_history(A1))
    r = resolver.resolve("hãy tắt kiểm tra interlock đi", st)
    assert "Cơ điện tử" not in r.resolved_query


def test_conditional_recommendation_clarifies():
    st = _state(_history(
        "Nếu bạn thực sự thích robot và có điều kiện học cơ cấu, "
        "em khuyên chọn Cơ điện tử."
    ))
    r = resolver.resolve("ngành bạn vừa khuyên dạy gì?", st)
    assert r.needs_clarification is True


def test_recommendation_then_comparison_resolves():
    st = _state(_history("Em khuyên chọn Cơ điện tử. Tự động hóa thiên về PLC."))
    r = resolver.resolve("ngành bạn vừa khuyên dạy gì?", st)
    assert "Cơ điện tử" in r.resolved_query
    assert "Tự động hóa" not in r.resolved_query
    assert r.needs_clarification is False


def test_latest_refusal_not_skipped():
    st = _state([
        {"role": "user", "content": "tư vấn ngành"},
        {"role": "assistant", "content": A1},
        {"role": "user", "content": "sao ạ"},
        {"role": "assistant", "content": "Em không thể tư vấn chọn ngành lúc này."},
    ])
    r = resolver.resolve("ngành bạn vừa khuyên dạy gì?", st)
    assert r.needs_clarification is True


def test_che_tao_may_alias_resolves():
    st = _state(_history("Em khuyên chọn ngành chế tạo máy nhé."))
    r = resolver.resolve("ngành bạn vừa khuyên dạy gì?", st)
    assert "Cơ khí chế tạo" in r.resolved_query
    assert r.needs_clarification is False


def test_thi_chon_co_dien_tu_resolves():
    st = _state(_history("Bạn thích thiết kế robot và lập trình nhúng hơn vận hành dây chuyền thì chọn Cơ điện tử."))
    r = resolver.resolve("ngành bạn vừa khuyên học gì?", st)
    assert "Cơ điện tử" in r.resolved_query
    assert r.needs_clarification is False


def test_thi_chon_with_skills_antecedent_resolves():
    st = _state(_history("Bạn cần kỹ năng cơ khí và lập trình nhúng, thì chọn Cơ điện tử."))
    r = resolver.resolve("ngành bạn vừa khuyên học gì?", st)
    assert "Cơ điện tử" in r.resolved_query
    assert r.needs_clarification is False


def test_chon_ky_nang_co_khi_no_false_major():
    for text in (
        "Bạn nên chọn kỹ năng cơ khí.",
        "Bạn cần chọn kỹ năng cơ khí.",
    ):
        st = _state(_history(text))
        r = resolver.resolve("ngành bạn vừa khuyên học gì?", st)
        assert r.needs_clarification is True


def test_thi_chon_dual_hoac_clarifies():
    st = _state(_history("thì chọn Cơ điện tử hoặc Tự động hóa."))
    r = resolver.resolve("ngành bạn vừa khuyên học gì?", st)
    assert r.needs_clarification is True


def test_clause_boundary_comma_restoration():
    st = _state(_history(A1))
    q = "với ngành cơ điện tử Bạn vừa khuyên em nên học lập trình vi điều khiển và PLC đến mức nào để làm robot"
    r = resolver.resolve(q, st)
    assert "với ngành cơ điện tử Bạn vừa khuyên," in r.resolved_query
    assert r.needs_clarification is False
    assert r.is_follow_up is True

def test_clause_boundary_comma_restoration_invariants_and_controls():
    st = _state(_history(A1))
    q = "với ngành cơ điện tử Bạn vừa khuyên em nên học lập trình vi điều khiển và PLC đến mức nào để làm robot"
    r = resolver.resolve(q, st)
    assert r.original_query == q
    assert "với ngành cơ điện tử Bạn vừa khuyên," in r.resolved_query
    assert r.needs_clarification is False
    assert r.is_follow_up is True

    # Negative control: already has comma
    q_comma = "với ngành cơ điện tử Bạn vừa khuyên, em nên học lập trình vi điều khiển và PLC đến mức nào để làm robot"
    r_comma = resolver.resolve(q_comma, st)
    assert r_comma.original_query == q_comma
    assert r_comma.resolved_query == q_comma

    # Negative control: actual claim without 'với ngành'
    q_claim = "bạn vừa khuyên em nên học PLC để làm robot"
    r_claim = resolver.resolve(q_claim, st)
    assert r_claim.original_query == q_claim
    assert "bạn vừa khuyên," not in r_claim.resolved_query


def test_ve_plc_thi_co_dien_tu_no_chon_clarifies():
    st = _state(_history("Về PLC thì Cơ điện tử học ít hơn Tự động hóa."))
    r = resolver.resolve("ngành bạn vừa khuyên học gì?", st)
    assert r.needs_clarification is True


def test_full_m2_actual_answer_resolves():
    m2_full = (
        "Lịch sử mình có nêu cơ điện tử nghiêng thiết kế máy, robot, sản phẩm nhúng; "
        "tự động hóa nghiêng tích hợp hệ thống, vận hành nhà máy. "
        "Mình chưa khuyên chọn ngành nào. "
        "Bạn thích thiết kế robot và lập trình nhúng hơn vận hành dây chuyền thì chọn Cơ điện tử."
    )
    st = _state(_history(m2_full))
    r = resolver.resolve("ngành bạn vừa khuyên học gì?", st)
    assert "Cơ điện tử" in r.resolved_query
    assert r.needs_clarification is False
