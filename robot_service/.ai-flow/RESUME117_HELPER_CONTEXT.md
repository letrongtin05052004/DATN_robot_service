# Read-only source excerpts, session_speech_context.py, source116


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


def canonical_correction_token(token: str) -> Optional[str]:
    return _canonicalize(re.sub(r"\s+", " ", token.strip()))


def find_adjacent_single_slot_intent(

    r"|dùng\s+làm\s+gì"
    r"|có\s+chức\s+năng\s+gì"
    r"|hoạt\s+động\s+như\s+thế\s+nào"
    r"|hoạt\s+động\s+thế\s+nào"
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
    pat = re.compile(
        r"(?<!\w)" + re.escape(needle) + r"(?!\w)",
        re.IGNORECASE | re.UNICODE,
    )
    if pat.search(" ".join(response.split())):
        return None
    return subject


def _bounded_uncertain_acronym_span(primary: str, alt_texts: List[str]) -> Optional[str]:
    """Return heard primary token when a bounded same-frame acronym substitution is ambiguous."""
    if _URL_OR_EMAIL_RE.search(primary):
        return None
    primary_tokens = re.findall(r"\w+", primary)
    if not primary_tokens:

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
