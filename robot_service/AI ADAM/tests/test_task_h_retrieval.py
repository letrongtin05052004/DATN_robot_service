"""Unit tests cho Hybrid Retrieval và Vector Store với tài liệu có kiểm duyệt (Task H)."""

import os
import sqlite3
import sys
import tempfile
import unittest

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from langchain_core.documents import Document
from src import config
from src.database_schema import ensure_schema
from src.knowledge_store import KnowledgeStore
from src.retrieval import HybridRetriever, RetrievalGuard, SourceReference


class FakeVectorStore:
    """Fake Chroma Vector Store phục vụ test không cần Ollama hoặc mạng."""

    def __init__(self):
        self.docs: list[Document] = []

    def set_documents(self, documents: list[Document]):
        self.docs = list(documents)

    def similarity_search_with_relevance_scores(self, query: str, k: int = 4):
        from src.database_schema import normalize_search_text
        q_tokens = set(normalize_search_text(query).split())
        results = []
        for d in self.docs:
            d_tokens = set(normalize_search_text(d.page_content).split())
            overlap = len(q_tokens & d_tokens)
            if overlap > 0:
                score = min(1.0, 0.4 + 0.15 * overlap)
                results.append((d, score))
        results.sort(key=lambda x: x[1], reverse=True)
        return results[:k]


class TaskHRetrievalTests(unittest.TestCase):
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

    def test_pending_document_not_in_fts_or_retrieval(self):
        content = (
            "# Hướng dẫn thực hành PLC S7-1500\n\n"
            "Bài tập lập trình PLC Siemens S7-1500 kết nối HMI giám sát dây chuyền đóng chai tự động."
        ).encode("utf-8")

        doc_id, ver_id, _ = self.store.ingest_document(
            url_or_identifier="https://example.com/plc-1500",
            content_bytes=content,
            mime_type="text/markdown",
        )

        retriever = HybridRetriever(self.db_path, vector_store=False)
        # Truy vấn khi đang PENDING_REVIEW
        res_pending = retriever.retrieve("Lập trình PLC Siemens S7-1500")
        self.assertFalse(
            any(item.source.entity_type == "web_document_chunk" for item in res_pending.items),
            "Tài liệu PENDING_REVIEW không được phép xuất hiện trong retrieval",
        )

        # Sau khi được duyệt -> phải tìm thấy
        self.store.approve(ver_id, reviewer="TruongBoMon", reason="Duyệt giáo trình PLC")
        res_approved = retriever.retrieve("Lập trình PLC Siemens S7-1500")
        self.assertTrue(res_approved.accepted)
        chunk_items = [i for i in res_approved.items if i.source.entity_type == "web_document_chunk"]
        self.assertGreater(len(chunk_items), 0)
        self.assertEqual(chunk_items[0].source.review_status, "APPROVED")
        self.assertEqual(chunk_items[0].source.document_id, str(doc_id))
        self.assertEqual(chunk_items[0].source.version_id, str(ver_id))

    def test_version_replacement_in_retrieval(self):
        url = "https://example.com/robot-arm"
        v1_text = "# Canh tay robot\n\nPhien ban 1: Canh tay robot 4 bac tu do dung dong co buoc."
        doc_id, v1_id, _ = self.store.ingest_document(url, v1_text.encode("utf-8"), "text/markdown")
        self.store.approve(v1_id, reviewer="Admin")

        retriever = HybridRetriever(self.db_path, vector_store=False)
        res1 = retriever.retrieve("canh tay robot 4 bac")
        self.assertTrue(res1.accepted)
        self.assertIn("dong co buoc", res1.items[0].content)

        # Tạo version 2 (PENDING_REVIEW)
        v2_text = "# Canh tay robot\n\nPhien ban 2: Canh tay robot 6 bac tu do dung servo cong nghiep."
        _, v2_id, _ = self.store.ingest_document(url, v2_text.encode("utf-8"), "text/markdown")

        # Khi v2 chưa duyệt, retrieval VẪN trả về v1
        res_v1_served = retriever.retrieve("canh tay robot")
        self.assertTrue(res_v1_served.accepted)
        self.assertIn("dong co buoc", res_v1_served.items[0].content)
        self.assertNotIn("servo cong nghiep", res_v1_served.items[0].content)

        # Duyệt version 2 -> retrieval chuyển sang phục vụ v2
        self.store.approve(v2_id, reviewer="Admin", reason="Nâng cấp phiên bản 6 bậc")
        res_v2_served = retriever.retrieve("canh tay robot 6 bac servo")
        self.assertTrue(res_v2_served.accepted)
        self.assertIn("servo cong nghiep", res_v2_served.items[0].content)

    def test_expired_and_conflicted_documents_removed_from_retrieval(self):
        url = "https://example.com/smart-factory"
        text = "# Nha may thong minh\n\nMo hinh MES va Digital Twin trong san xuat thong minh."
        doc_id, v_id, _ = self.store.ingest_document(url, text.encode("utf-8"), "text/markdown")
        self.store.approve(v_id, reviewer="Admin")

        retriever = HybridRetriever(self.db_path, vector_store=False)
        self.assertTrue(retriever.retrieve("nha may thong minh Digital Twin").accepted)

        # Đánh dấu hết hạn
        self.store.mark_expired(doc_id, reviewer="Admin", reason="Tài liệu cũ")
        res_expired = retriever.retrieve("nha may thong minh Digital Twin")
        self.assertFalse(any(i.source.entity_type == "web_document_chunk" for i in res_expired.items))

    def test_comparison_note_query_before_and_after_approval(self):
        seed_path = os.path.join(config.DATA_DIR, "seeds", "automation_vs_mechatronics.md")
        self.assertTrue(os.path.exists(seed_path), "File seed note so sánh phải tồn tại.")
        with open(seed_path, "rb") as f:
            seed_content = f.read()

        url_id = "seed://automation_vs_mechatronics"
        doc_id, ver_id, _ = self.store.ingest_document(
            url_or_identifier=url_id,
            content_bytes=seed_content,
            mime_type="text/markdown",
            source_type="managed_note",
            custom_title="So sánh Tự động hóa và Cơ điện tử: Hướng tiếp cận phù hợp theo mục tiêu",
        )

        query = "Tự động hóa hay Cơ điện tử tốt hơn?"
        retriever = HybridRetriever(self.db_path, vector_store=False)

        # 1. Trước khi duyệt: không tìm thấy
        res_before = retriever.retrieve(query)
        self.assertFalse(any(i.source.source_url == url_id for i in res_before.items))

        # 2. Sau khi người quản trị duyệt: tìm thấy note
        self.store.approve(ver_id, reviewer="TruongKhoa", reason="Duyệt bài tư vấn so sánh ngành")
        res_after = retriever.retrieve(query)
        self.assertTrue(res_after.accepted)

        matched_items = [i for i in res_after.items if i.source.source_url == url_id]
        self.assertGreater(len(matched_items), 0)

        # Kiểm tra metadata đầy đủ
        source = matched_items[0].source
        self.assertEqual(source.source_url, url_id)
        self.assertEqual(source.review_status, "APPROVED")
        self.assertEqual(source.document_id, str(doc_id))
        self.assertEqual(source.version_id, str(ver_id))
        self.assertTrue(bool(source.content_hash))

        # Kiểm tra nội dung ngữ cảnh có tính cân bằng
        context_str = res_after.as_context()
        self.assertIn("doc_id=", context_str)
        self.assertIn("hash=", context_str)

    def test_vector_search_integration_with_fake_adapter(self):
        fake_store = FakeVectorStore()
        url = "https://example.com/scada-system"
        text = "# Giam sat SCADA\n\nGiao dien nguoi may HMI va trung tam giam sat SCADA nha may."
        doc_id, v_id, _ = self.store.ingest_document(url, text.encode("utf-8"), "text/markdown")
        self.store.approve(v_id, reviewer="Admin")

        # Nạp fake vector store thông qua chính store.reindex, không seed thủ công
        self.store.reindex(fake_store)
        self.assertGreater(len(fake_store.docs), 0, "store.reindex phải nạp documents vào fake vector adapter")

        retriever = HybridRetriever(self.db_path, vector_store=fake_store)
        res = retriever.retrieve("giam sat SCADA HMI")
        self.assertTrue(res.accepted)
        self.assertTrue(any("chroma_vector" in item.channels for item in res.items))

    def test_reindex_adapter_across_document_lifecycle(self):
        fake_store = FakeVectorStore()
        url = "https://example.com/plc-lifecycle"
        v1_text = "# PLC S7-1200\n\nPhien ban 1 ve PLC Siemens."

        # 1. Khi đang PENDING_REVIEW: reindex không nạp chunk nào
        doc_id, v1_id, _ = self.store.ingest_document(url, v1_text.encode("utf-8"), "text/markdown")
        self.store.reindex(fake_store)
        self.assertEqual(len(fake_store.docs), 0, "Pending document không được xuất hiện trong vector reindex")

        # 2. Sau khi duyệt version 1: reindex nạp chunk của version 1
        self.store.approve(v1_id, reviewer="Admin_01")
        self.store.reindex(fake_store)
        self.assertEqual(len(fake_store.docs), 1)
        self.assertEqual(fake_store.docs[0].metadata["version_id"], str(v1_id))
        self.assertIn("Phien ban 1", fake_store.docs[0].page_content)

        # 3. Tạo version 2 (PENDING_REVIEW): reindex vẫn giữ version 1
        v2_text = "# PLC S7-1200\n\nPhien ban 2 nang cap module Profinet va IO-Link."
        _, v2_id, _ = self.store.ingest_document(url, v2_text.encode("utf-8"), "text/markdown")
        self.store.reindex(fake_store)
        self.assertEqual(len(fake_store.docs), 1)
        self.assertEqual(fake_store.docs[0].metadata["version_id"], str(v1_id))

        # 4. Duyệt version 2: reindex chuyển sang phục vụ version 2
        self.store.approve(v2_id, reviewer="Admin_01", reason="Nang cap ban 2")
        self.store.reindex(fake_store)
        self.assertEqual(len(fake_store.docs), 1)
        self.assertEqual(fake_store.docs[0].metadata["version_id"], str(v2_id))
        self.assertIn("Phien ban 2", fake_store.docs[0].page_content)

        # 5. Đánh dấu hết hạn: reindex xóa sạch chunk khỏi vector store
        self.store.mark_expired(doc_id, reviewer="Admin_01", reason="Tai lieu loi thoi")
        self.store.reindex(fake_store)
        self.assertEqual(len(fake_store.docs), 0, "Expired document phải bị loại hoàn toàn khỏi vector store")

    def test_reindex_propagates_adapter_and_vector_errors(self):
        class BrokenVectorAdapter:
            def set_documents(self, docs):
                raise RuntimeError("Vector database disk I/O failure")

        broken_adapter = BrokenVectorAdapter()
        with self.assertRaises(RuntimeError):
            self.store.reindex(broken_adapter)

    def test_vector_retrieval_fail_closed_on_sqlite_errors_and_missing_metadata(self):
        fake_store = FakeVectorStore()
        fake_doc = Document(
            page_content="Noi dung web chunk gia lap",
            metadata={
                "type": "web_document_chunk",
                "entity_type": "web_document_chunk",
                "entity_id": "1",
                "document_id": "100",
                "version_id": "200",
                "review_status": "APPROVED",
                "is_verified": True,
            },
        )
        fake_store.set_documents([fake_doc])

        # Case 1: db_path không tồn tại -> fail-closed (0 items)
        retriever_no_db = HybridRetriever(
            db_path=os.path.join(tempfile.gettempdir(), "non_existent_adam_db_12345.db"),
            vector_store=fake_store,
        )
        res1 = retriever_no_db.retrieve("Noi dung web chunk")
        chunk_items1 = [i for i in res1.items if i.source.entity_type == "web_document_chunk"]
        self.assertEqual(len(chunk_items1), 0, "Vector retrieval phải fail-closed khi db_path không tồn tại")

        # Case 2: metadata thiếu version_id -> fail-closed (0 items)
        bad_meta_doc = Document(
            page_content="Noi dung web chunk thieu version",
            metadata={
                "type": "web_document_chunk",
                "entity_type": "web_document_chunk",
                "entity_id": "2",
                "document_id": "100",
                "version_id": "",  # thiếu version_id
                "review_status": "APPROVED",
                "is_verified": True,
            },
        )
        fake_store.set_documents([bad_meta_doc])
        retriever_valid_db = HybridRetriever(db_path=self.db_path, vector_store=fake_store)
        res2 = retriever_valid_db.retrieve("Noi dung web chunk")
        chunk_items2 = [i for i in res2.items if i.source.entity_type == "web_document_chunk"]
        self.assertEqual(len(chunk_items2), 0, "Vector retrieval phải fail-closed khi thiếu version_id")

        # Case 3: version_id có trong metadata nhưng không khớp APPROVED trong SQLite -> fail-closed
        unapproved_meta_doc = Document(
            page_content="Noi dung web chunk chua duyet",
            metadata={
                "type": "web_document_chunk",
                "entity_type": "web_document_chunk",
                "entity_id": "3",
                "document_id": "999",
                "version_id": "999",
                "review_status": "APPROVED",  # vector noi approved nhung sqlite khong co
                "is_verified": True,
            },
        )
        fake_store.set_documents([unapproved_meta_doc])
        res3 = retriever_valid_db.retrieve("Noi dung web chunk")
        chunk_items3 = [i for i in res3.items if i.source.entity_type == "web_document_chunk"]
        self.assertEqual(len(chunk_items3), 0, "Vector retrieval phải fail-closed khi SQLite không tìm thấy version APPROVED")


if __name__ == "__main__":
    unittest.main()
