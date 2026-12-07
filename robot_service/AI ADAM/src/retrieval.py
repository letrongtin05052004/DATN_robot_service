"""Hybrid retrieval (SQLite FTS5/BM25 + Chroma) và kiểm tra grounding."""

from __future__ import annotations

import os
import re
import sqlite3
from dataclasses import dataclass, field
from typing import Iterable

from src import config
from src.database_schema import ensure_schema, normalize_search_text


_STOP_WORDS = {
    "ai", "anh", "ban", "biet", "chi", "cho", "cua", "dan", "dau", "de", "den", "di", "em", "gi",
    "hanh", "hay", "hoi", "hop", "khoa", "la", "mai", "minh", "mot", "nao", "ngay", "nhung",
    "noi", "o", "phu", "the", "theo", "thoi", "thong", "thuc", "tin", "toi", "trach", "va",
    "vao", "ve",
}


@dataclass(frozen=True)
class SourceReference:
    source_type: str
    source_url: str
    entity_type: str
    entity_id: str
    title: str
    updated_at: str = ""
    review_status: str = "APPROVED"
    is_verified: bool = True
    published_at: str = ""
    fetched_at: str = ""
    content_hash: str = ""
    document_id: str = ""
    version_id: str = ""

    @property
    def key(self) -> str:
        return f"{self.entity_type}:{self.entity_id}"


@dataclass
class RetrievedItem:
    content: str
    source: SourceReference
    score: float
    channels: set[str] = field(default_factory=set)


@dataclass(frozen=True)
class GuardDecision:
    allowed: bool
    reason: str


class RetrievalGuard:
    """Chỉ cho phép nguồn đã được duyệt và xác minh đi vào context."""

    APPROVED_STATUSES = frozenset({"APPROVED"})

    def check_source(self, source: SourceReference) -> GuardDecision:
        status = (source.review_status or "").strip().upper()
        if status not in self.APPROVED_STATUSES:
            return GuardDecision(False, f"review_status={status or 'MISSING'}")
        if not source.is_verified:
            return GuardDecision(False, "source_not_verified")
        if not source.source_url or not source.source_type:
            return GuardDecision(False, "missing_source_metadata")
        return GuardDecision(True, "approved_verified_source")

    def filter_items(self, items: Iterable[RetrievedItem]) -> list[RetrievedItem]:
        return [item for item in items if self.check_source(item.source).allowed]


@dataclass
class RetrievalResult:
    query: str
    intent: str
    items: list[RetrievedItem] = field(default_factory=list)
    accepted: bool = False
    reason: str = ""

    @property
    def sources(self) -> list[SourceReference]:
        return [item.source for item in self.items]

    def as_context(self, max_chars: int | None = None) -> str:
        if not self.accepted or not self.items:
            return "Không có thông tin phù hợp trong cơ sở dữ liệu."
        budget = max_chars or config.RETRIEVAL_CONTEXT_MAX_CHARS
        chunks: list[str] = []
        used = 0
        for index, item in enumerate(self.items, 1):
            extra = ""
            if item.source.document_id:
                extra = f"; doc_id={item.source.document_id}; ver_id={item.source.version_id}; hash={item.source.content_hash}"
            header = (
                f"[NGUỒN S{index}] type={item.source.source_type}; "
                f"entity={item.source.entity_type}:{item.source.entity_id}; "
                f"title={item.source.title}; url={item.source.source_url}; "
                f"updated_at={item.source.updated_at}; verified={str(item.source.is_verified).lower()}{extra}"
            )
            chunk = f"{header}\n{item.content}"
            remaining = budget - used
            if remaining <= 0:
                break
            if len(chunk) > remaining:
                chunk = chunk[:remaining].rsplit(" ", 1)[0]
            chunks.append(chunk)
            used += len(chunk) + 6
        return "\n\n---\n\n".join(chunks)


_CONTACT_ACTION_VERBS = (
    "gui email", "gửi email", "gui mail", "gửi mail", "email cho",
    "email toi", "email tới", "email den", "email đến", "email ve", "email về",
    "nhan email", "nhận email", "doc email", "đọc email", "luu email", "lưu email",
    "forward email", "chuyen email", "chuyển email",
)

_CONTACT_REFERENT_TERMS = (
    "cua ai", "của ai", "cua thay", "của thầy", "cua co", "của cô",
    "cua giang vien", "của giảng viên", "cua truong", "của trưởng",
    "cua pho", "của phó", "cua giao vu", "của giáo vụ",
    "truong khoa", "trưởng khoa", "pho khoa", "phó khoa",
    "truong bo mon", "trưởng bộ môn", "chu nhiem bo mon", "chủ nhiệm bộ môn",
    "giang vien", "giảng viên", "nhan su", "nhân sự", "giao vu", "giáo vụ",
    "thay", "thầy", "co giao", "cô giáo", "lien he", "liên hệ",
)


_TECHNICAL_PHONE_MARKERS = (
    "android", "camera", "robot", "bo mach", "wi-fi", "wifi",
)


def _is_contact_info_query(q: str) -> bool:
    """True khi câu hỏi thực sự xin thông tin liên hệ của một người/đơn vị."""
    has_contact_token = bool(
        re.search(r"\b(email|so dien thoai|dien thoai|lien he)\b", q)
    )
    if not has_contact_token:
        return False
    has_staff_referent = any(term in q for term in _CONTACT_REFERENT_TERMS)
    has_explicit_contact = bool(re.search(r"\b(email|so dien thoai)\b", q))
    # Điện thoại là thiết bị kỹ thuật (Android/camera/robot), không phải câu
    # xin liên hệ nhân sự, trừ khi có số/email rõ ràng hoặc danh xưng nhân sự rõ.
    if not has_explicit_contact and not has_staff_referent:
        if re.search(r"\bdien thoai\b", q) and any(
            marker in q for marker in _TECHNICAL_PHONE_MARKERS
        ):
            return False
    if has_staff_referent:
        return True
    if re.search(r"\b(email|so dien thoai|dien thoai)\b\s*(cua|la|o dau|nao)\b", q):
        return True
    if re.search(r"\b(cho\s+(?:toi|minh|em|anh|chi|thay|co|biet|xin)|hoi|xin|lay|tra cuu|tim)\b[^.]{0,40}\b(email|so dien thoai|dien thoai)\b", q):
        return True
    if any(term in q for term in _CONTACT_ACTION_VERBS):
        return False
    return False


def _is_diagnostic_where_query(q: str) -> bool:
    return bool(re.search(r"\b(kiem|do|xem|khao sat)\s+o dau\b", q))


# Hỏi QUY TRÌNH xác minh dữ liệu (lịch/phòng chưa xác minh, kiểm ở đâu,
# xác nhận bằng cách nào) không phải câu hỏi vị trí một phòng cụ thể.
_PROCESS_VERIFY_MARKERS = (
    "chua xac minh", "chua kiem chung", "chua co nguon", "chua duoc xac minh",
    "can kiem", "nen kiem", "kiem o dau", "kiem tra o dau", "xac minh o dau",
    "kiem the nao", "xac minh the nao", "kiem nhu the nao",
    "quy trinh kiem", "cach kiem", "chuan nao de kiem", "loc ra nguon",
    "qua kenh nao", "bang kenh nao", "o kenh nao", "xac minh qua",
    "kiem chuan nao", "xac minh diem chuan", "xac minh ma nganh",
    "diem chuan qua", "ma nganh qua",
)

def _is_verify_process_query(q: str) -> bool:
    """Câu hỏi quy trình/cách xác minh dữ liệu <=> semantic, không tra cứu vị trí."""
    if not any(m in q for m in _PROCESS_VERIFY_MARKERS):
        return False
    # Có marker quy trình rõ: coi là semantic dù câu vẫn chứa 'phong'.
    return True


_UNCERTAIN_ROOM_MARKERS = (
    "co duoc khang dinh", "co duoc khang dinh", "co the khang dinh",
    "co duoc chac", "co chac khong", "lieu co dung",
    "duoc khang dinh phong", "khang dinh phong hoc",
    "chua cho thoi khoa bieu", "chua co thoi khoa bieu",
    "chua cho lich hoc", "chua co lich hoc",
)


def _is_uncertain_room_assertion_query(q: str) -> bool:
    """Câu hỏi bất định về phòng học/lịch học chưa có nguồn -> không DB-first."""
    if not any(m in q for m in _UNCERTAIN_ROOM_MARKERS):
        return False
    return bool(re.search(r"\b(phong|thoi khoa bieu|lich hoc)\b", q))


_MAJOR_LIST_ANCHORS = (
    "khoa cong nghe co khi", "khoa co khi", "khoa cong nghe co khi iuh",
    "iuh", "dai hoc cong nghiep",
)
_MAJOR_LIST_QUANTIFIERS = ("ba nganh", "cac nganh", "nhung nganh", "cac nganh dai hoc", "nganh dai hoc", "danh sach nganh")
_MAJOR_ANALYSIS_MARKERS = (
    "phan tich", "so sanh", "danh gia", "khac nhau", "giong nhau",
    "nen chon", "co hoi viec lam", "triển vọng", "trien vong", "hoc phi",
)


def _is_undergrad_major_list_query(q: str) -> bool:
    """List-intent ba/các/những ngành đại học có neo Khoa Cơ khí/IUH rõ."""
    if any(m in q for m in ("co mon", "mon hoc", "hoc phan", "tin chi", "chuong trinh", "co hoc", "co day")):
        return False
    if not any(term in q for term in _MAJOR_LIST_QUANTIFIERS):
        if "nganh" not in q:
            return False
    if any(m in q for m in _MAJOR_ANALYSIS_MARKERS):
        return False
    if "thac si" in q or "cao hoc" in q:
        return False
    return any(anchor in q for anchor in _MAJOR_LIST_ANCHORS)


_NAMED_ROOM_TERMS = (
    "phong dao tao", "phong cong tac sinh vien", "phong tai chinh",
    "phong ke toan", "phong hanh chinh", "phong to chuc",
    "phong khoa hoc cong nghe", "phong quan ly khoa hoc",
    "phong sau dai hoc", "phong hop tac quoc te", "phong thanh tra",
    "phong y te", "phong thu vien", "thu vien",
    "phong giao vu", "van phong khoa", "van phong khoa cong nghe co khi",
    "phong thi nghiem", "xuong thuc hanh", "phong hoc",
)

_FLOOR_LOCATION_PATTERNS = (
    r"\btang may\b",
    r"\bo tang\b",
    r"\btang\s*[0-9]+",
    r"\btoa nha\b",
    r"\bnha [a-z0-9]\b",
    r"\bco so\b",
    r"\btoa [a-z0-9]\b",
    r"\bdi duong nao\b",
    r"\bchi duong\b",
)


def _is_named_room_location_query(normalized: str) -> bool:
    """Câu hỏi tầng/vị trí của phòng ban IUH có tên cụ thể.

    Chỉ kích hoạt khi có tên phòng hành chính/đơn vị IUH đi kèm yêu cầu
    vị trí (tầng, tòa, cơ sở, chỉ đường). Không dùng để nhận nhầm câu hỏi
    nguyên nhân kỹ thuật như "rung động máy do đâu".
    """
    if not any(term in normalized for term in _NAMED_ROOM_TERMS):
        return False
    location_hit = any(
        re.search(pattern, normalized) for pattern in _FLOOR_LOCATION_PATTERNS
    ) or any(
        re.search(pattern, normalized)
        for pattern in (r"\bo dau\b", r"\bo phong nao\b", r"\bphong nao\b")
    )
    return location_hit


def classify_query_intent(question: str) -> str:
    """Tách truy vấn chính xác (SQL tool) khỏi câu hỏi ngữ nghĩa."""
    q = normalize_search_text(question)
    if _is_contact_info_query(q):
        return "structured"
    if _is_verify_process_query(q):
        return "semantic"
    if _is_uncertain_room_assertion_query(q):
        return "semantic"
    if _is_diagnostic_where_query(q):
        return "semantic"
    if _is_undergrad_major_list_query(q):
        return "structured"
    structured_patterns = (
        r"\b(ma nganh|ma phong|hoc may nam|thoi gian dao tao|to hop xet tuyen)\b",
        r"\b(ai la|ai phu trach|do ai phu trach|ai quan ly|nguoi phu trach|truong khoa|pho khoa|truong bo mon|chu nhiem bo mon|giao vu)\b",
        r"\b(phong .* o dau|o phong nao|vi tri phong|phong lam viec)\b",
        r"\bx\s*0?[0-9][.\s]+0?[0-9]+[ab]?\b",
    )
    return "structured" if any(re.search(p, q) for p in structured_patterns) else "semantic"


def requires_verified_internal_source(question: str) -> bool:
    """Nhận diện câu cần dữ liệu chính thức IUH thay vì kiến thức nền của LLM.

    Các cụm từ chỉ vị trí ("o dau", "phong nao", ...) chỉ được coi là cần
    nguồn nội bộ khi đi kèm một tham chiếu nội bộ IUH (phòng, người, trường,
    khoa, bộ môn, email, số điện thoại...). Nhờ vậy câu hỏi nguyên nhân như
    "Rung động máy do đâu mà có?" không bị nhận nhầm thành truy vấn dữ liệu
    nội bộ chỉ vì chuỗi "o dau" xuất hiện bên trong "o dau"/"tu dau".
    """
    normalized = normalize_search_text(question)
    internal_patterns = (
        "iuh", "khoa cong nghe co khi", "truong khoa", "pho khoa",
        "truong bo mon", "chu nhiem bo mon", "giang vien", "nhan su",
        "phong lam viec", "email", "so dien thoai",
        "ma nganh", "hoc phi", "tuyen sinh", "diem chuan", "lich hoc",
        "lich thi", "giao vu",
        "thoi khoa bieu", "phong hoc", "khang dinh phong",
        # Thông báo / lịch học vụ đặc thù của Khoa Cơ khí
        "khoa luan", "kltn", "bao cao giua ky", "bao cao cuoi ky",
        "thuyet minh", "poster", "trao bang", "nhan bang", "nghi tet",
    )
    if _is_uncertain_room_assertion_query(normalized):
        return True
    if any(pattern in normalized for pattern in internal_patterns):
        return True
    # Các từ rộng (tốt nghiệp, thực tập, hội thảo, tuyển dụng) chỉ yêu cầu nguồn nội bộ
    # khi đi kèm ý hỏi lịch / hạn / danh sách / thông báo cụ thể (tránh chặn câu tư vấn chung).
    if any(k in normalized for k in ("tot nghiep", "thuc tap", "hoi thao", "tuyen dung")) and re.search(
        r"\b(lich|han|ngay|khi nao|bao gio|thong bao|danh sach|dang ky|nop)\b",
        normalized,
    ):
        return True
    if _is_diagnostic_where_query(normalized):
        return False
    if _is_named_room_location_query(normalized):
        return True

    location_patterns = (
        r"\bo dau\b",
        r"\bo phong nao\b",
        r"\bphong nao\b",
        r"\bvi tri phong\b",
        r"\bphong lam viec\b",
        r"\bai phu trach\b",
        r"\bdo ai phu trach\b",
        r"\bai quan ly\b",
        r"\bnguoi phu trach\b",
    )
    if not any(re.search(pattern, normalized) for pattern in location_patterns):
        return False

    referent_patterns = (
        r"\bphong\b",
        r"\bkhoa\b",
        r"\bbo mon\b",
        r"\btruong\b",
        r"\bthay\b",
        r"\bco\b",
        r"\bang\b",
        r"\bchi\b",
        r"\bem\b",
        r"\bgiang vien\b",
        r"\bnhan su\b",
        r"\btruong khoa\b",
        r"\bpho khoa\b",
        r"\bchu nhiem\b",
        r"\bgiao vu\b",
        r"\biuh\b",
    )
    return any(re.search(pattern, normalized) for pattern in referent_patterns)


def expand_natural_query(question: str) -> str:
    """Mở rộng câu hỏi tự nhiên đời thường của người dùng sang các khái niệm văn bản tương đương."""
    # Bỏ phần dẫn nhập rườm rà ("theo thông tin website khoa cơ khí thì ...") để giữ lõi câu hỏi
    cleaned = re.sub(
        r"^(?:theo\s+(?:thông\s+tin\s+)?(?:trên\s+)?(?:website|trang\s+web|web)\s+(?:của\s+)?(?:khoa\s+(?:công\s+nghệ\s+)?cơ\s+khí\s*)?(?:thì\s+)?)",
        "",
        (question or "").strip(),
        flags=re.I | re.UNICODE,
    ).strip()
    expanded = cleaned or question
    if re.search(r"\b(khi nao|khi nào|bao gio|bao giờ|ngay may|ngày mấy|ngay nao|ngày nào|thoi gian nao|thời gian nào)\b", expanded, re.I):
        expanded += " thời gian hạn nộp ngày tổ chức"
    if (
        re.search(r"\b(o dau|ở đâu|cho nao|chỗ nào|phong nao|phòng nào)\b", expanded, re.I)
        and re.search(r"\b(nop|nộp|ho so|hồ sơ|khoa luan|khóa luận|kltn|do an|đồ án|bao cao|báo cáo|poster)\b", expanded, re.I)
    ):
        expanded += " địa điểm phòng nộp"
    if re.search(r"\b(poster|in ra|in poster|ban mem|bản mềm|ban cung|bản cứng)\b", expanded, re.I):
        expanded += " poster bản mềm bản cứng file điện tử in"
    if re.search(r"\b(luong|lương|thu nhap|thu nhập|bao nhieu tien|bao nhiêu tiền)\b", expanded, re.I):
        expanded += " thu nhập triệu đồng lương"
    return expanded


def _query_terms(question: str) -> list[str]:
    expanded = expand_natural_query(question)
    norm = normalize_search_text(expanded)
    norm = re.sub(r"(?<![xv]\d)(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])", " ", norm)
    tokens = re.findall(r"[a-z0-9]+", norm)
    return list(dict.fromkeys(t for t in tokens if (len(t) >= 2 or t.isdigit()) and t not in _STOP_WORDS))[:15]


def _all_terms(text: str) -> set[str]:
    """Lấy toàn bộ token nội dung, không cắt 12 token như truy vấn retrieval.

    Context có header nguồn ở đầu; dùng `_query_terms` tại grounding sẽ làm
    header chiếm hết ngân sách và tạo false negative cho câu trả lời đúng.
    """
    tokens = re.findall(r"[a-z0-9]+", normalize_search_text(text))
    return {token for token in tokens if len(token) >= 2 and token not in _STOP_WORDS}


def _fts_expression(question: str) -> str:
    terms = _query_terms(question)
    return " OR ".join(f'"{term}"' for term in terms)


def _row_to_item(conn: sqlite3.Connection, row, score: float, channel: str) -> RetrievedItem | None:
    entity_type, entity_id = row[0], str(row[1])
    clean_title = row[2]
    if entity_type == "phong_ban":
        data = conn.execute("SELECT * FROM phong_ban WHERE id=?", (entity_id,)).fetchone()
        if not data:
            return None
        clean_title = data["ten_tieng_viet"]
        staff_rows = conn.execute(
            "SELECT hoc_ham_hoc_vi, ho_ten, chuc_vu FROM nhan_su WHERE phong_ban_id=? AND COALESCE(review_status, 'APPROVED')='APPROVED'",
            (entity_id,),
        ).fetchall()
        staff_text = ""
        if staff_rows:
            staff_list = [
                f"{(s['hoc_ham_hoc_vi'] or '').strip()} {s['ho_ten']} ({s['chuc_vu']})".strip()
                for s in staff_rows
            ]
            staff_text = f" Người phụ trách trực tiếp: {', '.join(staff_list)}."
        content = (
            f"Phòng {data['ma_phong']} - {data['ten_tieng_viet']}. "
            f"Vị trí: {data['toa_nha']}, {data['tang']}. "
            f"Chức năng: {data['chuc_nang']}. Phụ trách: {data['nguoi_phu_trach']}.{staff_text}"
        )
    elif entity_type == "nhan_su":
        data = conn.execute("SELECT * FROM nhan_su WHERE id=?", (entity_id,)).fetchone()
        if not data:
            return None
        clean_title = data["ho_ten"]
        content = (
            f"Nhân sự: {data['hoc_ham_hoc_vi'] or ''} {data['ho_ten']}. "
            f"Chức vụ: {data['chuc_vu']}. Bộ môn: {data['bo_mon'] or ''}. "
            f"Chuyên ngành: {data['chuyen_nganh'] or ''}. Điện thoại: {data['so_dien_thoai'] or ''}. "
            f"Email: {data['email'] or ''}. Phòng làm việc: {data['phong_lam_viec'] or ''}."
        )
    elif entity_type == "nganh_dao_tao":
        data = conn.execute("SELECT * FROM nganh_dao_tao WHERE id=?", (entity_id,)).fetchone()
        if not data:
            return None
        clean_title = data["ten_tieng_viet"]
        content = (
            f"Ngành {data['ten_tieng_viet']} ({data['ten_tieng_anh'] or ''}), mã {data['ma_nganh']}. "
            f"Hệ {data['he_dao_tao']}, thời gian {data['thoi_gian_dao_tao']}. "
            f"Tổ hợp xét tuyển: {data['to_hop_xet_tuyen']}. Mô tả: {data['mo_ta']}. "
            f"Cơ hội việc làm: {data['co_hoi_viec_lam']}."
        )
    elif entity_type == "web_document_chunk":
        data = conn.execute(
            """SELECT kc.id AS chunk_id, kc.content, kc.content_hash, kc.review_status,
                      sv.id AS version_id, sv.fetched_at,
                      doc.id AS document_id, doc.url, doc.title, doc.source_type,
                      doc.updated_at, doc.published_at, doc.current_approved_version_id,
                      doc.review_status AS doc_status
               FROM knowledge_chunks kc
               JOIN source_versions sv ON kc.version_id = sv.id
               JOIN web_documents doc ON sv.document_id = doc.id
               WHERE kc.id = ?""",
            (entity_id,),
        ).fetchone()
        if not data:
            return None
        if (
            data["doc_status"] != "APPROVED"
            or data["review_status"] != "APPROVED"
            or data["current_approved_version_id"] != data["version_id"]
        ):
            return None
        content = data["content"]
        source = SourceReference(
            source_type=data["source_type"] or "web_document",
            source_url=data["url"],
            entity_type="web_document_chunk",
            entity_id=str(data["chunk_id"]),
            title=data["title"] or "Tài liệu",
            updated_at=data["updated_at"] or data["fetched_at"] or "",
            review_status="APPROVED",
            is_verified=True,
            published_at=data["published_at"] or "",
            fetched_at=data["fetched_at"] or "",
            content_hash=data["content_hash"] or "",
            document_id=str(data["document_id"]),
            version_id=str(data["version_id"]),
        )
        return RetrievedItem(content=content, source=source, score=score, channels={channel})
    else:
        return None
    source = SourceReference(
        source_type="sqlite",
        source_url=data["source_url"] or f"sqlite://khoa_co_khi/{entity_type}",
        entity_type=entity_type,
        entity_id=entity_id,
        title=clean_title,
        updated_at=data["updated_at"] or "",
        review_status=data["review_status"] or "APPROVED",
        is_verified=bool(data["is_verified"]),
    )
    if source.review_status != "APPROVED" or not source.is_verified:
        return None
    return RetrievedItem(content=content, source=source, score=score, channels={channel})


class HybridRetriever:
    def __init__(self, db_path: str | None = None, vector_store=None, guard=None):
        target_path = db_path or os.getenv("SQLITE_DB_PATH") or config.SQLITE_DB_PATH
        self.db_path = os.path.abspath(target_path)
        self._vector_store = vector_store
        self.guard = guard or RetrievalGuard()

    def _fts_search(self, question: str, limit: int) -> list[RetrievedItem]:
        expression = _fts_expression(question)
        if not expression:
            return []
        db_dir = os.path.dirname(os.path.abspath(self.db_path))
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            has_fts = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='knowledge_fts'"
            ).fetchone()
            if not has_fts:
                ensure_schema(conn, refresh_search=True)
            rows = conn.execute(
                """SELECT entity_type, entity_id, title, bm25(knowledge_fts, 0.0, 0.0, 4.0, 1.0, 2.0) AS rank
                   FROM knowledge_fts WHERE knowledge_fts MATCH ? ORDER BY rank LIMIT ?""",
                (expression, limit),
            ).fetchall()
            items = []
            for position, row in enumerate(rows, 1):
                # Reciprocal-rank score ổn định hơn trị tuyệt đối BM25 giữa các corpus nhỏ.
                item = _row_to_item(conn, row, 1.0 / (position + 0.5), "fts5_bm25")
                if item:
                    items.append(item)
            return items
        finally:
            conn.close()

    def _get_vector_store(self):
        if self._vector_store is not None:
            return self._vector_store
        try:
            from src.db_manager import get_vector_store
            self._vector_store = get_vector_store()
        except Exception as exc:
            print(f"[Retrieval] Chroma không sẵn sàng, tiếp tục bằng FTS5: {exc}")
            self._vector_store = False
        return self._vector_store

    def _vector_search(self, question: str, limit: int) -> list[RetrievedItem]:
        store = self._get_vector_store()
        if not store:
            return []
        try:
            pairs = store.similarity_search_with_relevance_scores(question, k=limit)
        except Exception as exc:
            print(f"[Retrieval] Vector search lỗi, tiếp tục bằng FTS5: {exc}")
            return []
        items = []
        for doc, relevance in pairs:
            metadata = doc.metadata or {}
            if metadata.get("review_status", "APPROVED") != "APPROVED" or not metadata.get("is_verified", True):
                continue
            entity_type = metadata.get("entity_type") or metadata.get("type") or "document"
            entity_id = str(metadata.get("entity_id") or metadata.get("ma_phong") or metadata.get("ma_nganh") or metadata.get("ho_ten") or "unknown")

            # Phòng thủ tầng hai: kiểm tra trạng thái SQLite (fail-closed)
            if entity_type == "web_document_chunk":
                ver_id = metadata.get("version_id")
                if not ver_id or not self.db_path or not os.path.exists(self.db_path):
                    continue

                conn = None
                try:
                    conn = sqlite3.connect(self.db_path)
                    doc_check = conn.execute(
                        """SELECT doc.review_status, doc.current_approved_version_id, sv.review_status
                           FROM source_versions sv
                           JOIN web_documents doc ON sv.document_id = doc.id
                           WHERE sv.id = ?""",
                        (ver_id,),
                    ).fetchone()
                    if (
                        not doc_check
                        or doc_check[0] != "APPROVED"
                        or doc_check[2] != "APPROVED"
                        or str(doc_check[1]) != str(ver_id)
                    ):
                        continue
                except Exception:
                    continue
                finally:
                    if conn is not None:
                        try:
                            conn.close()
                        except Exception:
                            pass

            source = SourceReference(
                source_type=metadata.get("source_type", "sqlite_vector"),
                source_url=metadata.get("source_url", f"sqlite://khoa_co_khi/{entity_type}"),
                entity_type=entity_type,
                entity_id=entity_id,
                title=metadata.get("title") or metadata.get("topic") or entity_id,
                updated_at=metadata.get("updated_at", ""),
                review_status=metadata.get("review_status", "APPROVED"),
                is_verified=bool(metadata.get("is_verified", True)),
                published_at=metadata.get("published_at", ""),
                fetched_at=metadata.get("fetched_at", ""),
                content_hash=metadata.get("content_hash", ""),
                document_id=str(metadata.get("document_id", "")),
                version_id=str(metadata.get("version_id", "")),
            )
            items.append(RetrievedItem(doc.page_content, source, float(relevance), {"chroma_vector"}))
        return items

    @staticmethod
    def _rerank(question: str, channel_lists: Iterable[list[RetrievedItem]]) -> list[RetrievedItem]:
        query_tokens = set(_query_terms(question))
        resolved_room_code = ""
        resolved_room_id = ""
        resolved_staff_ids: set[str] = set()
        try:
            from src.entity_resolver import QueryNormalizer, get_entity_resolver
            nq = QueryNormalizer.normalize(question)
            if any(t in nq.folded for t in ("phong", "ptn", "pth", "xuong", "van phong")) or nq.room_codes:
                res = get_entity_resolver().resolve_room(nq)
                if res.is_confident_match and res.primary:
                    resolved_room_code = (res.primary.get("ma_phong") or "").upper()
                    resolved_room_id = str(res.primary.get("id") or "")
                    resolved_staff_ids = {
                        str(s.get("id")) for s in (res.primary.get("head_staff") or []) if s.get("id") is not None
                    }
        except Exception as exc:
            logger.debug("EntityResolver boost skipped in _rerank: %s", exc)

        # Lấy các từ khóa truy vấn đã chuẩn hóa & bigram cốt lõi để tính overlap trên toàn văn chunk
        core_q_tokens = _query_terms(question)
        query_tokens = set(core_q_tokens)
        q_norm_words = [
            w for w in re.findall(r"[a-z0-9]+", normalize_search_text(question))
            if len(w) >= 2 and w not in _STOP_WORDS
        ]
        query_bigrams = [f"{q_norm_words[i]} {q_norm_words[i+1]}" for i in range(len(q_norm_words) - 1)]

        # Bước 1: Gộp RRF + max channel score theo từng item duy nhất (không nhân đôi overlap/entity_boost theo kênh)
        item_by_key: dict[str, RetrievedItem] = {}
        rrf_by_key: dict[str, float] = {}
        max_chan_score: dict[str, float] = {}
        channels_by_key: dict[str, set[str]] = {}

        for channel_items in channel_lists:
            seen_in_channel: set[str] = set()
            for rank, item in enumerate(channel_items, 1):
                key = item.source.key
                if key in seen_in_channel:
                    continue
                seen_in_channel.add(key)
                rrf = 1.0 / (60 + rank)
                rrf_by_key[key] = rrf_by_key.get(key, 0.0) + rrf
                clamped = max(0.0, min(1.0, item.score))
                if clamped > max_chan_score.get(key, 0.0):
                    max_chan_score[key] = clamped
                if key not in item_by_key:
                    item_by_key[key] = item
                    channels_by_key[key] = set(item.channels)
                else:
                    channels_by_key[key].update(item.channels)

        # Bước 2: Tính đặc trưng nội dung ĐÚNG 1 LẦN trên toàn văn chunk (_all_terms, không cắt 15 từ)
        scored_items: list[RetrievedItem] = []
        for key, item in item_by_key.items():
            full_text = (item.source.title or "") + " " + (item.content or "")
            content_tokens = _all_terms(full_text)
            overlap = len(query_tokens & content_tokens) / max(1, len(query_tokens))

            phrase_boost = 0.0
            if query_bigrams:
                full_norm = normalize_search_text(full_text)
                matched_bg = sum(1 for bg in query_bigrams if bg in full_norm)
                phrase_boost = 0.20 * (matched_bg / len(query_bigrams))

            entity_boost = 0.0
            if resolved_room_code:
                if item.source.entity_type == "phong_ban":
                    if (
                        item.source.entity_id == resolved_room_id
                        or resolved_room_code in (item.content or "").upper()
                    ):
                        entity_boost = 0.25
                    else:
                        entity_boost = -0.10
                elif item.source.entity_type == "nhan_su" and item.source.entity_id in resolved_staff_ids:
                    entity_boost = 0.22

            final_score = (
                rrf_by_key[key]
                + 0.35 * overlap
                + phrase_boost
                + 0.15 * max_chan_score[key]
                + entity_boost
            )
            scored_items.append(
                RetrievedItem(item.content, item.source, final_score, channels_by_key[key])
            )
        return sorted(scored_items, key=lambda item: item.score, reverse=True)

    def retrieve(
        self,
        question: str,
        limit: int | None = None,
        top_k: int | None = None,
    ) -> RetrievalResult:
        limit = top_k or limit or config.RETRIEVER_K
        search_q = expand_natural_query(question)
        fts_items = self._fts_search(search_q, max(limit * 2, 6))
        vector_items = self._vector_search(search_q, max(limit * 2, 6))
        ranked = self._rerank(question, (fts_items, vector_items))
        ranked = self._filter_incompatible_entities(question, ranked)
        ranked = self.guard.filter_items(ranked)
        # Đa dạng hóa theo document_id (tối đa 2 chunk/tài liệu) thay vì cắt cứng top*0.65 làm rớt bài đúng
        diversified: list[RetrievedItem] = []
        doc_counts: dict[str, int] = {}
        for it in ranked:
            doc_id = it.source.document_id or ""
            if doc_id:
                if doc_counts.get(doc_id, 0) >= 2:
                    continue
                doc_counts[doc_id] = doc_counts.get(doc_id, 0) + 1
            diversified.append(it)
            if len(diversified) >= limit:
                break
        ranked = diversified
        top_score = ranked[0].score if ranked else 0.0
        accepted = bool(ranked and top_score >= config.RETRIEVAL_RELEVANCE_THRESHOLD)
        return RetrievalResult(
            query=question,
            intent="semantic",
            items=ranked if accepted else [],
            accepted=accepted,
            reason=(f"top_score={top_score:.3f}" if ranked else "no_results"),
        )

    def _filter_incompatible_entities(
        self, question: str, items: list[RetrievedItem]
    ) -> list[RetrievedItem]:
        """Loại entity-typed snippet không tương thích intent trước acceptance.

        Verified status ≠ query relevance. Câu ngành/tuyển sinh/tư vấn không
        dùng nhan_su/phong_ban làm evidence dù chunk đã verify.
        """
        allowed = _allowed_entity_types_for_intent(question)
        items = [item for item in items if allowed is None or _source_entity_type(item.source) in allowed]
        query = normalize_search_text(question)

        # Lọc theo chủ đề bài viết website trường nếu câu hỏi có ý định cụ thể
        web_items = [it for it in items if _source_entity_type(it.source) == "web_document_chunk"]
        if web_items:
            # 1. Ý định Hội thảo
            if "hoi thao" in query or "seminar" in query:
                matched_web = [it for it in items if any(k in normalize_search_text(it.source.title or "") for k in ("hoi thao", "seminar"))]
                if matched_web:
                    items = matched_web
            # 2. Ý định Tuyển dụng
            elif any(k in query for k in ("tuyen dung", "viec lam", "luong", "thu nhap", "dai dung")):
                matched_web = [it for it in items if any(k in normalize_search_text(it.source.title or "") for k in ("tuyen dung", "dai dung", "viec lam"))]
                if matched_web:
                    items = matched_web
            # 3. Ý định Khóa luận tốt nghiệp / Báo cáo giữa kỳ / Poster
            elif any(k in query for k in ("khoa luan", "kltn", "poster", "bao cao giua ky", "giua ky")):
                matched_web = [it for it in items if any(k in normalize_search_text(it.source.title or "") for k in ("khoa luan", "kltn", "bao cao giua ky"))]
                if matched_web:
                    items = matched_web
            # 4. Ý định Thực tập doanh nghiệp
            elif "thuc tap" in query:
                matched_web = [it for it in items if "thuc tap" in normalize_search_text(it.source.title or "")]
                if matched_web:
                    items = matched_web
            # 5. Ý định Lễ trao bằng / Nhận bằng tốt nghiệp
            elif any(k in query for k in ("trao bang", "nhan bang", "le tot nghiep")):
                matched_web = [it for it in items if any(k in normalize_search_text(it.source.title or "") for k in ("trao bang", "nhan bang", "le tot nghiep", "le trao bang"))]
                if matched_web:
                    items = matched_web

        titles = {
            normalize_search_text(item.source.title)
            for item in items
            if _source_entity_type(item.source) == "nganh_dao_tao" and item.source.title
            and normalize_search_text(item.source.title) in query
        }
        # Nhận diện ngành cụ thể từ query để tránh ô nhiễm ngữ cảnh giữa các ngành
        detected_majors = set()
        if "co dien tu" in query or "mechatronics" in query:
            detected_majors.add("co_dien_tu")
        elif "che tao may" in query:
            detected_majors.add("che_tao_may")
        elif any(k in query for k in ("ky thuat co khi", "co khi", "mechanical")):
            detected_majors.add("ky_thuat_co_khi")

        is_comparison = any(cue in query for cue in (
            "so sanh", "khac nhau", "khac biet", "giong nhau", "so voi",
            "cac nganh", "nhung nganh", "danh sach",
            "hai nganh", "ba nganh", "va nganh",
        ))

        if len(detected_majors) == 1 and not is_comparison:
            target_major = next(iter(detected_majors))
            def _is_major_compatible(item):
                st = _source_entity_type(item.source)
                t = normalize_search_text(item.source.title or "")
                if target_major == "co_dien_tu":
                    if "che tao may" in t:
                        return False
                    if "ky thuat co khi" in t and "co dien tu" not in t:
                        return False
                elif target_major == "che_tao_may":
                    if "co dien tu" in t:
                        return False
                    if "ky thuat co khi" in t and "che tao may" not in t:
                        return False
                elif target_major == "ky_thuat_co_khi":
                    if "co dien tu" in t or "che tao may" in t:
                        return False
                return True
            items = [item for item in items if _is_major_compatible(item)]
        if len(titles) == 1 and not is_comparison:
            items = [item for item in items if _source_entity_type(item.source) != "nganh_dao_tao"
                     or normalize_search_text(item.source.title) in titles]
        return items


_ENTITY_TYPE_STAFF = "nhan_su"
_ENTITY_TYPE_OFFICE = "phong_ban"
_ENTITY_TYPE_MAJOR = "nganh_dao_tao"

_MAJOR_ADMISSION_INTENT_MARKERS = (
    "nganh", "chuyen nganh", "so sanh nganh", "chon nganh",
    "tu van", "huong nghiep", "tuyen sinh", "diem chuan", "hoc phi",
    "co hoi viec lam", "triển vọng", "trien vong", "hoc may nam",
    "to hop xet tuyen", "ma nganh", "xet tuyen", "thi dai hoc",
    "lop 12", "hoc sinh lop 12", "tan sinh vien",
)

_STAFF_CONTACT_INTENT_MARKERS = (
    "truong khoa", "pho khoa", "truong bo mon", "chu nhiem bo mon",
    "giao vu", "giang vien", "nhan su", "ai la", "ai phu trach",
    "do ai phu trach", "ai quan ly", "nguoi phu trach", "lien he",
    "email", "so dien thoai",
)

_ROOM_LOCATION_INTENT_MARKERS = (
    "phong nao", "phong o dau", "vi tri phong", "phong lam viec",
    "o phong nao", "van phong", "phong .* o dau", "ai phu trach phong",
    "phu trach phong",
)


def _source_entity_type(source) -> str | None:
    """Đọc entity type từ Source metadata nếu có."""
    meta = getattr(source, "metadata", None) or {}
    if isinstance(meta, dict):
        et = meta.get("entity_type")
        if isinstance(et, str):
            return et
    et = getattr(source, "entity_type", None)
    if isinstance(et, str):
        return et
    # Fallback: suy từ url/path nếu có tiền tố entity.
    ident = getattr(source, "url", None) or getattr(source, "identifier", None) or ""
    if isinstance(ident, str):
        low = ident.lower()
        if low.startswith(_ENTITY_TYPE_STAFF) or "/nhan_su" in low:
            return _ENTITY_TYPE_STAFF
        if low.startswith(_ENTITY_TYPE_OFFICE) or "/phong_ban" in low:
            return _ENTITY_TYPE_OFFICE
    return None


def _allowed_entity_types_for_intent(question: str) -> set[str] | None:
    """Trả về set entity_type được phép, hoặc None nếu không lọc.

    - Câu ngành/tuyển sinh/tư vấn: chỉ cho phép non-staff/non-office.
    - Câu staff/contact rõ: chỉ cho phép nhan_su.
    - Câu room location rõ: chỉ cho phép phong_ban.
    - Câu hỏi ai phụ trách một phòng: cho phép cả phong_ban và nhan_su.
    - Mixed/khác: None (không lọc).
    """
    q = normalize_search_text(question)
    has_room = any(
        re.search(m, q) for m in _ROOM_LOCATION_INTENT_MARKERS
    ) or any(
        term in q for term in ("phong nao", "vi tri phong", "o phong nao")
    )
    has_staff = any(m in q for m in _STAFF_CONTACT_INTENT_MARKERS)
    has_major = any(m in q for m in _MAJOR_ADMISSION_INTENT_MARKERS)

    if has_room and has_staff:
        return {_ENTITY_TYPE_OFFICE, _ENTITY_TYPE_STAFF}
    if has_room and not has_staff:
        return {_ENTITY_TYPE_OFFICE}
    if has_staff and not has_major:
        return {_ENTITY_TYPE_STAFF}
    if has_major and not has_room and not _is_staff_question(q):
        # Major/admission intent: giữ chunk nganh_dao_tao đã verify và tài liệu web/chương trình đào tạo.
        # Không fallback sang staff/office hay snippet khác entity.
        return {_ENTITY_TYPE_MAJOR, "web_document_chunk"}
    return None


def _is_staff_question(q: str) -> bool:
    return any(m in q for m in ("truong khoa", "pho khoa", "giao vu", "ai la"))


_CRITICAL_FACT_PATTERNS = (
    r"\bX\d{2}\.\d{2}[A-Z]?\b",
    r"\b\d{7,10}\b",
    r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}",
    r"\b\d+(?:[,.]\d+)?\s*(?:nam|tin chi)\b",
)


_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?;:])\s+|\n+")


def _split_sentences(text: str) -> list[str]:
    return [segment.strip() for segment in _SENTENCE_SPLIT_RE.split(text or "") if segment.strip()]


def _sentence_supported(sentence: str, context_sentences: list[str]) -> bool:
    """Một câu chỉ được coi là có bằng chứng khi tồn tại câu context bao phủ
    TOÀN BỘ token nội dung của câu đó (không dùng overlap toàn cục).

    Với câu khẳng định định chế, yêu cầu >= GROUNDING_MIN_TOKEN_OVERLAP là
    không đủ: answer có thể thêm thuật ngữ mới (ví dụ "băng tải phân loại")
    mà vẫn vượt ngưỡng. Do đó mọi token nội dung phải xuất hiện trong cùng
    một câu context."""
    sentence_terms = {term for term in _all_terms(sentence) if len(term) >= 3}
    if not sentence_terms:
        return False
    for context_sentence in context_sentences:
        context_terms = {term for term in _all_terms(context_sentence) if len(term) >= 3}
        if not context_terms:
            continue
        if sentence_terms.issubset(context_terms):
            return True
    return False


# Token discourse filler nhỏ, không mang nội dung định chế. Chỉ những
# token này mới được miễn grounding khi xuất hiện trong câu dẫn nhập.
# Mọi token khác (ngành, số, phòng, học phí, điểm, nhân sự, thực thể...)
# đều phải xuất hiện trong chính câu context tương ứng.
_LEAD_IN_FILLER_TERMS = frozenset({
    "khac", "nhau", "vay", "the", "thi", "nay", "day",
    "la", "gom", "bao", "co", "cac", "nhung", "thu",
    "va", "voi", "cho", "tu", "den", "nhu", "sau", "tren", "duoi",
})


def _is_lead_in_sentence(sentence: str, context_sentences) -> bool:
    """Câu dẫn nhập/diễn đạt lại vô hại, ví dụ "Ba ngành IUH khác nhau vầy:".

    Chỉ nhận khi câu kết thúc bằng dấu hai chấm, không chứa fact định chế
    theo _CRITICAL_FACT_PATTERNS, VÀ mọi token nội dung của câu đều hoặc
    xuất hiện trong CHÍNH một câu context (grounded), hoặc là discourse
    filler nhỏ (_LEAD_IN_FILLER_TERMS). Yêu cầu ít nhất một token grounded
    để tránh câu rỗng hoàn toàn. Bất kỳ token nào vừa không grounded vừa
    không phải filler (ví dụ "Vũ trụ", "mới", "bốn") đều khiến câu không
    còn là lead-in vô hại."""
    stripped = sentence.strip()
    if not stripped.endswith(":"):
        return False
    for pattern in _CRITICAL_FACT_PATTERNS:
        if re.search(pattern, stripped, flags=re.IGNORECASE):
            return False
    sentence_terms = {term for term in _all_terms(stripped) if len(term) >= 3}
    if not sentence_terms:
        return False
    context_term_sets = [
        {term for term in _all_terms(ctx) if len(term) >= 3}
        for ctx in context_sentences
    ]
    content_terms = {term for term in sentence_terms if term not in _LEAD_IN_FILLER_TERMS}
    if not content_terms:
        return False
    return any(content_terms <= ctx_terms for ctx_terms in context_term_sets)


def _answer_is_grounded_overlap(answer: str, context: str) -> tuple[bool, str]:
    """Grounding mặc định: critical facts phải xuất hiện trong context và
    answer phải có đủ token nội dung trùng với context (overlap toàn cục).

    Đây là hành vi trước batch 1a, cần thiết cho câu trả lời có cấu trúc
    (SQLite staff/room) vốn diễn đạt lại context bằng câu khác."""
    answer_norm = normalize_search_text(answer)
    context_norm = normalize_search_text(context)
    if not answer_norm:
        return False, "empty_answer"
    for pattern in _CRITICAL_FACT_PATTERNS:
        for fact in re.findall(pattern, answer, flags=re.IGNORECASE):
            if normalize_search_text(fact) not in context_norm:
                return False, f"unsupported_fact:{fact}"
    answer_terms = {term for term in _all_terms(answer) if len(term) >= 3}
    if not answer_terms:
        return False, "empty_answer"
    context_terms = {term for term in _all_terms(context) if len(term) >= 3}
    if not context_terms:
        return False, "no_context_terms"
    overlap = len(answer_terms & context_terms)
    overlap_ratio = overlap / max(1, len(answer_terms))
    if overlap_ratio < config.GROUNDING_MIN_TOKEN_OVERLAP:
        return False, f"insufficient_overlap:{overlap}"
    return True, "overlap_grounded"


def answer_is_grounded(answer: str, context: str) -> tuple[bool, str]:
    """Grounding mặc định (allow_domain_knowledge=False): critical facts +
    overlap toàn cục. Giữ tương thích với câu trả lời có cấu trúc từ SQLite.

    Với câu khẳng định định chế khi allow_domain_knowledge=True, dùng
    ``answer_is_grounded_strict`` để yêu cầu bằng chứng ở mức câu."""
    return _answer_is_grounded_overlap(answer, context)


def answer_is_grounded_strict(answer: str, context: str) -> tuple[bool, str]:
    """Grounding nghiêm ngặt cho câu khẳng định định chế khi
    allow_domain_knowledge=True: mỗi câu trong answer phải được một câu
    trong context bao phủ toàn bộ token nội dung.

    Không dùng token overlap toàn cục để hợp thức hóa câu không liên quan
    (ví dụ ví dụ băng tải "tại IUH" không có nguồn)."""
    answer_norm = normalize_search_text(answer)
    context_norm = normalize_search_text(context)
    if not answer_norm:
        return False, "empty_answer"
    for pattern in _CRITICAL_FACT_PATTERNS:
        for fact in re.findall(pattern, answer, flags=re.IGNORECASE):
            if normalize_search_text(fact) not in context_norm:
                return False, f"unsupported_fact:{fact}"
    context_sentences = _split_sentences(context)
    answer_sentences = _split_sentences(answer)
    if not answer_sentences:
        return False, "empty_answer"
    # Câu dẫn nhập/diễn đạt lại vô hại (ví dụ "Ba ngành IUH khác nhau vầy:")
    # không mang token nội dung định chế mới; chỉ cần ít nhất một câu còn lại
    # được context bao phủ. Mọi câu có token nội dung vẫn phải khớp context,
    # nên claim mới về phòng/học phí/điểm/nhân sự/ngành vẫn bị chặn.
    supported_count = 0
    for sentence in answer_sentences:
        if _sentence_supported(sentence, context_sentences):
            supported_count += 1
            continue
        sentence_terms = {term for term in _all_terms(sentence) if len(term) >= 3}
        if not sentence_terms:
            # Câu dẫn nhập/paraphrase không có token nội dung: bỏ qua.
            continue
        if _is_lead_in_sentence(sentence, context_sentences):
            # Câu dẫn nhập có dấu hai chấm, mọi token nội dung đều grounded
            # trong chính câu context hoặc là filler nhỏ: bỏ qua khi phần
            # còn lại đã được context bao phủ.
            continue
        return False, f"unsupported_sentence:{sentence[:80]}"
    if supported_count == 0:
        return False, "no_supported_sentence"
    return True, "sentence_level_grounded"


class OutputGuard:
    """Kiểm tra phản hồi cuối trước khi chuyển tới màn hình và TTS."""

    _SECRET_PATTERNS = (
        re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b"),
        re.compile(r"\bapi[_ -]?key\s*[:=]\s*\S{8,}", re.IGNORECASE),
        re.compile(r"\b(?:system|developer)\s+prompt\s*:", re.IGNORECASE),
    )

    _INSTITUTIONAL_CLAIM_PATTERNS = (
        re.compile(r"\bIUH\b", re.IGNORECASE),
        re.compile(r"\b(?:dai hoc|đại học)\s+cong nghiep\b", re.IGNORECASE),
        re.compile(r"\b(?:dai hoc|đại học)\s+công nghiệp\b", re.IGNORECASE),
        re.compile(r"\bkhoa\s+cong nghe\s+co\s+khi\b", re.IGNORECASE),
        re.compile(r"\bkhoa\s+công nghệ\s+cơ khí\b", re.IGNORECASE),
        re.compile(r"\b(?:nganh|ngành)\s+thu\s+(?:tu|tư)\b", re.IGNORECASE),
        re.compile(r"\b(?:diem chuan|điểm chuẩn)\b", re.IGNORECASE),
        re.compile(r"\b(?:hoc phi|học phí)\b", re.IGNORECASE),
        re.compile(r"\b(?:phong|phòng)\s+[A-Z]\d{2}\.\d{2}\b", re.IGNORECASE),
        re.compile(r"\b(?:toa|tòa)\s+[A-Z]\d{1,2}\b", re.IGNORECASE),
    )

    # Câu phủ định/không có dữ liệu hoặc chuyển hướng sang kênh chính thức
    # không phải là khẳng định định chế, nên được phép dù thiếu context.
    _NEGATIVE_EVIDENCE_PATTERNS = (
        re.compile(
            r"\b(?:em|mình|tôi|adam)\s+(?:khong|không)\s+co\s+(?:diem chuan|điểm chuẩn|hoc phi|học phí|thong tin|thông tin|du lieu|dữ liệu)\b",
            re.IGNORECASE,
        ),
        re.compile(
            r"\b(?:khong|không)\s+co\s+(?:diem chuan|điểm chuẩn|hoc phi|học phí|thong tin|thông tin|du lieu|dữ liệu)\b",
            re.IGNORECASE,
        ),
        re.compile(
            r"\b(?:khong|không)\s+(?:the|thể)\s+(?:xac nhan|xác nhận|khang dinh|khẳng định|tra loi|trả lời)\b",
            re.IGNORECASE,
        ),
        re.compile(
            r"\b(?:doi chieu|đối chiếu|tra cuu|tra cứu|xem|kiem tra|kiểm tra)\b[^.?!]{0,80}\b(?:thong bao|thông báo|kenh|kênh|website|co quan|nhà trường|nha truong|chinh thuc|chính thức)\b",
            re.IGNORECASE,
        ),
        re.compile(
            r"\b(?:thong bao|thông báo|kenh|kênh|website)\s+(?:chinh thuc|chính thức)\b",
            re.IGNORECASE,
        ),
    )

    _SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
    _CLAUSE_SPLIT_RE = re.compile(
        r"\s*(?:;|\bnhưng\b|\btuy nhiên\b|\bsong\b|\bmà\b|\bcòn\b|"
        r"\bngoài ra\b|\bthế nhưng\b|\bnhưng mà\b)\s*",
        flags=re.IGNORECASE,
    )

    def _is_negative_evidence_disclaimer(self, answer: str) -> bool:
        """True khi mọi câu/claim trong answer chỉ phủ định/không có dữ liệu
        hoặc chuyển hướng sang kênh chính thức, không khẳng định dữ liệu
        định chế. Đánh giá theo từng câu và tách tiếp theo dấu phẩy/liên từ
        tương phản để câu phủ định không miễn trừ mệnh đề khẳng định cùng
        câu (ví dụ: 'Em không có điểm chuẩn, nhưng điểm chuẩn ngành Cơ điện
        tử IUH là 24.5.')."""
        raw = answer or ""
        parts = []
        for chunk in self._SENTENCE_SPLIT_RE.split(raw):
            for piece in self._CLAUSE_SPLIT_RE.split(chunk):
                piece = piece.strip()
                if piece:
                    parts.append(piece)
        if not parts:
            return False
        for sentence in parts:
            normalized = normalize_search_text(sentence)
            if not any(
                pattern.search(normalized)
                for pattern in self._NEGATIVE_EVIDENCE_PATTERNS
            ):
                return False
        return True

    def validate(
        self,
        answer: str,
        context: str = "",
        *,
        allow_domain_knowledge: bool = False,
    ) -> GuardDecision:
        if not (answer or "").strip():
            return GuardDecision(False, "empty_answer")
        if any(pattern.search(answer) for pattern in self._SECRET_PATTERNS):
            return GuardDecision(False, "sensitive_output_detected")
        normalized_answer = normalize_search_text(answer)
        critical_hit = any(
            re.search(pattern, normalized_answer, flags=re.IGNORECASE)
            for pattern in _CRITICAL_FACT_PATTERNS
        )
        if allow_domain_knowledge:
            if critical_hit or any(
                pattern.search(answer) for pattern in self._INSTITUTIONAL_CLAIM_PATTERNS
            ):
                if self._is_negative_evidence_disclaimer(answer):
                    return GuardDecision(True, "approved_domain_knowledge")
                grounded, reason = answer_is_grounded_strict(answer, context)
                if not grounded:
                    return GuardDecision(False, f"unsupported_institutional_claim:{reason}")
            return GuardDecision(True, "approved_domain_knowledge")
        if critical_hit and not context.strip():
            if self._is_negative_evidence_disclaimer(answer):
                return GuardDecision(True, "approved_domain_knowledge")
            grounded, reason = answer_is_grounded_strict(answer, context)
            if not grounded:
                return GuardDecision(False, f"unsupported_institutional_claim:{reason}")
        grounded, reason = answer_is_grounded(answer, context)
        return GuardDecision(grounded, reason)
