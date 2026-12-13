"""Vietnamese-only language policy (pure Python, no external deps).

Cung cấp:
- LanguageDecision(allowed, reason)
- INPUT_LANGUAGE_FALLBACK / OUTPUT_LANGUAGE_FALLBACK
- validate_vietnamese_text(text) -> LanguageDecision

Chặn Unicode script ngoại ngữ (Cyrillic, CJK, Nhật, Hàn, Ả Rập, Hebrew,
Thai, Greek, Devanagari). Với văn bản Latin, dùng dấu tiếng Việt, từ chức
năng tiếng Việt và marker ngoại ngữ để chặn câu ngoại ngữ hoặc trộn đáng kể.
Bỏ qua email/URL/mã phòng/số và acronym được duyệt trong phép đo.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

try:  # Both src.language_policy and top-level language_policy imports.
    from . import speech_terms as _speech_terms
except ImportError:  # top-level import style
    import speech_terms as _speech_terms


INPUT_LANGUAGE_FALLBACK = (
    "Xin lỗi, tôi chỉ có thể xử lý câu hỏi bằng tiếng Việt. "
    "Bạn vui lòng hỏi lại bằng tiếng Việt giúp tôi nhé."
)

OUTPUT_LANGUAGE_FALLBACK = (
    "Xin lỗi, câu trả lời hiện tại chưa phù hợp hoặc chưa thể cung cấp. "
    "Bạn có thể hỏi một câu khác trong phạm vi hỗ trợ của tôi."
)

@dataclass(frozen=True)
class LanguageDecision:
    allowed: bool
    reason: str


# --- Unicode script ranges -------------------------------------------------
_SCRIPT_RANGES = (
    ("cyrillic", ((0x0400, 0x04FF), (0x0500, 0x052F), (0x2DE0, 0x2DFF), (0xA640, 0xA69F))),
    ("cjk", ((0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xF900, 0xFAFF), (0x20000, 0x2A6DF))),
    ("hiragana_katakana", ((0x3040, 0x309F), (0x30A0, 0x30FF), (0x31F0, 0x31FF))),
    ("hangul", ((0xAC00, 0xD7AF), (0x1100, 0x11FF), (0x3130, 0x318F))),
    ("arabic", ((0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF))),
    ("hebrew", ((0x0590, 0x05FF), (0xFB1D, 0xFB4F))),
    ("thai", ((0x0E00, 0x0E7F),)),
    ("greek", ((0x0370, 0x03FF), (0x1F00, 0x1FFF))),
    ("devanagari", ((0x0900, 0x097F), (0xA8E0, 0xA8FF))),
)


def _script_of(ch: str) -> str | None:
    cp = ord(ch)
    for name, ranges in _SCRIPT_RANGES:
        for lo, hi in ranges:
            if lo <= cp <= hi:
                return name
    return None


# --- Token filters ---------------------------------------------------------
_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", re.UNICODE)
_ROOM_CODE_RE = re.compile(r"\b[A-Za-z]{1,4}\d{1,3}(?:[.\-]\d{1,3}){0,3}\b")
_NUMBER_RE = re.compile(r"\b\d+(?:[.,]\d+)*\b")

# Acronym kỹ thuật / tên riêng được duyệt (không tính là ngoại ngữ).
_APPROVED_ACRONYMS = {
    "iuh", "plc", "cpu", "gpu", "ram", "rom", "usb", "api", "sdk", "ide",
    "sql", "html", "css", "json", "xml", "http", "https", "url", "uri",
    "ai", "ml", "dl", "nlp", "tts", "stt", "llm", "gpt", "pdf", "csv",
    "led", "lcd", "oled", "iot", "wifi", "lan", "wan", "ip", "dns",
    "ssh", "ftp", "tcp", "udp", "os", "db", "ui", "ux", "qa", "ci",
    "cd", "vm", "vps", "aws", "gcp", "azure", "npm", "pip", "git",
    "mes", "erp",
    "can",
}

def _build_technical_name_catalog() -> frozenset[str]:
    raw_terms = _speech_terms.ENGLISH_TERMS if _speech_terms else ()
    terms = {' '.join(str(term).strip().lower().split()) for term in raw_terms or ()}
    # Only requested established programming-name forms beyond the catalog.
    terms.update({'python', 'ai', 'aiot', 'iot', 'plc', 'scada', 'c++', 'c#', 'ros'})
    return frozenset(term for term in terms if term)


_TECHNICAL_NAME_CATALOG = _build_technical_name_catalog()
if _TECHNICAL_NAME_CATALOG:
    _TECH_NAME_ALTERNATION = '|'.join(
        re.escape(name)
        for name in sorted(_TECHNICAL_NAME_CATALOG, key=len, reverse=True)
    )
    _TECH_NAME_SEPARATOR = r"(?:\s+(?:và|hoặc)\s+|[\s,.;:!?/|&()\[\]{}<>_\-'“”‘’]+)"
    _TECH_NAME_PREFIX = r"(?:(?:dạ|vâng|học)\s+)?(?:là\s+)?"
    _TECH_NAME_SUFFIX = r"(?:\s+(?:ạ|nhé|nhá))?"
    _TECH_NAME_LIST_RE = re.compile(
        rf"^{_TECH_NAME_PREFIX}(?:{_TECH_NAME_ALTERNATION})"
        rf"(?:{_TECH_NAME_SEPARATOR}(?:{_TECH_NAME_ALTERNATION}))*"
        rf"{_TECH_NAME_SEPARATOR}?{_TECH_NAME_SUFFIX}[.,!?;:]*$"
    )
else:
    _TECH_NAME_LIST_RE = None


def _is_technical_name_list(text: str) -> bool:
    '''True only when the whole string is catalog names plus safe separators.'''
    if not text or _TECH_NAME_LIST_RE is None:
        return False
    if _URL_RE.search(text) or _EMAIL_RE.search(text):
        return False
    candidate = ' '.join(text.strip().lower().split())
    if len(candidate) > 200:
        return False
    return bool(_TECH_NAME_LIST_RE.fullmatch(candidate))


# Từ chức năng tiếng Việt (không dấu) — tín hiệu câu Việt.
# Chỉ giữ các token KHÔNG trùng với marker ngoại ngữ (Anh/Pháp/Tây Ban Nha)
# để tránh false positive trên câu Việt không dấu.
_VI_FUNCTION_WORDS = {
    "gi", "cai", "cho", "va", "voi", "cua", "khong", "duoc",
    "nhu", "nao", "tai", "sao", "vi", "nen", "thi", "ma", "nay",
    "do", "khi", "neu", "de", "tu", "den", "trong", "ngoai", "tren", "duoi",
    "minh", "chung", "ho", "no", "ay", "mot", "hai", "ba",
    "rat", "qua", "cung", "van", "chi", "nhung", "cac", "moi", "giup",
    "lam", "biet", "hieu", "muon", "can", "phai", "se", "da", "dang",
    "toi", "ban", "la", "co", "the",
    # Từ chức năng Việt phổ biến, kể cả token fold trùng marker ngoại ngữ.
    "em", "xin", "chao", "hay", "them", "nua", "roi", "a", "oi", "nhe",
    "nhi", "vay", "day", "kia", "thoi", "luon", "het", "dau", "giup", "voi",
    "con", "vao", "vao",
    # 'lo' là động từ Việt không dấu ('lo trình tự', 'tự lo'). Trùng marker
    # ngoại ngữ Tây Ban Nha ('lo') nên phải xét là mơ hồ, không tính vào
    # unambiguous_ascii. Câu TBN thuần 'Lo siento' vẫn bị chặn vì thiếu tín
    # hiệu Việt (vi_func < 2 và không có ký tự Việt đặc trưng).
    "lo",
}

# Từ chức năng Việt không dấu nhưng trùng marker ngoại ngữ ASCII mạnh
# ('la' tiếng Pháp, 'de' tiếng Pháp/TBN). Không đủ tín hiệu Việt một mình,
# chỉ đóng góp vào ngưỡng ambiguous. Câu Pháp 'La conception ma permets...'
# có thể có >=3 token trong tập này nhưng thiếu từ mạnh Việt nên bị chặn.
_VI_AMBIGUOUS_FUNCTION_WORDS = {
    "la", "de", "ma", "le", "ta", "sa",
}

# Token Latin trùng marker ngoại ngữ nhưng có thể xuất hiện trong câu Việt
# kỹ thuật khi đứng sau tiền tố Việt cụ thể (xem _VI_TECH_COLLOCATION_PREFIX
# trong _measure). Không dùng để whitelist toàn cục.
_TECH_LATIN_MARKERS = {"sin", "cos", "tan", "log", "min", "max"}

# Marker ngoại ngữ phổ biến (Anh/Pháp/Tây Ban Nha) — tín hiệu câu ngoại ngữ.
_FOREIGN_MARKERS = {
    # English
    "the", "and", "is", "are", "was", "were", "this", "that", "these", "those",
    "what", "which", "who", "whom", "whose", "where", "when", "why", "how",
    "please", "thanks", "thank", "hello", "hi", "yes", "no", "not", "with",
    "from", "into", "about", "because", "however", "therefore", "would",
    "could", "should", "have", "has", "had", "will", "can", "may", "might",
    "your", "you", "they", "them", "their", "our", "its", "it", "we",
    # English content markers phổ biến (tính từ/động từ/danh từ nội dung)
    "very", "interesting", "fascinating", "think", "good", "works",
    "work", "well", "great", "question", "ready", "now", "explain",
    "concept",
    # French
    "le", "les", "des", "une", "un", "est", "sont", "pour", "dans", "avec",
    "sur", "pas", "plus", "mais", "donc", "comment", "pourquoi", "merci",
    "bonjour", "salut", "oui", "non", "je", "il", "elle", "nous",
    "vous", "ils", "elles", "etre", "avoir", "faire", "tout", "tres",
    "qui", "quoi", "qu", "ce", "cette", "ces", "mon", "ma", "mes",
    "ton", "ta", "tes", "son", "sa", "ses", "notre", "votre", "leur",
    "au", "aux", "par", "chez", "vers", "sans", "sous",
    "entre", "aussi", "bien", "toujours", "jamais", "rien", "alors", "ainsi",
    "que", "mecatronique", "mecatroniques", "bonsoir", "madame", "monsieur",
    "securite", "controle", "mecanique", "avancee", "et", "deja", "vu",
    "la", "de",
    # Spanish
    "el", "los", "las", "una", "es", "son", "para", "con", "por", "sin",
    "como", "porque", "gracias", "hola", "si", "yo", "nosotros",
    "vosotros", "ellos", "ellas", "ser", "estar", "hacer", "todo", "muy",
    "quien", "quienes", "cual", "cuales", "este", "esta", "estos",
    "estas", "ese", "esa", "esos", "esas", "aquel", "aquella", "mi", "mis",
    "tus", "sus", "nuestro", "nuestra", "vuestro", "vuestra", "del", "al",
    "lo", "se", "te", "me", "nos", "os", "le", "les", "hay",
    "estoy", "estamos", "estan", "mecatronica", "mecatronicas",
    "buenos", "buenas", "dias", "tardes", "noches", "senor", "senora",
}

# Ký tự gốc đặc trưng tiếng Việt (kể cả khi có tone): ă â đ ê ô ơ ư.
# Đây là tín hiệu mạnh, không xuất hiện trong Anh/Pháp/Tây Ban Nha.
_VI_SPECIFIC_BASE_CHARS = set("ăâđêôơưĂÂĐÊÔƠƯ")

# Combining marks đặc trưng Việt ở dạng NFD: circumflex (U+0302), breve (U+0306),
# horn (U+031B). Dùng để nhận diện base + combining mark sau khi normalize NFD.
_VI_SPECIFIC_COMBINING_MARKS = {"\u0302", "\u0306", "\u031b"}

# Ký tự có dấu Latin dùng chung (é/á/ó/... có thể là tiếng Việt hoặc ngoại ngữ).
_VI_DIACRITIC_CHARS = set(
    "ăâđêôơưĂÂĐÊÔƠƯ"
    "àáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩị"
    "òóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ"
    "ÀÁẢÃẠẰẮẲẴẶẦẤẨẪẬÈÉẺẼẸỀẾỂỄỆÌÍỈĨỊ"
    "ÒÓỎÕỌỒỐỔỖỘỜỚỞỠỢÙÚỦŨỤỪỨỬỮỰỲÝỶỸỴ"
)


def _strip_ignored(text: str) -> str:
    """Loại email/URL/mã phòng/số khỏi phép đo."""
    text = _URL_RE.sub(" ", text)
    text = _EMAIL_RE.sub(" ", text)
    text = _ROOM_CODE_RE.sub(" ", text)
    text = _NUMBER_RE.sub(" ", text)
    return text


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[^\W\d_]+(?:['\-][^\W\d_]+)*", text, re.UNICODE)


def _fold_token(token: str) -> str:
    """Chuẩn hóa token để so marker ngoại ngữ: NFD, bỏ combining marks, đ->d."""
    decomposed = unicodedata.normalize("NFD", token)
    without_marks = "".join(
        ch for ch in decomposed if not unicodedata.combining(ch)
    )
    return without_marks.replace("đ", "d").replace("Đ", "D").lower()


def _has_foreign_script(text: str) -> str | None:
    for ch in text:
        if ch.isalpha():
            name = _script_of(ch)
            if name:
                return name
    return None


def _has_vietnamese_diacritic(text: str) -> bool:
    for ch in text:
        if ch in _VI_DIACRITIC_CHARS:
            return True
    return False


def _has_vietnamese_specific_char(text: str) -> bool:
    """Có ký tự gốc đặc trưng Việt (ă/â/đ/ê/ô/ơ/ư) kể cả khi mang tone.

    Kiểm tra trên cả dạng NFC và NFD: sau NFD, các ký tự như 'ữ' tách thành
    'u' + combining horn + combining tilde, nên phải nhận diện base + combining
    horn/breve/circumflex thay vì chỉ so khớp ký tự đã hợp nhất.
    """
    for ch in text:
        if ch in _VI_SPECIFIC_BASE_CHARS:
            return True
    decomposed = unicodedata.normalize("NFD", text)
    for i, ch in enumerate(decomposed):
        if ch not in "aeiouyAEIOUY":
            continue
        # Xét các combining mark đi kèm ngay sau nguyên âm gốc.
        j = i + 1
        while j < len(decomposed) and unicodedata.combining(decomposed[j]):
            mark = decomposed[j]
            if mark in _VI_SPECIFIC_COMBINING_MARKS:
                return True
            j += 1
    return False


_SHORT_VI_AFFIRMATIONS = frozenset({"có", "dạ"})


def _has_standalone_foreign_sentence(text: str) -> bool:
    """Phát hiện câu/đoạn độc lập rõ ràng là ngoại ngữ trong full answer.

    Chỉ trả True khi một câu riêng (tách bởi . ! ? ; hoặc xuống dòng) có
    >= 1 foreign marker ASCII rõ (không phải acronym kỹ thuật, không phải
    từ chức năng Việt) và câu đó không có tín hiệu Việt đủ mạnh. Dùng để
    chặn segment ngoại ngữ độc lập lọt qua full-answer guard khi câu Việt
    dài che ratio/diacritics.
    """
    if not text:
        return False
    # Tách câu theo dấu câu (gồm dấu phẩy) và xuống dòng.
    sentences = re.split(r"[.!?,;.\n]+", text)
    for sentence in sentences:
        s = sentence.strip()
        if not s:
            continue
        # Bỏ qua câu không có chữ cái.
        if not any(ch.isalpha() for ch in s):
            continue
        # Bỏ qua câu có script ngoại ngữ (đã bị chặn ở bước 1).
        if _has_foreign_script(s):
            continue
        measured_s = _strip_ignored(s)
        tokens_s = _tokenize(measured_s)
        if not tokens_s:
            continue
        folded_s = [_fold_token(t) for t in tokens_s]
        vi_func_s = sum(1 for t in folded_s if t in _VI_FUNCTION_WORDS)
        vi_func_strong_s = sum(
            1 for raw_t, t in zip(tokens_s, folded_s)
            if t in _VI_FUNCTION_WORDS
            and not (t in _FOREIGN_MARKERS
                     and not _has_vietnamese_diacritic(raw_t))
        )
        vi_func_amb_s = sum(
            1 for t in folded_s
            if t in _VI_AMBIGUOUS_FUNCTION_WORDS
            or (t in _FOREIGN_MARKERS and t in _VI_FUNCTION_WORDS)
        )
        vi_func_total_s = vi_func_strong_s + vi_func_amb_s
        has_vi_specific_s = _has_vietnamese_specific_char(measured_s)
        # Cho phép câu Việt không dấu khi có >=1 từ chức năng Việt mạnh
        # (vd 'vao' trong 'hay them no vao danh sach') VÀ tổng >=3 từ
        # chức năng (mạnh + mơ hồ). Câu Pháp 'La conception ma permets
        # de reduire le frottement' chỉ có ambiguous (la/de/ma/le) và
        # thiếu từ mạnh VI nên bị reject.
        if not has_vi_specific_s and vi_func_strong_s >= 1 and vi_func_total_s >= 3:
            continue
        # Đếm foreign marker ASCII rõ (không phải acronym, không phải từ
        # chức năng Việt, raw không có dấu tiếng Việt).
        # Ngoại lệ hẹp: cụm kỹ thuật Việt 'ma sát' (token 'ma' không dấu +
        # 'sát' có dấu Việt, folded 'sat') là collocation tiếng Việt, không
        # phải French 'ma'. Không miễn trừ 'ma' toàn cục.
        ascii_foreign = 0
        for i, (raw, t) in enumerate(zip(tokens_s, folded_s)):
            if t not in _FOREIGN_MARKERS:
                continue
            if raw.isupper() and t in _APPROVED_ACRONYMS:
                continue
            if _has_vietnamese_diacritic(raw):
                continue
            if t in _VI_FUNCTION_WORDS:
                continue
            if (
                t == "ma"
                and i + 1 < len(tokens_s)
                and folded_s[i + 1] == "sat"
                and _has_vietnamese_diacritic(tokens_s[i + 1])
            ):
                continue
            ascii_foreign += 1
        # Marker mơ hồ (vừa foreign marker vừa từ chức năng Việt, ví dụ
        # 'lo') vẫn có thể là foreign nếu mệnh đề không có tín hiệu Việt.
        ambiguous = 0
        for i, (raw, t) in enumerate(zip(tokens_s, folded_s)):
            if t in _FOREIGN_MARKERS and t in _VI_FUNCTION_WORDS:
                if raw.isupper() and t in _APPROVED_ACRONYMS:
                    continue
                if _has_vietnamese_diacritic(raw):
                    continue
                # Collocation tiếng Việt 'ma sát': 'ma' nằm trong
                # _VI_FUNCTION_WORDS nhưng token kế có dấu Việt -> không
                # tính là foreign marker mơ hồ.
                if t == 'ma' and i + 1 < len(tokens_s) and folded_s[i + 1] == 'sat' and _has_vietnamese_diacritic(tokens_s[i + 1]):
                    continue
                if not has_vi_specific_s and vi_func_s < 2:
                    ambiguous += 1
        if ascii_foreign + ambiguous < 1:
            continue
        # Câu có tín hiệu Việt mạnh (>=2 từ chức năng Việt hoặc ký tự Việt
        # đặc trưng) thì coi là câu Việt kỹ thuật, không reject.
        if has_vi_specific_s or vi_func_s >= 2:
            continue
        # Câu có >=1 foreign marker rõ và không có tín hiệu Việt đủ mạnh
        # được coi là câu ngoại ngữ độc lập.
        return True
    return False


def validate_vietnamese_text(text: str) -> LanguageDecision:
    """Kiểm tra text có phải tiếng Việt hợp lệ để xử lý/phát hay không."""
    if text is None:
        return LanguageDecision(False, "empty_text")
    if not isinstance(text, str):
        return LanguageDecision(False, "not_a_string")

    stripped = text.strip()
    if not stripped:
        return LanguageDecision(False, "empty_text")

    # 1) Chặn script ngoại ngữ ở mức ký tự.
    script = _has_foreign_script(stripped)
    if script:
        return LanguageDecision(False, f"foreign_script:{script}")

    # 1a) Ngoại lệ hẹp: chuỗi chỉ gồm tên kỹ thuật đã biết.
    if _is_technical_name_list(stripped):
        return LanguageDecision(True, 'technical_name_list')

    # 1b) Ngoại lệ hẹp: hai token Việt tự nhiên ngắn (có/không dấu kết câu,
    # whitespace/case) khi toàn bộ text chỉ gồm đúng token đó. Không nới
    # ngưỡng chung, không chấp nhận foreign one-word.
    _short_vi = stripped.strip(" \t\r\n.!?,;:\"'\u201c\u201d\u2018\u2019")
    if _short_vi.lower() in _SHORT_VI_AFFIRMATIONS:
        return LanguageDecision(True, "vietnamese_short_affirmation")

    # 2) Loại token được duyệt khỏi phép đo.
    measured = _strip_ignored(stripped)
    tokens = _tokenize(measured)
    if not tokens:
        # Chỉ có email/URL/mã/số — không đủ để coi là câu Việt.
        return LanguageDecision(False, "no_measurable_tokens")

    lowered = [t.lower() for t in tokens]
    folded = [_fold_token(t) for t in tokens]
    approved = sum(1 for t in lowered if t in _APPROVED_ACRONYMS)
    # vi_func tính trên folded tokens để nhận cả câu Việt có dấu.
    vi_func = sum(1 for t in folded if t in _VI_FUNCTION_WORDS)
    # Token gốc có ký tự đặc trưng Việt (ă/â/đ/ê/ô/ơ/ư) hoặc có dấu Latin
    # (é/á/à/... dùng chung) không được coi là foreign marker, kể cả khi fold
    # trùng marker ngoại ngữ (vd 'môn' -> 'mon', 'dù' -> 'du', 'mẹ' -> 'me',
    # 'sẽ' -> 'se'). Chỉ token ASCII thuần mới là bằng chứng foreign.
    # Ngoài ra, token có dấu Latin dùng chung (é/á/à/...) cũng không tự là
    # bằng chứng foreign: câu Pháp/TBN vẫn bị chặn nhờ marker ASCII/script
    # và ngưỡng tín hiệu, không dựa vào dấu đơn lẻ.
    # Marker ngoại ngữ rõ ràng (không trùng từ chức năng Việt) được tách thành
    # ASCII (raw không dấu) và accented (raw có dấu). Chỉ ASCII mới là bằng
    # chứng foreign độc lập; accented bị discount khi câu có tín hiệu Việt.
    has_diacritic = _has_vietnamese_diacritic(measured)
    has_vi_specific = _has_vietnamese_specific_char(measured)
    # Vietnamese function-word signal phải có >=2 token khác biệt nhưng KHÔNG
    # tính các token ambiguous trùng marker ngoại ngữ (vd 'lo' TBN) để câu
    # TBN thuần 'Lo siento, no entiendo' không tự nhận là Việt.
    vi_func_strong = sum(
        1 for raw, t in zip(tokens, folded)
        if t in _VI_FUNCTION_WORDS
        and not (t in _FOREIGN_MARKERS and not _has_vietnamese_diacritic(raw))
    )
    measurable = max(1, len(lowered) - approved)
    foreign_flags = [
        (t in _FOREIGN_MARKERS)
        and not (raw.isupper() and t in _APPROVED_ACRONYMS)
        for raw, t in zip(tokens, folded)
    ]
    # Phân loại marker ngoại ngữ (đã fold) không trùng từ chức năng Việt:
    # - unambiguous_ascii: raw token không có dấu tiếng Việt -> bằng chứng foreign.
    # - unambiguous_accented: raw token có dấu (vd 'déjà', 'sécurité') -> có thể
    #   là va chạm với từ Việt có dấu (dù/mẹ/lệ/má/môn/dữ...).
    # Marker mơ hồ (đồng thời là từ chức năng Việt) không tính vào foreign.
    # Collocation kỹ thuật Việt dùng token Latin trùng marker ngoại ngữ:
    # 'thước sin' / 'góc sin' / 'độ sin' (metrology, trig). Chỉ miễn trừ khi
    # câu đã có tín hiệu Việt và token đứng ngay sau 'thuoc'/'goc'/'do' (đã
    # fold). Không whitelist 'sin' toàn cục; câu TBN thuần không có 3 token
    # Việt kia nên vẫn bị chặn.
    _VI_TECH_COLLOCATION_PREFIX = {"thuoc", "goc", "do"}
    has_vi_signal = has_diacritic or has_vi_specific
    unambiguous_ascii = 0
    unambiguous_accented = 0
    ambiguous_foreign = 0
    for idx, (raw, t, is_foreign) in enumerate(zip(tokens, folded, foreign_flags)):
        if not is_foreign:
            continue
        if t in _VI_FUNCTION_WORDS:
            if not _has_vietnamese_diacritic(raw):
                # Token ambiguous (đồng thời từ chức năng Việt + marker ngoại
                # ngữ). Không tính foreign nếu câu có đủ tín hiệu Việt mạnh.
                if vi_func_strong >= 2 or has_vi_specific:
                    continue
                ambiguous_foreign += 1
            continue
        # ponytail: không cần — 'lo' đã ở _VI_FUNCTION_WORDS nên nhánh trên
        # bao phủ; câu Spanish-only thiếu vi_func/has_vi_specific vẫn bị chặn.
        if _has_vietnamese_diacritic(raw):
            unambiguous_accented += 1
            continue
        if (
            has_vi_signal
            and t in _TECH_LATIN_MARKERS
            and idx > 0
            and folded[idx - 1] in _VI_TECH_COLLOCATION_PREFIX
        ):
            continue
        unambiguous_ascii += 1
    if unambiguous_ascii > 0:
        # Có bằng chứng ASCII rõ ràng: cộng cả accented (mixed 'déjà vu' >= 2)
        # và marker mơ hồ trùng từ chức năng Việt (mixed 'the ... is').
        # ponytail: STT có thể biến "ca" thành "ta"; "sẽ" không là
        # marker thứ hai, còn ASCII "is" vẫn chặn câu ngoại ngữ xen vào.
        foreign = unambiguous_ascii + unambiguous_accented + ambiguous_foreign
    elif unambiguous_accented > 0:
        # Chỉ có accented collision: nếu câu có tín hiệu Việt thì discount hết
        # (dù/mẹ/lệ/má/môn/dữ...); nếu không có tín hiệu Việt thì giữ để câu
        # Pháp thuần vẫn bị reject.
        if vi_func_strong >= 1 or has_vi_specific:
            foreign = 0
        else:
            foreign = unambiguous_accented + ambiguous_foreign
    elif ambiguous_foreign > 0:
        # Chỉ có ambiguous marker (vd 'lo' TBN). Cần tín hiệu Việt rõ để miễn;
        # nếu không thì tính là ngoại ngữ (câu TBN thuần).
        if vi_func_strong >= 1 or has_vi_specific:
            foreign = 0
        else:
            foreign = ambiguous_foreign
    else:
        foreign = 0

    # 2b) Guard câu/đoạn độc lập: nếu full answer chứa một câu riêng có
    #     foreign_language_markers rõ (ASCII, không phải acronym kỹ thuật,
    #     không phải tên riêng/thuật ngữ trong câu Việt) thì reject toàn bộ
    #     trước khi cho phép prevalidated segments. Tránh trường hợp câu Việt
    #     dài che ratio/diacritics khiến segment ngoại ngữ độc lập lọt qua.
    #     Không áp dụng cho câu Việt ngắn thiếu signal ('Có.', 'Dạ.'),
    #     acronym PLC/CNC/AIoT, tên riêng và thuật ngữ kỹ thuật trong câu Việt.
    if _has_standalone_foreign_sentence(stripped):
        return LanguageDecision(False, "foreign_language_markers")

    # 3) Marker ngoại ngữ rõ ràng: chặn khi marker chiếm tỷ lệ đáng kể
    #    hoặc khi không có tín hiệu tiếng Việt nào khác.
    #    Ngoại lệ: câu trả lời tiếng Việt có dấu Việt đặc trưng và đủ từ chức
    #    năng Việt (>=3) được coi là câu Việt hợp lệ, kể cả khi có tên riêng
    #    hoặc token trùng marker ngoại ngữ (vd 'Nguyễn Kỳ Vĩ', 'Khoa Cơ khí').
    if foreign > 0:
        foreign_ratio = foreign / measurable
        # Guard cho câu tiếng Việt kỹ thuật: nhiều acronym/thuật ngữ Latin
        # (PLC/SCADA/HMI/robot/sensor/actuator/controller...) trùng marker
        # ngoại ngữ nhưng câu vẫn là tiếng Việt hợp lệ. Chỉ áp dụng khi câu
        # có tín hiệu Việt rõ (từ chức năng Việt hoặc ký tự Việt đặc trưng)
        # và không có bằng chứng ASCII foreign độc lập (unambiguous_ascii).
        # Cho phép >=3 từ chức năng Việt mơ hồ trong cùng mệnh đề khi câu
        # không dấu (vd 'hay them no vao danh sach'). Không miễn trừ marker
        # toàn cục: unambiguous_ascii vẫn phải == 0.
        vi_ambiguous = sum(
            1 for raw, t in zip(tokens, folded)
            if t in _VI_AMBIGUOUS_FUNCTION_WORDS
            or (t in _FOREIGN_MARKERS and t in _VI_FUNCTION_WORDS
                and not _has_vietnamese_diacritic(raw))
        )
        vi_func_total = vi_func_strong + vi_ambiguous
        technical_vi = (
            unambiguous_ascii == 0
            and (
                has_vi_specific
                or vi_func_strong >= 2
                or (vi_func_strong >= 1 and vi_func_total >= 3)
            )
        )
        if technical_vi:
            return LanguageDecision(True, "vietnamese_technical_terms")
        if foreign_ratio >= 0.25 or foreign >= 2:
            return LanguageDecision(False, "foreign_language_markers")
        elif vi_func == 0 and not has_vi_specific:
            return LanguageDecision(False, "foreign_language_markers")
        elif vi_func < 2 and not has_vi_specific:
            return LanguageDecision(False, "foreign_language_markers")

    # 4) Ký tự gốc đặc trưng Việt (ă/â/đ/ê/ô/ơ/ư) là tín hiệu mạnh -> chấp nhận.
    if has_vi_specific:
        return LanguageDecision(True, "vietnamese_diacritics")

    # 5) Chỉ có dấu Latin dùng chung (é/á/...): fail-closed, cần >= 2 từ chức năng Việt.
    if has_diacritic:
        if vi_func >= 2:
            return LanguageDecision(True, "vietnamese_diacritics")
        return LanguageDecision(False, "insufficient_vietnamese_signal")

    # 6) Không dấu: cần tín hiệu từ chức năng Việt.
    if vi_func > 0:
        return LanguageDecision(True, "vietnamese_function_words")

    # 6) Không dấu, không từ chức năng, không dấu Việt -> không đủ tin cậy.
    return LanguageDecision(False, "insufficient_vietnamese_signal")


def validate_output_text(text: str) -> LanguageDecision:
    """Kiểm tra output đầu ra: chỉ chặn script ngoại ngữ (CJK, Cyrillic, Ả Rập, Thái...).

    Không chặn từ tiếng Anh hoặc thuật ngữ chuyên ngành Latin trong câu trả lời.
    """
    if text is None:
        return LanguageDecision(False, "empty_text")
    if not isinstance(text, str):
        return LanguageDecision(False, "not_a_string")

    stripped = text.strip()
    if not stripped:
        return LanguageDecision(False, "empty_text")

    script = _has_foreign_script(stripped)
    if script:
        return LanguageDecision(False, f"foreign_script:{script}")

    return LanguageDecision(True, "ok_output_script_only")


__all__ = [
    "LanguageDecision",
    "INPUT_LANGUAGE_FALLBACK",
    "OUTPUT_LANGUAGE_FALLBACK",
    "validate_vietnamese_text",
    "validate_output_text",
]
