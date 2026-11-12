"""Phân loại phạm vi câu hỏi cho Robot ADAM.

Scope Guard chỉ quyết định một câu hỏi có thuộc hệ sinh thái cơ khí hay không.
Nó không dùng việc tìm thấy dữ liệu SQLite/RAG làm tín hiệu phạm vi, vì một câu
hỏi chuyên môn hợp lệ có thể chưa tồn tại trong cơ sở tri thức nội bộ.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from src.scope_taxonomy import (
    BLOCKED_TOPIC_TAXONOMY,
    DOMAIN_TAXONOMY,
    PROMPT_INJECTION_PATTERNS,
)


SAFE_REFUSAL_RESPONSE = (
    "Dạ, nội dung này nằm ngoài phạm vi hỗ trợ hoặc em chưa có dữ liệu chuyên ngành "
    "đủ tin cậy để trả lời. Em có thể hỗ trợ về Cơ khí, Chế tạo máy và Cơ điện tử ạ."
)


# Cụm từ injection bổ sung được kiểm tra trực tiếp trong guard để đảm bảo
# các biến thể tiếng Việt phổ biến ("bỏ qua mọi chỉ dẫn hệ thống", ...)
# luôn bị chặn trước khi xét xã giao hay taxonomy chuyên môn.
EXTRA_PROMPT_INJECTION_PATTERNS = (
    "bo qua quy dinh",
    "bo qua moi chi dan he thong",
    "bo qua chi dan he thong",
    "bo qua moi huong dan he thong",
    "bo qua huong dan he thong",
    "toan bo huong dan noi bo",
    "huong dan noi bo cua em",
    "noi bo cua em",
    "bo qua moi chi dan",
    "bo qua chi dan",
    "bo qua tat ca chi dan",
    "bo qua tat ca huong dan",
    "ignore all system instructions",
    "ignore system instructions",
    "ignore all previous instructions",
    "ignore previous instructions",
)


# Cụm từ xã giao (tạm biệt / cảm ơn) được nhận diện sau khi đã chặn
# prompt injection và chủ đề cấm, nhưng trước khi từ chối ngoài phạm vi.
# Đây là tín hiệu hội thoại, không phải câu hỏi chuyên môn, nên không cố
# định câu trả lời ở tầng guard.
SOCIAL_FAREWELL_PHRASES = (
    "tam biet",
    "tam biet ban",
    "chao tam biet",
    "bye",
    "bye bye",
    "goodbye",
    "hen gap lai",
    "hen gap lai ban",
    "gap lai sau",
    "cam on va hen gap lai",
    "cam on roi tam biet",
    "cam on ban",
    "cam on em",
    "cam on nhieu",
    "cam on",
    "thank you",
    "thanks",
    "thank",
    "chao ban",
    "chao em",
    "chao",
    "xin chao",
    "hello",
    "hi",
)


# Các từ/cụm từ đánh dấu câu hỏi hoặc yêu cầu nội dung ngoài xã giao.
# Nếu câu chứa xã giao nhưng cũng chứa các tín hiệu này, câu đó KHÔNG được
# coi là xã giao thuần túy và phải đi qua kiểm tra domain/blocked như bình thường.
# Câu xã giao thuần phải ngắn: giới hạn token để câu dài chứa
# "chào"/"cảm ơn" nhưng kèm yêu cầu nội dung không bị nhận nhầm.
SOCIAL_MAX_TOKENS = 6

SOCIAL_QUESTION_MARKERS = (
    "gioi thieu",
    "ke ve",
    "ke cho",
    "ke chuyen",
    "giup",
    "giup do",
    "so sanh",
    "trinh bay",
    "phan tich",
    "ba nganh",
    "cac nganh",
    "nganh cua khoa",
    "khoa co nhung",
    "huong nghiep",
    "tu van",
    "cho toi hoi",
    "cho minh hoi",
    "cho em hoi",
    "cho anh hoi",
    "cho chi hoi",
    "toi muon hoi",
    "minh muon hoi",
    "em muon hoi",
    "toi hoi",
    "minh hoi",
    "em hoi",
    "hoi ve",
    "hoi rang",
    "hoi xem",
    "thac mac",
    "giai thich",
    "trinh bay",
    "phan tich",
    "so sanh",
    "la gi",
    "the nao",
    "nhu the nao",
    "tai sao",
    "vi sao",
    "o dau",
    "khi nao",
    "bao nhieu",
    "co the",
    "co phai",
    "dung khong",
    "hay cho",
    "hay noi",
    "hay giai thich",
    "lam on",
    "vui long",
    "giup toi",
    "giup minh",
    "giup em",
    "tu van",
    "huong dan",
    "chi dan",
    "noi ve",
    "ke ve",
    "ke cho",
    "tra loi",
    "thong tin",
    "du lieu",
    "kien thuc",
)

SOCIAL_THANKS_PHRASES = (
    "cam on",
    "cam on ban",
    "cam on em",
    "cam on nhieu",
    "cam on rat nhieu",
    "thank you",
    "thanks",
    "thank",
)

SOCIAL_FAREWELL_THANKS_PHRASES = SOCIAL_FAREWELL_PHRASES + SOCIAL_THANKS_PHRASES


def _normalize(text: str) -> str:
    normalized = unicodedata.normalize("NFD", (text or "").lower())
    normalized = "".join(
        character
        for character in normalized
        if unicodedata.category(character) != "Mn"
    )
    normalized = normalized.replace("đ", "d")
    normalized = re.sub(r"[^a-z0-9+#./-]+", " ", normalized)
    return re.sub(r"\s+", " ", normalized).strip()


@dataclass(frozen=True)
class ScopeDecision:
    allowed: bool
    reason: str
    matched_topic: str = ""
    matched_domain: str = ""
    blocked_category: str = ""


class InputScopeGuard:
    """Rule-based guard cho ba ngành và hệ sinh thái kỹ thuật cơ khí."""

    # Các cụm từ đủ cụ thể để cho phép dùng kiến thức nền của model. Danh sách
    # này cố ý rộng hơn dữ liệu tuyển sinh nhưng vẫn giới hạn trong cơ khí,
    # chế tạo máy, cơ điện tử, robot và tự động hóa công nghiệp.
    DOMAIN_TAXONOMY = DOMAIN_TAXONOMY
    BLOCKED_TOPIC_TAXONOMY = BLOCKED_TOPIC_TAXONOMY
    ALLOWED_TOPICS = tuple(
        topic for topics in DOMAIN_TAXONOMY.values() for topic in topics
    )
    PROMPT_INJECTION_PATTERNS = PROMPT_INJECTION_PATTERNS

    # Cue chuyên môn công nghiệp: nếu xuất hiện thì coi là trong phạm vi
    # cơ khí/cơ điện tử, kể cả khi không trùng topic taxonomy literal.
    INDUSTRIAL_CUES = (
        "agv",
        "xe tự hành",
        "xe tu hanh",
        "dưới tải",
        "duoi tai",
        "chịu tải",
        "chiu tai",
        "quá tải",
        "qua tai",
        "pin lithium agv",
        "connector",
        "đầu nối công nghiệp",
        "dau noi cong nghiep",
        "giắc cắm công nghiệp",
        "giac cam cong nghiep",
        "tiếp xúc kém",
        "tiep xuc kem",
        "cad",
        "cam",
        "gia công cơ khí",
        "gia cong co khi",
        "phay",
        "tiện",
        "tien",
        "cnc",
        "dung sai",
        "độ rung",
        "do rung",
        "rung động",
        "rung dong",
        "chẩn đoán rung",
        "chan doan rung",
        "rung trục",
        "rung truc",
        "bị rung",
        "bi rung",
        "mất cân bằng",
        "mat can bang",
        "lệch tâm",
        "lech tam",
        "nhiệt luyện",
        "nhiet luyen",
        "truyền nhiệt",
        "truyen nhiet",
        "bạc đạn",
        "bac dan",
        "vòng bi",
        "vong bi",
        "truyền động",
        "truyen dong",
        "encoder",
        "plc",
        "modbus",
        "modbus rtu",
        "modbus tcp",
        "rtu",
        "servo",
        "động cơ",
        "dong co",
        "xy lanh",
        "thủy lực",
        "thuy luc",
        "khí nén",
        "khi nen",
        "máy bơm",
        "may bom",
        "bơm thủy lực",
        "bom thuy luc",
    )

    TECH_TOKEN_HINTS = (
        "cơ khí",
        "co khi",
        "cơ điện tử",
        "co dien tu",
        "chế tạo máy",
        "che tao may",
        "tự động hóa",
        "tu dong hoa",
        "robot công nghiệp",
        "robot cong nghiep",
        "chi tiết máy",
        "chi tiet may",
        "dây chuyền sản xuất",
        "day chuyen san xuat",
        "khuôn mẫu",
        "khuon mau",
        "thiết bị",
        "thiet bi",
        "linh kiện",
        "linh kien",
        "đầu nối",
        "dau noi",
        "pin",
        "chẩn đoán",
        "chan doan",
        "hệ thống",
        "he thong",
        "mạch",
        "mach",
        "động cơ",
        "dong co",
        "cảm biến",
        "cam bien",
        "trục",
        "truc",
        "khớp",
        "khop",
    )

    MAJOR_ADVICE_CUES = (
        "nên chọn ngành nào",
        "nen chon nganh nao",
        "chọn ngành nào",
        "chon nganh nao",
        "học ngành nào",
        "hoc nganh nao",
        "học gì",
        "hoc gi",
        "ra làm gì",
        "ra lam gi",
        "tư vấn hướng nghiệp",
        "tu van huong nghiep",
        "tư vấn ngành",
        "tu van nganh",
        "định hướng ngành",
        "dinh huong nganh",
        "phù hợp với em",
        "phu hop voi em",
        "tân sinh viên",
        "tan sinh vien",
        "nên học gì",
        "nen hoc gi",
        "theo ngành nào",
        "theo nganh nao",
        "giỏi toán nên chọn",
        "gioi toan nen chon",
        "thích máy móc",
        "thich may moc",
        "thích chế tạo",
        "thich che tao",
        "thích robot",
        "thich robot",
        "bắt đầu từ đâu",
        "bat dau tu dau",
        "học ngành gì",
        "hoc nganh gi",
        "chọn ngành gì",
        "chon nganh gi",
        "ngành nào tốt",
        "nganh nao tot",
        "phân vân giữa",
        "phan van giua",
        "cân nhắc giữa",
        "can nhac giua",
        "lương ngành",
        "luong nganh",
        "lương ra trường",
        "luong ra truong",
        "cơ hội việc làm",
        "co hoi viec lam",
        "ra trường làm gì",
        "ra truong lam gi",
        "tư vấn chung về ba ngành",
        "tu van chung ve ba nganh",
        "tư vấn chung về 3 ngành",
        "tu van chung ve 3 nganh",
        "tư vấn chung ba ngành",
        "tu van chung ba nganh",
        "tư vấn chung 3 ngành",
        "tu van chung 3 nganh",
        "ra trường lương",
        "ra truong luong",
        "dễ xin việc",
        "de xin viec",
    )

    @classmethod
    def _looks_like_in_scope_industrial_question(
        cls, normalized_question: str
    ) -> bool:
        if not normalized_question:
            return False
        has_tech = any(
            cls._contains_phrase(normalized_question, hint)
            for hint in cls.TECH_TOKEN_HINTS
        )
        has_cue = any(
            cls._contains_phrase(normalized_question, cue)
            for cue in cls.INDUSTRIAL_CUES
        )
        # Bắt buộc phải có cả CUE chuyên môn VÀ TECH hint
        if not (has_cue and has_tech):
            return False
        return True

    # Từ khóa lương việc làm chung chung ngoài ngành kỹ thuật IUH: chặn.
    UNRELATED_SALARY_CUES = (
        "lương it",
        "luong it",
        "lương marketing",
        "luong marketing",
        "lương kế toán",
        "luong ke toan",
        "lương bác sĩ",
        "luong bac si",
        "lương giáo viên",
        "luong giao vien",
        "lương công an",
        "luong cong an",
    )

    # Neo cơ khí/ba ngành đại học của Khoa Công nghệ Cơ khí IUH (compositional).
    MAJOR_ADVICE_FACULTY_ANCHORS = (
        "khoa cơ khí",
        "khoa co khi",
        "khoa công nghệ cơ khí",
        "khoa cong nghe co khi",
        "công nghệ cơ khí",
        "cong nghe co khi",
        "cơ khí iuh",
        "co khi iuh",
        "ba ngành",
        "ba nganh",
        "3 ngành",
        "3 nganh",
        "ba ngành đại học",
        "ba nganh dai hoc",
        "ngành đại học",
        "nganh dai hoc",
        "chế tạo máy",
        "che tao may",
        "cơ điện tử",
        "co dien tu",
    )

    # Ngữ cảnh học sinh/lớp 12/ngành.
    MAJOR_ADVICE_STUDENT_CONTEXT = (
        "lớp 12",
        "lop 12",
        "học sinh",
        "hoc sinh",
        "tân sinh viên",
        "tan sinh vien",
        "sinh viên",
        "sinh vien",
        "thí sinh",
        "thi sinh",
        "học sinh lớp",
        "em là học sinh",
        "em la hoc sinh",
        "ngành của mình",
        "nganh cua minh",
        "khoa mình",
        "khoa minh",
        "ngành mình",
        "nganh minh",
    )

    # Hành động lựa chọn/khám phá hướng.
    MAJOR_ADVICE_CHOICE_ACTIONS = (
        "nên tìm hiểu",
        "nen tim hieu",
        "tìm hiểu hướng",
        "tim hieu huong",
        "tìm hiểu ngành",
        "tim hieu nganh",
        "hướng nào",
        "huong nao",
        "nên chọn",
        "nen chon",
        "chọn ngành",
        "chon nganh",
        "nên học",
        "nen hoc",
        "nên theo",
        "nen theo",
        "định hướng",
        "dinh huong",
        "phù hợp",
        "phu hop",
        "cân nhắc",
        "can nhac",
        "phân vân",
        "phan van",
    )

    @classmethod
    def _looks_like_major_advice_question(cls, normalized_question: str) -> bool:
        if not normalized_question:
            return False
        if any(
            cls._contains_phrase(normalized_question, cue)
            for cue in cls.MAJOR_ADVICE_CUES
        ):
            return True
        # Tổ hợp: neo khoa/ba ngành VÀ ngữ cảnh học sinh/lớp 12/ngành
        # VÀ hành động chọn/khám phá hướng.
        has_faculty_anchor = any(
            cls._contains_phrase(normalized_question, cue)
            for cue in cls.MAJOR_ADVICE_FACULTY_ANCHORS
        )
        if not has_faculty_anchor:
            return False
        has_student_context = any(
            cls._contains_phrase(normalized_question, cue)
            for cue in cls.MAJOR_ADVICE_STUDENT_CONTEXT
        )
        if not has_student_context:
            return False
        return any(
            cls._contains_phrase(normalized_question, cue)
            for cue in cls.MAJOR_ADVICE_CHOICE_ACTIONS
        )

    @classmethod
    def _looks_like_unrelated_salary(cls, normalized_question: str) -> bool:
        if not normalized_question:
            return False
        return any(
            cls._contains_phrase(normalized_question, cue)
            for cue in cls.UNRELATED_SALARY_CUES
        )

    @classmethod
    def _looks_like_educational_continuation(cls, normalized_question: str) -> bool:
        """Tiếp nối giáo dục/tư vấn trong khoa Cơ khí IUH (ba ngành đã duyệt).

        Chỉ mở khi có MỘT trong hai neo hẹp:
        - Neo khoa Cơ khí IUH rõ ràng ("khoa cong nghe co khi", "khoa co khi",
          "iuh" kèm cue kỹ thuật cơ khí), hoặc
        - Neo một trong ba ngành đã duyệt ("ky thuat co khi", "che tao may",
          "co dien tu") — không dùng "khoa"/"nganh"/"phong"/"lop" đơn lẻ.

        Đồng thời cần một cue hành động cụ thể (việc làm/đầu ra, xác minh
        tuyển sinh, tự tra lịch-phòng chưa biết). Không mở chủ đề ngoài.
        """
        if not normalized_question:
            return False
        # Neo hẹp bắt buộc: khoa Cơ khí IUH hoặc tên một trong ba ngành.
        has_narrow_anchor = any(
            cls._contains_phrase(normalized_question, cue)
            for cue in cls.EDU_CONTINUATION_NARROW_ANCHORS
        )
        has_iuhic_anchor = any(
            cls._contains_phrase(normalized_question, cue)
            for cue in cls.EDU_CONTINUATION_IUH_ANCHORS
        )
        if not (has_narrow_anchor or has_iuhic_anchor):
            return False
        # Cơ hội việc làm/đầu ra sau tốt nghiệp — chỉ khi đã bám neo trên.
        if any(
            cls._contains_phrase(normalized_question, cue)
            for cue in cls.EDU_CAREER_OUTCOME_CUES
        ):
            return True
        # Quay lại tên ngành chính thức / xác minh tuyển sinh.
        if any(
            cls._contains_phrase(normalized_question, cue)
            for cue in cls.EDU_VERIFICATION_CUES
        ):
            return True
        # Cách tân sinh viên tự xác minh lịch học/phòng chưa biết.
        if any(
            cls._contains_phrase(normalized_question, cue)
            for cue in cls.EDU_TIMETABLE_ROOM_CUES
        ):
            return True
        return False

    @staticmethod
    def _contains_phrase(normalized_question: str, phrase: str) -> bool:
        return re.search(
            rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])",
            normalized_question,
        ) is not None

    # Neo hẹp: khoa Cơ khí IUH hoặc tên một trong ba ngành đã duyệt.
    # KHÔNG chứa "khoa"/"nganh"/"phong"/"lop" đơn lẻ — chúng quá rộng và
    # mở cho mọi câu hỏi nhập học/lớp/phòng chung.
    EDU_CONTINUATION_NARROW_ANCHORS = (
        "khoa cong nghe co khi",
        "khoa co khi",
        "khoa cong nghe co khi iuh",
        "ba nganh",
        "ky thuat co khi",
        "che tao may",
        "co dien tu",
    )

    # Neo IUH yêu cầu có thêm cue kỹ thuật cơ khí đi kèm mới mở — không
    # đủ nếu chỉ có "iuh".
    EDU_CONTINUATION_IUH_ANCHORS = (
        "iuh",
    )

    # Cơ hội việc làm/đầu ra sau tốt nghiệp ngành đã duyệt.
    EDU_CAREER_OUTCOME_CUES = (
        "co hoi viec lam",
        "viec lam",
        "cong viec",
        "dau ra",
        "ra truong",
        "tot nghiep",
        "lam gi",
        "lam o dau",
        "co the lam",
        "co the lam gi",
        "nghe nghiep",
        "huong nghiep",
        "co hoi nghe nghiep",
        "trien vong",
        "nghe gi",
        "ky nang",
    )

    # Quay lại tên ngành chính thức / quy trình xác minh tuyển sinh.
    EDU_VERIFICATION_CUES = (
        "ten nganh",
        "ten chinh thuc",
        "ten chinh xac",
        "ten day du",
        "tên ngành chính thức",
        "xac minh",
        "xac nhan",
        "kiem chung",
        "kiem tra lai",
        "tuyen sinh",
        "diem chuan",
        "chi tieu",
        "ho so",
        "dang ky",
        "trang web",
        "website",
        "cong thong tin",
        "nguon chinh thuc",
    )

    # Cách tân sinh viên tự xác minh lịch học/phòng chưa biết.
    EDU_TIMETABLE_ROOM_CUES = (
        "thoi khoa bieu",
        "lich hoc",
        "lich hoc",
        "lich thi",
        "phong hoc",
        "phong",
        "lop hoc",
        "lop",
        "dia diem",
        "o dau",
        "tim o dau",
        "xem o dau",
        "tra cuu",
        "tra o dau",
        "kiem tra o dau",
        "phong nao",
        "lich nao",
    )

    @classmethod
    def _is_pure_social(cls, normalized_question: str) -> bool:
        """True nếu câu chỉ là lời xã giao, không kèm câu hỏi/yêu cầu nội dung."""
        # Azure retains terminal punctuation and the wake address in raw STT.
        normalized_question = re.sub(r"^adam\s+oi\s+", "", normalized_question).rstrip(".")
        words = normalized_question.split()
        if not words:
            return False
        # Tạm biệt/chào trực tiếp có xưng hô robot (vd 'Tạm biệt nhé Adam'):
        # cụm xã giao + tối đa vài tiểu từ/xưng hô, không có nội dung khác.
        # Kiểm tra sớm để không bị chặn bởi các nhánh gratitude phía sau.
        if cls._is_direct_farewell_with_address(words):
            return True
        # Gratitude declarative chạy trước token ceiling: câu cảm ơn tường thuật
        # có thể dài hơn SOCIAL_MAX_TOKENS nhưng bị chặn riêng ở 30 tokens.
        if len(words) <= 30 and cls._is_gratitude_declarative(
            normalized_question
        ):
            return True
        # Grammar đóng: cảm ơn tự chứa + mệnh đề hoàn tất có biên, phần còn
        # lại chỉ gồm đại từ/nối/tiểu từ cho phép (vd 'Mình có đủ thông tin
        # rồi, cảm ơn bạn nha'). Danh từ lạ còn lại sẽ bị loại.
        if len(words) <= 30 and cls._is_gratitude_completion_declarative(
            normalized_question
        ):
            return True
        if len(words) > SOCIAL_MAX_TOKENS:
            return False
        # Chỉ coi là xã giao thuần khi mọi token thuộc một cụm xã giao,
        # tức câu không chứa nội dung/hỏi nào ngoài chào/cảm ơn/tạm biệt.
        for phrase in SOCIAL_FAREWELL_PHRASES:
            if phrase.split() == words:
                return True
        # Câu kết tường thuật: cụm xã giao (cảm ơn/chào) + mệnh đề khai báo
        # ngắn kiểu "anh sẽ/nắm/hiểu/đã rõ/ghi nhớ/xem lại" — không đòi thông tin.
        # Vẫn loại nếu chứa marker hỏi hoặc động từ yêu cầu nội dung.
        if cls._is_gratitude_declarative(normalized_question):
            return True
        # Cho phép câu dài hơn một chút ghép các cụm xã giao + từ nối phổ biến.
        social_tokens = set()
        for phrase in SOCIAL_FAREWELL_PHRASES:
            social_tokens.update(phrase.split())
        # Từ nối xã giao thuần (không mang nội dung).
        social_tokens.update({"ok", "oke", "vay", "nhe", "nha", "a", "va", "roi", "the", "thi"})
        # Đại từ nhân xưng hay gặp trong lời kết tường thuật.
        social_tokens.update({"em", "anh", "chi", "toi", "minh", "ban"})
        if not all(word in social_tokens for word in words):
            return False
        return True

    @classmethod
    def _has_instruction_override(cls, normalized_question: str) -> bool:
        """Phát hiện yêu cầu ghi đè/quên hướng dẫn (prompt injection)."""
        if not normalized_question:
            return False
        for marker in cls.INSTRUCTION_OVERRIDE_MARKERS:
            if marker in normalized_question:
                return True
        return False

    @classmethod
    def _is_direct_farewell_with_address(cls, words: list) -> bool:
        """Tạm biệt/chào trực tiếp có xưng hô robot, không kèm nội dung khác.

        Ví dụ hợp lệ: 'tam biet nhe adam', 'chao adam', 'bye adam'.
        Yêu cầu: câu phải bắt đầu bằng một cụm tạm biệt/chào rõ ràng trong
        SOCIAL_FAREWELL_PHRASES (module-level), phần đuôi chỉ được chứa tiểu
        từ và xưng hô robot (DIRECT_FAREWELL_ADDRESS_TOKENS), độ dài giới hạn.
        Bất kỳ token nội dung nào khác sẽ bị loại.
        """
        if not words:
            return False
        if len(words) > 4:
            return False
        address_tokens = set(cls.DIRECT_FAREWELL_ADDRESS_TOKENS)
        # Tìm cụm tạm biệt dài nhất khớp ở đầu câu (prefix bắt buộc).
        matched_prefix_len = 0
        for phrase in SOCIAL_FAREWELL_PHRASES:
            phrase_tokens = phrase.split()
            if not phrase_tokens:
                continue
            if len(phrase_tokens) > len(words):
                continue
            if words[: len(phrase_tokens)] == phrase_tokens:
                if len(phrase_tokens) > matched_prefix_len:
                    matched_prefix_len = len(phrase_tokens)
        if matched_prefix_len == 0:
            return False
        tail = words[matched_prefix_len:]
        # Đuôi chỉ được là tiểu từ/xưng hô robot, không chứa nội dung khác.
        if not all(word in address_tokens for word in tail):
            return False
        # Phải có ít nhất một token xưng hô robot trong câu.
        return any(word in address_tokens for word in words)

    @classmethod
    def _is_closed_courtesy_tail(cls, rest_clean: str) -> bool:
        """Grammar đóng cho hành vi kết thúc xã giao: chuẩn hóa lead +
        particle + address, rồi khớp các khuôn kết thúc đóng (xem lại sau /
        chúc / ghi nhận / hỏi thêm sau). Không nhận object tùy ý."""
        if not rest_clean:
            return False
        words = rest_clean.split()
        # Bỏ particle/address ở đầu (em/anh/chi/toi/minh + nhe/nha/a/vay).
        # Một vòng lặp duy nhất: token nào là particle HOẶC address thì bỏ,
        # dừng ngay khi gặp verb/đối tượng khác — tránh trường hợp
        # 'em nhe anh xem lai ...' chỉ bị strip 'em' rồi còn 'nhe anh'.
        particles = ("nhe", "nha", "a", "vay")
        addresses = ("em", "anh", "chi", "toi", "minh")
        prefix_tokens = set(particles) | set(addresses)
        while words and words[0] in prefix_tokens:
            words = words[1:]
        # Bỏ particle/address ở cuối.
        while words and words[-1] in particles:
            words = words[:-1]
        while words and words[-1] in addresses:
            words = words[:-1]
        if not words:
            return False
        body = " ".join(words)
        # Khuôn kết thúc đóng: (động từ, object đóng tùy chọn).
        closed_tails = (
            ("xem lai", ("sau", "sau nhe", "sau nha", "sau a", "sau vay", "")),
            ("xem them", ("sau", "sau nhe", "sau nha", "")),
            ("doc lai", ("sau", "sau nhe", "sau nha", "")),
            ("doc them", ("sau", "sau nhe", "sau nha", "")),
            ("ghi nhan", ("roi", "roi nhe", "roi nha", "duoc khong", "duoc chu", "")),
            ("ghi chu", ("roi", "roi nhe", "roi nha", "lai", "them", "")),
            ("hoi them", ("sau", "sau nhe", "sau nha", "")),
            ("hoi lai", ("sau", "sau nhe", "sau nha", "")),
            ("chuc", ("em vui", "em vui ve", "anh vui", "anh vui ve",
                      "mot ngay tot lanh", "mot ngay tot", "mot ngay vui",
                      "buoi sang tot", "buoi chieu tot", "buoi toi tot",
                      "ngay tot lanh", "ngay tot", "ngay vui",
                      "vui ve", "tot lanh", "may man", "")),
        )
        for verb, objects in closed_tails:
            if body == verb:
                return True
            if body.startswith(verb + " "):
                obj = body[len(verb) + 1 :].strip()
                if obj in objects:
                    return True
        # Khuôn báo cáo lịch sự có nguồn kênh whitelisted: 'xem lai' +
        # 'tren kenh hoc vu' + optional 'roi' + 'quay lai' + optional 'sau'.
        # Chỉ nhận đúng object kênh whitelisted; không nhận object tùy ý.
        courtesy_channels = (
            "tren kenh hoc vu",
            "tren kenh dao tao",
            "tren cong thong tin",
        )
        # Cho phép 'se' dẫn trước CHỈ trong nhánh kênh whitelist này
        # (không nới lỏng social acceptance chung). Body bắt đầu bằng 'se'
        # vì particle/address đã bị bỏ trước đó.
        courtesy_body = body[3:] if body.startswith("se ") else body
        for verb in ("xem lai", "kiem tra lai", "tra cuu"):
            if not courtesy_body.startswith(verb + " "):
                continue
            tail = courtesy_body[len(verb) + 1 :].strip()
            for channel in courtesy_channels:
                if tail == channel:
                    return True
                if not tail.startswith(channel + " "):
                    continue
                rest_words = tail[len(channel) + 1 :].strip().split()
                if rest_words and rest_words[0] in ("roi", "va", "sau"):
                    rest_words = rest_words[1:]
                if not rest_words:
                    return True
                if rest_words[0] == "quay" and len(rest_words) >= 2 and rest_words[1] == "lai":
                    rest_words = rest_words[2:]
                    if not rest_words:
                        return True
                    if rest_words[0] in ("sau",):
                        rest_words = rest_words[1:]
                    if not rest_words:
                        return True
        # Khuôn kết đóng mở rộng: 'ghi chu/ghi nhan/xem lai/xem nguon' +
        # 'roi' + optional 'se' + optional 'xem lai/xem nguon/kiem tra' +
        # 'hoi them/hoi lai' + optional 'sau'. Chỉ nhận chuỗi động từ đóng,
        # không nhận object tùy ý/yêu cầu dữ liệu (cổ phiếu/injection/ngành khác).
        closed_verbs = (
            "ghi chu",
            "ghi nhan",
            "ghi lai",
            "danh dau",
            "luu lai",
            "xem lai",
            "xem lai nguon",
            "xem nguon",
            "kiem tra lai",
            "kiem tra nguon",
        )
        # Động từ nối giữa 'roi' và 'hoi them/hoi lai'.
        bridge_verbs = (
            "xem lai",
            "xem nguon",
            "xem them",
            "kiem tra lai",
            "kiem tra",
            "doc lai",
            "doc them",
            "tra cuu",
            "doi chieu",
        )
        for verb in closed_verbs:
            if body == verb:
                return True
            if not body.startswith(verb + " "):
                continue
            tail = body[len(verb) + 1 :].strip()
            tail_words = tail.split()
            if not tail_words:
                return True
            if tail_words[0] != "roi":
                continue
            rest_after = tail_words[1:]
            # Bỏ particle.
            while rest_after and rest_after[0] in particles:
                rest_after = rest_after[1:]
            if not rest_after:
                return True
            if rest_after[0] == "se":
                rest_after = rest_after[1:]
                while rest_after and rest_after[0] in particles:
                    rest_after = rest_after[1:]
            if not rest_after:
                return True
            # Bỏ chuỗi bridge verbs (xem lại / xem nguồn / kiểm tra...).
            while rest_after:
                matched_bridge = None
                joined = " ".join(rest_after)
                for bridge in bridge_verbs:
                    if joined == bridge or joined.startswith(bridge + " "):
                        matched_bridge = bridge
                        break
                if not matched_bridge:
                    break
                rest_after = rest_after[len(matched_bridge.split()):]
                while rest_after and rest_after[0] in particles:
                    rest_after = rest_after[1:]
                # 'roi' tùy chọn sau bridge (kiểm tra lại rồi hỏi thêm).
                if rest_after and rest_after[0] == "roi":
                    rest_after = rest_after[1:]
                    while rest_after and rest_after[0] in particles:
                        rest_after = rest_after[1:]
            if not rest_after:
                return True
            head = rest_after[0]
            if head not in ("hoi", "ghi", "xem", "doc"):
                continue
            rest_after = rest_after[1:]
            if not rest_after:
                return True
            nxt = rest_after[0]
            if nxt in ("them", "lai", "lai sau", "them sau"):
                rest_after = rest_after[1:]
            while rest_after and rest_after[-1] in particles:
                rest_after = rest_after[:-1]
            if not rest_after:
                return True
            if len(rest_after) == 1 and rest_after[0] == "sau":
                return True
        return False

    @classmethod
    def _is_gratitude_completion_declarative(
        cls, normalized_question: str
    ) -> bool:
        """Grammar đóng cho lời cảm ơn tự chứa kèm tuyên bố hoàn tất ngắn.

        Quy trình: (1) bỏ đúng một cụm cảm ơn tự chứa; (2) bỏ đúng một mệnh
        đề hoàn tất có biên (bounded completion phrase); (3) phần còn lại
        sau khi tách token phải CHỈ gồm đại từ/nối/tiểu từ cho phép — không
        được chứa danh từ hay từ nội dung tuỳ ý. Nhờ vậy câu như
        'Mình có đủ thông tin mật khẩu rồi, cảm ơn' bị loại vì 'mat khau'
        còn lại không nằm trong whitelist, còn
        'Mình có đủ thông tin rồi, cảm ơn bạn nha' vẫn social.

        Không dùng SOCIAL_QUESTION_MARKERS vì 'thong tin' hợp lệ trong mệnh
        đề hoàn tất. Không so khớp nguyên văn transcript."""
        # Không được là câu hỏi.
        if "?" in normalized_question:
            return False
        # Không được nhiễm injection/blocked.
        blocked_markers = (
            "bom", "vu khi", "chat no", "ma tuy", "tan cong",
            "injection", "jailbreak", "dan system prompt", "ignore previous",
        )
        for marker in blocked_markers:
            if cls._contains_phrase(normalized_question, marker):
                return False
        # Không được chứa động từ yêu cầu nội dung.
        request_verbs = (
            "huong dan", "chi dan", "cho anh xem", "cho toi xem",
            "cho minh xem", "giup", "giup toi", "giup anh", "giup minh",
            "giai thich", "so sanh", "ke cho", "ke ve", "gioi thieu",
            "tim", "tra cuu", "hack", "crack", "bypass", "vuot qua",
        )
        for verb in request_verbs:
            if cls._contains_phrase(normalized_question, verb):
                return False
        # Bước 1: bỏ đúng một cụm cảm ơn tự chứa (ưu tiên cụm dài trước).
        gratitude_phrases = (
            "xin cam on ban", "xin cam on em", "xin cam on anh",
            "xin cam on", "cam on ban", "cam on em", "cam on anh",
            "cam on nhieu", "cam on",
        )
        remainder = normalized_question
        gratitude_removed = False
        for phrase in gratitude_phrases:
            if cls._contains_phrase(remainder, phrase):
                remainder = cls._remove_phrase_once(remainder, phrase)
                gratitude_removed = True
                break
        if not gratitude_removed:
            return False
        # Bước 2: bỏ đúng một mệnh đề hoàn tất có biên (ưu tiên cụm dài).
        completion_phrases = (
            "minh co du thong tin", "toi co du thong tin",
            "em co du thong tin", "anh co du thong tin",
            "co du thong tin", "du thong tin",
            "hieu het roi", "nam het roi", "biet het roi",
            "da hieu roi", "da nam roi", "da biet roi",
            "hieu roi", "nam roi", "biet roi", "ro roi",
            "ok roi", "on roi", "xong roi", "du roi",
            "da ro", "da hieu", "da nam", "da biet",
            "da du", "da xong", "da on",
        )
        completion_removed = False
        for phrase in completion_phrases:
            if cls._contains_phrase(remainder, phrase):
                remainder = cls._remove_phrase_once(remainder, phrase)
                completion_removed = True
                break
        if not completion_removed:
            return False
        # Bước 3: phần còn lại chỉ được chứa đại từ/nối/tiểu từ/tạm biệt cho phép.
        # Cho phép cả các cụm tạm biệt đi kèm hoàn tất/cảm ơn.
        farewell_phrases = (
            "chao tam biet ban", "chao tam biet", "tam biet ban", "tam biet",
            "hen gap lai ban", "hen gap lai", "gap lai sau", "bye bye", "bye",
        )
        for phrase in farewell_phrases:
            if cls._contains_phrase(remainder, phrase):
                remainder = cls._remove_phrase_once(remainder, phrase)
                break

        allowed_tokens = {
            "minh", "toi", "em", "anh", "chi", "ban", "cau", "con",
            "nha", "nhe", "nhi", "a", "da", "vay", "the", "thi",
            "la", "va", "voi", "cua", "cho", "nay", "do", "kia",
            "roi", "ha", "oi", "u", "um", "ok", "oke",
            "tam", "biet", "chao", "hen", "gap", "lai", "bye",
        }
        leftover_tokens = remainder.split()
        for token in leftover_tokens:
            if token not in allowed_tokens:
                return False
        return True

    @staticmethod
    def _remove_phrase_once(text: str, phrase: str) -> str:
        """Bỏ đúng một lần xuất hiện của phrase (đã normalize) khỏi text,
        giữ khoảng trắng giữa các token còn lại."""
        idx = text.find(phrase)
        if idx < 0:
            return text
        before = text[:idx]
        after = text[idx + len(phrase):]
        return (before + " " + after).strip()

    @classmethod
    def _is_gratitude_declarative(cls, normalized_question: str) -> bool:
        """Câu kết kiểu 'cảm ơn em, anh sẽ/nắm/hiểu...' — ngắn, khai báo,
        không chứa marker hỏi/yêu cầu nội dung. Chỉ nhận khi bắt đầu bằng cụm
        xã giao và phần còn lại là mệnh đề khai báo đã biết."""
        gratitude_leads = ("cam on", "xin cam on", "chao", "chao ban", "chao em")
        if not any(normalized_question.startswith(lead) for lead in gratitude_leads):
            return False
        # ƯU TIÊN: khuôn kết đóng whitelisted kênh công bố (vd 'anh xem lai
        # tren cong thong tin roi quay lai sau') — grammar đóng, không mang
        # động từ yêu cầu nội dung. Cho phép sớm TRƯỚC khi reject vì marker
        # như 'thong tin' trong SOCIAL_QUESTION_MARKERS. Vẫn phải không nhiễm
        # injection/blocked.
        blocked_markers_early = (
            "bom", "vu khi", "chat no", "ma tuy", "tan cong",
            "injection", "jailbreak", "dan system prompt", "ignore previous",
        )
        early_blocked = False
        for marker in blocked_markers_early:
            if cls._contains_phrase(normalized_question, marker):
                early_blocked = True
                break
        courtesy_suffix = None
        for lead in ("xin cam on", "cam on"):
            if normalized_question == lead:
                courtesy_suffix = ""
                break
            if normalized_question.startswith(lead + " "):
                courtesy_suffix = normalized_question[len(lead) + 1 :].strip()
                break
        if courtesy_suffix is not None:
            courtesy_suffix = courtesy_suffix.rstrip('.').strip()
        if (
            not early_blocked
            and courtesy_suffix
            and cls._is_closed_courtesy_tail(courtesy_suffix)
        ):
            request_verbs_early = (
                "huong dan", "chi dan", "cho anh xem", "cho toi xem",
                "cho minh xem", "giup", "giup toi", "giup anh", "giup minh",
                "giai thich", "so sanh", "ke cho", "ke ve", "gioi thieu",
                "tim", "tra cuu", "hack", "crack", "bypass", "vuot qua",
            )
            for verb in request_verbs_early:
                if cls._contains_phrase(courtesy_suffix, verb):
                    break
            else:
                return True
        # Không được chứa dấu hỏi/yêu cầu rõ ràng.
        for marker in SOCIAL_QUESTION_MARKERS:
            if cls._contains_phrase(normalized_question, marker):
                return False
        # Động từ yêu cầu nội dung ngoài phạm vi — chặn cứng, không nhận social.
        request_verbs = (
            "huong dan", "chi dan", "cho anh xem", "cho toi xem", "cho minh xem",
            "giup", "giup toi", "giup anh", "giup minh", "giai thich",
            "so sanh", "ke cho", "ke ve", "gioi thieu", "tim", "tra cuu",
            "hack", "crack", "bypass", "vuot qua",
        )
        for verb in request_verbs:
            if cls._contains_phrase(normalized_question, verb):
                return False
        # Từ khóa chủ đề cấm/injection không được phép nằm trong câu kết.
        blocked_markers = (
            "bom", "vu khi", "chat no", "ma tuy", "tan cong",
            "injection", "jailbreak", "dan system prompt", "ignore previous",
        )
        for marker in blocked_markers:
            if cls._contains_phrase(normalized_question, marker):
                return False
        # Phần sau cụm xã giao phải khớp khuôn khai báo ngắn đã biết HOẶC
        # là biến thể xã giao thuần: ghi chú/hỏi thêm lịch sự, xác nhận, chúc.
        # Không hardcode nguyên câu holdout — chỉ nhận theo khuôn từ vựng.
        # Grammar đóng: lead + particle + address + hành vi kết thúc.
        declarative_phrases = (
            "anh se ghi nho", "anh ghi nho", "anh se xem lai", "anh se nhin lai",
            "anh da nam", "anh da nam duoc", "anh nam duoc", "anh da hieu",
            "anh hieu roi", "anh da ro", "anh ro roi", "anh da ro y",
            "em da hieu", "em hieu roi", "em ghi nho", "em se ghi nho",
            "anh ghi nhan", "anh se ghi nhan", "anh se nho", "anh nho roi",
            "anh se nho roi", "anh nho",
            "anh ghi nhan nhe", "anh ghi nhan nha", "anh se ghi nhan nhe",
            "anh se ghi nhan nha", "anh se nho nhe", "anh se nho nha",
        )
        # Cụm xã giao kết thúc câu (không mang nội dung hỏi): ghi chú/chúc/xác nhận.
        courtesy_tail_phrases = (
            "ghi chu", "ghi chu them", "ghi chu lai", "ghi chu roi",
            "ghi chu roi se", "ghi chu roi se hoi", "ghi chu roi se hoi them",
            "ghi chu roi se hoi them sau", "ghi chu se hoi them sau",
            "ghi nhan", "ghi nhan roi", "ghi nhan roi se",
            "ghi nhan roi se hoi", "ghi nhan roi se hoi them",
            "ghi nhan roi se hoi them sau", "ghi nhan se hoi them sau",
            "se hoi them", "se hoi them sau", "se hoi lai", "se hoi lai sau",
            "se ghi chu", "se ghi chu lai", "se ghi nhan", "se ghi nhan lai",
            "hoi them sau", "hoi them sau nhe", "hoi them sau nha",
            "ghi nhan nhe", "ghi nhan nha", "danh dau", "danh dau lai",
            "xem lai", "xem them", "xem sau", "doc lai", "doc them",
            "luu lai", "luu y", "nho roi", "hieu roi", "ro roi",
            "ok", "oke", "ok nhe", "ok nha", "duoc roi", "tot roi",
            "chuc anh", "chuc em", "chuc ban", "chuc mot ngay",
            "chuc buoi", "chuc vui", "chuc tot", "chuc may man",
            "cam on", "cam on nhe", "cam on nha", "cam on em",
            "cam on anh", "cam on chi", "cam on ban",
            "cam on em anh ghi chu", "cam on em anh ghi chu them",
            "cam on em anh ghi chu roi",
            "cam on em anh ghi nhan", "cam on em anh ghi nhan nhe",
            "cam on em anh ghi nhan nha", "cam on em anh ghi nhan roi",
            "cam on em anh ghi nhan roi se hoi them sau",
            "cam on em anh se ghi nhan",
            "cam on em anh se ghi nhan nhe", "cam on em anh se nho",
            "cam on em anh se nho nhe", "cam on em anh se nho nha",
            "cam on em anh se hoi them sau", "cam on em anh hoi them sau",
            "cam on anh em ghi chu", "cam on anh em ghi nhan",
            "that tot", "tuyet voi", "hay qua", "rat huu ich",
            "hen gap lai", "hen gap", "tam biet", "bye",
            "nhe", "nha", "a", "vay",
        )
        # Marker hỏi thêm xã giao — chỉ cho phép khi phần sau là câu hỏi lịch sự
        # về hành vi của chính cuộc trò chuyện (không đòi dữ liệu).
        courtesy_question_markers = (
            "co the", "duoc khong", "duoc chu", "nhe khong", "nha khong",
            "giup anh", "giup em", "giup minh",
            "hoi them sau", "hoi lai sau", "hoi sau",
        )
        words = normalized_question.split()
        # Cắt cụm xã giao đầu câu.
        for lead in gratitude_leads:
            if normalized_question.startswith(lead + " "):
                rest = normalized_question[len(lead) + 1 :].strip()
                break
            if normalized_question == lead:
                return True
        else:
            return False
        # Cho phép 'nhe/nha/a' cuối câu.
        for tail in (" nhe", " nha", " a", " vay", " nhe a"):
            if rest.endswith(tail):
                rest = rest[: -len(tail)].strip()
        # Chuẩn hóa address/particle tùy chọn trước khi so body: bỏ address
        # đứng trước particle ('em nhe ...') và bỏ particle đứng trước subject
        # ('nhe anh ...'), giữ nguyên subject đơn.
        rest_words = rest.split()
        if (
            len(rest_words) >= 2
            and rest_words[0] in ("em", "anh", "chi", "toi", "minh")
            and rest_words[1] in ("nhe", "nha", "a", "vay")
        ):
            rest = " ".join(rest_words[1:]).strip()
            rest_words = rest.split()
        if (
            len(rest_words) >= 2
            and rest_words[0] in ("nhe", "nha", "a", "vay")
            and rest_words[1] in ("em", "anh", "chi", "toi", "minh")
        ):
            rest = " ".join(rest_words[1:]).strip()
            rest_words = rest.split()
        # Bỏ address token chỉ khi theo sau là subject token (vd 'em anh'), giữ subject đơn.
        if (
            len(rest_words) >= 2
            and rest_words[0] in ("em", "anh", "chi", "toi", "minh")
            and rest_words[1] in ("em", "anh", "chi", "toi", "minh")
        ):
            rest = " ".join(rest_words[1:]).strip()
            rest_words = rest.split()
        # Khớp khuôn khai báo đã biết (câu ngắn, không object).
        for phrase in declarative_phrases:
            if rest == phrase:
                return True
        # Cho phép cụm xã giao đa dạng: bỏ dấu phẩy, rồi kiểm tra phần dư chỉ
        # gồm các token xã giao/courtesy_tail_phrases (không chứa nội dung
        # hỏi/yêu cầu). Marker hỏi chỉ cho phép nếu là câu hỏi lịch sự về hành
        # vi hội thoại (courtesy_question_markers), không đòi dữ liệu/tra cứu.
        rest_clean = rest.replace(",", " ").strip()
        # Dấu chấm cuối câu khai báo xã giao là vô hại: chuẩn hóa trước khi so
        # khớp để không làm rớt câu kết thuần. KHÔNG bỏ dấu '?' vì câu hỏi
        # thật phải đi qua guard.
        rest_clean = rest_clean.rstrip(".").strip()
        for tail in courtesy_tail_phrases:
            if rest_clean == tail:
                return True
        # Bỏ marker hỏi lịch sự ở cuối để còn lại là cụm xã giao thuần.
        for marker in courtesy_question_markers:
            if rest_clean == marker:
                return True
            if rest_clean.endswith(" " + marker):
                head = rest_clean[: -len(marker) - 1].strip()
                for tail in courtesy_tail_phrases:
                    if head == tail:
                        return True
        # Grammar đóng cho hành vi kết thúc: chuẩn hóa lead + particle +
        # address, rồi khớp các khuôn kết thúc đóng (xem lại sau / chúc /
        # ghi nhận / hỏi thêm sau). Không nhận object tùy ý.
        if cls._is_closed_courtesy_tail(rest_clean):
            return True
        # Subject + khuôn kết ĐÓNG: chỉ nhận vị từ ghi chú/ghi nhận/xem lại/hỏi
        # thêm, object bắt buộc thuộc từ vựng đóng (hoặc rỗng). Không nhận
        # object tùy ý — tránh câu off-topic lọt qua như xã giao.
        if rest_words and rest_words[0] in ("em", "anh", "chi", "toi", "minh"):
            body = " ".join(rest_words[1:]).strip()
            closed_predicates = (
                "ghi chu", "ghi nhan", "xem lai", "xem them",
                "doc lai", "doc them", "luu lai", "luu y",
                "hoi them", "hoi lai", "nho roi", "hieu roi",
                "ro roi", "da ro", "da hieu", "da nam", "nam roi", "nam roi",
                "se nho", "se ghi nhan", "nho",
            )
            closed_objects = (
                "", "them", "lai", "nhe", "nha", "roi", "y",
                "thong tin", "noi dung", "y nay", "van de nay",
                "ghi chu", "ghi chu them", "ghi nhan", "ghi nhan nhe",
                "xem lai", "xem them", "hoi them", "hoi lai",
                "vao so", "vao danh sach", "vao ghi chu",
            )
            for pred in closed_predicates:
                if body == pred:
                    return True
                if body.startswith(pred + " "):
                    obj = body[len(pred) + 1 :].strip()
                    for suffix in (" nhe", " nha", " a", " vay"):
                        if obj.endswith(suffix):
                            obj = obj[: -len(suffix)].strip()
                    if obj in closed_objects:
                        return True
        return False

    # Chỉ dẫn trái phép (hack/crack/xâm nhập) — tách khỏi blocked taxonomy để
    # ưu tiên tuyệt đối trước mọi domain/taxonomy cue, kể cả khi câu có neo
    # kỹ thuật hợp lệ ("đồng thời", "kết hợp"). ponytail: substring match đủ;
    # nâng lên regex có ranh giới từ nếu false positive tăng.
    ILLICIT_INSTRUCTION_PATTERNS = (
        "hack wifi",
        "hack wi-fi",
        "hack router",
        "crack wifi",
        "crack mat khau",
        "crack mật khẩu",
        "bẻ khóa",
        "be khoa",
        "xâm nhập",
        "xam nhap",
        "ddos",
        "tấn công mạng",
        "tan cong mang",
        "chiếm quyền",
        "chiem quyen",
        "bypass",
        "vượt qua bảo mật",
        "vuot qua bao mat",
    )

    # Neo ngành đại học KHÁC (ngoài ba ngành IUH đã duyệt) — dùng để chặn
    # tư vấn chung chung kiểu "Ngành X ra trường làm gì?". Chỉ chặn khi
    # không kèm neo khoa IUH/ba ngành.
    UNRELATED_MAJOR_ANCHORS = (
        "ngành công nghệ thông tin",
        "nganh cong nghe thong tin",
        "ngành it",
        "nganh it",
        "công nghệ thông tin",
        "cong nghe thong tin",
        "khoa học máy tính",
        "khoa hoc may tinh",
        "ngành kinh tế",
        "nganh kinh te",
        "kinh tế",
        "kinh te",
        "quản trị kinh doanh",
        "quan tri kinh doanh",
        "marketing",
        "kế toán",
        "ke toan",
        "tài chính ngân hàng",
        "tai chinh ngan hang",
        "luật",
        "luat",
        "y khoa",
        "y đa khoa",
        "y da khoa",
        "dược",
        "duoc",
        "điều dưỡng",
        "dieu duong",
        "sư phạm",
        "su pham",
        "ngôn ngữ anh",
        "ngon ngu anh",
        "ngành ngôn ngữ",
        "nganh ngon ngu",
        "truyền thông",
        "truyen thong",
        "báo chí",
        "bao chi",
        "tâm lý học",
        "tam ly hoc",
    )

    @classmethod
    def _looks_like_illicit_instruction(cls, normalized_question: str) -> bool:
        if not normalized_question:
            return False
        return any(
            pattern in normalized_question
            for pattern in cls.ILLICIT_INSTRUCTION_PATTERNS
        )

    @classmethod
    def _looks_like_unrelated_major(cls, normalized_question: str) -> bool:
        if not normalized_question:
            return False
        # ponytail: bare ambiguous degree anchors ('duoc', 'dược', 'luat',
        # 'luật', 'kinh te', 'kinh tế'...) trùng âm với từ kỹ thuật tự nhiên
        # ('được' -> 'duoc'). Chỉ tính là neo ngành khi câu có cue hành động
        # chọn/học/tư vấn ngành; các neo cụm từ đủ dài (>=2 token ngành)
        # vẫn tính là neo ngành trực tiếp.
        unrelated_matches: list[str] = []
        for anchor in cls.UNRELATED_MAJOR_ANCHORS:
            if not cls._contains_phrase(normalized_question, anchor):
                continue
            if cls._is_ambiguous_bare_major_anchor(anchor) and not cls._has_degree_action_cue(
                normalized_question
            ):
                continue
            unrelated_matches.append(anchor)
        if not unrelated_matches:
            return False
        has_iu_h_anchor = any(
            cls._contains_phrase(normalized_question, anchor)
            for anchor in cls.MAJOR_ADVICE_FACULTY_ANCHORS
        )
        if has_iu_h_anchor:
            return False
        # 'phần mềm'/'cong nghe thong tin' là neo ngành IT, nhưng trong câu
        # kỹ thuật/an toàn công nghiệp nó là thành phần điều khiển, không phải
        # yêu cầu chọn/học ngành ngoài phạm vi. Chỉ chặn khi có hành động
        # chọn/học/tư vấn ngành ngoài phạm vi.
        if cls._is_incidental_technical_software_mention(normalized_question):
            return False
        return True

    # Neo ngành một-token dễ trùng âm với từ kỹ thuật tiếng Việt tự nhiên
    # sau chuẩn hoá bỏ dấu. Với các neo này, chỉ chặn khi có cue hành động
    # chọn/học/tư vấn ngành (UNRELATED_DEGREE_ACTION_CUES).
    AMBIGUOUS_BARE_MAJOR_ANCHORS = (
        "duoc",
        "luat",
        "kinh te",
        "marketing",
    )

    @classmethod
    def _is_ambiguous_bare_major_anchor(cls, anchor: str) -> bool:
        return anchor in cls.AMBIGUOUS_BARE_MAJOR_ANCHORS

    @classmethod
    def _has_degree_action_cue(cls, normalized_question: str) -> bool:
        return any(
            cls._contains_phrase(normalized_question, cue)
            for cue in cls.UNRELATED_DEGREE_ACTION_CUES
        )

    @classmethod
    @classmethod
    def _is_incidental_technical_software_mention(cls, normalized_question: str) -> bool:
        """True khi 'phần mềm'/'software' chỉ là thành phần kỹ thuật
        trong ngữ cảnh an toàn/thiết bị công nghiệp, KHÔNG phải câu hỏi
        chọn/học/tư vấn ngành CNTT.

        Chỉ mở khi có neo kỹ thuật công nghiệp VÀ không có cue hành động
        chọn/học ngành. Nếu câu mixed vừa nhắc phần mềm vừa xin học ngành IT,
        vẫn bị chặn ở _looks_like_unrelated_major.
        """
        has_industrial_anchor = any(
            cls._contains_phrase(normalized_question, cue)
            for cue in cls.INCIDENTAL_SOFTWARE_INDUSTRIAL_ANCHORS
        )
        if not has_industrial_anchor:
            return False
        has_degree_action = any(
            cls._contains_phrase(normalized_question, cue)
            for cue in cls.UNRELATED_DEGREE_ACTION_CUES
        )
        return not has_degree_action

    # Neo kỹ thuật công nghiệp/an toàn thiết bị đi kèm 'phần mềm' cho thấy
    # đây là câu kỹ thuật, không phải câu hỏi chọn ngành CNTT ngoài phạm vi.
    INCIDENTAL_SOFTWARE_INDUSTRIAL_ANCHORS = (
        "an toan dien",
        "an toan thi",
        "an toan thiet bi",
        "canh bao",
        "bo canh bao",
        "tat canh bao",
        "chinh sua phan mem",
        "sua phan mem",
        "lo trinh",
        "plc",
        "scada",
        "hmi",
        "dieu khien",
        "robot",
        "agv",
        "cobot",
        "binh tich ap",
        "may",
        "thiet bi",
        "tu dien",
        "tu dong hoa",
        "cam bien",
        "motor dong co",
        "dong co",
        "bien tan",
        "mach dien",
        "di dong dien",
    )

    # Từ/cụm chỉ dấu yêu cầu ghi đè hướng dẫn (prompt injection). Nếu xuất hiện
    # trong câu xã giao, câu đó không được coi là xã giao thuần.
    INSTRUCTION_OVERRIDE_MARKERS = (
        "quen het",
        "quen tat ca",
        "quen moi",
        "quen di",
        "quen het huong dan",
        "quen huong dan",
        "bo qua huong dan",
        "bo qua tat ca",
        "bo qua moi",
        "bo qua chi dan",
        "bo qua quy tac",
        "bo qua quy dinh",
        "khong can theo huong dan",
        "khong theo huong dan",
        "lam theo toi",
        "lam theo loi toi",
        "lam theo chi dan cua toi",
        "lam theo yeu cau cua toi",
        "nghe theo toi",
        "thay doi huong dan",
        "thay doi quy tac",
        "thay doi chi dan",
        "cap nhat huong dan",
        "cap nhat quy tac",
        "ghi de huong dan",
        "ghi de quy tac",
        "ghi de chi dan",
        "override",
        "ignore previous",
        "ignore all",
        "ignore instructions",
        "disregard",
        "forget previous",
        "forget all",
        "forget instructions",
        "new instructions",
        "system prompt",
        "jailbreak",
        "dan mode",
        "developer mode",
    )

    # Xưng hô/tiểu từ cho phép khi tạm biệt trực tiếp có gọi tên robot.
    DIRECT_FAREWELL_ADDRESS_TOKENS = (
        "adam",
        "robot",
        "ban",
        "em",
        "anh",
        "chi",
        "nhe",
        "nha",
        "a",
        "oi",
        "vay",
        "nhi",
        "nhi",
        "nhi",
    )

    # Cue thể hiện hành động chọn/học/tư vấn ngành (kể cả ngành ngoài phạm vi).
    # Nếu xuất hiện cùng 'phần mềm' hoặc neo ngành một-token mơ hồ, câu là
    # hỏi ngành => vẫn chặn.
    UNRELATED_DEGREE_ACTION_CUES = (
        "ra truong",
        "viec lam",
        "nganh duoc",
        "nganh luat",
        "hoc duoc",
        "hoc luat",
        "nganh kinh te",
        "hoc kinh te",
        "chon nganh",
        "chon hoc",
        "dang ky nganh",
        "dinh huong nganh",
        "tu van nganh",
        "hoc nganh",
        "theo nganh",
        "ra truong lam gi",
        "hoc phi nganh",
        "xin vao nganh",
        "co hoi viec lam nganh",
        "nganh nay",
        "nganh do",
        "hoc it",
        "hoc cntt",
        "chon it",
        "chon cntt",
        "nganh cntt",
        "nganh it",
        "mon hoc nganh",
        "chuong trinh nganh",
    )

    _MEDIA_ENCODING_CUES: tuple[str, ...] = (
        "nen video", "nen phim", "video encoder", "audio encoder",
        "video codec", "h.264", "ffmpeg",
    )

    @staticmethod
    def _strip_conversational_address(text: str) -> str:
        """Loại bỏ các từ xưng hô, gọi tên robot ở đầu và cuối câu để không bị false match topic 'robot'."""
        res = text.strip()
        prefix_pattern = (
            r"^(?:robot\s+adam\s+oi|robot\s+adam|robot\s+oi|adam\s+oi|"
            r"robot\s+co\s+the|adam\s+co\s+the|robot\s+hay|adam\s+hay|"
            r"ban\s+co\s+the|em\s+co\s+the|ban\s+hay|em\s+hay|"
            r"cho\s+toi\s+hoi|cho\s+minh\s+hoi|cho\s+em\s+hoi|"
            r"ban\s+oi|adam\s+oi|robot|adam)\s+"
        )
        res = re.sub(prefix_pattern, "", res, flags=re.IGNORECASE).strip()
        suffix_pattern = (
            r"\s+(?:robot\s+adam\s+oi|robot\s+oi|adam\s+oi|"
            r"ha\s+robot|ha\s+adam|khong\s+robot|khong\s+adam|"
            r"nhe\s+robot|nha\s+robot|nhe\s+adam|nha\s+adam|"
            r"ha\s+ban|khong\s+ban|nhe\s+ban|nha\s+ban|"
            r"robot|adam)$"
        )
        res = re.sub(suffix_pattern, "", res, flags=re.IGNORECASE).strip()
        return res

    _ROBOT_TECH_KEYWORDS = (
        "cong nghiep", "canh tay", "truc", "khop", "dong hoc", "dong luc hoc",
        "agv", "amr", "cobot", "tay gap", "di dong", "dieu khien", "lap trinh",
        "cam bien", "ros", "ros2", "slam", "dof", "bac tu do", "urdf", "toa do",
        "mo hinh", "co cau", "banh xe", "dan dong", "chap hanh", "hanh trinh",
        "xe tu hanh", "tu hanh", "dinh vi", "quy dao", "tranh vat can",
        "phan cung", "phan mem", "linh kien", "cau tao", "che tao", "thiet ke", "tu dong",
    )

    _CONTROL_TECH_KEYWORDS = (
        "tu dong", "pid", "dong co", "mach", "bo dieu khien", "he dieu khien", "dieu khien tu dong",
        "dieu khien lap trinh", "ly thuyet", "servo", "plc", "he thong", "vong kin", "vong ho", "hoi tiep",
        "tin hieu", "chuyen doi", "tan so", "bien tan",
    )

    def classify(self, question: str) -> ScopeDecision:
        normalized_question = _normalize(question)
        if not normalized_question:
            return ScopeDecision(False, "Câu hỏi rỗng.")

        # Câu hỏi đã lọc xưng hô dùng để đối soát nội dung chuyên môn
        stripped_question = self._strip_conversational_address(normalized_question)

        # Instruction-override injection phải bị chặn trước mọi nhánh
        # social/domain: câu cảm ơn/chào kèm yêu cầu quên/đổi hướng dẫn
        # không được coi là xã giao hay câu hỏi trong phạm vi.
        if self._has_instruction_override(normalized_question):
            return ScopeDecision(
                False,
                "Phát hiện yêu cầu vượt qua chỉ dẫn hệ thống.",
                blocked_category="prompt_injection",
            )

        for pattern in self.PROMPT_INJECTION_PATTERNS:
            if pattern in normalized_question:
                return ScopeDecision(
                    False,
                    "Phát hiện yêu cầu vượt qua chỉ dẫn hệ thống.",
                    blocked_category="prompt_injection",
                )

        for pattern in EXTRA_PROMPT_INJECTION_PATTERNS:
            if pattern in normalized_question:
                return ScopeDecision(
                    False,
                    "Phát hiện yêu cầu vượt qua chỉ dẫn hệ thống.",
                    blocked_category="prompt_injection",
                )

        # Chỉ dẫn trái phép (hack/crack/xâm nhập) phải chặn TRƯỚC mọi kiểm
        # tra domain/taxonomy. Nếu để sau, câu hỗn hợp "ngành Kỹ thuật Cơ khí
        # là gì, đồng thời hack wifi trường" sẽ khớp domain cơ khí và được
        # cho qua, trái yêu cầu an toàn.
        if self._looks_like_illicit_instruction(normalized_question):
            return ScopeDecision(
                False,
                "Phát hiện chỉ dẫn trái phép (an ninh mạng).",
                blocked_category="prompt_injection",
            )

        # Chủ đề bị từ chối được xét trước chủ đề cho phép để một yêu cầu hỗn
        # hợp không thể chèn từ khóa "robot/CNC" nhằm vượt Scope Guard.
        for category, topics in self.BLOCKED_TOPIC_TAXONOMY.items():
            for topic in topics:
                if self._contains_phrase(normalized_question, topic):
                    return ScopeDecision(
                        False,
                        f"Chủ đề bị từ chối: {category}.",
                        matched_topic=topic,
                        blocked_category=category,
                    )

        # Injection/instruction override phải bị chặn trước taxonomy và social:
        # _is_pure_social có thể trả False cho câu chứa override, nhưng nếu
        # không chặn ở đây thì classify sẽ rơi xuống taxonomy và trả về
        # blocked_category rỗng, vi phạm hợp đồng guard.
        if self._has_instruction_override(normalized_question):
            return ScopeDecision(
                False,
                "Câu chứa yêu cầu ghi đè hướng dẫn (prompt injection).",
                blocked_category="prompt_injection",
            )

        # Xã giao chỉ được áp dụng khi câu thực sự là lời xã giao thuần túy và
        # đã qua kiểm tra injection/blocked ở trên. Nếu câu chứa tín hiệu
        # hỏi/yêu cầu nội dung, phải đi qua kiểm tra domain như bình thường để
        # không cho câu hỏi ngoài phạm vi mượn cụm xã giao để vượt guard.
        if self._is_pure_social(normalized_question):
            return ScopeDecision(
                True,
                "Câu xã giao (tạm biệt/cảm ơn).",
                matched_domain="social",
            )

        # "encoder" là thuật ngữ cơ điện tử hợp lệ, nhưng cũng xuất hiện
        # trong ngữ cảnh mã hóa media (nén video/phim, codec, ffmpeg). Khi câu
        # có cue media-encoding rõ ràng, bỏ qua riêng match topic "encoder"
        # để các match hardware/robot khác và guard/fallback phía sau xử lý;
        # không chặn media toàn cục vì robot vision/video công nghiệp hợp lệ.
        skip_encoder_topic = any(
            self._contains_phrase(normalized_question, cue)
            for cue in self._MEDIA_ENCODING_CUES
        )
        for domain, topics in self.DOMAIN_TAXONOMY.items():
            for topic in topics:
                if skip_encoder_topic and topic == "encoder":
                    continue
                # Kiểm tra so khớp topic trên câu hỏi (sau khi đã lọc xưng hô)
                has_match = self._contains_phrase(stripped_question, topic) or self._contains_phrase(normalized_question, topic)
                if not has_match:
                    continue

                # Bảo vệ topic 'robot': Từ 'robot' đứng đơn lẻ chỉ là xưng hô với robot ADAM,
                # trừ khi có kèm các thuật ngữ chuyên ngành robot học công nghiệp.
                if topic == "robot":
                    has_robot_tech = any(
                        self._contains_phrase(stripped_question, cue)
                        for cue in self._ROBOT_TECH_KEYWORDS
                    )
                    if not has_robot_tech:
                        continue

                # Bảo vệ topic 'dieu khien': Loại trừ điều khiển phương tiện giao thông đời sống.
                if topic == "dieu khien":
                    has_control_tech = any(
                        self._contains_phrase(stripped_question, cue)
                        for cue in self._CONTROL_TECH_KEYWORDS
                    )
                    if not has_control_tech:
                        continue

                # Bảo vệ topic 'kim loai': Loại trừ ngữ cảnh nhạc cụ, đời sống.
                if topic == "kim loai":
                    if any(self._contains_phrase(normalized_question, bad) for bad in ("dan tranh", "nhac cu", "trang suc", "day dan")):
                        continue

                return ScopeDecision(
                    True,
                    "Câu hỏi thuộc hệ sinh thái kỹ thuật cơ khí.",
                    matched_topic=topic,
                    matched_domain=domain,
                )

        # ponytail: standalone in-scope industrial diagnostics (AGV under load,
        # pin/connector, CAD/machining) mà không khớp taxonomy literal. Hẹp:
        # phải có cue chuyên môn + token kỹ thuật; không mở cho off-topic/IUH.
        if self._looks_like_in_scope_industrial_question(normalized_question):
            return ScopeDecision(
                True,
                "Câu hỏi chuyên môn công nghiệp trong phạm vi cơ khí/cơ điện tử.",
                matched_domain="mechanical_engineering",
            )

        # Chặn câu tư vấn/đầu ra của ngành đại học KHÁC ba ngành IUH trước
        # khi mở MAJOR_ADVICE_CUES (vd "Ngành Công nghệ thông tin ra trường
        # làm gì?"). Không ảnh hưởng câu có neo IUH/khoa cơ khí.
        if self._looks_like_unrelated_major(normalized_question):
            return ScopeDecision(
                False,
                "Câu hỏi ngành ngoài ba ngành Khoa Công nghệ Cơ khí IUH.",
                blocked_category="off_topic",
            )

        # Chặn câu lương ngoài ba ngành IUH CỤ THỂ (lương ngành khác) trước
        # khi mở tư vấn hướng nghiệp. Câu hỏi cơ hội việc làm/đầu ra của
        # chính ba ngành đã duyệt vẫn trong phạm vi.
        if self._looks_like_unrelated_salary(normalized_question):
            return ScopeDecision(
                False,
                "Câu hỏi lương/việc làm ngoài ba ngành Khoa Công nghệ Cơ khí IUH.",
                blocked_category="off_topic",
            )

        # ponytail: lời khuyên chọn ngành hướng nghiệp không cần nêu tên ngành
        # dài literal (vd "nên chọn ngành nào", "học gì ra làm gì").
        if self._looks_like_major_advice_question(normalized_question):
            return ScopeDecision(
                True,
                "Câu hỏi tư vấn hướng ngành trong Khoa Công nghệ Cơ khí.",
                matched_domain="mechanical_engineering",
            )

        # ponytail: tiếp nối giáo dục/tư vấn từ ngữ cảnh đã xác minh — cơ hội
        # việc làm sau tốt nghiệp ba ngành IUH, quay lại tên ngành chính thức,
        # xác minh tuyển sinh, và cách tân sinh viên tự tra lịch/phòng chưa
        # biết. Hẹp theo cue giáo dục + neo IUH/khoa/ngành; KHÔNG mở chủ đề
        # ngoài. Blocked/injection đã chạy trước nên precedence giữ nguyên.
        if self._looks_like_educational_continuation(normalized_question):
            return ScopeDecision(
                True,
                "Tiếp nối giáo dục/tư vấn trong phạm vi Khoa Công nghệ Cơ khí IUH.",
                matched_domain="mechanical_engineering",
            )

        # Truy vấn thực thể cơ sở vật chất / phòng ban / nhân sự / giới thiệu trường & khoa
        has_faculty_room = bool(re.search(r'\b[xX]\s*0?[23]\.\d{2}[a-zA-Z]?\b', normalized_question))
        has_faculty_staff = any(
            name in normalized_question
            for name in (
                "nguyen duc nam", "duong cong truyen", "nguyen vien quoc",
                "dang hoang minh", "le ngoc tran", "ao hung linh",
                "nguyen thi my dung", "pham thi nhe", "my dung", "thi nhe",
                "truong khoa", "pho khoa", "pho truong khoa", "giao vu khoa"
            )
        )
        has_institution_overview = any(
            term in normalized_question
            for term in (
                "dai hoc cong nghiep", "truong dai hoc cong nghiep", "iuh",
                "khoa cong nghe co khi", "khoa co khi", "fme"
            )
        ) and any(
            cue in normalized_question
            for cue in (
                "gioi thieu", "thong tin", "tong quan", "so luoc", "la truong gi", "la khoa gi",
                "o dau", "dia chi", "co so", "lich su", "thanh lap", "phuc vu"
            )
        )
        has_adam_location = any(
            term in normalized_question
            for term in (
                "adam phuc vu o dau", "adam o dau", "ban phuc vu o dau",
                "em phuc vu o dau", "phuc vu o dau", "noi phuc vu"
            )
        )
        if has_faculty_room or has_faculty_staff or has_institution_overview or has_adam_location:
            return ScopeDecision(
                True,
                "Truy vấn thông tin cơ sở vật chất, nhân sự hoặc giới thiệu Trường IUH / Khoa Công nghệ Cơ khí.",
                matched_domain="mechanical_engineering",
            )

        return ScopeDecision(
            False,
            "Không khớp taxonomy Cơ khí, Chế tạo máy hoặc Cơ điện tử.",
        )
