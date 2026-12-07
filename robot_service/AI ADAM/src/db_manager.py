import os
import hashlib
import shutil
import threading
import pandas as pd
from langchain_chroma import Chroma
from langchain_ollama import OllamaEmbeddings
from langchain_core.documents import Document
from src import config
from src.database_schema import ensure_schema

_VECTOR_DB_LOCK = threading.RLock()


def _release_chroma_clients():
    """Đóng và xóa cache SharedSystemClient của ChromaDB trước khi xóa/tạo lại thư mục DB."""
    try:
        from chromadb.api.shared_system_client import SharedSystemClient
        systems = list(SharedSystemClient._identifier_to_system.values())
        for system in systems:
            try:
                system.stop()
            except Exception:
                pass
        SharedSystemClient.clear_system_cache()
    except Exception:
        pass

def calculate_md5(file_path):
    """Tính toán mã MD5 của một file."""
    if not os.path.exists(file_path):
        return None
    hash_md5 = hashlib.md5()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            hash_md5.update(chunk)
    return hash_md5.hexdigest()

def calculate_data_hash(file_path):
    """Tính toán hash ổn định theo dữ liệu tri thức thực tế (tránh rebuild do thay đổi WAL/header SQLite)."""
    if not file_path or not os.path.exists(file_path):
        return None
    try:
        conn = sqlite3.connect(file_path)
        cursor = conn.cursor()
        tables = [r[0] for r in cursor.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        parts = []
        for t in ["phong_ban", "nganh_dao_tao", "nhan_su", "tai_lieu_tuyen_sinh", "knowledge_chunks"]:
            if t in tables:
                cnt = cursor.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                parts.append(f"{t}:{cnt}")
        conn.close()
        return hashlib.md5(";".join(parts).encode("utf-8")).hexdigest()
    except Exception:
        return calculate_md5(file_path)

def current_row_hash(content):
    """Hash ổn định cho từng chunk/thực thể để truy vết và chống index trùng."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()

def get_saved_hash():
    """Đọc MD5 hash đã được lưu trước đó."""
    if os.path.exists(config.HASH_PATH):
        try:
            with open(config.HASH_PATH, "r", encoding="utf-8") as f:
                return f.read().strip()
        except Exception:
            return None
    return None

def save_hash(current_hash):
    """Lưu MD5 hash hiện tại."""
    os.makedirs(os.path.dirname(config.HASH_PATH), exist_ok=True)
    with open(config.HASH_PATH, "w", encoding="utf-8") as f:
        f.write(current_hash)

import sqlite3

def build_approved_vector_documents(conn: sqlite3.Connection) -> list[Document]:
    """Xây dựng danh sách Document (Chroma input) chỉ chứa dữ liệu APPROVED từ SQLite."""
    cursor = conn.cursor()
    documents = []

    tables = {r[0] for r in cursor.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}

    # 1. Nạp dữ liệu phòng ban
    if "phong_ban" in tables:
        cursor.execute("SELECT * FROM phong_ban WHERE review_status='APPROVED' AND is_verified=1")
        for row in cursor.fetchall():
            page_content = (
                f"Phòng ban / Cơ sở vật chất: {row['ten_tieng_viet']} ({row['ma_phong']})\n"
                f"Tên tiếng Anh: {row['ten_tieng_anh']}\n"
                f"Vị trí: {row['toa_nha']}, {row['tang']}\n"
                f"Chức năng: {row['chuc_nang']}\n"
                f"Phụ trách: {row['nguoi_phu_trach']}\n"
                f"Từ khóa: {row['aliases']}"
            )
            doc = Document(
                page_content=page_content,
                metadata={
                    "type": "phong_ban", "entity_type": "phong_ban",
                    "entity_id": str(row["id"]), "ma_phong": row["ma_phong"],
                    "topic": row["ten_tieng_viet"], "major": "",
                    "source_type": "sqlite", "source_url": row["source_url"],
                    "updated_at": row["updated_at"], "published_at": "", "fetched_at": "",
                    "content_hash": current_row_hash(page_content), "review_status": row["review_status"],
                    "is_verified": bool(row["is_verified"]),
                },
                id=f"phong_ban:{row['id']}"
            )
            documents.append(doc)

    # 2. Nạp dữ liệu ngành đào tạo
    if "nganh_dao_tao" in tables:
        cursor.execute("SELECT * FROM nganh_dao_tao WHERE review_status='APPROVED' AND is_verified=1")
        for row in cursor.fetchall():
            page_content = (
                f"Ngành đào tạo: {row['ten_tieng_viet']} ({row['ten_tieng_anh']})\n"
                f"Mã ngành: {row['ma_nganh']} - Hệ: {row['he_dao_tao']}\n"
                f"Thời gian: {row['thoi_gian_dao_tao']}\n"
                f"Tổ hợp xét tuyển: {row['to_hop_xet_tuyen']}\n"
                f"Mô tả: {row['mo_ta']}\n"
                f"Cơ hội việc làm: {row['co_hoi_viec_lam']}"
            )
            doc = Document(
                page_content=page_content,
                metadata={
                    "type": "nganh_dao_tao", "entity_type": "nganh_dao_tao",
                    "entity_id": str(row["id"]), "ma_nganh": row["ma_nganh"],
                    "topic": row["ten_tieng_viet"], "major": row["ten_tieng_viet"],
                    "source_type": "sqlite", "source_url": row["source_url"],
                    "updated_at": row["updated_at"], "published_at": "", "fetched_at": "",
                    "content_hash": current_row_hash(page_content), "review_status": row["review_status"],
                    "is_verified": bool(row["is_verified"]),
                },
                id=f"nganh_dao_tao:{row['id']}"
            )
            documents.append(doc)

    # 3. Nạp dữ liệu nhân sự, ban chủ nhiệm, giảng viên
    if "nhan_su" in tables:
        cursor.execute("SELECT * FROM nhan_su WHERE review_status='APPROVED' AND is_verified=1")
        for row in cursor.fetchall():
            page_content = (
                f"Nhân sự / Giảng viên: {row['ho_ten']}\n"
                f"Học hàm học vị: {row['hoc_ham_hoc_vi']} - Chức vụ: {row['chuc_vu']}\n"
                f"Bộ môn / Đơn vị: {row['bo_mon']}\n"
                f"Chuyên môn: {row['chuyen_nganh']}\n"
                f"Điện thoại: {row['so_dien_thoai']} - Email: {row['email']}\n"
                f"Phòng làm việc: {row['phong_lam_viec']}\n"
                f"Mô tả: {row['mo_ta']}"
            )
            doc = Document(
                page_content=page_content,
                metadata={
                    "type": "nhan_su", "entity_type": "nhan_su",
                    "entity_id": str(row["id"]), "ho_ten": row["ho_ten"],
                    "topic": row["ho_ten"], "major": row["chuyen_nganh"] or "",
                    "source_type": "sqlite", "source_url": row["source_url"],
                    "updated_at": row["updated_at"], "published_at": "", "fetched_at": "",
                    "content_hash": current_row_hash(page_content), "review_status": row["review_status"],
                    "is_verified": bool(row["is_verified"]),
                },
                id=f"nhan_su:{row['id']}"
            )
            documents.append(doc)

    # 4. Nạp dữ liệu web_document_chunk đã duyệt (current approved version)
    if {"knowledge_chunks", "source_versions", "web_documents"}.issubset(tables):
        cursor.execute(
            """SELECT kc.id, kc.content, kc.content_hash, kc.chunk_index,
                      sv.id AS version_id, sv.fetched_at,
                      doc.id AS document_id, doc.url, doc.title, doc.source_type,
                      doc.updated_at, doc.published_at, doc.review_status,
                      kc.domain_code, top.name AS topic_name
               FROM knowledge_chunks kc
               JOIN source_versions sv ON kc.version_id = sv.id
               JOIN web_documents doc ON sv.document_id = doc.id
               LEFT JOIN knowledge_topics top ON kc.topic_code = top.code
               WHERE doc.current_approved_version_id = sv.id
                 AND doc.review_status = 'APPROVED'
                 AND sv.review_status = 'APPROVED'
                 AND kc.review_status = 'APPROVED'
               ORDER BY kc.id ASC"""
        )
        for row in cursor.fetchall():
            doc = Document(
                page_content=row["content"],
                metadata={
                    "type": "web_document_chunk",
                    "entity_type": "web_document_chunk",
                    "entity_id": str(row["id"]),
                    "document_id": str(row["document_id"]),
                    "version_id": str(row["version_id"]),
                    "chunk_index": int(row["chunk_index"]),
                    "topic": row["topic_name"] or row["title"] or "Tài liệu",
                    "domain": row["domain_code"] or "",
                    "major": "",
                    "source_type": row["source_type"] or "web_document",
                    "source_url": row["url"],
                    "title": row["title"] or "Tài liệu",
                    "updated_at": row["updated_at"] or row["fetched_at"] or "",
                    "published_at": row["published_at"] or "",
                    "fetched_at": row["fetched_at"] or "",
                    "content_hash": row["content_hash"],
                    "review_status": "APPROVED",
                    "is_verified": True,
                },
                id=f"web_chunk:{row['id']}"
            )
            documents.append(doc)

    return documents


def build_vector_db(db_path, embeddings):
    """Đọc dữ liệu từ SQLite CSDL khoa_co_khi.db và nạp vào Chroma Vector Database."""
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Không tìm thấy CSDL SQLite tại: {db_path}")

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    ensure_schema(conn, refresh_search=True)
    try:
        documents = build_approved_vector_documents(conn)
    finally:
        conn.close()

    with _VECTOR_DB_LOCK:
        # Đóng toàn bộ ChromaDB client đang mở trong process trước khi xóa thư mục (tránh lỗi SQLite 1032 readonly database)
        _release_chroma_clients()

        # Xóa database cũ nếu tồn tại để rebuild hoàn chỉnh
        if os.path.exists(config.VECTOR_DB_DIR):
            try:
                shutil.rmtree(config.VECTOR_DB_DIR)
                import time
                time.sleep(0.5)
            except Exception:
                pass

        if documents:
            vector_store = Chroma.from_documents(
                documents=documents,
                embedding=embeddings,
                persist_directory=config.VECTOR_DB_DIR,
                collection_name="mechanical_admission"
            )
        else:
            vector_store = Chroma(
                collection_name="mechanical_admission",
                persist_directory=config.VECTOR_DB_DIR,
                embedding_function=embeddings
            )
        return vector_store

def get_vector_store(force_rebuild=False, db_path=None):
    """
    Lấy Chroma vector store. Tự động kiểm tra thay đổi file SQLite CSDL 
    và rebuild database nếu có thay đổi hoặc bắt buộc rebuild.
    """
    with _VECTOR_DB_LOCK:
        embeddings = OllamaEmbeddings(model=config.EMBEDDING_MODEL)
        target_db_path = db_path or os.getenv("SQLITE_DB_PATH") or config.SQLITE_DB_PATH
        
        current_hash = calculate_data_hash(target_db_path)
        saved_hash = get_saved_hash()
        
        db_exists = os.path.exists(config.VECTOR_DB_DIR)
        needs_rebuild = not db_exists or current_hash != saved_hash or force_rebuild
        
        if needs_rebuild:
            vector_store = build_vector_db(target_db_path, embeddings)
            post_hash = calculate_data_hash(target_db_path)
            if post_hash:
                save_hash(post_hash)
        else:
            vector_store = Chroma(
                collection_name="mechanical_admission",
                persist_directory=config.VECTOR_DB_DIR,
                embedding_function=embeddings
            )
            
        return vector_store

def get_retriever(force_rebuild=False):
    """Trả về retriever để truy xuất dữ liệu."""
    vector_store = get_vector_store(force_rebuild=force_rebuild)
    return vector_store.as_retriever(
        search_kwargs={"k": config.RETRIEVER_K}
    )
