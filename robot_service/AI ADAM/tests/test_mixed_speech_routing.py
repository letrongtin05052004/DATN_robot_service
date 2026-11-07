"""Regression Batch A: routing mixed speech cho raw M5 và các biên liên quan.

Bảo vệ:
- raw M5 (Redmi/Android làm camera cho robot) -> semantic, route None (không X03.12).
- câu hỏi kỹ thuật về điện thoại -> semantic.
- yêu cầu liên hệ thật (email / số điện thoại) -> structured.
- yêu cầu vị trí phòng EDM -> vẫn tra cứu phòng EDM.
- ranh giới từ: "edm" không khớp trong "redmi", "cam" không khớp trong "camera".
"""

import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from src.retrieval import classify_query_intent
from src.db_tools import route_structured_tool_query, tra_cuu_phong_ban


RAW_M5 = (
    "Mình nói rồi sang thiết bị khác điện thoại redmi chạy Android "
    "có dùng làm camera cho robot qua wi-fi được không "
    "Em đang nói điện thoại thật không phải bo mạch trả lời hai câu thôi"
)


def test_raw_m5_is_semantic_and_not_routed():
    assert classify_query_intent(RAW_M5) == "semantic"
    assert route_structured_tool_query(RAW_M5) is None


def test_canonical_phone_query_is_semantic():
    q = "điện thoại redmi chạy Android dùng làm camera cho robot qua wifi được không"
    assert classify_query_intent(q) == "semantic"
    assert route_structured_tool_query(q) is None


def test_phone_repair_technical_query_stays_semantic():
    assert classify_query_intent("điện thoại bị hỏng thì sửa ở đâu") == "semantic"


def test_real_contact_staff_request_stays_structured():
    assert classify_query_intent("cho tôi số điện thoại của giáo vụ khoa cơ khí") == "structured"
    assert classify_query_intent("xin email của giảng viên bộ môn") == "structured"


def _lookup(tu_khoa):
    """Tra phòng ban; chỉ skip khi thiếu hạ tầng SQLite, lỗi khác fail thẳng."""
    try:
        return tra_cuu_phong_ban.invoke({"tu_khoa": tu_khoa})
    except (sqlite3.Error, FileNotFoundError, ModuleNotFoundError) as exc:
        pytest.skip(f"SQLite phòng ban không khả dụng: {exc}")


def test_edm_room_positive():
    out = _lookup("edm")
    assert "không tìm thấy" not in out


def test_boundary_redmi_not_edm_room():
    out = _lookup("redmi")
    assert "không tìm thấy" in out


def test_boundary_camera_not_cadcam_room():
    out = _lookup("camera")
    assert "cad" not in out.lower()


PHONE_AS_DEVICE_VARIANTS = (
    "Bạn cho tôi biết điện thoại Redmi chạy Android làm camera robot được không",
    "Tìm điện thoại Redmi để làm camera cho robot",
    "Điện thoại nào dùng làm camera robot được",
)


def test_phone_as_camera_robot_device_is_semantic():
    for q in PHONE_AS_DEVICE_VARIANTS:
        assert classify_query_intent(q) == "semantic", q
        assert route_structured_tool_query(q) is None, q


def test_staff_contact_with_android_purpose_stays_structured():
    q = "Cho tôi số điện thoại của thầy để hỏi về điện thoại Android làm camera robot"
    assert classify_query_intent(q) == "structured"


def test_plain_phone_number_staff_request_stays_structured():
    assert classify_query_intent("Số điện thoại giáo vụ khoa cơ khí là gì") == "structured"
