"""Trích xuất nội dung văn bản từ các định dạng HTML, PDF, PPTX, TXT và Markdown."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class ExtractedDocument:
    title: str = ""
    author: str = ""
    published_at: str = ""
    text: str = ""
    mime_type: str = "text/plain"
    metadata: dict[str, Any] = field(default_factory=dict)


def _clean_text(text: str) -> str:
    """Loại bỏ ký tự điều khiển lạ và chuẩn hóa khoảng trắng nhiều dòng liên tiếp."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Thay thế các tab, khoảng trắng liên tục trên cùng một dòng
    text = re.sub(r"[ \t]+", " ", text)
    # Giới hạn tối đa 2 dòng trống liên tiếp
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_html(content: bytes | str, base_url: str = "") -> ExtractedDocument:
    """Trích xuất tiêu đề, tác giả, ngày đăng và văn bản chính từ HTML."""
    from bs4 import BeautifulSoup

    if isinstance(content, bytes):
        # BeautifulSoup tự nhận diện encoding hoặc thử utf-8
        soup = BeautifulSoup(content, "html.parser")
    else:
        soup = BeautifulSoup(content, "html.parser")

    # Loại bỏ các thẻ không chứa nội dung chính
    for tag in soup(["script", "style", "nav", "footer", "header", "aside", "noscript", "svg", "form", "button"]):
        tag.decompose()

    # 1. Trích xuất Title
    title = ""
    og_title = soup.find("meta", property="og:title")
    if og_title and og_title.get("content"):
        title = str(og_title["content"]).strip()
    elif soup.title and soup.title.string:
        title = soup.title.string.strip()
    elif soup.h1:
        title = soup.h1.get_text(strip=True)

    # 2. Trích xuất Author
    author = ""
    meta_author = soup.find("meta", attrs={"name": re.compile(r"author", re.I)}) or \
                  soup.find("meta", attrs={"property": re.compile(r"article:author", re.I)})
    if meta_author and meta_author.get("content"):
        author = str(meta_author["content"]).strip()

    # 3. Trích xuất Published Date
    published_at = ""
    meta_time = soup.find("meta", attrs={"property": re.compile(r"article:published_time", re.I)}) or \
                soup.find("meta", attrs={"name": re.compile(r"pubdate|date", re.I)})
    if meta_time and meta_time.get("content"):
        published_at = str(meta_time["content"]).strip()
    else:
        time_tag = soup.find("time")
        if time_tag and time_tag.get("datetime"):
            published_at = str(time_tag["datetime"]).strip()

    # 4. Trích xuất nội dung bài viết
    # Ưu tiên các container chứa bài viết chính nếu có
    main_container = soup.find("article") or soup.find("main") or soup.find(id=re.compile(r"content|main|article", re.I))
    target = main_container if main_container else soup.body if soup.body else soup
    text = target.get_text(separator="\n", strip=True)
    text = _clean_text(text)

    return ExtractedDocument(
        title=title,
        author=author,
        published_at=published_at,
        text=text,
        mime_type="text/html",
        metadata={"base_url": base_url},
    )


def extract_pdf(content: bytes) -> ExtractedDocument:
    """Trích xuất văn bản và metadata từ file PDF sử dụng pypdf hoặc pdftotext CLI."""
    try:
        from pypdf import PdfReader

        stream = io.BytesIO(content)
        reader = PdfReader(stream)

        title = ""
        author = ""
        published_at = ""
        meta = reader.metadata
        if meta:
            title = meta.title or ""
            author = meta.author or ""
            if meta.creation_date:
                try:
                    published_at = meta.creation_date.isoformat()
                except Exception:
                    published_at = str(meta.creation_date)

        pages_text: list[str] = []
        for page in reader.pages:
            page_content = page.extract_text() or ""
            if page_content.strip():
                pages_text.append(page_content)

        full_text = _clean_text("\n\n".join(pages_text))
        if not title and full_text:
            first_line = full_text.split("\n", 1)[0].strip()
            if len(first_line) < 120:
                title = first_line

        return ExtractedDocument(
            title=title,
            author=author,
            published_at=published_at,
            text=full_text,
            mime_type="application/pdf",
            metadata={"page_count": len(reader.pages)},
        )
    except (ImportError, Exception):
        import subprocess
        res = subprocess.run(
            ["pdftotext", "-layout", "-", "-"],
            input=content,
            capture_output=True,
            check=True
        )
        full_text = _clean_text(res.stdout.decode("utf-8", errors="ignore"))
        title = ""
        if full_text:
            first_line = full_text.split("\n", 1)[0].strip()
            if len(first_line) < 120:
                title = first_line
        return ExtractedDocument(
            title=title,
            author="",
            published_at="",
            text=full_text,
            mime_type="application/pdf",
            metadata={"extractor": "pdftotext"},
        )


def extract_pptx(content: bytes) -> ExtractedDocument:
    """Trích xuất văn bản từ bài trình bày PPTX."""
    from pptx import Presentation

    stream = io.BytesIO(content)
    prs = Presentation(stream)

    title = ""
    author = ""
    published_at = ""

    try:
        core_props = prs.core_properties
        if core_props:
            title = core_props.title or ""
            author = core_props.author or ""
            if core_props.created:
                published_at = core_props.created.isoformat()
    except Exception:
        pass

    slide_texts: list[str] = []
    for idx, slide in enumerate(prs.slides, 1):
        texts_in_slide: list[str] = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                for paragraph in shape.text_frame.paragraphs:
                    line = paragraph.text.strip()
                    if line:
                        texts_in_slide.append(line)
        if texts_in_slide:
            if not title and idx == 1:
                title = texts_in_slide[0]
            slide_texts.append("\n".join(texts_in_slide))

    full_text = _clean_text("\n\n".join(slide_texts))
    return ExtractedDocument(
        title=title,
        author=author,
        published_at=published_at,
        text=full_text,
        mime_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        metadata={"slide_count": len(prs.slides)},
    )


def extract_text_or_markdown(content: bytes | str, mime_type: str = "text/plain") -> ExtractedDocument:
    """Trích xuất văn bản thuần hoặc Markdown."""
    if isinstance(content, bytes):
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            text = content.decode("latin-1", errors="replace")
    else:
        text = str(content)

    text = _clean_text(text)
    title = ""
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    if lines:
        for line in lines:
            if line.startswith("#"):
                title = line.lstrip("#").strip()
                break

    return ExtractedDocument(
        title=title,
        author="",
        published_at="",
        text=text,
        mime_type=mime_type,
    )


def extract_document(
    content_bytes: bytes,
    mime_type: str,
    filename: str | None = None,
    url: str | None = None,
) -> ExtractedDocument:
    """Điều phối bộ trích xuất tương ứng theo MIME type hoặc phần mở rộng."""
    normalized_mime = (mime_type or "").lower().split(";")[0].strip()

    if normalized_mime == "text/html" or (filename and filename.lower().endswith((".html", ".htm"))):
        doc = extract_html(content_bytes, base_url=url or "")
    elif normalized_mime == "application/pdf" or (filename and filename.lower().endswith(".pdf")):
        doc = extract_pdf(content_bytes)
    elif normalized_mime == "application/vnd.openxmlformats-officedocument.presentationml.presentation" or \
            (filename and filename.lower().endswith((".pptx", ".ppt"))):
        doc = extract_pptx(content_bytes)
    elif normalized_mime in ("text/markdown", "text/x-markdown") or (filename and filename.lower().endswith((".md", ".markdown"))):
        doc = extract_text_or_markdown(content_bytes, mime_type="text/markdown")
    else:
        doc = extract_text_or_markdown(content_bytes, mime_type="text/plain")

    if not doc.title:
        if filename:
            doc.title = filename.rsplit(".", 1)[0].replace("_", " ").replace("-", " ").strip()
        elif doc.text:
            first_line = doc.text.split("\n", 1)[0].strip()
            doc.title = first_line[:100]

    return doc
