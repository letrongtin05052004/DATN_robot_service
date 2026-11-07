"""Chính sách ngôn ngữ voice-only cho robot Adam (B1).

Hai phần:
1. canonicalize_display — alias mỏng của helper thật
   ``src.speech_terms.canonicalize_display_terms``. KHÔNG tự chế lexicon;
   KHÔNG uppercase đại từ tiếng Việt như "ai" ("ai cũng", "anh/chị"...).
2. rewrite_voice_only_requests — thay HẸP cấp câu yêu cầu gõ/nhập/viết.
"""

from __future__ import annotations

import re

from src.speech_terms import canonicalize_display_terms

__all__ = [
    "canonicalize_display",
    "rewrite_voice_only_requests",
]


def canonicalize_display(text: str) -> str:
    """Alias của helper thật ``src.speech_terms.canonicalize_display_terms``."""
    if not text:
        return text
    return canonicalize_display_terms(text)


# Cụm mở đầu yêu cầu gõ/nhập TÍCH CỰC.
_ACTION = r"(?:gõ|nhập|viết)"
# Từ có thể chen giữa action và đối tượng.
_MAYBE_LAI = r"(?:\s+lại)?"
# Đối tượng thuật ngữ.
_OBJ = r"(?:thuật ngữ|từ|tên)"
# Đích nhập liệu.
_DEST = r"(?:\s+vào\s+(?:khung\s+chat|ô\s+chat|chat))?"

# Khớp một CÂU yêu cầu gõ/nhập thuật ngữ (không nuốt các câu khác).
# Alt: action + "vào" + "giúp Adam/em/mình" (không cần _OBJ) — vẫn strict bounds.
_POSITIVE_TYPE = re.compile(
    r"(?:anh/chị|bạn|em|mình|vui lòng|hãy|xin)?\s*"
    + _ACTION
    + _MAYBE_LAI
    + r"(?:\s*(?:" + _OBJ + r")"
    + _DEST
    + r"\s*(?:giúp\s+(?:em|adam|mình|bạn))?"
    + r"|\s+vào\s+giúp\s+(?:adam|em|mình))",
    re.IGNORECASE,
)

# "gõ lệnh" là ngữ cảnh lập trình hợp lệ → bảo toàn.
_CODE_COMMAND = re.compile(r"gõ\s+(?:câu\s+|dòng\s+|đúng\s+)?lệnh\b", re.IGNORECASE)

# Phủ định ngay trước action → không rewrite.
_NEGATION = re.compile(
    r"(?:không\s+(?:cần|phải|được)?\s*|đừng\s+|chẳng\s+|ko\s+|k\s+|khỏi\s+)$",
    re.IGNORECASE,
)

_SPOKEN = "nói lại hoặc đánh vần thuật ngữ bằng giọng nói"

# Mệnh đề thay thế HẸP: "hoặc gõ vào," / "hoặc gõ vào." — nhiều video quan sát
# được câu này không có "giúp". Chỉ thay cụm này, giữ nguyên phần còn lại.
_OR_TYPE_FRAGMENT = re.compile(
    r"\s*hoặc\s+gõ\s+vào\s*([,.])?",
    re.IGNORECASE,
)


def rewrite_voice_only_requests(text: str) -> str:
    """Thay HẸP mệnh đề yêu cầu gõ/nhập thuật ngữ bằng nói lại/đánh vần.

    Bảo toàn: phủ định ("không cần gõ"), "gõ lệnh" lập trình, mọi mệnh đề
    không liên quan, và nội dung kỹ thuật xung quanh.
    """
    if not text or "gõ" not in text.lower() and "nhập" not in text.lower() and "viết" not in text.lower():
        return text

    def _sub(match: "re.Match[str]") -> str:
        before = text[max(0, match.start() - 24):match.start()]
        if _NEGATION.search(before):
            return match.group(0)
        if _CODE_COMMAND.search(text[match.start():match.end() + 8]):
            return match.group(0)
        return _SPOKEN

    result = _POSITIVE_TYPE.sub(_sub, text)

    def _frag_sub(match: "re.Match[str]") -> str:
        punct = match.group(1)
        tail = punct if punct else ","
        return tail

    # Chỉ thay cụm "hoặc gõ vào," khi KHÔNG nằm trong "gõ lệnh" và không bị phủ định.
    if _CODE_COMMAND.search(result):
        pass
    else:
        result = _OR_TYPE_FRAGMENT.sub(_frag_sub, result)

    return result


def canonicalize_robot_text(text: str) -> str:
    """Rewrite voice-only rồi canonicalize display."""
    return canonicalize_display(rewrite_voice_only_requests(text))
