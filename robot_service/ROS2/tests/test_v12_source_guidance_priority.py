"""Unit test cho Bản sửa lỗi v1.2: Thứ tự ưu tiên EntityResolver và `source_guidance`.

Mục 1 (Pre-registration Protocol v1.1):
EntityResolver chạy trước. Nếu câu hỏi có phòng ban/thực thể trong CSDL (X3.01, X3.02...)
thì đi nhánh CSDL/RAG.
`source_guidance` chỉ kích hoạt khi câu hỏi thực sự hỏi về lịch học, thời khóa biểu,
mã lớp sinh viên cá nhân VÀ không nhắc tới phòng nào trong CSDL.
"""

from pathlib import Path
import pytest
from src.assistant import AdmissionAssistant


@pytest.fixture(scope="module")
def assistant():
    return AdmissionAssistant()


def test_db_rooms_bypass_source_guidance(assistant):
    """Các câu hỏi phòng ban CSDL không được bị source_guidance chặn nhầm."""
    room_queries = [
        "Phòng X3.01 của khoa Công nghệ Cơ khí nằm ở đâu?",
        "Phòng thực hành CAD CAM của khoa nằm tại phòng số mấy?",
        "Phòng thí nghiệm Kỹ thuật Đo lường Cơ khí ở vị trí nào?",
        "Phòng X3.02 là phòng gì vậy robot?",
    ]
    for q in room_queries:
        # Nếu _source_guidance_answer được gọi, nó phải trả về None cho các câu này
        ans = assistant._source_guidance_answer(q)
        assert ans is None, f"Câu tra phòng CSDL '{q}' bị source_guidance chặn nhầm thành: {ans}"


def test_timetable_student_guidance_preserved(assistant):
    """Các câu hỏi thời khóa biểu/lịch học cá nhân vẫn được source_guidance hướng dẫn."""
    timetable_queries = [
        "Thời khóa biểu cá nhân của sinh viên tra cứu ở đâu?",
        "Lịch học theo mã lớp sinh viên bắt đầu kiểm tra ở kênh nào?",
        "Lịch thi học kỳ của sinh viên xem ở đâu trước khi đi học?",
    ]
    for q in timetable_queries:
        ans = assistant._source_guidance_answer(q)
        assert ans is not None, f"Câu hỏi thời khóa biểu '{q}' phải được source_guidance hướng dẫn!"
        assert "thời khóa biểu" in ans.lower() or "kênh chính thức" in ans.lower() or "cổng thông tin" in ans.lower()
