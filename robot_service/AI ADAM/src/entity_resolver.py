"""Unified Canonical Entity & Relation Resolver (`QueryNormalizer`, `EntityResolver`, `FactAssembler`).

Provides a single deterministic (< 1 ms) in-memory normalization, entity matching,
and relational fact assembly layer for AI ADAM's Q&A (`db_tools`, `retrieval`,
`entity_memory`) and physical navigation (`room_registry`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import os
import re
import sqlite3
import threading
import unicodedata
from typing import Literal

from src import config


QuerySlot = Literal["ask_who", "ask_where", "ask_func", "ask_contact", "list", "guide", "free_qa"]
RoomCategoryHint = Literal["head_office", "dept_office", "lab", "admin_office", "any"]
MatchStatus = Literal["EXACT", "NEAR", "AMBIGUOUS", "NONE"]

_ROOM_CODE_RE = re.compile(r"\b([XV]\d{2}\.\d{2}[A-Z]?)\b", re.IGNORECASE)
_SPOKEN_ROOM_CODE_RE = re.compile(
    r"\b(?:x|ich|it|kich|muc dich)\s*(?:khong\s*|0)?([23])\s*(?:[\.\-\s]|cham\s*)?0?(\d{1,2})\s*([ab])?\b",
    re.IGNORECASE,
)

# Stopwords excluded from entity identity scoring (prevents "ai" -> "AI").
# Domain words ("do" in "đo lường", "may" in "thiết kế máy", "nha" in "nhà máy",
# "nam"/"minh"/"dung" in names/Smart Factory, "khoa"/"truong" in Dean)
# are intentionally NOT in this global stopword set.
ENTITY_STOP_WORDS: frozenset[str] = frozenset(
    {
        "ai",
        "la",
        "gi",
        "nao",
        "o",
        "dau",
        "tai",
        "sao",
        "nhu",
        "the",
        "bao",
        "nhieu",
        "ban",
        "em",
        "anh",
        "toi",
        "chung",
        "ta",
        "ad",
        "adam",
        "oi",
        "nhe",
        "a",
        "ạ",
        "da",
        "vang",
        "cho",
        "hoi",
        "xin",
        "vui",
        "long",
        "biet",
        "hay",
        "dan",
        "dua",
        "duong",
        "den",
        "di",
        "qua",
        "sang",
        "vao",
        "ra",
        "len",
        "xuong",
        "gap",
        "tim",
        "can",
        "muon",
        "phu",
        "trach",
        "quan",
        "ly",
        "cua",
        "thuoc",
        "trong",
        "ngoai",
        "voi",
        "va",
        "hoac",
        "nhung",
        "cac",
        "mot",
        "nay",
        "kia",
        "ay",
        "iuh",
    }
)

# Generic room prefix tokens that indicate a room query but do not uniquely identify which room
GENERIC_ROOM_PREFIX_TOKENS: frozenset[str] = frozenset(
    {
        "phong",
        "van",
        "ptn",
        "pth",
        "thi",
        "nghiem",
        "thuc",
        "hanh",
        "xuong",
        "lab",
        "khu",
        "nha",
        "tang",
        "lau",
    }
)

# Only convert spoken numbers 1-4 right after "cnc"/"lau"/"tang" and never when followed by
# compound syllables ("tự động", "tự do", "tự nhiên", etc.). "tu" and "nam" are excluded
# to prevent corrupting "tự động hóa" or "hành lang nam".
_VI_NUMBER_AFTER_ROOM_NOUN_RE = re.compile(
    r"\b(cnc|lau|tang)\s+(mot|hai|ba|bon)\b(?!\s+(?:dong|do|nhien|chon|lap|tri))"
)
_VI_WORD_TO_DIGIT = {
    "mot": "1",
    "hai": "2",
    "ba": "3",
    "bon": "4",
}

_PRONOUN_MINH_COLLOCATION_RE = re.compile(
    r"\b(?:(dan|dua|chi|cho|voi|giup|dum|ho)\s+minh|minh\s+(muon|can|hoi|tim|di|den|toi))\b"
)
_GUIDE_VERB_RE = re.compile(
    r"(?<!huong\s)\bdan\b|\b(?:dua|chi\s+duong|di\s+den|di\s+toi|toi\s+phong|den\s+phong)\b"
)
_ABBREV_DEGREE_RE = re.compile(r"^[A-ZĐ]+(?:\.[A-ZĐ]+)*\.?$")


@dataclass(frozen=True)
class NormalizedQuery:
    raw: str
    folded: str
    tokens: tuple[str, ...]
    content_tokens: tuple[str, ...]
    slot: QuerySlot
    room_category_hint: RoomCategoryHint
    room_codes: tuple[str, ...]


@dataclass
class EntityResolutionResult:
    status: MatchStatus
    primary: dict | None = None
    candidates: list[dict] = field(default_factory=list)
    near_reason: str = ""
    score: float = 0.0

    @property
    def is_confident_match(self) -> bool:
        """True only for EXACT matches or relational dept_office -> head_office matches.
        Excludes partial token overlap (`token_near_match`) from being asserted as fact.
        """
        return self.status == "EXACT" or (
            self.status == "NEAR" and self.near_reason == "dept_office_to_head_office"
        )


class QueryNormalizer:
    """Deterministic Vietnamese query normalizer & intent slot extractor."""

    @staticmethod
    def fold_text(text: str | None) -> str:
        raw = unicodedata.normalize("NFC", text or "").strip()
        if not raw:
            return ""
        nfd = unicodedata.normalize("NFD", raw)
        stripped = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
        folded = stripped.replace("đ", "d").replace("Đ", "D").lower()
        # Preserve room codes like x03.06 while splitting glued alphanumerics like CNC2 -> cnc 2, 3D -> 3 d
        folded = re.sub(
            r"(?<![xv]\d)(?<=[a-z])(?=\d)|(?<!\b[xv]\d\d\.\d)(?<!\b[xv]\d\.\d)(?<=\d)(?=[a-z])",
            " ",
            folded,
        )
        folded = re.sub(r"[^a-z0-9\.]+", " ", folded)
        folded = re.sub(r"\s+", " ", folded).strip()
        folded = _VI_NUMBER_AFTER_ROOM_NOUN_RE.sub(
            lambda m: f"{m.group(1)} {_VI_WORD_TO_DIGIT[m.group(2)]}",
            folded,
        )
        return folded

    @classmethod
    def extract_room_codes(cls, text: str | None) -> tuple[str, ...]:
        raw = text or ""
        codes: list[str] = []
        for m in _ROOM_CODE_RE.finditer(raw):
            code = m.group(1).upper()
            if code not in codes:
                codes.append(code)
        folded = cls.fold_text(raw)
        # Chuẩn hóa các số đọc rời rạc thường gặp trong mã phòng
        folded = re.sub(r'\bkhong\s+ba\b', '03', folded)
        folded = re.sub(r'\bkhong\s+hai\b', '02', folded)
        folded = re.sub(r'\bcham\s+mot\b', '.01', folded)
        folded = re.sub(r'\bcham\s+hai\b', '.02', folded)
        folded = re.sub(r'\bcham\s+ba\b', '.03', folded)
        folded = re.sub(r'\bcham\s+bon\b', '.04', folded)
        folded = re.sub(r'\bcham\s+nam\b', '.05', folded)
        folded = re.sub(r'\bcham\s+sau\b', '.06', folded)
        folded = re.sub(r'\bcham\s+bay\b', '.07', folded)
        folded = re.sub(r'\bcham\s+tam\b', '.08', folded)
        folded = re.sub(r'\bcham\s+chin\b', '.09', folded)
        folded = re.sub(r'\bcham\s+muoi\b', '.10', folded)
        for m in _SPOKEN_ROOM_CODE_RE.finditer(folded):
            floor_d = int(m.group(1))
            room_d = int(m.group(2))
            suffix = (m.group(3) or "").upper()
            code = f"X0{floor_d}.{room_d:02d}{suffix}"
            if code not in codes:
                codes.append(code)
        return tuple(codes)

    @staticmethod
    def detect_slot(folded: str) -> QuerySlot:
        padded = f" {folded} "
        list_patterns = (
            " nhung phong nao",
            " cac phong ",
            " danh sach phong",
            " co phong nao",
            " gom nhung phong",
            " co may phong",
            " bao nhieu phong",
        )
        if any(p in padded for p in list_patterns):
            return "list"

        who_patterns = (
            " ai phu trach ",
            " ai la phu trach ",
            " do ai phu trach ",
            " ai quan ly ",
            " do ai quan ly ",
            " ai dung dau ",
            " nguoi phu trach ",
            " thay co nao phu trach ",
            " giang vien phu trach ",
            " ai la truong ",
            " truong bo mon ",
            " truong phong ",
            " truong khoa ",
            " pho truong khoa ",
            " don vi nao ",
            " don vi quan ly ",
            " thuoc su quan ly ",
        )
        if any(p in padded for p in who_patterns) or (
            (" ai " in padded or " thay nao " in padded or " co nao " in padded)
            and any(k in padded for k in (" phu trach ", " quan ly ", " dung dau ", " truong "))
        ):
            return "ask_who"
        if " la ai" in padded or "ai la " in padded:
            return "ask_who"

        if _GUIDE_VERB_RE.search(folded):
            return "guide"

        contact_patterns = (" email ", " thu dien tu ", " so dien thoai ", " sdt ", " lien he ")
        if any(p in padded for p in contact_patterns):
            return "ask_contact"

        func_patterns = (
            " chuc nang ",
            " dung de lam gi ",
            " lam gi ",
            " hoc mon gi ",
            " thuc hanh gi ",
            " thuc hanh ",
            " noi dung gi ",
            " phuc vu ",
            " ho tro ",
            " gia cong ",
            " do luong ",
            " kiem tra ",
            " thi nghiem ",
            " co thiet bi gi ",
            " thiet bi nao ",
            " nghien cuu gi ",
            " tiep nhan ",
            " giai quyet ",
            " don tu ",
            " hoc vu ",
            " nop don ",
            " hoan thi ",
            " cuu xet ",
            " giay to ",
            " cap giay to ",
            " lich hoc ",
            " lich thi ",
            " giai dap ",
            " xu ly ",
        )
        if any(p in padded for p in func_patterns):
            return "ask_func"

        where_patterns = (
            " o dau",
            " nam o dau",
            " tang may",
            " lau may",
            " nha nao",
            " toa nao",
            " phong nao",
            " o phong nao",
            " vi tri ",
            " cho nao",
        )
        if any(p in padded for p in where_patterns):
            return "ask_where"

        return "free_qa"

    @staticmethod
    def detect_room_category_hint(folded: str) -> RoomCategoryHint:
        padded = f" {folded} "
        if any(
            k in padded
            for k in (
                " phong thi nghiem ",
                " ptn ",
                " phong thuc hanh ",
                " pth ",
                " xuong ",
                " lab ",
            )
        ):
            return "lab"
        if any(k in padded for k in (" giao vu ", " van phong khoa ")):
            return "admin_office"
        if any(
            k in padded
            for k in (
                " truong bo mon ",
                " truong khoa ",
                " pho truong khoa ",
                " chu nhiem bo mon ",
            )
        ):
            return "head_office"
        if any(k in padded for k in (" phong bo mon ", " van phong bo mon ", " bo mon ")):
            return "dept_office"
        return "any"

    @classmethod
    def normalize(cls, query: str | None) -> NormalizedQuery:
        raw = (query or "").strip()
        folded = cls.fold_text(raw)
        raw_tokens = [t.strip(".") for t in folded.split() if t.strip(".")]

        # Strip first-person pronoun "minh" only when used in a pronoun collocation ("dẫn mình", "cho mình"),
        # never when part of "Nhà máy Thông minh" or "Đặng Hoàng Minh".
        strip_pronoun_minh = bool(_PRONOUN_MINH_COLLOCATION_RE.search(folded)) and (
            "thong minh" not in folded and "hoang minh" not in folded
        )

        content_tokens = [
            t
            for t in raw_tokens
            if t not in ENTITY_STOP_WORDS
            and not (strip_pronoun_minh and t == "minh")
            and (len(t) >= 2 or t.isdigit() or t in {"a", "b"})
        ]
        return NormalizedQuery(
            raw=raw,
            folded=folded,
            tokens=tuple(raw_tokens),
            content_tokens=tuple(content_tokens),
            slot=cls.detect_slot(folded),
            room_category_hint=cls.detect_room_category_hint(folded),
            room_codes=cls.extract_room_codes(raw),
        )


def expand_room_prefix_variants(folded_phrase: str) -> list[str]:
    """Expand `ptn` <-> `phong thi nghiem` and `pth` <-> `phong thuc hanh` generically."""
    if not folded_phrase:
        return []
    out = [folded_phrase]
    tokens = folded_phrase.split()
    if not tokens:
        return out
    head = tokens[0]
    tail = " ".join(tokens[1:])
    if head == "ptn" and tail:
        for prefix in ("phong thi nghiem", "thi nghiem", "phong"):
            cand = f"{prefix} {tail}"
            if cand not in out:
                out.append(cand)
    elif head == "pth" and tail:
        for prefix in ("phong thuc hanh", "thuc hanh", "phong"):
            cand = f"{prefix} {tail}"
            if cand not in out:
                out.append(cand)
    elif head == "p" and tail:
        cand = f"phong {tail}"
        if cand not in out:
            out.append(cand)
    elif folded_phrase.startswith("bo mon ") and len(tokens) >= 3:
        tail_bm = " ".join(tokens[2:])
        for prefix in ("phong", "phong bo mon", "van phong bo mon"):
            cand = f"{prefix} {tail_bm}"
            if cand not in out:
                out.append(cand)
    return out


def _classify_room_role(ma_phong: str, ten_vi_folded: str) -> str:
    if "giao vu" in ten_vi_folded or "van phong khoa" in ten_vi_folded:
        return "admin_office"
    if any(
        k in ten_vi_folded
        for k in ("truong khoa", "pho truong khoa", "truong bo mon", "phong bo mon")
    ):
        return "head_office"
    return "lab"


def _infer_department_keys(text_folded: str) -> set[str]:
    keys: set[str] = set()
    if "co dien tu" in text_folded:
        keys.add("co_dien_tu")
    if "co so thiet ke may" in text_folded or "thiet ke may" in text_folded:
        keys.add("co_so_thiet_ke_may")
    if "che tao may" in text_folded:
        keys.add("che_tao_may")
    if "nhiet lanh" in text_folded or "ky thuat nhiet" in text_folded:
        keys.add("nhiet_lanh")
    return keys


def _infer_department_key(text_folded: str) -> str:
    for key in ("co_dien_tu", "co_so_thiet_ke_may", "che_tao_may", "nhiet_lanh"):
        if key in _infer_department_keys(text_folded):
            return key
    return ""


class EntityResolver:
    """In-memory canonical entity & relational resolver over `khoa_co_khi.db`."""

    def __init__(self, db_path: str | None = None):
        self.db_path = os.path.abspath(
            db_path or os.getenv("SQLITE_DB_PATH") or config.SQLITE_DB_PATH
        )
        self._lock = threading.Lock()
        self._loaded_mtime: float = -1.0
        self._rooms: list[dict] = []
        self._rooms_by_code: dict[str, dict] = {}
        self._staff: list[dict] = []
        self._departments: list[dict] = []

    def _ensure_loaded(self) -> None:
        if not os.path.exists(self.db_path):
            return
        mtime = os.path.getmtime(self.db_path)
        if self._rooms and mtime == self._loaded_mtime:
            return

        with self._lock:
            if not os.path.exists(self.db_path):
                return
            mtime = os.path.getmtime(self.db_path)
            if self._rooms and mtime == self._loaded_mtime:
                return

            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            try:
                rooms_raw = [
                    dict(r)
                    for r in conn.execute(
                        """SELECT * FROM phong_ban
                           WHERE COALESCE(review_status, 'APPROVED') = 'APPROVED'
                             AND COALESCE(is_verified, 1) = 1
                           ORDER BY id ASC"""
                    ).fetchall()
                ]
                staff_raw = [
                    dict(r)
                    for r in conn.execute(
                        """SELECT * FROM nhan_su
                           WHERE COALESCE(review_status, 'APPROVED') = 'APPROVED'
                             AND COALESCE(is_verified, 1) = 1
                           ORDER BY id ASC"""
                    ).fetchall()
                ]
                try:
                    depts_raw = [dict(r) for r in conn.execute("SELECT * FROM bo_mon").fetchall()]
                except sqlite3.OperationalError:
                    depts_raw = []
            finally:
                conn.close()

            # Index staff ONLY by direct room assignment (phong_ban_id or room code in phong_lam_viec).
            # Never assign a department head to a lab room unless SQLite explicitly links them to that room!
            staff_by_room_id: dict[int, list[dict]] = {}
            staff_by_room_code: dict[str, list[dict]] = {}

            for s in staff_raw:
                s_copy = dict(s)
                s_copy["ho_ten_folded"] = QueryNormalizer.fold_text(s.get("ho_ten", ""))
                s_copy["chuc_vu_folded"] = QueryNormalizer.fold_text(s.get("chuc_vu", ""))
                s_copy["bo_mon_folded"] = QueryNormalizer.fold_text(s.get("bo_mon", ""))
                s_copy["dept_key"] = _infer_department_key(s_copy["bo_mon_folded"])

                pb_id = s.get("phong_ban_id")
                if pb_id is not None:
                    staff_by_room_id.setdefault(int(pb_id), []).append(s_copy)

                for code in QueryNormalizer.extract_room_codes(s.get("phong_lam_viec", "")):
                    staff_by_room_code.setdefault(code.upper(), []).append(s_copy)

            enriched_rooms: list[dict] = []
            rooms_by_code: dict[str, dict] = {}
            for r in rooms_raw:
                room = dict(r)
                code = (room.get("ma_phong") or "").strip().upper()
                name_folded = QueryNormalizer.fold_text(room.get("ten_tieng_viet", ""))
                en_folded = QueryNormalizer.fold_text(room.get("ten_tieng_anh", ""))
                raw_aliases = [a.strip() for a in (room.get("aliases") or "").split(",") if a.strip()]

                alias_phrases: list[str] = []
                for variant in expand_room_prefix_variants(name_folded)[1:]:
                    if variant not in alias_phrases:
                        alias_phrases.append(variant)
                for raw_a in raw_aliases:
                    folded_a = QueryNormalizer.fold_text(raw_a)
                    for variant in expand_room_prefix_variants(folded_a):
                        if variant and variant not in alias_phrases:
                            alias_phrases.append(variant)

                room_role = _classify_room_role(code, name_folded)
                dept_text = f"{name_folded} {QueryNormalizer.fold_text(room.get('nguoi_phu_trach', ''))}"
                dept_keys = _infer_department_keys(dept_text)
                dept_key = _infer_department_key(dept_text)

                # Collect linked staff strictly from direct room assignment (zero hallucination)
                linked_staff: list[dict] = []
                seen_staff_ids: set[int] = set()
                for candidate in (
                    staff_by_room_id.get(int(room["id"]), [])
                    + staff_by_room_code.get(code, [])
                ):
                    sid = int(candidate["id"])
                    if sid not in seen_staff_ids:
                        seen_staff_ids.add(sid)
                        linked_staff.append(candidate)

                name_tokens = set(name_folded.split())
                alias_token_sets = [set(a.split()) for a in alias_phrases]
                room_digits = {t for t in name_tokens if t.isdigit()}
                room_letter_suffix = code[-1].lower() if code and code[-1] in ("A", "B") else ""

                room["ma_phong"] = code
                room["name_folded"] = name_folded
                room["en_folded"] = en_folded
                room["alias_phrases"] = alias_phrases
                room["name_tokens"] = name_tokens
                room["alias_token_sets"] = alias_token_sets
                room["room_digits"] = room_digits
                room["room_letter_suffix"] = room_letter_suffix
                room["room_role"] = room_role
                room["dept_key"] = dept_key
                room["dept_keys"] = dept_keys
                room["head_staff"] = linked_staff

                enriched_rooms.append(room)
                if code:
                    rooms_by_code[code] = room

            # Only enforce `room_digits` on rooms that actually share their non-digit name stem
            # with a sibling numbered room (e.g. "PTH. CNC 1" and "PTH. CNC 2").
            # Singleton labs with a number in their title ("P. Khí Nén - Thủy Lực 1", "PTN. IN 3D/EDM")
            # must NOT downgrade unnumbered queries ("phòng khí nén", "edm") to NEAR.
            stem_counts: dict[tuple[str, ...], int] = {}
            for room in enriched_rooms:
                if room["room_digits"]:
                    stem = tuple(
                        sorted(room["name_tokens"] - room["room_digits"] - GENERIC_ROOM_PREFIX_TOKENS)
                    )
                    if stem:
                        stem_counts[stem] = stem_counts.get(stem, 0) + 1
            for room in enriched_rooms:
                if room["room_digits"]:
                    stem = tuple(
                        sorted(room["name_tokens"] - room["room_digits"] - GENERIC_ROOM_PREFIX_TOKENS)
                    )
                    if stem_counts.get(stem, 0) < 2:
                        room["room_digits"] = set()

            self._rooms = enriched_rooms
            self._rooms_by_code = rooms_by_code
            self._staff = staff_raw
            self._departments = depts_raw
            self._loaded_mtime = mtime

    def resolve_room(self, query: str | NormalizedQuery) -> EntityResolutionResult:
        """Resolve a user query to a room strictly using Code > Canonical Name > Aliases
        and Relational Near-Entity Fallback (`head_office > lab`).
        """
        self._ensure_loaded()
        nq = query if isinstance(query, NormalizedQuery) else QueryNormalizer.normalize(query)
        if not nq.folded:
            return EntityResolutionResult(status="NONE")

        # 1. Explicit room code match (e.g., X03.06, X03.11, X02.02)
        if nq.room_codes:
            matched_rooms = [
                self._rooms_by_code[c] for c in nq.room_codes if c in self._rooms_by_code
            ]
            if len(matched_rooms) == 1:
                return EntityResolutionResult(
                    status="EXACT",
                    primary=matched_rooms[0],
                    candidates=matched_rooms,
                    score=100.0,
                )
            if len(matched_rooms) > 1:
                return EntityResolutionResult(
                    status="AMBIGUOUS",
                    primary=matched_rooms[0],
                    candidates=matched_rooms,
                    score=100.0,
                )

        q_folded = nq.folded
        q_content = set(nq.content_tokens)
        q_specific = q_content - GENERIC_ROOM_PREFIX_TOKENS
        q_digits = {t for t in q_specific if t.isdigit()}
        q_dept_key = _infer_department_key(q_folded)

        # 1b. Department multi-room list query ("bộ môn cơ điện tử có những phòng nào?")
        if nq.slot == "list" and q_dept_key:
            dept_rooms = [
                r
                for r in self._rooms
                if q_dept_key in r.get("dept_keys", set())
                and (nq.room_category_hint != "lab" or r["room_role"] == "lab")
            ]
            if dept_rooms:
                return EntityResolutionResult(
                    status="AMBIGUOUS" if len(dept_rooms) > 1 else "EXACT",
                    primary=dept_rooms[0],
                    candidates=dept_rooms,
                    score=90.0,
                )

        # 2. Relational Near-Entity check for department office queries
        # Example: "ai phụ trách phòng bộ môn cơ điện tử?" -> dept_key="co_dien_tu", hint="dept_office"
        if q_dept_key and nq.room_category_hint in ("dept_office", "head_office"):
            dept_offices = [
                r
                for r in self._rooms
                if q_dept_key in r.get("dept_keys", set()) and r["room_role"] == "head_office"
            ]
            if len(dept_offices) == 1:
                target = dept_offices[0]
                is_exact_name = target["name_folded"] in q_folded
                return EntityResolutionResult(
                    status="EXACT" if is_exact_name else "NEAR",
                    primary=target,
                    candidates=[target],
                    near_reason="" if is_exact_name else "dept_office_to_head_office",
                    score=95.0,
                )

        # Detect explicit A/B letter disambiguator ("phó trưởng khoa A" vs "phó trưởng khoa B")
        # Must check `nq.raw` so Vietnamese polite particle "ạ" (which folds to "a") is NEVER treated as suffix A!
        letter_m = re.search(r"(?<!\w)(?:khoa|phòng|phong)\s+([ab])(?!\w)", nq.raw.lower())
        q_letter_suffix = letter_m.group(1) if letter_m else ""
        asks_vice_dean = "pho truong khoa" in q_folded or "pho khoa" in q_folded

        # 3. Canonical Name & Alias Scoring (NEVER using `chuc_nang` free-text description!)
        scored: list[tuple[float, str, dict]] = []
        for room in self._rooms:
            # When user explicitly asks for a lab ("phòng thí nghiệm", "PTN", "phòng thực hành", "xưởng"),
            # never return an administrative/head office like X03.06 or X03.01A.
            if nq.room_category_hint == "lab" and room["room_role"] in ("head_office", "admin_office"):
                continue

            # Disqualify Dean office (X03.01B) when query asks specifically for Vice Dean ("Phó Trưởng khoa")
            if asks_vice_dean and "truong khoa" in room["name_folded"] and "pho truong" not in room["name_folded"]:
                continue

            # Disqualify mismatched A/B suffix when user explicitly specifies A or B
            r_suffix = room.get("room_letter_suffix", "")
            if q_letter_suffix and r_suffix and r_suffix != q_letter_suffix:
                continue

            # Numbered lab guard: if room has a distinguishing number (e.g. CNC 1 vs CNC 2)
            # and query specifies a DIFFERENT number, disqualify this room immediately.
            r_digits = room["room_digits"]
            if r_digits and q_digits and not (r_digits & q_digits):
                continue

            best_room_score = 0.0
            match_kind = "EXACT"

            phrases = [room["name_folded"]]
            if room["en_folded"]:
                phrases.append(room["en_folded"])
            phrases.extend(room["alias_phrases"])

            for idx, phrase in enumerate(phrases):
                if not phrase:
                    continue
                # Guard against "ạ" -> "a" false match on "pho truong khoa a" / "pho khoa a"
                if phrase in ("pho truong khoa a", "pho khoa a", "pho truong khoa b", "pho khoa b"):
                    if not q_letter_suffix or not phrase.endswith(f" {q_letter_suffix}"):
                        continue
                p_tokens = set(phrase.split())
                p_specific = p_tokens - GENERIC_ROOM_PREFIX_TOKENS
                if not p_specific:
                    continue

                # Phrase substring match on word boundaries
                if re.search(rf"\b{re.escape(phrase)}\b", q_folded):
                    if r_digits and not (p_tokens & r_digits) and not (q_digits & r_digits):
                        score = 60.0
                        kind = "NEAR"
                    else:
                        base = 92.0 if idx == 0 else 86.0
                        score = base + min(8.0, len(p_specific) * 1.5)
                        kind = "EXACT"
                    if score > best_room_score:
                        best_room_score = score
                        match_kind = kind

                # Token-set coverage match on specific tokens (e.g., {"cnc", "2"} subset of q_specific)
                overlap = p_specific & q_specific
                if overlap:
                    coverage = len(overlap) / len(p_specific)
                    if coverage == 1.0:
                        if r_digits and not (overlap & r_digits) and not (q_digits & r_digits):
                            score = 60.0
                            kind = "NEAR"
                        else:
                            base = 88.0 if idx == 0 else 82.0
                            score = base + len(overlap) * 2.0
                            kind = "EXACT"
                        if score > best_room_score:
                            best_room_score = score
                            match_kind = kind
                    elif r_digits and not q_digits:
                        # Unnumbered query matching a numbered room (e.g. "phòng CNC ở đâu?" -> CNC 1 & CNC 2)
                        non_digit_specific = p_specific - r_digits
                        if non_digit_specific and non_digit_specific <= q_specific:
                            score = 60.0
                            if score > best_room_score:
                                best_room_score = score
                                match_kind = "NEAR"
                    elif len(overlap) >= 2 and coverage >= 0.66:
                        score = 55.0 + coverage * 15.0
                        if score > best_room_score:
                            best_room_score = score
                            match_kind = "NEAR"

            # Category preference boost (head_office > lab when user asks for office/head; lab > office when asking PTN/PTH)
            if best_room_score > 0:
                if nq.room_category_hint in ("dept_office", "head_office"):
                    if room["room_role"] == "head_office":
                        best_room_score += 6.0
                    elif room["room_role"] == "lab":
                        best_room_score -= 10.0
                elif nq.room_category_hint == "lab" and room["room_role"] == "lab":
                    best_room_score += 4.0

                scored.append((best_room_score, match_kind, room))

        if not scored:
            return EntityResolutionResult(status="NONE")

        scored.sort(key=lambda item: item[0], reverse=True)
        top_score, top_kind, top_room = scored[0]

        if top_score < 45.0:
            return EntityResolutionResult(status="NONE")

        # Check for ambiguity (e.g., "phòng phó trưởng khoa" -> X03.02A & X03.02B; "phòng CNC" -> X03.09 & X03.11)
        close_ties = [
            r for s, _, r in scored if abs(s - top_score) <= 2.5 and s >= 45.0
        ]
        if len(close_ties) > 1:
            return EntityResolutionResult(
                status="AMBIGUOUS",
                primary=top_room,
                candidates=close_ties,
                score=top_score,
            )

        status: MatchStatus = "EXACT" if top_score >= 78.0 and top_kind == "EXACT" else "NEAR"
        return EntityResolutionResult(
            status=status,
            primary=top_room,
            candidates=[r for _, _, r in scored[:3]],
            near_reason="token_near_match" if status == "NEAR" else "",
            score=top_score,
        )


class FactAssembler:
    """Slot-aware relational fact formatter for resolved rooms and staff."""

    @staticmethod
    def format_person_display(person: dict) -> str:
        degree = (person.get("hoc_ham_hoc_vi") or "").strip()
        name = (person.get("ho_ten") or "").strip()
        role = (person.get("chuc_vu") or "").strip()
        if degree:
            sep = ". " if _ABBREV_DEGREE_RE.match(degree) and not degree.endswith(".") else " "
            full_name = f"{degree}{sep}{name}".replace(".. ", ". ")
        else:
            full_name = name
        if role:
            return f"{full_name} ({role})"
        return full_name

    @classmethod
    def format_room_answer(
        cls,
        resolution: EntityResolutionResult,
        query: str | NormalizedQuery,
    ) -> str:
        if resolution.status == "NONE" or not resolution.primary:
            return ""
        if resolution.status == "NEAR" and resolution.near_reason != "dept_office_to_head_office":
            return ""
        nq = query if isinstance(query, NormalizedQuery) else QueryNormalizer.normalize(query)

        if (resolution.status == "AMBIGUOUS" or nq.slot == "list") and len(resolution.candidates) > 1:
            parts = [
                f"{r['ma_phong']} ({r['ten_tieng_viet']} - {r.get('toa_nha', 'Nhà X')}, {r.get('tang', 'Lầu 3')})"
                for r in resolution.candidates[:6]
            ]
            return f"Dạ, tại Khoa Cơ khí có các phòng liên quan gồm: {'; '.join(parts)} ạ."

        room = resolution.primary
        code = room.get("ma_phong", "")
        name = room.get("ten_tieng_viet", "")
        building = room.get("toa_nha") or "Nhà X"
        floor = room.get("tang") or "Lầu 3"
        func = (room.get("chuc_nang") or "").strip().rstrip(".")
        unit_in_charge = (room.get("nguoi_phu_trach") or "").strip().rstrip(".")
        head_staff = room.get("head_staff") or []

        staff_str = ""
        if head_staff:
            staff_str = ", ".join(cls.format_person_display(s) for s in head_staff[:2])

        # Slot 0: Asking ENGLISH NAME
        en_name = room.get("ten_tieng_anh") or ""
        if en_name and any(k in nq.folded for k in ("tieng anh", "english")):
            return f"Dạ, tên tiếng Anh của Phòng {code} - {name} ({building}, {floor}) là {en_name} ạ."

        # Slot 1: Asking WHO is in charge ("ai phụ trách...", "do ai quản lý...", "gặp ai", "liên hệ ai")
        if nq.slot == "ask_who" or any(k in nq.folded for k in ("gap ai", "lien he ai", "nguoi phu trach", "chuyen vien giao vu")):
            who_display = (
                f"{unit_in_charge} ({staff_str})"
                if (unit_in_charge and staff_str and unit_in_charge.lower() not in staff_str.lower())
                else (staff_str or unit_in_charge)
            )
            if who_display:
                if resolution.status == "NEAR" and resolution.near_reason == "dept_office_to_head_office":
                    return (
                        f"Dạ, phòng làm việc của bộ môn là {name} tại phòng {code} ({building}, {floor}), "
                        f"do {who_display} phụ trách ạ."
                    )
                return (
                    f"Dạ, Phòng {code} - {name} ({building}, {floor}) "
                    f"do {who_display} phụ trách ạ."
                )

        # Slot 2: Asking FUNCTION / EQUIPMENT / PROCEDURES ("chức năng...", "thực hành gì...", "tiếp nhận...", "thủ tục...")
        if (nq.slot == "ask_func" or any(k in nq.folded for k in (
            "chuc nang", "tiep nhan", "giai quyet", "don tu", "hoc vu", "giay to",
            "lich hoc", "lich thi", "ho so", "nop don", "cuu xet", "hoan thi"
        ))) and func:
            in_charge_display = (
                f"{unit_in_charge} ({staff_str})"
                if (unit_in_charge and staff_str and unit_in_charge.lower() not in staff_str.lower())
                else (staff_str or unit_in_charge)
            )
            in_charge_tail = f" Phòng do {in_charge_display} phụ trách ạ." if in_charge_display else " ạ."
            return f"Dạ, Phòng {code} - {name} ({building}, {floor}) có chức năng: {func}.{in_charge_tail}"

        # Slot 3: Default / Asking WHERE ("ở đâu...", general room lookup)
        details = f"Dạ, Phòng {code} - {name} nằm tại {building}, {floor}"
        who_display = (
            f"{unit_in_charge} ({staff_str})"
            if (unit_in_charge and staff_str and unit_in_charge.lower() not in staff_str.lower())
            else (staff_str or unit_in_charge)
        )
        if who_display:
            details += f", do {who_display} phụ trách"
        return details + " ạ."


_RESOLVER_CACHE: dict[str, EntityResolver] = {}
_CACHE_LOCK = threading.Lock()


def get_entity_resolver(db_path: str | None = None) -> EntityResolver:
    target = os.path.abspath(db_path or os.getenv("SQLITE_DB_PATH") or config.SQLITE_DB_PATH)
    with _CACHE_LOCK:
        resolver = _RESOLVER_CACHE.get(target)
        if resolver is None:
            resolver = EntityResolver(target)
            _RESOLVER_CACHE[target] = resolver
        return resolver
