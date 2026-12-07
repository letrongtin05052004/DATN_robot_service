"""Bộ chuẩn hóa ngữ âm tiếng Việt tổng quát (Phonetic Fuzzy STT Repair) cho Robot ADAM.

Thay vì hardcode từng cặp nghe nhầm ("học vẹt"), module này:
1. Tự động gom danh mục cụm từ chuẩn của Khoa Công nghệ Cơ khí IUH từ từ điển học vụ
   cốt lõi và các tiêu đề bài viết đã duyệt (`web_documents`) trong `khoa_co_khi.db`.
2. Dùng cửa sổ trượt (sliding window) + mã hóa ngữ âm tiếng Việt (gộp phụ âm đầu/cuối
   dễ nhầm của ASR) để sửa mọi biến thể nghe nhầm mới phát sinh mà vẫn bảo vệ tuyệt đối
   các cụm từ hợp lệ và các từ đối lập (giữa/cuối, sáng/chiều, bản mềm/bản cứng...).
"""

from __future__ import annotations

import math
import os
import re
import sqlite3
import time
import unicodedata
from difflib import SequenceMatcher
from typing import Iterable

from src import config

_CORE_ACADEMIC_PHRASES: tuple[str, ...] = (
    # Khóa luận / đồ án / báo cáo / thực tập
    "khóa luận tốt nghiệp",
    "đồ án tốt nghiệp",
    "quyển thuyết minh",
    "lịch bảo vệ",
    "báo cáo giữa kỳ",
    "báo cáo cuối kỳ",
    "poster cuối kỳ",
    "poster giữa kỳ",
    "thực tập doanh nghiệp",
    "đăng ký thực tập",
    "hạn nộp",
    # Tốt nghiệp / sự kiện / học vụ
    "lễ trao bằng tốt nghiệp",
    "nhận bằng tốt nghiệp",
    "hội thảo khoa công nghệ cơ khí",
    "kết nối doanh nghiệp",
    "nghỉ tết dương lịch",
    "nghỉ tết nguyên đán",
    "liêm chính khoa học",
    # Đơn vị / ngành
    "khoa công nghệ cơ khí",
    "khoa cơ khí",
    "công nghệ kỹ thuật cơ khí",
    "công nghệ kỹ thuật cơ điện tử",
    "công nghệ chế tạo máy",
    "kỹ thuật cơ khí",
    "kỹ thuật cơ điện tử",
    "chế tạo máy",
    "văn phòng giáo vụ",
)

# Các cặp từ đối lập ngữ nghĩa tuyệt đối không được thay lẫn nhau bằng fuzzy phonetic
_CONTRAST_WORDS = frozenset({
    "giua", "cuoi", "dau",
    "sang", "chieu", "toi",
    "mem", "cung",
    "1", "2", "3", "4", "5", "6", "7", "8", "9", "10",
    "i", "ii", "iii",
})

_PUNCT_EDGE_RE = re.compile(r"^([^\wÀ-ỹ]*)(.*?)([^\wÀ-ỹ]*)$", re.UNICODE)

_CACHED_LEXICON: list[str] = []
_LAST_DB_MTIME: float = 0.0
_LAST_CHECK_TIME: float = 0.0
_CACHE_TTL_S: float = 120.0


def strip_accents(text: str) -> str:
    s = (text or "").lower().replace("đ", "d")
    nfd = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def vi_phonetic_key(word: str) -> str:
    """Rút gọn âm tiết tiếng Việt về khung ngữ âm gần đúng để so khớp lỗi ASR."""
    w = strip_accents(word)
    w = re.sub(r"[^a-z0-9]", "", w)
    if not w:
        return ""
    for pat, repl in (
        (r"^ngh", "ng"),
        (r"^gh", "g"),
        (r"^qu", "kw"),
        (r"^kh", "k"),
        (r"^ph", "f"),
        (r"^th", "t"),
        (r"^tr", "ch"),
        (r"^gi", "z"),
        (r"^d", "z"),
        (r"^r", "z"),
        (r"^v", "z"),
        (r"^x", "s"),
        (r"^c", "k"),
    ):
        w = re.sub(pat, repl, w)
    w = w.replace("y", "i")
    w = re.sub(r"nh$", "n", w)
    w = re.sub(r"ng$", "n", w)
    w = re.sub(r"ch$", "t", w)
    w = re.sub(r"c$", "t", w)
    w = re.sub(r"p$", "t", w)
    return w


def _extract_phrases_from_titles(titles: Iterable[str]) -> list[str]:
    """Trích xuất các cụm danh từ học vụ 3-5 từ từ tiêu đề bài viết web_documents."""
    extracted: list[str] = []
    seen_norm: set[str] = set()
    # Tách theo dấu câu / phân cách tiêu đề
    split_re = re.compile(r"[:\-–—,/()|\[\]]+")
    prefix_re = re.compile(
        r"^(?:thông\s+báo\s*/\s*tin\s+tức|thông\s+báo|tin\s+tức|v/v|về\s+việc|tổ\s+chức|danh\s+sách|nộp\s+đơn)\s+",
        re.IGNORECASE | re.UNICODE,
    )
    for raw in titles:
        if not raw or not isinstance(raw, str):
            continue
        for seg in split_re.split(raw):
            seg = re.sub(r"\s+", " ", seg).strip()
            for _ in range(3):
                new_seg = prefix_re.sub("", seg).strip()
                if new_seg == seg:
                    break
                seg = new_seg
            words = seg.split()
            # Chỉ lấy cụm 3-5 từ không chứa số năm/mã số dài để tránh quá đặc thù
            if 3 <= len(words) <= 5 and not any(re.search(r"\d{3,}", w) for w in words):
                norm = strip_accents(seg)
                if norm not in seen_norm:
                    seen_norm.add(norm)
                    extracted.append(seg.lower())
    return extracted


def get_stt_repair_lexicon(db_path: str | None = None) -> list[str]:
    """Lấy danh mục cụm từ chuẩn động (core + tiêu đề bài viết APPROVED trong SQLite)."""
    global _CACHED_LEXICON, _LAST_DB_MTIME, _LAST_CHECK_TIME

    target_db = db_path or config.SQLITE_DB_PATH
    now = time.monotonic()

    if db_path is None and _CACHED_LEXICON and (now - _LAST_CHECK_TIME < _CACHE_TTL_S):
        try:
            mtime = os.path.getmtime(target_db) if os.path.exists(target_db) else 0.0
        except OSError:
            mtime = 0.0
        if mtime == _LAST_DB_MTIME:
            return _CACHED_LEXICON

    phrases: list[str] = list(_CORE_ACADEMIC_PHRASES)
    seen = {strip_accents(p) for p in phrases}

    if target_db and os.path.exists(target_db):
        try:
            conn = sqlite3.connect(target_db)
            try:
                rows = conn.execute(
                    "SELECT title FROM web_documents WHERE title IS NOT NULL"
                ).fetchall()
                for p in _extract_phrases_from_titles(r[0] for r in rows):
                    key = strip_accents(p)
                    if key not in seen:
                        seen.add(key)
                        phrases.append(p)
            finally:
                conn.close()
        except Exception:
            pass

    phrases.sort(key=lambda p: len(p.split()), reverse=True)

    if db_path is None:
        _CACHED_LEXICON = phrases
        _LAST_CHECK_TIME = now
        try:
            _LAST_DB_MTIME = os.path.getmtime(target_db) if os.path.exists(target_db) else 0.0
        except OSError:
            _LAST_DB_MTIME = 0.0

    return phrases


def _phrase_similarity(win_words: list[str], target_words: list[str]) -> tuple[float, int, list[float]]:
    raw_win = " ".join(strip_accents(w) for w in win_words)
    raw_tgt = " ".join(strip_accents(w) for w in target_words)
    s_raw = SequenceMatcher(None, raw_win, raw_tgt).ratio()

    p_scores: list[float] = []
    for a, b in zip(win_words, target_words):
        sa, sb = strip_accents(a), strip_accents(b)
        if sa != sb and sa in _CONTRAST_WORDS and sb in _CONTRAST_WORDS:
            return 0.0, 0, [0.0]
        p_scores.append(SequenceMatcher(None, vi_phonetic_key(a), vi_phonetic_key(b)).ratio())

    s_phon = sum(p_scores) / len(p_scores)
    anchors = sum(1 for sc in p_scores if sc >= 0.85)
    return 0.45 * s_raw + 0.55 * s_phon, anchors, p_scores


def phonetic_repair_domain_phrases(
    text: str,
    phrases: list[str] | None = None,
) -> tuple[str, list[str]]:
    """Chuẩn hóa các cụm từ miền Khoa Cơ khí bị STT nghe nhầm theo ngữ âm tiếng Việt.

    Trả về `(repaired_text, replacements_log)`.
    """
    if not text or not isinstance(text, str):
        return text, []

    tokens = text.split()
    if len(tokens) < 2:
        return text, []

    lexicon = sorted(
        phrases if phrases is not None else get_stt_repair_lexicon(),
        key=lambda p: len(p.split()),
        reverse=True,
    )

    # Tách dấu câu ở hai đầu từng token để bảo toàn định dạng câu gốc
    prefixes: list[str] = []
    cores: list[str] = []
    suffixes: list[str] = []
    for tok in tokens:
        m = _PUNCT_EDGE_RE.match(tok)
        if m:
            prefixes.append(m.group(1))
            cores.append(m.group(2))
            suffixes.append(m.group(3))
        else:
            prefixes.append("")
            cores.append(tok)
            suffixes.append("")

    used = [False] * len(tokens)
    # Khóa các token chứa URL / email / mã phòng dạng X03.01A
    for idx, tok in enumerate(tokens):
        if "://" in tok or "@" in tok or re.search(r"[A-Za-z]\d{2}\.\d{2}", tok):
            used[idx] = True

    # Pass 1: Khóa toàn bộ các cụm đã khớp đúng (không dấu) với từ điển chuẩn
    for canon in lexicon:
        t_words = canon.split()
        n = len(t_words)
        if n < 2 or n > len(tokens):
            continue
        t_norm = [strip_accents(w) for w in t_words]
        for i in range(len(tokens) - n + 1):
            if any(used[i : i + n]):
                continue
            if [strip_accents(w) for w in cores[i : i + n]] == t_norm:
                for k in range(i, i + n):
                    used[k] = True

    # Pass 2: Khớp mờ theo ngữ âm tiếng Việt trên các đoạn chưa khóa (dài nhất trước)
    replacements: list[str] = []
    for canon in lexicon:
        t_words = canon.split()
        n = len(t_words)
        if n < 2 or n > len(tokens):
            continue
        min_score = 0.68 if n >= 4 else (0.74 if n == 3 else 0.84)
        min_anchors = math.ceil(n / 2) if n >= 4 else 1

        for i in range(len(tokens) - n + 1):
            if any(used[i : i + n]):
                continue
            win = cores[i : i + n]
            if any(not w for w in win):
                continue
            score, anchors, p_scores = _phrase_similarity(win, t_words)
            min_syl = 0.33 if n == 3 else 0.25
            if score >= min_score and anchors >= min_anchors and min(p_scores) >= min_syl:
                orig_span = " ".join(win)
                if orig_span.lower() != canon.lower():
                    cores[i : i + n] = t_words
                    replacements.append(f"{orig_span} -> {canon}")
                for k in range(i, i + n):
                    used[k] = True

    rebuilt = " ".join(f"{prefixes[i]}{cores[i]}{suffixes[i]}" for i in range(len(tokens)))
    return rebuilt, replacements
