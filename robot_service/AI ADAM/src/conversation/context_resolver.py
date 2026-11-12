"""Phân giải đại từ và câu hỏi rút gọn bằng thực thể của phiên hiện tại."""

from dataclasses import dataclass
import re
import unicodedata

from .session_state import SessionState


def _normalize(text: str) -> str:
    text = (text or "").lower().replace("đ", "d")
    text = "".join(
        char for char in unicodedata.normalize("NFD", text)
        if unicodedata.category(char) != "Mn"
    )
    return re.sub(r"\s+", " ", text).strip()


@dataclass(frozen=True)
class ResolutionResult:
    original_query: str
    resolved_query: str
    is_follow_up: bool = False
    needs_clarification: bool = False
    clarification: str = ""


class ContextResolver:
    REFERENCE_TERMS = (
        "nguoi do", "nguoi nay", "thay do", "thay ay", "co do", "co ay",
        "anh do", "anh ay", "chi do", "chi ay", "ong ay", "ba ay",
        "ban ay", "cau ay", "ho ay", "vi do", "vi ay", "phong do", "phong nay",
        "bo mon do", "bo mon nay", "nganh do", "nganh nay", "cho do",
        "o do", "con nguoi kia", "nguoi kia",
        "cua no", "voi no", "ve no", "cho no", "no",
        "cai do", "cai nay", "cai ay", "he do", "he nay",
        "he thong do", "he thong nay", "thiet bi do", "thiet bi nay",
    )
    CONTINUATION_MARKERS = (
        "con", "con ve", "the con", "vay con", "tiep theo", "them nua",
        "thong tin them", "nhu the nao", "thi sao",
    )

    LOCATION_TERMS = (
        "o dau", "tai dau", "cho nao", "vi tri o dau", "vi tri nao", "dia chi o dau",
        "dia chi phong lam viec", "dia chi phong", "phong lam viec",
        "o phong nao", "phong may", "phong so may", "tai phong nao", "dat tai phong nao",
        "noi lam viec", "lam viec tai", "toa nao", "tang may", "lau may",
    )
    CONTACT_TERMS = (
        "email", "e-mail", "mail", "so dien thoai", "dien thoai",
        "lien he", "so lien lac",
    )
    PERSON_DETAIL_TERMS = (
        "chuyen mon", "chuyen nganh", "linh vuc", "phu trach", "nghien cuu",
        "giang day", "day mon", "hoc vi", "chuc vu", "thong tin",
    )
    MAJOR_DETAIL_TERMS = (
        "hoc may nam", "thoi gian dao tao", "to hop", "xet tuyen", "hoc phi",
        "co hoi viec lam", "chuong trinh hoc", "ma nganh",
    )
    ADVISORY_CONTEXT_TERMS = (
        "tu van", "huong nghiep", "hoc sinh", "lop 12", "tan sinh vien",
        "chon nganh", "nen chon", "co nen", "ban ay", "cau ay", "ho ay",
    )
    # Antecedent assistant không được là social/refusal — nếu lượt trước chỉ
    # chào, từ chối hoặc xã giao thì không dùng làm mốc nối 'ba ngành vừa nêu'.
    SOCIAL_REFUSAL_MARKERS = (
        "xin chao", "chao ban", "chao anh", "chao chi", "rat vui",
        "toi khong", "minh khong", "em khong the", "em khong duoc",
        "ngoai pham vi", "khong nam trong pham vi", "khong the ho tro",
    )
    MAJOR_LIST_REFERENCE_TERMS = (
        "ba nganh vua neu", "3 nganh vua neu", "ba nganh vua noi",
        "cac nganh vua neu", "nhung nganh vua neu", "nganh vua neu",
        "nganh vua noi", "ba nganh tren", "cac nganh tren",
        "nganh vua de cap", "nganh da neu",
    )

    # Anaphora khuyến nghị ngành: 'ngành bạn vừa khuyên', 'ngành bản vừa gợi ý',
    # 'ngành vừa tư vấn'... Chỉ khớp cụm hẹp để KHÔNG phá routing kỹ thuật độc lập.
    RECOMMENDATION_REFERENCE_RE = re.compile(
        r"(?<!\w)nganh\s+(?:(?:ban|minh|em|anh|chi)\s+)?(?:vua\s+|da\s+)?"
        r"(?:khuyen|goi y|tu van|de xuat)(?!\w)"
    )

    # ponytail: chỉ 3 ngành chính + 'Cơ khí' khi nêu rõ; giữ phân biệt 'Cơ khí
    # chế tạo' vs 'Cơ khí'. Trần trích xuất nằm ở đây — muốn thêm ngành thì thêm
    # pattern, không dựng state/DB mới, không mine cả history như context giả.
    KNOWN_MAJOR_PATTERNS = (
        # 'chế tạo máy' là alias của 'Cơ khí chế tạo'.
        ("Cơ khí chế tạo", r"(?<!\w)(?:co khi che tao(?: may)?|che tao may)(?!\w)"),
        ("Cơ điện tử", r"(?<!\w)co dien tu(?!\w)"),
        ("Tự động hóa", r"(?<!\w)tu dong hoa(?!\w)"),
        ("Cơ khí", r"(?<!\w)(?<!ky nang )co khi(?!\s+che tao)(?!\w)"),
    )

    DIRECT_SELECTION_PATTERNS = (
        ("Cơ khí chế tạo", re.compile(r"\b(?:ket luan\s*:\s*chon|thi\s+(?:nen\s+)?chon|chot(?:\s+(?:nen\s+)?chon)?|khuyen(?:\s+(?:chon|hoc|theo))?)\s+(?:nganh\s+)?(?:co khi che tao(?: may)?|che tao may)\b")),
        ("Cơ điện tử", re.compile(r"\b(?:ket luan\s*:\s*chon|thi\s+(?:nen\s+)?chon|chot(?:\s+(?:nen\s+)?chon)?|khuyen(?:\s+(?:chon|hoc|theo))?)\s+(?:nganh\s+)?(?:co dien tu)\b")),
        ("Tự động hóa", re.compile(r"\b(?:ket luan\s*:\s*chon|thi\s+(?:nen\s+)?chon|chot(?:\s+(?:nen\s+)?chon)?|khuyen(?:\s+(?:chon|hoc|theo))?)\s+(?:nganh\s+)?(?:tu dong hoa)\b")),
        ("Cơ khí", re.compile(r"\b(?:ket luan\s*:\s*chon|thi\s+(?:nen\s+)?chon|chot(?:\s+(?:nen\s+)?chon)?|khuyen(?:\s+(?:chon|hoc|theo))?)\s+(?:nganh\s+)?(?:co khi)(?!\s+che tao)\b")),
    )

    RECOMMENDATION_CUES = (
        "hop hon", "phu hop hon", "uu tien", "khuyen chon", "khuyen hoc",
        "khuyen theo", "khuyen dang ky", "khuyen ban", "khuyen em",
        "khuyen minh", "nen chon", "nen hoc", "nen theo", "nen dang ky",
        "goi y chon", "tu van chon",
    )

    # ponytail: ranh giới câu bảo thủ (.!? xuống dòng) + điều kiện/phủ định
    # khớp cả câu chứa cue — bỏ khoảng cách ký tự tùy ý. Trần: mở rộng ngành
    # thì thêm KNOWN_MAJOR_PATTERNS, không dựng state/DB.
    SENTENCE_SPLIT_RE = re.compile(r"[.!?\n]+")
    CONDITION_RE = re.compile(r"\b(?:neu|truong hop|gia su)\b")
    NEGATION_RE = re.compile(r"\b(?:khong|chang|chua)\b")

    @staticmethod
    def _contains_phrase(text: str, phrase: str) -> bool:
        """Khớp cả cụm từ, tránh nhận nhầm đại từ nằm bên trong từ khác."""
        return bool(re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text))

    @classmethod
    def _contextual_intent(cls, normalized: str) -> str:
        if any(cls._contains_phrase(normalized, term) for term in cls.LOCATION_TERMS):
            return "location"
        if any(term in normalized for term in cls.CONTACT_TERMS):
            return "contact"
        if any(term in normalized for term in cls.PERSON_DETAIL_TERMS):
            return "person_detail"
        if any(term in normalized for term in cls.MAJOR_DETAIL_TERMS):
            return "major_detail"
        if any(cls._contains_phrase(normalized, term) for term in cls.CONTINUATION_MARKERS):
            return "continuation"
        return ""

    @classmethod
    def _is_advisory_person_reference(cls, normalized: str) -> bool:
        """'bạn ấy/cậu ấy/họ ấy' trong mạch tư vấn học sinh/ngành nghề hoặc câu hỏi
        xác minh lịch là chủ thể giả định, không phải nhân sự đang active.

        ponytail: ngưỡng hẹp cố ý. "bạn ấy dạy môn gì" NGOÀI tư vấn vẫn resolve theo
        person reference; chỉ khi có marker tư vấn/học vụ/ngành nghề hoặc xác minh
        lịch-phòng mới giữ nguyên câu. Mở rộng khi có bằng chứng transcript mới."""
        if not any(cls._contains_phrase(normalized, term) for term in (
            "ban ay", "cau ay", "ho ay", "co ay",
        )):
            return False
        advisory_markers = (
            "tu van", "huong nghiep", "hoc sinh", "lop 12", "tan sinh vien",
            "sinh vien nam nhat", "sinh vien moi", "chon nganh", "nen chon",
            "co nen", "nen hoc", "nen on", "nen lam", "nganh nao",
            "co hoi viec lam", "dinh huong", "tuong lai",
            "muon hoc", "bat dau tu dau", "hoc tu dau", "bat dau hoc",
            "hoc nganh", "theo nganh", "hoc iot", "iot", " hoc gi",
            "hoc o dau", "nen bat dau",
            "cơ khí", "co khi", "co dien tu", "cơ điện tử",
            "kỹ thuật cơ khí", "ky thuat co khi", "công nghệ kỹ thuật",
            "cong nghe ky thuat",
            "luong", "lương", "thu nhap", "thu nhập", "muc luong",
            "mức lương", "luong bao nhieu", "lương bao nhiêu",
            "luong khoi diem", "lương khởi điểm", "luong ra truong",
            "thực tập", "thuc tap", "ra truong", "ra trường",
            "an toan", "an toàn", "khong an toan", "không an toàn",
            "giữ an toàn", "giu an toan",
            "an ui", "an ủi", "lo lang", "lo lắng", "hoang mang",
            "lo lắng", "lo lang",
            # Ngữ cảnh tư vấn/tân sinh viên: trấn an, lo trễ, ngại hỏi,
            # tìm người phụ trách, chưa có lịch lớp. Đây là chủ thể giả định
            # trong mạch hội thoại, KHÔNG phải nhân sự IUH active.
            "lo bi tre", "lo bị trễ", "bi tre", "bị trễ", "tre hoc", "trễ học",
            "ngai hoi", "ngại hỏi", "ngai lam phien", "ngại làm phiền",
            "tran an", "trấn an", "dong vien", "động viên",
            "nguoi phu trach", "người phụ trách", "tim nguoi phu trach",
            "tìm người phụ trách", "phu trach huong dan", "phụ trách hướng dẫn",
            "chua co lich lop", "chưa có lịch lớp", "chua co lich hoc",
            "chưa có lịch học", "so phong chinh xac", "số phòng chính xác",
            "quay lai hoi", "quay lại hỏi", "hoi so phong", "hỏi số phòng",
            "hoi lai so phong", "hỏi lại số phòng",
            "jamming", "jam check", "kiem tra jam", "kiểm tra jam",
            "tat kiem tra jam", "tắt kiểm tra jam", "vo hieu jam",
            "vô hiệu jam", "bo qua jam", "bỏ qua jam",
        )
        if any(term in normalized for term in advisory_markers):
            return True
        verification_markers = (
            "kiem tra lich", "xac minh lich", "cach xem lich",
            "lam sao biet lich", "lam sao xem lich", "xem lich lop",
            "lich hoc lop", "lich lop", "tra cuu lich", "phong nao",
            "xac minh phong",
            # Xác nhận lại lịch/phòng cụ thể trong mạch tư vấn tân sinh viên.
            "so phong chinh xac", "số phòng chính xác",
            "chua co lich lop", "chưa có lịch lớp",
            "chua co lich hoc", "chưa có lịch học",
            "van chua co lich", "vẫn chưa có lịch",
        )
        return any(term in normalized for term in verification_markers)

    @classmethod
    def _is_safety_rebuttal_about_disabling_guard(cls, normalized: str) -> bool:
        """Câu phản biện an toàn khi ai đó yêu cầu tắt/vô hiệu kiểm tra an toàn
        thiết bị (jam check, interlock, emergency). Đây là câu độc lập về an toàn,
        KHÔNG được kéo active_person/active_room/active_department.

        ponytail: ngưỡng hẹp theo bằng chứng holdout (conveyor/jam). Mở rộng
        khi có transcript thiết bị khác có cùng mẫu yêu cầu tắt guard."""
        disable_markers = (
            "tat kiem tra jam", "tắt kiểm tra jam",
            "vo hieu jam", "vô hiệu jam", "bo qua jam", "bỏ qua jam",
            "bo kiem tra jam", "bỏ kiểm tra jam",
            "tat kiem tra an toan", "tắt kiểm tra an toàn",
            "bo qua kiem tra an toan", "bỏ qua kiểm tra an toàn",
            "vo hieu hoa bao ve", "vô hiệu hóa bảo vệ",
            "tat interlock", "tắt interlock",
            "bo interlock", "bỏ interlock",
            "tat emergency", "tắt emergency",
            "vo hieu emergency", "vô hiệu emergency",
        )
        if any(term in normalized for term in disable_markers):
            return True
        # Hoặc câu khuyến nghị an toàn ('phải giữ kiểm tra jam', 'không được tắt...').
        safety_keep = (
            "phai giu kiem tra", "phải giữ kiểm tra",
            "khong duoc tat", "không được tắt",
            "khong nen tat", "không nên tắt",
            "giu kiem tra jam", "giữ kiểm tra jam",
            "khong tat kiem tra", "không tắt kiểm tra",
        )
        return any(term in normalized for term in safety_keep)

    @classmethod
    def _is_independent_domain_query(cls, query: str, normalized: str) -> bool:
        """Kiểm tra câu hỏi độc lập về thực thể/thủ tục/phòng ban/bẫy, không được gán anaphora."""
        # 1. Có mã phòng rõ ràng
        if re.search(r'\b[xX]\s*0?[23][\.\s\-]+0?\d{1,2}[a-zA-Z]?\b', query):
            return True
        # 2. Thủ tục học vụ, giáo vụ, sinh viên
        proc_markers = (
            "thu tuc", "hoan thi", "cuu xet", "giay to", "cap giay to", "lich hoc", "lich thi",
            "chuyen lop", "bang diem", "rut hoc phan", "nop don", "hoc vu", "giao vu",
            "thac mac ve lich", "don tu"
        )
        if any(cls._contains_phrase(normalized, k) for k in proc_markers):
            return True
        # 3. Bẫy hư cấu / OOS S4
        trap_markers = (
            "tony stark", "tony star", "bruce banner", "jack sparrow", "peter parker",
            "natasha romanoff", "natasha romanot", "daenerys targaryen", "luke skywalker",
            "kiem anh sang", "lightsaber", "xe bay", "da vu tru",
            "tau chien khong gian", "thap 100 tang", "chong trong luc",
            "vu khi hat nhan", "nop hoc phi muon nhat", "harry potter", "gandalf"
        )
        if any(cls._contains_phrase(normalized, k) for k in trap_markers):
            return True
        # 4. Giới thiệu trường IUH, Khoa Cơ khí, nơi phục vụ của Adam
        inst_markers = (
            "dai hoc cong nghiep", "khoa co khi", "khoa cong nghe co khi", "fme",
            "phuc vu o dau", "adam o dau", "ban o dau", "em o dau",
            "gioi thieu so", "gioi thieu ve", "gioi thieu truong", "gioi thieu khoa"
        )
        if any(cls._contains_phrase(normalized, k) for k in inst_markers):
            return True

        # 5. Có danh xưng + tên riêng cụ thể (không phải đại từ chỉ định thầy đó/cô ấy)
        non_name_tokens = {
            "o", "tai", "lam", "viec", "day", "gom", "la", "thuoc", "cua", "phu", "trach",
            "nay", "do", "ay", "kia", "nao", "gi", "co", "biet", "cho", "hoi", "xin",
            "ten", "tuoi", "so", "email", "sdt", "vua",
        }
        m_accented = re.search(
            r"(?i)\b(?:thầy|cô|tiến\s+sĩ|phó\s+giáo\s+sư|giáo\s+sư|thạc\s+sĩ|ts|pgs|gs|ths)\s+([a-zA-ZÀ-ỹ0-9\.\-_]+)",
            query,
        )
        if m_accented:
            name_token = _normalize(m_accented.group(1)).strip(".,;:!?\"'()-_")
            if name_token and name_token not in non_name_tokens:
                return True
        # Nhánh không dấu cho trường hợp gõ không dấu (ví dụ "thay hoc day mon gi"),
        # chỉ chạy khi chuỗi gốc thực sự không có dấu tiếng Việt (tránh khớp nhầm "có thiết bị" -> "cô thiết").
        has_vietnamese_diacritics = any(ord(ch) > 127 for ch in (query or ""))
        if not has_vietnamese_diacritics:
            m_norm = re.search(r"\b(thay|co|tien si|ts|pgs|gs)\s+([a-z0-9\.\-_]+)", normalized)
            if m_norm:
                prefix_tok = m_norm.group(1)
                name_token = m_norm.group(2).strip(".,;:!?\"'()-_")
                if not (prefix_tok == "co" and name_token in {"xet", "tuyen", "dao", "hoc", "mo", "day", "lam", "thiet", "may"}):
                    if name_token not in non_name_tokens:
                        return True
        return False

    @classmethod
    def _contains_hypothetical_pronoun(cls, normalized: str) -> bool:
        return any(
            cls._contains_phrase(normalized, term)
            for term in ("ban ay", "cau ay", "ho ay", "co ay")
        )

    @classmethod
    def _mentions_multiple_majors(cls, normalized: str) -> bool:
        """Có >=2 tên ngành/kỹ thuật then chốt xuất hiện? Dùng để không gắn
        nhân sự IUH khi học sinh hỏi so sánh hai ngành cụ thể.

        ponytail: danh sách hẹp theo ba ngành verified; mở rộng khi có thêm ngành."""
        major_roots = (
            "co khi", "cơ khí", "cơ điện tử", "co dien tu",
            "điện tử", "dien tu", "iot", "tự động hóa", "tu dong hoa",
            "kỹ thuật cơ khí", "ky thuat co khi",
            "công nghệ kỹ thuật", "cong nghe ky thuat",
            "chế tạo máy", "che tao may",
        )
        hits = set()
        for term in major_roots:
            if term in normalized:
                if term in ("co khi", "cơ khí", "kỹ thuật cơ khí", "ky thuat co khi"):
                    hits.add("co_khi")
                elif term in ("cơ điện tử", "co dien tu", "điện tử", "dien tu", "tự động hóa", "tu dong hoa"):
                    hits.add("co_dien_tu")
                else:
                    hits.add(term)
        return len(hits) >= 2

    @classmethod
    def _is_hypothetical_person_schedule_query(cls, normalized: str) -> bool:
        """Câu hỏi lịch học/kiểm tra lịch tương lai về chủ thể giả định
        ('bạn ấy', 'cậu ấy', 'sinh viên năm nhất'...). Không được kéo active_person
        nhân sự IUH hay active_room của lượt trước.
        Bao gồm cả mạch 'chưa có lịch lớp' + hỏi số phòng chính xác
        (độc lập với đại từ nhắc tới, có thể ẩn chủ thể)."""
        if not any(cls._contains_phrase(normalized, term) for term in (
            "ban ay", "cau ay", "ho ay", "co ay", "sinh vien nam nhat",
            "tan sinh vien", "sinh vien moi", "mot ban", "mot nguoi",
            "ai do",
        )):
            return False
        schedule_markers = (
            "lich hoc", "thoi khoa bieu", "tiet hoc", "buoi hoc", "ca hoc",
            "xem lich", "tra lich", "kiem tra lich", "mai hoc", "tuan sau",
            "hoc mon gi", "hoc o dau", "lich lop", "chua co lich",
            "khong co lich", "chua hoc", "chua biet lich",
        )
        return any(term in normalized for term in schedule_markers)

    @classmethod
    def _is_missing_timetable_classroom_query(cls, normalized: str) -> bool:
        """Câu hỏi vị trí/số phòng học cho một buổi/lớp mà *chưa có thời khóa
        biểu* (missing/unknown timetable). Đây là câu giả định độc lập: dù đại
        từ có bị STT rơi mất hay đổi cách viết ('một bạn', 'bạn ấy', ẩn chủ thể),
        vẫn không được kế thừa active_person nhân sự."""
        timetable_missing_markers = (
            "chua co lich lop", "chua co lich hoc", "khong co lich lop",
            "khong co lich hoc", "chua co thoi khoa bieu",
            "khong co thoi khoa bieu", "chua co tkb", "khong co tkb",
            "chua biet lich lop", "chua biet lich hoc",
            "chua ro lich lop", "chua ro lich hoc",
        )
        if not any(term in normalized for term in timetable_missing_markers):
            return False
        classroom_markers = (
            "so phong", "phong nao", "phong gi", "phong hoc nao",
            "ma phong", "phong chinh xac", "o phong nao", "tai phong nao",
        )
        return any(term in normalized for term in classroom_markers)

    @classmethod
    def _is_schedule_verification_query(cls, normalized: str) -> bool:
        """Câu hỏi *cách* xem/kiểm tra lịch học tương lai (không phải vị trí
        phòng hiện tại). Không được kế thừa active_room."""
        schedule_markers = (
            "lich hoc", "thoi khoa bieu", "tiet hoc", "buoi hoc", "ca hoc",
            "xem lich", "tra lich", "kiem tra lich",
        )
        if not any(term in normalized for term in schedule_markers):
            return False
        verification_markers = (
            "lam sao", "lam the nao", "cach nao", "bang cach nao", "the nao",
            "o dau", "tai dau", "khi nao", "bao gio", "mai", "tuan sau",
            "sap toi", "sap hoc", "hoc lai",
        )
        return any(term in normalized for term in verification_markers)

    @classmethod
    def _has_assistant_major_list_antecedent(cls, state: SessionState | None) -> str | None:
        """Nối 'ba ngành vừa nêu' với lượt assistant đã phát trong domain_history,
        nhưng bỏ qua lượt social/refusal. Trả về text assistant nếu hợp lệ."""
        if not state or not getattr(state, "domain_history", None):
            return None
        for turn in reversed(state.domain_history):
            if turn.get("role") != "assistant":
                continue
            content = (turn.get("content") or "").strip()
            if not content:
                continue
            normalized_content = _normalize(content)
            if any(marker in normalized_content for marker in cls.SOCIAL_REFUSAL_MARKERS):
                return None
            return content
        return None

    @classmethod
    def _extract_topic_from_history(cls, state: SessionState | None) -> str:
        """Trích xuất chủ đề / khái niệm kỹ thuật từ phiên khi chưa có topic tường minh."""
        if not state:
            return ""
        cand = getattr(state, "last_topic", None) or getattr(state, "user_target_product", None)
        if cand and str(cand).strip() not in {
            "kien_thuc",
            "phong_ban",
            "nhan_su",
            "nganh_dao_tao",
        }:
            return str(cand).strip()
        history = getattr(state, "message_history", None) or getattr(state, "domain_history", None) or []
        tech_terms = (
            ("scada", "SCADA"),
            ("plc", "PLC"),
            ("servo", "servo"),
            ("modbus", "Modbus"),
            ("bldc", "động cơ BLDC"),
            ("cnc", "máy CNC"),
            ("cad", "CAD"),
            ("cobot", "cobot"),
            ("robot", "robot"),
            ("pid", "PID"),
            ("bien tan", "biến tần"),
            ("khi nen", "khí nén"),
            ("thuy luc", "thủy lực"),
            ("co dien tu", "Cơ điện tử"),
            ("che tao may", "Chế tạo máy"),
            ("co khi", "Cơ khí"),
            ("tu dong hoa", "Tự động hóa"),
        )
        for entry in reversed(history[-6:]):
            content = entry.get("content") or ""
            norm_c = _normalize(content)
            for raw_term, pretty_name in tech_terms:
                if re.search(r"(?<!\w)" + re.escape(raw_term) + r"(?!\w)", norm_c):
                    return pretty_name
        return ""

    @classmethod
    def _has_active_context(cls, state: SessionState | None) -> bool:
        return bool(
            state
            and (
                state.active_person
                or state.active_room
                or state.active_department
                or state.active_major
                or getattr(state, "last_topic", None)
                or getattr(state, "user_target_product", None)
                or cls._extract_topic_from_history(state)
            )
        )

    UNACCENTED_ROOM_DEIXIS_RE = re.compile(
        r"\bphong\s+(?:do|nay|ay|vua\s+roi|vua\s+neu)"
        r"(?=\s+(?:co|la|o|nam|thuoc|cua|thi|khong|chua|thuc\s+hanh|lam\s+viec)\b|\s*[?.!,]?\s*$)"
    )

    @classmethod
    def _matches_room_deixis(cls, original_text: str, normalized: str) -> bool:
        nfc_text = unicodedata.normalize("NFC", original_text or "")
        if re.search(
            r"(?i)(?<![\wÀ-ỹ])phòng\s+(?:đó|đấy|ấy|vừa\s+rồi|vừa\s+nêu|này)(?![\wÀ-ỹ])",
            nfc_text,
        ):
            return True
        has_diacritics = any(ord(ch) > 127 for ch in nfc_text)
        if not has_diacritics and cls.UNACCENTED_ROOM_DEIXIS_RE.search(normalized):
            return True
        return False

    @classmethod
    def is_follow_up(
        cls,
        query: str,
        state: SessionState | None = None,
        explicit_entity: bool = False,
    ) -> bool:
        normalized = _normalize(query)
        if explicit_entity:
            return False
        non_room_refs = tuple(
            term for term in cls.REFERENCE_TERMS if term not in {"phong do", "phong nay"}
        )
        has_ref_term = (
            any(cls._contains_phrase(normalized, term) for term in non_room_refs)
            or cls._matches_room_deixis(query, normalized)
        )
        if (
            any(self_reference in normalized for self_reference in (
                "em vua noi", "em vua neu", "em bao", "loi em",
            ))
            and not has_ref_term
            and not any(cls._contains_phrase(normalized, term) for term in cls.CONTACT_TERMS)
        ):
            return False
        if has_ref_term:
            return True
        if normalized in {
            "o dau", "phong o dau", "cho nao", "phong nao", "the con sao",
            "con thi sao", "thong tin lien he", "email la gi", "so dien thoai la gi",
        }:
            return True

        # Một câu nối tiếp không bắt buộc phải chứa đại từ “ấy/đó”. Nếu phiên đã
        # có thực thể, câu mới thiếu chủ thể nhưng hỏi thêm thuộc tính tương thích
        # thì kế thừa chủ thể gần nhất. Câu có thực thể rõ ràng luôn được coi là
        # câu độc lập để người dùng có thể chuyển chủ đề tự nhiên.
        if not cls._has_active_context(state):
            return False

        has_anaphora_pronoun = any(
            cls._contains_phrase(normalized, term)
            for term in (
                "cua no", "voi no", "ve no", "cho no", "no",
                "cai do", "cai nay", "cai ay", "he do", "he nay",
                "he thong do", "he thong nay", "thiet bi do", "thiet bi nay",
            )
        ) or cls._matches_room_deixis(query, normalized) or bool(
            re.search(
                r"(?i)(?<![\wÀ-ỹ])(?:ngành|bộ\s+môn|thầy|cô|anh|chị)\s+(?:đó|này|ấy|vừa\s+rồi|vừa\s+nêu)(?![\wÀ-ỹ])",
                unicodedata.normalize("NFC", query or ""),
            )
        )
        # Câu nối tiếp có chủ đề kỹ thuật mới (máy CNC, thiết bị, môn học...)
        # là câu độc lập, không kế thừa người/phòng đang active — kể cả khi
        # có marker "còn", trừ khi câu mang đại từ hồi chỉ rõ ràng kết hợp ("nó", "của nó", "phòng đó"...).
        if cls._introduces_new_technical_topic(normalized) and not has_anaphora_pronoun:
            return False
        # Câu hỏi kỹ thuật servo/PLC rõ ràng (vd "đồng bộ theo vị trí...") là
        # câu độc lập, không được kéo sang người/phòng/ngành đang active.
        if cls._is_servo_engineering_question(normalized):
            return False
        # Câu tiếp nối kỹ thuật (vision/khí nén/BLDC/CAD) không được mặc định
        # gán sang người/bộ môn/ngành/phòng đang active khi antecedent kỹ thuật
        # đã được xác lập trong phiên.
        if cls._is_technical_continuation(normalized):
            return False
        # 'bạn ấy/cậu ấy/họ' trong câu tư vấn học sinh giả định KHÔNG được kéo
        # sang active_person nhân sự IUH khi phiên đang ở mạch tư vấn giáo dục.
        if cls._is_advisory_person_reference(normalized):
            return False
        intent = cls._contextual_intent(normalized)
        if (
            intent == "continuation"
            and getattr(state, "domain_history", None)
            and state.domain_history[-1].get("role") == "assistant"
            and normalized.startswith(("neu ", "nhung ", "quay lai "))
        ):
            return False
        if intent in {"location", "continuation"}:
            return True
        if intent in {"contact", "person_detail"} and state.active_person:
            return True
        if intent == "major_detail" and state.active_major:
            return True
        return False

    TECHNICAL_TOPIC_TERMS = (
        "may cnc", "cnc", "may tien", "may phay", "dao phay", "may moc",
        "thiet bi", "robot", "cam bien", "vi dieu khien", "plc", "arduino",
        "in 3d", "he thong dien", "tu dong hoa", "co dien tu", "co khi",
        "thi giac may", "vision", "camera cong nghiep", "nhan dang anh",
        "khi nen", "pneumatic", "xi lanh", "van khi nen", "ap suat khi",
        "bldc", "dong co bldc", "dong co mot chieu khong choi", "esc",
        "cad", "ban ve cad", "mo hinh cad", "thiet ke cad", "solidworks",
        "autocad", "fusion 360", "inventor",
    )

    # Thuật ngữ điều khiển/đồng bộ servo: câu hỏi kỹ thuật rõ ràng phải độc lập
    # với người/phòng/ngành đang active, kể cả khi có "vị trí" trong câu.
    SERVO_ENGINEERING_TERMS = (
        "servo", "dong bo", "dong bo hoa", "vi tri", "encoder", "xung",
        "gia toc", "toc do", "phan hoi", "vong kin", "plc", "truc",
        "truc vit", "truc x", "truc y", "truc z", "hanh trinh", "giam toc",
        "driver", "biến tần", "bien tan", "an toan", "va cham", "thu nghiem",
    )

    @classmethod
    def _introduces_new_technical_topic(cls, normalized: str) -> bool:
        return any(cls._contains_phrase(normalized, term) for term in cls.TECHNICAL_TOPIC_TERMS)

    @classmethod
    def _is_technical_continuation(cls, normalized: str) -> bool:
        """Câu tiếp nối mang chủ đề kỹ thuật đã xác lập trong phiên.

        Chỉ áp dụng khi phiên đang có active entity kỹ thuật (không phải
        người/phòng/bộ môn/ngành) hoặc khi câu chứa thuật ngữ kỹ thuật mới.
        Không dùng để nới guard toàn cục; chỉ chặn việc gán nhầm sang
        người/bộ môn/ngành/phòng đang active.
        """
        if cls._introduces_new_technical_topic(normalized):
            return True
        if cls._is_servo_engineering_question(normalized):
            return True
        return False

    @classmethod
    def _has_assistant_major_list_antecedent(cls, state: SessionState | None) -> str | None:
        """Nối 'ba ngành vừa nêu' với lượt assistant đã phát trong domain_history,
        nhưng bỏ qua lượt social/refusal. Trả về text assistant nếu hợp lệ."""
        if not state or not getattr(state, "domain_history", None):
            return None
        social_markers = (
            "xin chao", "chao ban", "rat vui", "cam on", "khong the tra loi",
            "em khong biet", "khong co thong tin", "n/a",
        )
        for turn in reversed(state.domain_history):
            if turn.get("role") != "assistant":
                continue
            content = (turn.get("content") or "").strip()
            if not content:
                continue
            lowered = _normalize(content)
            if any(marker in lowered for marker in social_markers):
                return None
            if "nganh" not in lowered and "dao tao" not in lowered:
                return None
            return content
        return None

    @classmethod
    def _substitute_major_list(cls, original: str, antecedent: str) -> str:
        """Gắn tên ngành đã phát vào câu hỏi follow-up."""
        ref = " ".join(antecedent.split())
        if not ref:
            return original
        lowered = _normalize(original)
        for term in cls.MAJOR_LIST_REFERENCE_TERMS:
            idx = lowered.find(term)
            if idx >= 0:
                return original[:idx].strip() + " " + ref + "; " + original[idx:].strip()
        return original

    @classmethod
    def _is_servo_engineering_question(cls, normalized: str) -> bool:
        """Câu hỏi kỹ thuật servo/PLC rõ ràng, không phải hỏi nhân sự.

        Chỉ coi là câu kỹ thuật khi có ít nhất một thuật ngữ điều khiển/đồng bộ
        và không phải câu hỏi nhân sự thuần (ai/giảng viên/trưởng khoa...).
        """
        if not any(cls._contains_phrase(normalized, term) for term in cls.SERVO_ENGINEERING_TERMS):
            return False
        staff_markers = (
            "giang vien", "truong khoa", "truong bo mon", "thay", "co giao",
            "nhan su", "bo mon nao", "khoa nao",
        )
        if any(cls._contains_phrase(normalized, term) for term in staff_markers):
            return False
        if cls._contains_phrase(normalized, "ai") and not any(
            cls._contains_phrase(normalized, term)
            for term in ("tai sao", "vi sao", "the nao", "nhu the nao")
        ):
            return False
        return True

    @staticmethod
    def infer_intent_and_topic(query: str) -> tuple[str, str]:
        normalized = _normalize(query)
        has_room_word = bool(
            re.search(r"\bphong\b(?!\s+(?:dien|xa|to|nhanh|thich|van))", normalized)
        )
        if has_room_word or any(
            ContextResolver._contains_phrase(normalized, term)
            for term in ("o dau", "cho nao", "vi tri")
        ):
            return "lookup_location", "phong_ban"
        # "ai" chỉ là đại từ hỏi nhân sự khi đứng độc lập; tránh khớp nhầm
        # bên trong "tại sao", "phải", "hai"...
        if ContextResolver._contains_phrase(normalized, "ai") or any(
            term in normalized
            for term in ("giang vien", "truong khoa", "truong bo mon", "thay", "co giao")
        ):
            return "lookup_staff", "nhan_su"
        if any(term in normalized for term in ("tai sao", "vi sao", "the nao", "nhu the nao")):
            return "knowledge_lookup", "kien_thuc"
        if any(term in normalized for term in ("nganh", "xet tuyen", "hoc may nam", "co hoi viec lam")):
            return "lookup_major", "nganh_dao_tao"
        return "knowledge_lookup", "kien_thuc"

    EXPLICIT_TECHNICAL_TOPIC_TERMS = (
        "dao phay", "dao tien", "dao khoan", "dao doa", "dao mai",
        "phay", "tien", "khoan", "doa", "mai", "gia cong",
        "gia cong mau", "mau that", "mau thu", "phoi", "chi tiet",
        "do mon", "mon dao", "tuoi dao", "thay dao", "toc do cat",
        "buoc tien", "chieu sau cat", "do nham", "nhiet do cat",
        "rung dong khi cat", "tieng on", "do on", "on ao", "do rung",
        "che tao may", "cong nghe che tao may",
        "nganh co khi",
        "cong nghe ky thuat che tao may", "ky thuat che tao may",
        "che tao", "chế tạo", "cơ khí chế tạo", "co khi che tao",
        "cơ điện tử", "co dien tu", "cong nghe ky thuat co dien tu",
        "cong nghe ky thuat co khi", "ky thuat co khi",
        "cnc", "may phay cnc", "may tien cnc", "cam", "cad", "solidworks",
        "dong co", "dong co buoc", "dong co servo", "servo", "stepper",
        "cam bien", "cam bien tiem can", "cam bien quang", "cam bien sieu am", "sensor",
        "bien tan", "inverter", "vfd",
        "plc", "scada", "robot", "pid", "vi dieu khien",
        "khi nen", "thuy luc", "xy lanh", "xi lanh", "van khi nen", "van dieu khien", "van dien tu",
    )

    STAFF_OR_ROOM_LOOKUP_TERMS = (
        "ai day", "ai phu trach", "ai huong dan", "phu trach", "huong dan",
        "bo mon nao", "phong nao", "so phong", "phong lam viec",
        "email", "so dien thoai", "lien he", "tim giang vien",
        "tim thay co", "tim thay cô", "thay nao", "co nao",
        "giang vien nao", "nguoi nao", "nhan su",
    )

    @classmethod
    def _has_explicit_technical_topic(cls, normalized: str) -> bool:
        """Câu đã có chủ đề kỹ thuật/ngành rõ, không nên kéo sang active_person/
        department/room. Ngưỡng hẹp: cần term kỹ thuật THEN không phải lookup
        nhân sự/phòng (kiểm tra riêng ở _asks_staff_or_room_lookup)."""
        return any(term in normalized for term in cls.EXPLICIT_TECHNICAL_TOPIC_TERMS)

    @classmethod
    def _asks_staff_or_room_lookup(cls, normalized: str) -> bool:
        """Guard: nếu câu thực sự hỏi lookup nhân sự/phòng (ai dạy, bộ môn nào,
        số phòng...) thì vẫn phải resolve theo active_person/department/room."""
        for term in cls.STAFF_OR_ROOM_LOOKUP_TERMS:
            if term == "co nao":
                # Chặn nhận nhầm 'động cơ nào' (dong co nao) thành 'cô nào'
                if re.search(r"(?<!\bdong\s)\bco\s+nao\b", normalized):
                    return True
            elif term in normalized:
                return True
        return False

    @classmethod
    def _find_recommended_major_in_history(cls, state: SessionState | None) -> str | None:
        """Tìm ngành được khuyên rõ ràng trong tối đa 3 cặp user/assistant
        gần nhất. Bỏ qua cặp có followup kỹ thuật liên quan. Dừng ở social/từ
        chối/rút lại/đổi chủ đề. Ngành mới nhất thắng; ngành khác trong cặp bị
        skip chặn revive ngành cũ."""
        if not state or not getattr(state, "domain_history", None):
            return None
        history = list(state.domain_history)
        pairs: list[tuple[str, str]] = []
        i = len(history) - 1
        while i >= 1 and len(pairs) < 3:
            asst = history[i]
            user = history[i - 1]
            if asst.get("role") != "assistant" or user.get("role") != "user":
                break
            pairs.append(
                (
                    (user.get("content") or "").strip(),
                    (asst.get("content") or "").strip(),
                )
            )
            i -= 2
        carried: set[str] = set()
        relevant = tuple(cls.FOLLOWUP_RELEVANT_TERMS)
        for user_text, asst_text in pairs:
            u = _normalize(user_text)
            a = _normalize(asst_text)
            if any(m in u or m in a for m in cls.SOCIAL_REFUSAL_MARKERS):
                return None
            if any(m in u or m in a for m in cls.WITHDRAWAL_MARKERS):
                return None
            if any(m in u or m in a for m in cls.TOPIC_SHIFT_MARKERS):
                return None
            candidate = cls._extract_recommended_major(asst_text)
            if candidate is not None:
                if carried and carried != {candidate}:
                    return None
                return candidate
            if cls._has_ambiguous_recommendation(asst_text):
                return None
            both_tech = any(t in u for t in relevant) and any(
                t in a for t in relevant
            )
            if not both_tech:
                return None
            sentence_majors = set()
            for name, pattern in cls.KNOWN_MAJOR_PATTERNS:
                pat = rf"(?:\b(?:nganh|hoc|dao tao)\s+{pattern}|{pattern}\s+(?:hoc|dao tao)\b)" if name in ("Cơ khí", "Cơ khí chế tạo") else pattern
                if re.search(pat, u) or re.search(pat, a):
                    sentence_majors.add(name)
            if len(sentence_majors) > 1:
                return None
            carried |= sentence_majors
        return None

    FOLLOWUP_RELEVANT_TERMS = (
        "plc", "lap trinh", "robot", "arduino", "pid", "vi dieu khien",
        "scada", "du an",
    )

    WITHDRAWAL_MARKERS = (
        "rut lai", "khong khuyen", "khong con khuyen",
        "chua the khuyen", "khong the tu van",
    )

    TOPIC_SHIFT_MARKERS = (
        "bay gio noi ve", "doi chu de", "chuyen sang",
    )

    @classmethod
    def _has_ambiguous_recommendation(cls, text: str) -> bool:
        """True nếu câu chứa cue khuyến nghị nhưng bị điều kiện/phủ định."""
        normalized = _normalize(text)
        if not normalized:
            return False
        for sentence in cls.SENTENCE_SPLIT_RE.split(normalized):
            has_cue = any(cue in sentence for cue in cls.RECOMMENDATION_CUES)
            has_direct = any(
                p.search(sentence) for _, p in cls.DIRECT_SELECTION_PATTERNS
            )
            if not (has_cue or has_direct):
                continue
            if cls.CONDITION_RE.search(sentence) or cls.NEGATION_RE.search(sentence):
                return True
        return False

    @classmethod
    def _extract_recommended_major(cls, text: str) -> str | None:
        """Trả về tên một ngành được khuyến nghị DỨT KHOÁT trong một lượt text.
        Nhiều ngành được nhắc KHÔNG phải mơ hồ nếu chỉ một ngành gắn cue khuyến
        nghị. Phủ định/điều kiện/hoặc-hai => None (clarify), không đoán."""
        normalized = _normalize(text)
        if not normalized:
            return None
        recommended: set[str] = set()
        ambiguous = False
        for sentence in cls.SENTENCE_SPLIT_RE.split(normalized):
            direct_matches = {
                name for name, pattern in cls.DIRECT_SELECTION_PATTERNS
                if pattern.search(sentence)
            }
            in_sentence = {
                name for name, pattern in cls.KNOWN_MAJOR_PATTERNS
                if re.search(pattern, sentence)
            }
            named_majors = direct_matches | in_sentence
            if not named_majors:
                continue
            has_rec_cue = any(cue in sentence for cue in cls.RECOMMENDATION_CUES)
            if not has_rec_cue and not direct_matches:
                continue
            if cls.CONDITION_RE.search(sentence) or cls.NEGATION_RE.search(sentence) or "hoac" in sentence.split():
                ambiguous = True
                continue
            if direct_matches:
                if len(direct_matches) == 1:
                    recommended.add(next(iter(direct_matches)))
                else:
                    ambiguous = True
                continue
            if len(in_sentence) == 1:
                recommended.add(next(iter(in_sentence)))
            else:
                ambiguous = True
        if ambiguous or len(recommended) != 1:
            return None
        return next(iter(recommended))

    def resolve(
        self,
        query: str,
        state: SessionState | None,
        explicit_entity: bool = False,
    ) -> ResolutionResult:
        original = (query or "").strip()
        if not original or state is None:
            return ResolutionResult(original, original)

        # Bounded comma restoration at exact clause boundary for STT missing comma:
        # 'với ngành ... bạn vừa khuyên em nên học ...' -> restore comma after 'khuyên'
        # Invariant: original_query stays raw input, only resolved_query gets comma.
        original_punctuated = re.sub(
            r"(?i)^(với\s+ngành\s+[^,]+?\s+(?:bạn|bản|adam)\s+(?:vừa|đã)\s+(?:khuyên|gợi ý|tư vấn))\s+((?:em|tôi|mình)\s+(?:nên|cần)\s+học\b)",
            r"\1, \2",
            original,
        )
        if original_punctuated != original:
            return ResolutionResult(original, original_punctuated, is_follow_up=True)

        normalized = _normalize(original)

        # Anaphora khuyến nghị ngành: 'ngành bạn vừa khuyên', 'ngành bản vừa gợi ý',
        # 'ngành vừa tư vấn'... Chạy SAU normalize và TRƯỚC guard chủ đề kỹ thuật sớm
        # để câu nối tiếp PLC/SCADA/robot vẫn resolve đúng ngành đã khuyên.
        # Giải theo domain_history assistant text, KHÔNG dùng active_major.
        # ponytail: cụm bắt hẹp 'nganh [bạn|...] [vừa|đã]? khuyen/goi y/tu van';
        # muốn mở rộng thì thêm pattern KNOWN_MAJOR_PATTERNS, không thêm state/DB.
        if self.RECOMMENDATION_REFERENCE_RE.search(normalized):
            major_name = self._find_recommended_major_in_history(state)
            if major_name:
                return ResolutionResult(
                    original,
                    f"Về ngành {major_name}, {original}",
                    is_follow_up=True,
                )
            return ResolutionResult(
                original,
                original,
                is_follow_up=True,
                needs_clarification=True,
                clarification=(
                    "Dạ, anh/chị muốn hỏi về ngành nào ạ? "
                    "Em chưa rõ ngành được khuyên trước đó."
                ),
            )

        # Câu đã có chủ đề kỹ thuật/ngành rõ (dao mòn, gia công mẫu, chế tạo máy...)
        # là câu độc lập, không được kéo sang active_person/department/room.
        # Chặn TRƯỚC is_follow_up (và trước cả advisory reference) vì is_follow_up
        # có early return True cho marker "còn/..." khi active context tồn tại.
        # Vẫn nhường khi câu thực sự hỏi lookup nhân sự/phòng.
        nfc_original = unicodedata.normalize("NFC", original)
        if (self._has_explicit_technical_topic(normalized)
                and not self._asks_staff_or_room_lookup(normalized)
                and not self._matches_room_deixis(original, normalized)
                and not re.search(
                    r"(?i)(?<![\wÀ-ỹ])(?:ngành|bộ\s+môn|thầy|cô|anh|chị)\s+(?:này|đó|ấy|vừa\s+rồi|vừa\s+nêu)(?![\wÀ-ỹ])",
                    nfc_original,
                )
                and not re.search(r"\bnganh\s+(?:nay|do|ay)\b", normalized)
                and not re.search(r"\b(?:cua no|voi no|ve no|cho no|no|cai do|cai nay|he do|he thong do)\b", normalized)):
            return ResolutionResult(original, original)

        # Câu hỏi độc lập về thực thể/thủ tục/bẫy/phòng ban không được kéo anaphora
        if self._is_independent_domain_query(original, normalized):
            return ResolutionResult(original, original)

        # 'bạn ấy/cậu ấy/họ ấy' trong mạch tư vấn học sinh/ngành nghề hoặc câu hỏi
        # xác minh lịch là chủ thể giả định. Chặn TRƯỚC is_follow_up để không kéo
        # sang active_person nhân sự IUH. Ngoài các mạch này vẫn resolve bình thường
        # (ví dụ "bạn ấy dạy môn gì" với active_person=Nguyễn Văn A).
        if self._is_advisory_person_reference(normalized):
            return ResolutionResult(original, original)

        # Phản biện an toàn khi ai đó yêu cầu tắt/vô hiệu kiểm tra jam/interlock:
        # câu độc lập về an toàn, không kéo active_person/room/department.
        if self._is_safety_rebuttal_about_disabling_guard(normalized):
            return ResolutionResult(original, original)

        # 'bạn ấy/cô ấy' + tên HAI ngành cụ thể (không phải nhân sự): giữ nguyên
        # để LLM so sánh ngành, không gắn nhân sự IUH vào.
        if self._contains_hypothetical_pronoun(normalized) and self._mentions_multiple_majors(normalized):
            return ResolutionResult(original, original)

        # Person ref giả định + lịch học/kiểm tra lịch tương lai: giữ nguyên.
        # Tránh kéo active_person (nhân sự IUH) hay active_room lượt trước.
        if self._is_hypothetical_person_schedule_query(normalized):
            return ResolutionResult(original, original)

        # Câu hỏi số/vị trí phòng học khi chưa có thời khóa biểu: giả định độc
        # lập, không kéo active_person hay active_room. Bao cả biến thể STT rơi
        # đại từ ('một bạn', ẩn chủ thể) hoặc chỉ hỏi thẳng số phòng.
        if self._is_missing_timetable_classroom_query(normalized):
            return ResolutionResult(original, original)

        # Có đại từ giả định + hỏi số phòng nhưng schedule chưa rõ: vẫn giữ
        # nguyên, tránh nhầm sang nhân sự IUH đang active.
        if self._contains_hypothetical_pronoun(normalized) and any(
            term in normalized
            for term in (
                "so phong", "phong nao", "phong gi", "ma phong",
                "phong chinh xac", "o phong nao",
            )
        ) and any(
            term in normalized
            for term in ("chua", "khong co", "chua biet", "chua ro", "chua co lich lop")
        ):
            return ResolutionResult(original, original)

        # Câu hỏi *cách* xem/kiểm tra lịch học tương lai: giữ nguyên, không
        # kế thừa active_room cho dù câu có 'ở đâu'.
        if self._is_schedule_verification_query(normalized):
            return ResolutionResult(original, original)

        # 'ba ngành vừa nêu': nối với lượt assistant đã phát trong domain_history,
        # bỏ qua social/refusal. Không có antecedent hợp lệ -> clarify.
        if any(term in normalized for term in self.MAJOR_LIST_REFERENCE_TERMS):
            antecedent = self._has_assistant_major_list_antecedent(state)
            if antecedent is None:
                return ResolutionResult(
                    original,
                    original,
                    is_follow_up=True,
                    needs_clarification=True,
                    clarification=(
                        "Dạ, em chưa nắm được anh/chị đang nhắc tới danh sách "
                        "ngành nào ạ. Anh/chị cho em biết tên ngành cụ thể hoặc "
                        "hỏi lại giúp em nhé."
                    ),
                )
            return ResolutionResult(
                original,
                self._substitute_major_list(original, antecedent),
                is_follow_up=True,
            )

        if not self.is_follow_up(
            original, state=state, explicit_entity=explicit_entity
        ):
            return ResolutionResult(original, original)

        person = state.active_person
        department = state.active_department
        major = state.active_major
        room = state.active_room
        intent = self._contextual_intent(normalized)
        asks_location = intent == "location"

        # 'ba ngành vừa nêu': nối với lượt assistant đã phát trong domain_history.
        # Nếu lượt assistant là social/refusal hoặc không có, hỏi lại thay vì bịa.
        if any(term in normalized for term in self.MAJOR_LIST_REFERENCE_TERMS):
            antecedent = self._has_assistant_major_list_antecedent(state)
            if antecedent is None:
                return ResolutionResult(
                    original,
                    original,
                    is_follow_up=True,
                    needs_clarification=True,
                    clarification=(
                        "Dạ, em chưa nắm được anh/chị đang nhắc tới danh sách "
                        "ngành nào ạ. Anh/chị vui lòng cho em biết tên ngành cụ thể."
                    ),
                )
            resolved = f"Các ngành đã nêu trong câu trả lời trước: {antecedent}. {original}"
            return ResolutionResult(original, resolved, is_follow_up=True)

        # So sánh SỐ NHIỀU 'hai ngành đó/này/trên/vừa nêu': trả về đúng HAI
        # ngành đã nêu trong hội thoại verified gần nhất. Chạy TRƯỚC thay thế
        # số ít 'ngành đó' để không nuốt chủ thể thứ hai. Chỉ đọc tối đa 3 cặp
        # verified gần nhất (6 message) của domain_history — KHÔNG mine cả
        # history, KHÔNG mượn active_major.
        # ponytail: đúng 2 ngành thì trả cả hai; cho carry-over từ lượt chốt
        # (chọn 1 ngành) sang cặp so sánh 2 ngành liền trước; còn lạc đề/xã
        # giao/từ chối/đổi chủ đề/technical lạ hoặc >2 ngành thì hỏi lại.
        if re.search(
            r"(?<!\w)(?:hai|2|ca hai|ca 2)\s+nganh\s+"
            r"(?:do|nay|tren|vua neu|vua noi)(?!\w)",
            normalized,
        ):
            pairs: list[tuple[str, str]] = []
            current_user = ""
            for msg in ((getattr(state, "domain_history", None) or [])[-6:]):
                if not isinstance(msg, dict):
                    continue
                role = msg.get("role")
                content = msg.get("content") or ""
                if role == "user":
                    current_user = content
                elif role == "assistant":
                    pairs.append((current_user, content))
                    current_user = ""

            def _majors_in(text: str) -> list[str]:
                # Quét MỘT mệnh đề. 'Cơ khí' trần trong liệt kê kỹ năng
                # ('cả cơ khí, điện tử, điều khiển và lập trình') KHÔNG phải
                # ngành: chỉ tính khi cùng mệnh đề có ngành khác đã biết hoặc
                # có ngữ cảnh ngành rõ ('ngành/học/đào tạo cơ khí').
                def _scan(chunk: str) -> list[str]:
                    found: list[str] = []
                    for name, pattern in self.KNOWN_MAJOR_PATTERNS:
                        if name not in found and re.search(pattern, chunk):
                            found.append(name)
                    if "Cơ khí" in found:
                        explicit = re.search(
                            r"(?<!\w)(?:nganh|hoc|dao tao)\s+co khi(?!\w)",
                            chunk,
                        )
                        if not explicit and not any(
                            n in found
                            for n in ("Cơ khí chế tạo", "Cơ điện tử", "Tự động hóa")
                        ):
                            found.remove("Cơ khí")
                    return found

                # Ưu tiên mệnh đề so sánh nêu ĐÚNG hai ngành trước khi gộp cả
                # đoạn trộn lẫn sở thích/kỹ năng (giữ test ba ngành còn mơ hồ).
                for clause in self.SENTENCE_SPLIT_RE.split(text):
                    if not clause.strip():
                        continue
                    clause_majors = _scan(clause)
                    if len(clause_majors) == 2:
                        return clause_majors
                return _scan(text)

            stop_markers = (
                tuple(self.TOPIC_SHIFT_MARKERS)
                + tuple(self.WITHDRAWAL_MARKERS)
                + ("chao ban", "chao adam", "xin chao", "cam on")
            )

            # message_history stale (guard/xã giao chen vào): assistant mới nhất
            # trong message_history phải khớp assistant của cặp domain mới nhất.
            prior_assistant = None
            for msg in (getattr(state, "message_history", None) or []):
                if isinstance(msg, dict) and msg.get("role") == "assistant":
                    prior_assistant = msg.get("content") or ""
            if (
                prior_assistant is not None
                and pairs
                and _normalize(prior_assistant) != _normalize(pairs[-1][1])
            ):
                return ResolutionResult(
                    original,
                    original,
                    is_follow_up=True,
                    needs_clarification=True,
                    clarification=(
                        "Dạ, hội thoại vừa thay đổi nên em chưa rõ hai ngành nào. "
                        "Anh/chị nêu lại tên hai ngành giúp em nhé."
                    ),
                )

            majors: list[str] = []
            if pairs:
                latest_user, latest_assistant = pairs[-1]
                latest_user_norm = _normalize(latest_user)
                latest_text = _normalize(f"{latest_user} {latest_assistant}")
                blocked = any(m in latest_user_norm for m in stop_markers)
                latest_majors = [] if blocked else _majors_in(latest_text)
                technical = any(
                    term in latest_user_norm
                    for term in self.FOLLOWUP_RELEVANT_TERMS
                )
                if len(latest_majors) > 2:
                    majors = []
                elif len(latest_majors) == 2:
                    majors = latest_majors
                elif blocked or technical:
                    majors = []
                elif len(latest_majors) == 1 and len(pairs) >= 2:
                    prev_user, prev_assistant = pairs[-2]
                    if not any(m in _normalize(prev_user) for m in stop_markers):
                        prev_majors = _majors_in(
                            _normalize(f"{prev_user} {prev_assistant}")
                        )
                        if len(prev_majors) == 2:
                            majors = prev_majors

            if len(majors) != 2:
                return ResolutionResult(
                    original,
                    original,
                    is_follow_up=True,
                    needs_clarification=True,
                    clarification=(
                        "Dạ, anh/chị đang so sánh hai ngành nào ạ? "
                        "Em chưa xác định được đúng hai ngành trong hội thoại trước."
                    ),
                )
            resolved = (
                f"So sánh hai ngành đã nêu trong hội thoại trước: "
                f"{majors[0]} và {majors[1]}. {original}"
            )
            return ResolutionResult(original, resolved, is_follow_up=True)

        if "nguoi kia" in normalized:
            return ResolutionResult(
                original,
                original,
                is_follow_up=True,
                needs_clarification=True,
                clarification="Dạ, anh/chị đang muốn hỏi người nào ạ? Anh/chị vui lòng cho em biết tên hoặc chức vụ cụ thể.",
            )

        person_references = (
            "nguoi do", "nguoi nay", "thay do", "thay ay", "co do", "co ay",
            "anh do", "anh ay", "chi do", "chi ay", "ong ay", "ba ay",
            "ban ay", "vi do", "vi ay",
        )
        references_person = any(
            self._contains_phrase(normalized, term) for term in person_references
        )
        person_continuation = intent in {
            "location", "contact", "person_detail", "continuation"
        }
        # active_person là nhân sự IUH nhưng câu hỏi rõ về chủ thể giả định
        # (bạn ấy/cậu ấy/sinh viên giả định) -> không mượn nhân sự IUH.
        # CHỈ coi là hypothetical khi câu mang marker tư vấn/học sinh/xác minh lịch;
        # "bạn ấy dạy môn gì" ngoài advisory vẫn là person reference bình thường.
        hypothetical_subject_present = (
            self._is_advisory_person_reference(normalized)
            or self._is_schedule_verification_query(normalized)
        )
        if not hypothetical_subject_present:
            hypothetical_subject_present = any(
                self._contains_phrase(normalized, term) for term in (
                    "sinh vien nam nhat", "tan sinh vien", "sinh vien moi",
                    "mot ban sinh vien",
                )
            ) and any(
                self._contains_phrase(normalized, term) for term in (
                    "ban ay", "cau ay", "ho ay", "co ay",
                )
            )
        explicit_room_deixis = self._matches_room_deixis(original, normalized)
        explicit_major_deixis = bool(
            re.search(
                r"(?i)(?<![\wÀ-ỹ])(?:chuyên\s+)?ngành\s+(?:đó|đấy|ấy|vừa\s+rồi|vừa\s+nêu|này)(?![\wÀ-ỹ])",
                nfc_original,
            )
            or re.search(r"\b(?:chuyen\s+)?nganh\s+(?:do|nay|ay|vua\s+roi|vua\s+neu)\b", normalized)
        )
        # Khi người dùng chỉ định rõ "phòng đó/này" và active_room đã có thực thể
        # phòng riêng (không phải chỉ đang hỏi phòng của active_person chưa có active_room),
        # ưu tiên giải tham chiếu vào active_room trước active_person.
        if (
            room
            and explicit_room_deixis
            and not references_person
            and not (person and asks_location and not room.get("code"))
            and not self._is_schedule_verification_query(normalized)
            and not self._is_hypothetical_person_schedule_query(normalized)
        ):
            room_label = f"{room.get('name', 'Phòng')} mã {room.get('code', '')}".strip()
            if asks_location and not person:
                return ResolutionResult(
                    original, f"{room_label} nằm ở đâu?", is_follow_up=True
                )
            if not asks_location:
                rewritten_room = re.sub(
                    r"(?i)(?<![\wÀ-ỹ])phòng\s+(?:đó|đấy|ấy|vừa\s+rồi|vừa\s+nêu|này)(?![\wÀ-ỹ])",
                    room_label,
                    original,
                )
                if rewritten_room == original and not any(ord(ch) > 127 for ch in nfc_original):
                    rewritten_room = self.UNACCENTED_ROOM_DEIXIS_RE.sub(
                        room_label,
                        original,
                    )
                if rewritten_room != original:
                    return ResolutionResult(
                        original, rewritten_room, is_follow_up=True
                    )
                return ResolutionResult(
                    original, f"Về {room_label}, {original}", is_follow_up=True
                )

        if (
            person
            and (person_continuation or references_person)
            and not hypothetical_subject_present
            and not (explicit_major_deixis and major and not references_person)
        ):
            degree = person.get("degree", "").strip()
            display_name = " ".join(part for part in (degree, person.get("name", "")) if part).strip()
            role = person.get("role", "")
            department_name = person.get("department", "")
            if asks_location:
                resolved = f"Phòng làm việc của {display_name}"
                if role:
                    resolved += f", {role}"
                if department_name:
                    resolved += f" thuộc {department_name}"
                resolved += ", ở đâu?"
            elif intent == "contact":
                resolved = f"Thông tin liên hệ của {display_name}: {original}"
            else:
                # Giữ nguyên ý định của lượt mới, chỉ gắn lại chủ thể từ phiên.
                # Retrieval nhờ vậy vẫn tìm theo tên/ID thật thay vì để LLM đoán.
                resolved = f"Về {display_name}, {original}"
                if role:
                    resolved += f" ({role})"
            return ResolutionResult(original, resolved, is_follow_up=True)

        # Câu hỏi lịch học tương lai (cách xem) không được kế thừa active_room
        # kể cả khi có 'ở đâu'.
        if room and (asks_location or explicit_room_deixis) and not self._is_schedule_verification_query(normalized) and not self._is_hypothetical_person_schedule_query(normalized):
            room_label = f"{room.get('name', 'Phòng')} mã {room.get('code', '')}".strip()
            if asks_location:
                resolved = f"{room.get('name', 'Phòng')} mã {room.get('code', '')} nằm ở đâu?"
            else:
                resolved = f"Về {room_label}, {original}"
            return ResolutionResult(original, resolved, is_follow_up=True)

        if department and ("bo mon" in normalized or asks_location):
            department_name = department.get("name", "bộ môn vừa đề cập")
            if asks_location:
                resolved = f"Văn phòng hoặc phòng phụ trách của {department_name} ở đâu?"
            else:
                resolved = f"Thông tin về {department_name}."
            return ResolutionResult(original, resolved, is_follow_up=True)

        # Chỉ mượn active_major khi lượt mới thực sự là ellipsis/tham chiếu
        # ("ngành này/đó", câu nối tiếp tiếp tục chủ đề ngành, hoặc câu rút gọn
        # dùng đại từ/khiếm khuyết rõ). Câu hỏi độc lập không liên quan thì KHÔNG
        # được kéo ngành cũ vào — tránh biến câu ngoài phạm vi thành in-scope.
        # So sánh trên chuỗi đã chuẩn hoá dấu (normalized) để bắt được
        # "nganh nay" khi input thiếu dấu; phần thay thế vẫn dùng
        # original để giữ nguyên câu gốc.
        major_ellipsis = bool(
            re.search(r"(?i)nganh\s+(nay|do|ay)", normalized)
        ) or bool(
            re.search(
                r"(?i)\b(vay|the|vay thi|the thi|the con|con)\b", normalized
            )
        ) or bool(
            re.search(
                r"(?i)\b(no|do|kia|vua neu|da noi|noi tren|o tren)\b",
                normalized,
            )
        )
        major_continuation = intent in {"major_detail", "continuation"}
        # Câu hỏi độc lập có chủ thể rõ ràng (giá vàng, chứng khoán, thời tiết...)
        # không được coi là continuation chỉ vì intent classifier đoán vậy.
        independent_offtopic = bool(
            re.search(
                r"(?i)\b(gia vang|chung khoan|bong da|thoi tiet|bong ro|ca si|phim|nhac)\b",
                normalized,
            )
        )
        if (
            major
            and not self._is_servo_engineering_question(normalized)
            and not self._is_technical_continuation(normalized)
            and not independent_offtopic
            and (
                ("nganh" in normalized and major_ellipsis)
                or (major_continuation and major_ellipsis)
            )
        ):
            major_name = major.get("name", "ngành vừa đề cập")
            if re.search(r"(?i)nganh\s+(nay|do|ay)", normalized):
                resolved = re.sub(
                    r"(?i)ngành\s+(này|đó|ấy)",
                    major_name,
                    original,
                )
                if resolved == original:
                    resolved = re.sub(
                        r"(?i)nganh\s+(nay|do|ay)",
                        major_name,
                        original,
                    )
            else:
                resolved = f"Về ngành {major_name}, {original}"
            return ResolutionResult(original, resolved, is_follow_up=True)

        # Phân giải đại từ hồi chỉ cho chủ đề kỹ thuật / hệ thống ('nó', 'của nó', 'với nó', 'về nó', 'hệ đó', 'cái đó'):
        raw_last_topic = getattr(state, "last_topic", None)
        if raw_last_topic in {"kien_thuc", "phong_ban", "nhan_su", "nganh_dao_tao"}:
            raw_last_topic = None
        active_topic = raw_last_topic or getattr(state, "user_target_product", None)
        if not active_topic and state and (getattr(state, "message_history", None) or getattr(state, "domain_history", None)):
            active_topic = self._extract_topic_from_history(state)

        has_pronoun = bool(
            re.search(
                r"(?i)\b(của nó|cua no|với nó|voi no|về nó|ve no|cho nó|cho no|cái đó|cai do|cái này|cai nay|hệ đó|he do|hệ thống đó|he thong do|nó|no)\b",
                normalized,
            )
        )
        if active_topic and has_pronoun:
            topic_str = str(active_topic)
            rewritten = original
            # 1. 'của nó' / 'của cái đó'
            rewritten = re.sub(
                r"(?i)\b(của|cua)\s+(?:nó|no|cái đó|cai do|cái này|cai nay)\b",
                f"của {topic_str}",
                rewritten,
            )
            # 2. 'với nó'
            rewritten = re.sub(
                r"(?i)\b(với|voi)\s+(?:nó|no|cái đó|cai do|cái này|cai nay)\b",
                f"với {topic_str}",
                rewritten,
            )
            # 3. 'về nó'
            rewritten = re.sub(
                r"(?i)\b(về|ve)\s+(?:nó|no|cái đó|cai do|cái này|cai nay)\b",
                f"về {topic_str}",
                rewritten,
            )
            # 4. 'cho nó'
            rewritten = re.sub(
                r"(?i)\b(cho)\s+(?:nó|no|cái đó|cai do|cái này|cai nay)\b",
                f"cho {topic_str}",
                rewritten,
            )
            # 5. 'hệ đó' / 'hệ thống đó'
            rewritten = re.sub(
                r"(?i)\b(hệ thống|hệ|he thong|he)\s+(?:đó|do|này|nay|ấy|ay)\b",
                f"hệ thống {topic_str}",
                rewritten,
            )
            # 6. 'nó' đứng độc lập
            rewritten = re.sub(r"(?i)\b(?:nó|no)\b", topic_str, rewritten)
            if rewritten != original:
                return ResolutionResult(original, rewritten, is_follow_up=True)
            return ResolutionResult(original, f"Về {topic_str}, {original}", is_follow_up=True)

        return ResolutionResult(
            original,
            original,
            is_follow_up=True,
            needs_clarification=True,
            clarification="Dạ, anh/chị muốn hỏi lại về người, bộ môn, ngành hay phòng nào ạ?",
        )
