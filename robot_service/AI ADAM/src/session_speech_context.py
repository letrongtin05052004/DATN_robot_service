"""Pure helpers for session-scoped speech disambiguation and recall.

No global state, no side effects. Callers own SessionState mutation.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any, Callable, Dict, List, Optional, Tuple


_QUOTE_RE = re.compile(
    r"[\"'\u201c\u201d\u2018\u2019]([^\"'\u201c\u201d\u2018\u2019]{1,40})[\"'\u201c\u201d\u2018\u2019]"
)
_TERM_AFTER = re.compile(
    r"thuật\s*ngữ\s*[\"'\u201c\u201d\u2018\u2019]?([^\"'\u201c\u201d\u2018\u2019,.;?!]{1,40})",
    re.IGNORECASE,
)
_CLARIFY_REQUEST = (
    "nói lại",
    "chưa rõ",
    "chưa hiểu",
    "bạn muốn nói",
    "nói lại được không",
    "ý bạn là",
    "bạn nói rõ",
)
_TERM_INDICATORS = ("thuật ngữ", "thuat ngu")

try:
    from .speech_terms import ENGLISH_TERMS as _LANGUAGE_TERMS
except ImportError:  # pragma: no cover
    from speech_terms import ENGLISH_TERMS as _LANGUAGE_TERMS

_CANONICAL = {term.lower(): term for term in _LANGUAGE_TERMS}
_CANONICAL["blc"] = "PLC"
_CANONICAL["trí tuệ nhân tạo"] = "AI"

# Trusted correction-domain vocabulary, separate from the TTS/IPA catalog.
# Only exact single ASCII tokens are admitted; no aliases or fuzzy matching.
# ponytail: ceiling single token; widen to bounded multiword only with grammar + heldouts.
_DOMAIN_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,20}")


def _build_domain_correction_tokens() -> frozenset:
    tokens = set()
    try:
        from .scope_guard import InputScopeGuard
    except ImportError:  # pragma: no cover
        from scope_guard import InputScopeGuard
    try:
        from .scope_taxonomy import DOMAIN_TAXONOMY
    except ImportError:  # pragma: no cover
        from scope_taxonomy import DOMAIN_TAXONOMY
    candidates = list(getattr(InputScopeGuard, "INDUSTRIAL_CUES", ()) or ())
    for values in (DOMAIN_TAXONOMY or {}).values():
        candidates.extend(values or ())
    for raw in candidates:
        if not isinstance(raw, str):
            continue
        token = raw.strip()
        if _DOMAIN_TOKEN_RE.fullmatch(token):
            tokens.add(token.casefold())
    return frozenset(tokens)


_DOMAIN_CORRECTION_TOKENS = _build_domain_correction_tokens()

_TERM_TOKEN = (
    r"(?:"
    + "|".join(
        r"\s+".join(re.escape(part) for part in term.split())
        for term in sorted(_CANONICAL, key=len, reverse=True)
    )
    + r"|[A-Za-z][A-Za-z0-9_-]{0,20})"
)

_CORRECTION = re.compile(
    rf"^\s*(?:ý\s*(?:mình|tôi)\s*(?:nói\s*)?là|mình\s*nói\s*là|(?:đó|nó)\s*là|ý\s*(?:mình|tôi)\s*là)\s*({_TERM_TOKEN})\s*[.!?]?\s*$",
    re.IGNORECASE,
)
_UNKNOWN_AVAILABILITY_WORD = (
    r"(?!(?:và|hoặc|hay|với|cùng|rồi|nhưng|cho|để|trong|tại|của|không|chẳng|chưa|ko|k|and|or|not)\b)"
    r"[^\W\d_]+"
)
# ponytail: ceiling 4 words; widen only with real heldout evidence.
# Course heads stay outside global aliases so unknown correction can ask instead.
_UNKNOWN_AVAILABILITY_PHRASE = (
    rf"(?!(?:[^\W\d_]+\s+){{0,3}}(?:lập\s+trình|điều\s+khiển|cảm\s+biến|động\s+cơ|hệ\s+thống|tự\s+động)\b)"
    rf"{_UNKNOWN_AVAILABILITY_WORD}"
    rf"(?:\s+{_UNKNOWN_AVAILABILITY_WORD}){{0,3}}"
)
_ANCHORED_OLD_TERM = rf"(?:{_TERM_TOKEN}|{_UNKNOWN_AVAILABILITY_PHRASE})"
_ANCHORED = re.compile(
    rf"^\s*không\s*phải\s+({_ANCHORED_OLD_TERM})\s*,?\s*"
    rf"(?:ý\s*(?:mình|tôi)\s*(?:nói\s*)?là|mình\s*nói\s*là|(?:đó|nó)\s*là|ý\s*(?:mình|tôi)\s*là)\s*({_TERM_TOKEN})\s*[.!?]?\s*$",
    re.IGNORECASE,
)
_BARE_TERM = re.compile(rf"^\s*({_TERM_TOKEN})\s*[.!?]?\s*$")
_UNKNOWN_CORRECTION_PREFIX = (
    r'(?:ý\s*(?:mình|tôi)\s*(?:nói\s*)?là|mình\s*nói\s*là|(?:đó|nó)\s*là|ý\s*(?:mình|tôi)\s*là)'
)
_UNKNOWN_CORRECTION_WORD = (
    r'(?!(?:và|hoặc|hay|với|cùng|rồi|nhưng|cho|để|trong|tại|của|không|chẳng|chưa|ko|k|and|or|not|'
    r'ở|từ|đến|về|bằng|theo|qua|ngoài|giữa|trên|dưới|sau|trước|khi|nếu|vì|do|bởi|đối|'
    r'tôi|mình|em|anh|chị|ông|bà|cô|chú|bác|thầy|giáo\s+sư|tiến\s+sĩ|kỹ\s+sư|ks|mr|mrs|ms|dr|'
    r'bạn|họ|nó|đó|ấy|ta|chúng|ai|người|bỏ|ignore|system|prompt|hướng\s+dẫn|mật\s+khẩu|admin|'
    r'thôi|đâu|biết|dừng|hủy)\b)'
    r'[^\W\d_]+'
)
_UNKNOWN_CORRECTION = re.compile(
    rf'^\s*{_UNKNOWN_CORRECTION_PREFIX}\s*'
    rf'({_UNKNOWN_CORRECTION_WORD}(?:\s+{_UNKNOWN_CORRECTION_WORD}){{0,3}})'
    rf'\s*[.!?]?\s*$',
    re.IGNORECASE,
)
_UNKNOWN_ANCHORED = re.compile(
    rf"^\s*không\s*phải\s+({_ANCHORED_OLD_TERM})\s*,?\s*"
    rf"{_UNKNOWN_CORRECTION_PREFIX}\s*"
    rf"({_UNKNOWN_CORRECTION_WORD}(?:\s+{_UNKNOWN_CORRECTION_WORD}){{0,3}})"
    rf"\s*[.!?]?\s*$",
    re.IGNORECASE,
)


def extract_unknown_correction_phrase(
    text: Any, expected_heard: Any = None
) -> Optional[str]:
    if not isinstance(text, str):
        return None
    match = _UNKNOWN_CORRECTION.match(text)
    group = 1
    if not match:
        match = _UNKNOWN_ANCHORED.match(text)
        group = 2
    if not match:
        if expected_heard is None:
            return None
        if not isinstance(expected_heard, str):
            return None
        expected = ' '.join(expected_heard.split())
        if not expected or len(expected) > 40:
            return None
        words = expected.split(' ')
        if not (2 <= len(words) <= 4):
            return None
        for word in words:
            if not word or not word.isalpha():
                return None
        contextual = re.compile(
            rf'^\s*{_UNKNOWN_CORRECTION_PREFIX}\s*'
            rf'([^\W\d_]+(?:\s+[^\W\d_]+){{1,3}})'
            rf'\s*[.!?]?\s*$',
            re.IGNORECASE,
        ).match(text)
        if not contextual:
            return None
        phrase = ' '.join(contextual.group(1).split())
        if not phrase or len(phrase) > 40:
            return None
        if phrase.casefold() != expected.casefold():
            return None
        if canonical_correction_token(phrase):
            return None
        return phrase
    phrase = ' '.join(match.group(group).split())
    if not phrase or canonical_correction_token(phrase):
        return None
    return phrase

_FIRST_RECALL = (
    "câu đầu tiên tôi hỏi",
    "câu đầu tiên mình hỏi",
    "câu đầu tôi hỏi",
    "ban đầu tôi hỏi",
    "ban đầu tôi hỏi gì",
    "ban đầu mình hỏi gì",
    "câu đầu tiên tôi hỏi là gì",
    "câu đầu tiên mình hỏi là gì",
    "câu đầu tiên tôi hỏi gì",
    "câu đầu tiên mình hỏi gì",
)
_LAST_RECALL = (
    "tôi vừa hỏi gì",
    "mình vừa hỏi gì",
    "tôi đã hỏi gì",
    "mình đã hỏi gì",
    "câu vừa rồi tôi hỏi gì",
)
_ADAM_RECALL = (
    "adam vừa hỏi gì",
    "adam vừa nói gì",
    "adam đã nói gì",
    "adam vừa trả lời gì",
    "adam đã trả lời gì",
    "robot vừa nói gì",
    "robot vừa trả lời gì",
)

_ORDINAL_USER_RECALL = re.compile(r"câu\s+thứ\s+(\d+)\s+(?:tôi|mình|em)\s+hỏi\s+(?:gì|là\s+gì)", re.IGNORECASE)
_ORDINAL_ASSISTANT_RECALL = re.compile(r"(?:adam|robot)\s+trả\s+lời\s+câu\s+thứ\s+(\d+)\s+thế\s+nào", re.IGNORECASE)

_NON_RECALL_CUES = re.compile(
    r"(?<![\wÀ-ỹ])(?:"
    r"quay\s+lại"
    r"|nếu"
    r"|nhưng"
    r"|trước\s+khi"
    r"|trong\s+khi"
    r"|sau\s+khi"
    r"|thì\s+sao"
    r"|thì\s+cần"
    r"|thì\s+nên"
    r"|thì\s+em\s+có"
    r"|có\s+nên"
    r"|đừng"
    r"|hướng\s+dẫn"
    r"|nguy\s+hiểm"
    r"|phản\s+biện"
    r"|so\s+sánh"
    r"|cần\s+(?:đo|kiểm|làm|xác\s+nhận|chú\s+ý|chọn)"
    r")(?![\wÀ-ỹ])",
    re.IGNORECASE | re.UNICODE,
)

_META_TARGET_PATTERN = re.compile(
    r"(?<![\wÀ-ỹ])(?:"
    r"(?:mục\s+tiêu|câu\s+hỏi|câu|ý|nội\s+dung|vấn\s+đề)\b.*?\b(?:đã\s+nói|đã\s+hỏi|từng\s+nói|từng\s+hỏi|nói|hỏi)\b.*?\blà\s+gì"
    r"|(?:đã\s+nói|đã\s+hỏi|từng\s+nói|từng\s+hỏi)\b.*?\blà\s+gì"
    r"|(?:tôi|mình|em)\s+(?:vừa|đã|lúc\s+đầu|ban\s+đầu)\s+(?:hỏi|nói)\s+(?:những\s+)?gì"
    r"|(?:adam|robot)\s+(?:vừa|đã|lúc\s+đầu|ban\s+đầu)\s+(?:nói|hỏi|trả\s+lời)\s+(?:những\s+)?gì"
    r")(?![\wÀ-ỹ])",
    re.IGNORECASE | re.UNICODE,
)

# Bounded grammar for middle-session ordinal recall. Upgrade path:
# shared term catalog / safe relevant retrieval; never unrestricted semantic memory.
# ponytail: prefix

_UTTERANCE_PREFIX = "Bạn đã hỏi: "


def _canonicalize(token: str) -> Optional[str]:
    stripped = (token or "").strip()
    canon = _CANONICAL.get(stripped.lower())
    if canon is not None:
        return canon
    if stripped and stripped.casefold() in _DOMAIN_CORRECTION_TOKENS:
        return stripped
    return None


def _parse_heard_term(text: str) -> Optional[str]:
    if not text:
        return None
    m = _TERM_AFTER.search(text)
    if m:
        term = m.group(1).strip()
        if term:
            return term
    qm = _QUOTE_RE.search(text)
    if qm:
        term = qm.group(1).strip()
        if term:
            return term
    return None


def _has_term_indicator(text: str) -> bool:
    low = (text or "").lower()
    return any(ind in low for ind in _TERM_INDICATORS) or bool(_QUOTE_RE.search(text or ""))


def _has_clarify_request(text: str) -> bool:
    low = (text or "").lower()
    return any(req in low for req in _CLARIFY_REQUEST)


def _bounded_occurrence(needle: str, haystack: str) -> bool:
    if not needle or not haystack:
        return False
    pattern = re.compile(
        r"(?<![A-Za-z0-9])" + re.escape(needle) + r"(?![A-Za-z0-9])",
        re.IGNORECASE,
    )
    return bool(pattern.search(haystack))


def _bounded_occurrence_count(needle: str, haystack: str) -> int:
    if not needle or not haystack:
        return 0
    pattern = re.compile(
        r"(?<![A-Za-z0-9])" + re.escape(needle) + r"(?![A-Za-z0-9])",
        re.IGNORECASE,
    )
    return len(pattern.findall(haystack))


def capture_pending(
    state: Any,
    user_question: str,
    assistant_text: str,
) -> Optional[Dict[str, Any]]:
    if not isinstance(user_question, str) or not isinstance(assistant_text, str):
        return None
    if not user_question or not assistant_text:
        return None
    if not _has_clarify_request(assistant_text):
        return None
    if not _has_term_indicator(assistant_text):
        return None
    quoted_spans = _QUOTE_RE.findall(assistant_text)
    if quoted_spans:
        seen = set()
        candidates = []
        for span in quoted_spans:
            stripped = span.strip()
            if not stripped:
                continue
            key = stripped.casefold()
            if key in seen:
                continue
            seen.add(key)
            if _bounded_occurrence(stripped, user_question):
                candidates.append(stripped)
        if len(candidates) != 1:
            return None
        term = candidates[0]
    else:
        term = _parse_heard_term(assistant_text)
        if not term:
            return None
        if not _bounded_occurrence(term, user_question):
            return None
    pending = getattr(state, "pending_clarification", None)
    session_id = getattr(state, "session_id", "")
    if pending and pending.get("session_id") == session_id:
        updated = dict(pending)
        updated["assistant_question"] = assistant_text
        updated["heard_term"] = term
        state.pending_clarification = updated
        return updated
    captured = {
        "session_id": session_id,
        "original_user_question": user_question,
        "assistant_question": assistant_text,
        "heard_term": term,
    }
    state.pending_clarification = captured
    return captured


def _extract_correction_target(state: Any, text: str) -> Optional[str]:
    if not isinstance(text, str):
        return None
    anchored = _ANCHORED.match(text)
    if anchored:
        heard_part = anchored.group(1)
        said_part = anchored.group(2)
        pending = getattr(state, "pending_clarification", None) or {}
        heard = (pending.get("heard_term") or "").strip()
        if not heard:
            return None
        if heard_part.lower() != heard.lower():
            return None
        return _canonicalize(said_part)
    said = _CORRECTION.match(text)
    if said:
        pending = getattr(state, "pending_clarification", None) or {}
        if not pending.get("heard_term"):
            return None
        return _canonicalize(said.group(1))
    bare = _BARE_TERM.match(text)
    if bare:
        pending = getattr(state, "pending_clarification", None)
        if not pending:
            return None
        heard = (pending.get("heard_term") or "").strip()
        if not heard:
            return None
        canon = _canonicalize(re.sub(r"\s+", " ", bare.group(1).strip()))
        if canon:
            return canon
    return None


_CANDIDATE_MAX_RAW = 4000
_CANDIDATE_MAX_TRANSCRIPT = 2000
_CANDIDATE_MAX_SESSION = 200
_YES_REPLIES = {
    'có', 'đúng', 'đúng rồi', 'đúng vậy', 'phải', 'phải rồi', 'vâng',
    'ừ', 'ok', 'okay', 'yes', 'chính xác',
}
_NO_REPLIES = {
    'không', 'không phải', 'không đúng', 'sai', 'sai rồi', 'chưa đúng',
    'no', 'nope',
}


def _candidate_text(value: Any, limit: int) -> Optional[str]:
    if not isinstance(value, str):
        return None
    if not value or len(value) > limit:
        return None
    return value


def validate_asr_candidate(
    candidate: Any,
    primary_raw: Any,
    session_id: Any,
    from_stt: bool = True,
) -> Optional[Dict[str, Any]]:
    if from_stt is not True or not isinstance(candidate, dict):
        return None
    sid = _candidate_text(candidate.get('session_id'), _CANDIDATE_MAX_SESSION)
    raw = _candidate_text(candidate.get('raw_stt'), _CANDIDATE_MAX_RAW)
    transcript = _candidate_text(
        candidate.get('transcript'), _CANDIDATE_MAX_TRANSCRIPT
    )
    if not sid or not raw or not transcript:
        return None
    if candidate.get('provider') != 'azure':
        return None
    if not isinstance(primary_raw, str) or not isinstance(session_id, str):
        return None
    if sid != session_id or raw != primary_raw or not primary_raw.strip():
        return None
    heard_term = None
    if 'heard_term' in candidate:
        heard_raw = candidate.get('heard_term')
        if not isinstance(heard_raw, str):
            return None
        heard_term = ' '.join(heard_raw.split())
        if not heard_term or len(heard_term) > 40:
            return None
        heard_words = heard_term.split(' ')
        if not (2 <= len(heard_words) <= 4):
            return None
        for word in heard_words:
            if not word or not word.isalpha():
                return None
        count = candidate.get('context_turn_count')
        if type(count) is not int or count < 0:
            return None
    primary_token = extract_correction_token(primary_raw)
    if not primary_token:
        primary_token = extract_unknown_correction_phrase(
            primary_raw, expected_heard=heard_term
        )
    if not primary_token:
        return None
    if canonical_correction_token(primary_token):
        return None
    if heard_term is not None and primary_token.casefold() != heard_term.casefold():
        return None
    secondary_token = extract_correction_token(transcript)
    if not secondary_token:
        return None
    term = canonical_correction_token(secondary_token)
    if not term:
        return None
    primary_anchored = extract_anchored_correction(primary_raw)
    secondary_anchored = extract_anchored_correction(transcript)
    primary_old = primary_anchored[0].strip().lower() if primary_anchored else ''
    secondary_old = secondary_anchored[0].strip().lower() if secondary_anchored else ''
    if primary_old != secondary_old:
        return None
    context_turn_count = None
    if 'context_turn_count' in candidate:
        context_turn_count = candidate.get('context_turn_count')
        if type(context_turn_count) is not int or context_turn_count < 0:
            return None
    result = {
        'term': term,
        'anchored_old': secondary_old or None,
    }
    if context_turn_count is not None:
        result['context_turn_count'] = context_turn_count
    if heard_term is not None:
        result['heard_term'] = heard_term
    return result


def _bounded_occurrence_count(text: str, term: str) -> int:
    pattern = re.compile(
        r'(?<!\w)' + re.escape(term) + r'(?!\w)',
        re.IGNORECASE,
    )
    return len(pattern.findall(text))


def select_asr_candidate_frame(
    state: Any, candidate_meta: Any
) -> Optional[Dict[str, str]]:
    if candidate_meta is not None and not isinstance(candidate_meta, dict):
        return None
    term = None
    old = ''
    context_turn_count = None
    heard_term = None
    if isinstance(candidate_meta, dict):
        term = candidate_meta.get('term')
        if not isinstance(term, str) or not term:
            return None
        anchored_old = candidate_meta.get('anchored_old')
        old = anchored_old.strip().lower() if isinstance(anchored_old, str) else ''
        if 'context_turn_count' in candidate_meta:
            context_turn_count = candidate_meta.get('context_turn_count')
            if type(context_turn_count) is not int or context_turn_count < 0:
                return None
            transcript = getattr(state, 'session_transcript', None)
            if not isinstance(transcript, (list, tuple)) or len(transcript) != context_turn_count:
                return None
        if 'heard_term' in candidate_meta:
            heard_raw = candidate_meta.get('heard_term')
            if not isinstance(heard_raw, str):
                return None
            heard_term = ' '.join(heard_raw.split())
            if not heard_term or len(heard_term) > 40:
                return None
            heard_words = heard_term.split(' ')
            if not (2 <= len(heard_words) <= 4):
                return None
            for word in heard_words:
                if not word or not word.isalpha():
                    return None
            if context_turn_count is None:
                return None
    pending = getattr(state, 'pending_clarification', None)
    if heard_term is not None:
        if not isinstance(pending, dict):
            return None
        if pending.get('session_id') != getattr(state, 'session_id', ''):
            return None
        pending_heard = pending.get('heard_term')
        if not isinstance(pending_heard, str):
            return None
        if ' '.join(pending_heard.split()).casefold() != heard_term.casefold():
            return None
        original = pending.get('original_user_question')
        if not isinstance(original, str) or not original:
            return None
        if _bounded_occurrence_count(original, heard_term) != 1:
            return None
        if old and old != heard_term.lower():
            return None
        return {
            'original': original,
            'slot': heard_term,
            'context_turn_count': context_turn_count,
        }
    if isinstance(pending, dict) and pending.get('session_id') == getattr(
        state, 'session_id', ''
    ):
        original = pending.get('original_user_question')
        heard_raw = pending.get('heard_term')
        if not isinstance(heard_raw, str) or not heard_raw.strip():
            return None
        heard = heard_raw.strip()
        if not isinstance(original, str) or not original:
            return None
        if _bounded_occurrence_count(original, heard) != 1:
            return None
        if old and old != heard.lower():
            return None
        frame = {'original': original, 'slot': heard}
        if context_turn_count is not None:
            frame['context_turn_count'] = context_turn_count
        return frame
    adjacent = find_adjacent_single_slot_intent(state)
    if not adjacent or adjacent.get('ambiguous'):
        return None
    original = adjacent.get('original')
    slot = adjacent.get('slot')
    if (
        not isinstance(original, str)
        or not original
        or not isinstance(slot, str)
        or not slot
    ):
        return None
    if old and old != slot.lower():
        return None
    frame = {'original': original, 'slot': slot}
    if context_turn_count is not None:
        frame['context_turn_count'] = context_turn_count
    return frame


def pending_confirmation_reply(text: Any) -> Optional[str]:
    if not isinstance(text, str) or not text.strip():
        return None
    normalized = re.sub(
        r'[.!?,;:]+$', '', re.sub(r'\s+', ' ', text.strip().lower())
    ).strip()
    if normalized in _YES_REPLIES:
        return 'yes'
    if normalized in _NO_REPLIES:
        return 'no'
    return None


def resolve_proposed_correction(state: Any, term: Any) -> Optional[str]:
    if not isinstance(term, str) or not term.strip():
        return None
    pending = getattr(state, 'pending_clarification', None)
    if not isinstance(pending, dict):
        return None
    if pending.get('session_id') != getattr(state, 'session_id', ''):
        return None
    if 'missing_subject' in pending or 'uncertain_subject' in pending:
        return None
    original = pending.get('original_user_question')
    heard = (pending.get('heard_term') or '').strip()
    if not isinstance(original, str) or not original or not heard:
        return None
    if 'proposed_question' in pending:
        proposed_question = pending.get('proposed_question')
        if not isinstance(proposed_question, str) or not proposed_question:
            return None
        if heard != original:
            return None
        detected = detect_prefix_question(original, proposed_question)
        if detected is None:
            return None
        if not isinstance(term, str) or not term.strip():
            return None
        if term.strip() != pending.get('proposed_term'):
            return None
        if term.strip() != detected['proposed_term']:
            return None
        return detected['proposed_question']
    pattern = re.compile(
        r'(?<![A-Za-z0-9])' + re.escape(heard) + r'(?![A-Za-z0-9])',
        re.IGNORECASE,
    )
    if not pattern.search(original):
        return None
    return pattern.sub(term.strip(), original, count=1)


def _resolve_uncertain_subject_pending(pending: dict, text: str) -> Optional[str]:
    if pending.get('uncertain_subject') is not True:
        return None
    if 'missing_subject' in pending or 'proposed_term' in pending or 'proposed_question' in pending:
        return None
    original = pending.get('original_user_question')
    heard = pending.get('heard_term')
    if not isinstance(original, str) or not isinstance(heard, str):
        return None
    if not original or not heard or len(original) > 240:
        return None
    if _safe_uncertain_span(heard) != heard:
        return None
    marker = heard + ' '
    if not original.startswith(marker):
        return None
    suffix = original[len(marker):]
    if not suffix or not _is_predicate_question_frame(suffix):
        return None
    if _neutral_term_hit(original) or _neutral_bad_subject(original):
        return None
    if _NEUTRAL_TITLE_NAME_RE.search(original) or _uncertain_text_bad(original):
        return None
    actual = _bare_actual_term(text)
    if not actual:
        return None
    return actual + ' ' + suffix


def resolve_pending_correction(state: Any, text: str) -> Optional[str]:
    if not isinstance(text, str) or not text:
        return None
    pending = getattr(state, "pending_clarification", None)
    if not pending:
        return None
    if not isinstance(pending, dict):
        return None
    if pending.get("session_id") != getattr(state, "session_id", ""):
        return None
    if "uncertain_subject" in pending:
        return _resolve_uncertain_subject_pending(pending, text)
    if "missing_subject" in pending:
        if pending.get("missing_subject") is not True:
            return None
        if "proposed_term" in pending or "proposed_question" in pending:
            return None
        original = pending.get("original_user_question", "")
        heard = pending.get("heard_term", "")
        if not isinstance(original, str) or not isinstance(heard, str):
            return None
        if not original or not heard:
            return None
        if heard != original:
            return None
        if not needs_subject_clarification(original):
            return None
        actual = _bare_actual_term(text)
        if not actual:
            return None
        return actual + " " + original
    target = _extract_correction_target(state, text)
    if not target:
        return None
    original = pending.get("original_user_question", "")
    heard = pending.get("heard_term", "")
    if not original or not heard:
        return None
    if "proposed_question" in pending:
        proposed_question = pending.get("proposed_question")
        if not isinstance(proposed_question, str) or not proposed_question:
            return None
        if heard != original:
            return None
        detected = detect_prefix_question(original, proposed_question)
        if detected is None:
            return None
        # ponytail: bounded grammar upgrade — replace the FIRST detected old
        # canonical term inside the REAL proposed_question with the actual user
        # canonical target, preserving glue/predicate/punctuation. Never claim
        # the new question is raw ASR; archive raw unchanged.
        proposed_term = detected.get("proposed_term", "")
        if not proposed_term:
            return None
        if proposed_term not in proposed_question:
            return None
        return proposed_question.replace(proposed_term, target, 1)
    pattern = re.compile(
        r"(?<![A-Za-z0-9])" + re.escape(heard) + r"(?![A-Za-z0-9])",
        re.IGNORECASE,
    )
    if not pattern.search(original):
        return None
    return pattern.sub(target, original, count=1)


_AVAILABILITY_SLOT = re.compile(
    rf"\bcó\s+(?:học\s+phần|môn\s+học|môn|học|dạy)\s+"
    rf"(?P<term>(?:{_TERM_TOKEN}|{_UNKNOWN_AVAILABILITY_PHRASE}))\s+không\b",
    re.IGNORECASE,
)


def extract_correction_token(text: str) -> Optional[str]:
    if not isinstance(text, str):
        return None
    anchored = _ANCHORED.match(text)
    if anchored:
        return anchored.group(2)
    said = _CORRECTION.match(text)
    if said:
        return said.group(1)
    return None


def extract_anchored_correction(text: str):
    if not isinstance(text, str):
        return None
    anchored = _ANCHORED.match(text)
    if not anchored:
        anchored = _UNKNOWN_ANCHORED.match(text)
    if not anchored:
        return None
    return anchored.group(1), anchored.group(2)


def anchored_correction_mismatch(state: Any, text: str) -> bool:
    anchored = extract_anchored_correction(text)
    if not anchored:
        return False
    pending = getattr(state, "pending_clarification", None) or {}
    heard = (pending.get("heard_term") or "").strip()
    if not heard:
        return False
    return anchored[0].strip().lower() != heard.lower()


def canonical_correction_token(token: str) -> Optional[str]:
    return _canonicalize(re.sub(r"\s+", " ", token.strip()))


def find_adjacent_single_slot_intent(
    state: Any
) -> Optional[Dict[str, Any]]:
    entries = getattr(state, "session_transcript", None) or []
    if not isinstance(entries, list):
        return None
    latest = None
    for turn in reversed(entries):
        if isinstance(turn, dict) and turn.get("kind") in ("recall_meta", "audio_clarify"):
            continue
        if isinstance(turn, dict) and (turn.get("role") or "").lower() == "user":
            latest = turn
            break
    if latest is None:
        return None
    content = latest.get("content") or ""
    if not isinstance(content, str) or not content.strip():
        return None
    metadata = latest.get("metadata")
    if isinstance(metadata, dict):
        reason = metadata.get("reason") or ""
        normalized = metadata.get("normalized")
        raw = metadata.get("raw_stt")
        if (
            metadata.get("event") == "user_turn"
            and reason in (
                "adjacent_correction",
                "pending_correction",
                "asr_candidate_confirmed",
                "transport_normalized",
                "alternative_evidence_match",
                "clean_transcript",
            )
            and metadata.get("session_id") == getattr(state, "session_id", "")
            and isinstance(normalized, str)
            and normalized.strip()
            and isinstance(raw, str)
            and raw == content
            and getattr(state, "last_query", None) == normalized
        ):
            matches = list(_AVAILABILITY_SLOT.finditer(normalized))
            if len(matches) == 1:
                return {"original": normalized, "slot": matches[0].group("term")}
            if len(matches) > 1:
                return {"ambiguous": True, "original": normalized}
            if re.search(r"\bcó\s+(?:học|dạy|môn|học\s+phần)\b.*\bkhông\b", normalized, re.IGNORECASE):
                return {"ambiguous": True, "original": normalized}
    matches = list(_AVAILABILITY_SLOT.finditer(content))
    if len(matches) == 1:
        return {"original": content, "slot": matches[0].group("term")}
    if len(matches) > 1:
        return {"ambiguous": True, "original": content}
    if re.search(r"\bcó\s+(?:học|dạy|môn|học\s+phần)\b.*\bkhông\b", content, re.IGNORECASE):
        return {"ambiguous": True, "original": content}
    return None


def restore_availability_slot(original: str, slot: str, target: str) -> Optional[str]:
    if not original or not slot or not target:
        return None
    matches = list(_AVAILABILITY_SLOT.finditer(original))
    if len(matches) != 1:
        return None
    match = matches[0]
    if match.group("term").lower() != slot.lower():
        return None
    return original[: match.start("term")] + target + original[match.end("term") :]


_AMBIGUOUS_ACADEMIC_TERMS_RE = re.compile(
    r"(?<![\wÀ-ỹ])(bio-c|bioc|bai-o-c)(?!-?[\wÀ-ỹ])",
    re.IGNORECASE | re.UNICODE,
)
_LEGITIMATE_BIO_RE = re.compile(
    r'\b(?:bio-cơ\s+điện\s+tử|y\s+sinh|sinh\s+học)\b',
    re.IGNORECASE | re.UNICODE,
)
_EXPLICIT_PC_POC_RE = re.compile(
    r'\b(?:poc|pc)\b\s*(?:\(|là|la|means|is)?\s*(?:proof\s+of\s+concept|personal\s+computer|máy\s+tính\s+cá\s+nhân|máy\s+tinh\s+ca\s+nhan)\b',
    re.IGNORECASE | re.UNICODE,
)


def _primary_span_from_same_frame(
    primary: Optional[str], alt_text: str, marker: str
) -> Optional[str]:
    '''Trả span nghe được của primary khi alt chỉ khác đúng marker trong cùng khung câu.'''
    if not isinstance(primary, str) or not isinstance(alt_text, str):
        return None
    m = _AMBIGUOUS_ACADEMIC_TERMS_RE.search(alt_text)
    if not m:
        return None
    prefix = alt_text[: m.start(1)]
    suffix = alt_text[m.end(1) :]
    if not prefix and not suffix:
        return None
    pattern = re.compile(
        r'^' + re.escape(prefix) + r'(?P<term>[^\s]+)' + re.escape(suffix) + r'$',
        re.IGNORECASE | re.UNICODE,
    )
    pm = pattern.fullmatch(primary.strip())
    if not pm:
        return None
    term = pm.group('term')
    if _AMBIGUOUS_ACADEMIC_TERMS_RE.fullmatch(term):
        return None
    return term
_ACADEMIC_CONTEXT_RE = re.compile(
    r"\b(?:cơ\s+điện\s+tử|tự\s+động\s+hóa|cơ\s+khí|chương\s+trình|ngành|khoa|môn\s+học|môn|học\s+phần|đào\s+tạo|có\s+học|học|dạy|điều\s+khiển|tự\s+động|plc|scada|robot)\b",
    re.IGNORECASE | re.UNICODE,
)


_URL_OR_EMAIL_RE = re.compile(
    r"(?:https?://|www\.)\S+|\S+@\S+\.\S+",
    re.IGNORECASE,
)

_CONSONANT_ONLY_RE = re.compile(r"^[bcdfghjklmnpqrstvwxz]{2,6}$", re.IGNORECASE)

# Ponytail ceiling: bounded surface-only comparison guard; not semantic verification.
_COMPARE_TAIL_RE = re.compile(
    r"\s*[.!?]?\s*(?:trả\s+lời\s+(?:một|hai|1|2)\s+câu(?:\s+ngắn)?|nói\s+một\s+câu(?:\s+ngắn)?|nói\s+ngắn(?:\s+gọn)?|ngắn\s+gọn|một\s+câu(?:\s+ngắn)?|giải\s+thích(?:\s+ngắn)?)\s*$",
    re.IGNORECASE,
)
_COMPARE_ANCHOR_RE = re.compile(
    r"^(?P<a>.+?)\s+khác\s+(?P<b>.+?)\s+(?:thế\s+nào|như\s+thế\s+nào|ở\s+điểm\s+nào|ở\s+vai\s+trò\s+nào|ở\s+đường\s+truyền\s+nào)\s*$",
    re.IGNORECASE,
)
_COMPARE_SO_RE = re.compile(
    r"^so\s+sánh\s+(?P<a>.+?)\s+(?:với|và)\s+(?P<b>.+?)\s*$",
    re.IGNORECASE,
)
_COMPARE_BAD_RE = re.compile(r"[,;\n]|https?://|www\.|\S+@\S+\.\S+", re.IGNORECASE)
_COMPARE_TERM_RE = re.compile(r"[.!?]+\s*$")
_COMPARE_KHAC_RE = re.compile(r"\bkhác\b", re.IGNORECASE)


def verify_comparison_operands(question: Optional[str], response: Optional[str]) -> Optional[str]:
    """Return the actual heard comparison slot missing from response, else None."""
    if not isinstance(question, str) or not isinstance(response, str):
        return None
    q = question.strip()
    if not q or len(q) > 240:
        return None
    if _COMPARE_BAD_RE.search(q):
        return None
    q = _COMPARE_TERM_RE.sub("", q).strip()
    q = _COMPARE_TAIL_RE.sub("", q).strip()
    if not q:
        return None
    if len(_COMPARE_KHAC_RE.findall(q)) > 1:
        return None
    m = _COMPARE_ANCHOR_RE.match(q) or _COMPARE_SO_RE.match(q)
    if not m:
        return None
    a = m.group("a").strip()
    b = m.group("b").strip()
    for slot in (a, b):
        if not slot or len(slot) > 40 or len(slot.split()) > 8:
            return None
        if re.search(r"\b(?:và|với|hay|khác)\b", slot, re.IGNORECASE):
            return None
        # Ponytail ceiling: bounded surface checker cannot reliably isolate
        # noun slots from adjunct clauses (trong/khi/để). Reject the whole
        # comparison rather than guess/strip entities; upgrade when a
        # verified semantic parser exists.
        if re.search(r"\b(?:trong|khi|để)\b", slot, re.IGNORECASE):
            return None
    if a.casefold() == b.casefold():
        return None
    # Mixed-clause guard: a clarifying clause quotes exactly one actual
    # operand while a non-clarifying clause mentions the other operand but
    # not the quoted one. Return the quoted actual operand.
    if _has_clarify_request(response):
        clauses = [c.strip() for c in re.split(r"[.!?;\n]+", response) if c.strip()]
        clarify = [c for c in clauses if _has_clarify_request(c)]
        other = " ".join(" ".join(c.split()) for c in clauses if not _has_clarify_request(c))
        if clarify and other:
            for slot, other_slot in ((a, b), (b, a)):
                needle = " ".join(slot.split())
                other_needle = " ".join(other_slot.split())
                if not needle or not other_needle:
                    continue
                quoted = any(slot.casefold() in {x.strip().casefold() for x in _QUOTE_RE.findall(c)} for c in clarify)
                slot_pat = re.compile(r"(?<!\w)" + re.escape(needle) + r"(?!\w)", re.IGNORECASE | re.UNICODE)
                other_pat = re.compile(r"(?<!\w)" + re.escape(other_needle) + r"(?!\w)", re.IGNORECASE | re.UNICODE)
                if quoted and other_pat.search(other) and not slot_pat.search(other):
                    return slot
    quoted = {q.strip().casefold() for q in _QUOTE_RE.findall(response)}
    quoted_actual = a.casefold() in quoted or b.casefold() in quoted
    haystack = " ".join(response.split())
    missing_slot = None
    for slot in (a, b):
        needle = " ".join(slot.split())
        if not needle:
            missing_slot = slot
            break
        pat = re.compile(
            r"(?<!\w)" + re.escape(needle) + r"(?!\w)",
            re.IGNORECASE | re.UNICODE,
        )
        if not pat.search(haystack):
            missing_slot = slot
            break
    if missing_slot is None:
        return None
    if _has_clarify_request(response) and quoted_actual:
        return None
    return missing_slot


# Ponytail ceiling: bounded surface-only functional-subject guard; not semantic verification.
_FUNC_SUBJECT_RE = re.compile(r"[^\W_]+(?:-[^\W_]+)*(?:\s+[^\W_]+(?:-[^\W_]+)*){0,7}", re.UNICODE)
_FUNC_SUBJECT_BAD_RE = re.compile(
    r"\b(?:và|với|hay|hoặc|nhưng|mà|thì|nếu|khi|trong|để|bị|được|không|chưa|chẳng|nó|họ|cái\s+đó|cái\s+này|đó|này|kia|ấy|tôi|mình|bạn|chúng\s+ta|gì)\b",
    re.IGNORECASE,
)
_FUNC_ANCHOR_RE = re.compile(
    r"^(?P<subject>.+?)\s+(?:"
    r"dùng\s+để\s+làm\s+gì"
    r"|dùng\s+làm\s+gì"
    r"|có\s+chức\s+năng\s+gì"
    r"|hoạt\s+động\s+như\s+thế\s+nào"
    r"|hoạt\s+động\s+thế\s+nào"
    # ponytail: support predicate up to12 words; extend with longer-query evidence.
    r"|(?:hỗ\s+trợ|giúp)\s+[^\W_]+(?:\s+[^\W_]+){0,11}\s+(?:như\s+thế\s+nào|ra\s+sao)"
    r"|dùng\s+trong\s+(?P<context>[^\W_]+(?:\s+[^\W_]+){0,5})\s+(?:như\s+thế\s+nào|ra\s+sao)"
    r")\s*$",
    re.IGNORECASE | re.UNICODE,
)


def verify_functional_subject(question: Optional[str], response: Optional[str]) -> Optional[str]:
    """Return the actual heard functional subject missing from response, else None."""
    if not isinstance(question, str) or not isinstance(response, str):
        return None
    q = question.strip()
    if not q or len(q) > 240:
        return None
    if _COMPARE_BAD_RE.search(q):
        return None
    q = _COMPARE_TERM_RE.sub("", q).strip()
    q = _COMPARE_TAIL_RE.sub("", q).strip()
    q = _COMPARE_TERM_RE.sub("", q).strip()
    if not q:
        return None
    m = _FUNC_ANCHOR_RE.match(q)
    if not m:
        return None
    subject = m.group("subject").strip()
    context = m.group("context")
    if not subject:
        return None
    if not _FUNC_SUBJECT_RE.fullmatch(subject):
        return None
    if len(subject) > 40:
        return None
    if _FUNC_SUBJECT_BAD_RE.search(subject):
        return None
    if context is not None:
        if _FUNC_SUBJECT_BAD_RE.search(context):
            return None
    if _URL_OR_EMAIL_RE.search(subject):
        return None
    needle = " ".join(subject.split())
    if not needle:
        return None
    resp_text = " ".join(response.split())
    pat = re.compile(
        r"(?<!\w)" + re.escape(needle) + r"(?!\w)",
        re.IGNORECASE | re.UNICODE,
    )
    if pat.search(resp_text):
        return None
    if subject.lower().startswith("ngôn ngữ lập trình "):
        core = subject.split("ngôn ngữ lập trình ", 1)[1].strip()
        if core and re.search(r"(?<!\w)" + re.escape(core) + r"(?!\w)", resp_text, re.IGNORECASE | re.UNICODE):
            return None
    return subject


def _bounded_uncertain_acronym_span(primary: str, alt_texts: List[str]) -> Optional[str]:
    """Return heard primary token when a bounded same-frame acronym substitution is ambiguous."""
    if _URL_OR_EMAIL_RE.search(primary):
        return None
    primary_tokens = re.findall(r"\w+", primary)
    if not primary_tokens:
        return None
    candidates: List[str] = []
    for alt_text in alt_texts:
        if _URL_OR_EMAIL_RE.search(alt_text):
            continue
        alt_tokens = re.findall(r"\w+", alt_text)
        if len(alt_tokens) != len(primary_tokens):
            continue
        diff_positions = [i for i, (a, b) in enumerate(zip(primary_tokens, alt_tokens)) if a.casefold() != b.casefold()]
        if len(diff_positions) != 1:
            continue
        pos = diff_positions[0]
        heard = primary_tokens[pos]
        alt_word = alt_tokens[pos]
        if not _CONSONANT_ONLY_RE.match(heard):
            continue
        if heard.casefold() in _CANONICAL:
            # Symmetric direction: canonical consonant-only primary vs UNKNOWN
            # consonant-only alternative. Same-frame single-token difference,
            # equal length, Hamming distance 1. Return the heard primary token
            # so the caller asks again; never substitute another meaning.
            if not _CONSONANT_ONLY_RE.match(alt_word):
                continue
            if alt_word.casefold() in _CANONICAL:
                continue
            if len(alt_word) != len(heard):
                continue
            hamming = sum(1 for x, y in zip(alt_word.casefold(), heard.casefold()) if x != y)
            if hamming != 1:
                continue
            candidates.append(heard)
            continue
        canonical = _CANONICAL.get(alt_word.casefold())
        if not canonical:
            continue
        if len(canonical) != len(heard):
            continue
        hamming = sum(1 for x, y in zip(canonical.casefold(), heard.casefold()) if x != y)
        if hamming != 1:
            continue
        candidates.append(heard)
    if not candidates:
        return None
    unique = {c.casefold(): c for c in candidates}
    if len(unique) != 1:
        return None
    heard_term = next(iter(unique.values()))
    if _bounded_occurrence_count(primary, heard_term) != 1:
        return None
    return heard_term


_TECH_ALT_MAX_CHARS = 1000
_TECH_ALT_MAX_ALTS = 8
_TECH_ALT_MAX_SPAN_CHARS = 40
_TECH_ALT_MAX_WORDS = 4
_TECH_ALT_WORD_RE = re.compile(r"\w+", re.UNICODE)
_TECH_ALT_URL_OR_EMAIL_RE = re.compile(
    r"(?:https?://|www\.)|[\w.+-]+@[\w-]+\.[\w.-]+", re.IGNORECASE
)
_TECH_ALT_NAME_PREFIX_RE = re.compile(
    r"(?:\b(?:thầy|cô|anh|chị|em|bạn|ông|bà|tên)\s+)$",
    re.IGNORECASE,
)
_PREFIX_QUESTION_RE = re.compile(
    r"^\s*(?:(?:giúp|hỗ trợ)\s+)?(?:robot|hệ thống|máy|thiết bị)\b.*?\b(?:ra sao|như thế nào|thế nào)\s*[.!?]?\s*$",
    re.IGNORECASE | re.DOTALL,
)
# ponytail: bounded grammar — device-first may carry one help glue token tuple.
_PREFIX_HELP_GLUES = (("giúp",), ("hỗ", "trợ"))
_PREFIX_MAX_CHARS = 240
_PREFIX_DEVICE_FAMILIES = (('robot',), ('hệ', 'thống'), ('máy',), ('thiết', 'bị'))
_PREFIX_PREDICATE_ACTIONS = (
    ('nhận', 'dạng'), ('xử', 'lý'), ('giám', 'sát'), ('điều', 'khiển'),
)
_PREFIX_QUESTION_TAILS = (('ra', 'sao'), ('như', 'thế', 'nào'), ('thế', 'nào'))
_PREFIX_PREDICATE_PUNCT_RE = re.compile(r'[.,;!?]')


def _is_predicate_question_frame(raw: str) -> bool:
    # ponytail: bounded predicate-first grammar; extend only with evidence/heldouts.
    stripped = raw.strip()
    if not stripped or len(stripped) > _PREFIX_MAX_CHARS:
        return False
    if _TECH_ALT_URL_OR_EMAIL_RE.search(stripped):
        return False
    if '\n' in raw or '\r' in raw or ';' in raw:
        return False
    body = stripped.rstrip('.!?')
    if not body or _PREFIX_PREDICATE_PUNCT_RE.search(body):
        return False
    folded = [t.casefold() for t in _TECH_ALT_WORD_RE.findall(body)]
    if not folded or 'ai' in folded:
        return False
    action = next(
        (a for a in _PREFIX_PREDICATE_ACTIONS if tuple(folded[:len(a)]) == a),
        None,
    )
    if action is None:
        return False
    tail = next(
        (t for t in _PREFIX_QUESTION_TAILS if tuple(folded[-len(t):]) == t),
        None,
    )
    if tail is None:
        return False
    obj = folded[len(action):-len(tail)]
    if not obj or any(c in obj for c in ('và', 'hoặc', 'nhưng', 'hay', 'mà', 'rồi')):
        return False
    return not any(
        any(tuple(obj[i:i + len(a)]) == a for i in range(len(obj) - len(a) + 1))
        for a in _PREFIX_PREDICATE_ACTIONS
        if len(a) <= len(obj)
    )


_ACTUAL_CATALOG = {str(term).casefold(): str(term) for term in _LANGUAGE_TERMS}
def _bare_actual_term(text: str) -> Optional[str]:
    match = _CORRECTION.match(text) or _BARE_TERM.match(text)
    if not match:
        return None
    token = match.group(1).strip()
    return _ACTUAL_CATALOG.get(token.casefold()) if token else None
_NEUTRAL_TITLE_NAME_RE = re.compile(
    r"\b(?:thầy|cô|anh|chị|em|bạn|ông|bà|tên)\b\s+",
    re.IGNORECASE,
)


def _neutral_term_hit(text: str) -> bool:
    folded = text.casefold()
    return any(
        re.search(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])", folded)
        for term in _CANONICAL
    )


def _neutral_bad_subject(text: str) -> bool:
    words = {word.casefold() for word in _TECH_ALT_WORD_RE.findall(text)}
    return "ai" in words or bool(_FUNC_SUBJECT_BAD_RE.search(text))


def _neutral_alt_text(alt: Any) -> Optional[str]:
    if isinstance(alt, str):
        return alt
    if isinstance(alt, dict):
        value = alt.get("transcript", alt.get("text"))
        return value if isinstance(value, str) else None
    return None


_UNCERTAIN_ALT_MAX_CHARS = 1000
_UNCERTAIN_URL_RE = re.compile(r'(?:https?://|www\.)', re.IGNORECASE)


def _safe_uncertain_head(value: Any) -> Optional[str]:
    if not isinstance(value, str) or not value or len(value) > 21:
        return None
    if not _DOMAIN_TOKEN_RE.fullmatch(value):
        return None
    if not value.isascii() or not value.islower():
        return None
    if re.fullmatch(_UNKNOWN_CORRECTION_WORD, value, re.IGNORECASE) is None or _neutral_term_hit(value):
        return None
    return value


_UNCERTAIN_SPAN_MAX_CHARS = 40
_UNCERTAIN_SPAN_MAX_WORDS = 4
_UNCERTAIN_COMMAND_RE = re.compile(r'\b(?:hãy|xin|vui\s+lòng)\b', re.IGNORECASE)
_UNCERTAIN_SPAN_RE = re.compile(
    rf'(?:{_UNKNOWN_CORRECTION_WORD})(?: (?:{_UNKNOWN_CORRECTION_WORD})){{0,{_UNCERTAIN_SPAN_MAX_WORDS - 1}}}',
    re.IGNORECASE,
)


def _safe_uncertain_span(value: Any) -> Optional[str]:
    if not isinstance(value, str) or not value or len(value) > _UNCERTAIN_SPAN_MAX_CHARS:
        return None
    if not value.islower():
        return None
    if _UNCERTAIN_SPAN_RE.fullmatch(value) is None:
        return None
    if _neutral_term_hit(value) or _NEUTRAL_TITLE_NAME_RE.search(value):
        return None
    if _UNCERTAIN_COMMAND_RE.search(value):
        return None
    return value


def _uncertain_text_bad(text: str) -> bool:
    return bool(
        _UNCERTAIN_URL_RE.search(text)
        or re.search(r'\b(?:và|rồi|sau đó)\b', text, re.IGNORECASE)
    )


def _uncertain_alt_texts(alternatives: Any) -> Optional[list]:
    if not isinstance(alternatives, (list, tuple)):
        return None
    if not 1 <= len(alternatives) <= _TECH_ALT_MAX_ALTS:
        return None
    texts = []
    for alt in alternatives:
        text = _neutral_alt_text(alt)
        if not isinstance(text, str) or not text.strip() or len(text) > _UNCERTAIN_ALT_MAX_CHARS:
            return None
        if _neutral_term_hit(text) or _NEUTRAL_TITLE_NAME_RE.search(text):
            return None
        if _uncertain_text_bad(text):
            return None
        texts.append(text)
    return texts


def detect_uncertain_predicate_subject(primary: Any, alternatives: Any = None) -> Optional[str]:
    if not isinstance(primary, str) or not primary or len(primary) > _PREFIX_MAX_CHARS:
        return None
    if _NEUTRAL_TITLE_NAME_RE.search(primary) or _neutral_bad_subject(primary):
        return None
    if _uncertain_text_bad(primary):
        return None
    texts = _uncertain_alt_texts(alternatives)
    if texts is None:
        return None
    for text in texts:
        if not _is_predicate_question_frame(text):
            continue
        marker = ' ' + text
        if not primary.endswith(marker):
            continue
        head = primary[: -len(marker)]
        safe = _safe_uncertain_head(head)
        if safe is not None:
            return safe
    for text in texts:
        for n in range(1, _UNCERTAIN_SPAN_MAX_WORDS + 1):
            pos = -1
            for _ in range(n):
                pos = primary.find(' ', pos + 1)
                if pos == -1:
                    break
            if pos == -1:
                break
            head = primary[:pos]
            rest = primary[pos + 1:]
            safe = _safe_uncertain_span(head)
            if safe is None or not rest or rest.startswith(' '):
                continue
            if not _is_predicate_question_frame(rest):
                continue
            for m in range(1, _UNCERTAIN_SPAN_MAX_WORDS + 1):
                apos = -1
                for _ in range(m):
                    apos = text.find(' ', apos + 1)
                    if apos == -1:
                        break
                if apos == -1:
                    break
                other_head = text[:apos]
                other_rest = text[apos + 1:]
                other_safe = _safe_uncertain_span(other_head)
                if other_safe is None or other_safe == safe:
                    continue
                if not other_rest or other_rest.startswith(' '):
                    continue
                if other_rest == rest:
                    return safe
    return None


_PRIMARY_ENGLISH_INTERROGATIVE_HEADS = frozenset({
    'who', 'what', 'how', 'can', 'do', 'let',
})


def detect_primary_uncertain_subject(primary: Any, alternatives: Any = None) -> Optional[str]:
    # ponytail: syntax-only — cannot distinguish a bare lowercase name from an
    # ordinary word; semantic upgrade only with evidence. Never guesses a
    # canonical term; asks the raw head verbatim.
    if not isinstance(primary, str) or not primary or len(primary) > _PREFIX_MAX_CHARS:
        return None
    if _NEUTRAL_TITLE_NAME_RE.search(primary) or _neutral_bad_subject(primary):
        return None
    if _uncertain_text_bad(primary):
        return None
    if _UNCERTAIN_COMMAND_RE.search(primary):
        return None
    if alternatives is None:
        texts = []
    elif isinstance(alternatives, (list, tuple)) and len(alternatives) == 0:
        texts = []
    else:
        texts = _uncertain_alt_texts(alternatives)
        if texts is None:
            return None
        for text in texts:
            if text != primary:
                return None
    pos = primary.find(' ')
    if pos <= 0:
        return None
    head = primary[:pos]
    rest = primary[pos + 1:]
    if not rest or rest[0].isspace() or any(ord(c) < 32 or ord(c) == 127 for c in rest):
        return None
    if not _is_predicate_question_frame(rest):
        return None
    safe = _safe_uncertain_head(head)
    if safe is None:
        return None
    if safe in _PRIMARY_ENGLISH_INTERROGATIVE_HEADS:
        return None
    return safe


def needs_subject_clarification(raw: Any, alternatives: Any = None) -> bool:
    # ponytail: bounded surface guard; no semantic subject detection.
    if not isinstance(raw, str) or not raw.strip() or len(raw) > _TECH_ALT_MAX_CHARS:
        return False
    if not _is_predicate_question_frame(raw):
        return False
    if _neutral_term_hit(raw) or _neutral_bad_subject(raw) or _NEUTRAL_TITLE_NAME_RE.search(raw):
        return False
    if alternatives is None:
        return True
    if not isinstance(alternatives, (list, tuple)) or len(alternatives) > _TECH_ALT_MAX_ALTS:
        return False
    for alt in alternatives:
        text = _neutral_alt_text(alt)
        if text is None:
            return False
        stripped = text.strip()
        if not stripped or len(stripped) > _TECH_ALT_MAX_CHARS:
            return False
        if _neutral_term_hit(stripped) or _neutral_bad_subject(stripped) or _NEUTRAL_TITLE_NAME_RE.search(stripped):
            return False
    return True


def prefix_recovery_question(raw: Any) -> bool:
    """Pure bounded predicate: raw is a short help-prefix question.

    ponytail: ceiling — only the narrow grammar below; extend with evidence/heldouts.
    """
    if not isinstance(raw, str) or not raw or len(raw) > _PREFIX_MAX_CHARS:
        return False
    if _TECH_ALT_URL_OR_EMAIL_RE.search(raw):
        return False
    return _PREFIX_QUESTION_RE.match(raw) is not None or _is_predicate_question_frame(raw)


def detect_prefix_question(primary: Any, alternative: Any) -> Optional[Dict[str, str]]:
    """Pure detector: alternative == one canonical catalog token + exact primary tokens.

    ponytail: ceiling — strict prefix-only insertion; middle/suffix insertion rejected.
    """
    if not isinstance(primary, str) or not primary:
        return None
    if not prefix_recovery_question(primary):
        return None
    if not isinstance(alternative, str) or not alternative:
        return None
    if len(alternative) > _PREFIX_MAX_CHARS:
        return None
    if _TECH_ALT_URL_OR_EMAIL_RE.search(alternative):
        return None
    alt_tokens = _TECH_ALT_WORD_RE.findall(alternative)
    pri_tokens = _TECH_ALT_WORD_RE.findall(primary)
    if not alt_tokens or not pri_tokens:
        return None
    canonical = alt_tokens[0]
    if canonical not in _LANGUAGE_TERMS:
        return None
    if len(canonical.split()) != 1:
        return None
    pri_folded = [t.casefold() for t in pri_tokens]
    if _is_predicate_question_frame(primary):
        if canonical == 'ai':
            return None
        if '\n' in alternative or '\r' in alternative:
            return None
        pri_norm = re.sub(
            r'[.!?]+$', '', ' '.join(primary.split()).casefold(),
        ).strip()
        for glue in _PREFIX_HELP_GLUES:
            for device in _PREFIX_DEVICE_FAMILIES:
                prefix = ' '.join((canonical,) + glue + device)
                match = re.match(
                    r'^[ \t]*' + r'[ \t]+'.join(map(re.escape, prefix.split()))
                    + r'(?=[ \t]|$)(.*)$',
                    alternative,
                    re.IGNORECASE | re.DOTALL,
                )
                if match is None:
                    continue
                alt_norm = re.sub(
                    r'[.!?]+$', '',
                    ' '.join(match.group(1).split()).casefold(),
                ).strip()
                if alt_norm == pri_norm:
                    return {
                        'heard_term': primary,
                        'proposed_term': canonical,
                        'proposed_question': alternative,
                    }
        return None
    alt_tail_folded = [t.casefold() for t in alt_tokens[1:]]
    if alt_tail_folded == pri_folded:
        return {
            "heard_term": primary,
            "proposed_term": canonical,
            "proposed_question": alternative,
        }
    # ponytail: bounded grammar — alternative may prepend one help glue tuple.
    if any(pri_folded[:len(g)] == list(g) for g in _PREFIX_HELP_GLUES):
        return None
    if not any(
        alt_tail_folded == list(g) + pri_folded for g in _PREFIX_HELP_GLUES
    ):
        return None
    return {
        "heard_term": primary,
        "proposed_term": canonical,
        "proposed_question": alternative,
    }
_TECH_ALT_FRAME_RE = re.compile(
    r"\b(?:dùng|sử dụng|dùng để|là gì|nghĩa là|định nghĩa|khác|so sánh|với|đo|đo lường|tính|hoạt động|chạy|điều khiển|vận hành|lập trình|dạy|học|trong|như thế nào|ra sao|thế nào|bao nhiêu|khi nào|ở đâu|tại sao|vì sao)\b",
    re.IGNORECASE,
)


def detect_technical_alternative(
    primary: Optional[Any] = None,
    alternatives: Optional[Any] = None,
) -> Optional[Dict[str, str]]:
    """Pure bounded detector: one same-frame 2-4 whitespace-word span -> canonical token.

    Returns {'heard_term': <raw span>, 'proposed_term': <canonical token>} or None.
    Ceiling: only multiword phonetic spans (2-4 words separated by plain whitespace,
    no hyphen/punctuation inside the span). Single-word uncertainty stays on the
    legacy/repeat oral path and is never promoted to a new canonical proposal here.
    No aliases, no fuzzy rewrites, no insert/delete, no multi-edit, no tail strip.
    """
    if not isinstance(primary, str) or not primary:
        return None
    if len(primary) > _TECH_ALT_MAX_CHARS:
        return None
    if not isinstance(alternatives, (list, tuple)) or not alternatives:
        return None
    if len(alternatives) > _TECH_ALT_MAX_ALTS:
        return None
    if _TECH_ALT_URL_OR_EMAIL_RE.search(primary):
        return None
    if not _TECH_ALT_FRAME_RE.search(primary):
        return None

    primary_matches = list(_TECH_ALT_WORD_RE.finditer(primary))
    primary_tokens = [m.group(0) for m in primary_matches]
    if len(primary_tokens) < 2:
        return None
    primary_fold = [tok.casefold() for tok in primary_tokens]

    matches: List[Tuple[str, str]] = []
    for alt in alternatives:
        if isinstance(alt, str):
            alt_text = alt
        elif isinstance(alt, dict) and isinstance(alt.get("transcript"), str):
            alt_text = alt["transcript"]
        else:
            continue
        if not alt_text or len(alt_text) > _TECH_ALT_MAX_CHARS:
            continue
        if _TECH_ALT_URL_OR_EMAIL_RE.search(alt_text):
            continue
        if not _TECH_ALT_FRAME_RE.search(alt_text):
            continue
        alt_tokens = [m.group(0) for m in _TECH_ALT_WORD_RE.finditer(alt_text)]
        alt_fold = [tok.casefold() for tok in alt_tokens]
        matcher = SequenceMatcher(a=primary_fold, b=alt_fold, autojunk=False)
        ops = [op for op in matcher.get_opcodes() if op[0] != "equal"]
        if len(ops) != 1:
            continue
        tag, i1, i2, j1, j2 = ops[0]
        if tag != "replace":
            continue
        if not (2 <= (i2 - i1) <= _TECH_ALT_MAX_WORDS):
            continue
        if (j2 - j1) != 1:
            continue
        proposed_token = alt_tokens[j1]
        if not _DOMAIN_TOKEN_RE.fullmatch(proposed_token):
            continue
        canonical_target = canonical_correction_token(proposed_token)
        if canonical_target is None:
            continue
        heard_span = primary[primary_matches[i1].start():primary_matches[i2 - 1].end()]
        if not heard_span or len(heard_span) > _TECH_ALT_MAX_SPAN_CHARS:
            continue
        if not re.fullmatch(r'\w+(?:\s+\w+){1,3}', heard_span):
            continue
        if heard_span.casefold() == proposed_token.casefold():
            continue
        if canonical_correction_token(heard_span) is not None:
            continue
        occurrence_re = re.compile(
            r"(?<!\w)" + re.escape(heard_span) + r"(?!\w)",
            re.IGNORECASE | re.UNICODE,
        )
        if len(occurrence_re.findall(primary)) != 1:
            continue
        prefix = primary[: primary.find(heard_span)]
        if _TECH_ALT_NAME_PREFIX_RE.search(prefix):
            continue
        common_tokens = primary_fold[:i1] + primary_fold[i2:]
        if len(common_tokens) < 2:
            continue
        if not _TECH_ALT_FRAME_RE.search(" ".join(common_tokens)):
            continue
        matches.append((heard_span, canonical_target))

    if not matches:
        return None
    heard_set = {h.casefold() for h, _ in matches}
    target_set = {t.casefold() for _, t in matches}
    if len(heard_set) != 1 or len(target_set) != 1:
        return None
    heard_term, proposed_term = matches[0]
    return {"heard_term": heard_term, "proposed_term": proposed_term}


def validate_initial_term_candidate(
    candidate: Any,
    primary_raw: Any,
    session_id: Any,
    context_turn_count: Any,
    alternatives: Any = None,
) -> Optional[Dict[str, str]]:
    """Pure term-only validator for an initial head proposal.

    Binds exact provider/raw/session/count metadata, requires the heard term to
    equal the actual functional subject of primary_raw, and requires the
    proposed term to be an existing canonical catalog token. Rejects any
    transcript field (term-only schema) and any conflicting alternative.
    """
    if not isinstance(candidate, dict):
        return None
    provider = candidate.get("provider")
    if provider not in ("azure_word_head", "azure_prefix"):
        return None
    if "transcript" in candidate:
        return None
    if not isinstance(primary_raw, str) or not primary_raw:
        return None
    if len(primary_raw) > 240:
        return None
    if not isinstance(session_id, str) or not session_id.strip():
        return None
    if len(session_id) > _CANDIDATE_MAX_SESSION:
        return None
    if isinstance(context_turn_count, bool):
        return None
    if not isinstance(context_turn_count, int) or context_turn_count < 0:
        return None
    cand_count = candidate.get("context_turn_count")
    if isinstance(cand_count, bool) or not isinstance(cand_count, int):
        return None
    if candidate.get("raw_stt") != primary_raw:
        return None
    if candidate.get("session_id") != session_id:
        return None
    if cand_count != context_turn_count:
        return None
    if provider == "azure_prefix":
        proposed_question = candidate.get("proposed_question")
        if not isinstance(proposed_question, str) or not proposed_question:
            return None
        detected = detect_prefix_question(primary_raw, proposed_question)
        if detected is None:
            return None
        if candidate.get("heard_term") != detected["heard_term"]:
            return None
        proposed = candidate.get("proposed_term")
        if not isinstance(proposed, str) or not proposed:
            return None
        if proposed != detected["proposed_term"]:
            return None
        if alternatives is None:
            alt_list: List[Any] = []
        elif isinstance(alternatives, (list, tuple)):
            if len(alternatives) > _TECH_ALT_MAX_ALTS:
                return None
            alt_list = list(alternatives)
        else:
            return None
        for alt in alt_list:
            if isinstance(alt, dict):
                alt_text = alt.get("transcript")
            else:
                alt_text = alt
            other = detect_prefix_question(primary_raw, alt_text)
            if other is None:
                continue
            if other.get("proposed_term") != proposed:
                return None
        return {
            "heard_term": detected["heard_term"],
            "proposed_term": detected["proposed_term"],
            "proposed_question": detected["proposed_question"],
        }
    if "proposed_question" in candidate:
        return None
    heard = verify_functional_subject(primary_raw, "")
    if heard is None:
        return None
    if len(heard) > 40:
        return None
    words = heard.split()
    if not (2 <= len(words) <= 4):
        return None
    if not all(word.isalpha() for word in words):
        return None
    if canonical_correction_token(heard) is not None:
        return None
    if _TECH_ALT_NAME_PREFIX_RE.search(heard.rsplit(None, 1)[0] + " "):
        return None
    if candidate.get("heard_term") != heard:
        return None
    proposed = candidate.get("proposed_term")
    if not isinstance(proposed, str) or not proposed:
        return None
    if canonical_correction_token(proposed) != proposed:
        return None
    if alternatives is None:
        alt_list: List[Any] = []
    elif isinstance(alternatives, (list, tuple)):
        if len(alternatives) > _TECH_ALT_MAX_ALTS:
            return None
        alt_list = list(alternatives)
    else:
        return None
    for alt in alt_list:
        detected = detect_technical_alternative(primary_raw, [alt])
        if detected is None:
            continue
        if detected.get("proposed_term") != proposed:
            return None
    return {"heard_term": heard, "proposed_term": proposed}


def detect_academic_ambiguity(
    question: Optional[Any] = None,
    raw_stt: Optional[Any] = None,
    alternatives: Optional[Any] = None,
) -> Optional[str]:
    """Phát hiện thuật ngữ ASR méo âm (như bio-c, bioc) trong câu hỏi học thuật cơ điện tử.

    Bảo toàn:
      - Các câu hỏi rõ về 'bio-cơ điện tử', 'cơ điện tử y sinh', 'kỹ thuật y sinh', 'sinh học'
      - Các câu hỏi kỹ thuật hợp lệ về 'PC', 'POC'
      - Các câu sửa lỗi người dùng (mình nói là blc, đó là PLC)
    Trả về heard_term (ví dụ: 'bio-c') nếu phát hiện ambiguity, ngược lại trả về None.
    """
    if not isinstance(question, str):
        text = ""
    else:
        text = question.strip()
    if not isinstance(raw_stt, str):
        raw_stt = None
    if not isinstance(alternatives, (list, tuple)):
        alternatives = None

    if not text and not raw_stt:
        return None
    if text:
        if _CORRECTION.match(text) or _ANCHORED.match(text):
            return None
    if raw_stt and (_CORRECTION.match(raw_stt) or _ANCHORED.match(raw_stt)):
        return None
    if text and _LEGITIMATE_BIO_RE.search(text):
        return None
    if raw_stt and _LEGITIMATE_BIO_RE.search(raw_stt):
        return None
    if text and _EXPLICIT_PC_POC_RE.search(text):
        return None
    if raw_stt and _EXPLICIT_PC_POC_RE.search(raw_stt):
        return None
    # Bounded multiword technical alternative: ask for oral confirmation, never rewrite.
    if alternatives:
        for primary in (raw_stt, text):
            if not primary:
                continue
            proposal = detect_technical_alternative(primary, alternatives)
            if proposal:
                return proposal["heard_term"]
    # Ponytail ceiling: single-token substitution only; upgrade only with new evidence.
    # Bounded uncertainty (symmetric): same-frame single-token difference, equal
    # length, Hamming distance 1, ASCII consonant-only tokens (2-6 chars).
    #   - unknown primary vs alternative mapping to a shared canonical acronym;
    #   - canonical primary vs UNKNOWN consonant-only alternative.
    # In both directions return the heard primary token so the caller asks again;
    # never auto-canonicalize and never pick another meaning (e.g. PLC).
    if alternatives:
        alt_texts = []
        for alt in alternatives:
            alt_text = alt if isinstance(alt, str) else (alt.get('transcript', '') if isinstance(alt, dict) and isinstance(alt.get('transcript'), str) else '')
            if alt_text:
                alt_texts.append(alt_text)
        if alt_texts:
            for primary in (raw_stt, text):
                if not primary:
                    continue
                span = _bounded_uncertain_acronym_span(primary, alt_texts)
                if span:
                    return span
    if not (text and _ACADEMIC_CONTEXT_RE.search(text)):
        if not (raw_stt and _ACADEMIC_CONTEXT_RE.search(raw_stt)):
            return None
    if text:
        m = _AMBIGUOUS_ACADEMIC_TERMS_RE.search(text)
        if m:
            return m.group(1)
    if raw_stt:
        m_raw = _AMBIGUOUS_ACADEMIC_TERMS_RE.search(raw_stt)
        if m_raw:
            return m_raw.group(1)
    if alternatives:
        for alt in alternatives:
            alt_text = alt if isinstance(alt, str) else (alt.get('transcript', '') if isinstance(alt, dict) and isinstance(alt.get('transcript'), str) else '')
            if not alt_text:
                continue
            m_alt = _AMBIGUOUS_ACADEMIC_TERMS_RE.search(alt_text)
            if not m_alt:
                continue
            for primary in (text, raw_stt):
                span = _primary_span_from_same_frame(primary, alt_text, m_alt.group(1))
                if span:
                    return span
    return None


def _safe(callback: Optional[Callable[..., bool]], *args: Any) -> bool:
    if callback is None:
        return False
    try:
        return bool(callback(*args))
    except Exception:
        return False


def _normalize(text: str) -> str:
    if not isinstance(text, str):
        return ""
    return re.sub(r"\s+", " ", (text or "").strip().lower())

_STOP_WORDS = {
    "với", "là", "gì", "của", "mình", "tôi", "em", "anh", "chị", "đã", "nói",
    "hỏi", "lúc", "đầu", "ban", "tiên", "trước", "đó", "vừa", "nãy", "thế",
    "nào", "như", "sao", "cho", "ở", "trong", "về", "có", "không", "nhé",
    "ạ", "ơi", "giúp", "được", "ra", "lại", "thì", "câu", "thứ", "hồi",
    "từng", "nhắc", "đoạn", "bạn", "adam"
}

_RECALL_CUES = (
    "đã nói", "đã hỏi", "lúc đầu", "ban đầu", "đầu tiên", "hồi đầu", "trước đó",
    "lúc trước", "vừa hỏi", "vừa nói", "vừa rồi", "hồi nãy", "lúc nãy",
    "nhắc lại", "hỏi gì", "nói gì", "của mình là gì", "của tôi là gì",
    "của em là gì", "tôi hỏi gì", "mình hỏi gì", "tôi đã nói", "mình đã nói",
    "đã trao đổi", "đã đề cập", "từng hỏi", "từng nói"
)


def _extract_content_keywords(text: str) -> List[str]:
    words = re.findall(r"[\wÀ-ỹ]+", (text or "").lower())
    return [w for w in words if w not in _STOP_WORDS and len(w) > 1]


def _clean_recall_query(q: str) -> str:
    s = _normalize(q)
    s = re.sub(r"[^\wÀ-ỹ\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^(?:(?:adam|robot)\s+ơi|cho\s+(?:mình|tôi|em)\s+hỏi|bạn\s+cho\s+(?:mình|tôi|em)\s+hỏi)\s+", "", s)
    s = re.sub(r"\s+(?:ạ|nhé|vậy|thế|với|hả\s+bạn|nhỉ|hả|đó)$", "", s)
    s = re.sub(r"\s+(?:ạ|nhé|vậy|thế|với|hả\s+bạn|nhỉ|hả|đó)$", "", s)
    return s.strip()


def _classify_recall(question: str) -> Optional[str]:
    low = _normalize(question)
    # Nếu câu hỏi có qualifier chủ đề hoặc thời điểm cụ thể ngoài first/last, không fast-path
    if re.search(r"\b(?:về|liên\s*quan\s*đến|nhắc\s*đến)\b", low):
        return None
    if re.search(r"\b(?:giữa|hồi\s*giữa|đoạn\s*giữa|nửa\s*chừng)\b", low):
        return None

    cleaned = _clean_recall_query(question)
    if cleaned in _ADAM_RECALL:
        return "assistant_last"
    if cleaned in _LAST_RECALL:
        return "any_last"
    if cleaned in _FIRST_RECALL:
        return "any_first"
    return None


def _detect_target_role(question: str) -> str:
    norm = _normalize(question)
    # 1. Trợ lý / robot là chủ ngữ của động từ phát biểu (nói, trả lời, giải thích, hỏi)
    if re.search(
        r"\b(?:adam|trợ\s*lý|robot)\s+(?:đã|vừa|từng|lúc\s+đầu|ban\s+đầu)?\s*(?:nói|trả\s*lời|giải\s*thích|hỏi)\b",
        norm,
    ):
        return "assistant"
    # Câu / phần trả lời của trợ lý / robot / Adam
    if re.search(r"\b(?:câu|phần)\s+trả\s+lời\s+của\s+(?:adam|robot|trợ\s*lý)\b", norm):
        return "assistant"
    # 2. Người dùng là chủ ngữ của động từ phát biểu (hỏi, nói, đề cập, trao đổi)
    if re.search(
        r"\b(?:tôi|mình|em|anh|chị)\s+(?:đã|vừa|từng|lúc\s+đầu|ban\s+đầu)?\s*(?:hỏi|nói|đề\s*cập|trao\s*đổi)\b",
        norm,
    ):
        return "user"
    # Sở hữu của người dùng (của mình, của tôi, câu hỏi của mình)
    if re.search(r"\bcủa\s+(?:tôi|mình|em|anh|chị)\b", norm):
        return "user"
    if re.search(r"\b(?:câu\s+hỏi|mục\s+tiêu|ý)\b", norm):
        return "user"
    # Nếu nhắc đến Adam/trợ lý đơn thuần
    if re.search(r"\b(?:adam|trợ\s*lý)\b", norm):
        return "assistant"
    return "user"


def _parse_ordinal_recall(question: str) -> Optional[Tuple[str, int]]:
    if not question:
        return None
    m = _ORDINAL_USER_RECALL.search(question)
    if m:
        return ("user", int(m.group(1)))
    m2 = _ORDINAL_ASSISTANT_RECALL.search(question)
    if m2:
        return ("assistant", int(m2.group(1)))
    return None


def _ordinal_recall(
    state: Any,
    question: str,
    safe_text: Optional[Callable[..., bool]],
    role: str,
    ordinal: int,
    safe_user_text: Optional[Callable[..., bool]] = None,
) -> Optional[str]:
    transcript: List[Dict[str, Any]] = list(getattr(state, "session_transcript", []) or [])
    current_norm = _normalize(question)
    count = 0
    for turn in transcript:
        turn_role = (turn.get("role") or "").lower()
        if turn_role != role:
            continue
        content = turn.get("content") or ""
        if not content:
            continue
        if _normalize(content) == current_norm:
            continue
        if turn.get("kind") == "recall_meta":
            continue
        count += 1
        if count == ordinal:
            check = (
                safe_user_text
                if role == 'user' and safe_user_text is not None
                else safe_text
            )
            if _is_unsafe(content, check):
                return None
            return content
    return None


def _is_unsafe(content: str, safe_text: Optional[Callable[..., bool]]) -> bool:
    if not content:
        return True
    return not _safe(safe_text, content)


def local_archive_recall(
    state: Any,
    question: str,
    safe_text: Optional[Callable[..., bool]] = None,
    safe_user_text: Optional[Callable[..., bool]] = None,
) -> Optional[str]:
    if not isinstance(question, str):
        return None
    if safe_text is None:
        return None
    if not _safe(safe_text, question):
        return None
    q_norm = (question or "").strip()
    if re.search(r"[.;!?]\s*\S+", q_norm):
        return None
    if _NON_RECALL_CUES.search(q_norm):
        return None

    ordinal_info = _parse_ordinal_recall(question)
    if ordinal_info:
        return _ordinal_recall(
            state, question, safe_text, ordinal_info[0], ordinal_info[1],
            safe_user_text,
        )
    kind = _classify_recall(question)
    transcript: List[Dict[str, Any]] = list(getattr(state, "session_transcript", []) or [])
    current_norm = _normalize(question)
    filtered: List[Dict[str, Any]] = []
    in_recall_meta_turn = False
    for turn in transcript:
        role = (turn.get("role") or "").lower()
        if role == "user":
            in_recall_meta_turn = turn.get("kind") == "recall_meta"
        if in_recall_meta_turn:
            continue
        if role not in ("user", "assistant"):
            continue
        content = turn.get("content") or ""
        if not content:
            continue
        if _normalize(content) == current_norm:
            continue
        if turn.get("kind") == "recall_meta":
            continue
        content_safe = (
            safe_user_text
            if role == 'user' and safe_user_text is not None
            else safe_text
        )
        if _is_unsafe(content, content_safe):
            continue
        filtered.append(turn)
    if kind == "assistant_last":
        safe_assistant_ids = {id(turn) for turn in filtered
                              if (turn.get("role") or "").lower() == "assistant"}
        for turn in reversed(filtered):
            if id(turn) in safe_assistant_ids:
                index = next(i for i, entry in enumerate(transcript) if entry is turn)
                parts = []
                # Scan raw entries so filtered unsafe users remain turn boundaries.
                for previous in reversed(transcript[:index + 1]):
                    if id(previous) not in safe_assistant_ids:
                        break
                    parts.append(previous['content'])
                recalled = " ".join(reversed(parts))
                return recalled if not _is_unsafe(recalled, safe_text) else None
        return None
    if kind == "any_last":
        for turn in reversed(filtered):
            if (turn.get("role") or "").lower() == "user":
                return turn.get("content")
        return None
    if kind == "any_first":
        for turn in filtered:
            if (turn.get("role") or "").lower() == "user":
                return turn.get("content")
        return None

    # Semantic meta-recall: chỉ quote khi câu hỏi hỏi đúng về mục tiêu/nội dung đã phát biểu
    if not _META_TARGET_PATTERN.search(q_norm):
        return None

    target_role = _detect_target_role(question)

    is_initial = any(c in current_norm for c in ("lúc đầu", "ban đầu", "đầu tiên", "hồi đầu", "câu đầu", "đoạn đầu"))
    is_recent = any(c in current_norm for c in ("vừa hỏi", "vừa nói", "vừa rồi", "lúc nãy", "hồi nãy", "gần nhất"))
    is_middle = any(c in current_norm for c in ("giữa", "hồi giữa", "đoạn giữa", "ở giữa", "nửa chừng"))

    kw = _extract_content_keywords(question)
    scored = []
    for i, turn in enumerate(filtered):
        if (turn.get("role") or "").lower() != target_role:
            continue
        c = turn.get("content") or ""
        score = sum(1 for w in kw if w in c.lower())
        scored.append((score, i, c))

    if not scored:
        return None

    scored.sort(key=lambda x: x[0], reverse=True)
    best_score = scored[0][0]
    best_candidates = [x for x in scored if x[0] == best_score]

    if is_initial:
        best_candidates.sort(key=lambda x: x[1])
    elif is_recent:
        best_candidates.sort(key=lambda x: x[1], reverse=True)
    elif is_middle:
        best_candidates.sort(key=lambda x: abs(x[1] - len(filtered) // 2))
    else:
        best_candidates.sort(key=lambda x: x[1], reverse=True)

    if kw and best_score == 0 and not is_initial:
        return None

    return best_candidates[0][2]


def safe_relevant_archive_history(
    state: Any,
    question: str,
    max_pairs: Optional[int] = 2,
    safe_text: Optional[Callable[..., bool]] = None,
    recent_history: Optional[List[Dict[str, str]]] = None,
) -> List[Dict[str, str]]:
    """Retrieve relevant safe user/assistant turns from full session transcript.

    When ``recent_history`` is provided, its whole user/assistant tuples are
    matched against the actual transcript (newest occurrence first, unique
    indices) and pinned regardless of lexical score, still subject to
    ``safe_text``. If any provided recent pair cannot be matched, return [] so
    the caller can fall back to its verified domain history. Pinned recent
    pairs and retrieved old pairs share one 6000-char budget, newest recent
    first, then existing relevance rank; output is chronological by actual
    transcript index.
    """
    transcript: List[Dict[str, Any]] = list(getattr(state, "session_transcript", []) or [])
    if not transcript:
        return []

    # Collect actual complete safe user/assistant pairs with their indices.
    actual_pairs = []
    i = 0
    while i < len(transcript) - 1:
        t_user = transcript[i]
        t_asst = transcript[i + 1]
        if (t_user.get("role") or "").lower() == "user" and (t_asst.get("role") or "").lower() == "assistant":
            u_content = t_user.get("content") or ""
            a_content = t_asst.get("content") or ""
            if u_content and a_content and not _is_unsafe(u_content, safe_text) and not _is_unsafe(a_content, safe_text):
                actual_pairs.append((i, u_content, a_content))
            i += 2
        else:
            i += 1

    # Pin verified recent pairs by exact tuple match, newest backwards.
    pinned_indices: List[int] = []
    if recent_history:
        recent_tuples = []
        j = 0
        while j < len(recent_history) - 1:
            r_user = recent_history[j]
            r_asst = recent_history[j + 1]
            if (r_user.get("role") or "").lower() == "user" and (r_asst.get("role") or "").lower() == "assistant":
                recent_tuples.append((r_user.get("content") or "", r_asst.get("content") or ""))
                j += 2
            else:
                j += 1
        if not recent_tuples:
            return []
        used = set()
        previous_idx = None
        for r_u, r_a in reversed(recent_tuples):
            match_idx = None
            for idx, u_content, a_content in reversed(actual_pairs):
                if idx in used:
                    continue
                if previous_idx is not None and idx >= previous_idx:
                    continue
                if u_content == r_u and a_content == r_a:
                    match_idx = idx
                    break
            if match_idx is None:
                return []
            used.add(match_idx)
            pinned_indices.append(match_idx)
            previous_idx = match_idx

    kw = _extract_content_keywords(question)
    if not kw and not pinned_indices:
        return []

    # ponytail: bounded explicit technical anchors from existing vocab, no new
    # catalog. AI anchor only when the query itself uses exact uppercase
    # wholeword AI; other anchors match as Unicode wholewords case-insensitively.
    ai_query = bool(re.search(r"(?<!\w)AI(?!\w)", question))
    anchors = []
    for word in dict.fromkeys(kw):
        if not isinstance(word, str) or not word:
            continue
        low = word.casefold()
        if low == "ai":
            if ai_query:
                anchors.append(re.compile(r"(?<!\w)AI(?!\w)"))
            continue
        if low in _DOMAIN_CORRECTION_TOKENS or low in _CANONICAL:
            anchors.append(re.compile(r"(?<!\w)" + re.escape(low) + r"(?!\w)", re.IGNORECASE))

    pinned_set = set(pinned_indices)
    pairs = []
    for idx, u_content, a_content in actual_pairs:
        if idx in pinned_set:
            continue
        combined = (u_content + " " + a_content).lower()
        score = sum(1 for w in kw if w in combined)
        anchor_hits = sum(
            1 for pattern in anchors
            if pattern.search(u_content) or pattern.search(a_content)
        )
        if anchors:
            eligible = anchor_hits > 0
        else:
            eligible = score >= 2 or (len(kw) == 1 and score == 1)
        if eligible:
            pairs.append((anchor_hits, score, idx, u_content, a_content))

    # ponytail: bounded explicit-anchor + keyword retrieval with a 6000-char
    # ceiling, not an unlimited prompt or a token/window guarantee. Raise only
    # with heldout evidence of missing context.
    max_chars = 6000
    pairs.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)

    actual_by_idx = {idx: (u_content, a_content) for idx, u_content, a_content in actual_pairs}

    selected: List[tuple] = []
    total_chars = 0
    for idx in pinned_indices:
        u_content, a_content = actual_by_idx[idx]
        pair_chars = len(u_content) + len(a_content)
        if total_chars + pair_chars > max_chars:
            continue
        selected.append((idx, u_content, a_content))
        total_chars += pair_chars

    retrieved_count = 0
    for _, _, idx, u_content, a_content in pairs:
        if max_pairs is not None and retrieved_count >= max_pairs:
            break
        pair_chars = len(u_content) + len(a_content)
        if total_chars + pair_chars > max_chars:
            continue
        selected.append((idx, u_content, a_content))
        total_chars += pair_chars
        retrieved_count += 1

    if not selected:
        return []

    selected.sort(key=lambda x: x[0])

    out = []
    for _, u_content, a_content in selected:
        out.append({"role": "user", "content": u_content})
        out.append({"role": "assistant", "content": a_content})
    return out
