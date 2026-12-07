"""Ngữ cảnh thời gian thực (giờ Việt Nam - Asia/Ho_Chi_Minh) cho Robot Adam.

Module thuần Python (không I/O, không phụ thuộc các module khác của dự án):
- Xác định khung giờ trong ngày (sáng / trưa / chiều / tối / khuya).
- Tạo dòng ngữ cảnh thời gian cho prompt LLM và câu trả lời khi hỏi giờ/ngày.
- Kiểm tra xung đột lời chúc theo buổi (`daypart_conflicts`) — single source of truth
  cho cả lint kho câu thoại tĩnh và hậu kiểm output LLM.
- Hỗ trợ inject đồng hồ qua `_clock` (hoặc tham số `now=`) cho unit test.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Callable, Literal
from zoneinfo import ZoneInfo


_ICT_FALLBACK = timezone(timedelta(hours=7), "ICT")


def _resolve_vn_tz(zoneinfo_cls=ZoneInfo):
    """Lấy múi giờ Asia/Ho_Chi_Minh, fallback an toàn sang UTC+7 (ICT) nếu thiếu tzdata."""
    try:
        return zoneinfo_cls("Asia/Ho_Chi_Minh")
    except Exception:
        return _ICT_FALLBACK


VN_TZ = _resolve_vn_tz()


class DayPart(str, Enum):
    MORNING = "sang"
    NOON = "trua"
    AFTERNOON = "chieu"
    EVENING = "toi"
    LATE_NIGHT = "khuya"


DAY_PART_VI: dict[DayPart, str] = {
    DayPart.MORNING: "buổi sáng",
    DayPart.NOON: "buổi trưa",
    DayPart.AFTERNOON: "buổi chiều",
    DayPart.EVENING: "buổi tối",
    DayPart.LATE_NIGHT: "đêm khuya",
}

DAY_PART_SHORT_VI: dict[DayPart, str] = {
    DayPart.MORNING: "sáng",
    DayPart.NOON: "trưa",
    DayPart.AFTERNOON: "chiều",
    DayPart.EVENING: "tối",
    DayPart.LATE_NIGHT: "đêm",
}

WEEKDAYS_VI: tuple[str, ...] = (
    "Thứ Hai",
    "Thứ Ba",
    "Thứ Tư",
    "Thứ Năm",
    "Thứ Sáu",
    "Thứ Bảy",
    "Chủ Nhật",
)

# Điểm inject đồng hồ duy nhất cho toàn hệ thống (tests monkeypatch biến này).
_clock: Callable[[], datetime] = lambda: datetime.now(VN_TZ)

_MIN_RELIABLE_YEAR = 2026

UNRELIABLE_CLOCK_RESPONSE = (
    "Dạ, hiện đồng hồ của em chưa được đồng bộ nên em chưa báo giờ chính xác được ạ."
)


def _normalize_vn(text: str) -> str:
    """Chuẩn hóa tiếng Việt không dấu, chữ thường, gộp khoảng trắng."""
    if not text:
        return ""
    s = unicodedata.normalize("NFD", str(text))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = s.replace("đ", "d").replace("Đ", "D").lower()
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def now_vn(now: datetime | None = None) -> datetime:
    """Trả về datetime theo múi giờ Việt Nam (naive coi là giờ VN; aware chuyển sang VN_TZ)."""
    dt = _clock() if now is None else now
    if dt.tzinfo is None:
        return dt.replace(tzinfo=VN_TZ)
    return dt.astimezone(VN_TZ)


def day_part(now: datetime | None = None) -> DayPart:
    """Phân loại khung giờ Việt Nam theo khoảng nửa mở [a, b)."""
    hour = now_vn(now).hour
    if 5 <= hour < 11:
        return DayPart.MORNING
    if 11 <= hour < 13:
        return DayPart.NOON
    if 13 <= hour < 18:
        return DayPart.AFTERNOON
    if 18 <= hour < 22:
        return DayPart.EVENING
    return DayPart.LATE_NIGHT


def clock_is_reliable(now: datetime | None = None) -> bool:
    """Kiểm tra đồng hồ hệ thống có đáng tin hay chưa (tránh RTC/NTP chưa sync về năm 1970/2000)."""
    return now_vn(now).year >= _MIN_RELIABLE_YEAR


@dataclass(frozen=True)
class TimeContext:
    now: datetime
    part: DayPart
    reliable: bool

    @property
    def part_vi(self) -> str:
        return DAY_PART_VI[self.part]

    def prompt_line(self) -> str:
        """Một dòng ngữ cảnh thời gian để chèn vào prompt LLM (rỗng nếu đồng hồ chưa tin cậy)."""
        if not self.reliable:
            return ""
        weekday = WEEKDAYS_VI[self.now.weekday()]
        return (
            f"- Thời điểm hiện tại (giờ Việt Nam): {self.now.hour} giờ {self.now.minute:02d}, "
            f"{self.part_vi}, {weekday} {self.now.day:02d}/{self.now.month:02d}/{self.now.year}. "
            "Lời chào/chúc (nếu có) phải khớp buổi này; không tự nhắc giờ nếu người dùng không hỏi."
        )

    def spoken_time(self) -> str:
        """Chuỗi giờ tự nhiên cho TTS (vd: '21 giờ 35 phút tối')."""
        short_part = DAY_PART_SHORT_VI[self.part]
        if self.now.minute == 0:
            return f"{self.now.hour} giờ {short_part}"
        return f"{self.now.hour} giờ {self.now.minute:02d} phút {short_part}"

    def spoken_date(self) -> str:
        """Chuỗi thứ/ngày/tháng/năm tự nhiên cho TTS (vd: 'Thứ Hai, ngày 7 tháng 12 năm 2026')."""
        weekday = WEEKDAYS_VI[self.now.weekday()]
        return f"{weekday}, ngày {self.now.day} tháng {self.now.month} năm {self.now.year}"


def get_time_context(now: datetime | None = None) -> TimeContext:
    """Tạo đối tượng TimeContext bất biến cho thời điểm hiện tại hoặc `now` được truyền vào."""
    dt = now_vn(now)
    return TimeContext(
        now=dt,
        part=day_part(dt),
        reliable=dt.year >= _MIN_RELIABLE_YEAR,
    )


# Cụm từ đa từ cấm theo từng buổi (so khớp trên text đã bỏ dấu, ranh giới từ).
# Không bao giờ dùng token đơn như "toi" (trùng "tôi") để tránh false positive.
_FORBIDDEN_PHRASES_BY_PART: dict[DayPart, tuple[str, ...]] = {
    DayPart.MORNING: (
        "buoi trua",
        "buoi chieu",
        "buoi toi",
        "ngu ngon",
        "nghi ngoi som",
        "khuya roi",
    ),
    DayPart.NOON: (
        "buoi sang",
        "ngay moi",
        "buoi chieu",
        "buoi toi",
        "ngu ngon",
        "khuya roi",
    ),
    DayPart.AFTERNOON: (
        "buoi sang",
        "ngay moi",
        "buoi trua",
        "buoi toi",
        "ngu ngon",
        "khuya roi",
    ),
    DayPart.EVENING: (
        "buoi sang",
        "buoi trua",
        "buoi chieu",
        "ngay moi",
        "ngay tot lanh",
    ),
    DayPart.LATE_NIGHT: (
        "buoi sang",
        "buoi trua",
        "buoi chieu",
        "ngay moi",
        "ngay tot lanh",
        "buoi toi vui ve",
    ),
}

_WISH_GOOD_DAY_RE = re.compile(r"\bchuc\b(?:\W+\w+){0,8}\W+mot ngay\b")
_PARTS_FORBIDDING_GOOD_DAY = frozenset({DayPart.EVENING, DayPart.LATE_NIGHT})


def daypart_conflicts(text: str, part: DayPart) -> list[str]:
    """Trả về danh sách cụm từ xung đột với `part` trong `text` (rỗng nếu phù hợp)."""
    norm = _normalize_vn(text)
    if not norm:
        return []
    conflicts: list[str] = []
    for phrase in _FORBIDDEN_PHRASES_BY_PART.get(part, ()):
        if re.search(r"\b" + re.escape(phrase) + r"\b", norm):
            conflicts.append(phrase)
    if part in _PARTS_FORBIDDING_GOOD_DAY and _WISH_GOOD_DAY_RE.search(norm):
        conflicts.append("chuc ... mot ngay")
    return conflicts


# --- Nhận diện câu hỏi trực tiếp về giờ / thứ / ngày hiện tại ---

_TIME_QUERY_DOMAIN_EXCLUSIONS: tuple[str, ...] = (
    "nganh", "mon", "hoc phan", "tin chi", "plc", "scada", "cnc",
    "robot cong nghiep", "canh tay robot",
    "phong", "khoa", "thay giao", "co giao", "giang vien",
    "diem chuan", "hoc phi", "tuyen sinh",
    "gioi thieu", "ban la ai", "may la ai", "ai la",
    "lich", "mo cua", "dong cua", "hoc", "thi cu", "ky thi", "phong thi", "lich thi",
    "nop", "han", "thoi khoa bieu", "dang ky", "bao cao", "hoi thao", "tot nghiep",
    "khai giang", "ho so",
)

# Trợ từ / xưng hô được phép đứng sau câu hỏi giờ/ngày ở cuối câu
_TAIL_PARTICLES = r"(?: (?:vay|a|nhi|roi|ha|he|em|ban|adam|nhe|nha|oi|ngay|chua|nao|the))*"

_TIME_QUERY_RES: tuple[re.Pattern[str], ...] = (
    re.compile(rf"\b(?:bay gio|hien tai|gio nay)(?: thi)?(?: la)? may gio{_TAIL_PARTICLES}$"),
    re.compile(rf"(?<!\bluc )\bmay gio roi{_TAIL_PARTICLES}$"),
    re.compile(rf"\bcho (?:minh |toi |em |anh |chi )?hoi(?: bay gio| hien tai)?(?: la)? may gio{_TAIL_PARTICLES}$"),
)

_WEEKDAY_QUERY_RES: tuple[re.Pattern[str], ...] = (
    re.compile(rf"\bhom nay(?: la)? thu may{_TAIL_PARTICLES}$"),
)

_DATE_QUERY_RES: tuple[re.Pattern[str], ...] = (
    re.compile(rf"\bhom nay(?: la)? ngay (?:bao nhieu|may){_TAIL_PARTICLES}$"),
    re.compile(rf"\b(?:thang nay(?: la)?|(?:bay gio|hom nay) la) thang may{_TAIL_PARTICLES}$"),
    re.compile(rf"\bnam nay(?: la)? nam (?:bao nhieu|may){_TAIL_PARTICLES}$"),
)


def detect_time_query(text: str) -> Literal["time", "date", "weekday"] | None:
    """Phát hiện câu hỏi trực tiếp về giờ/thứ/ngày hiện tại.

    Neo cuối câu với trợ từ cho phép và loại trừ các cụm miền nghiệp vụ/di chuyển
    (vd: 'thang máy rồi', 'thử máy', 'hôm nay là ngày khai giảng', 'phòng thí nghiệm mở cửa mấy giờ').
    """
    norm = _normalize_vn(text)
    if not norm:
        return None
    for marker in _TIME_QUERY_DOMAIN_EXCLUSIONS:
        if re.search(r"\b" + re.escape(marker) + r"\b", norm):
            return None
    if any(rx.search(norm) for rx in _TIME_QUERY_RES):
        return "time"
    if any(rx.search(norm) for rx in _WEEKDAY_QUERY_RES):
        return "weekday"
    if any(rx.search(norm) for rx in _DATE_QUERY_RES):
        return "date"
    return None


def format_time_query_answer(
    kind: Literal["time", "date", "weekday"],
    ctx: TimeContext,
) -> str:
    """Tạo câu trả lời tự nhiên (tiếng Việt, sẵn sàng cho TTS) cho câu hỏi giờ/ngày."""
    if not ctx.reliable:
        return UNRELIABLE_CLOCK_RESPONSE
    if kind == "time":
        return f"Dạ, bây giờ là {ctx.spoken_time()} ạ."
    return f"Dạ, hôm nay là {ctx.spoken_date()} ạ."
