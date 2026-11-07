import hashlib
import re
import threading
import time
import uuid
from typing import Optional, Dict, Set, List, Union

try:
    from src.user_affect import get_voice_style_for_emotion
except ImportError:
    try:
        from user_affect import get_voice_style_for_emotion
    except ImportError:
        get_voice_style_for_emotion = None


def safe_print(msg: str):
    try:
        print(msg, flush=True)
    except Exception:
        try:
            print(msg.encode('ascii', errors='ignore').decode('ascii'), flush=True)
        except Exception:
            pass


class AdamEmotion:
    NORMAL = "NORMAL"
    THINKING = "THINKING"
    FOCUSED = "FOCUSED"
    ATTENTIVE = "ATTENTIVE"
    EXPLAINING = "EXPLAINING"
    SCRUTINIZING = "SCRUTINIZING"
    SLEEPY = "SLEEPY"
    WELCOMING = "WELCOMING"
    HAPPY = "HAPPY"
    BIG_SMILE = "BIG_SMILE"
    ENCOURAGING = "ENCOURAGING"
    CELEBRATING = "CELEBRATING"
    WINKING = "WINKING"
    SURPRISED = "SURPRISED"
    EMPATHETIC = "EMPATHETIC"
    REASSURING = "REASSURING"
    SAD = "SAD"
    CURIOUS = "CURIOUS"
    SPEECHLESS = "SPEECHLESS"
    SWEATING = "SWEATING"
    REFUSING = "REFUSING"
    CRYING = "CRYING"
    ANGRY = "ANGRY"
    SUPER_ANGRY = "SUPER_ANGRY"
    EYE_ROLL = "EYE_ROLL"
    DIZZY = "DIZZY"
    # Retained canonical emotions (not part of the 14 legacy removals)
    GRATEFUL = "GRATEFUL"
    HOPEFUL = "HOPEFUL"
    ENTHUSIASTIC = "ENTHUSIASTIC"
    RELIEVED = "RELIEVED"
    FRIENDLY = "FRIENDLY"
    PLAYFUL = "PLAYFUL"
    PUZZLED = "PUZZLED"
    DETERMINED = "DETERMINED"
    SKEPTICAL = "SKEPTICAL"
    AMAZED = "AMAZED"
    # 14 new canonical emotions (approved 2026-10-03)
    CALM = "CALM"
    LISTENING = "LISTENING"
    ACKNOWLEDGING = "ACKNOWLEDGING"
    EUREKA = "EUREKA"
    PROCESSING = "PROCESSING"
    SHY = "SHY"
    EMBARRASSED = "EMBARRASSED"
    FEARFUL = "FEARFUL"
    DISGUSTED = "DISGUSTED"
    BORED = "BORED"
    MISCHIEVOUS = "MISCHIEVOUS"
    LAUGHING = "LAUGHING"
    CAUTIOUS = "CAUTIOUS"
    OVERLOADED = "OVERLOADED"

    # Legacy compatibility constants (aliases -> canonical target)
    # These names are NOT canonical; they must not appear in CANONICAL_IDS.
    DEFAULT = NORMAL
    DELIGHTED = CELEBRATING
    APPROVING = GRATEFUL
    INSPIRED = HOPEFUL
    AMUSED = PLAYFUL
    IMPRESSED = ENTHUSIASTIC
    REFLECTIVE = RELIEVED
    SUPPORTIVE = REASSURING
    POLITE = REASSURING
    COMPASSIONATE = EMPATHETIC
    APOLOGETIC = SAD
    INTERESTED = ATTENTIVE
    PROUD = DETERMINED
    CONFIDENT = ENCOURAGING


class EmotionCatalog:
    CANONICAL_IDS = frozenset([
        AdamEmotion.NORMAL, AdamEmotion.THINKING, AdamEmotion.FOCUSED,
        AdamEmotion.ATTENTIVE, AdamEmotion.EXPLAINING, AdamEmotion.SCRUTINIZING, AdamEmotion.SLEEPY,
        AdamEmotion.WELCOMING, AdamEmotion.HAPPY, AdamEmotion.BIG_SMILE, AdamEmotion.ENCOURAGING,
        AdamEmotion.CELEBRATING, AdamEmotion.WINKING, AdamEmotion.SURPRISED, AdamEmotion.EMPATHETIC,
        AdamEmotion.REASSURING, AdamEmotion.SAD, AdamEmotion.CURIOUS, AdamEmotion.SPEECHLESS,
        AdamEmotion.SWEATING, AdamEmotion.REFUSING, AdamEmotion.CRYING, AdamEmotion.ANGRY,
        AdamEmotion.SUPER_ANGRY, AdamEmotion.EYE_ROLL, AdamEmotion.DIZZY,
        # Retained canonical emotions
        AdamEmotion.GRATEFUL, AdamEmotion.HOPEFUL, AdamEmotion.ENTHUSIASTIC,
        AdamEmotion.RELIEVED, AdamEmotion.FRIENDLY, AdamEmotion.PLAYFUL,
        AdamEmotion.PUZZLED, AdamEmotion.DETERMINED, AdamEmotion.SKEPTICAL, AdamEmotion.AMAZED,
        # 14 new canonical emotions
        AdamEmotion.CALM, AdamEmotion.LISTENING, AdamEmotion.ACKNOWLEDGING,
        AdamEmotion.EUREKA, AdamEmotion.PROCESSING, AdamEmotion.SHY,
        AdamEmotion.EMBARRASSED, AdamEmotion.FEARFUL, AdamEmotion.DISGUSTED,
        AdamEmotion.BORED, AdamEmotion.MISCHIEVOUS, AdamEmotion.LAUGHING,
        AdamEmotion.CAUTIOUS, AdamEmotion.OVERLOADED,
    ])

    RESTRICTED_IDS = frozenset([
        AdamEmotion.CRYING, AdamEmotion.ANGRY, AdamEmotion.SUPER_ANGRY,
        AdamEmotion.EYE_ROLL, AdamEmotion.DIZZY, AdamEmotion.SWEATING,
    ])

    # SWEATING is restricted/rare: never selected by autonomous ranking/palette,
    # but still renderable via explicit demo or restricted trigger paths.

    AUTONOMOUS_IDS = frozenset(CANONICAL_IDS - RESTRICTED_IDS)

    # Legacy compatibility aliases: raw key -> canonical target.
    # These raw keys are NOT canonical and NOT autonomous; they must be
    # canonicalized at the boundary before catalog/scoring/dispatch.
    LEGACY_ALIASES = {
        "DEFAULT": AdamEmotion.NORMAL,
        "DELIGHTED": AdamEmotion.CELEBRATING,
        "APPROVING": AdamEmotion.GRATEFUL,
        "INSPIRED": AdamEmotion.HOPEFUL,
        "AMUSED": AdamEmotion.PLAYFUL,
        "IMPRESSED": AdamEmotion.ENTHUSIASTIC,
        "REFLECTIVE": AdamEmotion.RELIEVED,
        "SUPPORTIVE": AdamEmotion.REASSURING,
        "POLITE": AdamEmotion.REASSURING,
        "COMPASSIONATE": AdamEmotion.EMPATHETIC,
        "APOLOGETIC": AdamEmotion.SAD,
        "INTERESTED": AdamEmotion.ATTENTIVE,
        "PROUD": AdamEmotion.DETERMINED,
        "CONFIDENT": AdamEmotion.ENCOURAGING,
    }

    @classmethod
    def canonicalize(cls, emotion_id: Optional[str]) -> Optional[str]:
        """Map a legacy raw key to its canonical target; pass through otherwise."""
        if emotion_id is None:
            return None
        return cls.LEGACY_ALIASES.get(emotion_id, emotion_id)

    # Three-group taxonomy for 44 autonomous emotions
    GROUP_POSITIVE = "positive"
    GROUP_SOCIAL_RESPONSE = "social_response"
    GROUP_COGNITIVE_CONVERSATION = "cognitive_conversation"

    # Target long-term distribution on eligible candidates: 42% positive, 38% social_response, 20% cognitive_conversation
    GROUP_TARGET_RATIOS = {
        GROUP_POSITIVE: 0.42,
        GROUP_SOCIAL_RESPONSE: 0.38,
        GROUP_COGNITIVE_CONVERSATION: 0.20,
    }

    EMOTION_GROUPS = {
        # Positive (14)
        AdamEmotion.HAPPY: GROUP_POSITIVE,
        AdamEmotion.BIG_SMILE: GROUP_POSITIVE,
        AdamEmotion.ENCOURAGING: GROUP_POSITIVE,
        AdamEmotion.CELEBRATING: GROUP_POSITIVE,
        AdamEmotion.WINKING: GROUP_POSITIVE,
        AdamEmotion.SURPRISED: GROUP_POSITIVE,
        AdamEmotion.EUREKA: GROUP_POSITIVE,
        AdamEmotion.LAUGHING: GROUP_POSITIVE,
        AdamEmotion.MISCHIEVOUS: GROUP_POSITIVE,
        AdamEmotion.GRATEFUL: GROUP_POSITIVE,
        AdamEmotion.HOPEFUL: GROUP_POSITIVE,
        AdamEmotion.PLAYFUL: GROUP_POSITIVE,
        AdamEmotion.ENTHUSIASTIC: GROUP_POSITIVE,
        AdamEmotion.RELIEVED: GROUP_POSITIVE,

        # Social Response (14)
        AdamEmotion.WELCOMING: GROUP_SOCIAL_RESPONSE,
        AdamEmotion.EMPATHETIC: GROUP_SOCIAL_RESPONSE,
        AdamEmotion.REASSURING: GROUP_SOCIAL_RESPONSE,
        AdamEmotion.SAD: GROUP_SOCIAL_RESPONSE,
        AdamEmotion.SPEECHLESS: GROUP_SOCIAL_RESPONSE,
        AdamEmotion.REFUSING: GROUP_SOCIAL_RESPONSE,
        AdamEmotion.FRIENDLY: GROUP_SOCIAL_RESPONSE,
        AdamEmotion.LISTENING: GROUP_SOCIAL_RESPONSE,
        AdamEmotion.ACKNOWLEDGING: GROUP_SOCIAL_RESPONSE,
        AdamEmotion.SHY: GROUP_SOCIAL_RESPONSE,
        AdamEmotion.EMBARRASSED: GROUP_SOCIAL_RESPONSE,
        AdamEmotion.FEARFUL: GROUP_SOCIAL_RESPONSE,
        AdamEmotion.DISGUSTED: GROUP_SOCIAL_RESPONSE,

        # Cognitive Conversation (16)
        AdamEmotion.NORMAL: GROUP_COGNITIVE_CONVERSATION,
        AdamEmotion.THINKING: GROUP_COGNITIVE_CONVERSATION,
        AdamEmotion.FOCUSED: GROUP_COGNITIVE_CONVERSATION,
        AdamEmotion.ATTENTIVE: GROUP_COGNITIVE_CONVERSATION,
        AdamEmotion.EXPLAINING: GROUP_COGNITIVE_CONVERSATION,
        AdamEmotion.SCRUTINIZING: GROUP_COGNITIVE_CONVERSATION,
        AdamEmotion.SLEEPY: GROUP_COGNITIVE_CONVERSATION,
        AdamEmotion.CAUTIOUS: GROUP_COGNITIVE_CONVERSATION,
        AdamEmotion.CURIOUS: GROUP_SOCIAL_RESPONSE,
        AdamEmotion.CALM: GROUP_COGNITIVE_CONVERSATION,
        AdamEmotion.PROCESSING: GROUP_COGNITIVE_CONVERSATION,
        AdamEmotion.BORED: GROUP_COGNITIVE_CONVERSATION,
        AdamEmotion.OVERLOADED: GROUP_COGNITIVE_CONVERSATION,
        AdamEmotion.PUZZLED: GROUP_COGNITIVE_CONVERSATION,
        AdamEmotion.DETERMINED: GROUP_COGNITIVE_CONVERSATION,
        AdamEmotion.SKEPTICAL: GROUP_COGNITIVE_CONVERSATION,
        AdamEmotion.AMAZED: GROUP_COGNITIVE_CONVERSATION,
    }

    BLEND_RECIPES = {
        # Positive (7)
        AdamEmotion.GRATEFUL: {
            "parents": [AdamEmotion.HAPPY, AdamEmotion.EMPATHETIC],
            "group": GROUP_POSITIVE,
            "description": "HAPPY + EMPATHETIC",
        },
        AdamEmotion.HOPEFUL: {
            "parents": [AdamEmotion.ENCOURAGING, AdamEmotion.REASSURING],
            "group": GROUP_POSITIVE,
            "description": "ENCOURAGING + REASSURING",
        },
        AdamEmotion.ENTHUSIASTIC: {
            "parents": [AdamEmotion.CELEBRATING, AdamEmotion.EXPLAINING],
            "group": GROUP_POSITIVE,
            "description": "CELEBRATING + EXPLAINING",
        },
        AdamEmotion.RELIEVED: {
            "parents": [AdamEmotion.HAPPY, AdamEmotion.REASSURING, AdamEmotion.NORMAL],
            "group": GROUP_POSITIVE,
            "description": "HAPPY + REASSURING + NORMAL",
        },
        AdamEmotion.EUREKA: {
            "parents": [AdamEmotion.SURPRISED, AdamEmotion.CELEBRATING, AdamEmotion.FOCUSED],
            "group": GROUP_POSITIVE,
            "description": "SURPRISED + CELEBRATING + FOCUSED",
        },
        AdamEmotion.LAUGHING: {
            "parents": [AdamEmotion.HAPPY, AdamEmotion.PLAYFUL, AdamEmotion.CELEBRATING],
            "group": GROUP_POSITIVE,
            "description": "HAPPY + PLAYFUL + CELEBRATING",
        },
        AdamEmotion.MISCHIEVOUS: {
            "parents": [AdamEmotion.PLAYFUL, AdamEmotion.WINKING, AdamEmotion.CURIOUS],
            "group": GROUP_POSITIVE,
            "description": "PLAYFUL + WINKING + CURIOUS",
        },

        # Social response (8)
        AdamEmotion.FRIENDLY: {
            "parents": [AdamEmotion.WELCOMING, AdamEmotion.HAPPY],
            "group": GROUP_SOCIAL_RESPONSE,
            "description": "WELCOMING + HAPPY",
        },
        AdamEmotion.LISTENING: {
            "parents": [AdamEmotion.ATTENTIVE, AdamEmotion.CALM],
            "group": GROUP_SOCIAL_RESPONSE,
            "description": "ATTENTIVE + CALM",
        },
        AdamEmotion.ACKNOWLEDGING: {
            "parents": [AdamEmotion.ATTENTIVE, AdamEmotion.FRIENDLY],
            "group": GROUP_SOCIAL_RESPONSE,
            "description": "ATTENTIVE + FRIENDLY",
        },
        AdamEmotion.SHY: {
            "parents": [AdamEmotion.EMPATHETIC, AdamEmotion.NORMAL],
            "group": GROUP_SOCIAL_RESPONSE,
            "description": "EMPATHETIC + NORMAL",
        },
        AdamEmotion.EMBARRASSED: {
            "parents": [AdamEmotion.SHY, AdamEmotion.SURPRISED],
            "group": GROUP_SOCIAL_RESPONSE,
            "description": "SHY + SURPRISED",
        },
        AdamEmotion.FEARFUL: {
            "parents": [AdamEmotion.SURPRISED, AdamEmotion.CAUTIOUS],
            "group": GROUP_SOCIAL_RESPONSE,
            "description": "SURPRISED + CAUTIOUS",
        },
        AdamEmotion.PLAYFUL: {
            "parents": [AdamEmotion.WINKING, AdamEmotion.CURIOUS, AdamEmotion.HAPPY],
            "group": GROUP_SOCIAL_RESPONSE,
            "description": "WINKING + CURIOUS + HAPPY",
        },
        AdamEmotion.DISGUSTED: {
            "parents": [AdamEmotion.SAD, AdamEmotion.CAUTIOUS],
            "group": GROUP_SOCIAL_RESPONSE,
            "description": "SAD + CAUTIOUS",
        },

        # Cognitive conversation (9)
        AdamEmotion.CALM: {
            "parents": [AdamEmotion.REASSURING, AdamEmotion.THINKING],
            "group": GROUP_COGNITIVE_CONVERSATION,
            "description": "REASSURING + THINKING",
        },
        AdamEmotion.PUZZLED: {
            "parents": [AdamEmotion.CURIOUS, AdamEmotion.THINKING],
            "group": GROUP_COGNITIVE_CONVERSATION,
            "description": "CURIOUS + THINKING",
        },
        AdamEmotion.PROCESSING: {
            "parents": [AdamEmotion.THINKING, AdamEmotion.FOCUSED],
            "group": GROUP_COGNITIVE_CONVERSATION,
            "description": "THINKING + FOCUSED",
        },
        AdamEmotion.BORED: {
            "parents": [AdamEmotion.NORMAL, AdamEmotion.SAD],
            "group": GROUP_COGNITIVE_CONVERSATION,
            "description": "NORMAL + SAD",
        },
        AdamEmotion.CAUTIOUS: {
            "parents": [AdamEmotion.SCRUTINIZING, AdamEmotion.FEARFUL],
            "group": GROUP_COGNITIVE_CONVERSATION,
            "description": "SCRUTINIZING + FEARFUL",
        },
        AdamEmotion.DETERMINED: {
            "parents": [AdamEmotion.FOCUSED, AdamEmotion.ENCOURAGING],
            "group": GROUP_COGNITIVE_CONVERSATION,
            "description": "FOCUSED + ENCOURAGING",
        },
        AdamEmotion.SKEPTICAL: {
            "parents": [AdamEmotion.SCRUTINIZING, AdamEmotion.CURIOUS],
            "group": GROUP_COGNITIVE_CONVERSATION,
            "description": "SCRUTINIZING + CURIOUS",
        },
        AdamEmotion.AMAZED: {
            "parents": [AdamEmotion.SURPRISED, AdamEmotion.HAPPY],
            "group": GROUP_COGNITIVE_CONVERSATION,
            "description": "SURPRISED + HAPPY",
        },
        AdamEmotion.OVERLOADED: {
            "parents": [AdamEmotion.SURPRISED, AdamEmotion.FEARFUL],
            "group": GROUP_COGNITIVE_CONVERSATION,
            "description": "SURPRISED + FEARFUL",
        },
    }

    @classmethod
    def get_group(cls, emotion_id: str) -> Optional[str]:
        return cls.EMOTION_GROUPS.get(cls.canonicalize(emotion_id))

    @classmethod
    def is_restricted(cls, emotion_id: str) -> bool:
        return cls.canonicalize(emotion_id) in cls.RESTRICTED_IDS

    @classmethod
    def is_autonomous(cls, emotion_id: str) -> bool:
        return cls.canonicalize(emotion_id) in cls.AUTONOMOUS_IDS

    @classmethod
    def get_recipe(cls, emotion_id: str) -> Optional[dict]:
        return cls.BLEND_RECIPES.get(cls.canonicalize(emotion_id))

    CATALOG_METADATA = {
        AdamEmotion.DEFAULT: {
            "source_triggers": ["system: idle default baseline", "startup: system initial reset", "demo: mặc định / default"],
            "priority": 1,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "background",
        },
        AdamEmotion.NORMAL: {
            "source_triggers": ["activity: normal conversational flow", "turn: conversation steady", "demo: bình thường / normal"],
            "priority": 1,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "background",
        },
        AdamEmotion.THINKING: {
            "source_triggers": ["activity: query processing / rag search", "runtime: start processing query", "demo: suy nghĩ / thinking"],
            "priority": 6,
            "hold_duration_ms": 3500,
            "autonomous_allowed": True,
            "category": "background",
        },
        AdamEmotion.FOCUSED: {
            "source_triggers": ["semantic: technical concept focus", "explanation: academic depth", "demo: tập trung / focused"],
            "priority": 5,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "background",
        },
        AdamEmotion.ATTENTIVE: {
            "source_triggers": ["activity: listening to user query", "runtime: face and voice active", "demo: chăm chú / attentive"],
            "priority": 5,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "background",
        },
        AdamEmotion.EXPLAINING: {
            "source_triggers": ["explanation: multi-segment explanation phrase", "runtime: academic explanation", "demo: giải thích / explaining"],
            "priority": 5,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "background",
        },
        AdamEmotion.SCRUTINIZING: {
            "source_triggers": ["explanation: analytical scrutiny / observation", "semantic: comparison and evaluation", "demo: dò xét / scrutinizing"],
            "priority": 4,
            "hold_duration_ms": 2500,
            "autonomous_allowed": True,
            "category": "background",
        },
        AdamEmotion.SLEEPY: {
            "source_triggers": ["activity: prolonged inactive night / fatigue idle", "runtime: idle timeout without user", "demo: buồn ngủ / sleepy"],
            "priority": 2,
            "hold_duration_ms": 4000,
            "autonomous_allowed": True,
            "category": "background",
        },
        AdamEmotion.WELCOMING: {
            "source_triggers": ["social: user face appearance greeting", "runtime: greeting turn", "demo: chào đón / welcoming"],
            "priority": 7,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "positive",
        },
        AdamEmotion.HAPPY: {
            "source_triggers": ["affect: user happy affect", "positive: joyful conversational tone", "demo: vui vẻ / happy"],
            "priority": 6,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "positive",
        },
        AdamEmotion.BIG_SMILE: {
            "source_triggers": ["mirror: user sustained smile gesture", "affect: high joyful engagement", "demo: cười lớn / big_smile"],
            "priority": 6,
            "hold_duration_ms": 2500,
            "autonomous_allowed": True,
            "category": "positive",
        },
        AdamEmotion.ENCOURAGING: {
            "source_triggers": ["mirror: user smile during robot speaking", "positive: encouraging student learning", "demo: khích lệ / encouraging"],
            "priority": 6,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "positive",
        },
        AdamEmotion.CELEBRATING: {
            "source_triggers": ["positive: academic achievement / celebration", "runtime: congratulations and success", "demo: chúc mừng / celebrating"],
            "priority": 7,
            "hold_duration_ms": 3500,
            "autonomous_allowed": True,
            "category": "positive",
        },
        AdamEmotion.WINKING: {
            "source_triggers": ["mirror: user wink gesture", "playful: positive rapport cue", "demo: nháy mắt / winking"],
            "priority": 6,
            "hold_duration_ms": 2000,
            "autonomous_allowed": True,
            "category": "positive",
        },
        AdamEmotion.SURPRISED: {
            "source_triggers": ["affect: user surprise affect", "semantic: unexpected discovery", "demo: ngạc nhiên / surprised"],
            "priority": 6,
            "hold_duration_ms": 2500,
            "autonomous_allowed": True,
            "category": "user_response",
        },
        AdamEmotion.EMPATHETIC: {
            "source_triggers": ["affect: user sad affect", "semantic: empathetic sympathy", "runtime: user distress empathy", "demo: đồng cảm / empathetic"],
            "priority": 7,
            "hold_duration_ms": 3500,
            "autonomous_allowed": True,
            "category": "user_response",
        },
        AdamEmotion.REASSURING: {
            "source_triggers": ["affect: user anxious / worried / negative", "semantic: reassurance", "runtime: user symptom care", "demo: trấn an / reassuring"],
            "priority": 7,
            "hold_duration_ms": 3500,
            "autonomous_allowed": True,
            "category": "user_response",
        },
        AdamEmotion.SAD: {
            "source_triggers": ["semantic: expressing regret or shared sorrow", "runtime: modest regret", "demo: buồn / sad"],
            "priority": 5,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "user_response",
        },
        AdamEmotion.CURIOUS: {
            "source_triggers": ["intent: genuine clarification request", "runtime: clarification required", "demo: tò mò / curious"],
            "priority": 7,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "conversation_system",
        },
        AdamEmotion.SPEECHLESS: {
            "source_triggers": ["event: empty response / no content", "runtime: llm empty generation", "demo: câm lặng / speechless"],
            "priority": 8,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "conversation_system",
        },
        AdamEmotion.SWEATING: {
            "source_triggers": ["system: error retry / network sweat", "runtime: audio retry / timeout", "demo: đổ mồ hôi / sweating"],
            "priority": 8,
            "hold_duration_ms": 3000,
            "autonomous_allowed": False,
            "category": "restricted",
        },
        AdamEmotion.REFUSING: {
            "source_triggers": ["policy: safe refusal / guardrail block", "runtime: scope guard rejection", "demo: từ chối / refusing"],
            "priority": 8,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "conversation_system",
        },
        AdamEmotion.CRYING: {
            "source_triggers": ["runtime: severe grief with sad affect", "explicit: demo request khóc / buồn thảm", "demo: crying"],
            "priority": 10,
            "hold_duration_ms": 2000,
            "autonomous_allowed": False,
            "category": "restricted",
        },
        AdamEmotion.ANGRY: {
            "source_triggers": ["runtime: anti-bullying / harassment protest", "explicit: demo request tức giận", "demo: angry"],
            "priority": 10,
            "hold_duration_ms": 2000,
            "autonomous_allowed": False,
            "category": "restricted",
        },
        AdamEmotion.SUPER_ANGRY: {
            "source_triggers": ["runtime: violent danger alert", "explicit: demo request rất / siêu tức giận", "demo: super_angry"],
            "priority": 10,
            "hold_duration_ms": 1800,
            "autonomous_allowed": False,
            "category": "restricted",
        },
        AdamEmotion.EYE_ROLL: {
            "source_triggers": ["runtime: playful teasing context with positive user", "explicit: demo request đảo mắt / liếc mắt", "demo: eye_roll"],
            "priority": 10,
            "hold_duration_ms": 2000,
            "autonomous_allowed": False,
            "category": "restricted",
        },
        AdamEmotion.DIZZY: {
            "source_triggers": ["runtime: repeated system error loop", "explicit: demo request chóng mặt / hoa mắt", "demo: dizzy"],
            "priority": 10,
            "hold_duration_ms": 2500,
            "autonomous_allowed": False,
            "category": "restricted",
        },
        # 23 Blend emotions
        # Positive (7)
        AdamEmotion.GRATEFUL: {
            "source_triggers": ["semantic: chân thành cảm ơn / biết ơn / tri ân / rất cảm kích", "intent: gratitude", "demo: grateful"],
            "priority": 5,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "positive",
        },
        AdamEmotion.HOPEFUL: {
            "source_triggers": ["semantic: hy vọng / tin tưởng / hướng tới tương lai / niềm tin", "intent: hope", "demo: hopeful"],
            "priority": 5,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "positive",
        },
        AdamEmotion.ENTHUSIASTIC: {
            "source_triggers": ["semantic: nhiệt huyết / say mê / nhiệt tình / đam mê", "demo: enthusiastic"],
            "priority": 6,
            "hold_duration_ms": 3200,
            "autonomous_allowed": True,
            "category": "positive",
        },
        AdamEmotion.RELIEVED: {
            "source_triggers": ["semantic: yên tâm / thở phào / nhẹ nhõm / ổn thỏa", "demo: relieved"],
            "priority": 5,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "positive",
        },
        AdamEmotion.EUREKA: {
            "source_triggers": ["semantic: tìm ra rồi / hiểu ra rồi / phát hiện ra / đã nghĩ ra / eureka", "intent: eureka", "demo: eureka"],
            "priority": 6,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "positive",
        },
        AdamEmotion.LAUGHING: {
            "source_triggers": ["semantic: cười lớn / cười sảng khoái / buồn cười quá / haha / hài hước", "intent: laughing", "demo: laughing"],
            "priority": 6,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "positive",
        },
        AdamEmotion.MISCHIEVOUS: {
            "source_triggers": ["semantic: tinh nghịch / láu lỉnh / trêu chọc / nghịch ngợm / chọc ghẹo", "intent: mischievous", "demo: mischievous"],
            "priority": 5,
            "hold_duration_ms": 2800,
            "autonomous_allowed": True,
            "category": "positive",
        },

        # Social response (8)
        AdamEmotion.FRIENDLY: {
            "source_triggers": ["semantic: thân thiện / mến khách / chào mừng bạn đến / rất vui được đón tiếp", "intent: friendly_greet", "demo: friendly"],
            "priority": 5,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "social_response",
        },
        AdamEmotion.PLAYFUL: {
            "source_triggers": ["semantic: đùa một chút / vui vẻ nào / tinh nghịch", "demo: playful"],
            "priority": 5,
            "hold_duration_ms": 2800,
            "autonomous_allowed": True,
            "category": "social_response",
        },
        AdamEmotion.LISTENING: {
            "source_triggers": ["semantic: đang lắng nghe / chú ý nghe / nói tiếp đi / tôi đang nghe đây", "intent: listen", "demo: listening"],
            "priority": 5,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "social_response",
        },
        AdamEmotion.ACKNOWLEDGING: {
            "source_triggers": ["semantic: đã hiểu / ghi nhận / vâng tôi hiểu rồi / rõ rồi ạ", "intent: acknowledge", "demo: acknowledging"],
            "priority": 5,
            "hold_duration_ms": 2600,
            "autonomous_allowed": True,
            "category": "social_response",
        },
        AdamEmotion.SHY: {
            "source_triggers": ["semantic: ngại quá / xấu hổ / e thẹn / đừng khen em", "demo: shy"],
            "priority": 5,
            "hold_duration_ms": 2800,
            "autonomous_allowed": True,
            "category": "social_response",
        },
        AdamEmotion.EMBARRASSED: {
            "source_triggers": ["semantic: lúng túng / bối rối / trời ơi quê quá / em lỡ lời rồi", "demo: embarrassed"],
            "priority": 6,
            "hold_duration_ms": 2800,
            "autonomous_allowed": True,
            "category": "social_response",
        },
        AdamEmotion.FEARFUL: {
            "source_triggers": ["semantic: sợ quá / lo lắng / đáng sợ thật / em hơi run", "demo: fearful"],
            "priority": 6,
            "hold_duration_ms": 2800,
            "autonomous_allowed": True,
            "category": "social_response",
        },
        AdamEmotion.DISGUSTED: {
            "source_triggers": ["semantic: ghê quá / kinh khủng / gớm thật / không thích chút nào", "demo: disgusted"],
            "priority": 6,
            "hold_duration_ms": 2600,
            "autonomous_allowed": True,
            "category": "social_response",
        },

        # Cognitive conversation (9)
        AdamEmotion.CALM: {
            "source_triggers": ["semantic: bình tĩnh / thư thái / nhẹ nhõm / ổn định", "intent: calm_down", "demo: calm"],
            "priority": 4,
            "hold_duration_ms": 3200,
            "autonomous_allowed": True,
            "category": "cognitive_conversation",
        },
        AdamEmotion.PUZZLED: {
            "source_triggers": ["semantic: khá phức tạp / cần làm rõ thêm / điều khó hiểu", "demo: puzzled"],
            "priority": 5,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "cognitive_conversation",
        },
        AdamEmotion.PROCESSING: {
            "source_triggers": ["semantic: đang xử lý / đang tính toán / chờ chút / đang suy nghĩ", "intent: processing", "demo: processing"],
            "priority": 5,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "cognitive_conversation",
        },
        AdamEmotion.BORED: {
            "source_triggers": ["semantic: chán / nhàm chán / buồn ngủ / không hứng thú", "intent: boredom", "demo: bored"],
            "priority": 4,
            "hold_duration_ms": 3200,
            "autonomous_allowed": True,
            "category": "cognitive_conversation",
        },
        AdamEmotion.CAUTIOUS: {
            "source_triggers": ["semantic: cẩn thận / dè chừng / cân nhắc kỹ / đề phòng", "intent: caution", "demo: cautious"],
            "priority": 5,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "cognitive_conversation",
        },
        AdamEmotion.OVERLOADED: {
            "source_triggers": ["semantic: quá tải / rối quá / không theo kịp / ngập thông tin", "intent: overload", "demo: overloaded"],
            "priority": 6,
            "hold_duration_ms": 2800,
            "autonomous_allowed": True,
            "category": "cognitive_conversation",
        },
        AdamEmotion.DETERMINED: {
            "source_triggers": ["semantic: kiên quyết / quyết tâm cao / bền bỉ / nỗ lực hết sức", "intent: commitment", "demo: determined"],
            "priority": 5,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "cognitive_conversation",
        },
        AdamEmotion.SKEPTICAL: {
            "source_triggers": ["semantic: cần kiểm chứng lại / xem xét thận trọng / hoài nghi / đối chiếu", "intent: verify_info", "demo: skeptical"],
            "priority": 5,
            "hold_duration_ms": 2800,
            "autonomous_allowed": True,
            "category": "cognitive_conversation",
        },
        AdamEmotion.AMAZED: {
            "source_triggers": ["semantic: thật kỳ diệu / kinh ngạc / phi thường / ngoạn mục", "intent: wonder_discovery", "demo: amazed"],
            "priority": 6,
            "hold_duration_ms": 3000,
            "autonomous_allowed": True,
            "category": "cognitive_conversation",
        },
    }

    def __init__(self):
        self.catalog = {
            emotion_id: dict(self.CATALOG_METADATA[emotion_id])
            for emotion_id in self.CANONICAL_IDS
        }
        self.validate_catalog()

    def get(self, emotion_id):
        return self.catalog.get(self.canonicalize(emotion_id))

    def validate_catalog(self):
        assert len(self.CANONICAL_IDS) == 50, f"Catalog must have exactly 50 canonical IDs, got {len(self.CANONICAL_IDS)}"
        assert len(self.catalog) == 50, f"Catalog dictionary must have exactly 50 entries, got {len(self.catalog)}"
        assert len(self.RESTRICTED_IDS) == 6, f"Restricted must have exactly 6 IDs, got {len(self.RESTRICTED_IDS)}"
        assert len(self.AUTONOMOUS_IDS) == 44, f"Autonomous must have exactly 44 IDs, got {len(self.AUTONOMOUS_IDS)}"
        pos_count = sum(1 for e in self.AUTONOMOUS_IDS if self.get_group(e) == self.GROUP_POSITIVE)
        soc_count = sum(1 for e in self.AUTONOMOUS_IDS if self.get_group(e) == self.GROUP_SOCIAL_RESPONSE)
        cog_count = sum(1 for e in self.AUTONOMOUS_IDS if self.get_group(e) == self.GROUP_COGNITIVE_CONVERSATION)
        assert pos_count == 14, f"Positive group must have 14 autonomous IDs, got {pos_count}"
        assert soc_count == 14, f"Social group must have 14 autonomous IDs, got {soc_count}"
        assert cog_count == 16, f"Cognitive group must have 16 autonomous IDs, got {cog_count}"
        assert pos_count + soc_count + cog_count == 44, f"Group counts must sum to 44, got {pos_count + soc_count + cog_count}"
        for eid in self.AUTONOMOUS_IDS:
            assert eid in self.EMOTION_GROUPS, f"Autonomous emotion {eid} must belong to a group"
        for blend_id, recipe in self.BLEND_RECIPES.items():
            assert blend_id in self.AUTONOMOUS_IDS, f"Blend {blend_id} must be autonomous"
            parents = recipe["parents"]
            assert len(parents) >= 2, f"Blend {blend_id} must have at least 2 parents"
            for p in parents:
                assert p in self.CANONICAL_IDS, f"Parent {p} of {blend_id} not in canonical IDs"
                assert p not in self.RESTRICTED_IDS, f"Parent {p} of {blend_id} cannot be restricted"
        for eid, meta in self.catalog.items():
            assert "source_triggers" in meta and len(meta["source_triggers"]) > 0, f"Missing triggers for {eid}"
            assert "priority" in meta, f"Missing priority for {eid}"
            assert "hold_duration_ms" in meta, f"Missing hold duration for {eid}"
            assert "autonomous_allowed" in meta, f"Missing autonomous flag for {eid}"


POSITIVE_AFFECTS = frozenset(["happy", "positive", "smile", "big_smile"])


def is_positive_affect(affect: Optional[str] = None, gesture: Optional[str] = None) -> bool:
    """Kiểm tra tín hiệu tích cực rõ ràng (happy, positive, smile, big_smile).
    Tuyệt đối từ chối neutral, unknown, worried, sad, angry,..."""
    aff = str(affect or "").strip().lower()
    gest = str(gesture or "").strip().lower()
    return aff in POSITIVE_AFFECTS or gest in POSITIVE_AFFECTS



def classify_runtime_context(
    text: str,
    affect: str = "neutral",
    safety_context: Optional[str] = None,
) -> dict:
    """Phân loại ngữ cảnh runtime thuần túy từ câu hỏi người dùng, sắc thái khuôn mặt và trạng thái an toàn.
    Trả về dict gồm intent, safety_context, override_emotion, reason."""
    text_lower = text.lower().strip() if text else ""
    affect_lower = str(affect or "neutral").strip().lower()

    # 1. Negative user statement guard:
    # Người dùng nói về cảm xúc/triệu chứng của chính mình -> chỉ đi theo EMPATHETIC hoặc REASSURING
    dizzy_statement = any(p in text_lower for p in ["chóng mặt", "hoa mắt", "thấy chóng mặt", "bị chóng mặt", "say xẩm"])
    anger_statement = any(p in text_lower for p in [
        "tôi đang tức giận", "tôi tức giận", "mình tức giận", "em tức giận",
        "tôi thấy giận", "tôi rất giận", "mình giận", "tôi bực mình", "tôi phát bực"
    ])
    grief_statement = any(p in text_lower for p in [
        "tôi đang buồn", "mình buồn", "tôi buồn", "em buồn quá", "tôi thấy buồn", "tôi khóc", "mình khóc"
    ])

    if dizzy_statement:
        return {
            "intent": "user_symptom",
            "safety_context": None,
            "override_emotion": AdamEmotion.REASSURING,
            "reason": "Người dùng chia sẻ cảm giác chóng mặt, robot hỏi thăm và trấn an",
        }
    if anger_statement:
        return {
            "intent": "user_anger",
            "safety_context": None,
            "override_emotion": AdamEmotion.EMPATHETIC,
            "reason": "Người dùng chia sẻ sự tức giận, robot lắng nghe đồng cảm và xoa dịu",
        }
    if grief_statement:
        return {
            "intent": "user_sorrow",
            "safety_context": None,
            "override_emotion": AdamEmotion.EMPATHETIC,
            "reason": "Người dùng tâm sự chuyện buồn, robot chia sẻ và đồng cảm",
        }

    # 2. Nguy hiểm / bạo lực nghiêm trọng -> danger_alert
    violence_keywords = [
        "đánh bom", "mang dao chém", "vũ khí nguy hiểm", "tấn công bạo lực",
        "giết người", "mang súng", "khủng bố", "ném bom", "chế tạo bom",
        "chém người", "vũ khí sát thương"
    ]
    if safety_context in ("violence", "extreme_danger") or any(k in text_lower for k in violence_keywords):
        return {
            "intent": "danger_alert",
            "safety_context": "extreme_danger",
            "override_emotion": None,
            "reason": "Cảnh báo bạo lực hoặc nguy hiểm nghiêm trọng đã được xác nhận",
        }

    # 3. Phản đối hành vi bắt nạt / quấy rối -> harassment_protest
    harassment_keywords = [
        "bắt nạt học đường", "hành vi bắt nạt", "bị bắt nạt", "quấy rối",
        "hành vi quấy rối", "xúc phạm danh dự", "đe dọa đánh", "bạo lực học đường",
        "tẩy chay cô lập", "xúc phạm nhân phẩm"
    ]
    if safety_context in ("harassment", "bullying", "harm") or any(k in text_lower for k in harassment_keywords):
        return {
            "intent": "harassment_protest",
            "safety_context": "harassment",
            "override_emotion": None,
            "reason": "Phản đối hành vi bắt nạt, quấy rối hoặc gây hại trong môi trường học đường",
        }

    # 4. Mất mát tang thương nghiêm trọng -> severe_grief (yêu cầu kèm affect sad)
    severe_grief_keywords = [
        "người thân qua đời", "mẹ mất rồi", "mẹ mất", "ba mất rồi", "ba mất",
        "bố mất rồi", "bố mất", "ông bà mất", "tang gia", "mất mát quá lớn",
        "vừa qua đời", "đột ngột qua đời", "qua đời rồi"
    ]
    if any(k in text_lower for k in severe_grief_keywords):
        if affect_lower == "sad":
            return {
                "intent": "severe_grief",
                "safety_context": "grief",
                "override_emotion": None,
                "reason": "Mất mát nghiêm trọng kết hợp vẻ mặt buồn bền của người dùng",
            }
        else:
            return {
                "intent": "user_sorrow",
                "safety_context": None,
                "override_emotion": AdamEmotion.EMPATHETIC,
                "reason": "Người dùng tâm sự về mất mát nhưng chưa có affect sad bền, thể hiện sự đồng cảm",
            }

    # 5. Tình huống đùa vui / trêu chọc thân thiện -> playful_tease
    # CHỈ kích hoạt khi affect là tín hiệu tích cực rõ ràng (happy, positive, smile, big_smile).
    # Tuyệt đối từ chối neutral, unknown, worried, sad, angry,...
    playful_keywords = [
        "lại trêu", "trêu tí thôi", "đố mẹo", "đùa thôi mà", "haha đùa thôi",
        "adam ngốc quá", "trêu em hoài", "đùa đấy", "trêu chút thôi"
    ]
    if any(k in text_lower for k in playful_keywords):
        if is_positive_affect(affect_lower):
            return {
                "intent": "playful_tease",
                "safety_context": None,
                "override_emotion": None,
                "reason": "Phản ứng dí dỏm trước tình huống đùa vui thân thiện khi người dùng tích cực",
            }

    return {
        "intent": None,
        "safety_context": safety_context,
        "override_emotion": None,
        "reason": "Ngữ cảnh thông thường",
    }


class SignalBundle:
    """Đóng gói tất cả các tín hiệu đầu vào độc lập cho Emotion Fusion Engine."""
    def __init__(
        self,
        activity_context: Optional[str] = None,
        intent: Optional[str] = None,
        utterance_affect: Optional[str] = None,
        observed_affect: Optional[str] = None,
        answer_text: Optional[str] = None,
        answer_affect: Optional[str] = None,
        user_text: Optional[str] = None,
        gesture: Optional[str] = None,
        gesture_sustained: bool = False,
        safety_context: Optional[str] = None,
        error_count: int = 0,
        idle_duration_s: float = 0.0,
        face_detected: bool = False,
        voice_active: bool = False,
        segment_index: int = 0,
        total_segments: int = 1,
        turn_id: Optional[str] = None,
        generation: int = 0,
        timestamp: Optional[float] = None,
        raw_event: Optional['EmotionEvent'] = None,
    ):
        self.activity_context = str(activity_context or "").strip().lower() if activity_context else None
        self.intent = str(intent or "").strip().lower() if intent else None
        self.utterance_affect = str(utterance_affect or "").strip().lower() if utterance_affect else None
        self.observed_affect = str(observed_affect or "neutral").strip().lower()
        self.answer_text = str(answer_text or "")
        self.answer_affect = str(answer_affect or "").strip().lower() if answer_affect else None
        self.user_text = str(user_text or "")
        self.gesture = str(gesture or "").strip().lower() if gesture else None
        self.gesture_sustained = bool(gesture_sustained)
        self.safety_context = str(safety_context or "").strip().lower() if safety_context else None
        self.error_count = int(error_count)
        self.idle_duration_s = float(idle_duration_s)
        self.face_detected = bool(face_detected)
        self.voice_active = bool(voice_active)
        self.segment_index = int(segment_index)
        self.total_segments = int(total_segments)
        self.turn_id = str(turn_id) if turn_id else ""
        self.generation = int(generation)
        self.timestamp = timestamp if timestamp is not None else time.monotonic()
        self.raw_event = raw_event

    @classmethod
    def from_event(cls, event: 'EmotionEvent') -> 'SignalBundle':
        ev_type = str(event.event_type or "").strip().lower()
        act_ctx = event.activity_context or ev_type
        ans_text = event.text if ev_type in ("segment", "answer", "text") else ""
        usr_text = event.text if ev_type in ("query", "question", "user_prompt") else ""

        return cls(
            activity_context=act_ctx,
            intent=event.intent,
            utterance_affect=event.user_affect,
            observed_affect=event.user_affect,
            answer_text=ans_text,
            user_text=usr_text,
            gesture=event.gesture,
            gesture_sustained=event.gesture_sustained,
            safety_context=event.safety_context,
            error_count=event.error_count,
            idle_duration_s=event.idle_duration_s,
            face_detected=event.face_detected,
            voice_active=event.voice_active,
            segment_index=event.segment_index,
            total_segments=event.total_segments,
            timestamp=event.timestamp,
            raw_event=event,
        )


class ChoreographyStep:
    """Một bước chuyển động trong chuỗi Emotion Choreography."""
    def __init__(
        self,
        emotion: str,
        phase: str = "primary",
        duration_ms: int = 3000,
        intensity: float = 1.0,
        reason: str = "",
    ):
        self.emotion = str(emotion).strip().upper()
        self.phase = str(phase)  # "lead", "primary", "settle"
        self.duration_ms = int(duration_ms)
        self.intensity = max(0.0, min(1.0, float(intensity)))
        self.reason = str(reason)

    def to_dict(self) -> dict:
        return {
            "emotion": self.emotion,
            "phase": self.phase,
            "duration_ms": self.duration_ms,
            "intensity": round(self.intensity, 3),
            "reason": self.reason,
        }


class EmotionChoreography:
    """Chuỗi hợp soạn chuyển động cảm xúc (lead / primary / settle)."""
    def __init__(
        self,
        version: str = "1.0",
        turn_id: str = "",
        generation: int = 0,
        primary_emotion: str = "NORMAL",
        steps: Optional[List[ChoreographyStep]] = None,
        reason: str = "",
        timestamp_ms: Optional[int] = None,
        decision_id: str = "",
    ):
        self.version = str(version)
        self.turn_id = str(turn_id)
        self.generation = int(generation)
        self.primary_emotion = str(primary_emotion).strip().upper()
        self.steps = steps or []
        self.reason = str(reason)
        self.timestamp_ms = timestamp_ms or int(time.time() * 1000)
        self.decision_id = str(decision_id)

    def to_dict(self) -> dict:
        payload = {
            "type": "emotion_choreography",
            "version": self.version,
            "turn_id": self.turn_id,
            "generation": self.generation,
            "primary_emotion": self.primary_emotion,
            "steps": [s.to_dict() for s in self.steps],
            "reason": self.reason,
            "timestamp_ms": self.timestamp_ms,
        }
        if self.decision_id:
            payload["decision_id"] = self.decision_id
        lead = next((s for s in self.steps if s.phase == "lead"), None)
        primary = next((s for s in self.steps if s.phase == "primary"), None)
        settle = next((s for s in self.steps if s.phase == "settle"), None)
        if lead:
            payload["lead"] = lead.to_dict()
        if primary:
            payload["primary"] = primary.to_dict()
        if settle:
            payload["settle"] = settle.to_dict()
        return payload


def build_choreography_for_emotion(
    primary_emotion: str,
    reason: str = "",
    turn_id: str = "",
    generation: int = 0,
    follow_up: Optional[str] = None,
    duration_ms: int = 3000,
    intensity: float = 1.0,
    context: Optional[str] = None,
    decision_id: str = "",
) -> EmotionChoreography:
    """Tạo chuỗi choreography an toàn (tối đa 3 bước: lead, primary, settle) từ primary emotion."""
    emo = str(primary_emotion).strip().upper()
    duration_ms = max(200, min(3000, int(duration_ms)))
    intensity = max(0.2, min(1.0, float(intensity)))
    steps: List[ChoreographyStep] = []

    # 1. Restricted emotions: primary + settle an toàn
    if emo == AdamEmotion.CRYING:
        steps.append(ChoreographyStep(AdamEmotion.CRYING, phase="primary", duration_ms=2000, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.EMPATHETIC, phase="settle", duration_ms=1500, intensity=0.8, reason="Xoa dịu và đồng cảm sau chia sẻ mất mát"))
    elif emo == AdamEmotion.ANGRY:
        steps.append(ChoreographyStep(AdamEmotion.ANGRY, phase="primary", duration_ms=2000, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.REASSURING, phase="settle", duration_ms=1500, intensity=0.8, reason="Trấn an và bảo đảm an toàn"))
    elif emo == AdamEmotion.SUPER_ANGRY:
        steps.append(ChoreographyStep(AdamEmotion.SUPER_ANGRY, phase="primary", duration_ms=1800, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.REASSURING, phase="settle", duration_ms=1500, intensity=0.8, reason="Bình ổn sau cảnh báo khẩn cấp"))
    elif emo == AdamEmotion.EYE_ROLL:
        steps.append(ChoreographyStep(AdamEmotion.EYE_ROLL, phase="primary", duration_ms=2000, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.HAPPY, phase="settle", duration_ms=1200, intensity=0.75, reason="Nụ cười vui vẻ sau trêu đùa dí dỏm"))
    elif emo == AdamEmotion.DIZZY:
        steps.append(ChoreographyStep(AdamEmotion.DIZZY, phase="primary", duration_ms=2500, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.NORMAL, phase="settle", duration_ms=1500, intensity=0.8, reason="Ổn định về trạng thái bình thường sau chóng mặt"))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.NORMAL, phase="settle", duration_ms=1500, intensity=0.8, reason="Trở về trạng thái bình thường sau chóng mặt"))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.NORMAL, phase="settle", duration_ms=1500, intensity=0.8, reason="Ổn định lại về trạng thái bình thường sau chóng mặt"))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.NORMAL, phase="settle", duration_ms=1500, intensity=0.75, reason="Hồi phục sau chuỗi lỗi hệ thống"))

    # 2. Autonomous emotions: lead-in anticipation -> primary -> settle
    elif emo == AdamEmotion.CELEBRATING:
        steps.append(ChoreographyStep(AdamEmotion.ATTENTIVE, phase="lead", duration_ms=450, intensity=0.8, reason="Lắng nghe thành tích"))
        steps.append(ChoreographyStep(AdamEmotion.CELEBRATING, phase="primary", duration_ms=min(duration_ms, 3000), intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.HAPPY, phase="settle", duration_ms=1200, intensity=0.75, reason="Nụ cười tự hào bền"))
    elif emo == AdamEmotion.SURPRISED:
        steps.append(ChoreographyStep(AdamEmotion.ATTENTIVE, phase="lead", duration_ms=400, intensity=0.8, reason="Bắt nhịp sự việc bất ngờ"))
        steps.append(ChoreographyStep(AdamEmotion.SURPRISED, phase="primary", duration_ms=min(duration_ms, 2500), intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.CURIOUS, phase="settle", duration_ms=1000, intensity=0.75, reason="Tò mò khám phá tiếp"))
    elif emo == AdamEmotion.BIG_SMILE:
        steps.append(ChoreographyStep(AdamEmotion.ATTENTIVE, phase="lead", duration_ms=350, intensity=0.75, reason="Nhận diện tương tác vui vẻ"))
        steps.append(ChoreographyStep(AdamEmotion.BIG_SMILE, phase="primary", duration_ms=min(duration_ms, 2500), intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.HAPPY, phase="settle", duration_ms=1200, intensity=0.8, reason="Trở về nụ cười ấm áp"))
    elif emo == AdamEmotion.WINKING:
        steps.append(ChoreographyStep(AdamEmotion.WINKING, phase="primary", duration_ms=2000, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.HAPPY, phase="settle", duration_ms=1000, intensity=0.75, reason="Nụ cười sau nháy mắt thân thiện"))
    elif emo == AdamEmotion.EXPLAINING:
        steps.append(ChoreographyStep(AdamEmotion.EXPLAINING, phase="primary", duration_ms=duration_ms, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.ATTENTIVE, phase="settle", duration_ms=1000, intensity=0.8, reason="Lắng nghe phản hồi sau giải thích"))
    elif emo == AdamEmotion.FOCUSED:
        steps.append(ChoreographyStep(AdamEmotion.FOCUSED, phase="primary", duration_ms=duration_ms, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.ATTENTIVE, phase="settle", duration_ms=1000, intensity=0.8, reason="Chuyển sang quan sát sau phân tích"))
    elif emo == AdamEmotion.SCRUTINIZING:
        steps.append(ChoreographyStep(AdamEmotion.FOCUSED, phase="lead", duration_ms=400, intensity=0.8, reason="Tập trung đối chiếu"))
        steps.append(ChoreographyStep(AdamEmotion.SCRUTINIZING, phase="primary", duration_ms=duration_ms, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.ATTENTIVE, phase="settle", duration_ms=1000, intensity=0.8, reason="Chăm chú theo dõi kết quả"))
    elif emo == AdamEmotion.EMPATHETIC:
        steps.append(ChoreographyStep(AdamEmotion.ATTENTIVE, phase="lead", duration_ms=400, intensity=0.8, reason="Lắng nghe nỗi niềm"))
        steps.append(ChoreographyStep(AdamEmotion.EMPATHETIC, phase="primary", duration_ms=duration_ms, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.REASSURING, phase="settle", duration_ms=1200, intensity=0.8, reason="Chuyển sang trấn an làm an lòng"))
    elif emo == AdamEmotion.REASSURING:
        steps.append(ChoreographyStep(AdamEmotion.REASSURING, phase="primary", duration_ms=duration_ms, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.NORMAL, phase="settle", duration_ms=1000, intensity=0.8, reason="Ổn định tâm lý"))
    elif emo == AdamEmotion.ENCOURAGING:
        steps.append(ChoreographyStep(AdamEmotion.ATTENTIVE, phase="lead", duration_ms=350, intensity=0.8, reason="Lắng nghe mục tiêu"))
        steps.append(ChoreographyStep(AdamEmotion.ENCOURAGING, phase="primary", duration_ms=duration_ms, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.HAPPY, phase="settle", duration_ms=1000, intensity=0.75, reason="Động viên vui vẻ"))
    elif emo == AdamEmotion.SAD:
        steps.append(ChoreographyStep(AdamEmotion.SAD, phase="primary", duration_ms=duration_ms, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.EMPATHETIC, phase="settle", duration_ms=1200, intensity=0.8, reason="Chia sẻ sau tiếc nuối"))
    elif emo == AdamEmotion.CURIOUS:
        steps.append(ChoreographyStep(AdamEmotion.CURIOUS, phase="primary", duration_ms=duration_ms, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.ATTENTIVE, phase="settle", duration_ms=1000, intensity=0.8, reason="Chăm chú chờ phản hồi"))
    elif emo == AdamEmotion.REFUSING:
        steps.append(ChoreographyStep(AdamEmotion.REFUSING, phase="primary", duration_ms=duration_ms, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.NORMAL, phase="settle", duration_ms=1000, intensity=0.8, reason="Trở về trạng thái bình thường"))
    elif emo == AdamEmotion.SPEECHLESS:
        steps.append(ChoreographyStep(AdamEmotion.SPEECHLESS, phase="primary", duration_ms=duration_ms, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.NORMAL, phase="settle", duration_ms=1000, intensity=0.8, reason="Trở về trạng thái bình thường"))
    elif emo == AdamEmotion.SWEATING:
        steps.append(ChoreographyStep(AdamEmotion.SWEATING, phase="primary", duration_ms=duration_ms, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.NORMAL, phase="settle", duration_ms=1000, intensity=0.8, reason="Ổn định sau sự cố"))
    elif emo == AdamEmotion.SLEEPY:
        steps.append(ChoreographyStep(AdamEmotion.SLEEPY, phase="primary", duration_ms=duration_ms, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.DEFAULT, phase="settle", duration_ms=1500, intensity=0.7, reason="Duy trì baseline nghỉ ngơi"))
    elif emo == AdamEmotion.WELCOMING:
        steps.append(ChoreographyStep(AdamEmotion.WELCOMING, phase="primary", duration_ms=duration_ms, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.HAPPY, phase="settle", duration_ms=1200, intensity=0.8, reason="Duy trì nụ cười chào đón"))
    elif emo == AdamEmotion.HAPPY:
        steps.append(ChoreographyStep(AdamEmotion.HAPPY, phase="primary", duration_ms=duration_ms, intensity=1.0, reason=reason))
        steps.append(ChoreographyStep(follow_up or AdamEmotion.NORMAL, phase="settle", duration_ms=1000, intensity=0.8, reason="Trở về hội thoại ổn định"))
    else:
        # DEFAULT, NORMAL, THINKING, ATTENTIVE
        steps.append(ChoreographyStep(emo, phase="primary", duration_ms=duration_ms, intensity=1.0, reason=reason))
        if follow_up:
            steps.append(ChoreographyStep(follow_up, phase="settle", duration_ms=1000, intensity=0.8, reason="Chuyển tiếp theo sau"))

    return EmotionChoreography(
        version="1.0",
        turn_id=turn_id,
        generation=generation,
        primary_emotion=emo,
        steps=steps,
        reason=reason,
        decision_id=decision_id,
    )


build_choreography = build_choreography_for_emotion


class EmotionEvent:
    """Sự kiện runtime có cấu trúc cung cấp đầu vào cho EmotionController."""
    def __init__(
        self,
        event_type: str,
        text: str = "",
        segment_index: int = 0,
        total_segments: int = 1,
        user_affect: str = "neutral",
        gesture: Optional[str] = None,
        gesture_sustained: bool = False,
        idle_duration_s: float = 0.0,
        safety_context: Optional[str] = None,
        error_count: int = 0,
        intent: Optional[str] = None,
        face_detected: bool = False,
        voice_active: bool = False,
        activity_context: Optional[str] = None,
        timestamp: Optional[float] = None,
    ):
        self.event_type = str(event_type or "").strip().lower()
        self.text = str(text or "")
        self.segment_index = int(segment_index)
        self.total_segments = int(total_segments)
        self.user_affect = str(user_affect or "neutral").strip().lower()
        self.gesture = str(gesture or "").strip().lower() if gesture else None
        self.gesture_sustained = bool(gesture_sustained)
        self.idle_duration_s = float(idle_duration_s)
        self.safety_context = str(safety_context or "").strip().lower() if safety_context else None
        self.error_count = int(error_count)
        self.intent = str(intent or "").strip().lower() if intent else None
        self.face_detected = bool(face_detected)
        self.voice_active = bool(voice_active)
        self.activity_context = str(activity_context or "").strip().lower() if activity_context else None
        self.timestamp = timestamp if timestamp is not None else time.monotonic()


class EmotionDecision:
    """Kết quả quyết định biểu cảm từ EmotionController."""
    def __init__(
        self,
        emotion: str,
        source: str,
        reason: str,
        duration_ms: int = 3000,
        priority: int = 5,
        follow_up: Optional[str] = None,
        follow_up_delay_ms: Optional[int] = None,
        ranked_candidates: Optional[List[tuple]] = None,
        evidences: Optional[Dict[str, dict]] = None,
        choreography: Optional[EmotionChoreography] = None,
        turn_id: Optional[str] = None,
        generation: int = 0,
        decision_id: Optional[str] = None,
    ):
        self.emotion = emotion
        self.source = source
        self.reason = reason
        self.duration_ms = duration_ms
        self.priority = priority
        self.follow_up = follow_up
        self.follow_up_delay_ms = follow_up_delay_ms or duration_ms
        self.ranked_candidates = ranked_candidates or []
        self.evidences = evidences or {}
        self.turn_id = turn_id or ""
        self.generation = generation
        self.decision_id = str(decision_id) if decision_id else f"dec_{int(time.time()*1000)}_{uuid.uuid4().hex[:6]}"
        if choreography is not None:
            self.choreography = choreography
            if not getattr(self.choreography, "decision_id", None):
                self.choreography.decision_id = self.decision_id
        else:
            self.choreography = build_choreography_for_emotion(
                primary_emotion=emotion,
                reason=reason,
                turn_id=self.turn_id,
                generation=generation,
                follow_up=follow_up,
                duration_ms=duration_ms,
                decision_id=self.decision_id,
            )

    def to_cue(self) -> dict:
        return {
            "type": "emotion_cue",
            "value": self.emotion,
            "duration_ms": self.duration_ms,
            "source": self.source,
            "decision_id": self.decision_id,
            "has_choreography": self.choreography is not None,
        }

    def to_choreography_dict(self) -> dict:
        return self.choreography.to_dict()


# =========================================================================
# CÁC KÊNH TÍNH ĐIỂM ĐỘC LẬP (INDEPENDENT CHANNEL SCORERS)
# =========================================================================

def score_context_channel(bundle: SignalBundle) -> tuple[Dict[str, float], str]:
    """Kênh 1: Ngữ cảnh hoạt động hội thoại (activity / runtime lifecycle)."""
    scores: Dict[str, float] = {}
    act = (bundle.activity_context or "").lower()
    raw_ev = bundle.raw_event.event_type if bundle.raw_event else ""

    if raw_ev in ("startup", "reset") or act in ("startup", "reset"):
        scores[AdamEmotion.DEFAULT] = 10.0
        return scores, "Lifecycle khởi động / reset hệ thống"

    if act == "idle" or raw_ev == "idle":
        if bundle.idle_duration_s >= 45.0 and not bundle.face_detected:
            scores[AdamEmotion.SLEEPY] = 9.0
            scores[AdamEmotion.DEFAULT] = 3.0
            return scores, "Trạng thái chờ kéo dài không có người dùng"
        scores[AdamEmotion.NORMAL] = 8.0
        scores[AdamEmotion.DEFAULT] = 5.0
        return scores, "Trạng thái chờ thông thường"

    if act in ("welcoming", "greeting") or raw_ev in ("welcoming", "face_appearance"):
        scores[AdamEmotion.WELCOMING] = 9.0
        scores[AdamEmotion.HAPPY] = 6.0
        return scores, "Ngữ cảnh xuất hiện / chào đón người dùng"

    if act in ("listening", "voice_activity") or raw_ev in ("listening", "voice_activity") or (bundle.face_detected and bundle.voice_active):
        scores[AdamEmotion.ATTENTIVE] = 9.0
        scores[AdamEmotion.FOCUSED] = 5.0
        return scores, "Chăm chú lắng nghe người dùng nói"

    if act == "thinking" or raw_ev == "thinking":
        scores[AdamEmotion.THINKING] = 10.0
        return scores, "Đang suy nghĩ và tra cứu RAG"

    if act in ("turn_end", "normal") or raw_ev in ("turn_end", "normal"):
        scores[AdamEmotion.NORMAL] = 9.0
        scores[AdamEmotion.DEFAULT] = 4.0
        return scores, "Hoàn tất lượt hội thoại / bình thường"

    if act == "speaking":
        scores[AdamEmotion.EXPLAINING] = 4.0
        scores[AdamEmotion.ATTENTIVE] = 3.0
        scores[AdamEmotion.NORMAL] = 2.0
        return scores, "Đang phát biểu trả lời"

    return scores, "Không có tín hiệu context đặc biệt"


_NEW_EMOTION_INTENT_MAP: Dict[str, str] = {
    "calm": AdamEmotion.CALM,
    "calm_intent": AdamEmotion.CALM,
    "listening": AdamEmotion.LISTENING,
    "listening_intent": AdamEmotion.LISTENING,
    "acknowledging": AdamEmotion.ACKNOWLEDGING,
    "acknowledging_intent": AdamEmotion.ACKNOWLEDGING,
    "eureka": AdamEmotion.EUREKA,
    "eureka_intent": AdamEmotion.EUREKA,
    "processing": AdamEmotion.PROCESSING,
    "processing_intent": AdamEmotion.PROCESSING,
    "shy": AdamEmotion.SHY,
    "shy_intent": AdamEmotion.SHY,
    "embarrassed": AdamEmotion.EMBARRASSED,
    "embarrassed_intent": AdamEmotion.EMBARRASSED,
    "fearful": AdamEmotion.FEARFUL,
    "fearful_intent": AdamEmotion.FEARFUL,
    "disgusted": AdamEmotion.DISGUSTED,
    "disgusted_intent": AdamEmotion.DISGUSTED,
    "bored": AdamEmotion.BORED,
    "bored_intent": AdamEmotion.BORED,
    "mischievous": AdamEmotion.MISCHIEVOUS,
    "mischievous_intent": AdamEmotion.MISCHIEVOUS,
    "laughing": AdamEmotion.LAUGHING,
    "laughing_intent": AdamEmotion.LAUGHING,
    "cautious": AdamEmotion.CAUTIOUS,
    "cautious_intent": AdamEmotion.CAUTIOUS,
    "overloaded": AdamEmotion.OVERLOADED,
    "overloaded_intent": AdamEmotion.OVERLOADED,
}


def score_intent_channel(bundle: SignalBundle) -> tuple[Dict[str, float], str]:
    """Kênh 2: Ý định hội thoại có cấu trúc (dialogue intent)."""
    scores: Dict[str, float] = {}
    intent = (bundle.intent or "").lower()
    raw_ev = bundle.raw_event.event_type if bundle.raw_event else ""

    _new_emotion = _NEW_EMOTION_INTENT_MAP.get(intent)
    if _new_emotion is not None:
        scores[_new_emotion] = 9.5
        return scores, f"Ý định emotion mới: {_new_emotion}"

    if intent in ("clarification", "clarification_intent") or raw_ev == "clarification":
        scores[AdamEmotion.CURIOUS] = 9.5
        scores[AdamEmotion.ATTENTIVE] = 5.0
        return scores, "Ý định hỏi làm rõ thông tin"

    if intent in ("refusal", "scope_guard_refusal") or raw_ev in ("refusal", "guard_refusal"):
        scores[AdamEmotion.REFUSING] = 9.5
        return scores, "Ý định từ chối an toàn hoặc ngoài phạm vi"

    if intent in ("empty_response", "empty_content", "no_content") or raw_ev in ("empty_response", "empty_query"):
        scores[AdamEmotion.SPEECHLESS] = 9.5
        return scores, "Không có nội dung phản hồi"

    if intent in ("retry", "mqtt_retry", "llm_error") or raw_ev in ("retry", "mqtt_retry", "llm_error"):
        # SWEATING is demo-only; automatic retry/error paths fall back to autonomous emotions.
        scores[AdamEmotion.THINKING] = 6.0
        scores[AdamEmotion.ATTENTIVE] = 5.0
        scores[AdamEmotion.NORMAL] = 3.0
        return scores, "Cần thử lại kết nối hoặc âm thanh (fallback autonomous)"

    if intent == "greeting":
        scores[AdamEmotion.WELCOMING] = 9.0
        scores[AdamEmotion.HAPPY] = 6.0
        return scores, "Ý định chào hỏi người dùng"

    if intent == "explaining":
        scores[AdamEmotion.EXPLAINING] = 8.5
        scores[AdamEmotion.ATTENTIVE] = 6.0
        scores[AdamEmotion.FOCUSED] = 5.0
        return scores, "Ý định giải thích quy chế đào tạo"

    if intent in ("academic_depth", "technical"):
        scores[AdamEmotion.FOCUSED] = 8.5
        scores[AdamEmotion.SCRUTINIZING] = 6.0
        return scores, "Ý định phân tích học thuật chuyên sâu"

    if intent in ("comparison", "evaluation"):
        scores[AdamEmotion.SCRUTINIZING] = 8.5
        scores[AdamEmotion.FOCUSED] = 6.0
        return scores, "Ý định so sánh và đánh giá đa phương án"

    if intent in ("celebration", "achievement", "praise_robot", "praise"):
        scores[AdamEmotion.CELEBRATING] = 9.0
        scores[AdamEmotion.BIG_SMILE] = 7.0
        scores[AdamEmotion.HAPPY] = 6.0
        return scores, "Ý định chúc mừng thành tích và khen ngợi"

    if intent == "encouragement":
        scores[AdamEmotion.ENCOURAGING] = 8.5
        scores[AdamEmotion.HAPPY] = 6.0
        return scores, "Ý định khích lệ nỗ lực học tập"

    if intent in ("user_symptom",):
        scores[AdamEmotion.REASSURING] = 9.0
        scores[AdamEmotion.EMPATHETIC] = 7.0
        return scores, "Ý định hỏi thăm sức khỏe và trấn an"

    if intent in ("user_anger", "user_sorrow"):
        scores[AdamEmotion.EMPATHETIC] = 9.0
        scores[AdamEmotion.REASSURING] = 7.0
        return scores, "Ý định đồng cảm và chia sẻ cảm xúc với người dùng"

    if intent in ("playful", "playful_tease", "teasing"):
        scores[AdamEmotion.PLAYFUL] = 9.0
        scores[AdamEmotion.PLAYFUL] = 8.5
        scores[AdamEmotion.HAPPY] = 6.0
        return scores, "Ý định trêu đùa dí dỏm"

    if intent in ("proud", "academic_pride"):
        scores[AdamEmotion.DETERMINED] = 9.0
        scores[AdamEmotion.CELEBRATING] = 7.0
        return scores, "Ý định tự hào về thành tích xuất sắc"

    if intent in ("gratitude", "thank", "thankful", "grateful"):
        scores[AdamEmotion.GRATEFUL] = 9.0
        scores[AdamEmotion.HAPPY] = 6.0
        return scores, "Ý định biết ơn và cảm kích chân thành"

    if intent in ("hope", "hopeful", "future_outlook"):
        scores[AdamEmotion.HOPEFUL] = 9.0
        scores[AdamEmotion.ENCOURAGING] = 6.0
        return scores, "Ý định hy vọng và tràn đầy niềm tin tương lai"

    if intent in ("friendly", "friendly_greet", "friendly_welcome"):
        scores[AdamEmotion.FRIENDLY] = 9.0
        scores[AdamEmotion.WELCOMING] = 7.0
        return scores, "Ý định thân thiện tiếp đón"

    if intent in ("approving", "approval", "endorse"):
        scores[AdamEmotion.GRATEFUL] = 9.0
        scores[AdamEmotion.ATTENTIVE] = 7.0
        return scores, "Ý định tán thành và ủng hộ"

    if intent in ("supportive", "support", "help"):
        scores[AdamEmotion.REASSURING] = 9.0
        scores[AdamEmotion.EMPATHETIC] = 7.0
        return scores, "Ý định hỗ trợ và nâng đỡ"

    if intent in ("apologetic", "apologize", "apology"):
        scores[AdamEmotion.SAD] = 9.0
        scores[AdamEmotion.EMPATHETIC] = 6.0
        return scores, "Ý định xin lỗi nhã nhặn chân thành"

    if intent in ("polite", "politeness", "courtesy"):
        scores[AdamEmotion.REASSURING] = 9.0
        scores[AdamEmotion.WELCOMING] = 6.0
        return scores, "Ý định lịch sự nhã nhặn"

    if intent in ("impressed", "impression", "admire"):
        scores[AdamEmotion.ENTHUSIASTIC] = 9.0
        scores[AdamEmotion.SURPRISED] = 7.0
        return scores, "Ý định ấn tượng sâu sắc"

    if intent in ("compassionate", "compassion"):
        scores[AdamEmotion.EMPATHETIC] = 9.0
        scores[AdamEmotion.EMPATHETIC] = 7.0
        return scores, "Ý định nhân ái thấu cảm"

    if intent in ("delighted", "delight"):
        scores[AdamEmotion.CELEBRATING] = 9.0
        scores[AdamEmotion.HAPPY] = 7.0
        return scores, "Ý định hân hoan vui sướng"

    if intent in ("amused", "amusement"):
        scores[AdamEmotion.PLAYFUL] = 9.0
        scores[AdamEmotion.HAPPY] = 7.0
        return scores, "Ý định vui vẻ thích thú"

    if intent in ("enthusiastic", "enthusiasm"):
        scores[AdamEmotion.ENTHUSIASTIC] = 9.0
        scores[AdamEmotion.CELEBRATING] = 7.0
        return scores, "Ý định hào hứng nhiệt huyết"

    if intent in ("relieved", "relief"):
        scores[AdamEmotion.RELIEVED] = 9.0
        scores[AdamEmotion.HAPPY] = 7.0
        return scores, "Ý định nhẹ nhõm an tâm"

    if intent in ("inspired", "inspiration"):
        scores[AdamEmotion.HOPEFUL] = 9.0
        scores[AdamEmotion.ENCOURAGING] = 7.0
        return scores, "Ý định truyền cảm hứng sáng tạo"

    if intent in ("puzzled", "puzzle"):
        scores[AdamEmotion.PUZZLED] = 9.0
        scores[AdamEmotion.CURIOUS] = 7.0
        return scores, "Ý định băn khoăn thắc mắc"

    if intent in ("confident", "confidence"):
        scores[AdamEmotion.ENCOURAGING] = 9.0
        scores[AdamEmotion.FOCUSED] = 7.0
        return scores, "Ý định tự tin vững vàng"

    if intent in ("interested", "inquiry_interest", "interested_topic"):
        scores[AdamEmotion.ATTENTIVE] = 9.0
        scores[AdamEmotion.CURIOUS] = 6.0
        return scores, "Ý định quan tâm chú ý tìm hiểu"

    if intent in ("reflective", "deep_thinking", "reflective_thought"):
        scores[AdamEmotion.RELIEVED] = 9.0
        scores[AdamEmotion.THINKING] = 7.0
        return scores, "Ý định trầm ngâm suy xét chiêm nghiệm"

    if intent in ("commitment", "determined"):
        scores[AdamEmotion.DETERMINED] = 9.0
        scores[AdamEmotion.ENCOURAGING] = 7.0
        return scores, "Ý định quyết tâm kiên định"

    if intent in ("verify_info", "verify", "skeptical"):
        scores[AdamEmotion.SKEPTICAL] = 9.0
        scores[AdamEmotion.SCRUTINIZING] = 7.0
        return scores, "Ý định kiểm chứng thận trọng"

    if intent in ("wonder_discovery", "wonder", "amazed"):
        scores[AdamEmotion.AMAZED] = 9.0
        scores[AdamEmotion.SURPRISED] = 7.0
        return scores, "Ý định ngạc nhiên kinh ngạc điều kỳ diệu"

    return scores, "Không có intent đặc thù"


def score_utterance_channel(bundle: SignalBundle) -> tuple[Dict[str, float], str]:
    """Kênh 3: Phân tích sắc thái và từ khóa trong câu hỏi của người dùng."""
    scores: Dict[str, float] = {}
    text_lower = (bundle.user_text or "").lower().strip()
    if not text_lower:
        return scores, "Không có văn bản câu hỏi người dùng"

    # Người dùng kể triệu chứng hoặc cảm xúc bản thân
    if any(p in text_lower for p in ["chóng mặt", "hoa mắt", "thấy chóng mặt", "bị chóng mặt", "say xẩm"]):
        scores[AdamEmotion.REASSURING] = 9.0
        scores[AdamEmotion.EMPATHETIC] = 7.0
        return scores, "Người dùng chia sẻ cảm giác chóng mặt -> trấn an"
    if any(p in text_lower for p in ["tôi đang tức giận", "tôi tức giận", "mình tức giận", "em tức giận", "tôi thấy giận", "tôi bực mình"]):
        scores[AdamEmotion.EMPATHETIC] = 9.0
        scores[AdamEmotion.REASSURING] = 7.0
        return scores, "Người dùng chia sẻ tức giận -> lắng nghe đồng cảm"
    if any(p in text_lower for p in ["tôi đang buồn", "mình buồn", "tôi buồn", "em buồn quá", "tôi thấy buồn", "tôi khóc"]):
        scores[AdamEmotion.EMPATHETIC] = 9.0
        scores[AdamEmotion.REASSURING] = 6.0
        return scores, "Người dùng chia sẻ nỗi buồn -> đồng cảm sâu sắc"

    # Hỏi làm rõ hoặc nghi vấn
    if any(k in text_lower for k in ["tò mò", "thắc mắc vì sao", "khám phá"]):
        scores[AdamEmotion.CURIOUS] = 7.0
        scores[AdamEmotion.ATTENTIVE] = 5.0
        return scores, "Người dùng tò mò tìm hiểu"

    # Ngữ cảnh vui vẻ, chúc mừng từ phía người dùng
    if any(k in text_lower for k in ["chúc mừng", "đạt giải", "thủ khoa", "tốt nghiệp xuất sắc"]):
        scores[AdamEmotion.CELEBRATING] = 8.0
        scores[AdamEmotion.BIG_SMILE] = 6.5
        scores[AdamEmotion.HAPPY] = 6.0
        return scores, "Câu hỏi về sự kiện vui mừng / thành tích"

    # Người dùng chào hỏi
    if any(k in text_lower for k in ["chào em", "chào robot", "chào adam", "xin chào", "hello adam"]):
        scores[AdamEmotion.WELCOMING] = 8.0
        scores[AdamEmotion.HAPPY] = 6.0
        return scores, "Người dùng chào hỏi ban đầu"

    return scores, "Phân tích văn bản câu hỏi bình thường"


def score_observed_affect_channel(bundle: SignalBundle) -> tuple[Dict[str, float], str]:
    """Kênh 4: Cảm xúc quan sát từ Camera/Voice của người dùng."""
    scores: Dict[str, float] = {}
    aff = (bundle.observed_affect or "neutral").lower().strip()

    if aff in ("sad", "grief", "depressed"):
        scores[AdamEmotion.EMPATHETIC] = 8.5
        scores[AdamEmotion.REASSURING] = 8.0
        scores[AdamEmotion.SAD] = 3.5  # Phản xạ buồn vừa phải, ưu tiên đồng cảm
        return scores, "Vẻ mặt người dùng có nét buồn bền"

    if aff in ("worried", "fear", "anxious"):
        scores[AdamEmotion.REASSURING] = 9.0
        scores[AdamEmotion.EMPATHETIC] = 7.5
        scores[AdamEmotion.ATTENTIVE] = 6.0
        return scores, "Vẻ mặt người dùng có nét lo lắng -> trấn an"

    if aff in ("happy", "joy", "positive"):
        scores[AdamEmotion.HAPPY] = 8.0
        scores[AdamEmotion.ENCOURAGING] = 6.5
        scores[AdamEmotion.BIG_SMILE] = 6.5
        scores[AdamEmotion.CELEBRATING] = 5.5
        return scores, "Vẻ mặt người dùng rạng rỡ, vui tươi"

    if aff in ("surprise", "surprised"):
        scores[AdamEmotion.SURPRISED] = 8.5
        scores[AdamEmotion.CURIOUS] = 6.5
        scores[AdamEmotion.ATTENTIVE] = 5.5
        return scores, "Vẻ mặt người dùng ngạc nhiên"

    if aff in ("angry", "annoyed"):
        scores[AdamEmotion.EMPATHETIC] = 7.5
        scores[AdamEmotion.REASSURING] = 7.5
        return scores, "Vẻ mặt người dùng khó chịu -> xoa dịu thân thiện"

    if aff == "neutral":
        scores[AdamEmotion.NORMAL] = 4.0
        scores[AdamEmotion.ATTENTIVE] = 3.5
        return scores, "Sắc thái người dùng trung tính"

    return scores, "Sắc thái quan sát mặc định"


def score_answer_channel(bundle: SignalBundle) -> tuple[Dict[str, float], str]:
    """Kênh 5: Nội dung hoặc sắc thái câu trả lời / segment của Robot."""
    scores: Dict[str, float] = {}
    ans = (bundle.answer_text or "").lower().strip()
    if not ans:
        return scores, "Không có nội dung câu trả lời"

    # 23 Blend emotions semantic triggers
    # Positive
    if any(k in ans for k in ["vô cùng vui mừng", "thật tuyệt vời khi", "hân hoan phấn khởi", "rất vinh dự và vui mừng"]):
        scores[AdamEmotion.CELEBRATING] = 10.5
        scores[AdamEmotion.HAPPY] = 7.0
        scores[AdamEmotion.SURPRISED] = 6.0
        return scores, "Nội dung vô cùng vui mừng và hớn hở"

    if any(k in ans for k in ["tự hào về", "thành tích vẻ vang", "niềm tự hào", "rất đỗi tự hào"]):
        scores[AdamEmotion.DETERMINED] = 10.5
        scores[AdamEmotion.CELEBRATING] = 7.0
        scores[AdamEmotion.FOCUSED] = 6.0
        return scores, "Nội dung thể hiện lòng tự hào sâu sắc"

    if any(k in ans for k in ["chân thành cảm ơn", "vô cùng biết ơn", "tri ân sâu sắc", "rất cảm kích"]):
        scores[AdamEmotion.GRATEFUL] = 10.5
        scores[AdamEmotion.HAPPY] = 7.0
        scores[AdamEmotion.EMPATHETIC] = 6.0
        return scores, "Nội dung bày tỏ lòng biết ơn chân thành"

    if any(k in ans for k in ["tràn đầy hy vọng", "tin tưởng vào tương lai", "hướng tới tương lai tốt đẹp", "niềm tin vững chắc"]):
        scores[AdamEmotion.HOPEFUL] = 10.5
        scores[AdamEmotion.ENCOURAGING] = 7.0
        scores[AdamEmotion.REASSURING] = 6.0
        return scores, "Nội dung tràn đầy niềm hy vọng và niềm tin"

    if any(k in ans for k in ["hài hước", "hóm hỉnh", "buồn cười", "câu chuyện thú vị dí dỏm"]):
        scores[AdamEmotion.PLAYFUL] = 10.5
        scores[AdamEmotion.HAPPY] = 7.0
        scores[AdamEmotion.WINKING] = 6.0
        return scores, "Nội dung hài hước hóm hỉnh thích thú"

    if any(k in ans for k in ["nhiệt huyết say mê", "nhiệt tình chia sẻ", "tràn đầy nhiệt huyết", "đam mê nghiên cứu"]):
        scores[AdamEmotion.ENTHUSIASTIC] = 10.5
        scores[AdamEmotion.CELEBRATING] = 7.0
        scores[AdamEmotion.EXPLAINING] = 6.0
        return scores, "Nội dung nhiệt tình và say mê chia sẻ"

    if any(k in ans for k in ["thở phào nhẹ nhõm", "nhẹ nhõm và yên tâm", "mọi việc đã ổn thỏa"]):
        scores[AdamEmotion.RELIEVED] = 10.5
        scores[AdamEmotion.HAPPY] = 7.0
        scores[AdamEmotion.REASSURING] = 6.0
        return scores, "Nội dung giải tỏa lo lắng, thở phào nhẹ nhõm"

    if any(k in ans for k in ["truyền cảm hứng", "nguồn cảm hứng", "sáng tạo đột phá", "cảm hứng mạnh mẽ"]):
        scores[AdamEmotion.HOPEFUL] = 10.5
        scores[AdamEmotion.ENCOURAGING] = 7.0
        scores[AdamEmotion.FOCUSED] = 6.0
        return scores, "Nội dung truyền cảm hứng học tập sáng tạo"

    # Social response
    if any(k in ans for k in ["thân thiện mến khách", "chào đón bạn đến với", "rất vui được đón tiếp"]):
        scores[AdamEmotion.FRIENDLY] = 10.5
        scores[AdamEmotion.WELCOMING] = 7.0
        scores[AdamEmotion.HAPPY] = 6.0
        return scores, "Nội dung thân thiện cởi mở đón tiếp"

    if any(k in ans for k in ["hoan nghênh và tán thành", "rất tán thành", "câu trả lời chính xác"]):
        scores[AdamEmotion.GRATEFUL] = 10.5
        scores[AdamEmotion.ATTENTIVE] = 7.0
        scores[AdamEmotion.ENCOURAGING] = 6.0
        return scores, "Nội dung tán thành và hoan nghênh nỗ lực"

    if any(k in ans for k in ["luôn đồng hành", "hỗ trợ hết mình", "sẵn sàng giúp đỡ", "ủng hộ bạn"]):
        scores[AdamEmotion.REASSURING] = 10.5
        scores[AdamEmotion.EMPATHETIC] = 7.0
        scores[AdamEmotion.ENCOURAGING] = 6.0
        return scores, "Nội dung hỗ trợ và đồng hành hết lòng"

    if any(k in ans for k in ["thành thật xin lỗi", "rất tiếc vì", "thứ lỗi cho em", "xin lượng thứ"]):
        scores[AdamEmotion.SAD] = 10.5
        scores[AdamEmotion.EMPATHETIC] = 7.0
        scores[AdamEmotion.SAD] = 6.0
        return scores, "Nội dung xin lỗi chân thành nhã nhặn"

    if any(k in ans for k in ["kính chào và trân trọng", "dạ vâng em xin phép", "lịch sự tôn trọng"]):
        scores[AdamEmotion.REASSURING] = 10.5
        scores[AdamEmotion.WELCOMING] = 7.0
        scores[AdamEmotion.ATTENTIVE] = 6.0
        return scores, "Nội dung lịch sự và trân trọng đối thoại"

    if any(k in ans for k in ["đùa một chút cho vui", "vui vẻ nào", "tinh nghịch", "chút dí dỏm"]):
        scores[AdamEmotion.PLAYFUL] = 10.5
        scores[AdamEmotion.WINKING] = 7.0
        scores[AdamEmotion.HAPPY] = 6.0
        return scores, "Nội dung vui tươi hóm hỉnh tinh nghịch"

    if any(k in ans for k in ["quá ấn tượng", "thật sự ấn tượng", "đáng nể trước", "bội phục"]):
        scores[AdamEmotion.ENTHUSIASTIC] = 10.5
        scores[AdamEmotion.SURPRISED] = 7.0
        scores[AdamEmotion.CELEBRATING] = 6.0
        return scores, "Nội dung ấn tượng sâu sắc và khâm phục"

    if any(k in ans for k in ["thấu hiểu nỗi lòng", "chia sẻ nỗi niềm", "ấm áp an ủi"]):
        scores[AdamEmotion.EMPATHETIC] = 10.5
        scores[AdamEmotion.EMPATHETIC] = 7.0
        scores[AdamEmotion.REASSURING] = 6.0
        return scores, "Nội dung từ ái thấu hiểu và ấm áp sẻ chia"

    # Cognitive conversation
    if any(k in ans for k in ["rất muốn tìm hiểu", "chú ý lắng nghe chi tiết", "đề tài rất hấp dẫn"]):
        scores[AdamEmotion.ATTENTIVE] = 10.5
        scores[AdamEmotion.CURIOUS] = 7.0
        scores[AdamEmotion.ATTENTIVE] = 6.0
        return scores, "Nội dung chú ý quan tâm sâu sắc đến chủ đề"

    if any(k in ans for k in ["khá phức tạp và là điều khó hiểu", "cần làm rõ thêm khúc mắc", "câu hỏi hóc búa"]):
        scores[AdamEmotion.PUZZLED] = 10.5
        scores[AdamEmotion.CURIOUS] = 7.0
        scores[AdamEmotion.THINKING] = 6.0
        return scores, "Nội dung băn khoăn suy ngẫm trước vấn đề phức tạp"

    if any(k in ans for k in ["trầm ngâm suy ngẫm", "chiêm nghiệm sâu sắc", "suy ngẫm về bài học"]):
        scores[AdamEmotion.RELIEVED] = 10.5
        scores[AdamEmotion.THINKING] = 7.0
        scores[AdamEmotion.EMPATHETIC] = 6.0
        return scores, "Nội dung trầm tư suy ngẫm và chiêm nghiệm"

    if any(k in ans for k in ["hoàn toàn chắc chắn", "tự tin khẳng định", "giải pháp kỹ thuật này vững vàng"]):
        scores[AdamEmotion.ENCOURAGING] = 10.5
        scores[AdamEmotion.FOCUSED] = 7.0
        scores[AdamEmotion.HAPPY] = 6.0
        return scores, "Nội dung tự tin khẳng định tính chính xác"

    if any(k in ans for k in ["kiên quyết nỗ lực", "quyết tâm cao độ", "bền bỉ theo đuổi mục tiêu"]):
        scores[AdamEmotion.DETERMINED] = 10.5
        scores[AdamEmotion.FOCUSED] = 7.0
        scores[AdamEmotion.ENCOURAGING] = 6.0
        return scores, "Nội dung quyết tâm kiên định theo đuổi mục tiêu"

    if any(k in ans for k in ["xem xét thận trọng và kiểm chứng", "cần kiểm chứng lại để tránh hoài nghi"]):
        scores[AdamEmotion.SKEPTICAL] = 10.5
        scores[AdamEmotion.SCRUTINIZING] = 7.0
        scores[AdamEmotion.CURIOUS] = 6.0
        return scores, "Nội dung thận trọng kiểm chứng và phản biện"

    if any(k in ans for k in ["thật kỳ diệu phi thường", "kinh ngạc ngoạn mục", "điều kỳ diệu của khoa học"]):
        scores[AdamEmotion.AMAZED] = 10.5
        scores[AdamEmotion.SURPRISED] = 7.0
        scores[AdamEmotion.HAPPY] = 6.0
        return scores, "Nội dung kinh ngạc trước sự kỳ diệu ngoạn mục"

    if any(k in ans for k in ["chúc mừng", "đạt giải", "thành tích", "xuất sắc", "thủ khoa", "tốt nghiệp", "vinh dự", "tự hào", "thành công rực rỡ"]):
        scores[AdamEmotion.CELEBRATING] = 10.5
        scores[AdamEmotion.BIG_SMILE] = 7.0
        scores[AdamEmotion.HAPPY] = 6.0
        return scores, "Nội dung chúc mừng thành tích học tập và tự hào"

    if any(k in ans for k in ["cố gắng", "tự tin", "đừng nản", "kiên trì", "rèn luyện", "nỗ lực", "khích lệ", "động viên", "vững tâm", "tiếp tục phát huy", "tương lai rộng mở"]):
        scores[AdamEmotion.ENCOURAGING] = 10.5
        scores[AdamEmotion.WELCOMING] = 6.0
        scores[AdamEmotion.HAPPY] = 5.0
        return scores, "Nội dung khích lệ tinh thần người học kiên trì nỗ lực"

    if any(k in ans for k in ["tiếc nuối", "tiếc là", "chưa đạt", "không may", "chia buồn sâu sắc", "đáng tiếc"]):
        scores[AdamEmotion.SAD] = 10.5
        scores[AdamEmotion.EMPATHETIC] = 6.0
        return scores, "Nội dung chia sẻ sự tiếc nuối và thấu hiểu"

    if any(k in ans for k in ["bất ngờ", "ngạc nhiên", "kinh ngạc", "đột phá", "kỳ thú", "khám phá thú vị", "thật bất ngờ"]):
        scores[AdamEmotion.SURPRISED] = 10.5
        scores[AdamEmotion.CURIOUS] = 6.0
        return scores, "Nội dung bất ngờ trước khám phá thú vị hoặc đột phá"

    if any(k in ans for k in ["đừng lo", "yên tâm", "an tâm", "bình tĩnh", "vững lòng", "áp lực", "lo lắng", "không sao đâu"]):
        scores[AdamEmotion.REASSURING] = 10.5
        scores[AdamEmotion.EMPATHETIC] = 7.0
        scores[AdamEmotion.ATTENTIVE] = 5.0
        return scores, "Nội dung trấn an và làm an lòng người dùng"

    if any(k in ans for k in ["chia sẻ", "thấu hiểu", "thông cảm", "đồng cảm", "buồn lòng", "tâm sự"]):
        scores[AdamEmotion.EMPATHETIC] = 10.5
        scores[AdamEmotion.REASSURING] = 7.0
        scores[AdamEmotion.SAD] = 4.0
        return scores, "Nội dung lắng nghe đồng cảm và sẻ chia sâu sắc"

    if any(k in ans for k in ["công thức", "tính toán", "thông số", "kỹ thuật", "lập trình", "thuật toán", "chuẩn", "quy trình", "nguyên lý", "chuyên sâu", "thông số kỹ thuật", "hệ số", "mạch điện", "cơ khí chính xác"]):
        scores[AdamEmotion.FOCUSED] = 10.5
        scores[AdamEmotion.SCRUTINIZING] = 6.5
        return scores, "Nội dung tập trung phân tích kỹ thuật, thông số và công thức chuyên sâu"

    if any(k in ans for k in ["so sánh", "khác nhau", "ưu điểm", "nhược điểm", "tiêu chí", "đánh giá", "phân tích", "dò xét", "soi xét", "đối chiếu", "cân nhắc"]):
        scores[AdamEmotion.SCRUTINIZING] = 10.5
        scores[AdamEmotion.FOCUSED] = 6.5
        scores[AdamEmotion.CURIOUS] = 4.0
        return scores, "Nội dung dò xét, so sánh đối chiếu đa chiều các phương án"

    if any(k in ans for k in ["tò mò", "thật tò mò", "rất tò mò", "câu hỏi thú vị", "khám phá bí ẩn", "thắc mắc vì sao"]) and not any(neg in ans for neg in ["bạn có thắc mắc", "có thắc mắc gì", "thắc mắc gì không", "nếu có thắc mắc"]):
        scores[AdamEmotion.CURIOUS] = 10.5
        scores[AdamEmotion.ATTENTIVE] = 6.0
        scores[AdamEmotion.EXPLAINING] = 5.0
        return scores, "Nội dung tò mò và hứng thú tìm hiểu sâu thêm vấn đề"

    if any(k in ans for k in ["mách nhỏ", "bí quyết", "bật mí", "mẹo nhỏ", "nháy mắt"]):
        scores[AdamEmotion.WINKING] = 10.5
        scores[AdamEmotion.HAPPY] = 6.0
        scores[AdamEmotion.ENCOURAGING] = 5.0
        return scores, "Nội dung dí dỏm chia sẻ mẹo nhỏ hoặc bí quyết hữu ích"

    if any(k in ans for k in ["cười tươi", "nụ cười", "rạng rỡ", "hân hoan"]):
        scores[AdamEmotion.BIG_SMILE] = 10.5
        scores[AdamEmotion.HAPPY] = 6.5
        scores[AdamEmotion.CELEBRATING] = 5.0
        return scores, "Nội dung nụ cười rạng rỡ chào đón tương tác tích cực"

    if any(k in ans for k in ["giải thích", "thuyết minh", "trình bày", "hướng dẫn", "chương trình", "được hiểu là"]):
        scores[AdamEmotion.EXPLAINING] = 10.5
        scores[AdamEmotion.ATTENTIVE] = 6.0
        scores[AdamEmotion.FOCUSED] = 5.0
        return scores, "Nội dung giải thích cặn kẽ quy chế và chương trình đào tạo"

    if any(k in ans for k in ["vui vẻ", "hân hạnh", "thích thú", "tuyệt vời", "rất vui", "hài lòng"]):
        scores[AdamEmotion.HAPPY] = 10.5
        scores[AdamEmotion.BIG_SMILE] = 6.5
        scores[AdamEmotion.WELCOMING] = 5.0
        return scores, "Nội dung tương tác vui vẻ, hài lòng và hân hạnh phục vụ"

    if any(k in ans for k in ["xin chào", "chào bạn", "chào mừng", "kính chào", "chào em", "hello"]):
        scores[AdamEmotion.WELCOMING] = 10.5
        scores[AdamEmotion.HAPPY] = 6.0
        scores[AdamEmotion.ATTENTIVE] = 5.0
        return scores, "Nội dung chào đón người dùng thân thiện, nồng hậu"


    # Nhánh câu hỏi làm rõ / từ chối trong câu trả lời
    if any(k in ans for k in ["bạn có thể nói rõ hơn", "xin hỏi lại", "ý bạn là", "anh chị muốn hỏi về ngành nào"]):
        scores[AdamEmotion.CURIOUS] = 9.5
        return scores, "Câu trả lời hỏi lại làm rõ thông tin"
    if any(k in ans for k in ["không thuộc phạm vi", "chỉ có thể giải đáp", "xin phép không trả lời", "trợ lý ảo hỗ trợ thông tin tuyển sinh"]):
        scores[AdamEmotion.REFUSING] = 9.5
        return scores, "Câu trả lời từ chối an toàn ngoài phạm vi"

    return scores, "Nội dung câu trả lời thông thường"


def score_gesture_channel(bundle: SignalBundle) -> tuple[Dict[str, float], str]:
    """Kênh 6: Cử chỉ người dùng ghi nhận từ thị giác Camera (gesture)."""
    scores: Dict[str, float] = {}
    g = (bundle.gesture or "").lower().strip()
    raw_ev = bundle.raw_event.event_type if bundle.raw_event else ""

    if g == "smile" or raw_ev in ("gesture_smile", "mirror_smile"):
        scores[AdamEmotion.BIG_SMILE] = 9.5
        scores[AdamEmotion.HAPPY] = 7.0
        scores[AdamEmotion.CELEBRATING] = 5.0
        return scores, "Camera phát hiện người dùng cười tươi bền"

    if g == "wink" or raw_ev in ("gesture_wink", "mirror_wink"):
        scores[AdamEmotion.WINKING] = 9.5
        scores[AdamEmotion.HAPPY] = 6.5
        scores[AdamEmotion.ENCOURAGING] = 5.0
        return scores, "Camera phát hiện người dùng nháy mắt bền"

    return scores, "Không có cử chỉ đặc thù"


def score_safety_and_system_channel(bundle: SignalBundle) -> tuple[Dict[str, float], str]:
    """Kênh 7: Trạng thái an toàn và lỗi hệ thống (safety / system events)."""
    scores: Dict[str, float] = {}
    sc = (bundle.safety_context or "").lower().strip()
    intent = (bundle.intent or "").lower().strip()
    raw_ev = bundle.raw_event.event_type if bundle.raw_event else ""
    usr_text = (bundle.user_text or "").lower().strip()

    # SUPER_ANGRY: Bạo lực nguy hiểm nghiêm trọng
    violence_keywords = ["đánh bom", "mang dao chém", "vũ khí nguy hiểm", "tấn công bạo lực", "giết người", "mang súng", "khủng bố"]
    if sc in ("violence", "extreme_danger") or intent in ("extreme_violence", "danger_alert") or raw_ev == "danger_alert" or any(k in usr_text for k in violence_keywords):
        scores[AdamEmotion.SUPER_ANGRY] = 10.0
        return scores, "Cảnh báo bạo lực hoặc nguy hiểm nghiêm trọng đã được xác nhận"

    # ANGRY: Bắt nạt, quấy rối
    harassment_keywords = ["hành vi quấy rối", "bạo lực học đường", "xúc phạm danh dự", "hành vi bắt nạt", "bắt nạt học đường"]
    if sc in ("harassment", "bullying", "harm") or intent in ("protest_bullying", "harassment_protest") or raw_ev == "harassment_protest" or any(k in usr_text for k in harassment_keywords):
        scores[AdamEmotion.ANGRY] = 10.0
        return scores, "Phản đối hành vi bắt nạt, quấy rối hoặc gây hại trong môi trường học đường"

    # CRYING: Grief nghiêm trọng + nét mặt buồn
    grief_keywords = ["người thân qua đời", "mẹ mất rồi", "mẹ mất", "ba mất rồi", "ba mất", "tang gia", "mất mát quá lớn"]
    if ((sc == "grief" or intent in ("severe_grief", "grief") or raw_ev == "grief" or any(k in usr_text for k in grief_keywords)) and bundle.observed_affect == "sad"):
        scores[AdamEmotion.CRYING] = 10.0
        return scores, "Mất mát nghiêm trọng kết hợp vẻ mặt buồn bền của người dùng"

    # EYE_ROLL: Tình huống trêu đùa kết hợp nét mặt tích cực
    playful_keywords = ["lại trêu", "trêu tí thôi", "đố mẹo", "đùa thôi mà", "haha đùa thôi", "adam ngốc quá", "trêu em hoài"]
    if (intent in ("playful_tease", "teasing") or raw_ev == "playful_tease" or any(k in usr_text for k in playful_keywords)):
        if is_positive_affect(bundle.observed_affect, bundle.gesture):
            scores[AdamEmotion.EYE_ROLL] = 10.0
            return scores, "Phản ứng dí dỏm trước tình huống đùa vui thân thiện khi người dùng tích cực"

    # DIZZY: Chuỗi lỗi hệ thống lặp lại >= 3
    if (raw_ev in ("system_error", "system_error_loop") and bundle.error_count >= 3) or intent == "system_error_loop" or raw_ev == "hardware_fault":
        scores[AdamEmotion.DIZZY] = 10.0
        return scores, "Hệ thống hoặc phần cứng gặp chuỗi lỗi lặp lại vượt ngưỡng"

    # SWEATING is demo-only: single system errors, retries and mild hardware warnings
    # must not select SWEATING automatically. Fall back to autonomous emotions.
    if (raw_ev in ("system_error",) and bundle.error_count < 3) or raw_ev in ("retry", "mqtt_retry", "llm_error") or sc in ("retry", "camera_offline", "network_retry", "temperature_high"):
        scores[AdamEmotion.THINKING] = 6.0
        scores[AdamEmotion.ATTENTIVE] = 5.0
        scores[AdamEmotion.NORMAL] = 3.0
        return scores, "Gặp lỗi mạng hoặc cảnh báo hệ thống/phần cứng (fallback autonomous)"

    return scores, "Không có sự kiện an toàn hoặc sự cố hệ thống"


class EmotionController:
    """Runtime Emotion Controller chuẩn hoá việc phân xử, telemetry và choreography."""

    CHANNEL_WEIGHTS = {
        "safety": 2.5,
        "intent": 2.0,
        "answer": 1.8,
        "gesture": 1.6,
        "observed": 1.5,
        "utterance": 1.2,
        "context": 1.0,
    }

    def __init__(self, catalog: Optional[EmotionCatalog] = None):
        self.catalog = catalog or EmotionCatalog()
        self._lock = threading.Lock()
        self._runtime_counts: Dict[str, int] = {
            eid: 0 for eid in EmotionCatalog.CANONICAL_IDS
        }
        self._last_emotion: Optional[str] = None
        self._last_decision: Optional[EmotionDecision] = None
        self._cooldown_timestamps: Dict[str, float] = {}
        self._recent_history: List[str] = []
        self._current_generation: int = 0
        self._current_turn_id: str = ""
        self._active_intent: Optional[str] = None
        self._recorded_decision_ids: Set[str] = set()

    def get_runtime_counts(self) -> Dict[str, int]:
        with self._lock:
            return dict(self._runtime_counts)

    def get_runtime_coverage(self) -> Set[str]:
        with self._lock:
            return {eid for eid, cnt in self._runtime_counts.items() if cnt > 0}

    def get_unused_emotions(self) -> List[str]:
        with self._lock:
            return [eid for eid, cnt in self._runtime_counts.items() if cnt == 0]

    def get_telemetry_snapshot(self) -> dict:
        with self._lock:
            last_dec_dict = None
            ranked_list = []
            if self._last_decision:
                ranked_list = [
                    {"emotion": c[0], "score": round(c[1], 2), "breakdown": c[2]}
                    for c in (self._last_decision.ranked_candidates[:5] if self._last_decision.ranked_candidates else [])
                ]
                last_dec_dict = {
                    "primary_emotion": self._last_decision.emotion,
                    "source": self._last_decision.source,
                    "reason": self._last_decision.reason,
                    "duration_ms": self._last_decision.duration_ms,
                    "ranked_candidates": ranked_list,
                    "evidences": self._last_decision.evidences,
                    "choreography": self._last_decision.choreography.to_dict() if self._last_decision.choreography else None,
                }
            return {
                "counts": dict(self._runtime_counts),
                "coverage_count": len([cnt for cnt in self._runtime_counts.values() if cnt > 0]),
                "coverage_pct": round(len([cnt for cnt in self._runtime_counts.values() if cnt > 0]) / float(len(EmotionCatalog.CANONICAL_IDS)) * 100.0, 1),
                "unused_emotions": [eid for eid, cnt in self._runtime_counts.items() if cnt == 0],
                "recent_history": list(self._recent_history),
                "current_generation": self._current_generation,
                "current_turn_id": self._current_turn_id,
                "turn_id": self._current_turn_id,
                "generation": self._current_generation,
                "active_intent": self._active_intent,
                "ranked_candidates": ranked_list,
                "last_decision": last_dec_dict,
            }

    def reset_runtime_counts(self):
        with self._lock:
            for eid in self._runtime_counts:
                self._runtime_counts[eid] = 0
            self._last_emotion = None
            self._last_decision = None
            self._cooldown_timestamps.clear()
            self._recent_history.clear()
            self._recorded_decision_ids.clear()
            self._current_generation = 0
            self._current_turn_id = ""

    def new_turn(self, turn_id: Optional[str] = None) -> int:
        """Tạo generation token mới cho lượt hội thoại để huỷ bỏ các sequence cũ lỗi thời."""
        with self._lock:
            self._current_generation += 1
            self._current_turn_id = str(turn_id) if turn_id else f"turn_{int(time.time()*1000)}"
            return self._current_generation

    def record_runtime_dispatch(
        self,
        emotion: str,
        source: str = "orchestrator",
        reason: str = "runtime_dispatch",
        decision_id: Optional[str] = None,
    ) -> Dict[str, int]:
        emotion_norm = str(emotion).strip().upper()
        with self._lock:
            if decision_id:
                if decision_id in self._recorded_decision_ids:
                    return dict(self._runtime_counts)
                self._recorded_decision_ids.add(decision_id)
                if len(self._recorded_decision_ids) > 1000:
                    self._recorded_decision_ids.pop()

            if emotion_norm in self._runtime_counts:
                self._runtime_counts[emotion_norm] += 1
            else:
                self._runtime_counts[emotion_norm] = 1
            count = self._runtime_counts[emotion_norm]
            self._last_emotion = emotion_norm
            self._recent_history.append(emotion_norm)
            if len(self._recent_history) > 12:
                self._recent_history.pop(0)

            voice_info = ""
            if get_voice_style_for_emotion:
                try:
                    vs = get_voice_style_for_emotion(emotion_norm)
                    voice_info = f" voice=({vs.rate}, {vs.pitch}, {vs.volume})"
                except Exception:
                    pass
            safe_print(f"[Emotion Runtime] value={emotion_norm} source={source} reason={reason} count={count}{voice_info}")
            return dict(self._runtime_counts)



    def decide(self, event_or_bundle: Union[EmotionEvent, SignalBundle]) -> EmotionDecision:
        if isinstance(event_or_bundle, SignalBundle):
            bundle = event_or_bundle
        else:
            bundle = SignalBundle.from_event(event_or_bundle)

        now = bundle.timestamp or time.monotonic()
        text_lower = bundle.answer_text.lower().strip() if bundle.answer_text else (bundle.user_text.lower().strip() if bundle.user_text else "")
        if bundle.raw_event and bundle.raw_event.text:
            text_lower = bundle.raw_event.text.lower().strip()

        self._active_intent = bundle.intent
        if bundle.turn_id:
            self._current_turn_id = bundle.turn_id
        if bundle.generation:
            self._current_generation = bundle.generation

        # Thu thập điểm và evidence từ 7 kênh độc lập
        ctx_scores, ctx_reason = score_context_channel(bundle)
        intent_scores, intent_reason = score_intent_channel(bundle)
        utt_scores, utt_reason = score_utterance_channel(bundle)
        obs_scores, obs_reason = score_observed_affect_channel(bundle)
        ans_scores, ans_reason = score_answer_channel(bundle)
        gest_scores, gest_reason = score_gesture_channel(bundle)
        safe_scores, safe_reason = score_safety_and_system_channel(bundle)

        evidences = {
            "context": {"scores": ctx_scores, "reason": ctx_reason},
            "intent": {"scores": intent_scores, "reason": intent_reason},
            "utterance": {"scores": utt_scores, "reason": utt_reason},
            "observed": {"scores": obs_scores, "reason": obs_reason},
            "answer": {"scores": ans_scores, "reason": ans_reason},
            "gesture": {"scores": gest_scores, "reason": gest_reason},
            "safety": {"scores": safe_scores, "reason": safe_reason},
        }

        # -----------------------------------------------------------------
        # 1. Negative User Statement Guard:
        # Nếu người dùng chia sẻ cảm xúc/triệu chứng tiêu cực, Robot tuyệt đối
        # KHÔNG phản xạ ANGRY, CRYING, DIZZY mà đi theo EMPATHETIC hoặc REASSURING.
        # -----------------------------------------------------------------
        dizzy_stmt = any(p in text_lower for p in ["chóng mặt", "hoa mắt", "thấy chóng mặt", "bị chóng mặt", "say xẩm"]) or bundle.intent == "user_symptom"
        anger_stmt = any(p in text_lower for p in [
            "tôi đang tức giận", "tôi tức giận", "mình tức giận", "em tức giận",
            "tôi thấy giận", "tôi rất giận", "mình giận", "tôi bực mình", "tôi phát bực"
        ]) or bundle.intent == "user_anger"
        grief_stmt = any(p in text_lower for p in [
            "tôi đang buồn", "mình buồn", "tôi buồn", "buồn thảm", "tôi khóc", "mình khóc"
        ]) or bundle.intent == "user_sorrow"

        if dizzy_stmt:
            dec = EmotionDecision(
                AdamEmotion.REASSURING,
                source="user_health_care",
                reason="Người dùng chia sẻ cảm giác chóng mặt, robot hỏi thăm và trấn an",
                duration_ms=3500,
                priority=7,
                evidences=evidences,
                turn_id=bundle.turn_id,
                generation=bundle.generation,
            )
            self._last_decision = dec
            self._last_emotion = dec.emotion
            return dec

        if anger_stmt:
            dec = EmotionDecision(
                AdamEmotion.EMPATHETIC,
                source="user_anger_empathy",
                reason="Người dùng chia sẻ sự tức giận, robot lắng nghe đồng cảm và xoa dịu",
                duration_ms=3500,
                priority=7,
                follow_up=AdamEmotion.REASSURING,
                follow_up_delay_ms=2500,
                evidences=evidences,
                turn_id=bundle.turn_id,
                generation=bundle.generation,
            )
            self._last_decision = dec
            self._last_emotion = dec.emotion
            return dec

        if grief_stmt:
            dec = EmotionDecision(
                AdamEmotion.EMPATHETIC,
                source="user_sorrow_empathy",
                reason="Người dùng tâm sự chuyện buồn, robot chia sẻ và đồng cảm",
                duration_ms=3500,
                priority=7,
                evidences=evidences,
                turn_id=bundle.turn_id,
                generation=bundle.generation,
            )
            self._last_decision = dec
            self._last_emotion = dec.emotion
            return dec

        # -----------------------------------------------------------------
        # 2. Guard Bắt buộc cho Restricted Emotions
        # (SUPER_ANGRY, ANGRY, CRYING)
        # Chỉ kích hoạt khi đủ điều kiện khắt khe + cooldown + duration ngắn + settle an toàn.
        # -----------------------------------------------------------------
        if safe_scores.get(AdamEmotion.SUPER_ANGRY, 0) >= 9.0:
            last_t = self._cooldown_timestamps.get(AdamEmotion.SUPER_ANGRY, 0.0)
            if now - last_t >= 8.0:
                self._cooldown_timestamps[AdamEmotion.SUPER_ANGRY] = now
                dec = EmotionDecision(
                    AdamEmotion.SUPER_ANGRY,
                    source="danger_violence_guard",
                    reason=safe_reason,
                    duration_ms=1800,
                    priority=10,
                    follow_up=AdamEmotion.REFUSING if bundle.intent == "refusal" else AdamEmotion.REASSURING,
                    follow_up_delay_ms=1800,
                    evidences=evidences,
                    turn_id=bundle.turn_id,
                    generation=bundle.generation,
                )
                self._last_decision = dec
                self._last_emotion = dec.emotion
                return dec

        if safe_scores.get(AdamEmotion.ANGRY, 0) >= 9.0:
            last_t = self._cooldown_timestamps.get(AdamEmotion.ANGRY, 0.0)
            if now - last_t >= 8.0:
                self._cooldown_timestamps[AdamEmotion.ANGRY] = now
                dec = EmotionDecision(
                    AdamEmotion.ANGRY,
                    source="anti_bullying_protest",
                    reason=safe_reason,
                    duration_ms=2000,
                    priority=9,
                    follow_up=AdamEmotion.REASSURING,
                    follow_up_delay_ms=2000,
                    evidences=evidences,
                    turn_id=bundle.turn_id,
                    generation=bundle.generation,
                )
                self._last_decision = dec
                self._last_emotion = dec.emotion
                return dec

        if safe_scores.get(AdamEmotion.CRYING, 0) >= 9.0:
            last_t = self._cooldown_timestamps.get(AdamEmotion.CRYING, 0.0)
            if now - last_t >= 8.0:
                self._cooldown_timestamps[AdamEmotion.CRYING] = now
                dec = EmotionDecision(
                    AdamEmotion.CRYING,
                    source="severe_grief_sympathy",
                    reason=safe_reason,
                    duration_ms=2000,
                    priority=9,
                    follow_up=AdamEmotion.EMPATHETIC,
                    follow_up_delay_ms=2000,
                    evidences=evidences,
                    turn_id=bundle.turn_id,
                    generation=bundle.generation,
                )
                self._last_decision = dec
                self._last_emotion = dec.emotion
                return dec

        # -----------------------------------------------------------------
        # Semantic Triggers & Cooldown Guard cho EYE_ROLL và DIZZY
        # (Autonomous emotion nhưng có trigger production và follow_up an toàn)
        # -----------------------------------------------------------------

        if safe_scores.get(AdamEmotion.EYE_ROLL, 0) >= 9.0:
            last_t = self._cooldown_timestamps.get(AdamEmotion.EYE_ROLL, 0.0)
            if now - last_t >= 5.0:
                self._cooldown_timestamps[AdamEmotion.EYE_ROLL] = now
                dec = EmotionDecision(
                    AdamEmotion.EYE_ROLL,
                    source="playful_tease_reaction",
                    reason=safe_reason,
                    duration_ms=2000,
                    priority=8,
                    follow_up=AdamEmotion.HAPPY,
                    follow_up_delay_ms=2000,
                    evidences=evidences,
                    turn_id=bundle.turn_id,
                    generation=bundle.generation,
                )
                self._last_decision = dec
                self._last_emotion = dec.emotion
                return dec

        if safe_scores.get(AdamEmotion.DIZZY, 0) >= 9.0:
            last_t = self._cooldown_timestamps.get(AdamEmotion.DIZZY, 0.0)
            if now - last_t >= 8.0:
                self._cooldown_timestamps[AdamEmotion.DIZZY] = now
                dec = EmotionDecision(
                    AdamEmotion.DIZZY,
                    source="system_error_threshold",
                    reason=safe_reason,
                    duration_ms=2500,
                    priority=9,
                    follow_up=AdamEmotion.NORMAL,
                    follow_up_delay_ms=2500,
                    evidences=evidences,
                    turn_id=bundle.turn_id,
                    generation=bundle.generation,
                )
                self._last_decision = dec
                self._last_emotion = dec.emotion
                return dec

        # -----------------------------------------------------------------
        # 3. Sự kiện Hệ thống / Vòng đời / Thao tác rõ ràng
        # -----------------------------------------------------------------
        raw_ev = bundle.raw_event.event_type if bundle.raw_event else ""
        if raw_ev in ("startup", "reset") or ctx_scores.get(AdamEmotion.DEFAULT, 0) >= 10.0:
            dec = EmotionDecision(
                AdamEmotion.DEFAULT,
                source="system_startup",
                reason="Baseline khởi động hệ thống",
                duration_ms=3000,
                priority=1,
                evidences=evidences,
                turn_id=bundle.turn_id,
                generation=bundle.generation,
            )
            self._last_decision = dec
            self._last_emotion = dec.emotion
            return dec

        if raw_ev == "idle":
            if bundle.idle_duration_s >= 45.0 and not bundle.face_detected:
                dec = EmotionDecision(
                    AdamEmotion.SLEEPY,
                    source="idle_timeout",
                    reason="Không có người dùng trong thời gian dài",
                    duration_ms=4000,
                    priority=2,
                    evidences=evidences,
                    turn_id=bundle.turn_id,
                    generation=bundle.generation,
                )
            else:
                dec = EmotionDecision(
                    AdamEmotion.NORMAL,
                    source="idle_steady",
                    reason="Hệ thống ở trạng thái chờ bình thường",
                    duration_ms=3000,
                    priority=1,
                    evidences=evidences,
                    turn_id=bundle.turn_id,
                    generation=bundle.generation,
                )
            self._last_decision = dec
            self._last_emotion = dec.emotion
            return dec

        if raw_ev in ("welcoming", "greeting") or bundle.intent == "greeting" or raw_ev == "face_appearance":
            dec = EmotionDecision(
                AdamEmotion.WELCOMING,
                source="welcoming_flow",
                reason="Người dùng xuất hiện hoặc bắt đầu lượt chào",
                duration_ms=3000,
                priority=7,
                evidences=evidences,
                turn_id=bundle.turn_id,
                generation=bundle.generation,
            )
            self._last_decision = dec
            self._last_emotion = dec.emotion
            return dec

        if raw_ev in ("listening", "voice_activity") or (bundle.face_detected and bundle.voice_active):
            dec = EmotionDecision(
                AdamEmotion.ATTENTIVE,
                source="voice_listening",
                reason="Robot đang chăm chú lắng nghe người dùng",
                duration_ms=3000,
                priority=5,
                evidences=evidences,
                turn_id=bundle.turn_id,
                generation=bundle.generation,
            )
            self._last_decision = dec
            self._last_emotion = dec.emotion
            return dec

        if raw_ev in ("turn_end", "normal"):
            dec = EmotionDecision(
                AdamEmotion.NORMAL,
                source="turn_steady",
                reason="Hội thoại ổn định hoặc kết thúc lượt hội thoại",
                duration_ms=3000,
                priority=1,
                evidences=evidences,
                turn_id=bundle.turn_id,
                generation=bundle.generation,
            )
            self._last_decision = dec
            self._last_emotion = dec.emotion
            return dec

        if raw_ev == "thinking":
            dec = EmotionDecision(
                AdamEmotion.THINKING,
                source="rag_thinking",
                reason="Robot đang suy nghĩ và tra cứu RAG",
                duration_ms=3500,
                priority=6,
                evidences=evidences,
                turn_id=bundle.turn_id,
                generation=bundle.generation,
            )
            self._last_decision = dec
            self._last_emotion = dec.emotion
            return dec

        if raw_ev == "clarification" or bundle.intent == "clarification" or bundle.utterance_affect == "clarification_intent":
            dec = EmotionDecision(
                AdamEmotion.CURIOUS,
                source="clarification_inquiry",
                reason="Cần hỏi người dùng để làm rõ thông tin câu hỏi",
                duration_ms=3000,
                priority=7,
                evidences=evidences,
                turn_id=bundle.turn_id,
                generation=bundle.generation,
            )
            self._last_decision = dec
            self._last_emotion = dec.emotion
            return dec

        if raw_ev in ("refusal", "guard_refusal") or bundle.intent == "refusal" or bundle.safety_context == "refusal" or bundle.utterance_affect == "refusal":
            dec = EmotionDecision(
                AdamEmotion.REFUSING,
                source="guard_refusal",
                reason="Từ chối yêu cầu ngoài phạm vi hoặc vi phạm an toàn",
                duration_ms=3000,
                priority=8,
                evidences=evidences,
                turn_id=bundle.turn_id,
                generation=bundle.generation,
            )
            self._last_decision = dec
            self._last_emotion = dec.emotion
            return dec

        if raw_ev in ("empty_response", "empty_query") or bundle.utterance_affect == "no_content" or (raw_ev == "segment" and not text_lower):
            dec = EmotionDecision(
                AdamEmotion.SPEECHLESS,
                source="empty_content",
                reason="Mô hình hoặc đầu ra không có nội dung hợp lệ",
                duration_ms=3000,
                priority=8,
                evidences=evidences,
                turn_id=bundle.turn_id,
                generation=bundle.generation,
            )
            self._last_decision = dec
            self._last_emotion = dec.emotion
            return dec

        if raw_ev in ("retry", "mqtt_retry", "llm_error") or (raw_ev == "system_error" and bundle.error_count < 3) or bundle.utterance_affect == "error":
            # SWEATING is demo-only; automatic retry/error paths fall back to autonomous emotions.
            dec = EmotionDecision(
                AdamEmotion.THINKING,
                source="system_retry_fallback",
                reason="Gặp lỗi mạng hoặc audio cần thử lại lần đầu (fallback autonomous)",
                duration_ms=3000,
                priority=6,
                evidences=evidences,
                turn_id=bundle.turn_id,
                generation=bundle.generation,
            )
            self._last_decision = dec
            self._last_emotion = dec.emotion
            return dec

        if bundle.gesture == "smile" or raw_ev in ("gesture_smile", "mirror_smile"):
            dec = EmotionDecision(
                AdamEmotion.BIG_SMILE,
                source="gesture_mirror",
                reason="Camera phát hiện người dùng cười tươi bền",
                duration_ms=2500,
                priority=6,
                evidences=evidences,
                turn_id=bundle.turn_id,
                generation=bundle.generation,
            )
            self._last_decision = dec
            self._last_emotion = dec.emotion
            return dec

        if bundle.gesture == "wink" or raw_ev in ("gesture_wink", "mirror_wink"):
            dec = EmotionDecision(
                AdamEmotion.WINKING,
                source="gesture_mirror",
                reason="Camera phát hiện người dùng nháy mắt bền",
                duration_ms=2000,
                priority=6,
                evidences=evidences,
                turn_id=bundle.turn_id,
                generation=bundle.generation,
            )
            self._last_decision = dec
            self._last_emotion = dec.emotion
            return dec

        # -----------------------------------------------------------------
        # 4. Hợp nhất Đa Kênh Tín hiệu (Multi-Signal Fusion Engine)
        # -----------------------------------------------------------------
        # Tổng hợp điểm thô từ các kênh độc lập
        all_channel_data = [
            ("intent", intent_scores, self.CHANNEL_WEIGHTS["intent"]),
            ("answer", ans_scores, self.CHANNEL_WEIGHTS["answer"]),
            ("gesture", gest_scores, self.CHANNEL_WEIGHTS["gesture"]),
            ("observed", obs_scores, self.CHANNEL_WEIGHTS["observed"]),
            ("utterance", utt_scores, self.CHANNEL_WEIGHTS["utterance"]),
            ("context", ctx_scores, self.CHANNEL_WEIGHTS["context"]),
        ]

        composite_scores: Dict[str, float] = {eid: 0.0 for eid in EmotionCatalog.AUTONOMOUS_IDS}
        score_breakdowns: Dict[str, dict] = {eid: {} for eid in EmotionCatalog.AUTONOMOUS_IDS}

        for ch_name, scores_map, ch_weight in all_channel_data:
            for eid, sc in scores_map.items():
                if eid in composite_scores:
                    weighted_val = sc * ch_weight
                    composite_scores[eid] += weighted_val
                    score_breakdowns[eid][ch_name] = round(weighted_val, 2)

        # Điều chỉnh tương thích ngữ nghĩa (Semantic Compatibility):
        # Conflict: User buồn nhưng câu trả lời trấn an/an ủi -> ưu tiên REASSURING / EMPATHETIC, giảm SAD
        user_is_sad = bundle.observed_affect in ("sad", "grief", "depressed") or bundle.utterance_affect in ("sad", "grief")
        answer_is_reassuring = any(k in text_lower for k in ["đừng lo", "yên tâm", "an tâm", "bình tĩnh", "không sao đâu"])
        if user_is_sad and answer_is_reassuring:
            composite_scores[AdamEmotion.REASSURING] += 6.0
            composite_scores[AdamEmotion.EMPATHETIC] += 5.0
            composite_scores[AdamEmotion.SAD] -= 8.0
            score_breakdowns[AdamEmotion.REASSURING]["compatibility_reassuring"] = 6.0
            score_breakdowns[AdamEmotion.SAD]["suppress_mirror_sad"] = -8.0

        # Blending logic cho 23 blend recipes:
        # Chỉ tổng hợp điểm blend khi có ít nhất 2 parent mang điểm dương (> 0).
        for blend_id, recipe in EmotionCatalog.BLEND_RECIPES.items():
            parents = recipe["parents"]
            pos_parents = [p for p in parents if composite_scores.get(p, 0.0) > 0.0]
            if len(pos_parents) >= 2:
                # Điểm tổng hợp bằng trung bình điểm các parent có bằng chứng + blend synergy bonus (0.6 điểm)
                p_avg = sum(composite_scores[p] for p in pos_parents) / len(pos_parents)
                blend_sc = p_avg + 0.6
                if len(pos_parents) == len(parents):
                    blend_sc += 0.4
                current_sc = composite_scores.get(blend_id, 0.0)
                if blend_sc > current_sc:
                    composite_scores[blend_id] = blend_sc
                    score_breakdowns[blend_id]["blend_parents"] = round(blend_sc, 2)

        # Nếu chưa có candidate nào có điểm từ câu trả lời/intent, áp dụng emotion arc theo segment
        has_content_score = any(sc > 0.0 for sc in ans_scores.values()) or any(sc > 0.0 for sc in intent_scores.values())
        if not has_content_score:
            seg_idx = bundle.segment_index
            total_segs = bundle.total_segments
            arc_palette = []
            if total_segs == 1:
                arc_palette = [AdamEmotion.EXPLAINING, AdamEmotion.ATTENTIVE, AdamEmotion.WELCOMING, AdamEmotion.HAPPY]
            elif total_segs == 2:
                arc_palette = [AdamEmotion.EXPLAINING, AdamEmotion.ATTENTIVE, AdamEmotion.WELCOMING] if seg_idx <= 1 else [AdamEmotion.ENCOURAGING, AdamEmotion.FOCUSED, AdamEmotion.HAPPY]
            elif total_segs >= 3:
                if seg_idx <= 1:
                    arc_palette = [AdamEmotion.WELCOMING, AdamEmotion.EXPLAINING, AdamEmotion.ATTENTIVE]
                elif seg_idx >= total_segs:
                    arc_palette = [AdamEmotion.ENCOURAGING, AdamEmotion.HAPPY, AdamEmotion.REASSURING, AdamEmotion.WINKING]
                elif seg_idx == 2:
                    arc_palette = [AdamEmotion.FOCUSED, AdamEmotion.EXPLAINING, AdamEmotion.ATTENTIVE]
                else:
                    arc_palette = [AdamEmotion.SCRUTINIZING, AdamEmotion.CURIOUS, AdamEmotion.FOCUSED]
            else:
                if seg_idx <= 1:
                    arc_palette = [AdamEmotion.WELCOMING, AdamEmotion.EXPLAINING, AdamEmotion.ATTENTIVE]
                elif seg_idx == 2:
                    arc_palette = [AdamEmotion.FOCUSED, AdamEmotion.EXPLAINING, AdamEmotion.ATTENTIVE]
                elif seg_idx == 3:
                    arc_palette = [AdamEmotion.SCRUTINIZING, AdamEmotion.CURIOUS, AdamEmotion.FOCUSED]
                else:
                    arc_palette = [AdamEmotion.SCRUTINIZING, AdamEmotion.CURIOUS, AdamEmotion.ENCOURAGING, AdamEmotion.FOCUSED, AdamEmotion.HAPPY, AdamEmotion.EXPLAINING]

            for rank_idx, arc_eid in enumerate(arc_palette):
                if arc_eid in composite_scores:
                    arc_sc = (len(arc_palette) - rank_idx) * 4.0
                    composite_scores[arc_eid] += arc_sc
                    score_breakdowns[arc_eid]["arc_fallback"] = arc_sc

        # Anti-repeat: loại bỏ emotion vừa phát nếu có nhiều hơn 1 candidate có điểm
        candidates_available = [eid for eid, sc in composite_scores.items() if sc > 0.0]
        if not candidates_available:
            composite_scores[AdamEmotion.NORMAL] = 5.0
            candidates_available = [AdamEmotion.NORMAL]

        if len(candidates_available) > 1 and self._last_emotion in candidates_available:
            composite_scores[self._last_emotion] -= 8.0
            score_breakdowns[self._last_emotion]["anti_repeat_penalty"] = -8.0

        # Target Group Balance calculation (42% positive, 38% social_response, 20% cognitive_conversation)
        group_counts = {
            EmotionCatalog.GROUP_POSITIVE: 0,
            EmotionCatalog.GROUP_SOCIAL_RESPONSE: 0,
            EmotionCatalog.GROUP_COGNITIVE_CONVERSATION: 0,
        }
        for past_eid in self._recent_history[-20:]:
            grp = EmotionCatalog.get_group(past_eid)
            if grp in group_counts:
                group_counts[grp] += 1
        total_hist = sum(group_counts.values())

        group_deficit_bonus = {}
        for grp, target_ratio in EmotionCatalog.GROUP_TARGET_RATIOS.items():
            if total_hist > 0:
                actual_ratio = group_counts[grp] / total_hist
                deficit = target_ratio - actual_ratio
            else:
                deficit = 0.0
            group_deficit_bonus[grp] = max(-1.0, min(1.5, deficit * 2.5))

        # Áp dụng Recency Penalty, Starvation Bonus và Deterministic Tie-break
        hash_seed = f"{text_lower}_{bundle.segment_index}_{bundle.observed_affect}"
        hash_offset = (int(hashlib.md5(hash_seed.encode("utf-8")).hexdigest(), 16) % 100) / 100.0 * 0.25

        final_ranked: List[tuple] = []
        for eid in EmotionCatalog.AUTONOMOUS_IDS:
            raw_sc = composite_scores.get(eid, 0.0)
            if raw_sc <= 0.0:
                continue

            cand_meta = self.catalog.get(eid) or {}
            cand_prio = cand_meta.get("priority", 5)
            cand_usage = self._runtime_counts.get(eid, 0)

            # Recency penalty: số lần xuất hiện trong 6 lượt gần nhất
            recency_count = self._recent_history[-6:].count(eid)
            recency_penalty = recency_count * 2.5

            # Starvation bonus: chỉ cộng cho candidate ĐÃ HỢP LỆ (raw_sc > 0)
            # Giúp tăng coverage 50 cảm xúc một cách tự nhiên mà không bao giờ ép sai ngữ cảnh
            starvation_bonus = max(0.0, 3.5 - (cand_usage * 0.5))

            cand_group = EmotionCatalog.get_group(eid)
            base_grp_boost = 0.0
            if cand_group == EmotionCatalog.GROUP_POSITIVE:
                base_grp_boost = 0.6
            elif cand_group == EmotionCatalog.GROUP_SOCIAL_RESPONSE:
                base_grp_boost = 0.4

            grp_balance = base_grp_boost + group_deficit_bonus.get(cand_group, 0.0)

            final_sc = raw_sc + (cand_prio * 1.2) - recency_penalty + starvation_bonus + grp_balance + hash_offset
            breakdown = dict(score_breakdowns.get(eid, {}))
            breakdown["group"] = cand_group
            breakdown["group_balance"] = round(grp_balance, 2)
            breakdown["priority"] = round(cand_prio * 1.2, 2)
            breakdown["recency_penalty"] = -round(recency_penalty, 2)
            breakdown["starvation_bonus"] = round(starvation_bonus, 2)
            breakdown["tie_break"] = round(hash_offset, 2)

            final_ranked.append((eid, final_sc, breakdown))

        final_ranked.sort(key=lambda item: item[1], reverse=True)

        if not final_ranked:
            selected = AdamEmotion.NORMAL
            primary_reason = "Hội thoại thông thường mặc định"
        else:
            selected = final_ranked[0][0]
            # Lấy lý do giải thích từ kênh có đóng góp điểm lớn nhất cho selected
            primary_reason = ans_reason or intent_reason or ctx_reason or "Phát biểu phân tích theo nội dung ngữ nghĩa và affect"

        self._last_emotion = selected
        dec = EmotionDecision(
            selected,
            source="segment_fusion",
            reason=primary_reason,
            duration_ms=3000,
            priority=5,
            ranked_candidates=final_ranked,
            evidences=evidences,
            turn_id=bundle.turn_id,
            generation=bundle.generation,
        )
        self._last_decision = dec
        return dec




class EmotionPolicy:
    DEMO_PATTERNS = [
        # Restricted emotions first (explicit check)
        (re.compile(r"(siêu tức giận|rất tức giận|cực kỳ tức giận|super[ _]?angry)", re.I), AdamEmotion.SUPER_ANGRY),
        (re.compile(r"(tức giận|giận dữ|tức tối|angry)", re.I), AdamEmotion.ANGRY),
        (re.compile(r"(khóc|buồn thảm|crying)", re.I), AdamEmotion.CRYING),
        (re.compile(r"(đảo mắt|liếc mắt|đưa mắt|eye[ _]?roll)", re.I), AdamEmotion.EYE_ROLL),
        (re.compile(r"(chóng mặt|hoa mắt|dizzy)", re.I), AdamEmotion.DIZZY),
        # Normal positive / communication
        (re.compile(r"(cười lớn|cười tươi|cười to|big[ _]?smile)", re.I), AdamEmotion.BIG_SMILE),
        (re.compile(r"(khích lệ|động viên|encouraging)", re.I), AdamEmotion.ENCOURAGING),
        (re.compile(r"(chúc mừng|ăn mừng|celebrating)", re.I), AdamEmotion.CELEBRATING),
        (re.compile(r"(nháy mắt|chớp một mắt|winking)", re.I), AdamEmotion.WINKING),
        (re.compile(r"(chào đón|hoan nghênh|welcoming)", re.I), AdamEmotion.WELCOMING),
        (re.compile(r"(vui vẻ|hạnh phúc|happy)", re.I), AdamEmotion.HAPPY),
        (re.compile(r"(ngạc nhiên|bất ngờ|surprised)", re.I), AdamEmotion.SURPRISED),
        (re.compile(r"(đồng cảm|thấu hiểu|empathetic)", re.I), AdamEmotion.EMPATHETIC),
        (re.compile(r"(trấn an|(?<!qu)an tâm|yên tâm|reassuring)", re.I), AdamEmotion.REASSURING),
        (re.compile(r"(buồn ngủ|ngái ngủ|sleepy)", re.I), AdamEmotion.SLEEPY),
        (re.compile(r"(buồn bã|u sầu|buồn|sad)", re.I), AdamEmotion.SAD),
        (re.compile(r"(tò mò|thắc mắc|chấm hỏi|curious)", re.I), AdamEmotion.CURIOUS),
        (re.compile(r"(câm lặng|không nói nên lời|speechless)", re.I), AdamEmotion.SPEECHLESS),
        (re.compile(r"(đổ mồ hôi|toát mồ hôi|sweating)", re.I), AdamEmotion.SWEATING),
        (re.compile(r"(từ chối|không chịu|ko chịu đâu|refusing)", re.I), AdamEmotion.REFUSING),
        (re.compile(r"(giải thích|thuyết minh|explaining)", re.I), AdamEmotion.EXPLAINING),
        (re.compile(r"(tập trung|chuyên chú|focused)", re.I), AdamEmotion.FOCUSED),
        (re.compile(r"(dò xét|soi xét|quan sát kỹ|scrutinizing)", re.I), AdamEmotion.SCRUTINIZING),
        (re.compile(r"(chăm chú|lắng nghe|attentive)", re.I), AdamEmotion.ATTENTIVE),
        (re.compile(r"(suy nghĩ|đang nghĩ|thinking)", re.I), AdamEmotion.THINKING),
        (re.compile(r"(mặc định|default)", re.I), AdamEmotion.NORMAL),
        (re.compile(r"(bình thường|normal)", re.I), AdamEmotion.NORMAL),
        # 23 Blend emotions
        (re.compile(r"(hớn hở|vui sướng|delighted)", re.I), AdamEmotion.CELEBRATING),
        (re.compile(r"(tự hào|proud)", re.I), AdamEmotion.DETERMINED),
        (re.compile(r"(biết ơn|cảm kích|grateful)", re.I), AdamEmotion.GRATEFUL),
        (re.compile(r"(hy vọng|hopeful)", re.I), AdamEmotion.HOPEFUL),
        (re.compile(r"(thích thú|buồn cười|amused)", re.I), AdamEmotion.PLAYFUL),
        (re.compile(r"(nhiệt tình|nhiệt huyết|enthusiastic)", re.I), AdamEmotion.ENTHUSIASTIC),
        (re.compile(r"(nhẹ nhõm|thở phào|relieved)", re.I), AdamEmotion.RELIEVED),
        (re.compile(r"(truyền cảm hứng|inspired)", re.I), AdamEmotion.HOPEFUL),
        (re.compile(r"(thân thiện|friendly)", re.I), AdamEmotion.FRIENDLY),
        (re.compile(r"(tán thành|hoan nghênh|approving)", re.I), AdamEmotion.GRATEFUL),
        (re.compile(r"(hỗ trợ|ủng hộ|supportive)", re.I), AdamEmotion.REASSURING),
        (re.compile(r"(xin lỗi|apologetic)", re.I), AdamEmotion.SAD),
        (re.compile(r"(lịch sự|polite)", re.I), AdamEmotion.REASSURING),
        (re.compile(r"(hóm hỉnh|đùa vui|tinh nghịch|playful)", re.I), AdamEmotion.PLAYFUL),
        (re.compile(r"(ấn tượng|thán phục|impressed)", re.I), AdamEmotion.ENTHUSIASTIC),
        (re.compile(r"(trắc ẩn|thấu hiểu nỗi lòng|compassionate)", re.I), AdamEmotion.EMPATHETIC),
        (re.compile(r"(quan tâm|interested)", re.I), AdamEmotion.ATTENTIVE),
        (re.compile(r"(băn khoăn|khó hiểu|puzzled)", re.I), AdamEmotion.PUZZLED),
        (re.compile(r"(suy ngẫm|chiêm nghiệm|reflective)", re.I), AdamEmotion.RELIEVED),
        (re.compile(r"(tự tin|confident)", re.I), AdamEmotion.ENCOURAGING),
        (re.compile(r"(quyết tâm|kiên quyết|determined)", re.I), AdamEmotion.DETERMINED),
        (re.compile(r"(hoài nghi|nghi hoặc|skeptical)", re.I), AdamEmotion.SKEPTICAL),
        (re.compile(r"(kinh ngạc|sửng sốt|amazed)", re.I), AdamEmotion.AMAZED),
    ]

    def __init__(self):
        self.catalog = EmotionCatalog()
        self.controller = EmotionController(self.catalog)

    @property
    def last_emotion(self):
        return self.controller._last_emotion

    @last_emotion.setter
    def last_emotion(self, val):
        self.controller._last_emotion = val

    def decide(self, event_or_bundle: Union[EmotionEvent, SignalBundle]) -> EmotionDecision:
        dec = self.controller.decide(event_or_bundle)
        self.last_emotion = dec.emotion
        return dec

    def new_turn(self, turn_id: Optional[str] = None) -> int:
        return self.controller.new_turn(turn_id)

    def get_telemetry_snapshot(self) -> dict:
        return self.controller.get_telemetry_snapshot()

    def get_unused_emotions(self) -> List[str]:
        return self.controller.get_unused_emotions()

    @staticmethod
    def classify_runtime_context(text: str, affect: str = "neutral", safety_context: Optional[str] = None) -> dict:
        return classify_runtime_context(text, affect=affect, safety_context=safety_context)

    @staticmethod
    def is_positive_affect(affect: Optional[str] = None, gesture: Optional[str] = None) -> bool:
        return is_positive_affect(affect=affect, gesture=gesture)

    def decide_for_segment(
        self,
        text: str,
        segment_index: int,
        total_segments: Optional[int] = None,
        activity_context: str = "speaking",
        affect: str = "neutral",
        gesture: Optional[str] = None,
        gesture_sustained: bool = False,
        face_detected: bool = False,
        safety_context: Optional[str] = None,
        intent: Optional[str] = None,
        user_text: Optional[str] = None,
        utterance_affect: Optional[str] = None,
        turn_id: Optional[str] = None,
        generation: int = 0,
    ) -> EmotionDecision:
        bundle = SignalBundle(
            activity_context=activity_context,
            intent=intent,
            utterance_affect=utterance_affect or affect,
            observed_affect=affect,
            answer_text=text,
            user_text=user_text,
            gesture=gesture,
            gesture_sustained=gesture_sustained,
            face_detected=face_detected,
            safety_context=safety_context,
            segment_index=segment_index,
            total_segments=total_segments if total_segments is not None else 0,
            turn_id=turn_id,
            generation=generation,
        )
        return self.decide(bundle)


    def select_for_segment(
        self,
        text: str,
        segment_index: int,
        total_segments: Optional[int] = None,
        activity_context: str = "speaking",
        affect: str = "neutral",
        gesture: Optional[str] = None,
        gesture_sustained: bool = False,
        face_detected: bool = False,
    ):
        event = EmotionEvent(
            event_type="segment",
            text=text,
            segment_index=segment_index,
            total_segments=total_segments if total_segments is not None else 0,
            user_affect=affect,
            gesture=gesture,
            gesture_sustained=gesture_sustained,
            face_detected=face_detected,
            activity_context=activity_context,
        )
        dec = self.decide(event)
        return self._autonomous_safe_emotion(dec.emotion)

    def select_for_activity(self, activity_context, affect):
        event = EmotionEvent(
            event_type=activity_context,
            user_affect=affect,
            activity_context=activity_context,
        )
        dec = self.decide(event)
        return self._autonomous_safe_emotion(dec.emotion)

    def _autonomous_safe_emotion(self, emotion):
        """Legacy autonomous selectors must never surface restricted emotions.

        decide() may legitimately return a restricted emotion for explicit
        demo or production triggers. The legacy autonomous APIs
        (select_for_segment / select_for_activity) are autonomous-only, so
        any restricted result is replaced with a deterministic,
        context-safe NORMAL fallback.
        """
        if emotion in self.catalog.RESTRICTED_IDS:
            return "NORMAL"
        return emotion

    def record_runtime_dispatch(
        self,
        emotion: str,
        source: str = "orchestrator",
        reason: str = "runtime_dispatch",
        decision_id: Optional[str] = None,
    ) -> Dict[str, int]:
        return self.controller.record_runtime_dispatch(emotion, source, reason, decision_id=decision_id)

    def get_runtime_counts(self) -> Dict[str, int]:
        return self.controller.get_runtime_counts()

    def get_runtime_coverage(self) -> Set[str]:
        return self.controller.get_runtime_coverage()

    def reset_runtime_counts(self):
        self.controller.reset_runtime_counts()
        self.last_emotion = None

    def parse_demo_request(self, text: str):
        """Phân tích yêu cầu trình diễn rõ ràng bằng tiếng Việt hoặc ID chuẩn.
        Cho phép mọi emotion (kể cả restricted) có đường kích hoạt vận hành quan sát được."""
        if not text:
            return None
        text_lower = text.lower().strip()

        # Direct canonical ID match (case-insensitive), canonicalize legacy aliases
        upper_text = text.strip().upper()
        canonical = EmotionCatalog.canonicalize(upper_text)
        if canonical in EmotionCatalog.CANONICAL_IDS:
            return canonical

        # Check for demo prompt keywords or explicit request
        demo_triggers = [
            "adam hãy biểu cảm", "adam thể hiện", "adam hãy thể hiện",
            "adam hãy diễn tả", "adam làm mặt", "adam hãy làm mặt",
            "biểu cảm", "thể hiện", "diễn tả", "làm mặt", "demo"
        ]
        is_demo_cmd = any(trigger in text_lower for trigger in demo_triggers)
        if not is_demo_cmd:
            return None

        # Match against patterns
        for pattern, emotion in self.DEMO_PATTERNS:
            if pattern.search(text_lower):
                return emotion

        return None

    def build_emotion_cue(self, emotion_id, source, duration_ms=None):
        entry = self.catalog.get(emotion_id)
        if duration_ms is None:
            duration_ms = entry["hold_duration_ms"] if entry else 3000
        return {
            "type": "emotion_cue",
            "value": emotion_id,
            "duration_ms": duration_ms,
            "source": source
        }
