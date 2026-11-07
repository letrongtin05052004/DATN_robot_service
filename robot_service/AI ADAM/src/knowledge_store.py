"""KnowledgeStore: Quản lý vòng đời tri thức, versioning, phân loại, tóm tắt và audit review."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from src import config
from src.database_schema import ensure_schema, normalize_search_text, refresh_fts
from src.document_extractors import extract_document


VALID_REVIEW_STATUSES = frozenset({"PENDING_REVIEW", "APPROVED", "REJECTED", "EXPIRED", "CONFLICTED"})


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class KnowledgeStore:
    """Repository quản lý kho kiến thức có kiểm duyệt cho ADAM."""

    def __init__(self, db_path: str | None = None):
        target_path = db_path or os.getenv("SQLITE_DB_PATH") or config.SQLITE_DB_PATH
        self.db_path = os.path.abspath(target_path)
        conn = self._get_connection()
        try:
            has_fts = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='knowledge_fts'"
            ).fetchone()
            if not has_fts:
                ensure_schema(conn, refresh_search=True)
        finally:
            conn.close()

    def _get_connection(self) -> sqlite3.Connection:
        db_dir = os.path.dirname(os.path.abspath(self.db_path))
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    # ---------------------------------------------------------
    # Quản lý nguồn cho phép (approved_sources)
    # ---------------------------------------------------------
    def add_approved_source(
        self,
        hostname: str,
        scheme: str = "https",
        path_prefix: str = "/",
        trust_level: str = "TRUSTED",
        allow_subdomains: int = 0,
        recheck_interval_days: int = 30,
    ) -> int:
        norm_host = hostname.strip().lower()
        now = _utc_now()
        conn = self._get_connection()
        try:
            with conn:
                cursor = conn.execute(
                    """INSERT INTO approved_sources
                       (hostname, scheme, path_prefix, trust_level, allow_subdomains, is_active, recheck_interval_days, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?)
                       ON CONFLICT(hostname) DO UPDATE SET
                           scheme=excluded.scheme,
                           path_prefix=excluded.path_prefix,
                           trust_level=excluded.trust_level,
                           allow_subdomains=excluded.allow_subdomains,
                           is_active=1,
                           recheck_interval_days=excluded.recheck_interval_days,
                           updated_at=excluded.updated_at""",
                    (norm_host, scheme.lower(), path_prefix, trust_level, int(bool(allow_subdomains)), recheck_interval_days, now, now),
                )
                return cursor.lastrowid or 0
        finally:
            conn.close()

    def list_approved_sources(self) -> list[dict[str, Any]]:
        conn = self._get_connection()
        try:
            rows = conn.execute("SELECT * FROM approved_sources ORDER BY hostname").fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    # ---------------------------------------------------------
    # Phân loại và Tóm tắt
    # ---------------------------------------------------------
    def classify_content(self, text: str, title: str = "") -> tuple[str, str, list[str], float]:
        """Phân loại deterministic dựa vào taxonomy và tần suất từ khóa/alias."""
        from src.scope_taxonomy import DOMAIN_TAXONOMY, KNOWLEDGE_TOPICS

        blob = normalize_search_text(f"{title} {text}")
        topic_scores: dict[str, int] = {}
        topic_domains: dict[str, str] = {}

        # 1. Quét theo topics định nghĩa trong taxonomy
        for topic in KNOWLEDGE_TOPICS:
            code = str(topic["code"])
            domain = str(topic["domain_code"])
            topic_domains[code] = domain
            aliases_str = str(topic.get("aliases") or "")
            priority = int(topic.get("priority") or 1)

            score = 0
            # Kiểm tra tên topic
            topic_name_norm = normalize_search_text(str(topic["name"]))
            if topic_name_norm in blob:
                score += 3 * priority

            # Kiểm tra các alias
            for alias in aliases_str.split(","):
                norm_alias = normalize_search_text(alias)
                if norm_alias and norm_alias in blob:
                    score += 2 * priority

            if score > 0:
                topic_scores[code] = score

        if topic_scores:
            sorted_topics = sorted(topic_scores.items(), key=lambda x: x[1], reverse=True)
            best_topic, best_score = sorted_topics[0]
            matched_topics = [t[0] for t in sorted_topics]
            domain = topic_domains[best_topic]
            confidence = min(1.0, 0.4 + 0.1 * best_score)
            return domain, best_topic, matched_topics, confidence

        # 2. Fallback sang DOMAIN_TAXONOMY
        domain_scores: dict[str, int] = {d: 0 for d in DOMAIN_TAXONOMY}
        for d, terms in DOMAIN_TAXONOMY.items():
            for t in terms:
                if t in blob:
                    domain_scores[d] += 1

        best_domain = max(domain_scores, key=lambda k: domain_scores[k])
        if domain_scores[best_domain] > 0:
            fallback_topics = {
                "co_dien_tu": "tu_dong_hoa",
                "co_khi": "thiet_ke_may",
                "che_tao_may": "gia_cong_cnc",
            }
            return best_domain, fallback_topics.get(best_domain, "tu_dong_hoa"), [best_domain], 0.5

        return "co_dien_tu", "tu_dong_hoa", [], 0.1

    def extract_summary(self, text: str, max_sentences: int = 3, max_chars: int = 350) -> str:
        """Trích xuất 2-3 câu ngắn tiêu biểu làm tóm tắt, không suy diễn факт mới."""
        sentences = re.split(r"(?<=[.!?\n])\s+", text)
        cleaned_sentences: list[str] = []
        for s in sentences:
            cleaned = s.strip()
            if len(cleaned) >= 20 and not cleaned.startswith("#"):
                cleaned_sentences.append(cleaned)
            if len(cleaned_sentences) >= max_sentences:
                break

        summary = " ".join(cleaned_sentences)
        if len(summary) > max_chars:
            summary = summary[:max_chars].rsplit(" ", 1)[0] + "..."
        return summary or (text[:max_chars] if text else "Không có nội dung tóm tắt.")

    # ---------------------------------------------------------
    # Chia nhỏ văn bản (Chunking)
    # ---------------------------------------------------------
    def chunk_text(
        self,
        text: str,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
    ) -> list[str]:
        """Tách văn bản thành các đoạn có overlap có giới hạn."""
        size = chunk_size or config.KNOWLEDGE_CHUNK_SIZE
        overlap = chunk_overlap or config.KNOWLEDGE_CHUNK_OVERLAP

        text = text.strip()
        if not text:
            return []
        if len(text) <= size:
            return [text]

        paragraphs = text.split("\n\n")
        chunks: list[str] = []
        current_chunk = ""

        for p in paragraphs:
            p = p.strip()
            if not p:
                continue

            if len(p) > size:
                # Nếu đoạn văn quá dài, chia nhỏ theo câu
                sentences = re.split(r"(?<=[.!?])\s+", p)
                for s in sentences:
                    s = s.strip()
                    if not s:
                        continue
                    if len(current_chunk) + len(s) + 1 <= size:
                        current_chunk = f"{current_chunk} {s}".strip()
                    else:
                        if current_chunk:
                            chunks.append(current_chunk)
                        current_chunk = s
            else:
                if len(current_chunk) + len(p) + 2 <= size:
                    current_chunk = f"{current_chunk}\n\n{p}".strip()
                else:
                    if current_chunk:
                        chunks.append(current_chunk)
                    # Giữ overlap từ cuối chunk trước nếu có thể
                    if overlap > 0 and len(current_chunk) > overlap:
                        overlap_tail = current_chunk[-overlap:].strip()
                        current_chunk = f"{overlap_tail}\n\n{p}".strip()
                    else:
                        current_chunk = p

        if current_chunk:
            chunks.append(current_chunk)

        return chunks

    # ---------------------------------------------------------
    # Tiếp nhận tài liệu (Ingest)
    # ---------------------------------------------------------
    def ingest_document(
        self,
        url_or_identifier: str,
        content_bytes: bytes,
        mime_type: str,
        source_type: str = "web",
        custom_title: str = "",
        custom_author: str = "",
        published_at: str = "",
        recheck_interval_days: int = 30,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
    ) -> tuple[int, int, str]:
        """
        Nạp tài liệu mới hoặc tạo phiên bản mới của URL đã có.
        Tất cả phiên bản mới luôn ở trạng thái PENDING_REVIEW.
        Trả về (document_id, version_id, action: 'created' | 'new_version' | 'unchanged').
        """
        extracted = extract_document(content_bytes, mime_type, filename=url_or_identifier, url=url_or_identifier)
        title = custom_title or extracted.title or url_or_identifier
        author = custom_author or extracted.author or ""
        pub_at = published_at or extracted.published_at or ""
        text = extracted.text
        if not text.strip():
            raise ValueError("Không thể trích xuất nội dung văn bản từ tài liệu này.")

        content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        now = _utc_now()
        due_at = (datetime.now(timezone.utc) + timedelta(days=recheck_interval_days)).replace(microsecond=0).isoformat()

        # Phân loại và tóm tắt
        domain_code, topic_code, matched_topics, confidence = self.classify_content(text, title=title)
        summary = self.extract_summary(text)
        metadata = {
            "summary": summary,
            "classified_domain": domain_code,
            "classified_topic": topic_code,
            "matched_topics": matched_topics,
            "confidence": confidence,
            "original_mime": mime_type,
            "byte_size": len(content_bytes),
            "extractor_meta": extracted.metadata,
        }
        metadata_json = json.dumps(metadata, ensure_ascii=False)

        conn = self._get_connection()
        try:
            with conn:
                existing_doc = conn.execute(
                    "SELECT id, latest_version_id, current_approved_version_id, review_status FROM web_documents WHERE url=?",
                    (url_or_identifier,),
                ).fetchone()

                if existing_doc:
                    doc_id = existing_doc["id"]
                    latest_ver_id = existing_doc["latest_version_id"]

                    # Kiểm tra xem phiên bản mới nhất có cùng content_hash không
                    if latest_ver_id:
                        latest_ver = conn.execute(
                            "SELECT content_hash FROM source_versions WHERE id=?", (latest_ver_id,)
                        ).fetchone()
                        if latest_ver and latest_ver["content_hash"] == content_hash:
                            # Nội dung không đổi, chỉ cập nhật ngày kiểm tra
                            conn.execute(
                                "UPDATE web_documents SET recheck_due_at=?, updated_at=? WHERE id=?",
                                (due_at, now, doc_id),
                            )
                            return doc_id, latest_ver_id, "unchanged"

                    # Tạo source_version mới cho tài liệu đã có
                    cur = conn.execute(
                        """INSERT INTO source_versions
                           (document_id, content_hash, extracted_text, metadata_json, review_status, fetched_at)
                           VALUES (?, ?, ?, ?, 'PENDING_REVIEW', ?)""",
                        (doc_id, content_hash, text, metadata_json, now),
                    )
                    version_id = cur.lastrowid

                    # Cắt chunk cho version mới
                    chunks = self.chunk_text(text, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
                    for idx, chunk_str in enumerate(chunks):
                        c_hash = hashlib.sha256(chunk_str.encode("utf-8")).hexdigest()
                        conn.execute(
                            """INSERT INTO knowledge_chunks
                               (version_id, chunk_index, content, content_hash, domain_code, topic_code, review_status)
                               VALUES (?, ?, ?, ?, ?, ?, 'PENDING_REVIEW')""",
                            (version_id, idx, chunk_str, c_hash, domain_code, topic_code),
                        )

                    # Cập nhật latest_version_id của tài liệu, GIỮ NGUYÊN current_approved_version_id
                    conn.execute(
                        "UPDATE web_documents SET latest_version_id=?, updated_at=?, recheck_due_at=? WHERE id=?",
                        (version_id, now, due_at, doc_id),
                    )
                    return doc_id, version_id, "new_version"

                else:
                    # Kiểm tra phát hiện nội dung trùng lặp trên toàn kho
                    dup_ref = conn.execute(
                        "SELECT document_id FROM source_versions WHERE content_hash=? LIMIT 1",
                        (content_hash,),
                    ).fetchone()
                    duplicate_of_id = dup_ref["document_id"] if dup_ref else None

                    # Tạo web_document mới
                    cur = conn.execute(
                        """INSERT INTO web_documents
                           (url, source_type, title, author, published_at, fetched_at, mime_type, byte_size,
                            metadata_json, review_status, recheck_due_at, duplicate_of_id, created_at, updated_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING_REVIEW', ?, ?, ?, ?)""",
                        (
                            url_or_identifier,
                            source_type,
                            title,
                            author,
                            pub_at,
                            now,
                            mime_type,
                            len(content_bytes),
                            metadata_json,
                            due_at,
                            duplicate_of_id,
                            now,
                            now,
                        ),
                    )
                    doc_id = cur.lastrowid

                    # Tạo source_version đầu tiên
                    cur_ver = conn.execute(
                        """INSERT INTO source_versions
                           (document_id, content_hash, extracted_text, metadata_json, review_status, fetched_at)
                           VALUES (?, ?, ?, ?, 'PENDING_REVIEW', ?)""",
                        (doc_id, content_hash, text, metadata_json, now),
                    )
                    version_id = cur_ver.lastrowid

                    # Cắt chunk
                    chunks = self.chunk_text(text, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
                    for idx, chunk_str in enumerate(chunks):
                        c_hash = hashlib.sha256(chunk_str.encode("utf-8")).hexdigest()
                        conn.execute(
                            """INSERT INTO knowledge_chunks
                               (version_id, chunk_index, content, content_hash, domain_code, topic_code, review_status)
                               VALUES (?, ?, ?, ?, ?, ?, 'PENDING_REVIEW')""",
                            (version_id, idx, chunk_str, c_hash, domain_code, topic_code),
                        )

                    # Gán latest_version_id
                    conn.execute(
                        "UPDATE web_documents SET latest_version_id=? WHERE id=?",
                        (version_id, doc_id),
                    )
                    return doc_id, version_id, "created"
        finally:
            conn.close()

    # ---------------------------------------------------------
    # Quy trình Kiểm duyệt (Review State Machine)
    # ---------------------------------------------------------
    def approve(self, version_id: int, reviewer: str, reason: str = "") -> None:
        """Phê duyệt phiên bản tài liệu. Yêu cầu định danh reviewer."""
        if not reviewer or not reviewer.strip():
            raise ValueError("Phê duyệt bắt buộc phải có thông tin reviewer.")

        conn = self._get_connection()
        try:
            with conn:
                ver = conn.execute(
                    "SELECT id, document_id, review_status FROM source_versions WHERE id=?",
                    (version_id,),
                ).fetchone()
                if not ver:
                    raise KeyError(f"Không tìm thấy source_version với id={version_id}")

                doc_id = ver["document_id"]
                old_status = ver["review_status"]
                if old_status != "PENDING_REVIEW":
                    raise ValueError(
                        f"Không thể phê duyệt phiên bản ở trạng thái '{old_status}'. Chỉ cho phép phê duyệt từ 'PENDING_REVIEW'."
                    )
                now = _utc_now()

                # Cập nhật version và chunks
                conn.execute(
                    "UPDATE source_versions SET review_status='APPROVED' WHERE id=?",
                    (version_id,),
                )
                conn.execute(
                    "UPDATE knowledge_chunks SET review_status='APPROVED' WHERE version_id=?",
                    (version_id,),
                )

                # Cập nhật web_documents: current_approved_version_id thành version này
                conn.execute(
                    """UPDATE web_documents
                       SET current_approved_version_id=?, review_status='APPROVED', updated_at=?
                       WHERE id=?""",
                    (version_id, now, doc_id),
                )

                # Ghi lịch sử kiểm duyệt append-only
                conn.execute(
                    """INSERT INTO document_reviews
                       (document_id, version_id, status_from, status_to, reviewer, reason, created_at)
                       VALUES (?, ?, ?, 'APPROVED', ?, ?, ?)""",
                    (doc_id, version_id, old_status, reviewer.strip(), reason.strip() or "Phê duyệt đưa vào kho", now),
                )

                # Làm mới FTS5
                refresh_fts(conn)
        finally:
            conn.close()

    def reject(self, version_id: int, reviewer: str, reason: str) -> None:
        """Từ chối phiên bản tài liệu. Bắt buộc có reviewer và lý do."""
        if not reviewer or not reviewer.strip():
            raise ValueError("Từ chối bắt buộc phải có thông tin reviewer.")
        if not reason or not reason.strip():
            raise ValueError("Từ chối bắt buộc phải ghi rõ lý do.")

        conn = self._get_connection()
        try:
            with conn:
                ver = conn.execute(
                    "SELECT id, document_id, review_status FROM source_versions WHERE id=?",
                    (version_id,),
                ).fetchone()
                if not ver:
                    raise KeyError(f"Không tìm thấy source_version với id={version_id}")

                doc_id = ver["document_id"]
                old_status = ver["review_status"]
                if old_status != "PENDING_REVIEW":
                    raise ValueError(
                        f"Không thể từ chối phiên bản ở trạng thái '{old_status}'. Chỉ cho phép từ chối từ 'PENDING_REVIEW'."
                    )
                now = _utc_now()

                conn.execute(
                    "UPDATE source_versions SET review_status='REJECTED' WHERE id=?",
                    (version_id,),
                )
                conn.execute(
                    "UPDATE knowledge_chunks SET review_status='REJECTED' WHERE version_id=?",
                    (version_id,),
                )

                # Nếu document đang dùng version này, hạ trạng thái
                doc = conn.execute("SELECT current_approved_version_id FROM web_documents WHERE id=?", (doc_id,)).fetchone()
                if doc and doc["current_approved_version_id"] == version_id:
                    conn.execute(
                        "UPDATE web_documents SET review_status='REJECTED', updated_at=? WHERE id=?",
                        (now, doc_id),
                    )

                conn.execute(
                    """INSERT INTO document_reviews
                       (document_id, version_id, status_from, status_to, reviewer, reason, created_at)
                       VALUES (?, ?, ?, 'REJECTED', ?, ?, ?)""",
                    (doc_id, version_id, old_status, reviewer.strip(), reason.strip(), now),
                )

                refresh_fts(conn)
        finally:
            conn.close()

    def mark_expired(self, document_id: int, reviewer: str, reason: str) -> None:
        """Đánh dấu tài liệu đã hết hạn. Loại khỏi retrieval/index ngay lập tức."""
        if not reviewer or not reviewer.strip():
            raise ValueError("Đánh dấu hết hạn bắt buộc có reviewer.")
        if not reason or not reason.strip():
            raise ValueError("Đánh dấu hết hạn bắt buộc ghi rõ lý do.")

        conn = self._get_connection()
        try:
            with conn:
                doc = conn.execute(
                    "SELECT id, review_status, current_approved_version_id FROM web_documents WHERE id=?",
                    (document_id,),
                ).fetchone()
                if not doc:
                    raise KeyError(f"Không tìm thấy web_document với id={document_id}")

                old_status = doc["review_status"]
                if old_status not in ("APPROVED", "CONFLICTED"):
                    raise ValueError(
                        f"Không thể đánh dấu hết hạn tài liệu ở trạng thái '{old_status}'. Chỉ cho phép từ 'APPROVED' hoặc 'CONFLICTED'."
                    )
                ver_id = doc["current_approved_version_id"]
                now = _utc_now()

                conn.execute(
                    "UPDATE web_documents SET review_status='EXPIRED', updated_at=? WHERE id=?",
                    (now, document_id),
                )
                if ver_id:
                    conn.execute("UPDATE source_versions SET review_status='EXPIRED' WHERE id=?", (ver_id,))
                    conn.execute("UPDATE knowledge_chunks SET review_status='EXPIRED' WHERE version_id=?", (ver_id,))

                conn.execute(
                    """INSERT INTO document_reviews
                       (document_id, version_id, status_from, status_to, reviewer, reason, created_at)
                       VALUES (?, ?, ?, 'EXPIRED', ?, ?, ?)""",
                    (document_id, ver_id, old_status, reviewer.strip(), reason.strip(), now),
                )

                refresh_fts(conn)
        finally:
            conn.close()

    def mark_conflicted(self, document_id: int, reviewer: str, reason: str) -> None:
        """Đánh dấu tài liệu có mâu thuẫn cần xác minh lại. Tạm khóa khỏi retrieval."""
        if not reviewer or not reviewer.strip():
            raise ValueError("Đánh dấu mâu thuẫn bắt buộc có reviewer.")
        if not reason or not reason.strip():
            raise ValueError("Đánh dấu mâu thuẫn bắt buộc ghi rõ lý do.")

        conn = self._get_connection()
        try:
            with conn:
                doc = conn.execute(
                    "SELECT id, review_status, current_approved_version_id FROM web_documents WHERE id=?",
                    (document_id,),
                ).fetchone()
                if not doc:
                    raise KeyError(f"Không tìm thấy web_document với id={document_id}")

                old_status = doc["review_status"]
                if old_status != "APPROVED":
                    raise ValueError(
                        f"Không thể đánh dấu mâu thuẫn tài liệu ở trạng thái '{old_status}'. Chỉ cho phép từ 'APPROVED'."
                    )
                ver_id = doc["current_approved_version_id"]
                now = _utc_now()

                conn.execute(
                    "UPDATE web_documents SET review_status='CONFLICTED', updated_at=? WHERE id=?",
                    (now, document_id),
                )
                if ver_id:
                    conn.execute("UPDATE source_versions SET review_status='CONFLICTED' WHERE id=?", (ver_id,))
                    conn.execute("UPDATE knowledge_chunks SET review_status='CONFLICTED' WHERE version_id=?", (ver_id,))

                conn.execute(
                    """INSERT INTO document_reviews
                       (document_id, version_id, status_from, status_to, reviewer, reason, created_at)
                       VALUES (?, ?, ?, 'CONFLICTED', ?, ?, ?)""",
                    (document_id, ver_id, old_status, reviewer.strip(), reason.strip(), now),
                )

                refresh_fts(conn)
        finally:
            conn.close()

    # ---------------------------------------------------------
    # Truy vấn và Kiểm tra định kỳ (Check Due)
    # ---------------------------------------------------------
    def list_pending(self) -> list[dict[str, Any]]:
        """Liệt kê các phiên bản đang chờ duyệt cùng metadata preview."""
        conn = self._get_connection()
        try:
            rows = conn.execute(
                """SELECT sv.id AS version_id, sv.document_id, sv.fetched_at, sv.review_status,
                          sv.metadata_json, doc.url, doc.title, doc.source_type, doc.duplicate_of_id
                   FROM source_versions sv
                   JOIN web_documents doc ON sv.document_id = doc.id
                   WHERE sv.review_status = 'PENDING_REVIEW'
                   ORDER BY sv.fetched_at DESC"""
            ).fetchall()

            results = []
            for r in rows:
                item = dict(r)
                meta = json.loads(item["metadata_json"] or "{}")
                item["summary"] = meta.get("summary", "")
                item["classified_domain"] = meta.get("classified_domain", "")
                item["classified_topic"] = meta.get("classified_topic", "")
                item["confidence"] = meta.get("confidence", 0.0)
                results.append(item)
            return results
        finally:
            conn.close()

    def get_document_details(self, document_id: int) -> dict[str, Any] | None:
        conn = self._get_connection()
        try:
            doc = conn.execute("SELECT * FROM web_documents WHERE id=?", (document_id,)).fetchone()
            if not doc:
                return None
            res = dict(doc)
            res["versions"] = [dict(v) for v in conn.execute(
                "SELECT id, content_hash, review_status, fetched_at FROM source_versions WHERE document_id=? ORDER BY id DESC",
                (document_id,),
            ).fetchall()]
            res["reviews"] = [dict(r) for r in conn.execute(
                "SELECT * FROM document_reviews WHERE document_id=? ORDER BY id DESC",
                (document_id,),
            ).fetchall()]
            return res
        finally:
            conn.close()

    def check_due_documents(self) -> list[dict[str, Any]]:
        """Tìm các tài liệu đã tới hạn kiểm tra lại."""
        now = _utc_now()
        conn = self._get_connection()
        try:
            rows = conn.execute(
                """SELECT id, url, title, review_status, recheck_due_at, current_approved_version_id
                   FROM web_documents
                   WHERE recheck_due_at IS NOT NULL AND recheck_due_at <= ?
                   ORDER BY recheck_due_at ASC""",
                (now,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def reindex(self, vector_store=None) -> None:
        """Tái đồng bộ FTS5 và Chroma chỉ chứa tài liệu APPROVED."""
        conn = self._get_connection()
        try:
            refresh_fts(conn)
        finally:
            conn.close()

        if vector_store is not None:
            # Cho phép test truyền Fake Vector adapter
            conn = self._get_connection()
            try:
                from src.db_manager import build_approved_vector_documents
                documents = build_approved_vector_documents(conn)
            finally:
                conn.close()

            if hasattr(vector_store, "set_documents"):
                vector_store.set_documents(documents)
            elif hasattr(vector_store, "add_documents"):
                vector_store.add_documents(documents)
            elif callable(vector_store):
                vector_store(documents)
            else:
                raise TypeError("vector_store cung cấp không hỗ trợ adapter interface (set_documents / add_documents / callable).")
        else:
            from src.db_manager import get_vector_store
            # Lỗi rebuild vector store phải propagate để CLI và caller xử lý chính xác
            get_vector_store(force_rebuild=True, db_path=self.db_path)
