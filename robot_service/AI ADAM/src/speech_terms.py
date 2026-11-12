"""Shared speech-term catalog + code-switch span splitter.

Minimal, explicit catalog of English product/technical tokens that appear
inside Vietnamese utterances. Canonical spelling is preserved for display;
speech-only aliases only affect synthesized audio, never UI text.

ponytail: catalog-only ceiling. Curated literal list + fixed IPA, not a full
NLP code-switch model, and the single-voice IPA path only covers these terms.
Add a term/locale registry (or word-level language model + router) when term
count outgrows this list; switch to a native multilingual voice/provider (one
voice per utterance) instead of per-term phonemes when language coverage grows.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Iterator, Optional, Tuple
from xml.sax.saxutils import escape as _xml_escape

# Canonical English product/technical tokens -> native IPA. Display text is
# always the canonical spelling; IPA is speech-only and never touches UI text.
# Matched longest-first so multi-word names (e.g. "Raspberry Pi") win over
# their parts.
ENGLISH_TERM_IPA = {
    "AIoT": "eɪ aɪ oʊ tiː",
    "AI": "eɪ aɪ",
    "Raspberry Pi": "ˈræzbəri paɪ",
    "Arduino": "ɑːrˈdwiːnoʊ",
    "ESP32": "iː ɛs piː ˈθɜːrti tuː",
    "Jetson": "ˈdʒɛtsən",
    "STM32": "ɛs tiː ɛm ˈθɜːrti tuː",
    "Redmi": "ˈrɛdmi",
    "BlackBerry": "ˈblækbɛri",
    "Linux": "ˈlɪnəks",
    "Python": "ˈpaɪθən",
    "GPIO": "dʒiː piː aɪ oʊ",
    "PLC": "piː ɛl siː",
    "PID": "piː aɪ diː",
    "SCADA": "ˈskɑːdə",
    "CAD": "siː eɪ diː",
    "CAM": "siː eɪ ɛm",
    "CAE": "siː eɪ iː",
    "CNC": "siː ɛn siː",
    "Modbus": "ˈmoʊdbʌs",
    "Ethernet": "ˈiːθərnɛt",
    "IoT": "aɪ oʊ tiː",
    "EDM": "iː diː ɛm",
}

# Canonical tokens (single source of truth for the splitter/pattern).
# Longest-first ordering matters so "AIoT" wins over "IoT"/"AI".
ENGLISH_TERMS: Tuple[str, ...] = tuple(
    sorted(ENGLISH_TERM_IPA, key=len, reverse=True)
)

# Speech-only letter aliases: acronyms spelled out in English.
# Display text stays canonical ("PLC"); only speech span changes ("P L C"),
# never the obsolete Vietnamese reading ("Pi En Si").
ENGLISH_LETTER_ALIASES = {
    "PLC": "P L C",
    "PID": "P I D",
    "GPIO": "G P I O",
    "EDM": "E D M",
    "CNC": "C N C",
    "CAD": "C A D",
    "CAM": "C A M",
    "CAE": "C A E",
}


def _compile_term_pattern() -> "re.Pattern":
    terms = sorted(ENGLISH_TERMS, key=len, reverse=True)
    # "AI" must be case-sensitive: Vietnamese pronoun "ai" is common and must
    # never be pronounced as English "eɪ aɪ". Other terms stay case-insensitive.
    parts = []
    for t in terms:
        if t == "AI":
            parts.append(r"(?-i:" + re.escape(t) + r")")
        else:
            parts.append(re.escape(t))
    alt = "|".join(parts)
    # Word boundaries, case-insensitive (except scoped AI); optional model
    # suffix stays in the English span ("Raspberry Pi 4", "STM32 F4").
    return re.compile(
        # \w Unicode chặn term nằm trong từ tiếng Việt, ví dụ "áPLC".
        r"(?<!\w)(?:" + alt + r")(?:\s+\d+[A-Za-z]*)?(?!\w)",
        re.IGNORECASE,
    )


_TERM_PATTERN = _compile_term_pattern()

# --- Canonical display normalization (shared by STT-repair + answer pipeline) --
#
# Case-insensitive canonicalization of technical tokens for DISPLAY. Only the
# canonical spelling is emitted; user text is otherwise preserved. URL/email
# spans are never rewritten. Lowercase "ai" is only lifted to "AI" in an
# explicit AI-context, so Vietnamese pronoun/verb "ai" (ai làm, ai là, hỏi ai)
# is untouched.
_CANON_TERMS_LONGEST_FIRST = tuple(
    sorted(
        ("AIoT", "Raspberry Pi", "Arduino", "ESP32", "Jetson", "STM32",
         "Python", "SCADA", "PLC", "IoT", "GPIO", "Linux", "Modbus",
         "Ethernet", "PID", "CNC", "CAD", "CAM", "CAE", "EDM",
         "BlackBerry", "Redmi"),
        key=len, reverse=True,
    )
)
_CANON_TERM_RE = re.compile(
    r"(?<!\w)(?:" + "|".join(re.escape(t) for t in _CANON_TERMS_LONGEST_FIRST) + r")(?!\w)",
    re.IGNORECASE | re.UNICODE,
)
_CANON_BY_UPPER = {t.upper(): t for t in _CANON_TERMS_LONGEST_FIRST}
_PROTECT_SPAN_RE = re.compile(
    r"(?:[\w.+-]+@[\w-]+\.[\w.-]+|https?://\S+|www\.\S+)",
    re.IGNORECASE | re.UNICODE,
)
# Explicit AI-context (Vietnamese) so a bare lowercase "ai" never gets lifted
# outside a clearly technical AI phrase. Bounded lexicon, evidence-driven.
# Avoid pronoun/verb contexts: "học ai" (who to study), "nghiên cứu về ai",
# "bạn dạy ai lập trình", "triển khai ai trong robot" (last lifts AI only;
# "khai" in "triển khai" must never become "khAI").
_AY_AI_SPELL_RE = re.compile(
    r"(?<![\wÀ-ỹ])(?:ây\s+ai|ây\s*ai)(?![\wÀ-ỹ])",
    re.IGNORECASE | re.UNICODE,
)
_AI_CONTEXT_RE = re.compile(
    r"(?<![\wÀ-ỹ])(?:"
    r"ứng\s*dụng\s+ai\s+(?:trong|cho|vào)"
    r"|triển\s*khai\s+ai\s+(?:trong|cho|vào)"
    r"|học\s+ai\s+và\s+iot"
    r"|nghiên\s*cứu\s+ai\s+cho"
    r"|mảng\s+ai"
    r"|lĩnh\s+vực\s+ai"
    r"|công\s+nghệ\s+ai"
    r"|định\s+hướng\s+chuyên\s*ngành\s+ai"
    r"|thiên\s+về\s+python\s+(?:với|và|hay|hoặc)\s+ai(?:\s+thì|\s*$|[,\.?!]|\s+sao)"
    r"|python\s+với\s+lại\s+(?:là\s+)?ai(?:\s+thì|\s*$|[,\.?!])"
    r"|python\s+(?:với|và|hoặc|hay)\s+ai\s+thì"
    r"|theo\s+hướng\s+ai\s+thì"
    r"|hướng\s+chuyên\s*ngành\s+ai(?:\s+thì|\s*$|[,\.?!])"
    r"|ai\s+là\s+trí\s+tuệ\s+nhân\s+tạo"
    r")(?![\wÀ-ỹ])",
    re.IGNORECASE | re.UNICODE,
)
_AI_JOIN_IOT_RE = re.compile(
    r"(?<![\wÀ-ỹ])ai\s+(và|với|\+)\s+iot(?![\wÀ-ỹ])",
    re.IGNORECASE | re.UNICODE,
)
# Match a bounded lowercase "ai" token only (never part of "khai", "dai", etc.).
_AI_BARE_RE = re.compile(r"(?<![\wÀ-ỹ])ai(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE)


def canonicalize_display_terms(text: str) -> str:
    """Canonicalize technical term casing for DISPLAY, preserving URL/email.

    Rules:
      - Canonical Python/PLC/SCADA/IoT/AIoT/... case-insensitively, Unicode
        word boundaries, longest-first (AIoT before IoT/AI).
      - Standalone uppercase "AI" is preserved as-is.
      - Lowercase "ai" is only lifted to "AI" in an explicit AI-context
        (e.g. "ứng dụng ai trong robot", "học ai và IoT"); pronouns/verbs
        ("ai làm robot", "ai là người", "hỏi ai") are left untouched.

    Never rewrites URL/email spans; never touches any other token.
    """
    if not text:
        return text
    parts = _PROTECT_SPAN_RE.split(text)
    protected = _PROTECT_SPAN_RE.findall(text)
    out = []
    for i, part in enumerate(parts):
        if part:
            part = _AY_AI_SPELL_RE.sub("AI", part)
            # Lift AI-context lowercase "ai" first, so the general pass below
            # sees uppercase "AI" and leaves it alone.
            def _lift_ai(m):
                # Replace only the bounded lowercase "ai" token, never
                # letters inside "triển khai" (khAI) or other Vietnamese words.
                return _AI_BARE_RE.sub("AI", m.group(0))
            part = _AI_CONTEXT_RE.sub(_lift_ai, part)
            part = _AI_JOIN_IOT_RE.sub(
                lambda m: "AI " + m.group(1) + " IoT", part
            )
            part = _CANON_TERM_RE.sub(
                lambda m: _CANON_BY_UPPER.get(m.group(0).upper(), m.group(0)),
                part,
            )
        out.append(part)
        if i < len(protected):
            out.append(protected[i])
    return "".join(out)


_ALIAS_PATTERN = re.compile(
    r"\b(?:" + "|".join(re.escape(k) for k in ENGLISH_LETTER_ALIASES) + r")\b",
    re.IGNORECASE,
)


def english_speech_text(span: str) -> str:
    """Speech-only text for an English span (letter aliases applied)."""
    return _ALIAS_PATTERN.sub(
        lambda m: ENGLISH_LETTER_ALIASES[m.group(0).upper()], span
    )


def split_speech_spans(text: str) -> Iterator[Tuple[str, str]]:
    """Yield (language, text) spans; concatenation equals input exactly.

    language is "en" for catalog terms (with optional model suffix) and "vi"
    otherwise. Word boundaries are case-insensitive; adjacent same-language
    spans are merged.
    """
    if not text:
        return
    spans = []
    pos = 0
    for m in _TERM_PATTERN.finditer(text):
        if m.start() > pos:
            gap = text[pos:m.start()]
            # Khoảng trắng giữa hai term tiếng Anh ("PLC GPIO") thuộc span en:
            # Edge không được nhận span vi chỉ có space (request rỗng -> NoAudioReceived).
            if spans and spans[-1][0] == "en" and not gap.strip():
                spans[-1] = ("en", spans[-1][1] + gap)
            else:
                spans.append(("vi", gap))
        spans.append(("en", m.group(0)))
        pos = m.end()
    if pos < len(text):
        spans.append(("vi", text[pos:]))

    merged = []
    for lang, chunk in spans:
        if not chunk:
            continue
        if merged and merged[-1][0] == lang:
            merged[-1] = (lang, merged[-1][1] + chunk)
        else:
            merged.append((lang, chunk))

    # Span vi chỉ có dấu câu/khoảng trắng ("(", ")", ") ") gắn vào run kề để Edge
    # không gửi request rỗng; thứ tự và nội dung ghép vẫn bằng input.
    out = list(merged)
    i = 0
    while i < len(out):
        lang, chunk = out[i]
        if lang == "vi" and not any(ch.isalnum() for ch in chunk):
            if i + 1 < len(out):
                out[i + 1] = (out[i + 1][0], chunk + out[i + 1][1])
            elif i > 0:
                out[i - 1] = (out[i - 1][0], out[i - 1][1] + chunk)
            else:
                i += 1
                continue
            del out[i]
            continue
        i += 1

    final = []
    for lang, chunk in out:
        if final and final[-1][0] == lang:
            final[-1] = (lang, final[-1][1] + chunk)
        else:
            final.append((lang, chunk))
    for lang, chunk in final:
        yield lang, chunk


# --- Single-voice native IPA rendering -------------------------------------
#
# ponytail: catalog/provider ceiling. The vi-VN-NamMinhNeural Azure voice reads
# IPA inline via <phoneme alphabet="ipa">, so ONE <voice>/<prosody> carries the
# whole utterance and the Adam timbre never changes. Only the curated 21 terms
# have IPA; a matched span without an entry fails closed (render -> None).
# The model suffix (" 4", " F4") is display-only: it stays ordinary escaped
# text OUTSIDE <phoneme>, so <phoneme ph> holds catalog IPA only and the
# rendered itertext still equals the input exactly. Edge Communicate takes no
# custom SSML, so callers must fail closed there. Upgrade to a native
# multilingual voice/provider (one voice, per-word languages) when term
# coverage grows past this catalog.
_TERMS_BY_LEN = tuple(sorted(ENGLISH_TERM_IPA, key=len, reverse=True))

# Recognized model suffix (speech-irrelevant, display-only): a number-led or
# letter-led alphanumeric model token (" 4", " F4", " S3", " WROOM-32").
_MODEL_SUFFIX_RE = re.compile(r"\s+(?:\d+[A-Za-z]*|[A-Za-z]+\d[A-Za-z0-9-]*)$")


def _escape_text(value: str) -> str:
    return _xml_escape(str(value))


def _escape_attr(value: str) -> str:
    return _xml_escape(str(value), {'"': "&quot;", "'": "&apos;"})


def _split_term_suffix(span: str) -> Optional[Tuple[str, str, str]]:
    """Split a span into (catalog term, original term text, model suffix).

    Returns None unless the span is exactly a catalog term followed only by a
    recognized model suffix. Original term text keeps the input casing so the
    display text is byte-for-byte unchanged.
    """
    for term in _TERMS_BY_LEN:
        if span[:len(term)].upper() != term.upper():
            continue
        original, rest = span[:len(term)], span[len(term):]
        if not rest:
            return term, original, ""
        if _MODEL_SUFFIX_RE.fullmatch(rest):
            return term, original, rest
        return None
    return None


def lookup_term_ipa(span: str) -> Optional[str]:
    """Catalog-base IPA for a term with an optional recognized model suffix.

    Returns the base catalog IPA only ("ˈræzbəri paɪ"), never the raw suffix
    ("ˈræzbəri paɪ 4"), and None for anything else (fail closed), so no
    arbitrary input ever reaches a <phoneme ph> attribute. Display text is
    unaffected.
    """
    split = _split_term_suffix(span)
    if split is None:
        return None
    return ENGLISH_TERM_IPA.get(split[0])


def english_ipa_text(span: str) -> Optional[str]:
    """Compatibility alias for lookup_term_ipa (base IPA or None)."""
    return lookup_term_ipa(span)


def render_ipa_text(text: str) -> Optional[str]:
    """XML-escaped text with catalog terms wrapped in native IPA <phoneme>.

    Only the catalog base term goes inside <phoneme ph>; any recognized model
    suffix stays ordinary escaped text outside it, so itertext of the result
    still equals the input exactly. Returns None (fail-closed) when a matched
    span is not a catalog term. User text is always escaped, so the only markup
    emitted is our own <phoneme> tag.
    """
    out = []
    pos = 0
    for match in _TERM_PATTERN.finditer(text):
        out.append(_escape_text(text[pos:match.start()]))
        split = _split_term_suffix(match.group(0))
        if split is None:
            return None
        term, original, suffix = split
        ipa = ENGLISH_TERM_IPA.get(term)
        if ipa is None:
            return None
        out.append(
            '<phoneme alphabet="ipa" ph="' + _escape_attr(ipa) + '">'
            + _escape_text(original) + "</phoneme>"
            + _escape_text(suffix)
        )
        pos = match.end()
    out.append(_escape_text(text[pos:]))
    return "".join(out)


# --- Contextual ASR phonetic normalization: "kho" -> "khoa" ------------------
#
# STT frequently drops the final vowel of "khoa" -> "kho" when speaking
# "khoa cơ khí", "văn phòng khoa", "trưởng khoa cơ khí", "giáo vụ khoa".
# To prevent corrupting industrial/warehouse terms ("kho vật tư", "kho hàng",
# "kho phôi", "nhà kho", "tồn kho", "xuất kho", "thủ kho") or NFD decomposed
# words ("khó", "khô", "khóa"), we:
#   1. Normalize input to Unicode NFC first.
#   2. Never rewrite when "kho" is preceded by warehouse prefixes
#      (nhà/xuất/nhập/tồn/thủ/kiểm/quản lý/bảo quản/chứa/vào/ra) or followed by
#      warehouse complements or inventory predicates ("còn phôi", "còn hàng", "hết phôi").
_INDUSTRIAL_KHO_COMPLEMENT = (
    r"(?:hàng(?:\s+hóa)?|vật\s+tư|vật\s+liệu|phôi|dụng\s+cụ|linh\s+kiện"
    r"|thiết\s+bị|máy\s+móc|phụ\s+tùng|bãi|lạnh|vận|chứa|xưởng|tự\s+động"
    r"|thông\s+minh|nguyên\s+liệu|hóa\s+chất|dầu|nhớt|thép|sắt|nhôm)"
)

_INDUSTRIAL_KHO_PREFIX_RE = re.compile(
    r"(?:nhà|xuất|nhập|tồn|thủ|kiểm|xưởng|bãi|chứa|vào|ra|quản\s+lý|bảo\s+quản)\s*$",
    re.IGNORECASE | re.UNICODE,
)

_INDUSTRIAL_INVENTORY_TAIL_RE = re.compile(
    r"^\s+(?:công\s+nghệ\s+cơ\s+khí|cơ\s+khí|cơ\s+khi|co\s+khi|cơ\s+điện\s+tử|cơ\s+điện\s+tự|cơ\s+điện\s+tư|co\s+dien\s+tu|chế\s+tạo\s+máy|chế\s+tạo\s+má|che\s+tao\s+may|điện\s+tử|điện\s+công\s+nghiệp|công\s+nghệ\s+thông\s+tin|công\s+nghệ\s+nhiệt|công\s+nghệ\s+ô\s+tô|ngoại\s+ngữ|khoa\s+học\s+cơ\s+bản)\s+(?:còn|hết|chứa|đựng|lưu)\s+(?:phôi|hàng|vật\s+tư|vật\s+liệu|linh\s+kiện|dụng\s+cụ|thiết\s+bị|thép|nhôm|sắt)(?![\wÀ-ỹ])",
    re.IGNORECASE | re.UNICODE,
)

# Rule 1: "kho" followed by an explicit faculty/major name
_KHO_BEFORE_FACULTY_RE = re.compile(
    r"(?<![\wÀ-ỹ])(kho)(?![\wÀ-ỹ\u0300-\u036f])"
    r"(?=\s+(?:công\s+nghệ\s+cơ\s+khí|cơ\s+khí|cơ\s+khi|co\s+khi"
    r"|cơ\s+điện\s+tử|cơ\s+điện\s+tự|cơ\s+điện\s+tư|co\s+dien\s+tu"
    r"|chế\s+tạo\s+máy|chế\s+tạo\s+má|che\s+tao\s+may"
    r"|điện\s+tử|điện\s+công\s+nghiệp|công\s+nghệ\s+thông\s+tin"
    r"|công\s+nghệ\s+nhiệt|công\s+nghệ\s+ô\s+tô|ngoại\s+ngữ|khoa\s+học\s+cơ\s+bản)(?![\wÀ-ỹ])"
    r"(?!\s+(?:còn|hết)\s+(?:phôi|hàng|vật\s+tư|vật\s+liệu|linh\s+kiện|dụng\s+cụ)))",
    re.IGNORECASE | re.UNICODE,
)

# Rule 2: Unambiguous academic organizational prefix + "kho" (unless followed by warehouse complement)
_KHO_AFTER_ACADEMIC_ORG_RE = re.compile(
    r"(?<![\wÀ-ỹ])(văn\s+phòng|ban\s+chủ\s+nhiệm|giáo\s+vụ|liên\s+chi\s+đoàn"
    r"|đoàn\s+thanh\s+niên|hội\s+sinh\s+viên|giảng\s+viên(?:\s+trong|\s+của)?"
    r"|thầy\s+cô(?:\s+trong|\s+của)?|sinh\s+viên(?:\s+trong|\s+của)?"
    r"|website(?:\s+của)?|trang\s+web(?:\s+của)?|thông\s+báo\s+của|lịch\s+tiếp\s+sinh\s+viên\s+của)"
    r"(\s+)(kho)(?![\wÀ-ỹ\u0300-\u036f])"
    r"(?!\s+" + _INDUSTRIAL_KHO_COMPLEMENT + r"(?![\wÀ-ỹ]))",
    re.IGNORECASE | re.UNICODE,
)

# Rule 3: "trưởng kho" / "phó trưởng kho" / "phó kho" ONLY when anchored by an academic cue
# (never rewrites "trưởng kho vật tư", "phó kho hàng", or bare industrial "trưởng kho xưởng")
_KHO_AFTER_DEAN_ROLE_RE = re.compile(
    r"(?<![\wÀ-ỹ])(phó\s+trưởng|trưởng|phó)(\s+)(kho)(?![\wÀ-ỹ\u0300-\u036f])"
    r"(?!\s+" + _INDUSTRIAL_KHO_COMPLEMENT + r"(?![\wÀ-ỹ]))"
    r"(?=\s+(?:công\s+nghệ\s+cơ\s+khí|cơ\s+khí|cơ\s+khi|co\s+khi|cơ\s+điện\s+tử|chế\s+tạo\s+máy"
    r"|là\s+ai|là\s+thầy|là\s+cô|tên\s+gì|tên\s+là\s+gì|hiện\s+nay|hiện\s+tại"
    r"|phụ\s+trách|làm\s+việc\s+ở\s+phòng|ngồi\s+ở\s+phòng|ở\s+phòng)(?![\wÀ-ỹ])"
    r"|\s*[?.!]|$)",
    re.IGNORECASE | re.UNICODE,
)

# Rule 4: "phòng trưởng kho" / "phòng phó kho" -> "phòng trưởng khoa" / "phòng phó khoa"
_PHONG_DEAN_KHO_RE = re.compile(
    r"(?<![\wÀ-ỹ])(phòng\s+(?:làm\s+việc\s+(?:của\s+)?)?(?:phó\s+trưởng|trưởng|phó)\s+)(kho)(?![\wÀ-ỹ\u0300-\u036f])"
    r"(?!\s+" + _INDUSTRIAL_KHO_COMPLEMENT + r"(?![\wÀ-ỹ]))",
    re.IGNORECASE | re.UNICODE,
)


def _match_case_khoa(kho_token: str) -> str:
    if kho_token.isupper():
        return "KHOA"
    if kho_token[:1].isupper():
        return "Khoa"
    return "khoa"


def canon_khoa(text: str) -> str:
    """Chuẩn hóa ngữ âm ASR 'kho' -> 'khoa' trong ngữ cảnh học vụ/khoa.

    Idempotent, chuẩn hóa NFC trước khi khớp để không làm hỏng từ có dấu ở dạng
    NFD ('khó', 'khô', 'khóa') và bảo toàn toàn bộ từ vựng kho xưởng công nghiệp
    ('kho vật tư', 'kho phôi', 'nhà kho', 'xuất kho', 'tồn kho', 'thủ kho').
    """
    if not text or len(text) < 3:
        return text
    nfc_text = unicodedata.normalize("NFC", text)
    parts = _PROTECT_SPAN_RE.split(nfc_text)
    protected = _PROTECT_SPAN_RE.findall(nfc_text)
    out = []
    for i, part in enumerate(parts):
        if part:
            def _sub_faculty_kho(m: "re.Match") -> str:
                prefix = part[:m.start()]
                suffix = part[m.end():]
                if _INDUSTRIAL_KHO_PREFIX_RE.search(prefix):
                    return m.group(0)
                if _INDUSTRIAL_INVENTORY_TAIL_RE.search(suffix):
                    return m.group(0)
                return _match_case_khoa(m.group(1))

            part = _KHO_BEFORE_FACULTY_RE.sub(_sub_faculty_kho, part)
            part = _KHO_AFTER_ACADEMIC_ORG_RE.sub(
                lambda m: m.group(1) + m.group(2) + _match_case_khoa(m.group(3)),
                part,
            )
            part = _KHO_AFTER_DEAN_ROLE_RE.sub(
                lambda m: m.group(1) + m.group(2) + _match_case_khoa(m.group(3)),
                part,
            )
            part = _PHONG_DEAN_KHO_RE.sub(
                lambda m: m.group(1) + _match_case_khoa(m.group(2)),
                part,
            )
        out.append(part)
        if i < len(protected):
            out.append(protected[i])
    return "".join(out)
