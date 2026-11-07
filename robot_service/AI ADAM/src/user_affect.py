"""User affect policy, stabilization and TTS prosody mapping."""

from __future__ import annotations

from dataclasses import dataclass
import threading
import time
from typing import Optional


CANONICAL_AFFECTS = (
    "neutral",
    "happy",
    "sad",
    "angry",
    "surprise",
    "fear",
    "disgust",
)

AFFECT_ALIASES = {
    "happy": "happy",
    "joy": "happy",
    "joyful": "happy",
    "pleased": "happy",
    "smiling": "happy",
    "smile": "happy",
    "sad": "sad",
    "sorrow": "sad",
    "unhappy": "sad",
    "crying": "sad",
    "depressed": "sad",
    "grief": "sad",
    "angry": "angry",
    "anger": "angry",
    "mad": "angry",
    "furious": "angry",
    "annoyed": "angry",
    "surprise": "surprise",
    "surprised": "surprise",
    "astonished": "surprise",
    "shocked": "surprise",
    "fear": "fear",
    "scared": "fear",
    "fearful": "fear",
    "frightened": "fear",
    "disgust": "disgust",
    "disgusted": "disgust",
    "neutral": "neutral",
    "calm": "neutral",
    "normal": "neutral",
}

AFFECT_TO_VIETNAMESE = {
    "happy": "vui vẻ",
    "sad": "hơi buồn",
    "angry": "khó chịu",
    "surprise": "ngạc nhiên",
    "fear": "sợ hãi",
    "disgust": "khó chịu",
    "neutral": "bình thường",
}


@dataclass(frozen=True)
class VoiceStyle:
    rate: str
    pitch: str
    volume: str = "+0%"


NEUTRAL_VOLUME = "+0%"

# ponytail: bounded prosody rate [-18,+16]%, pitch [-10,+22]Hz (V2 ceiling);
# upgrade only with provider support + listening checks.
_CLAMP_MAX_CHARS = 32


_NEUTRAL_STYLE = VoiceStyle(rate="+0%", pitch="+0Hz", volume=NEUTRAL_VOLUME)


def clamp_voice_style(rate: Optional[str], pitch: Optional[str]) -> VoiceStyle:
    """Clamp custom rate/pitch; invalid type/unit/syntax falls back to neutral."""
    clamped = []
    for raw, unit, lower, upper in ((rate, "%", -18, 16), (pitch, "Hz", -10, 22)):
        text = raw.strip() if isinstance(raw, str) else ""
        if len(text) > _CLAMP_MAX_CHARS or not text.endswith(unit):
            return _NEUTRAL_STYLE
        body = text[: -len(unit)]
        sign = "-" if body[:1] == "-" else "+"
        digits = body[1:] if body[:1] in ("+", "-") else body
        if not digits or not digits.isascii() or not digits.isdigit():
            return _NEUTRAL_STYLE
        clamped.append(f"{max(lower, min(upper, int(sign + digits))):+d}{unit}")
    return VoiceStyle(rate=clamped[0], pitch=clamped[1], volume=NEUTRAL_VOLUME)


VOICE_STYLES = {
    "happy": VoiceStyle(rate="+16%", pitch="+12Hz", volume=NEUTRAL_VOLUME),
    "sad": VoiceStyle(rate="-18%", pitch="-10Hz", volume=NEUTRAL_VOLUME),
    "angry": VoiceStyle(rate="-6%", pitch="-3Hz", volume=NEUTRAL_VOLUME),
    "disgust": VoiceStyle(rate="-6%", pitch="-3Hz", volume=NEUTRAL_VOLUME),
    "surprise": VoiceStyle(rate="+4%", pitch="+22Hz", volume=NEUTRAL_VOLUME),
    "fear": VoiceStyle(rate="-5%", pitch="-2Hz", volume=NEUTRAL_VOLUME),
    "neutral": VoiceStyle(rate="+0%", pitch="+0Hz", volume=NEUTRAL_VOLUME),
}

# Profile giọng Edge-TTS thân thiện, có giới hạn nghiêm ngặt tương ứng cả 27 emotion
# Legacy alias map: 14 tên cũ -> canonical target (theo REQUEST.md).
# Chỉ dùng để canonicalize ở biên parser; không có slot usage/autonomous riêng.
LEGACY_EMOTION_ALIASES = {
    "DEFAULT": "NORMAL",
    "DELIGHTED": "CELEBRATING",
    "APPROVING": "GRATEFUL",
    "INSPIRED": "HOPEFUL",
    "AMUSED": "PLAYFUL",
    "IMPRESSED": "ENTHUSIASTIC",
    "REFLECTIVE": "RELIEVED",
    "SUPPORTIVE": "REASSURING",
    "POLITE": "REASSURING",
    "COMPASSIONATE": "EMPATHETIC",
    "APOLOGETIC": "SAD",
    "INTERESTED": "ATTENTIVE",
    "PROUD": "DETERMINED",
    "CONFIDENT": "ENCOURAGING",
}


EMOTION_VOICE_STYLES = {
    "NORMAL": VoiceStyle(rate="+0%", pitch="+0Hz", volume=NEUTRAL_VOLUME),
    "THINKING": VoiceStyle(rate="-3%", pitch="-1Hz", volume=NEUTRAL_VOLUME),
    "FOCUSED": VoiceStyle(rate="-2%", pitch="+0Hz", volume=NEUTRAL_VOLUME),
    "ATTENTIVE": VoiceStyle(rate="+1%", pitch="+1Hz", volume=NEUTRAL_VOLUME),
    "EXPLAINING": VoiceStyle(rate="+0%", pitch="+0Hz", volume=NEUTRAL_VOLUME),
    "SCRUTINIZING": VoiceStyle(rate="-3%", pitch="-1Hz", volume=NEUTRAL_VOLUME),
    "SLEEPY": VoiceStyle(rate="-8%", pitch="-3Hz", volume=NEUTRAL_VOLUME),
    "WELCOMING": VoiceStyle(rate="+4%", pitch="+2Hz", volume=NEUTRAL_VOLUME),
    "HAPPY": VoiceStyle(rate="+16%", pitch="+12Hz", volume=NEUTRAL_VOLUME),
    "BIG_SMILE": VoiceStyle(rate="+16%", pitch="+12Hz", volume=NEUTRAL_VOLUME),
    "ENCOURAGING": VoiceStyle(rate="+4%", pitch="+2Hz", volume=NEUTRAL_VOLUME),
    "CELEBRATING": VoiceStyle(rate="+16%", pitch="+12Hz", volume=NEUTRAL_VOLUME),
    "WINKING": VoiceStyle(rate="+4%", pitch="+2Hz", volume=NEUTRAL_VOLUME),
    "SURPRISED": VoiceStyle(rate="+4%", pitch="+22Hz", volume=NEUTRAL_VOLUME),
    "EMPATHETIC": VoiceStyle(rate="-7%", pitch="-2Hz", volume=NEUTRAL_VOLUME),
    "REASSURING": VoiceStyle(rate="-5%", pitch="-1Hz", volume=NEUTRAL_VOLUME),
    "SAD": VoiceStyle(rate="-18%", pitch="-10Hz", volume=NEUTRAL_VOLUME),
    "CURIOUS": VoiceStyle(rate="+3%", pitch="+2Hz", volume=NEUTRAL_VOLUME),
    "SPEECHLESS": VoiceStyle(rate="-6%", pitch="-2Hz", volume=NEUTRAL_VOLUME),
    "SWEATING": VoiceStyle(rate="-5%", pitch="-1Hz", volume=NEUTRAL_VOLUME),
    "REFUSING": VoiceStyle(rate="-4%", pitch="-1Hz", volume=NEUTRAL_VOLUME),
    "CRYING": VoiceStyle(rate="-8%", pitch="-2Hz", volume=NEUTRAL_VOLUME),
    "ANGRY": VoiceStyle(rate="-5%", pitch="-2Hz", volume=NEUTRAL_VOLUME),
    "SUPER_ANGRY": VoiceStyle(rate="-6%", pitch="-3Hz", volume=NEUTRAL_VOLUME),
    "EYE_ROLL": VoiceStyle(rate="-4%", pitch="-1Hz", volume=NEUTRAL_VOLUME),
    "DIZZY": VoiceStyle(rate="-6%", pitch="-2Hz", volume=NEUTRAL_VOLUME),
    # 23 Blend emotions
    # Positive (8)
    "GRATEFUL": VoiceStyle(rate="+2%", pitch="+1Hz", volume=NEUTRAL_VOLUME),
    "HOPEFUL": VoiceStyle(rate="+4%", pitch="+2Hz", volume=NEUTRAL_VOLUME),
    "ENTHUSIASTIC": VoiceStyle(rate="+7%", pitch="+3Hz", volume=NEUTRAL_VOLUME),
    "RELIEVED": VoiceStyle(rate="+1%", pitch="+0Hz", volume=NEUTRAL_VOLUME),
    "EUREKA": VoiceStyle(rate="+7%", pitch="+4Hz", volume=NEUTRAL_VOLUME),
    "LAUGHING": VoiceStyle(rate="+8%", pitch="+4Hz", volume=NEUTRAL_VOLUME),
    "MISCHIEVOUS": VoiceStyle(rate="+5%", pitch="+3Hz", volume=NEUTRAL_VOLUME),
    # Social response (8)
    "FRIENDLY": VoiceStyle(rate="+4%", pitch="+2Hz", volume=NEUTRAL_VOLUME),
    "PLAYFUL": VoiceStyle(rate="+5%", pitch="+3Hz", volume=NEUTRAL_VOLUME),
    "LISTENING": VoiceStyle(rate="+1%", pitch="+1Hz", volume=NEUTRAL_VOLUME),
    "ACKNOWLEDGING": VoiceStyle(rate="+2%", pitch="+1Hz", volume=NEUTRAL_VOLUME),
    "SHY": VoiceStyle(rate="-3%", pitch="-1Hz", volume=NEUTRAL_VOLUME),
    "EMBARRASSED": VoiceStyle(rate="-4%", pitch="-1Hz", volume=NEUTRAL_VOLUME),
    "FEARFUL": VoiceStyle(rate="-5%", pitch="-2Hz", volume=NEUTRAL_VOLUME),
    "DISGUSTED": VoiceStyle(rate="-4%", pitch="-2Hz", volume=NEUTRAL_VOLUME),
    # Cognitive conversation (7)
    "PUZZLED": VoiceStyle(rate="-2%", pitch="-1Hz", volume=NEUTRAL_VOLUME),
    "DETERMINED": VoiceStyle(rate="+2%", pitch="+1Hz", volume=NEUTRAL_VOLUME),
    "SKEPTICAL": VoiceStyle(rate="-3%", pitch="-1Hz", volume=NEUTRAL_VOLUME),
    "AMAZED": VoiceStyle(rate="+4%", pitch="+22Hz", volume=NEUTRAL_VOLUME),
    "CALM": VoiceStyle(rate="-2%", pitch="+0Hz", volume=NEUTRAL_VOLUME),
    "PROCESSING": VoiceStyle(rate="-3%", pitch="-1Hz", volume=NEUTRAL_VOLUME),
    "BORED": VoiceStyle(rate="-4%", pitch="-1Hz", volume=NEUTRAL_VOLUME),
    "CAUTIOUS": VoiceStyle(rate="-2%", pitch="-1Hz", volume=NEUTRAL_VOLUME),
    "OVERLOADED": VoiceStyle(rate="-5%", pitch="-2Hz", volume=NEUTRAL_VOLUME),
}

# Volume trung tính: +0% Edge, default Azure; không đổi khi retry.


def normalize_user_affect(raw: Optional[str]) -> str:
    """Normalize raw emotion string into canonical FER label or fallback to neutral."""
    if not raw or not isinstance(raw, str):
        return "neutral"
    cleaned = raw.strip().lower()
    return AFFECT_ALIASES.get(cleaned, "neutral")


def get_vietnamese_emotion_label(affect: Optional[str]) -> str:
    """Return Vietnamese display label for user emotion prompt injection."""
    canonical = normalize_user_affect(affect)
    return AFFECT_TO_VIETNAMESE.get(canonical, "bình thường")


def get_voice_style(affect: Optional[str]) -> VoiceStyle:
    """Return bounded, friendly Edge-TTS voice style for a given affect."""
    canonical = normalize_user_affect(affect)
    return VOICE_STYLES.get(canonical, VOICE_STYLES["neutral"])


def get_voice_style_for_emotion(
    emotion: Optional[str],
    user_affect: Optional[str] = None,
) -> VoiceStyle:
    """Trả về VoiceStyle đồng bộ theo emotion segment và user affect.
    Giữ rate trong [-18%, +16%] và pitch trong [-10Hz, +22Hz] theo V2."""
    emo_norm = str(emotion or "").strip().upper()
    emo_norm = LEGACY_EMOTION_ALIASES.get(emo_norm, emo_norm)
    base_style = EMOTION_VOICE_STYLES.get(emo_norm)
    aff_norm = normalize_user_affect(user_affect)

    if base_style is None:
        return get_voice_style(aff_norm)

    # User buồn + robot đồng cảm/trấn an: giữ đúng profile sad V2, không hạ về tone cũ.
    if aff_norm == "sad" and emo_norm in ("EMPATHETIC", "REASSURING", "SAD"):
        return VOICE_STYLES["sad"]

    # Fear vẫn giữ tone nhẹ hiện có; không thay logic facial emotion.
    if aff_norm == "fear" and emo_norm in ("EMPATHETIC", "REASSURING", "SAD"):
        return VoiceStyle(rate="-7%", pitch="-2Hz", volume=NEUTRAL_VOLUME)

    # User vui + robot mừng/cười lớn: giữ đúng profile happy V2, không hạ về tone cũ.
    if aff_norm == "happy" and emo_norm in ("CELEBRATING", "BIG_SMILE", "HAPPY"):
        return VOICE_STYLES["happy"]

    return base_style



class UserAffectStabilizer:
    """Filters transient FER classification jitter and spikes.

    Requires `min_samples` consecutive matching raw observations to switch to a
    new stable affect. Debounces face loss over `face_loss_samples` consecutive misses
    before falling back to neutral.
    """

    def __init__(self, min_samples: int = 3, face_loss_samples: Optional[int] = None):
        self.min_samples = max(1, int(min_samples))
        self.face_loss_samples = max(
            1, int(face_loss_samples if face_loss_samples is not None else min_samples)
        )
        self._current_stable = "neutral"
        self._candidate: Optional[str] = None
        self._candidate_count = 0
        self._face_loss_count = 0
        self._lock = threading.Lock()

    @property
    def current_stable(self) -> str:
        with self._lock:
            return self._current_stable

    def update(self, raw_emotion: Optional[str], face_detected: bool = True) -> str:
        with self._lock:
            if not face_detected:
                self._face_loss_count += 1
                self._candidate = None
                self._candidate_count = 0
                if self._face_loss_count >= self.face_loss_samples:
                    self._current_stable = "neutral"
                return self._current_stable

            self._face_loss_count = 0
            normalized = normalize_user_affect(raw_emotion)
            if normalized == self._current_stable:
                self._candidate = None
                self._candidate_count = 0
                return self._current_stable

            if normalized == self._candidate:
                self._candidate_count += 1
                if self._candidate_count >= self.min_samples:
                    self._current_stable = normalized
                    self._candidate = None
                    self._candidate_count = 0
            else:
                self._candidate = normalized
                self._candidate_count = 1
                if self.min_samples <= 1:
                    self._current_stable = normalized
                    self._candidate = None
                    self._candidate_count = 0

            return self._current_stable

    def reset(self) -> str:
        with self._lock:
            self._current_stable = "neutral"
            self._candidate = None
            self._candidate_count = 0
            self._face_loss_count = 0
            return self._current_stable


SOCIAL_FOLLOWUP_TEMPLATES = {
    "happy": [
        "Bạn có muốn tìm hiểu thêm điều gì nữa không ạ? Em sẵn sàng hỗ trợ nhé.",
        "Rất vui khi được chia sẻ cùng bạn! Bạn còn thắc mắc nào khác nữa không ạ?",
    ],
    "surprise": [
        "Em có thể giải thích chi tiết hơn nếu bạn muốn nhé.",
        "Bạn có muốn em làm rõ thêm phần nào không ạ?",
    ],
    "sad": [
        "Bạn có muốn em giải thích thêm phần nào không ạ? Em luôn sẵn sàng hỗ trợ bạn nhé.",
        "Nếu có điều gì chưa rõ, bạn cứ hỏi em nhé.",
    ],
    "angry": [
        "Em có thể giải thích lại hoặc hỗ trợ theo cách khác cho bạn nhé.",
        "Bạn muốn em giải thích phần nào trước ạ?",
    ],
    "disgust": [
        "Em có thể giải thích lại hoặc hỗ trợ theo cách khác cho bạn nhé.",
        "Bạn muốn em giải thích phần nào trước ạ?",
    ],
    "fear": [
        "Em có thể giải thích lại từng bước thật chậm và rõ ràng cho bạn nhé.",
        "Bạn cần thêm chi tiết nào, em sẵn sàng giải thích cặn kẽ hơn ạ.",
    ],
}


def get_social_followup_template(
    affect: Optional[str], template_index: int = 0
) -> Optional[str]:
    """Return polite social follow-up sentence for the resolved affect, or None."""
    if not affect:
        return None
    canonical = normalize_user_affect(affect)
    if canonical == "neutral" or canonical not in SOCIAL_FOLLOWUP_TEMPLATES:
        return None
    templates = SOCIAL_FOLLOWUP_TEMPLATES[canonical]
    if not templates:
        return None
    return templates[template_index % len(templates)]


class _AffectRun:
    def __init__(self, affect: str, first_seen: float):
        self.affect = affect
        self.first_seen = first_seen
        self.last_seen = first_seen
        self.count = 1

    @property
    def duration(self) -> float:
        return max(0.0, self.last_seen - self.first_seen)

    def record(self, timestamp: float) -> None:
        self.count += 1
        if timestamp > self.last_seen:
            self.last_seen = timestamp

    def is_qualified(self, min_observations: int = 3, min_duration: float = 1.0) -> bool:
        return self.count >= min_observations and self.duration >= (min_duration - 1e-6)


class TurnAffectTracker:
    """Tracks stabilized affect observations across a single interaction turn.

    - Receives (affect, face_detected, timestamp) samples during answer playback.
    - Discards neutral and face loss observations.
    - Qualifies an affect only when sustained for at least `min_duration` seconds
      with at least `min_observations` samples.
    - Selects the affect with the most durable evidence, breaking ties with recency,
      yielding deterministic results.
    - Fresh instance per turn prevents cross-turn state leaks.
    """

    def __init__(self, min_observations: int = 3, min_duration: float = 1.0):
        self.min_observations = max(1, int(min_observations))
        self.min_duration = max(0.0, float(min_duration))
        self._current_run: Optional[_AffectRun] = None
        self._completed_runs: list[_AffectRun] = []
        self._lock = threading.Lock()

    def _close_current_run(self) -> None:
        if self._current_run is not None:
            self._completed_runs.append(self._current_run)
            self._current_run = None

    def observe(
        self,
        affect: Optional[str],
        face_detected: bool = True,
        timestamp: Optional[float] = None,
    ) -> None:
        if timestamp is None:
            timestamp = time.monotonic()

        with self._lock:
            canonical = normalize_user_affect(affect)
            if not face_detected or canonical == "neutral":
                self._close_current_run()
                return

            if self._current_run is not None:
                if self._current_run.affect == canonical:
                    self._current_run.record(timestamp)
                else:
                    self._close_current_run()
                    self._current_run = _AffectRun(canonical, timestamp)
            else:
                self._current_run = _AffectRun(canonical, timestamp)

    def resolve(self) -> Optional[str]:
        """Resolve the single dominant non-neutral affect for this turn, or None."""
        with self._lock:
            all_runs = list(self._completed_runs)
            if self._current_run is not None:
                all_runs.append(self._current_run)

            qualified = [
                r
                for r in all_runs
                if r.is_qualified(self.min_observations, self.min_duration)
            ]
            if not qualified:
                return None

            # Aggregate qualified evidence per affect
            by_affect: dict[str, dict] = {}
            for r in qualified:
                entry = by_affect.setdefault(
                    r.affect,
                    {
                        "total_duration": 0.0,
                        "max_run_duration": 0.0,
                        "total_count": 0,
                        "last_seen": 0.0,
                    },
                )
                entry["total_duration"] += r.duration
                if r.duration > entry["max_run_duration"]:
                    entry["max_run_duration"] = r.duration
                entry["total_count"] += r.count
                if r.last_seen > entry["last_seen"]:
                    entry["last_seen"] = r.last_seen

            def _sort_key(item: tuple[str, dict]):
                aff, stats = item
                return (
                    round(stats["total_duration"], 4),
                    round(stats["max_run_duration"], 4),
                    stats["total_count"],
                    stats["last_seen"],
                )

            sorted_affects = sorted(by_affect.items(), key=_sort_key, reverse=True)
            return sorted_affects[0][0]

    def get_dominant_affect(self) -> Optional[str]:
        return self.resolve()

    def reset(self) -> None:
        with self._lock:
            self._current_run = None
            self._completed_runs.clear()


class SocialFollowupPolicy:
    """Manages cross-turn cooldown and anti-repetition for social follow-ups."""

    def __init__(self, cooldown_turns: int = 1):
        self.cooldown_turns = max(1, int(cooldown_turns))
        self.last_affect: Optional[str] = None
        self.last_template: Optional[str] = None
        self._turns_since_last_affect: int = 999
        self._template_indices: dict[str, int] = {}
        self._lock = threading.Lock()

    def can_trigger(self, affect: Optional[str]) -> bool:
        if not affect:
            return False
        with self._lock:
            canonical = normalize_user_affect(affect)
            if canonical == "neutral" or canonical not in SOCIAL_FOLLOWUP_TEMPLATES:
                return False
            if (
                canonical == self.last_affect
                and self._turns_since_last_affect < self.cooldown_turns
            ):
                return False
            return True

    def get_followup(self, affect: Optional[str]) -> Optional[str]:
        if not self.can_trigger(affect):
            return None
        with self._lock:
            canonical = normalize_user_affect(affect)
            templates = SOCIAL_FOLLOWUP_TEMPLATES.get(canonical, [])
            if not templates:
                return None

            idx = self._template_indices.get(canonical, 0)
            candidate = templates[idx % len(templates)]
            if candidate == self.last_template and len(templates) > 1:
                idx += 1
                candidate = templates[idx % len(templates)]
            return candidate

    def record_followup(self, affect: str, template: str) -> None:
        canonical = normalize_user_affect(affect)
        with self._lock:
            self.last_affect = canonical
            self.last_template = template
            self._turns_since_last_affect = 0
            cur_idx = self._template_indices.get(canonical, 0)
            self._template_indices[canonical] = cur_idx + 1

    def record_turn_without_followup(self) -> None:
        with self._lock:
            self._turns_since_last_affect += 1

    def reset(self) -> None:
        with self._lock:
            self.last_affect = None
            self.last_template = None
            self._turns_since_last_affect = 999
            self._template_indices.clear()
