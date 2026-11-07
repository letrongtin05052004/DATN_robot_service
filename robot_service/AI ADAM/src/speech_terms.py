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
