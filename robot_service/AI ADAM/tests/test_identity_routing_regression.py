"""Regression tests for _is_adam_identity_question and _is_pure_chat.

Prevents Vietnamese diacritic-stripping collision where 'máy là ai'
(e.g. 'trưởng bộ môn công nghệ chế tạo máy là ai',
'trưởng bộ môn cơ sở thiết kế máy là ai') falsely matched 'may la ai'
('mày là ai') and routed department-head queries to identity_ack / pure_chat
instead of SQLite lookup.
"""

import pytest

from src.assistant import AdmissionAssistant
from src.db_tools import route_structured_tool_query


@pytest.mark.parametrize(
    "query",
    [
        "trưởng bộ môn công nghệ chế tạo máy là ai",
        "mình hỏi bạn trưởng bộ môn công nghệ chế tạo máy là ai",
        "trưởng bộ môn cơ sở thiết kế máy là ai",
        "trưởng bộ môn chế tạo máy là ai",
        "trưởng bộ môn cơ điện tử là ai",
        "truong bo mon cong nghe che tao may la ai",
        "truong bo mon co so thiet ke may la ai",
        "chào bạn trưởng bộ môn cơ điện tử là ai",
        "chào bạn trưởng bộ môn công nghệ chế tạo máy là ai",
        "xin chào trưởng khoa cơ khí là ai",
    ],
)
def test_department_head_queries_not_hijacked_as_identity_or_pure_chat(query: str):
    assert AdmissionAssistant._is_adam_identity_question(query) is False
    assert AdmissionAssistant._is_pure_chat(query) is False


@pytest.mark.parametrize(
    "query",
    [
        "bạn là ai",
        "em là ai",
        "mày là ai",
        "mày là ai vậy",
        "may la ai",
        "ê mày là ai",
        "mày tên gì",
        "may ten gi",
        "Adam là ai",
        "bạn tên gì",
        "giới thiệu bản thân",
        "bạn là nam hay nữ",
    ],
)
def test_real_identity_questions_still_detected(query: str):
    assert AdmissionAssistant._is_adam_identity_question(query) is True


@pytest.mark.parametrize(
    "query, expected_name",
    [
        ("trưởng bộ môn cơ điện tử là ai", "Lê Ngọc Trân"),
        ("trưởng bộ môn công nghệ chế tạo máy là ai", "Nguyễn Khoa Triều"),
        ("trưởng bộ môn cơ sở thiết kế máy là ai", "Đặng Hoàng Minh"),
    ],
)
def test_department_head_queries_resolve_in_sqlite_tool(query: str, expected_name: str):
    res = route_structured_tool_query(query)
    assert res is not None
    assert res["tool_name"] == "tra_cuu_giang_vien"
    assert expected_name in res["context"]
