"""Backend tests for EmotionCatalog v2 (batch 6c)."""

from src.emotion_policy import (
    EmotionCatalog,
    EmotionPolicy,
    SignalBundle,
    score_intent_channel,
)
from src.user_affect import (
    EMOTION_VOICE_STYLES,
    get_voice_style_for_emotion,
)


NEW_EMOTIONS = {
    "CALM", "LISTENING", "ACKNOWLEDGING", "EUREKA", "PROCESSING",
    "SHY", "EMBARRASSED", "FEARFUL", "DISGUSTED", "BORED",
    "MISCHIEVOUS", "LAUGHING", "CAUTIOUS", "OVERLOADED",
}

LEGACY_ALIASES = {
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

EXPECTED_GROUPS = {
    "positive": {"EUREKA", "LAUGHING", "MISCHIEVOUS"},
    "social_response": {
        "LISTENING", "ACKNOWLEDGING", "SHY", "EMBARRASSED",
        "FEARFUL", "DISGUSTED",
    },
    "cognitive_conversation": {
        "CALM", "PROCESSING", "BORED", "CAUTIOUS", "OVERLOADED",
    },
}


def test_canonical_ids_count_and_new_emotions():
    ids = EmotionCatalog.CANONICAL_IDS
    assert len(ids) == 50
    assert NEW_EMOTIONS.issubset(set(ids))


def test_legacy_aliases_canonicalize_and_excluded():
    canonical = set(EmotionCatalog.CANONICAL_IDS)
    autonomous = set(EmotionCatalog.AUTONOMOUS_IDS)
    for legacy, target in LEGACY_ALIASES.items():
        assert legacy not in canonical
        assert legacy not in autonomous
        assert EmotionCatalog.canonicalize(legacy) == target


def test_new_emotions_grouped_correctly():
    groups = EmotionCatalog.EMOTION_GROUPS
    for group_name, expected in EXPECTED_GROUPS.items():
        for emotion in expected:
            assert emotion in groups, f"missing emotion {emotion}"
            assert groups[emotion] == group_name, (
                f"{emotion} expected group {group_name}, "
                f"got {groups[emotion]}"
            )


def test_restricted_ids_exact_six():
    restricted = set(EmotionCatalog.RESTRICTED_IDS)
    assert restricted == {
        "SWEATING", "EYE_ROLL", "DIZZY",
        "ANGRY", "SUPER_ANGRY", "CRYING",
    }


def test_new_emotions_reachable_via_intent_channel():
    for emotion in sorted(NEW_EMOTIONS):
        bundle = SignalBundle(intent=emotion.lower())
        scores, reason = score_intent_channel(bundle)
        assert scores, f"no scores for {emotion}"
        assert emotion in scores, (
            f"{emotion} not reachable via intent channel; "
            f"got keys {sorted(scores)}"
        )
        assert scores[emotion] > 0, (
            f"{emotion} intent score must be positive, "
            f"got {scores[emotion]}"
        )


def test_parse_demo_request_canonicalizes_all_legacy_aliases():
    policy = EmotionPolicy()
    for legacy, target in LEGACY_ALIASES.items():
        parsed = policy.parse_demo_request(legacy)
        assert parsed is not None, (
            f"parse_demo_request returned None for {legacy}"
        )
        assert parsed == target, (
            f"parse_demo_request({legacy}) -> {parsed}, expected {target}"
        )


def test_emotion_voice_styles_keys_canonical_and_alias_lookup():
    canonical = set(EmotionCatalog.CANONICAL_IDS)
    assert EMOTION_VOICE_STYLES, "EMOTION_VOICE_STYLES must not be empty"
    for key in EMOTION_VOICE_STYLES:
        assert key in canonical, (
            f"EMOTION_VOICE_STYLES key {key} is not canonical"
        )
    for legacy, target in LEGACY_ALIASES.items():
        assert target in EMOTION_VOICE_STYLES, (
            f"alias target {target} missing from EMOTION_VOICE_STYLES"
        )
        assert get_voice_style_for_emotion(legacy) == EMOTION_VOICE_STYLES[target], (
            f"get_voice_style_for_emotion({legacy}) must equal "
            f"EMOTION_VOICE_STYLES[{target}]"
        )


def test_blend_recipes_canonical_and_non_restricted():
    canonical = set(EmotionCatalog.CANONICAL_IDS)
    restricted = set(EmotionCatalog.RESTRICTED_IDS)
    recipes = EmotionCatalog.BLEND_RECIPES
    assert recipes, "BLEND_RECIPES must not be empty"
    for key, recipe in recipes.items():
        assert key in canonical, f"blend key {key} not canonical"
        assert key not in restricted, f"blend key {key} is restricted"
        parents = recipe["parents"]
        assert parents, f"blend {key} has no parents"
        for parent in parents:
            assert parent in canonical, (
                f"blend {key} parent {parent} not canonical"
            )
            assert parent not in restricted, (
                f"blend {key} parent {parent} is restricted"
            )

