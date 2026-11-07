"""Unit tests cho Schema, Seed Taxonomy và Workflow State Machine (Task H)."""

import os
import sqlite3
import sys
import tempfile
import unittest

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from src import config
from src.database_schema import ensure_schema
from src.knowledge_store import KnowledgeStore


class TaskHSchemaWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.original_db_path = config.SQLITE_DB_PATH
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = handle.name
        handle.close()
        config.SQLITE_DB_PATH = self.db_path
        self.store = KnowledgeStore(self.db_path)

    def tearDown(self):
        config.SQLITE_DB_PATH = self.original_db_path
        if os.path.exists(self.db_path):
            try:
                os.unlink(self.db_path)
            except Exception:
                pass

    def test_ensure_schema_creates_all_nine_task_h_tables(self):
        conn = sqlite3.connect(self.db_path)
        try:
            # Chạy lặp lại để chứng minh idempotence
            ensure_schema(conn)
            ensure_schema(conn)

            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            expected_tables = {
                "knowledge_domains",
                "knowledge_topics",
                "approved_sources",
                "blocked_topics",
                "web_documents",
                "source_versions",
                "knowledge_chunks",
                "document_reviews",
                "crawl_jobs",
            }
            self.assertTrue(expected_tables.issubset(tables), f"Thiếu bảng: {expected_tables - tables}")

            task_h_ver = conn.execute(
                "SELECT value FROM schema_meta WHERE key='task_h_schema_version'"
            ).fetchone()
            self.assertIsNotNone(task_h_ver)
            self.assertEqual(task_h_ver[0], "3")
        finally:
            conn.close()

    def test_seed_taxonomy_covers_three_domains_and_all_priority_topics(self):
        conn = sqlite3.connect(self.db_path)
        try:
            domains = {
                row[0] for row in conn.execute("SELECT code FROM knowledge_domains").fetchall()
            }
            self.assertTrue({"co_khi", "che_tao_may", "co_dien_tu"}.issubset(domains))

            topics = {
                row[0]: row[1]
                for row in conn.execute(
                    "SELECT code, domain_code FROM knowledge_topics WHERE domain_code='co_dien_tu'"
                ).fetchall()
            }
            expected_mechatronics_topics = {
                "tu_dong_hoa",
                "iot_cong_nghiep",
                "plc",
                "scada_hmi",
                "robot_cong_nghiep",
                "he_thong_nhung",
                "vi_dieu_khien",
                "cam_bien_co_cau_chap_hanh",
                "dieu_khien",
                "nha_may_thong_minh",
                "so_sanh_tu_dong_hoa_co_dien_tu",
            }
            self.assertTrue(
                expected_mechatronics_topics.issubset(set(topics.keys())),
                f"Thiếu topics: {expected_mechatronics_topics - set(topics.keys())}",
            )

            # Kiểm tra topic ưu tiên so sánh
            compare_topic = conn.execute(
                "SELECT priority, aliases FROM knowledge_topics WHERE code='so_sanh_tu_dong_hoa_co_dien_tu'"
            ).fetchone()
            self.assertIsNotNone(compare_topic)
            self.assertGreaterEqual(compare_topic[0], 10)
            self.assertIn("tu dong hoa hay co dien tu", compare_topic[1])
        finally:
            conn.close()

    def test_ingest_creates_pending_version_and_chunks(self):
        content = (
            "# Lập trình PLC Siemens S7-1200\n\n"
            "PLC là bộ điều khiển logic lập trình được sử dụng rộng rãi trong các dây chuyền tự động hóa. "
            "Người kỹ sư sẽ lập trình thang Logic (Ladder) để điều khiển động cơ servo và van khí nén.\n\n"
            "Hệ thống giúp tối ưu hóa chu trình sản xuất công nghiệp và kiểm soát lỗi linh hoạt."
        ).encode("utf-8")

        doc_id, ver_id, action = self.store.ingest_document(
            url_or_identifier="https://example.com/plc-s7-1200",
            content_bytes=content,
            mime_type="text/markdown",
            source_type="web",
        )

        self.assertEqual(action, "created")
        conn = sqlite3.connect(self.db_path)
        try:
            doc = conn.execute("SELECT review_status, current_approved_version_id FROM web_documents WHERE id=?", (doc_id,)).fetchone()
            self.assertEqual(doc[0], "PENDING_REVIEW")
            self.assertIsNone(doc[1])  # Chưa có phiên bản duyệt nào

            ver = conn.execute("SELECT review_status FROM source_versions WHERE id=?", (ver_id,)).fetchone()
            self.assertEqual(ver[0], "PENDING_REVIEW")

            chunks = conn.execute(
                "SELECT review_status, domain_code, topic_code FROM knowledge_chunks WHERE version_id=?",
                (ver_id,),
            ).fetchall()
            self.assertGreater(len(chunks), 0)
            for c in chunks:
                self.assertEqual(c[0], "PENDING_REVIEW")
                self.assertEqual(c[1], "co_dien_tu")
        finally:
            conn.close()

    def test_state_machine_transitions_and_audit(self):
        content = b"# Robot ABB\n\nRobot cong nghiep ABB gap san pham tren bang chuyen."
        doc_id, ver_id, _ = self.store.ingest_document(
            "https://example.com/robot-abb", content, "text/markdown"
        )

        # 1. Phê duyệt thiếu reviewer phải báo lỗi
        with self.assertRaises(ValueError):
            self.store.approve(ver_id, reviewer="")

        # 2. Phê duyệt hợp lệ
        self.store.approve(ver_id, reviewer="Admin_01", reason="Tài liệu chuyên môn chuẩn")
        conn = sqlite3.connect(self.db_path)
        try:
            doc = conn.execute("SELECT review_status, current_approved_version_id FROM web_documents WHERE id=?", (doc_id,)).fetchone()
            self.assertEqual(doc[0], "APPROVED")
            self.assertEqual(doc[1], ver_id)

            ver = conn.execute("SELECT review_status FROM source_versions WHERE id=?", (ver_id,)).fetchone()
            self.assertEqual(ver[0], "APPROVED")

            # Kiểm tra audit review ghi đúng
            review = conn.execute(
                "SELECT reviewer, status_from, status_to, reason FROM document_reviews WHERE version_id=?",
                (ver_id,),
            ).fetchone()
            self.assertEqual(review[0], "Admin_01")
            self.assertEqual(review[1], "PENDING_REVIEW")
            self.assertEqual(review[2], "APPROVED")
        finally:
            conn.close()

        # 3. Đánh dấu hết hạn
        with self.assertRaises(ValueError):
            self.store.mark_expired(doc_id, reviewer="Admin_01", reason="")  # thiếu reason

        self.store.mark_expired(doc_id, reviewer="Admin_01", reason="Hết hiệu lực áp dụng")
        conn = sqlite3.connect(self.db_path)
        try:
            doc = conn.execute("SELECT review_status FROM web_documents WHERE id=?", (doc_id,)).fetchone()
            self.assertEqual(doc[0], "EXPIRED")
        finally:
            conn.close()

    def test_invalid_state_transitions_and_audit_integrity(self):
        url = "https://example.com/robot-kuka"
        content_v1 = b"# Robot Kuka\n\nNoi dung so sai ban 1."
        doc_id, v1_id, _ = self.store.ingest_document(url, content_v1, "text/markdown")

        # 1. Từ chối version 1
        self.store.reject(v1_id, reviewer="Reviewer_A", reason="Chat luong noi dung chua dat")
        conn = sqlite3.connect(self.db_path)
        try:
            ver1 = conn.execute("SELECT review_status FROM source_versions WHERE id=?", (v1_id,)).fetchone()
            self.assertEqual(ver1[0], "REJECTED")
            audit_count_before = conn.execute(
                "SELECT COUNT(*) FROM document_reviews WHERE version_id=?", (v1_id,)
            ).fetchone()[0]
            self.assertEqual(audit_count_before, 1)
        finally:
            conn.close()

        # 2. Không cho phép hồi sinh REJECTED -> APPROVED
        with self.assertRaises(ValueError):
            self.store.approve(v1_id, reviewer="Reviewer_B", reason="Thu hoi sinh")

        # 3. Không cho phép thao tác lặp REJECTED -> REJECTED
        with self.assertRaises(ValueError):
            self.store.reject(v1_id, reviewer="Reviewer_B", reason="Tu choi tiep")

        # Kiểm tra audit log bất biến: không ghi thêm review khi transition thất bại
        conn = sqlite3.connect(self.db_path)
        try:
            audit_count_after = conn.execute(
                "SELECT COUNT(*) FROM document_reviews WHERE version_id=?", (v1_id,)
            ).fetchone()[0]
            self.assertEqual(audit_count_after, 1)
        finally:
            conn.close()

        # 4. Tạo version 2 mới (PENDING_REVIEW) và duyệt thành công
        content_v2 = b"# Robot Kuka\n\nNoi dung hoan chinh ban 2 voi thong so chi tiet."
        _, v2_id, action = self.store.ingest_document(url, content_v2, "text/markdown")
        self.assertEqual(action, "new_version")

        self.store.approve(v2_id, reviewer="Reviewer_A", reason="Ban 2 da duoc bo sung day du")
        conn = sqlite3.connect(self.db_path)
        try:
            ver2 = conn.execute("SELECT review_status FROM source_versions WHERE id=?", (v2_id,)).fetchone()
            self.assertEqual(ver2[0], "APPROVED")
            doc = conn.execute("SELECT review_status, current_approved_version_id FROM web_documents WHERE id=?", (doc_id,)).fetchone()
            self.assertEqual(doc[0], "APPROVED")
            self.assertEqual(doc[1], v2_id)
        finally:
            conn.close()

        # 5. Không cho phép approve lặp lại trên version đã APPROVED
        with self.assertRaises(ValueError):
            self.store.approve(v2_id, reviewer="Reviewer_A", reason="Duyet lai")

        # 6. Đánh dấu mâu thuẫn từ APPROVED -> CONFLICTED
        self.store.mark_conflicted(doc_id, reviewer="Reviewer_A", reason="Phat hien mau thuan nguon tin")
        conn = sqlite3.connect(self.db_path)
        try:
            doc = conn.execute("SELECT review_status FROM web_documents WHERE id=?", (doc_id,)).fetchone()
            self.assertEqual(doc[0], "CONFLICTED")
        finally:
            conn.close()

        # Không cho phép mark_conflicted lặp lại
        with self.assertRaises(ValueError):
            self.store.mark_conflicted(doc_id, reviewer="Reviewer_A", reason="Mau thuan tiep")

        # 7. Cho phép CONFLICTED -> EXPIRED
        self.store.mark_expired(doc_id, reviewer="Reviewer_A", reason="Het han sau mau thuan")
        conn = sqlite3.connect(self.db_path)
        try:
            doc = conn.execute("SELECT review_status FROM web_documents WHERE id=?", (doc_id,)).fetchone()
            self.assertEqual(doc[0], "EXPIRED")
        finally:
            conn.close()

        # Không cho phép mark_expired lặp lại trên EXPIRED
        with self.assertRaises(ValueError):
            self.store.mark_expired(doc_id, reviewer="Reviewer_A", reason="Het han tiep")

    def test_versioning_and_duplicate_hash_detection(self):
        url = "https://example.com/automation-guide"
        v1_text = b"# Ban huong dan tu dong hoa\n\nNoi dung phien ban 1 ve SCADA."
        doc_id, v1_id, action1 = self.store.ingest_document(url, v1_text, "text/markdown")
        self.assertEqual(action1, "created")

        # Duyệt version 1
        self.store.approve(v1_id, reviewer="Lead")

        # Nạp lại y nguyên nội dung -> unchanged, không tạo version mới
        doc_id_same, v_same_id, action2 = self.store.ingest_document(url, v1_text, "text/markdown")
        self.assertEqual(action2, "unchanged")
        self.assertEqual(v_same_id, v1_id)

        # Nạp nội dung mới cho cùng URL -> new_version ở PENDING_REVIEW
        v2_text = b"# Ban huong dan tu dong hoa\n\nNoi dung phien ban 2 bo sung IIoT va Edge Computing."
        doc_id2, v2_id, action3 = self.store.ingest_document(url, v2_text, "text/markdown")
        self.assertEqual(action3, "new_version")
        self.assertNotEqual(v2_id, v1_id)

        conn = sqlite3.connect(self.db_path)
        try:
            doc = conn.execute("SELECT current_approved_version_id, latest_version_id FROM web_documents WHERE id=?", (doc_id,)).fetchone()
            # current_approved_version vẫn là v1 trong khi v2 đang chờ duyệt
            self.assertEqual(doc[0], v1_id)
            self.assertEqual(doc[1], v2_id)

            v2_row = conn.execute("SELECT review_status FROM source_versions WHERE id=?", (v2_id,)).fetchone()
            self.assertEqual(v2_row[0], "PENDING_REVIEW")
        finally:
            conn.close()

        # Nạp nội dung trùng ở URL khác -> phát hiện duplicate_of_id
        other_url = "https://example.com/mirror-doc"
        doc_dup_id, _, action_dup = self.store.ingest_document(other_url, v1_text, "text/markdown")
        conn = sqlite3.connect(self.db_path)
        try:
            dup_doc = conn.execute("SELECT duplicate_of_id FROM web_documents WHERE id=?", (doc_dup_id,)).fetchone()
            self.assertEqual(dup_doc[0], doc_id)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
