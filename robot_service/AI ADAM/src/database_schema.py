"""Migration tương thích ngược cho cơ sở tri thức SQLite của ADAM.

Module này chỉ bổ sung schema/index và không xóa dữ liệu hiện hữu.  Nó được
thiết kế để có thể gọi nhiều lần khi backend khởi động hoặc khi chạy test.
"""

from __future__ import annotations

import re
import sqlite3
import threading
import unicodedata
from datetime import datetime, timezone


SCHEMA_VERSION = 2
TASK_H_SCHEMA_VERSION = 3
_SCHEMA_LOCK = threading.Lock()


def normalize_search_text(value: str | None) -> str:
    """Chuẩn hóa Unicode để FTS và lexical reranker tìm tốt tiếng Việt."""
    text = unicodedata.normalize("NFD", value or "")
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = text.replace("đ", "d").replace("Đ", "D").lower()
    return re.sub(r"\s+", " ", text).strip()


def fold_fts_index_text(value: str | None) -> str:
    """Chuẩn hóa văn bản khi ghi vào chỉ mục FTS5:
    - Bảo toàn bản gốc có dấu + bản đã fold đ->d và không dấu.
    - Tách ranh giới chữ-số (CNC2 -> cnc 2) và ghép chữ-số (cnc 2 -> cnc2)
      để cả hai cách viết đều khớp FTS5.
    """
    raw = (value or "").strip()
    if not raw:
        return ""
    norm = normalize_search_text(raw)
    # Tách chữ-số trừ các mã phòng chuẩn X03.xx / X02.xx
    split_norm = re.sub(r"(?<![xX]\d)(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])", " ", norm)
    split_norm = re.sub(r"\s+", " ", split_norm).strip()
    # Ghép các cụm ngắn như 'cnc 1' -> 'cnc1', 'cnc 2' -> 'cnc2', 'in 3 d' -> 'in 3d'
    glued_tokens: list[str] = []
    for m in re.finditer(r"\b([a-z]{2,5})\s+(\d{1,2}[a-z]?)\b", split_norm):
        glued_tokens.append(f"{m.group(1)}{m.group(2)}")
    extra = " ".join(glued_tokens)
    return " ".join(part for part in (raw, norm, split_norm, extra) if part).strip()


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def _add_column(conn: sqlite3.Connection, table: str, definition: str) -> None:
    name = definition.split()[0]
    if name not in _columns(conn, table):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {definition}")


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _ensure_core_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS schema_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS phong_ban (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ma_phong TEXT UNIQUE NOT NULL,
            ten_tieng_viet TEXT NOT NULL,
            ten_tieng_anh TEXT,
            toa_nha TEXT,
            tang TEXT,
            chuc_nang TEXT,
            nguoi_phu_trach TEXT,
            aliases TEXT
        );

        CREATE TABLE IF NOT EXISTS nhan_su (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ho_ten TEXT NOT NULL,
            hoc_ham_hoc_vi TEXT,
            chuc_vu TEXT,
            bo_mon TEXT,
            chuyen_nganh TEXT,
            so_dien_thoai TEXT,
            email TEXT,
            phong_lam_viec TEXT,
            mo_ta TEXT
        );

        CREATE TABLE IF NOT EXISTS nganh_dao_tao (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ma_nganh TEXT UNIQUE NOT NULL,
            ten_tieng_viet TEXT NOT NULL,
            ten_tieng_anh TEXT,
            he_dao_tao TEXT,
            to_hop_xet_tuyen TEXT,
            thoi_gian_dao_tao TEXT,
            mo_ta TEXT,
            co_hoi_viec_lam TEXT
        );

        CREATE TABLE IF NOT EXISTS bo_mon (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ma_bo_mon TEXT UNIQUE NOT NULL,
            ten_bo_mon TEXT UNIQUE NOT NULL,
            mo_ta TEXT,
            source_url TEXT NOT NULL DEFAULT 'sqlite://khoa_co_khi/bo_mon',
            updated_at TEXT,
            review_status TEXT NOT NULL DEFAULT 'APPROVED'
                CHECK (review_status IN ('PENDING_REVIEW','APPROVED','REJECTED','EXPIRED','CONFLICTED')),
            is_verified INTEGER NOT NULL DEFAULT 1 CHECK (is_verified IN (0,1))
        );

        CREATE TABLE IF NOT EXISTS nhan_su_nganh (
            nhan_su_id INTEGER NOT NULL,
            nganh_id INTEGER NOT NULL,
            relation_type TEXT NOT NULL DEFAULT 'CHUYEN_MON',
            PRIMARY KEY (nhan_su_id, nganh_id, relation_type),
            FOREIGN KEY (nhan_su_id) REFERENCES nhan_su(id) ON DELETE CASCADE,
            FOREIGN KEY (nganh_id) REFERENCES nganh_dao_tao(id) ON DELETE CASCADE
        );
        """
    )


def _ensure_columns(conn: sqlite3.Connection) -> None:
    common = (
        "source_url TEXT",
        "updated_at TEXT",
        "review_status TEXT NOT NULL DEFAULT 'APPROVED'",
        "is_verified INTEGER NOT NULL DEFAULT 1",
    )
    for table in ("phong_ban", "nhan_su", "nganh_dao_tao"):
        for definition in common:
            _add_column(conn, table, definition)
    _add_column(conn, "nhan_su", "bo_mon_id INTEGER REFERENCES bo_mon(id)")
    _add_column(conn, "nhan_su", "phong_ban_id INTEGER REFERENCES phong_ban(id)")

    now = _utc_now()
    for table in ("phong_ban", "nhan_su", "nganh_dao_tao"):
        conn.execute(
            f"""UPDATE {table}
                SET source_url = COALESCE(NULLIF(source_url, ''), ?),
                    updated_at = COALESCE(NULLIF(updated_at, ''), ?),
                    review_status = COALESCE(NULLIF(review_status, ''), 'APPROVED'),
                    is_verified = COALESCE(is_verified, 1)""",
            (f"sqlite://khoa_co_khi/{table}", now),
        )


def _department_code(name: str) -> str:
    normalized = normalize_search_text(name)
    words = [w for w in re.findall(r"[a-z0-9]+", normalized) if w not in {"bo", "mon"}]
    return "BM_" + "_".join(words[:5]).upper()


def _link_entities(conn: sqlite3.Connection) -> None:
    now = _utc_now()
    department_names = [
        row[0].strip()
        for row in conn.execute(
            "SELECT DISTINCT bo_mon FROM nhan_su WHERE TRIM(COALESCE(bo_mon,'')) <> ''"
        )
    ]
    for name in department_names:
        conn.execute(
            """INSERT INTO bo_mon
               (ma_bo_mon, ten_bo_mon, updated_at, review_status, is_verified)
               VALUES (?, ?, ?, 'APPROVED', 1)
               ON CONFLICT(ten_bo_mon) DO NOTHING""",
            (_department_code(name), name, now),
        )
    conn.execute(
        """UPDATE nhan_su
           SET bo_mon_id = (SELECT id FROM bo_mon WHERE ten_bo_mon = nhan_su.bo_mon)
           WHERE TRIM(COALESCE(bo_mon,'')) <> ''"""
    )

    rooms = list(conn.execute("SELECT id, ma_phong FROM phong_ban"))
    for room_id, room_code in rooms:
        conn.execute(
            """UPDATE nhan_su SET phong_ban_id=?
               WHERE UPPER(COALESCE(phong_lam_viec,'')) LIKE ?""",
            (room_id, f"%{room_code.upper()}%"),
        )

    majors = list(conn.execute("SELECT id, ten_tieng_viet FROM nganh_dao_tao"))
    staff = list(conn.execute("SELECT id, chuyen_nganh, bo_mon FROM nhan_su"))
    for staff_id, specialty, department in staff:
        blob = normalize_search_text(f"{specialty or ''} {department or ''}")
        for major_id, major_name in majors:
            major_norm = normalize_search_text(major_name)
            match = False
            if "co dien tu" in major_norm:
                match = any(x in blob for x in ("co dien tu", "cdt", "robot", "tu dong hoa"))
            elif "che tao may" in major_norm:
                match = any(x in blob for x in ("che tao may", "ctm", "cnc", "gia cong"))
            elif "cong nghe ky thuat co khi" in major_norm:
                match = any(x in blob for x in ("ktck", "co khi", "ck", "thiet ke may"))
            elif "thac si" in major_norm:
                match = False
            if match:
                conn.execute(
                    "INSERT OR IGNORE INTO nhan_su_nganh(nhan_su_id, nganh_id) VALUES (?, ?)",
                    (staff_id, major_id),
                )


def _normalize_data(conn: sqlite3.Connection) -> None:
    """Làm sạch dữ liệu tối thiểu mà không xóa thực thể nghiệp vụ."""
    for table, fields in {
        "phong_ban": ("ma_phong", "ten_tieng_viet", "ten_tieng_anh", "toa_nha", "tang"),
        "nhan_su": ("ho_ten", "hoc_ham_hoc_vi", "chuc_vu", "bo_mon", "email", "phong_lam_viec"),
        "nganh_dao_tao": ("ma_nganh", "ten_tieng_viet", "ten_tieng_anh", "he_dao_tao"),
    }.items():
        for field in fields:
            conn.execute(
                f"UPDATE {table} SET {field}=TRIM({field}) WHERE {field} IS NOT NULL"
            )
    conn.execute("UPDATE phong_ban SET ma_phong=UPPER(ma_phong)")
    conn.execute("UPDATE nganh_dao_tao SET ma_nganh=TRIM(ma_nganh)")
    conn.execute("UPDATE nhan_su SET email=NULL WHERE TRIM(COALESCE(email,''))='' ")

    # Một số dữ liệu nguồn cũ dùng cột email để ghi chú (ví dụ "Giáo sư
    # thỉnh giảng"). Không coi các giá trị đó là địa chỉ liên hệ.
    for staff_id, email in conn.execute(
        "SELECT id, email FROM nhan_su WHERE TRIM(COALESCE(email,'')) <> ''"
    ):
        value = email.strip()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            conn.execute("UPDATE nhan_su SET email=NULL WHERE id=?", (staff_id,))

    # Nếu nguồn nhập thật sự lặp email, giữ email ở bản ghi đầu tiên và để các
    # bản ghi sau ở trạng thái chưa có email; tuyệt đối không xóa nhân sự.
    duplicate_emails = conn.execute(
        """SELECT LOWER(email) FROM nhan_su WHERE email IS NOT NULL
           GROUP BY LOWER(email) HAVING COUNT(*) > 1"""
    ).fetchall()
    for (email,) in duplicate_emails:
        ids = [row[0] for row in conn.execute(
            "SELECT id FROM nhan_su WHERE LOWER(email)=? ORDER BY id", (email,)
        )]
        if len(ids) > 1:
            conn.executemany("UPDATE nhan_su SET email=NULL WHERE id=?", [(i,) for i in ids[1:]])


def _ensure_task_h_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS knowledge_domains (
            code TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT,
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1))
        );

        CREATE TABLE IF NOT EXISTS knowledge_topics (
            code TEXT PRIMARY KEY,
            domain_code TEXT NOT NULL,
            name TEXT NOT NULL,
            aliases TEXT,
            description TEXT,
            priority INTEGER NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
            FOREIGN KEY (domain_code) REFERENCES knowledge_domains(code) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS approved_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            hostname TEXT UNIQUE NOT NULL,
            scheme TEXT NOT NULL DEFAULT 'https',
            path_prefix TEXT NOT NULL DEFAULT '/',
            trust_level TEXT NOT NULL DEFAULT 'TRUSTED',
            allow_subdomains INTEGER NOT NULL DEFAULT 0 CHECK (allow_subdomains IN (0,1)),
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
            recheck_interval_days INTEGER NOT NULL DEFAULT 30,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS blocked_topics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            pattern TEXT NOT NULL,
            reason TEXT,
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS web_documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT UNIQUE NOT NULL,
            source_type TEXT NOT NULL DEFAULT 'web',
            title TEXT,
            author TEXT,
            published_at TEXT,
            fetched_at TEXT,
            mime_type TEXT,
            byte_size INTEGER,
            metadata_json TEXT,
            latest_version_id INTEGER,
            current_approved_version_id INTEGER,
            review_status TEXT NOT NULL DEFAULT 'PENDING_REVIEW'
                CHECK (review_status IN ('PENDING_REVIEW','APPROVED','REJECTED','EXPIRED','CONFLICTED')),
            recheck_due_at TEXT,
            duplicate_of_id INTEGER,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (duplicate_of_id) REFERENCES web_documents(id) ON DELETE SET NULL,
            FOREIGN KEY (latest_version_id) REFERENCES source_versions(id) ON DELETE SET NULL,
            FOREIGN KEY (current_approved_version_id) REFERENCES source_versions(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS source_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id INTEGER NOT NULL,
            content_hash TEXT NOT NULL,
            extracted_text TEXT NOT NULL,
            metadata_json TEXT,
            review_status TEXT NOT NULL DEFAULT 'PENDING_REVIEW'
                CHECK (review_status IN ('PENDING_REVIEW','APPROVED','REJECTED','EXPIRED','CONFLICTED')),
            fetched_at TEXT NOT NULL,
            UNIQUE (document_id, content_hash),
            FOREIGN KEY (document_id) REFERENCES web_documents(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS knowledge_chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            version_id INTEGER NOT NULL,
            chunk_index INTEGER NOT NULL,
            content TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            domain_code TEXT,
            topic_code TEXT,
            review_status TEXT NOT NULL DEFAULT 'PENDING_REVIEW'
                CHECK (review_status IN ('PENDING_REVIEW','APPROVED','REJECTED','EXPIRED','CONFLICTED')),
            UNIQUE (version_id, chunk_index, content_hash),
            FOREIGN KEY (version_id) REFERENCES source_versions(id) ON DELETE CASCADE,
            FOREIGN KEY (domain_code) REFERENCES knowledge_domains(code) ON DELETE SET NULL,
            FOREIGN KEY (topic_code) REFERENCES knowledge_topics(code) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS document_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id INTEGER NOT NULL,
            version_id INTEGER,
            status_from TEXT,
            status_to TEXT NOT NULL,
            reviewer TEXT NOT NULL,
            reason TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (document_id) REFERENCES web_documents(id) ON DELETE CASCADE,
            FOREIGN KEY (version_id) REFERENCES source_versions(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS crawl_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT NOT NULL,
            status TEXT NOT NULL,
            error_message TEXT,
            started_at TEXT NOT NULL,
            finished_at TEXT
        );
        """
    )


def _seed_task_h_taxonomy(conn: sqlite3.Connection) -> None:
    from src.scope_taxonomy import (
        BLOCKED_TOPIC_TAXONOMY,
        KNOWLEDGE_DOMAINS,
        KNOWLEDGE_TOPICS,
        PROMPT_INJECTION_PATTERNS,
    )
    now = _utc_now()
    for domain in KNOWLEDGE_DOMAINS:
        conn.execute(
            """INSERT INTO knowledge_domains (code, name, description, is_active)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(code) DO UPDATE SET
                   name=excluded.name,
                   description=excluded.description,
                   is_active=excluded.is_active""",
            (domain["code"], domain["name"], domain["description"], domain.get("is_active", 1)),
        )
    for topic in KNOWLEDGE_TOPICS:
        conn.execute(
            """INSERT INTO knowledge_topics (code, domain_code, name, aliases, description, priority, is_active)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(code) DO UPDATE SET
                   domain_code=excluded.domain_code,
                   name=excluded.name,
                   aliases=excluded.aliases,
                   description=excluded.description,
                   priority=excluded.priority,
                   is_active=excluded.is_active""",
            (
                topic["code"],
                topic["domain_code"],
                topic["name"],
                topic.get("aliases", ""),
                topic.get("description", ""),
                topic.get("priority", 0),
                topic.get("is_active", 1),
            ),
        )
    for category, phrases in BLOCKED_TOPIC_TAXONOMY.items():
        conn.execute(
            """INSERT INTO blocked_topics (code, pattern, reason, is_active, created_at, updated_at)
               VALUES (?, ?, ?, 1, ?, ?)
               ON CONFLICT(code) DO NOTHING""",
            (
                category,
                ", ".join(phrases),
                f"Chủ đề bị từ chối: {category}.",
                now,
                now,
            ),
        )
    conn.execute(
        """INSERT INTO blocked_topics (code, pattern, reason, is_active, created_at, updated_at)
           VALUES (?, ?, ?, 1, ?, ?)
           ON CONFLICT(code) DO NOTHING""",
        (
            "prompt_injection",
            ", ".join(PROMPT_INJECTION_PATTERNS),
            "Phát hiện hành vi prompt injection hoặc cố ý trích xuất chỉ dẫn bảo mật.",
            now,
            now,
        ),
    )


def _create_indexes(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uq_nhan_su_email
            ON nhan_su(email) WHERE TRIM(COALESCE(email,'')) <> '';
        CREATE UNIQUE INDEX IF NOT EXISTS uq_nganh_ma
            ON nganh_dao_tao(ma_nganh);
        CREATE INDEX IF NOT EXISTS idx_nhan_su_bo_mon_id ON nhan_su(bo_mon_id);
        CREATE INDEX IF NOT EXISTS idx_nhan_su_phong_ban_id ON nhan_su(phong_ban_id);
        CREATE INDEX IF NOT EXISTS idx_nhan_su_ho_ten ON nhan_su(ho_ten);
        CREATE INDEX IF NOT EXISTS idx_phong_ban_ma ON phong_ban(ma_phong);

        CREATE INDEX IF NOT EXISTS idx_web_documents_url ON web_documents(url);
        CREATE INDEX IF NOT EXISTS idx_web_documents_status ON web_documents(review_status);
        CREATE INDEX IF NOT EXISTS idx_web_documents_recheck ON web_documents(recheck_due_at);
        CREATE INDEX IF NOT EXISTS idx_source_versions_doc_id ON source_versions(document_id);
        CREATE INDEX IF NOT EXISTS idx_source_versions_hash ON source_versions(content_hash);
        CREATE INDEX IF NOT EXISTS idx_knowledge_chunks_version ON knowledge_chunks(version_id);
        CREATE INDEX IF NOT EXISTS idx_knowledge_chunks_topic ON knowledge_chunks(topic_code);
        CREATE INDEX IF NOT EXISTS idx_knowledge_chunks_status ON knowledge_chunks(review_status);
        CREATE INDEX IF NOT EXISTS idx_document_reviews_doc_id ON document_reviews(document_id);
        CREATE INDEX IF NOT EXISTS idx_document_reviews_version_id ON document_reviews(version_id);
        CREATE INDEX IF NOT EXISTS idx_crawl_jobs_url ON crawl_jobs(url);
        """
    )


def refresh_fts(conn: sqlite3.Connection) -> None:
    """Tạo lại chỉ mục FTS5 nhỏ (khoảng một trăm thực thể) theo dữ liệu duyệt.

    Sử dụng `fold_fts_index_text` để chuyển 'đ/Đ -> d/D' và tách chữ-số
    (ví dụ 'CNC2 <-> cnc 2') ngay khi đánh chỉ mục, khắc phục việc tokenizer
    `unicode61 remove_diacritics 2` của SQLite giữ nguyên chữ 'đ'.
    """
    conn.create_function("fold_fts_text", 1, fold_fts_index_text)
    conn.execute(
        """CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
               entity_type UNINDEXED,
               entity_id UNINDEXED,
               title,
               content,
               aliases,
               source_url UNINDEXED,
               updated_at UNINDEXED,
               tokenize='unicode61 remove_diacritics 2'
           )"""
    )
    conn.execute("DELETE FROM knowledge_fts")
    conn.execute(
        """INSERT INTO knowledge_fts(entity_type, entity_id, title, content, aliases, source_url, updated_at)
           SELECT 'phong_ban', CAST(id AS TEXT), fold_fts_text(ten_tieng_viet),
                  fold_fts_text(
                      ma_phong || ' ' || COALESCE(ten_tieng_anh,'') || ' ' ||
                      COALESCE(toa_nha,'') || ' ' || COALESCE(tang,'') || ' ' ||
                      COALESCE(chuc_nang,'') || ' ' || COALESCE(nguoi_phu_trach,'')
                  ),
                  fold_fts_text(COALESCE(aliases,'')), source_url, updated_at
           FROM phong_ban WHERE review_status='APPROVED' AND is_verified=1"""
    )
    conn.execute(
        """INSERT INTO knowledge_fts(entity_type, entity_id, title, content, aliases, source_url, updated_at)
           SELECT 'nhan_su', CAST(id AS TEXT), fold_fts_text(ho_ten),
                  fold_fts_text(
                      COALESCE(hoc_ham_hoc_vi,'') || ' ' || COALESCE(chuc_vu,'') || ' ' ||
                      COALESCE(bo_mon,'') || ' ' || COALESCE(chuyen_nganh,'') || ' ' ||
                      COALESCE(email,'') || ' ' || COALESCE(phong_lam_viec,'') || ' ' || COALESCE(mo_ta,'')
                  ),
                  fold_fts_text(COALESCE(ho_ten,'') || ' ' || COALESCE(chuc_vu,'') || ' ' || COALESCE(bo_mon,'')),
                  source_url, updated_at
           FROM nhan_su WHERE review_status='APPROVED' AND is_verified=1"""
    )
    conn.execute(
        """INSERT INTO knowledge_fts(entity_type, entity_id, title, content, aliases, source_url, updated_at)
           SELECT 'nganh_dao_tao', CAST(id AS TEXT), fold_fts_text(ten_tieng_viet),
                  fold_fts_text(
                      ma_nganh || ' ' || COALESCE(ten_tieng_anh,'') || ' ' ||
                      COALESCE(he_dao_tao,'') || ' ' || COALESCE(to_hop_xet_tuyen,'') || ' ' ||
                      COALESCE(thoi_gian_dao_tao,'') || ' ' || COALESCE(mo_ta,'') || ' ' ||
                      COALESCE(co_hoi_viec_lam,'')
                  ),
                  fold_fts_text(COALESCE(ma_nganh,'') || ' ' || COALESCE(ten_tieng_viet,'')),
                  source_url, updated_at
           FROM nganh_dao_tao WHERE review_status='APPROVED' AND is_verified=1"""
    )
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if {"knowledge_chunks", "source_versions", "web_documents"}.issubset(tables):
        conn.execute(
            """INSERT INTO knowledge_fts(entity_type, entity_id, title, content, aliases, source_url, updated_at)
               SELECT 'web_document_chunk', CAST(kc.id AS TEXT),
                      fold_fts_text(COALESCE(doc.title, 'Tài liệu đã duyệt')),
                      fold_fts_text(kc.content),
                      fold_fts_text(COALESCE(top.name, '') || ' ' || COALESCE(top.aliases, '')),
                      doc.url, COALESCE(doc.updated_at, sv.fetched_at)
               FROM knowledge_chunks kc
               JOIN source_versions sv ON kc.version_id = sv.id
               JOIN web_documents doc ON sv.document_id = doc.id
               LEFT JOIN knowledge_topics top ON kc.topic_code = top.code
               WHERE doc.current_approved_version_id = sv.id
                 AND doc.review_status = 'APPROVED'
                 AND sv.review_status = 'APPROVED'
                 AND kc.review_status = 'APPROVED'"""
        )


def _is_schema_up_to_date(conn: sqlite3.Connection) -> bool:
    """Kiểm tra nhanh (chỉ đọc) xem DB đã ở đúng SCHEMA_VERSION & có bảng FTS chưa."""
    try:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
            )
        }
        required = {"schema_meta", "phong_ban", "nhan_su", "nganh_dao_tao", "bo_mon", "knowledge_fts"}
        if not required.issubset(tables):
            return False
        meta = dict(conn.execute("SELECT key, value FROM schema_meta").fetchall())
        return (
            meta.get("schema_version") == str(SCHEMA_VERSION)
            and meta.get("task_h_schema_version") == str(TASK_H_SCHEMA_VERSION)
        )
    except sqlite3.Error:
        return False


def ensure_schema(conn: sqlite3.Connection, refresh_search: bool = True) -> None:
    """Nâng cấp schema tại chỗ, idempotent và giữ nguyên mọi bản ghi hiện có."""
    with _SCHEMA_LOCK:
        conn.execute("PRAGMA foreign_keys=ON")
        if not refresh_search and _is_schema_up_to_date(conn):
            return
        with conn:
            _ensure_core_tables(conn)
            _ensure_columns(conn)
            _normalize_data(conn)
            _link_entities(conn)
            _ensure_task_h_tables(conn)
            _seed_task_h_taxonomy(conn)
            _create_indexes(conn)
            if refresh_search:
                refresh_fts(conn)
            conn.execute(
                """INSERT INTO schema_meta(key, value) VALUES ('schema_version', ?)
                   ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
                (str(SCHEMA_VERSION),),
            )
            conn.execute(
                """INSERT INTO schema_meta(key, value) VALUES ('task_h_schema_version', ?)
                   ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
                (str(TASK_H_SCHEMA_VERSION),),
            )
