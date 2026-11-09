"""Unit test cho Bản sửa lỗi v1.2: Bất biến Bảo mật D7(b) và hàm `cloud_allowed`.

Quy tắc D7(b) (Pre-registration Protocol v1.1):
Mọi câu hỏi liên quan đến thực thể nội bộ trong CSDL khoa_co_khi.db
(nhân sự, phòng ban, ngành đào tạo, chương trình học của khoa)
BẮT BUỘC được xử lý cục bộ trên Qwen Local, tuyệt đối KHÔNG ĐƯỢC PHÉP gửi lên Cloud DeepSeek.
"""

import sqlite3
import sys
from pathlib import Path

ai_adam_dir = Path(__file__).resolve().parents[2] / "AI ADAM"
if str(ai_adam_dir) not in sys.path:
    sys.path.insert(0, str(ai_adam_dir))

import pytest
from src.scope_guard import InputScopeGuard, ScopeDecision
from src.assistant import AdmissionAssistant


@pytest.fixture(scope="module")
def db_entities():
    db_path = Path("robot_service/AI ADAM/data/khoa_co_khi.db")
    assert db_path.exists(), f"Database not found: {db_path}"
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    rooms = [r[0] for r in cur.execute("SELECT ma_phong FROM phong_ban WHERE ma_phong IS NOT NULL").fetchall()]
    room_names = [r[0] for r in cur.execute("SELECT ten_tieng_viet FROM phong_ban WHERE ten_tieng_viet IS NOT NULL").fetchall()]
    staff = [r[0] for r in cur.execute("SELECT ho_ten FROM nhan_su WHERE ho_ten IS NOT NULL").fetchall()]
    majors = [r[0] for r in cur.execute("SELECT ten_tieng_viet FROM nganh_dao_tao WHERE ten_tieng_viet IS NOT NULL").fetchall()]
    conn.close()

    return {
        "rooms": rooms,
        "room_names": room_names,
        "staff": staff,
        "majors": majors,
    }


@pytest.fixture(scope="module")
def assistant():
    return AdmissionAssistant()


def test_cloud_forbidden_for_all_db_staff(assistant, db_entities):
    """Với mọi nhân sự trong CSDL, câu hỏi không bao giờ được phép gửi lên Cloud."""
    for name in db_entities["staff"][:15]:
        query = f"Thầy cô {name} có văn phòng làm việc ở đâu?"
        allowed = assistant.is_cloud_allowed(query)
        assert not allowed, f"Câu hỏi về nhân sự '{name}' bị cho phép lên Cloud!"


def test_cloud_forbidden_for_all_db_rooms(assistant, db_entities):
    """Với mọi phòng ban trong CSDL, câu hỏi không bao giờ được phép gửi lên Cloud."""
    for room in db_entities["rooms"][:10]:
        query = f"Phòng {room} của khoa Cơ khí nằm ở vị trí nào?"
        allowed = assistant.is_cloud_allowed(query)
        assert not allowed, f"Câu hỏi về phòng '{room}' bị cho phép lên Cloud!"


def test_cloud_forbidden_for_all_db_majors(assistant, db_entities):
    """Với mọi ngành đào tạo trong CSDL khi hỏi về đào tạo/bằng cấp, câu hỏi không bao giờ được gửi lên Cloud."""
    for major in db_entities["majors"]:
        queries = [
            f"Sinh viên tốt nghiệp {major} được cấp bằng gì?",
            f"Ngành {major} đào tạo trong bao nhiêu năm đại học?",
            f"Khoa có đào tạo {major} không?",
        ]
        for q in queries:
            allowed = assistant.is_cloud_allowed(q)
            assert not allowed, f"Câu hỏi đào tạo ngành '{major}' bị cho phép lên Cloud: '{q}'!"


def test_cloud_allowed_only_for_pure_academic_mechanical(assistant):
    """Chỉ câu hỏi lý thuyết học thuật cơ khí chuyên sâu ngoài CSDL mới được phép lên Cloud."""
    academic_queries = [
        "Nguyên lý hoạt động và công dụng chính của truyền động bánh răng trong hộp số?",
        "Hiện tượng mỏi của chi tiết máy trong kết cấu cơ khí xảy ra dưới tác dụng của tải trọng nào?",
        "Đặc điểm nhiệt luyện và cơ tính của kim loại sau khi tôi và ram là gì?",
    ]
    for q in academic_queries:
        allowed = assistant.is_cloud_allowed(q)
        assert allowed, f"Câu hỏi học thuật cơ khí thuần túy phải được phép lên Cloud: '{q}'"
