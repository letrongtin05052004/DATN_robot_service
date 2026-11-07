#!/usr/bin/env python3
"""Script nạp tài liệu chương trình đào tạo chính quy Khoa Cơ khí IUH vào CSDL khoa_co_khi.db."""

import os
import re
import sys
import json
import sqlite3
import hashlib
from datetime import datetime, timezone

# Add repo to sys.path
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
AI_ADAM_DIR = os.path.dirname(SCRIPT_DIR)
sys.path.insert(0, AI_ADAM_DIR)

from src.knowledge_store import KnowledgeStore
from src.database_schema import refresh_fts


def parse_semesters_from_text(raw_text: str, major_title: str) -> list[str]:
    """Cắt text chương trình đào tạo thành các chunks ngữ nghĩa theo học kỳ và tổng quan."""
    chunks = []
    
    # 1. Chunk tổng quan
    lines = [l.strip() for l in raw_text.splitlines() if l.strip()]
    header_lines = []
    for l in lines[:25]:
        if "Học kỳ" in l:
            break
        header_lines.append(l)
    
    overview_chunk = (
        f"Tài liệu chính thức Khoa Công nghệ Cơ khí - Trường Đại học Công nghiệp TP.HCM (IUH).\n"
        f"Chương trình đào tạo: {major_title}\n"
        f"Thông tin chung:\n" + "\n".join(header_lines)
    )
    chunks.append(overview_chunk)

    # 2. Cắt theo từng học kỳ
    parts = re.split(r'(?=Học kỳ\s*\d+)', raw_text)
    for p in parts:
        p_clean = p.strip()
        if not p_clean or not p_clean.startswith("Học kỳ"):
            continue
        
        # Lấy tên học kỳ
        first_line = p_clean.splitlines()[0].strip()
        
        chunk = (
            f"Chương trình đào tạo: {major_title}\n"
            f"Khoa Công nghệ Cơ khí - Trường Đại học Công nghiệp TP.HCM (IUH).\n"
            f"{first_line}\n"
            f"Danh sách các môn học chi tiết:\n"
            f"{p_clean}"
        )
        chunks.append(chunk)

    return chunks


def build_specialized_topics(major_name: str, major_title: str, text: str) -> list[str]:
    """Tạo chunk chuyên đề tóm tắt môn học then chốt (PLC, Robot, CNC...) để tăng độ bao phủ tìm kiếm."""
    specialized = []
    
    plc_robot_matches = []
    for line in text.splitlines():
        l_s = line.strip()
        if any(k in l_s.lower() for k in ["plc", "robot", "điều khiển", "scada", "tự động hóa", "cad", "cam", "cnc"]):
            plc_robot_matches.append(l_s)
    
    if plc_robot_matches:
        chunk = (
            f"Chương trình đào tạo: {major_title}\n"
            f"Khoa Công nghệ Cơ khí - Trường Đại học Công nghiệp TP.HCM (IUH).\n"
            f"Danh mục các môn học thực hành, tự động hóa, điều khiển, PLC, Robot, CNC của ngành {major_name}:\n"
            + "\n".join(plc_robot_matches)
        )
        specialized.append(chunk)
        
    return specialized


def ingest_document(store: KnowledgeStore, url: str, title: str, domain_code: str, pdf_path: str, txt_path: str):
    print(f"\n>>> Đang nạp tài liệu: {title} ({url})")
    if not os.path.exists(pdf_path) or not os.path.exists(txt_path):
        print(f"File {pdf_path} hoặc {txt_path} không tồn tại!")
        return

    with open(pdf_path, "rb") as f:
        pdf_bytes = f.read()

    with open(txt_path, "r", encoding="utf-8") as f:
        full_text = f.read()

    # Parse chunks
    chunks = parse_semesters_from_text(full_text, title)
    extra_chunks = build_specialized_topics(domain_code, title, full_text)
    all_chunks = chunks + extra_chunks
    print(f"Tổng số chunks tạo ra: {len(all_chunks)}")

    # Ghi nhận nội dung qua store
    doc_id, ver_id, status = store.ingest_document(
        url_or_identifier=url,
        content_bytes=pdf_bytes,
        mime_type="application/pdf",
        source_type="web",
        custom_title=title,
        custom_author="Khoa Công nghệ Cơ khí - IUH",
        recheck_interval_days=90,
    )
    print(f"ingest_document kết quả: doc_id={doc_id}, ver_id={ver_id}, status={status}")

    # Nếu có version mới hoặc cần cập nhật chunks tùy biến
    db_path = store.db_path
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        # Thay thế các chunks mặc định bằng chunks có cấu trúc học kỳ rõ ràng
        conn.execute("DELETE FROM knowledge_chunks WHERE version_id=?", (ver_id,))
        for idx, chunk_text in enumerate(all_chunks):
            c_hash = hashlib.sha256(chunk_text.encode("utf-8")).hexdigest()
            conn.execute(
                """INSERT INTO knowledge_chunks
                   (version_id, chunk_index, content, content_hash, domain_code, topic_code, review_status)
                   VALUES (?, ?, ?, ?, ?, 'chuong_trinh_dao_tao', 'PENDING_REVIEW')""",
                (ver_id, idx, chunk_text, c_hash, domain_code)
            )
        conn.commit()
    finally:
        conn.close()

    # Phê duyệt version
    store.approve(
        version_id=ver_id,
        reviewer="Admin / DATN Curator",
        reason="Chương trình đào tạo chính quy xác minh từ website chính thức fme.iuh.edu.vn"
    )
    print(f"Đã phê duyệt thành công version {ver_id} cho tài liệu '{title}'.")


def main():
    db_path = os.path.join(AI_ADAM_DIR, "data", "khoa_co_khi.db")
    store = KnowledgeStore(db_path)

    documents = [
        {
            "url": "https://fme.iuh.edu.vn/wp-content/uploads/2025/11/DHCDT21.pdf",
            "title": "Chương trình đào tạo ngành Công nghệ kỹ thuật cơ điện tử (Khóa 21 - Đại học chính quy)",
            "domain_code": "co_dien_tu",
            "pdf_path": "/tmp/DHCDT21.pdf",
            "txt_path": "/tmp/DHCDT21.txt",
        },
        {
            "url": "https://fme.iuh.edu.vn/wp-content/uploads/2025/11/DHCK21.pdf",
            "title": "Chương trình đào tạo ngành Công nghệ kỹ thuật cơ khí (Khóa 21 - Đại học chính quy)",
            "domain_code": "co_khi",
            "pdf_path": "/tmp/DHCK21.pdf",
            "txt_path": "/tmp/DHCK21.txt",
        },
        {
            "url": "https://fme.iuh.edu.vn/wp-content/uploads/2025/11/DHCT21.pdf",
            "title": "Chương trình đào tạo ngành Công nghệ chế tạo máy (Khóa 21 - Đại học chính quy)",
            "domain_code": "che_tao_may",
            "pdf_path": "/tmp/DHCT21.pdf",
            "txt_path": "/tmp/DHCT21.txt",
        },
        {
            "url": "https://fme.iuh.edu.vn/wp-content/uploads/2021/11/CTDT-CDT-K17-2021.pdf",
            "title": "Chương trình đào tạo ngành Công nghệ kỹ thuật cơ điện tử (Khóa 17 - Đại học chính quy)",
            "domain_code": "co_dien_tu",
            "pdf_path": "/tmp/CTDT-CDT-K17-2021.pdf",
            "txt_path": "/tmp/CTDT-CDT-K17-2021.txt",
        },
    ]

    for doc in documents:
        ingest_document(
            store,
            url=doc["url"],
            title=doc["title"],
            domain_code=doc["domain_code"],
            pdf_path=doc["pdf_path"],
            txt_path=doc["txt_path"]
        )

    # Refresh FTS sau khi nạp xong
    conn = sqlite3.connect(db_path)
    try:
        refresh_fts(conn)
        conn.commit()
        print("\n>>> Đã làm mới hoàn tất FTS5 index cho knowledge_fts!")
    finally:
        conn.close()

    print("\nHoàn tất nạp dữ liệu chương trình đào tạo vào CSDL khoa_co_khi.db!")


if __name__ == "__main__":
    main()
