import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import session_speech_context as ssc


def _user(content, *, normalized=None, reason='direct', raw=None, session_id='s1', event='user_turn'):
    metadata = {
        'event': event,
        'session_id': session_id,
        'raw_stt': content if raw is None else raw,
        'reason': reason,
    }
    if normalized is not None:
        metadata['normalized'] = normalized
    return {'role': 'user', 'content': content, 'metadata': metadata}


def _state(entries, last_query, session_id='s1'):
    return SimpleNamespace(
        session_transcript=entries,
        last_query=last_query,
        session_id=session_id,
    )


def test_assistant_adjacent_accepts_unknown_and_archives_raw():
    from tests.test_scope_routing import FakeDeepSeek, make_assistant

    bot = make_assistant(FakeDeepSeek())
    raw = 'thư điện tử có học bios không'
    norm = 'cơ điện tử có học bios không'
    list(bot.stream_answer(norm, from_stt=True, raw_stt=raw))
    state = bot.session_manager.get_state()
    assert state.session_transcript[0]['content'] == raw
    list(bot.stream_answer('mình nói là giờ canada', from_stt=True, raw_stt='mình nói là giờ canada'))
    assert state.pending_clarification['original_user_question'] == norm


def test_corrected_history_prefers_normalized_over_raw():
    raw = 'thư điện tử có học bios không'
    normalized = 'cơ điện tử có học bios không'
    state = _state([_user(raw, normalized=normalized, reason='adjacent_correction')], normalized)
    intent = ssc.find_adjacent_single_slot_intent(state)
    assert intent == {'original': normalized, 'slot': 'bios'}


@pytest.mark.parametrize('reason', ['transport_normalized', 'alternative_evidence_match', 'clean_transcript'])
def test_new_safe_reasons_use_normalized(reason):
    raw = 'thư điện tử có học bios không'
    normalized = 'cơ điện tử có học bios không'
    state = _state([_user(raw, normalized=normalized, reason=reason)], normalized)
    intent = ssc.find_adjacent_single_slot_intent(state)
    assert intent == {'original': normalized, 'slot': 'bios'}


def test_recall_meta_skipped_and_raw_fallback_kept():
    raw = 'thư điện tử có học bios không'
    entries = [_user(raw), {'kind': 'recall_meta', 'content': 'cơ điện tử'}]
    intent = ssc.find_adjacent_single_slot_intent(_state(entries, raw))
    assert intent == {'original': raw, 'slot': 'bios'}


def test_stale_normalized_metadata_falls_back_to_raw():
    raw = 'thư điện tử có học bios không'
    normalized = 'cơ điện tử có học bios không'
    state = _state([_user(raw, normalized=normalized, reason='adjacent_correction')], 'stale')
    intent = ssc.find_adjacent_single_slot_intent(state)
    assert intent == {'original': raw, 'slot': 'bios'}


def test_wrong_session_or_rejected_reason_falls_back_to_raw():
    raw = 'thư điện tử có học bios không'
    normalized = 'cơ điện tử có học bios không'
    state = _state(
        [
            _user(raw, normalized=normalized, reason='adjacent_correction', session_id='other'),
            _user(raw, normalized=normalized, reason='social'),
        ],
        normalized,
    )
    intent = ssc.find_adjacent_single_slot_intent(state)
    assert intent == {'original': raw, 'slot': 'bios'}


@pytest.mark.parametrize('content', ['chào bạn', 'bạn là ai', 'liệt kê danh sách', 'cách hack wifi'])
def test_no_slot_antecedent_returns_none(content):
    assert ssc.find_adjacent_single_slot_intent(_state([_user(content)], content)) is None
