"""Bộ đồng bộ và cào dữ liệu toàn văn từ Website Khoa Cơ khí IUH (fme.iuh.edu.vn):
- Kết hợp WordPress REST API trực tiếp và cào sâu HTML từ URL bài viết (div.entry-content / article).
- Bóc tách toàn văn thông minh (Smart HTML Clean): bảo toàn nguyên vẹn ngày tháng, hạn nộp, phòng ban, số liệu.
- Lưu trữ 2 tầng: SQLite KnowledgeStore (web_documents, source_versions, knowledge_chunks, FTS5) và ChromaDB.
- Tự động phê duyệt (APPROVED) và lập chỉ mục FTS5.
- Chunking toàn văn (Full-Document Chunking): giữ trọn vẹn ngữ cảnh của bài thông báo không bị cắt vụn.
- Theo dõi gia tăng (Incremental Watch) qua MD5 hash không lặp bài cũ.
- Thread-safe chống xung đột giữa Voice Command và Periodic Watcher.
"""
import base64
import hashlib
import json
import os
import re
import sys
import time
import threading
from datetime import datetime, timezone
from pathlib import Path
import urllib3
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'AI ADAM'))
load_dotenv(ROOT / 'AI ADAM/.env')

from src import config
from src.db_manager import get_vector_store
from src.knowledge_store import KnowledgeStore
from langchain_core.documents import Document

MANIFEST_PATH = ROOT / "AI ADAM/data/fme_web_manifest.json"
SQLITE_DB_PATH = ROOT / "AI ADAM/data/khoa_co_khi.db"
API_BASE = "https://fme.iuh.edu.vn/wp-json/wp/v2"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
}

_SYNC_LOCK = threading.Lock()

def load_manifest() -> dict:
    if MANIFEST_PATH.exists():
        try:
            with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_manifest(manifest: dict):
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

def clean_html_smart(raw_html: str) -> str:
    """Làm sạch HTML thông minh:
    - Bảo toàn định dạng bảng biểu (table cells có phân cách | rõ ràng).
    - Giữ nguyên link tải biểu mẫu, file đính kèm PDF/Word và link nộp bài form.
    - Chèn ngắt dòng tự nhiên cho block tags, bảo toàn ngữ nghĩa mốc thời gian, hạn nộp.
    """
    if not raw_html:
        return ""
    soup = BeautifulSoup(raw_html, "html.parser")
    for s in soup(["script", "style", "noscript", "iframe"]):
        s.decompose()

    # 1. Định dạng các ô trong bảng biểu có ký tự phân cách | tránh dính chữ
    for th in soup.find_all("th"):
        th.string = f" {th.get_text().strip()} |"
    for td in soup.find_all("td"):
        td.string = f" {td.get_text().strip()} |"

    # 2. Giữ nguyên đường dẫn URL của các liên kết tải file / biểu mẫu / form nộp
    for a in soup.find_all("a"):
        href = a.get("href", "").strip()
        text = a.get_text().strip()
        if href and ("http" in href or ".pdf" in href or ".doc" in href or "forms" in href or "box.com" in href) and href not in text:
            a.string = f"{text} (Đường dẫn: {href})"

    # 3. Thêm ngắt dòng sau các thẻ khối (block elements)
    for block in soup.find_all(["p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "table"]):
        block.insert_after("\n")

    text = soup.get_text()
    # Làm giàu ngữ nghĩa cho các cụm từ mốc thời gian / hạn nộp thông báo
    text = re.sub(r'(?i)\bThời gian nộp báo cáo\b', 'Thời gian nộp báo cáo (Hạn nộp báo cáo)', text)
    text = re.sub(r'(?i)\bThời gian nộp\b(?!\s*\()', 'Thời gian nộp (Hạn nộp)', text)
    # Chuẩn hóa khoảng trắng ngang
    text = re.sub(r"[ \t]+", " ", text)
    # Loại bỏ ngắt dòng rỗng thừa
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(lines)

def scrape_article_full(post_url: str, rendered_content: str = "") -> str:
    """Cào sâu toàn văn bài viết từ URL trực tiếp hoặc qua rendered content từ API."""
    content = ""
    if post_url:
        try:
            resp = requests.get(post_url, headers=HEADERS, verify=False, timeout=12)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                # Hỗ trợ cả WordPress chuẩn lẫn theme IUH (div.left-content, div.content-bottom)
                entry = (
                    soup.find("div", class_="left-content")
                    or soup.find("div", class_="content-bottom")
                    or soup.find("div", class_="entry-content")
                    or soup.find("article")
                    or soup.find("div", class_="post-content")
                )
                if entry:
                    content = clean_html_smart(str(entry))
        except Exception as e:
            print(f"    ⚠ Cào URL trực tiếp gặp sự cố ({e}), chuyển sang API rendered content...")

    if not content and rendered_content:
        content = clean_html_smart(rendered_content)

    return content

def split_smart_chunks(title: str, text: str, date_str: str = "", url_str: str = "", max_chars: int = 1500) -> list[str]:
    """Cắt chunks thông minh: Với bài ngắn <= 1500 ký tự, giữ trọn vẹn toàn văn trong 1 chunk."""
    text = text.strip()
    if not text:
        return []

    header = f"THÔNG BÁO KHOA CÔNG NGHỆ CƠ KHÍ IUH: {title}\nThời gian đăng / cập nhật: {date_str}\nNguồn chính thức: {url_str}\n\nNội dung chi tiết:\n"

    # Nếu toàn bài vừa vặn trong 1 chunk (khoảng 1500 ký tự)
    if len(header) + len(text) <= max_chars + 300:
        return [header + text]

    # Nếu bài quá dài, chia theo đoạn logic
    paragraphs = text.split("\n")
    chunks = []
    current_body = ""

    for p in paragraphs:
        if len(current_body) + len(p) + 1 <= max_chars:
            current_body += ("\n" if current_body else "") + p
        else:
            if current_body:
                chunks.append(header + current_body.strip())
            current_body = p

    if current_body:
        chunks.append(header + current_body.strip())

    return chunks

def fetch_latest_posts(limit: int = 10) -> list[dict]:
    url = f"{API_BASE}/posts?per_page={limit}"
    try:
        resp = requests.get(url, headers=HEADERS, verify=False, timeout=12)
        if resp.status_code == 200:
            return resp.json()
        print(f"[FME Web] API posts returned status {resp.status_code}")
    except Exception as e:
        print(f"[FME Web] Lỗi kết nối API posts: {e}")
    return []

def fetch_pages(limit: int = 10) -> list[dict]:
    url = f"{API_BASE}/pages?per_page={limit}"
    try:
        resp = requests.get(url, headers=HEADERS, verify=False, timeout=12)
        if resp.status_code == 200:
            return resp.json()
        print(f"[FME Web] API pages returned status {resp.status_code}")
    except Exception as e:
        print(f"[FME Web] Lỗi kết nối API pages: {e}")
    return []

def sync_new_posts(limit: int = 10, force_all: bool = False, include_pages: bool = False) -> list[dict]:
    with _SYNC_LOCK:
        manifest = load_manifest()
        items = fetch_latest_posts(limit=limit)
        if include_pages:
            pages = fetch_pages(limit=limit)
            for pg in pages:
                pg["_is_page"] = True
            items.extend(pages)

        if not items:
            print("[FME Web] Không lấy được nội dung từ website.")
            return []

        knowledge_store = KnowledgeStore(db_path=str(SQLITE_DB_PATH))
        updated_items = []
        docs_to_add = []

        print(f"[FME Web] Đang kiểm tra và cào sâu {len(items)} bài viết mới nhất trên fme.iuh.edu.vn...")

        for item in items:
            is_page = item.get("_is_page", False)
            prefix = "page" if is_page else "post"
            item_id = str(item.get("id"))
            key_id = f"{prefix}_{item_id}"
            item_url = item.get("link") or f"https://fme.iuh.edu.vn/?p={item_id}"
            title = item.get("title", {}).get("rendered", "").strip()
            title = BeautifulSoup(title, "html.parser").get_text()
            date_str = item.get("date", "")
            modified_str = item.get("modified", "")
            raw_rendered = item.get("content", {}).get("rendered", "")

            # Cào sâu toàn văn bài viết từ URL trực tiếp
            clean_content = scrape_article_full(item_url, rendered_content=raw_rendered)

            if not clean_content:
                continue

            content_hash = hashlib.md5((title + modified_str + clean_content).encode("utf-8")).hexdigest()

            last_rec = manifest.get(key_id) or manifest.get(item_id)
            if not force_all and last_rec and last_rec.get("hash") == content_hash:
                continue

            category_label = "Trang giới thiệu" if is_page else "Thông báo / Tin tức"
            print(f"  ⚡ Đang cào toàn văn {category_label}: [ID: {item_id}] \"{title}\" ({len(clean_content)} ký tự)")

            # Đính kèm Tiêu đề và mốc thời gian vào đầu thân bài để RAG và LLM luôn khớp ngữ cảnh 100%
            full_content_with_header = (
                f"TIÊU ĐỀ BÀI VIẾT: {title}\n"
                f"Thời gian đăng / cập nhật: {modified_str or date_str}\n"
                f"Nguồn chính thức: {item_url}\n\n"
                f"Nội dung chi tiết:\n{clean_content}"
            )

            # 1. Nạp và Phê duyệt vào SQLite KnowledgeStore (web_documents + source_versions + knowledge_chunks + FTS5)
            try:
                doc_id, ver_id, action = knowledge_store.ingest_document(
                    url_or_identifier=item_url,
                    content_bytes=full_content_with_header.encode("utf-8"),
                    mime_type="text/plain",
                    source_type="web",
                    custom_title=f"{category_label}: {title}",
                    published_at=date_str,
                    chunk_size=2500,
                    chunk_overlap=250,
                )
                if action in ("created", "new_version"):
                    knowledge_store.approve(
                        version_id=ver_id,
                        reviewer="fme_auto_watcher",
                        reason="Đồng bộ và cào tự động từ WordPress fme.iuh.edu.vn",
                    )
                    print(f"    ✔ SQLite KnowledgeStore: {action} (doc_id={doc_id}, ver_id={ver_id}) -> APPROVED & FTS5 indexed")
            except Exception as sql_err:
                print(f"    ⚠ Cảnh báo nạp SQLite: {sql_err}")
                doc_id, ver_id = int(item_id) if item_id.isdigit() else 9999, int(item_id) if item_id.isdigit() else 9999

            # 2. Cắt chunks ngữ nghĩa và nạp vào ChromaDB với metadata tương thích hoàn toàn
            chunks = split_smart_chunks(title, clean_content, date_str=modified_str or date_str, url_str=item_url)
            for idx, chunk_text in enumerate(chunks, start=1):
                chunk_id = f"fme_{prefix}_{item_id}_{idx}"
                chunk_doc = Document(
                    page_content=chunk_text,
                    metadata={
                        "source": "fme_website",
                        "source_type": "web",
                        "post_id": item_id,
                        "url": item_url,
                        "source_url": item_url,
                        "title": title,
                        "topic": title,
                        "date": date_str,
                        "modified": modified_str,
                        "chunk_index": idx,
                        "entity_type": "web_document_chunk",
                        "entity_id": f"{prefix}_{item_id}_{idx}",
                        "document_id": str(doc_id),
                        "version_id": str(ver_id),
                        "review_status": "APPROVED",
                        "is_verified": True,
                    },
                    id=chunk_id
                )
                docs_to_add.append(chunk_doc)

            manifest[key_id] = {
                "title": title,
                "url": item_url,
                "date": date_str,
                "modified": modified_str,
                "hash": content_hash,
                "chunks_count": len(chunks),
                "is_page": is_page,
                "document_id": doc_id,
                "version_id": ver_id,
                "char_length": len(clean_content),
                "synced_at": datetime.now(timezone.utc).isoformat(),
            }
            updated_items.append({
                "id": item_id,
                "title": title,
                "url": item_url,
                "chunks": len(chunks),
                "is_page": is_page,
                "char_length": len(clean_content)
            })

        if docs_to_add:
            print(f"[FME Web] Đang nhúng {len(docs_to_add)} chunks toàn văn vào ChromaDB (collection: mechanical_admission)...")
            vector_store = get_vector_store()
            doc_ids = [d.id for d in docs_to_add]
            vector_store.add_documents(documents=docs_to_add, ids=doc_ids)
            save_manifest(manifest)
            print(f"[FME Web] ✅ Đã nạp thành công {len(updated_items)} bài viết cào toàn văn vào CẢ SQLite FTS5 và ChromaDB!")
        else:
            print("[FME Web] Bộ nhớ tri thức đã đồng bộ hoàn toàn với website. Không có bài viết mới.")

        return updated_items

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=10, help="Số mục mới nhất cần kiểm tra")
    parser.add_argument("--force", action="store_true", help="Bắt buộc cào lại toàn bộ")
    parser.add_argument("--pages", action="store_true", help="Bao gồm cả các trang giới thiệu tĩnh")
    args = parser.parse_args()

    sync_new_posts(limit=args.limit, force_all=args.force, include_pages=args.pages)
