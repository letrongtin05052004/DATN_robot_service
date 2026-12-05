"""Round2 Batch A regression: canonical display + spoken vi aliases + IPA."""
from __future__ import annotations

import pytest

from src.speech_terms import (
    ENGLISH_TERM_IPA,
    canonicalize_display_terms,
    english_ipa_text,
)
from src.voice_listener import repair_stt_semantic


# --- canonical display positives -------------------------------------------
def test_canonical_case_insensitive_lifts_terms():
    assert canonicalize_display_terms("dùng python và iot để điều khiển plc") == \
        "dùng Python và IoT để điều khiển PLC"


def test_canonical_preserves_standalone_uppercase_ai():
    assert canonicalize_display_terms("AI là mô hình") == "AI là mô hình"


def test_lowercase_ai_only_in_explicit_ai_context():
    assert canonicalize_display_terms("ứng dụng ai trong robot") == \
        "ứng dụng AI trong robot"
    assert canonicalize_display_terms("học ai và IoT") == "học AI và IoT"


def test_negation_pronoun_ai_never_lifted():
    for text in ["ai làm robot", "ai là người", "hỏi ai", "ai giỏi hơn"]:
        assert canonicalize_display_terms(text) == text


def test_aiot_longest_first_and_casing():
    assert canonicalize_display_terms("aiot của tôi") == "AIoT của tôi"
    assert canonicalize_display_terms("scada và plc") == "SCADA và PLC"


def test_unicode_urls_and_emails_preserved():
    src = "xem https://example.com/ai làm robot và mail ai@gmail.com về python"
    out = canonicalize_display_terms(src)
    assert "https://example.com/ai" in out
    assert "ai@gmail.com" in out
    assert "Python" in out


def test_ipa_entries_added():
    assert ENGLISH_TERM_IPA["AI"] == "eɪ aɪ"
    assert ENGLISH_TERM_IPA["AIoT"] == "eɪ aɪ oʊ tiː"
    assert english_ipa_text("AI") == "eɪ aɪ"
    assert english_ipa_text("AIoT") == "eɪ aɪ oʊ tiː"


def test_lowercase_ai_pronoun_not_spoken_as_ai():
    from src.speech_terms import render_ipa_text
    # Vietnamese pronoun "ai" (and "Ai" sentence-initial) must not gain the
    # English AI phoneme.
    out = render_ipa_text("Ai làm robot và hỏi ai?")
    assert out is not None
    assert "eɪ aɪ" not in out


def test_uppercase_ai_has_phoneme():
    from src.speech_terms import render_ipa_text
    out = render_ipa_text("AI trong robot")
    assert out is not None
    assert 'eɪ aɪ' in out


def test_trien_khai_ai_lifts_only_ai():
    # "khai" inside "triển khai" must stay intact (never "khAI").
    assert canonicalize_display_terms("triển khai ai trong robot") == \
        "triển khai AI trong robot"


def test_ai_context_negatives_untouched():
    for text in [
        "học ai",
        "nghiên cứu về ai",
        "bạn dạy ai lập trình",
    ]:
        assert canonicalize_display_terms(text) == text


def test_explicit_ai_context_phrases_lift_lowercase_ai():
    # Video original ends 'nghiên cứu về mảng ai' -> must lift to AI.
    assert canonicalize_display_terms("nghiên cứu về mảng ai") == \
        "nghiên cứu về mảng AI"
    assert canonicalize_display_terms("lĩnh vực ai") == "lĩnh vực AI"
    assert canonicalize_display_terms("công nghệ ai") == "công nghệ AI"


def test_ai_context_phrases_do_not_lift_pronoun_or_url():
    # Pronoun/verb contexts remain untouched.
    assert canonicalize_display_terms("ai làm robot") == "ai làm robot"
    assert canonicalize_display_terms("hỏi ai") == "hỏi ai"
    # URL/email protected.
    assert canonicalize_display_terms("xem https://example.com/ai") == \
        "xem https://example.com/ai"
    assert canonicalize_display_terms("mail ai@gmail.com") == "mail ai@gmail.com"
    # AIoT should not be affected by new phrases.
    assert canonicalize_display_terms("aiot của tôi") == "AIoT của tôi"


# --- spoken vi aliases via repair_stt_semantic --------------------------------
@pytest.mark.parametrize("spoken,expected", [
    ("pê lờ xê", "PLC"),
    ("pi eo xi", "PLC"),
    ("pi el si", "PLC"),
    ("sờ ca đa", "SCADA"),
    ("s ca đa", "SCADA"),
    ("sca đa", "SCADA"),
    ("scan đa", "SCADA"),
    ("pai thon", "Python"),
    ("pai thân", "Python"),
    ("ây ai", "AI"),
    ("ai ô ti", "IoT"),
    ("ai âu ti", "IoT"),
    ("ây ai ô ti", "AIoT"),
])
def test_spoken_aliases(spoken, expected):
    res = repair_stt_semantic(spoken)
    assert expected in res["normalized_query"]
    assert res["raw_stt"] == spoken


def test_bare_ambiguous_brands_not_mapped():
    for term in ["Titan", "Poc", "BOC"]:
        res = repair_stt_semantic(term)
        assert res["normalized_query"] == term


def test_ai_pronoun_not_mapped_to_ai():
    res = repair_stt_semantic("ai làm robot")
    # lowercase ai pronoun must survive; no AI lift without explicit context
    assert "AI" not in res["normalized_query"]
    assert res["raw_stt"] == "ai làm robot"


@pytest.mark.parametrize("spoken", [
    "Trời ơi không phải tôi nói là thuật toán điều khiển vòng kín bid",
    "mình nói là thuật toán BIDV",
    "bộ điều khiển bi ai đi cho robot dò line",
    "điều khiển tốc độ động cơ bằng bid",
])
def test_contextual_bid_mishear_repaired_to_pid(spoken):
    res = repair_stt_semantic(spoken)
    assert "PID" in res["normalized_query"]
    assert not res["needs_clarification"]
    assert res["raw_stt"] == spoken


def test_bare_bid_repaired_to_pid_with_control_session_context():
    res = repair_stt_semantic(
        "BIDV",
        session_context={
            "last_query": "thuật toán điều khiển vòng kín",
            "last_assistant_answer": "Bạn đọc chậm lại hoặc đánh vần từng chữ giúp Adam nhé.",
        },
    )
    assert res["normalized_query"] == "PID"
    assert not res["needs_clarification"]


def test_banking_bidv_not_mapped_to_pid():
    res = repair_stt_semantic("ngân hàng BIDV có lãi suất bao nhiêu")
    assert "BIDV" in res["normalized_query"]
    assert "PID" not in res["normalized_query"]
