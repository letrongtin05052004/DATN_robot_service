"""Tests cho chuẩn hóa thuật ngữ PLC từ transcript STT.

Bao phủ:
- Token độc lập "blc" -> PLC
- Cách đọc "bi eo si", "bê lờ sê" -> PLC
- Case/punctuation
- Negative: BC, BMC, public, từ dài chứa blc
- Routing: InputScopeGuard().classify(clean_voice_input(...)).allowed cho PLC
- validate_vietnamese_text(...).allowed chấp nhận câu hỏi PLC
"""

import pytest

from src.assistant import clean_voice_input
from src.scope_guard import InputScopeGuard
from src.language_policy import validate_vietnamese_text


# ---------- Canonicalize token độc lập ----------

@pytest.mark.parametrize(
    "raw,expected",
    [
        ("blc là gì", "PLC là gì"),
        ("BLC là gì", "PLC là gì"),
        ("Blc là gì?", "PLC là gì?"),
        ("blc la gi", "PLC la gi"),
        ("cho tôi hỏi blc là gì", "cho tôi hỏi PLC là gì"),
        ("blc.", "PLC."),
        ("blc, là gì", "PLC, là gì"),
    ],
)
def test_blc_token_thanh_plc(raw, expected):
    assert clean_voice_input(raw) == expected


# ---------- Cách đọc ----------

@pytest.mark.parametrize(
    "raw,expected",
    [
        ("bi eo si là gì", "PLC là gì"),
        ("Bi Eo Si là gì", "PLC là gì"),
        ("bi eo si la gi", "PLC la gi"),
        ("bê lờ sê là gì", "PLC là gì"),
        ("Bê Lờ Sê là gì", "PLC là gì"),
        ("bê lờ sê la gi", "PLC la gi"),
        ("be lo se là gì", "PLC là gì"),
    ],
)
def test_cach_doc_thanh_plc(raw, expected):
    assert clean_voice_input(raw) == expected


# ---------- Negative: không đổi BC/BMC/public/từ dài ----------

@pytest.mark.parametrize(
    "raw",
    [
        "BC là gì",
        "BMC là gì",
        "public là gì",
        "blcxyz là gì",
        "xblc là gì",
        "ablc là gì",
        "blcx là gì",
        "blcxyzabc",
    ],
)
def test_negative_khong_doi(raw):
    out = clean_voice_input(raw)
    assert "PLC" not in out, f"Không được đổi {raw!r} thành PLC, nhận {out!r}"


def test_negative_bc_bmc_giu_nguyen():
    assert clean_voice_input("BC là gì") == "BC là gì"
    assert clean_voice_input("BMC là gì") == "BMC là gì"


# ---------- Giữ replacements cũ ----------

@pytest.mark.parametrize(
    "raw,expected",
    [
        ("iuh là gì", "IUH là gì"),
        ("đh công nghiệp là gì", "Đại học Công nghiệp là gì"),
        ("trưởng khoa là gì", "Trưởng khoa là gì"),
    ],
)
def test_giu_replacements_cu(raw, expected):
    assert clean_voice_input(raw) == expected


# ---------- Routing: InputScopeGuard cho PLC ----------

@pytest.mark.parametrize(
    "raw",
    [
        "blc là gì",
        "BLC là gì",
        "bi eo si là gì",
        "bê lờ sê là gì",
        "PLC là gì",
    ],
)
def test_scope_guard_cho_phep_plc(raw):
    cleaned = clean_voice_input(raw)
    assert "PLC" in cleaned, f"clean_voice_input({raw!r}) = {cleaned!r} thiếu PLC"
    decision = InputScopeGuard().classify(cleaned)
    assert decision.allowed is True, f"InputScopeGuard từ chối {cleaned!r}: {decision!r}"


# ---------- Language guard ----------

@pytest.mark.parametrize(
    "raw",
    [
        "blc là gì",
        "bi eo si là gì",
        "bê lờ sê là gì",
    ],
)
def test_validate_vietnamese_text_chap_nhan(raw):
    cleaned = clean_voice_input(raw)
    decision = validate_vietnamese_text(cleaned)
    assert decision.allowed is True, f"validate_vietnamese_text từ chối {cleaned!r}: {decision!r}"
