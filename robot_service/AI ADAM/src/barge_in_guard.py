"""Pure-Python anti-self-echo guard and audio-input envelope parser for Voice Barge-in.

Design rules (per architecture review):
  - Matches contiguous n-grams (length >= 3) after Vietnamese accent folding ONLY
    against TTS segments that actually received a `playing` ACK within `ttl_s` (4 s).
  - Stop-command whitelist ("dừng lại", "thôi", "im", ...) is ALWAYS accepted.
  - Short user questions that repeat a few words + add new intent are ACCEPTED.
  - Verbatim substrings of ADAM's currently playing TTS are REJECTED as self-echo,
    with an explicit defined post-echo recovery prompt.
"""

from __future__ import annotations

import base64
from collections import deque
import json
import re
import time
import unicodedata
from typing import Any, Callable, Optional


STOP_COMMAND_WHITELIST: frozenset[str] = frozenset({
    "dung",
    "dung lai",
    "dung noi",
    "thoi",
    "thoi du roi",
    "du roi",
    "im",
    "im di",
    "im lang",
    "ngung",
    "ngung lai",
    "khoan",
    "khoan da",
    "tam dung",
    "stop",
})

POST_ECHO_RECOVERY_PROMPT = "Dạ em xin phép nói tiếp nhé ạ."


def fold_vietnamese_tokens(text: str) -> list[str]:
    """Normalize Vietnamese text into lowercase ASCII alphanumeric tokens."""
    if not text:
        return []
    text = text.replace("đ", "d").replace("Đ", "d")
    norm = unicodedata.normalize("NFD", text.lower())
    stripped = "".join(ch for ch in norm if unicodedata.category(ch) != "Mn")
    cleaned = re.sub(r"[^a-z0-9\s]", " ", stripped)
    return [tok for tok in cleaned.split() if tok]


def _longest_contiguous_match(query_tokens: list[str], ref_tokens: list[str]) -> int:
    """Return length of the longest contiguous subsequence of `query_tokens` in `ref_tokens`."""
    if not query_tokens or not ref_tokens:
        return 0
    best = 0
    q_len = len(query_tokens)
    r_len = len(ref_tokens)
    # Build inverted index on ref_tokens for fast O(q * occurrences) matching
    positions: dict[str, list[int]] = {}
    for idx, tok in enumerate(ref_tokens):
        positions.setdefault(tok, []).append(idx)

    for qi, tok in enumerate(query_tokens):
        for ri in positions.get(tok, ()):
            k = 0
            while qi + k < q_len and ri + k < r_len and query_tokens[qi + k] == ref_tokens[ri + k]:
                k += 1
            if k > best:
                best = k
    return best


class SelfEchoGuard:
    """Contiguous n-gram self-echo filter scoped to recent `playing`-ACKed TTS segments."""

    def __init__(
        self,
        *,
        ttl_s: float = 4.0,
        min_ngram: int = 3,
        verbatim_ratio: float = 0.85,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ttl_s = float(ttl_s)
        self.min_ngram = int(min_ngram)
        self.verbatim_ratio = float(verbatim_ratio)
        self._clock = clock
        # Each entry: (ts_mono, message_id, turn_id, tokens)
        self._playing_segments: deque[tuple[float, str, str, list[str]]] = deque(maxlen=32)

    def record_playing_segment(self, message_id: str, text: str, turn_id: str = "") -> None:
        """Record a TTS segment text ONLY once Pi 5 ACKs status='playing'."""
        tokens = fold_vietnamese_tokens(text)
        if not tokens:
            return
        self._playing_segments.append((self._clock(), str(message_id), str(turn_id), tokens))

    def clear(self) -> None:
        self._playing_segments.clear()

    def _prune(self) -> None:
        now = self._clock()
        while self._playing_segments and (now - self._playing_segments[0][0]) > self.ttl_s:
            self._playing_segments.popleft()

    def is_self_echo(self, stt_text: str) -> tuple[bool, str]:
        """Classify whether `stt_text` is a verbatim self-echo of recently playing TTS.

        Returns `(is_echo, reason)`.
        """
        self._prune()
        q_tokens = fold_vietnamese_tokens(stt_text)
        if not q_tokens:
            return False, "empty"

        joined = " ".join(q_tokens)
        if joined in STOP_COMMAND_WHITELIST:
            return False, "stop_command_whitelist"

        if len(q_tokens) < self.min_ngram:
            return False, "below_min_ngram"

        if not self._playing_segments:
            return False, "no_recent_playing_segments"

        best_match = 0
        for _ts, _mid, _tid, ref_tokens in self._playing_segments:
            m = _longest_contiguous_match(q_tokens, ref_tokens)
            if m > best_match:
                best_match = m

        ratio = best_match / float(len(q_tokens))
        if best_match >= self.min_ngram and ratio >= self.verbatim_ratio:
            return True, f"verbatim_echo(match={best_match}/{len(q_tokens)})"

        return False, f"accepted(match={best_match}/{len(q_tokens)})"

    def post_echo_action(self, stt_text: str) -> dict[str, Any]:
        """Evaluate STT and return explicit action: 'accept' or 'echo_recover'."""
        is_echo, reason = self.is_self_echo(stt_text)
        if is_echo:
            return {
                "action": "echo_recover",
                "reason": reason,
                "recovery_prompt": POST_ECHO_RECOVERY_PROMPT,
            }
        return {
            "action": "accept",
            "reason": reason,
            "recovery_prompt": "",
        }


def parse_audio_input_payload(raw_payload: bytes) -> tuple[bytes, Optional[dict[str, Any]]]:
    """Parse robot/audio/input payload (supports JSON envelope and legacy raw WAV)."""
    if not raw_payload:
        return b"", None
    stripped = raw_payload.lstrip()
    if stripped.startswith(b"{"):
        try:
            data = json.loads(stripped.decode("utf-8"))
            if isinstance(data, dict) and isinstance(data.get("wav_b64"), str):
                wav_bytes = base64.b64decode(data["wav_b64"], validate=True)
                meta: dict[str, Any] = {}
                if data.get("turn_id"):
                    meta["turn_id"] = str(data["turn_id"])
                if isinstance(data.get("barge_in"), dict):
                    meta["barge_in"] = dict(data["barge_in"])
                return wav_bytes, meta
        except Exception:
            pass
    return raw_payload, None
