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
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit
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
SITE_BASE = "https://fme.iuh.edu.vn/"
HTML_LISTING_URLS = (
    "https://fme.iuh.edu.vn/",
    "https://fme.iuh.edu.vn/vi/thong-bao.html",
)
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
    - Chuyển từng hàng bảng biểu (table) thành dòng có ngữ cảnh cột rõ ràng (vd: 'Ngày 26/12/2026 | SÁNG: ... | CHIỀU: ...').
    - Giữ nguyên link tải biểu mẫu, file đính kèm PDF/Word và link nộp bài form (loại bỏ link chia sẻ MXH).
    - Loại bỏ bộ đếm lượt xem động ('587 lượt xem') và nhãn 'Chia sẻ:' để hash nội dung ổn định.
    - Chuẩn hóa Unicode NFC và khoảng trắng.
    """
    if not raw_html:
        return ""
    soup = BeautifulSoup(raw_html, "html.parser")
    for s in soup(["script", "style", "noscript", "iframe"]):
        s.decompose()

    # 1. Loại bỏ link chia sẻ mạng xã hội và giữ nguyên đường dẫn tải file / form
    for a in soup.find_all("a"):
        href = a.get("href", "").strip()
        text = a.get_text().strip()
        href_lower = href.lower()
        if any(s in href_lower for s in ("facebook.com/sharer", "twitter.com/intent", "linkedin.com/sharing")):
            a.decompose()
            continue
        if href and ("http" in href or ".pdf" in href or ".doc" in href or "forms" in href or "box.com" in href) and href not in text:
            a.string = f"{text} (Đường dẫn: {href})"

    # 2. Chuyển đổi bảng biểu thành từng hàng dễ hiểu kèm tiêu đề cột (tránh tách rời ngày & nội dung cột)
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if not rows:
            continue
        headers: list[str] = []
        formatted_rows: list[str] = []
        for r_idx, tr in enumerate(rows):
            cells = [re.sub(r"\s+", " ", c.get_text(" ", strip=True)).strip() for c in tr.find_all(["th", "td"])]
            if not any(cells):
                continue
            if r_idx == 0 and (tr.find("th") or (len(cells) >= 2 and all(len(c) <= 25 for c in cells if c))):
                headers = cells
                continue
            if headers and len(cells) <= len(headers):
                parts = []
                for h, val in zip(headers, cells):
                    if not val:
                        continue
                    parts.append(f"{h}: {val}" if h else val)
                if parts:
                    formatted_rows.append(" | ".join(parts))
            else:
                non_empty = [c for c in cells if c]
                if non_empty:
                    formatted_rows.append(" | ".join(non_empty))
        table.replace_with("\n" + "\n".join(formatted_rows) + "\n")

    # 3. Thêm ngắt dòng sau các thẻ khối (block elements)
    for block in soup.find_all(["p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote"]):
        block.insert_after("\n")

    text = unicodedata.normalize("NFC", soup.get_text())
    # Làm giàu ngữ nghĩa cho các cụm từ mốc thời gian / hạn nộp thông báo
    text = re.sub(r'(?i)\bThời gian nộp báo cáo\b', 'Thời gian nộp báo cáo (Hạn nộp báo cáo)', text)
    text = re.sub(r'(?i)\bThời gian nộp\b(?!\s*\()', 'Thời gian nộp (Hạn nộp)', text)
    # Chuẩn hóa khoảng trắng ngang
    text = re.sub(r"[ \t\xa0]+", " ", text)
    # Loại bỏ dòng nhiễu động (lượt xem, nút chia sẻ) để hash ổn định tuyệt đối
    lines = []
    for raw_line in text.splitlines():
        line = raw_line.strip().strip("\u200b")
        if not line:
            continue
        if re.match(r"^[\d.,]+\s*lượt\s+xem$", line, re.I):
            continue
        if re.match(r"^chia\s+sẻ\s*:?$", line, re.I):
            continue
        lines.append(line)
    return "\n".join(lines)

def _normalize_underscore_slug_url(url: str) -> str:
    """Chuyển dấu '_' trong đường dẫn URL bài viết sang '-' để dự phòng lỗi route 404 của CMS."""
    parts = urlsplit(url)
    if "_" not in parts.path:
        return url
    fixed_path = parts.path.replace("_", "-")
    return urlunsplit((parts.scheme, parts.netloc, fixed_path, parts.query, parts.fragment))


def scrape_article_full(post_url: str, rendered_content: str = "") -> str:
    """Cào sâu toàn văn bài viết từ URL trực tiếp hoặc qua rendered content từ API."""
    content = ""
    if post_url:
        try:
            resp = requests.get(post_url, headers=HEADERS, verify=False, timeout=12)
            if resp.status_code == 404:
                alt_url = _normalize_underscore_slug_url(post_url)
                if alt_url != post_url:
                    resp = requests.get(alt_url, headers=HEADERS, verify=False, timeout=12)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                # Hỗ trợ cả CMS IUH mới (div.article-content) lẫn WordPress / theme IUH cũ
                entry = (
                    soup.find("div", class_="article-content")
                    or soup.find("div", class_="left-content")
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

_GENERIC_LINK_TEXTS = frozenset({"xem thêm", "chi tiết", "đọc tiếp", "read more", "xem chi tiết"})


def _parse_vi_date(text: str) -> str:
    """Trích xuất ngày đăng tiếng Việt / số sang chuẩn ISO YYYY-MM-DD."""
    if not text:
        return ""
    m = re.search(r"(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})", text, re.I)
    if not m:
        m = re.search(r"\b(\d{1,2})[-/](\d{1,2})[-/](\d{4})\b", text)
    if not m:
        return ""
    day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if 1 <= month <= 12 and 1 <= day <= 31 and 2000 <= year <= 2100:
        return f"{year:04d}-{month:02d}-{day:02d}"
    return ""


def parse_html_posts(html: str, base_url: str = SITE_BASE) -> list[dict]:
    """Phân tích danh sách bài viết từ HTML cổng thông tin mới của fme.iuh.edu.vn."""
    if not html:
        return []
    soup = BeautifulSoup(html, "html.parser")
    by_id: dict[str, dict] = {}

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        m = re.search(r"-(\d+)\.html$", href)
        if not m:
            continue

        title = a.get_text(" ", strip=True)
        if not title or title.lower() in _GENERIC_LINK_TEXTS:
            continue

        post_id = m.group(1)
        full_url = urljoin(base_url, href)

        # Tìm ngày đăng trong thẻ card cha gần nhất
        date_iso = ""
        parent = a.parent
        for _ in range(3):
            if parent is None:
                break
            date_iso = _parse_vi_date(parent.get_text(" ", strip=True))
            if date_iso:
                break
            parent = parent.parent

        existing = by_id.get(post_id)
        if existing is None:
            by_id[post_id] = {
                "id": post_id,
                "link": full_url,
                "title": {"rendered": title},
                "date": date_iso,
                "modified": date_iso,
                "content": {"rendered": ""},
            }
        else:
            if not existing["date"] and date_iso:
                existing["date"] = date_iso
                existing["modified"] = date_iso
            if len(title) > len(existing["title"]["rendered"]):
                existing["title"]["rendered"] = title

    posts = list(by_id.values())
    posts.sort(
        key=lambda p: (p.get("date") or "0000-00-00", int(p["id"]) if str(p["id"]).isdigit() else 0),
        reverse=True,
    )
    return posts


def fetch_latest_posts_html(limit: int = 10) -> list[dict]:
    """Lấy danh sách bài viết mới nhất từ HTML cổng thông tin fme.iuh.edu.vn."""
    merged: dict[str, dict] = {}
    for list_url in HTML_LISTING_URLS:
        try:
            resp = requests.get(list_url, headers=HEADERS, verify=False, timeout=12)
            if resp.status_code != 200:
                print(f"[FME Web] HTML listing {list_url} returned status {resp.status_code}")
                continue
            for post in parse_html_posts(resp.text, base_url=SITE_BASE):
                pid = str(post["id"])
                if pid not in merged:
                    merged[pid] = post
                elif not merged[pid].get("date") and post.get("date"):
                    merged[pid]["date"] = post["date"]
                    merged[pid]["modified"] = post["modified"]
            if len(merged) >= limit:
                break
        except Exception as e:
            print(f"[FME Web] Lỗi kết nối HTML listing {list_url}: {e}")

    posts = list(merged.values())
    posts.sort(
        key=lambda p: (p.get("date") or "0000-00-00", int(p["id"]) if str(p["id"]).isdigit() else 0),
        reverse=True,
    )
    return posts[:limit]


def fetch_latest_posts(limit: int = 10) -> list[dict]:
    # Ưu tiên 1: Cổng thông tin HTML mới của fme.iuh.edu.vn
    html_posts = fetch_latest_posts_html(limit=limit)
    if html_posts:
        return html_posts

    # Dự phòng: WordPress REST API (nếu website khôi phục endpoint cũ)
    url = f"{API_BASE}/posts?per_page={limit}"
    try:
        resp = requests.get(url, headers=HEADERS, verify=False, timeout=12)
        if resp.status_code == 200:
            data = resp.json()
            if data:
                return data
        print(f"[FME Web] API posts returned status {resp.status_code}")
    except Exception as e:
        print(f"[FME Web] Lỗi kết nối API posts: {e}")

    raise RuntimeError("Không thể lấy danh sách bài viết từ website fme.iuh.edu.vn.")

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

            # Hash chỉ dựa trên tiêu đề + nội dung chuẩn hóa (không gồm lượt xem / modified)
            content_hash = hashlib.sha256((title + "\n" + clean_content).encode("utf-8")).hexdigest()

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

            # 1. Nạp và Phê duyệt vào SQLite KnowledgeStore (nguồn chân lý duy nhất: web_documents + source_versions + knowledge_chunks + FTS5)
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
                        reason="Đồng bộ và cào tự động từ fme.iuh.edu.vn",
                    )
                    print(f"    ✔ SQLite KnowledgeStore: {action} (doc_id={doc_id}, ver_id={ver_id}) -> APPROVED & FTS5 indexed")
                else:
                    print(f"    • SQLite KnowledgeStore: unchanged (doc_id={doc_id}, ver_id={ver_id})")
            except Exception as sql_err:
                print(f"    ⚠ Cảnh báo nạp SQLite: {sql_err}")
                continue

            manifest[key_id] = {
                "title": title,
                "url": item_url,
                "date": date_str,
                "modified": modified_str,
                "hash": content_hash,
                "is_page": is_page,
                "document_id": doc_id,
                "version_id": ver_id,
                "char_length": len(clean_content),
                "synced_at": datetime.now(timezone.utc).isoformat(),
            }
            if action in ("created", "new_version") or force_all:
                updated_items.append({
                    "id": item_id,
                    "title": title,
                    "url": item_url,
                    "is_page": is_page,
                    "char_length": len(clean_content),
                })

        if updated_items:
            # 2. ChromaDB là bản chiếu duy nhất của SQLite (cùng khóa web_document_chunk:{kc.id} với FTS5)
            print(f"[FME Web] Đang đồng bộ ChromaDB từ SQLite KnowledgeStore ({len(updated_items)} bài viết mới)...")
            get_vector_store(force_rebuild=False)
            save_manifest(manifest)
            print(f"[FME Web] ✅ Đã đồng bộ thành công {len(updated_items)} bài viết vào CẢ SQLite FTS5 và ChromaDB!")
        else:
            save_manifest(manifest)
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
