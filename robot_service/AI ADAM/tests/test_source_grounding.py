"""Focused tests for OutputGuard source grounding of institutional IUH claims."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from retrieval import OutputGuard  # noqa: E402


@pytest.fixture()
def guard() -> OutputGuard:
    return OutputGuard()


# --- Negative: unsupported institutional IUH claims must be rejected ---


def test_rejects_unsupported_iuh_claim_with_domain_knowledge(guard: OutputGuard) -> None:
    decision = guard.validate(
        "Tại IUH, ngành Cơ điện tử có phòng thí nghiệm robot hiện đại.",
        context="",
        allow_domain_knowledge=True,
    )
    assert decision.allowed is False
    assert "unsupported_institutional_claim" in decision.reason


def test_rejects_unsupported_fourth_major_claim(guard: OutputGuard) -> None:
    decision = guard.validate(
        "Tự động hóa là ngành thứ tư của Khoa Công nghệ Cơ khí IUH.",
        context="",
        allow_domain_knowledge=True,
    )
    assert decision.allowed is False
    assert "unsupported_institutional_claim" in decision.reason


def test_rejects_unsupported_room_number_claim(guard: OutputGuard) -> None:
    decision = guard.validate(
        "Bạn hãy đến phòng X03.10 để làm thủ tục.",
        context="",
        allow_domain_knowledge=True,
    )
    assert decision.allowed is False
    assert "unsupported_institutional_claim" in decision.reason


def test_rejects_unsupported_admission_score_claim(guard: OutputGuard) -> None:
    decision = guard.validate(
        "Điểm chuẩn ngành Cơ điện tử IUH năm ngoái là 24.5.",
        context="",
        allow_domain_knowledge=True,
    )
    assert decision.allowed is False
    assert "unsupported_institutional_claim" in decision.reason


# --- Positive: negative evidence disclaimers are allowed without context ---


def test_allows_negative_score_disclaimer_without_context(guard: OutputGuard) -> None:
    """Câu phủ định 'em không có điểm chuẩn' là denial/referral, không phải
    khẳng định định chế, nên được phép dù context rỗng."""
    decision = guard.validate(
        "Em không có điểm chuẩn; bạn đối chiếu thông báo chính thức của trường nhé.",
        context="",
        allow_domain_knowledge=True,
    )
    assert decision.allowed is True
    assert decision.reason == "approved_domain_knowledge"


def test_allows_negative_tuition_disclaimer_without_context(guard: OutputGuard) -> None:
    decision = guard.validate(
        "Mình không có học phí chính xác, bạn xem thông báo chính thức của IUH.",
        context="",
        allow_domain_knowledge=True,
    )
    assert decision.allowed is True
    assert decision.reason == "approved_domain_knowledge"


def test_allows_referral_to_official_channel_without_context(guard: OutputGuard) -> None:
    decision = guard.validate(
        "Bạn nên đối chiếu thông báo chính thức của nhà trường để có số liệu.",
        context="",
        allow_domain_knowledge=True,
    )
    assert decision.allowed is True
    assert decision.reason == "approved_domain_knowledge"


# --- Negative: affirmative institutional claims still require context ---


def test_rejects_affirmative_score_claim_without_context(guard: OutputGuard) -> None:
    decision = guard.validate(
        "Điểm chuẩn ngành Cơ điện tử IUH là 24.5.",
        context="",
        allow_domain_knowledge=True,
    )
    assert decision.allowed is False
    assert "unsupported_institutional_claim" in decision.reason


def test_rejects_affirmative_tuition_claim_without_context(guard: OutputGuard) -> None:
    decision = guard.validate(
        "Học phí ngành Cơ điện tử IUH là 30 triệu một năm.",
        context="",
        allow_domain_knowledge=True,
    )
    assert decision.allowed is False
    assert "unsupported_institutional_claim" in decision.reason


def test_rejects_affirmative_room_claim_without_context(guard: OutputGuard) -> None:
    decision = guard.validate(
        "Phòng làm thủ tục là X03.10.",
        context="",
        allow_domain_knowledge=True,
    )
    assert decision.allowed is False
    assert "unsupported_institutional_claim" in decision.reason


def test_rejects_affirmative_room_claim_with_official_channel_referral(
    guard: OutputGuard,
) -> None:
    decision = guard.validate(
        "Phòng làm thủ tục là X03.10. Em xem thông báo chính thức để biết thêm.",
        context="",
        allow_domain_knowledge=True,
    )
    assert decision.allowed is False
    assert "unsupported_institutional_claim" in decision.reason


def test_allows_denial_with_official_channel_referral(guard: OutputGuard) -> None:
    decision = guard.validate(
        "Em không có điểm chuẩn. Anh/chị xem thông báo chính thức của trường nhé.",
        context="",
        allow_domain_knowledge=True,
    )
    assert decision.allowed is True


def test_rejects_affirmative_iuh_fact_without_context(guard: OutputGuard) -> None:
    decision = guard.validate(
        "Tại IUH, ngành Cơ điện tử có phòng thí nghiệm robot hiện đại.",
        context="",
        allow_domain_knowledge=True,
    )
    assert decision.allowed is False
    assert "unsupported_institutional_claim" in decision.reason


def test_rejects_negative_disclaimer_with_affirmative_claim(guard: OutputGuard) -> None:
    """Câu vừa phủ định vừa khẳng định số liệu cụ thể vẫn phải bị chặn."""
    decision = guard.validate(
        "Em không có điểm chuẩn, nhưng điểm chuẩn ngành Cơ điện tử IUH là 24.5.",
        context="",
        allow_domain_knowledge=True,
    )
    assert decision.allowed is False
    assert "unsupported_institutional_claim" in decision.reason


# --- Positive: general mechanical knowledge remains allowed ---


def test_allows_general_mechanical_knowledge(guard: OutputGuard) -> None:
    decision = guard.validate(
        "Cơ điện tử kết hợp cơ khí, điện tử và lập trình để thiết kế hệ thống tự động.",
        context="",
        allow_domain_knowledge=True,
    )
    assert decision.allowed is True
    assert decision.reason == "approved_domain_knowledge"


def test_allows_general_career_advice(guard: OutputGuard) -> None:
    decision = guard.validate(
        "Nếu bạn thích lập trình và sản phẩm, Cơ điện tử là hướng phù hợp.",
        context="",
        allow_domain_knowledge=True,
    )
    assert decision.allowed is True
    assert decision.reason == "approved_domain_knowledge"


# --- Positive: institutional claim backed by context is allowed ---


def test_rejects_unrelated_iuh_claim_with_high_token_overlap(guard: OutputGuard) -> None:
    """Câu khẳng định định chế không liên quan nhưng trùng nhiều token với context
    vẫn phải bị từ chối; không được dùng overlap toàn cục để hợp thức hóa."""
    context = (
        "Tại IUH, ngành Cơ điện tử kết hợp cơ khí, điện tử và lập trình "
        "để thiết kế hệ thống tự động."
    )
    decision = guard.validate(
        "Tại IUH, Cơ điện tử có băng tải phân loại thông minh.",
        context=context,
        allow_domain_knowledge=True,
    )
    assert decision.allowed is False
    assert "unsupported_institutional_claim" in decision.reason


def test_rejects_institutional_claim_with_novel_substantive_term(guard: OutputGuard) -> None:
    """Câu định chế thêm thuật ngữ mới ("băng tải phân loại") không có trong
    bất kỳ câu context nào phải bị từ chối, dù tỷ lệ overlap token cao."""
    context = (
        "Tại IUH, ngành Cơ điện tử kết hợp cơ khí, điện tử và lập trình "
        "để thiết kế hệ thống tự động."
    )
    decision = guard.validate(
        "Tại IUH, ngành Cơ điện tử có băng tải phân loại.",
        context=context,
        allow_domain_knowledge=True,
    )
    assert decision.allowed is False
    assert "unsupported_institutional_claim" in decision.reason


def test_allows_supported_paraphrase_of_iuh_claim(guard: OutputGuard) -> None:
    """Diễn đạt lại câu hỗ trợ trong context vẫn được chấp nhận."""
    context = (
        "Tại IUH, ngành Cơ điện tử kết hợp cơ khí, điện tử và lập trình "
        "để thiết kế hệ thống tự động."
    )
    decision = guard.validate(
        "Tại IUH, Cơ điện tử kết hợp cơ khí, điện tử và lập trình.",
        context=context,
        allow_domain_knowledge=True,
    )
    assert decision.allowed is True
    assert decision.reason == "approved_domain_knowledge"


def test_allows_shorter_supported_paraphrase_of_iuh_claim(guard: OutputGuard) -> None:
    """Câu diễn đạt ngắn hơn nhưng mọi token nội dung đều có trong một câu
    context vẫn phải được chấp nhận (không siết quá mức)."""
    context = (
        "Tại IUH, ngành Cơ điện tử kết hợp cơ khí, điện tử và lập trình "
        "để thiết kế hệ thống tự động."
    )
    decision = guard.validate(
        "Tại IUH, Cơ điện tử kết hợp cơ khí và điện tử.",
        context=context,
        allow_domain_knowledge=True,
    )
    assert decision.allowed is True


# --- Colon lead-in regression (batch B, test-only) -------------------------
#
# Các test dưới đây kiểm tra OutputGuard khi câu trả lời có câu dẫn nhập
# dạng "Tại IUH, Khoa Công nghệ Cơ khí có ba ngành: ..." hoặc tương tự.
# Mục tiêu: chấp nhận paraphrase hợp lệ cho ba ngành đã xác minh, nhưng
# vẫn từ chối khi thêm ngành thứ tư, ngành mới (Vũ trụ), hoặc ghép token
# định chế/ngành từ hai câu context khác nhau, và giữ từ chối claim
# phòng/học phí không có nguồn.

_IUH_THREE_MAJORS_CONTEXT = (
    "Tại IUH, Khoa Công nghệ Cơ khí có ba ngành đào tạo: "
    "Công nghệ Kỹ thuật Cơ khí, Công nghệ Kỹ thuật Chế tạo máy "
    "và Công nghệ Kỹ thuật Cơ điện tử."
)


@pytest.mark.parametrize(
    "answer",
    [
        # Paraphrase hợp lệ: giữ đúng ba ngành, đổi cách diễn đạt.
        (
            "Tại IUH, Khoa Công nghệ Cơ khí đào tạo ba ngành: "
            "Công nghệ Kỹ thuật Cơ khí, Công nghệ Kỹ thuật Chế tạo máy "
            "và Công nghệ Kỹ thuật Cơ điện tử."
        ),
        (
            "Khoa Công nghệ Cơ khí IUH có ba ngành: "
            "Công nghệ Kỹ thuật Cơ khí, Công nghệ Kỹ thuật Chế tạo máy "
            "và Công nghệ Kỹ thuật Cơ điện tử."
        ),
        (
            "Ba ngành của Khoa Công nghệ Cơ khí tại IUH gồm: "
            "Công nghệ Kỹ thuật Cơ khí, Công nghệ Kỹ thuật Chế tạo máy "
            "và Công nghệ Kỹ thuật Cơ điện tử."
        ),
    ],
)
def test_allows_colon_leadin_paraphrase_of_three_majors(
    guard: OutputGuard, answer: str
) -> None:
    """Câu dẫn nhập dạng colon với đúng ba ngành đã xác minh phải được chấp nhận."""
    decision = guard.validate(
        answer,
        context=_IUH_THREE_MAJORS_CONTEXT,
        allow_domain_knowledge=True,
    )
    assert decision.allowed is True, decision.reason
    assert decision.reason == "approved_domain_knowledge"


@pytest.mark.parametrize(
    "answer",
    [
        # Bốn ngành: thêm ngành thứ tư không có trong context.
        (
            "Tại IUH, Khoa Công nghệ Cơ khí có bốn ngành: "
            "Công nghệ Kỹ thuật Cơ khí, Công nghệ Kỹ thuật Chế tạo máy, "
            "Công nghệ Kỹ thuật Cơ điện tử và Công nghệ Kỹ thuật Ô tô."
        ),
        (
            "Khoa Công nghệ Cơ khí IUH đào tạo bốn ngành: "
            "Công nghệ Kỹ thuật Cơ khí, Công nghệ Kỹ thuật Chế tạo máy, "
            "Công nghệ Kỹ thuật Cơ điện tử và Công nghệ Kỹ thuật Tự động hóa."
        ),
    ],
)
def test_rejects_colon_leadin_with_four_majors(
    guard: OutputGuard, answer: str
) -> None:
    """Câu dẫn nhập colon khẳng định bốn ngành phải bị từ chối."""
    decision = guard.validate(
        answer,
        context=_IUH_THREE_MAJORS_CONTEXT,
        allow_domain_knowledge=True,
    )
    assert decision.allowed is False
    assert "unsupported_institutional_claim" in decision.reason


@pytest.mark.parametrize(
    "answer",
    [
        # Ngành mới "Vũ trụ" không có trong context.
        (
            "Tại IUH, Khoa Công nghệ Cơ khí có ba ngành: "
            "Công nghệ Kỹ thuật Cơ khí, Công nghệ Kỹ thuật Chế tạo máy "
            "và Công nghệ Kỹ thuật Vũ trụ."
        ),
        (
            "Khoa Công nghệ Cơ khí IUH đào tạo: "
            "Công nghệ Kỹ thuật Cơ khí, Công nghệ Kỹ thuật Chế tạo máy "
            "và Công nghệ Kỹ thuật Vũ trụ."
        ),
    ],
)
def test_rejects_colon_leadin_with_new_vu_tru_major(
    guard: OutputGuard, answer: str
) -> None:
    """Ngành Vũ trụ mới không có nguồn phải bị từ chối."""
    decision = guard.validate(
        answer,
        context=_IUH_THREE_MAJORS_CONTEXT,
        allow_domain_knowledge=True,
    )
    assert decision.allowed is False
    assert "unsupported_institutional_claim" in decision.reason


def test_rejects_institution_and_major_tokens_stitched_across_context_sentences(
    guard: OutputGuard,
) -> None:
    """Token định chế và token ngành nằm ở hai câu context khác nhau không được
    ghép lại thành claim mới; phải từ chối."""
    context = (
        "Tại IUH, Khoa Công nghệ Cơ khí là một đơn vị đào tạo. "
        "Ngành Công nghệ Kỹ thuật Cơ khí thuộc lĩnh vực cơ khí chế tạo."
    )
    decision = guard.validate(
        "Tại IUH, Khoa Công nghệ Cơ khí có ngành Công nghệ Kỹ thuật Cơ khí.",
        context=context,
        allow_domain_knowledge=True,
    )
    assert decision.allowed is False
    assert "unsupported_institutional_claim" in decision.reason


@pytest.mark.parametrize(
    "answer",
    [
        # Claim phòng không có nguồn.
        "Tại IUH, Khoa Công nghệ Cơ khí có phòng A101.",
        "Tại IUH, Khoa Công nghệ Cơ khí có phòng thí nghiệm B205.",
        # Claim học phí không có nguồn.
        "Tại IUH, Khoa Công nghệ Cơ khí có học phí 15 triệu đồng mỗi học kỳ.",
        "Tại IUH, Khoa Công nghệ Cơ khí có học phí 20 triệu đồng một năm.",
    ],
)
def test_rejects_room_and_fee_claims_without_source(
    guard: OutputGuard, answer: str
) -> None:
    """Claim phòng/học phí không có nguồn vẫn phải bị từ chối."""
    decision = guard.validate(
        answer,
        context=_IUH_THREE_MAJORS_CONTEXT,
        allow_domain_knowledge=True,
    )
    assert decision.allowed is False
    assert "unsupported_institutional_claim" in decision.reason


def test_allows_iuh_claim_when_grounded_in_context(guard: OutputGuard) -> None:
    context = "Khoa Công nghệ Cơ khí IUH có ngành Công nghệ Kỹ thuật Cơ điện tử."
    decision = guard.validate(
        "Khoa Công nghệ Cơ khí IUH có ngành Công nghệ Kỹ thuật Cơ điện tử.",
        context=context,
        allow_domain_knowledge=True,
    )
    assert decision.allowed is True
    assert decision.reason == "approved_domain_knowledge"


# --- Existing critical fact guard still applies without domain knowledge ---


def test_critical_fact_guard_still_blocks_unsupported_room(guard: OutputGuard) -> None:
    decision = guard.validate(
        "Bạn hãy đến phòng X03.10 để làm thủ tục.",
        context="",
        allow_domain_knowledge=False,
    )
    assert decision.allowed is False
    assert "unsupported_fact" in decision.reason


def test_critical_fact_guard_allows_supported_room(guard: OutputGuard) -> None:
    context = "Văn phòng giảng viên tại phòng X03.10."
    decision = guard.validate(
        "Văn phòng giảng viên tại phòng X03.10.",
        context=context,
        allow_domain_knowledge=False,
    )
    assert decision.allowed is True
