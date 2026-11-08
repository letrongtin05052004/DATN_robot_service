"""Deterministic 2-Stage Intent Router (T0 Safety/Control Gate + T1 Action vs. Q&A).

Separates conversational Q&A from physical navigation requests, prevents `"dừng lại"`
or `"cảm ơn"` from accidentally ending the session or poisoning the queue, enforces
mandatory confirmation for anaphora and staff-name destinations, and maintains
encapsulated 2-turn anaphora memory.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re
import time
from typing import Optional

from .room_registry import RoomEntry, RoomMatch, RoomRegistry, fold_tokens
from .session_mode_policy import NavMode


class IntentKind(str, Enum):
    CONTROL_PAUSE = "CONTROL_PAUSE"
    CONTROL_RESUME = "CONTROL_RESUME"
    CONTROL_CANCEL_NAV = "CONTROL_CANCEL_NAV"
    CONTROL_CONFIRM = "CONTROL_CONFIRM"
    CONTROL_DENY = "CONTROL_DENY"
    CONTROL_GO_HOME = "CONTROL_GO_HOME"
    CONTROL_NOOP = "CONTROL_NOOP"
    POLITE_THANKS_IN_MOTION = "POLITE_THANKS_IN_MOTION"
    FAREWELL_DURING_NAV = "FAREWELL_DURING_NAV"
    CONFIRM_NAVIGATION = "CONFIRM_NAVIGATION"
    NAVIGATE = "NAVIGATE"
    REPLACE_NAV = "REPLACE_NAV"
    CLARIFY_ROOM = "CLARIFY_ROOM"
    AMBIGUOUS_DIRECTION = "AMBIGUOUS_DIRECTION"
    NON_NAVIGABLE_ROOM = "NON_NAVIGABLE_ROOM"
    QA_CHAT = "QA_CHAT"


@dataclass(frozen=True)
class IntentRouteResult:
    kind: IntentKind
    raw_text: str
    room: Optional[RoomEntry] = None
    candidates: tuple[RoomEntry, ...] = ()
    clarification_prompt: str = ""
    matched_by: str = ""


# NOTE: Bare folded "dung" and "khoan" are intentionally excluded from `_PAUSE_PHRASES`
# because accent-stripping maps "đúng" ("đúng rồi"), "dùng" ("dùng máy CNC"), and name
# "Dung" ("Cô Dung") to "dung"! Single-word "dừng!" / "khoan!" is matched on accented raw text.
_PAUSE_PHRASES = (
    "dung lai",
    "dung xe",
    "dung di",
    "khoan da",
    "khoan dung",
    "tam dung",
    "doi chut",
    "doi xiu",
    "cho chut",
    "cho xiu",
    "dung yen",
    "stop",
)

_ACCENTED_STANDALONE_STOP_RE = re.compile(
    r"^(?:ê\s+|ơi\s+|adam\s+|dạ\s+)?(?:dừng|khoan)(?:\s+ạ|\s+nhé|\s+đi|\s+lại|\s+đã)?$",
    re.IGNORECASE,
)

_PAUSE_DISQUALIFIERS = (
    "dung roi",
    "dung vay",
    "dung khong",
    "su dung",
    "dung may",
    "co dung",
    "thay dung",
)

_EXPLICIT_SESSION_END_PHRASES = (
    "dung cuoc tro chuyen",
    "ket thuc cuoc tro chuyen",
    "ket thuc phien",
)

_CANCEL_NAV_PHRASES = (
    "huy dan duong",
    "huy di chuyen",
    "khong di nua",
    "thoi khong di nua",
    "dung dan duong",
    "ngung dan duong",
    "huy lo trinh",
    "quay lai cho cu",
)

_RESUME_PHRASES = (
    "di tiep",
    "tiep tuc di",
    "tiep tuc dan duong",
    "dan tiep",
    "di thoi",
    "tiep tuc",
)

# Unambiguous confirm phrases (NOTE: bare "co" is intentionally excluded to prevent
# matching "có" as a verb/existential in normal questions!)
_CONFIRM_PHRASES = (
    "dong y",
    "ok",
    "oke",
    "duoc",
    "duoc roi",
    "vang",
    "da vang",
    "di luon",
    "dan di",
    "dan luon",
    "co chu",
    "da co",
    "tiep tuc di",
    "dung roi",
    "phai roi",
    "chinh xac",
)

_STANDALONE_GUIDE_CONFIRM_RE = re.compile(
    r"^(?:(?:đúng\s+rồi|đúng|ừ|ờ|vâng|dạ|ok|oke)\s*,?\s*)?(?:bạn\s+|em\s+)?dẫn\s+(?:mình|tôi|em|anh|chị)\s+đi(?:\s+(?:đi|nhé|với|ạ|luôn))?[,\.\?!;:\s]*$",
    re.IGNORECASE | re.UNICODE,
)

_MOTION_NEGATION_RE = re.compile(
    r"(?<![\wÀ-ỹ])(?:không|đừng|khỏi|chưa)\s+(?:cần\s+)?(?:phải\s+)?(?:dẫn|đưa|đi|về|tới|đến|qua)(?![\wÀ-ỹ])",
    re.IGNORECASE | re.UNICODE,
)

_ACCENTED_STANDALONE_CO_RE = re.compile(
    r"^(?:dạ\s+|ờ\s+|ừ\s+)?có(?:\s+ạ|\s+nhé|\s+chứ|\s+đi|\s+luôn)?$",
    re.IGNORECASE,
)

_QUESTION_DISQUALIFIERS = ("khong", "gi", "sao", "nao", "dau", "may", "ai", "bao nhieu")

_DENY_PHRASES = (
    "khong",
    "thoi",
    "khong can",
    "khong di",
    "bo qua",
    "huy",
    "khong can dau",
    "khong phai",
)

_GO_HOME_PHRASES = (
    "ve tram home",
    "ve tram truc",
    "quay ve tram",
    "ve tram xuat phat",
    "ve vi tri ban dau",
)

_THANKS_ONLY_PATTERNS = (
    r"^(?:da\s+|vang\s+)?(?:cam\s+on|thank\s+you|thanks)(?:\s+em|\s+adam|\s+ban|\s+nhieu|\s+nhe|\s+nha|\s+a)*$",
)

_STANDALONE_FAREWELL_PATTERNS = (
    r"^(?:da\s+|vang\s+|thoi\s+)?(?:tam\s+biet|hen\s+gap\s+lai|bye|goodbye)(?:\s+em|\s+adam|\s+ban|\s+nhe|\s+nha|\s+a)*$",
    r"^(?:da\s+|thoi\s+)?(?:dung\s+cuoc\s+tro\s+chuyen|ket\s+thuc\s+cuoc\s+tro\s+chuyen|ket\s+thuc\s+phien)(?:\s+em|\s+adam|\s+nhe|\s+a|\s+di)*$",
)

# Explicit physical guidance action patterns (T1 -> NAVIGATE / CONFIRM_NAVIGATION)
# Negative lookbehind `(?<!huong\s)` prevents matching "hướng dẫn" ("huong dan") as physical "dẫn".
_EXPLICIT_GUIDE_PATTERNS = (
    r"(?<!huong\s)\bdan\s+(?:toi|minh|em|anh|chi|chung\s+toi|khach|duong)\b",
    r"(?<!huong\s)\bdan\s+(?:den|toi|qua|sang|vao|ra|len|xuong)\b",
    r"\bdua\s+(?:toi|minh|em|anh|chi|chung\s+toi)\s+(?:den|toi|qua|sang|di|gap)\b",
    r"\bchi\s+duong\s+(?:va\s+)?dan\b",
    r"\bdi\s+cung\s+(?:toi|minh|em|anh|chi)\b",
    r"\btheo\s+adam\s+(?:den|toi)\b",
    r"\bcho\s+(?:toi|minh|em|anh|chi)\s+(?:di\s+)?(?:den|toi|qua|gap)\b",
    r"(?<!huong\s)\bdan\s+duong\s+(?:den|toi|cho|qua|di)\b",
    r"(?<!huong\s)\bdan\s+duong\s+giup\b",
)

_REPLACE_NAV_PATTERNS = (
    r"\bdoi\s+sang\b",
    r"\bchuyen\s+sang\b",
    r"\bkhong\s+di\s+.+\s+nua\s+ma\s+di\b",
    r"\bthay\s+bang\b",
)

# Informational / Q&A attributes -> MUST stay QA_CHAT even when a room is named!
_INFO_ONLY_MARKERS = (
    "la ai",
    "ten gi",
    "chuc nang",
    "lam gi",
    "day mon gi",
    "mon gi",
    "hoc gi",
    "co may",
    "thiet bi gi",
    "email",
    "so dien thoai",
    "lien he",
    "gio lam viec",
    "mo cua",
    "nganh nao",
    "gioi thieu",
    "thong tin",
    "cho hoi ve",
)

# Ambiguous location questions ("phòng X ở đâu", "làm sao tới phòng X") -> offer to guide
_LOCATION_QUERY_PATTERNS = (
    r"\bo\s+dau\b",
    r"\bnam\s+o\s+dau\b",
    r"\bhuong\s+nao\b",
    r"\bloi\s+nao\b",
    r"\bdi\s+duong\s+nao\b",
    r"\blam\s+sao\s+(?:de\s+)?(?:den|toi|qua)\b",
    r"\bchi\s+duong\b",
)

_ANAPHORA_PATTERNS = (
    r"\bdan\s+(?:toi|minh|em|anh|chi)?\s*(?:den|toi|qua)\s+(?:do|day|phong\s+do|cho\s+do|phong\s+nay)\b",
    r"\bdua\s+(?:toi|minh|em|anh|chi)\s+(?:den|toi|qua)\s+(?:do|day|phong\s+do|cho\s+do|phong\s+nay)\b",
    r"\bvay\s+dan\s+(?:toi|minh|em|anh|chi)(?:\s+(?:di|luon|den\s+do|toi\s+do))?\b",
)


class NavigationIntentRouter:
    """Fast `<2 ms` deterministic router with 2-turn anaphora memory and stop cooldown."""

    CONTROL_COOLDOWN_S = 2.0
    ANAPHORA_MAX_TURNS = 2

    def __init__(self, registry: RoomRegistry) -> None:
        self.registry = registry
        self._last_mentioned_room: Optional[RoomEntry] = None
        self._last_mentioned_turn: int = 0
        self._turn_counter: int = 0
        self._last_control_at_mono: float = -100.0
        self._last_control_kind: Optional[IntentKind] = None

    def record_room_mention(self, text: str) -> Optional[RoomEntry]:
        """Record a mentioned room in standalone Q&A tests or turns."""
        self._turn_counter += 1
        return self._update_mentioned_room_from_text(text)

    def observe_qa_turn(self, question_text: str, answer_text: str = "") -> Optional[RoomEntry]:
        """Update anaphora room memory from a completed Q&A turn without double-counting turns."""
        room = self._update_mentioned_room_from_text(question_text)
        if room is None and answer_text:
            room = self._update_mentioned_room_from_text(answer_text)
        return room

    def _update_mentioned_room_from_text(self, text: str) -> Optional[RoomEntry]:
        if not text:
            return None
        match = self.registry.resolve(text)
        if match.status == "EXACT" and match.room is not None and match.room.key != "home":
            self._last_mentioned_room = match.room
            self._last_mentioned_turn = self._turn_counter
            return match.room
        return None

    def set_last_mentioned_room(self, room: Optional[RoomEntry]) -> None:
        if room is None:
            self._last_mentioned_room = None
            return
        self._turn_counter += 1
        self._last_mentioned_room = room
        self._last_mentioned_turn = self._turn_counter

    def clear_context(self) -> None:
        self._last_mentioned_room = None
        self._last_mentioned_turn = 0
        self._turn_counter = 0
        self._last_control_at_mono = -100.0
        self._last_control_kind = None

    def _get_recent_anaphora_room(self) -> Optional[RoomEntry]:
        if self._last_mentioned_room is None:
            return None
        if (self._turn_counter - self._last_mentioned_turn) <= self.ANAPHORA_MAX_TURNS:
            return self._last_mentioned_room
        return None

    @staticmethod
    def is_emergency_stop_phrase(text: str) -> bool:
        """True if `text` is a short physical stop/pause phrase (safety-first & accent-safe)."""
        raw = (text or "").strip()
        ft = fold_tokens(raw)
        words = ft.split()
        if not words:
            return False
        padded = f" {ft} "
        if any(f" {ep} " in padded for ep in _EXPLICIT_SESSION_END_PHRASES):
            return False
        # 0. Explicit leading emergency stop prefix ("Dừng lại cho em hỏi phòng X03.04 ở đâu nhé")
        if any(ft.startswith(pref) for pref in ("dung lai ", "khoan da ", "tam dung ", "dung xe ", "stop ")):
            return True
        if len(words) > 9:
            return False
        # 1. Multi-word unambiguous stop phrases ("dừng lại", "khoan đã", "tạm dừng", "stop"...)
        #    MUST match even when followed by exclamations/particles ("nào", "có ai kìa", "sao đi nhanh thế?").
        if any(f" {p} " in padded for p in _PAUSE_PHRASES):
            return True
        # 2. Single-word accented fallback ("Dừng!", "Khoan!") applies strict question/collision guards.
        if len(words) > 5 or "?" in raw:
            return False
        if any(f" {dq} " in padded for dq in _PAUSE_DISQUALIFIERS):
            return False
        if any(f" {q} " in padded for q in _QUESTION_DISQUALIFIERS):
            return False
        cleaned_raw = re.sub(r"^[,\.\?!;:\s]+|[,\.\?!;:\s]+$", "", raw)
        return bool(_ACCENTED_STANDALONE_STOP_RE.match(cleaned_raw))

    @classmethod
    def is_homing_stop_or_cancel_phrase(cls, text: str) -> bool:
        """Used by VoiceListener during HOMING when conversation_active is False."""
        if cls.is_emergency_stop_phrase(text):
            return True
        ft = fold_tokens(text)
        if not ft or len(ft.split()) > 8:
            return False
        padded = f" {ft} "
        return any(f" {p} " in padded for p in _CANCEL_NAV_PHRASES)

    @staticmethod
    def is_thanks_only(text: str) -> bool:
        raw = (text or "").strip()
        if "?" in raw:
            return False
        ft = fold_tokens(raw)
        if not ft or len(ft.split()) > 7:
            return False
        return any(re.match(pat, ft) is not None for pat in _THANKS_ONLY_PATTERNS)

    @staticmethod
    def is_standalone_farewell(text: str) -> bool:
        """True ONLY for short standalone farewell/end-session phrases (<= 5 words, not questions)."""
        raw = (text or "").strip()
        if not raw or "?" in raw:
            return False
        ft = fold_tokens(raw)
        words = ft.split()
        if not words or len(words) > 5:
            return False
        padded = f" {ft} "
        if any(f" {q} " in padded for q in _QUESTION_DISQUALIFIERS):
            return False
        return any(re.match(pat, ft) is not None for pat in _STANDALONE_FAREWELL_PATTERNS)

    @classmethod
    def is_farewell_or_stop_utterance(cls, text: str) -> bool:
        """True if `text` is a standalone thanks, stop, or farewell phrase that must not enter QA queue."""
        if not text:
            return False
        return (
            cls.is_thanks_only(text)
            or cls.is_emergency_stop_phrase(text)
            or cls.is_standalone_farewell(text)
        )

    @staticmethod
    def _has_motion_negation(raw: str) -> bool:
        if not raw:
            return False
        return bool(_MOTION_NEGATION_RE.search(raw))

    @staticmethod
    def is_strict_confirm(raw: str, ft: str, padded: str) -> bool:
        if not ft or len(ft.split()) > 9:
            return False
        if "?" in raw:
            return False
        cleaned_raw = re.sub(r"^[,\.\?!;:\s]+|[,\.\?!;:\s]+$", "", raw.strip())
        if _ACCENTED_STANDALONE_CO_RE.match(cleaned_raw) or _STANDALONE_GUIDE_CONFIRM_RE.match(cleaned_raw):
            return True
        question_disqualifiers = ("khong", "gi", "sao", "nao", "dau", "may", "ai", "bao nhieu")
        if any(f" {q} " in padded for q in question_disqualifiers):
            return False
        return any(f" {p} " in padded for p in _CONFIRM_PHRASES)

    def _emit_with_cooldown(self, kind: IntentKind, raw: str, mono: float) -> IntentRouteResult:
        if (
            self._last_control_kind == kind
            and (mono - self._last_control_at_mono) < self.CONTROL_COOLDOWN_S
        ):
            return IntentRouteResult(kind=IntentKind.CONTROL_NOOP, raw_text=raw)
        self._last_control_kind = kind
        self._last_control_at_mono = mono
        return IntentRouteResult(kind=kind, raw_text=raw)

    def route(
        self,
        text: str,
        *,
        nav_mode: NavMode,
        awaiting_confirmation: bool = False,
        now_mono: Optional[float] = None,
    ) -> IntentRouteResult:
        """Classify utterance into T0 control or T1 navigation vs. Q&A."""
        mono = float(time.monotonic() if now_mono is None else now_mono)
        raw = (text or "").strip()
        ft = fold_tokens(raw)
        if not ft or raw in {"__greeting__", "__clarify__"}:
            return IntentRouteResult(kind=IntentKind.QA_CHAT, raw_text=raw)

        padded = f" {ft} "
        word_count = len(ft.split())
        is_explicit_session_end = any(f" {ep} " in padded for ep in _EXPLICIT_SESSION_END_PHRASES)

        nav_in_flight = nav_mode in {
            NavMode.GUIDING_DEPARTING,
            NavMode.GUIDING_MOVING,
            NavMode.GUIDING_PAUSED,
            NavMode.HOMING_ANNOUNCE,
            NavMode.HOMING,
            NavMode.HOMING_PAUSED,
        }
        homing_family = nav_mode in {
            NavMode.HOMING_ANNOUNCE,
            NavMode.HOMING,
            NavMode.HOMING_PAUSED,
            NavMode.HOMING_STUCK,
        }

        # =====================================================================
        # STAGE T0: Deterministic Safety / Control Gate
        # =====================================================================
        if nav_in_flight and word_count <= 8 and any(f" {p} " in padded for p in _CANCEL_NAV_PHRASES):
            # During HOMING, never map cancel to ENGAGED; always map to PAUSE so 45s auto-resume holds!
            target_kind = (
                IntentKind.CONTROL_PAUSE if homing_family else IntentKind.CONTROL_CANCEL_NAV
            )
            return self._emit_with_cooldown(target_kind, raw, mono)

        # Intercept physical "dừng lại" / "khoan đã" / "tạm dừng" in ALL active/session modes
        # so it NEVER leaks into `assistant.py` as `goodbye` -> unwanted HOMING!
        if nav_mode != NavMode.IDLE and self.is_emergency_stop_phrase(raw):
            return self._emit_with_cooldown(IntentKind.CONTROL_PAUSE, raw, mono)

        if nav_mode in {NavMode.GUIDING_PAUSED, NavMode.HOMING_PAUSED}:
            if word_count <= 7 and any(f" {p} " in padded for p in _RESUME_PHRASES):
                return self._emit_with_cooldown(IntentKind.CONTROL_RESUME, raw, mono)

        has_guide_verb = any(re.search(pat, ft) for pat in _EXPLICIT_GUIDE_PATTERNS)

        # Confirmation gate (queued NAV confirmation, staff/anaphora confirm, farewell confirm, or offer confirm)
        if awaiting_confirmation and word_count <= 9:
            # 1. Any denial or motion negation is ALWAYS CONTROL_DENY:
            # e.g. "không", "thôi", "không phải phòng CNC 2", "không về trạm home đâu", "đừng dẫn"
            is_motion_neg = self._has_motion_negation(raw)
            is_standalone_denial = any(f" {p} " in padded for p in _DENY_PHRASES)
            is_go_home_request = any(f" {p} " in padded for p in _GO_HOME_PHRASES) and not is_motion_neg
            has_new_room_navigate = has_guide_verb and self.registry.resolve(raw).status in {"EXACT", "AMBIGUOUS"} and not any(f" {p} " in padded for p in ("khong phai", "khong phai phong"))

            if (is_standalone_denial or is_motion_neg) and not is_go_home_request and not has_new_room_navigate:
                return IntentRouteResult(kind=IntentKind.CONTROL_DENY, raw_text=raw)

            # 2. Strict affirmative confirm (e.g. "đúng rồi", "dẫn mình đi đi", "đúng rồi phòng CNC 2", "đúng, dẫn mình đi")
            if self.is_strict_confirm(raw, ft, padded):
                return IntentRouteResult(kind=IntentKind.CONTROL_CONFIRM, raw_text=raw)

            # 3. If user mentions another room or destination without confirm/deny, fall through to T1 below!

        # Protect in-motion queue from standalone "cảm ơn" or standalone farewell phrases
        if nav_mode in {NavMode.GUIDING_DEPARTING, NavMode.GUIDING_MOVING, NavMode.GUIDING_PAUSED}:
            if self.is_thanks_only(raw):
                return IntentRouteResult(kind=IntentKind.POLITE_THANKS_IN_MOTION, raw_text=raw)
            if self.is_standalone_farewell(raw):
                return IntentRouteResult(kind=IntentKind.FAREWELL_DURING_NAV, raw_text=raw)

        # Explicit Go-Home command (with negation guard)
        if word_count <= 8 and any(f" {p} " in padded for p in _GO_HOME_PHRASES):
            if not self._has_motion_negation(raw):
                return IntentRouteResult(
                    kind=IntentKind.CONTROL_GO_HOME,
                    raw_text=raw,
                    room=self.registry.get_by_key("home"),
                )

        # Advance turn counter ONCE per non-control conversational/navigation utterance
        self._turn_counter += 1

        # =====================================================================
        # STAGE T1: Physical Navigation vs. Informational Q&A
        # =====================================================================
        if self._has_motion_negation(raw):
            return IntentRouteResult(kind=IntentKind.QA_CHAT, raw_text=raw)
        has_guide_verb = any(re.search(pat, ft) for pat in _EXPLICIT_GUIDE_PATTERNS)
        has_replace_verb = any(re.search(pat, ft) for pat in _REPLACE_NAV_PATTERNS)
        has_info_marker = any(f" {m} " in padded for m in _INFO_ONLY_MARKERS)
        has_location_query = any(re.search(pat, ft) for pat in _LOCATION_QUERY_PATTERNS)
        has_anaphora = any(re.search(pat, ft) for pat in _ANAPHORA_PATTERNS)

        room_match: RoomMatch = self.registry.resolve(raw)

        # Anaphora resolution ONLY when explicit demonstrative ("tới đó", "phòng đó", ...) is used!
        if room_match.status == "NONE" and has_anaphora:
            recent_room = self._get_recent_anaphora_room()
            if recent_room is None:
                return IntentRouteResult(
                    kind=IntentKind.CLARIFY_ROOM,
                    raw_text=raw,
                    clarification_prompt=(
                        "Dạ anh/chị muốn em dẫn tới phòng nào trên Lầu 3 ạ? "
                        "Anh/chị nói tên phòng hoặc mã phòng giúp em nhé ạ."
                    ),
                )
            room_match = RoomMatch(
                status="EXACT",
                room=recent_room,
                matched_by="anaphora",
            )

        if room_match.status == "NONE":
            has_explicit_room_noun = any(
                f" {w} " in padded for w in ("phong", "ptn", "pth", "xuong", "van phong", "lab")
            )
            if (has_guide_verb or has_replace_verb) and has_explicit_room_noun and not has_info_marker:
                return IntentRouteResult(
                    kind=IntentKind.CLARIFY_ROOM,
                    raw_text=raw,
                    clarification_prompt=(
                        "Dạ em chưa nghe rõ tên phòng ạ. "
                        "Anh/chị muốn em dẫn tới phòng nào trên Lầu 3 (hoặc nói mã phòng X03) giúp em nhé ạ."
                    ),
                )
            return IntentRouteResult(kind=IntentKind.QA_CHAT, raw_text=raw)

        if room_match.status == "AMBIGUOUS":
            if has_guide_verb or has_replace_verb:
                prompt = RoomRegistry.format_ambiguity_prompt(room_match.candidates)
                return IntentRouteResult(
                    kind=IntentKind.CLARIFY_ROOM,
                    raw_text=raw,
                    candidates=room_match.candidates,
                    clarification_prompt=prompt,
                    matched_by=room_match.matched_by,
                )
            return IntentRouteResult(kind=IntentKind.QA_CHAT, raw_text=raw)

        # Exact room matched!
        target_room = room_match.room
        assert target_room is not None

        # Pure informational questions ("Phòng X03.08 dạy môn gì?", "Trưởng khoa là ai?")
        if has_info_marker and not has_guide_verb and not has_replace_verb and not has_anaphora:
            if target_room.key != "home":
                self._last_mentioned_room = target_room
                self._last_mentioned_turn = self._turn_counter
            return IntentRouteResult(
                kind=IntentKind.QA_CHAT,
                raw_text=raw,
                room=target_room,
                matched_by=room_match.matched_by,
            )

        # Explicit physical navigation request ("Dẫn mình tới phòng CAD/CAM", "Đưa tôi đến gặp thầy Nam")
        if has_guide_verb or has_replace_verb or has_anaphora:
            if not target_room.navigable:
                return IntentRouteResult(
                    kind=IntentKind.NON_NAVIGABLE_ROOM,
                    raw_text=raw,
                    room=target_room,
                    clarification_prompt=RoomRegistry.format_non_navigable_guidance(target_room),
                    matched_by=room_match.matched_by,
                )
            if target_room.key != "home":
                self._last_mentioned_room = target_room
                self._last_mentioned_turn = self._turn_counter

            # Mandatory confirmation when destination is inferred via staff name or anaphora!
            if room_match.matched_by == "staff_name":
                person = room_match.matched_person or target_room.person_in_charge or "thầy/cô"
                prompt = (
                    f"Dạ {person} làm việc tại {target_room.display_name}, "
                    f"tuy nhiên hiện em không rõ thầy/cô có đang ở phòng không ạ. "
                    f"Anh/chị có muốn em dẫn tới {target_room.display_name} không ạ?"
                )
                return IntentRouteResult(
                    kind=IntentKind.CONFIRM_NAVIGATION,
                    raw_text=raw,
                    room=target_room,
                    clarification_prompt=prompt,
                    matched_by="staff_name",
                )

            if room_match.matched_by == "anaphora":
                prompt = (
                    f"Dạ anh/chị muốn em dẫn trực tiếp tới {target_room.display_name} "
                    f"đúng không ạ?"
                )
                return IntentRouteResult(
                    kind=IntentKind.CONFIRM_NAVIGATION,
                    raw_text=raw,
                    room=target_room,
                    clarification_prompt=prompt,
                    matched_by="anaphora",
                )

            kind = IntentKind.REPLACE_NAV if has_replace_verb else IntentKind.NAVIGATE
            return IntentRouteResult(
                kind=kind,
                raw_text=raw,
                room=target_room,
                matched_by=room_match.matched_by,
            )

        # Ambiguous location question ("Phòng Đo lường ở đâu vậy Adam?")
        # Staff location queries without a physical guide verb ("Cô Dung ở đâu?") stay QA_CHAT per R4.
        if has_location_query and room_match.matched_by != "staff_name":
            if not target_room.navigable:
                return IntentRouteResult(
                    kind=IntentKind.NON_NAVIGABLE_ROOM,
                    raw_text=raw,
                    room=target_room,
                    clarification_prompt=RoomRegistry.format_non_navigable_guidance(target_room),
                    matched_by=room_match.matched_by,
                )
            self._last_mentioned_room = target_room
            self._last_mentioned_turn = self._turn_counter
            offer_prompt = (
                f"Dạ {target_room.display_name} nằm trên {target_room.floor} {target_room.building}. "
                f"Anh/chị có muốn em dẫn trực tiếp đến đó luôn không ạ?"
            )
            return IntentRouteResult(
                kind=IntentKind.AMBIGUOUS_DIRECTION,
                raw_text=raw,
                room=target_room,
                clarification_prompt=offer_prompt,
                matched_by=room_match.matched_by,
            )

        # Default fallback: conversational Q&A while recording room mention for next-turn anaphora
        if target_room.key != "home":
            self._last_mentioned_room = target_room
            self._last_mentioned_turn = self._turn_counter
        return IntentRouteResult(
            kind=IntentKind.QA_CHAT,
            raw_text=raw,
            room=target_room,
            matched_by=room_match.matched_by,
        )
