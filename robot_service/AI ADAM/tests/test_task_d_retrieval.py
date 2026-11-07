import os
import sqlite3
import sys
import tempfile
import unittest


PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from src.database_schema import ensure_schema
from src import config
from src.db_tools import route_structured_tool_query
from src.retrieval import (
    HybridRetriever,
    answer_is_grounded,
    classify_query_intent,
    requires_verified_internal_source,
)


class TaskDRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.original_db_path = config.SQLITE_DB_PATH
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = handle.name
        handle.close()
        conn = sqlite3.connect(self.db_path)
        conn.executescript(
            """
            CREATE TABLE phong_ban (
                id INTEGER PRIMARY KEY, ma_phong TEXT UNIQUE NOT NULL,
                ten_tieng_viet TEXT NOT NULL, ten_tieng_anh TEXT,
                toa_nha TEXT, tang TEXT, chuc_nang TEXT,
                nguoi_phu_trach TEXT, aliases TEXT
            );
            CREATE TABLE nhan_su (
                id INTEGER PRIMARY KEY, ho_ten TEXT NOT NULL,
                hoc_ham_hoc_vi TEXT, chuc_vu TEXT NOT NULL, bo_mon TEXT,
                chuyen_nganh TEXT, so_dien_thoai TEXT, email TEXT,
                phong_lam_viec TEXT, mo_ta TEXT
            );
            CREATE TABLE nganh_dao_tao (
                id INTEGER PRIMARY KEY, ma_nganh TEXT NOT NULL,
                ten_tieng_viet TEXT NOT NULL, ten_tieng_anh TEXT,
                he_dao_tao TEXT, to_hop_xet_tuyen TEXT,
                thoi_gian_dao_tao TEXT, mo_ta TEXT, co_hoi_viec_lam TEXT
            );
            INSERT INTO phong_ban VALUES
                (1,'X03.03','Phòng thực hành Cơ điện tử','Mechatronics Lab','Nhà X','Lầu 3',
                 'Thực hành robot, PLC và cảm biến','Bộ môn Cơ điện tử','robot, plc, cam bien');
            INSERT INTO nhan_su VALUES
                (1,'Nguyễn Văn A','TS','Giảng viên','Bộ môn Cơ điện tử','Robot, tự động hóa',
                 '0900000000','a@iuh.edu.vn','Phòng X03.03','Giảng dạy robot');
            INSERT INTO nganh_dao_tao VALUES
                (1,'7510203','Công nghệ Kỹ thuật Cơ điện tử','Mechatronics','Đại học chính quy',
                 'A00, A01','4,5 năm','Tích hợp cơ khí, điện tử và lập trình robot',
                 'Kỹ sư robot và tự động hóa');
            """
        )
        ensure_schema(conn)
        conn.close()
        config.SQLITE_DB_PATH = self.db_path

    def tearDown(self):
        config.SQLITE_DB_PATH = self.original_db_path
        os.unlink(self.db_path)

    def test_schema_recheck_preserves_department_updated_at(self):
        from unittest.mock import patch
        conn = sqlite3.connect(self.db_path)
        try:
            before = conn.execute("SELECT id, updated_at FROM bo_mon ORDER BY id").fetchall()
            with patch("src.database_schema._utc_now", return_value="2099-01-01T00:00:00+00:00"):
                ensure_schema(conn)
            self.assertEqual(conn.execute("SELECT id, updated_at FROM bo_mon ORDER BY id").fetchall(), before)
        finally:
            conn.close()

    def test_schema_migration_adds_relations_and_metadata(self):
        conn = sqlite3.connect(self.db_path)
        try:
            staff = conn.execute(
                "SELECT bo_mon_id, phong_ban_id, review_status, is_verified FROM nhan_su"
            ).fetchone()
            self.assertIsNotNone(staff[0])
            self.assertEqual(staff[1], 1)
            self.assertEqual(staff[2:], ("APPROVED", 1))
            self.assertGreater(conn.execute("SELECT COUNT(*) FROM nhan_su_nganh").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0], "2")
        finally:
            conn.close()

    def test_fts_bm25_finds_natural_language_without_vector(self):
        retriever = HybridRetriever(self.db_path, vector_store=False)
        result = retriever.retrieve("Nơi nào phù hợp để thực hành robot và cảm biến?")
        self.assertTrue(result.accepted, result.reason)
        self.assertTrue(any(item.source.entity_type == "phong_ban" for item in result.items))
        self.assertIn("sqlite://", result.as_context())

    def test_unrelated_query_is_rejected_by_relevance_threshold(self):
        retriever = HybridRetriever(self.db_path, vector_store=False)
        result = retriever.retrieve("thời tiết ở Hà Nội ngày mai")
        self.assertFalse(result.accepted)
        self.assertEqual(result.sources, [])

    def test_intent_router_separates_exact_and_semantic_questions(self):
        self.assertEqual(classify_query_intent("Email của giảng viên Nguyễn Văn A là gì?"), "structured")
        self.assertEqual(classify_query_intent("Ngành nào phù hợp để học robot?"), "semantic")

    def test_domain_knowledge_only_for_non_internal_questions(self):
        self.assertFalse(requires_verified_internal_source(
            "Digital Twin được ứng dụng trong sản xuất như thế nào?"
        ))
        self.assertTrue(requires_verified_internal_source(
            "Học phí ngành Cơ điện tử tại IUH là bao nhiêu?"
        ))

    def test_structured_tool_returns_grounded_direct_answer(self):
        result = route_structured_tool_query("Email của Nguyễn Văn A là gì?")
        self.assertEqual(result["tool_name"], "tra_cuu_giang_vien")
        self.assertIn("a@iuh.edu.vn", result["direct_answer"])
        context = "[NGUỒN S1] type=sqlite_tool\n" + result["context"]
        self.assertTrue(answer_is_grounded(result["direct_answer"], context)[0])

    def test_grounding_blocks_unsupported_critical_fact(self):
        context = "Phòng thực hành Cơ điện tử ở X03.03."
        self.assertTrue(answer_is_grounded("Phòng này ở X03.03.", context)[0])
        passed, reason = answer_is_grounded("Phòng này ở X09.99.", context)
        self.assertFalse(passed)
        self.assertIn("unsupported_fact", reason)

    def test_grounding_ignores_source_header_token_budget(self):
        context = (
            "[NGUỒN S1] type=sqlite_tool; entity=nhan_su; "
            "url=sqlite://khoa_co_khi/nhan_su; verified=true\n"
            "Họ tên: Tiến sĩ Lê Ngọc Trân. Chức vụ: Trưởng Bộ môn. "
            "Đơn vị/Bộ môn: Bộ môn Cơ điện tử."
        )
        answer = "Dạ, Tiến sĩ Lê Ngọc Trân là Trưởng Bộ môn Cơ điện tử ạ."
        passed, reason = answer_is_grounded(answer, context)
        self.assertTrue(passed, reason)


if __name__ == "__main__":
    unittest.main()
