"""Tests xung đột STT cặp 'cân điện tử' vs 'cơ điện tử' (Batch2 repair)."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

try:
    import voice_listener as vl
except ImportError:  # pragma: no cover
    from src import voice_listener as vl


P1 = {"transcript": "em muốn học ngành cân điện tử", "confidence": 0.9}
P2 = {"transcript": "em muốn học ngành cơ điện tử", "confidence": 0.7}


def _google(*alts):
    return {"alternative": list(alts), "final": True}


def test_analyze_flags_pair_conflict_before_length_filter():
    info = vl.analyze_stt_result(_google(P1, P2))
    assert info["ambiguous"] is True
    assert info["reason"] == "can_co_dien_tu_conflict"
    assert info["transcript"] == "em muốn học ngành cân điện tử"
    assert info["confidence"] == 0.9
    assert info["alternatives"][0] == P1
    assert info["alternatives"][1] == P2


def test_repair_academic_pair_only_replaces_to_co_dien_tu():
    r = vl.repair_stt_semantic(P1["transcript"], alternatives=[P1, P2], confidence=0.9)
    assert r["needs_clarification"] is False
    assert r["normalized_query"] == "em muốn học ngành Cơ điện tử"
    assert r["raw_stt"] == P1["transcript"]


def test_repair_historical_query_clarifies_not_scale_send():
    raw = "Robot cho em hỏi cân điện tử và tự động hóa khác nhau thế nào"
    alt = "Robot cho em hỏi cơ điện tử và tự động hóa khác nhau thế nào"
    r = vl.repair_stt_semantic(raw, alternatives=[{"transcript": alt}], confidence=0.8)
    assert r["needs_clarification"] is True
    assert r["normalized_query"] == raw
    assert r["normalization_reason"] == "can_co_pair_ambiguous_reading"


def test_repair_physical_scale_5kg_kept():
    raw = "mua cân điện tử 5kg"
    r = vl.repair_stt_semantic(
        raw, alternatives=[{"transcript": "mua cơ điện tử 5kg"}], confidence=0.9
    )
    assert r["normalized_query"] == raw
    assert r["needs_clarification"] is False
    assert r["normalization_reason"] == "physical_scale_query_preserved"


def test_repair_plc_line_kept():
    raw = "cân điện tử trên dây chuyền PLC"
    r = vl.repair_stt_semantic(
        raw,
        alternatives=[{"transcript": "cơ điện tử trên dây chuyền PLC"}],
        confidence=0.9,
    )
    assert r["normalized_query"] == raw
    assert r["needs_clarification"] is False
    assert r["normalization_reason"] == "physical_scale_query_preserved"


def test_repair_no_alternative_unchanged():
    raw = "mua cân điện tử 5kg"
    r = vl.repair_stt_semantic(raw, alternatives=[{"transcript": raw}], confidence=0.9)
    assert r["normalized_query"] == raw
    assert r["needs_clarification"] is False
    assert r["normalization_reason"] == "clean_transcript"


def test_repair_active_major_context_alone_no_promotion():
    raw = "cân điện tử và tự động hóa khác nhau thế nào"
    alt = "cơ điện tử và tự động hóa khác nhau thế nào"
    r = vl.repair_stt_semantic(
        raw,
        alternatives=[{"transcript": alt}],
        confidence=0.9,
        session_context={"active_major": "Cơ điện tử"},
    )
    assert r["needs_clarification"] is True
    assert r["normalized_query"] == raw


def test_repair_third_alternative_different_entity_clarifies():
    raw = "em muốn học ngành cân điện tử"
    alts = [
        {"transcript": raw, "confidence": 0.9},
        {"transcript": "em muốn học ngành cơ điện tử", "confidence": 0.7},
        {"transcript": "em muốn học ngành công nghệ thông tin", "confidence": 0.5},
    ]
    r = vl.repair_stt_semantic(raw, alternatives=alts, confidence=0.9)
    assert r["needs_clarification"] is True
    assert r["normalized_query"] == raw
    assert r["normalization_reason"] == "can_co_pair_alternative_not_equivalent"


def test_repair_negation_mismatch_clarifies():
    raw = "em muốn học ngành cân điện tử"
    alt = "em không muốn học ngành cơ điện tử"
    r = vl.repair_stt_semantic(raw, alternatives=[{"transcript": alt}], confidence=0.9)
    assert r["needs_clarification"] is True
    assert r["normalized_query"] == raw
    assert r["normalization_reason"] == "can_co_pair_negation_or_number_mismatch"


def test_repair_number_mismatch_clarifies():
    raw = "em muốn học ngành cân điện tử 3 năm"
    alt = "em muốn học ngành cơ điện tử 4 năm"
    r = vl.repair_stt_semantic(raw, alternatives=[{"transcript": alt}], confidence=0.9)
    assert r["needs_clarification"] is True
    assert r["normalized_query"] == raw


def test_repair_benign_filler_no_false_positive():
    raw = "à ừ em hỏi về ngành cơ điện tử nhé"
    r = vl.repair_stt_semantic(raw, alternatives=[{"transcript": raw}], confidence=0.9)
    assert r["normalized_query"] == raw
    assert r["needs_clarification"] is False


def test_repair_preserves_raw_alternatives_confidence_exact():
    raw = "  em học ngành cân điện tử  "
    alts = [{"transcript": "em học ngành cơ điện tử", "confidence": 0.71}]
    r = vl.repair_stt_semantic(raw, alternatives=alts, confidence=0.71)
    assert r["raw_stt"] == raw
    assert r["alternatives"] is alts
    assert r["confidence"] == 0.71
    assert r["needs_clarification"] is False
    assert r["normalized_query"] == "em học ngành Cơ điện tử"


def test_repair_normalizes_old_co_dien_tu_variant():
    raw = "em học ngành cơ điện tư"
    r = vl.repair_stt_semantic(raw, alternatives=[{"transcript": raw}], confidence=0.9)
    assert r["normalized_query"] == "em học ngành Cơ điện tử"
    assert r["needs_clarification"] is False


def test_repair_bare_hoc_verb_does_not_promote():
    raw = "em học sửa cân điện tử"
    alt = "em học sửa cơ điện tử"
    r = vl.repair_stt_semantic(raw, alternatives=[{"transcript": alt}], confidence=0.9)
    assert r["needs_clarification"] is True
    assert r["normalized_query"] == raw
    assert r["normalization_reason"] == "can_co_pair_ambiguous_reading"


def test_repair_bare_nganh_noun_does_not_promote():
    raw = "ngành thực phẩm dùng cân điện tử"
    alt = "ngành thực phẩm dùng cơ điện tử"
    r = vl.repair_stt_semantic(raw, alternatives=[{"transcript": alt}], confidence=0.9)
    assert r["needs_clarification"] is True
    assert r["normalized_query"] == raw
    assert r["normalization_reason"] == "can_co_pair_ambiguous_reading"


def test_mixed_raw_no_alternative_preserved():
    raw = "ngành cơ điện tử học cách dùng cân điện tử"
    r = vl.repair_stt_semantic(raw, alternatives=[], confidence=0.9)
    assert r["normalized_query"] == raw
    assert r["needs_clarification"] is False


def test_mixed_raw_identical_alternative_no_conflict():
    raw = "ngành cơ điện tử học cách dùng cân điện tử"
    r = vl.repair_stt_semantic(
        raw, alternatives=[{"transcript": raw}], confidence=0.9
    )
    assert r["normalized_query"] == raw
    assert r["needs_clarification"] is False


def test_mixed_raw_punctuation_only_alt_no_rewrite():
    raw = "ngành cơ điện tử học cách dùng cân điện tử"
    alt = "ngành cơ điện tử, học cách dùng cân điện tử."
    r = vl.repair_stt_semantic(
        raw, alternatives=[{"transcript": alt}], confidence=0.9
    )
    assert r["normalized_query"] == raw
    assert r["normalization_reason"] != "can_co_pair_academic_repair"


def test_conflicting_alt_never_rewrites_physical_scale():
    raw = "mua cân điện tử 5kg"
    alt = "mua cơ điện tử 5kg"
    r = vl.repair_stt_semantic(raw, alternatives=[{"transcript": alt}], confidence=0.9)
    assert r["normalized_query"] == raw
    assert "Cơ điện tử" not in r["normalized_query"]
    assert r["needs_clarification"] is False


def test_analyze_repeated_same_mixed_phrase_not_pair_conflict():
    mixed = {
        "transcript": "ngành cơ điện tử học cách dùng cân điện tử",
        "confidence": 0.9,
    }
    info = vl.analyze_stt_result(_google(mixed, mixed))
    assert info.get("reason") != "can_co_dien_tu_conflict"


def test_helper_pair_conflict_requires_can_reading_too():
    # co-only vs câu không liên quan: KHÔNG có đọc 'cân điện tử' -> không xung đột cặp
    assert (
        vl._has_can_co_dien_tu_pair_conflict(
            ["ngành cơ điện tử", "ngành công nghệ thông tin"]
        )
        is False
    )


def test_helper_pair_conflict_requires_co_reading_too():
    # can-only vs câu không liên quan: KHÔNG có đọc 'cơ điện tử' -> không xung đột cặp
    assert (
        vl._has_can_co_dien_tu_pair_conflict(
            ["mua cân điện tử 5kg", "mua máy tính 5kg"]
        )
        is False
    )


def test_helper_pair_conflict_still_true_when_both_present():
    # vẫn True khi mỗi phía có đúng một đọc cặp khác nhau
    assert (
        vl._has_can_co_dien_tu_pair_conflict(
            ["em muốn học ngành cân điện tử", "em muốn học ngành cơ điện tử"]
        )
        is True
    )


def test_analyze_co_only_vs_other_reason_not_can_co():
    info = vl.analyze_stt_result(
        _google(
            {"transcript": "ngành cơ điện tử", "confidence": 0.9},
            {"transcript": "ngành công nghệ thông tin", "confidence": 0.5},
        )
    )
    assert info.get("reason") != "can_co_dien_tu_conflict"


def test_analyze_can_only_vs_other_reason_not_can_co():
    info = vl.analyze_stt_result(
        _google(
            {"transcript": "mua cân điện tử 5kg", "confidence": 0.9},
            {"transcript": "mua máy tính 5kg", "confidence": 0.5},
        )
    )
    assert info.get("reason") != "can_co_dien_tu_conflict"

