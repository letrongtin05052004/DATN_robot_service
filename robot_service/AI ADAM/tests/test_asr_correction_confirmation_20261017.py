from __future__ import annotations

from types import SimpleNamespace

from tests.test_scope_routing import FakeDeepSeek, make_assistant
from src import session_speech_context as speech_ctx


def _assistant():
    return make_assistant(FakeDeepSeek())


def _state(assistant):
    return assistant.session_manager.ensure_session()


def _run(assistant, text, candidate=None):
    return list(
        assistant.stream_answer(
            text,
            from_stt=True,
            raw_stt=text,
            asr_candidate=candidate,
        )
    )


def _candidate(session_id, raw, transcript):
    return {
        'session_id': session_id,
        'raw_stt': raw,
        'provider': 'azure',
        'transcript': transcript,
    }


def _count(state, role, content):
    entries = getattr(state, 'session_transcript', None) or []
    return sum(
        1
        for turn in entries
        if isinstance(turn, dict)
        and (turn.get('role') or '').lower() == role
        and turn.get('content') == content
    )


def test_validate_candidate_derives_term_and_checks_from_stt_raw_session():
    state = SimpleNamespace(
        session_id='s1', pending_clarification=None, session_transcript=[]
    )
    raw = 'ý mình là dnc'
    candidate = _candidate('s1', raw, 'ý mình là PLC')
    candidate['term'] = 'EVIL'
    meta = speech_ctx.validate_asr_candidate(candidate, raw, 's1', True)
    assert meta is not None and meta['term'] == 'PLC'
    assert speech_ctx.validate_asr_candidate(candidate, raw, 's1', False) is None
    assert speech_ctx.validate_asr_candidate(candidate, raw + 'x', 's1', True) is None
    assert speech_ctx.validate_asr_candidate(candidate, raw, 's2', True) is None
    assert speech_ctx.validate_asr_candidate('bad', raw, 's1', True) is None
    assert speech_ctx.select_asr_candidate_frame(state, meta) is None


def test_validate_candidate_rejects_known_primary_and_unknown_secondary():
    raw = 'ý mình là dnc'
    assert speech_ctx.validate_asr_candidate(
        _candidate('s1', 'ý mình là PLC', 'ý mình là PLC'),
        'ý mình là PLC',
        's1',
        True,
    ) is None
    assert speech_ctx.validate_asr_candidate(
        _candidate('s1', raw, 'ý mình là dnc'),
        raw,
        's1',
        True,
    ) is None


def test_adjacent_candidate_proposes_then_yes_resolves_once():
    assistant = _assistant()
    state = _state(assistant)
    _run(assistant, 'Có học phần PLC không?')
    raw = 'ý mình là dnc'
    candidate = _candidate(state.session_id, raw, 'ý mình là PLC')
    out = _run(assistant, raw, candidate)
    state = _state(assistant)
    pending = state.pending_clarification
    assert pending and pending['proposed_term'] == 'PLC'
    assert 'Bạn muốn nói PLC phải không?' in ''.join(out)
    assert _count(state, 'user', raw) == 1
    assert _count(state, 'assistant', 'Bạn muốn nói PLC phải không?') == 1
    _run(assistant, 'đúng')
    assert _state(assistant).pending_clarification is None


def test_no_removes_proposal_keeps_original_and_asks_spelling():
    assistant = _assistant()
    state = _state(assistant)
    _run(assistant, 'Có học phần PLC không?')
    raw = 'ý mình là dnc'
    _run(assistant, raw, _candidate(state.session_id, raw, 'ý mình là PLC'))
    _run(assistant, 'không')
    pending = _state(assistant).pending_clarification
    assert pending is not None
    assert 'proposed_term' not in pending
    assert pending['original_user_question'] == 'Có học phần PLC không?'
    assert 'đọc chậm' in pending['assistant_question'] or 'đánh vần' in pending['assistant_question']


def test_invalid_candidate_never_creates_proposal():
    assistant = _assistant()
    state = _state(assistant)
    _run(assistant, 'Có học phần PLC không?')
    raw = 'ý mình là dnc'
    _run(assistant, raw, _candidate(state.session_id, raw + 'x', 'ý mình là PLC'))
    assert 'proposed_term' not in (_state(assistant).pending_clarification or {})


def test_anchored_old_mismatch_and_multislot_do_not_propose():
    assistant = _assistant()
    state = _state(assistant)
    _run(assistant, 'Có học phần PLC không?')
    raw = 'ý mình là dnc'
    _run(
        assistant,
        raw,
        _candidate(state.session_id, raw, 'không phải SCADA, ý mình là PLC'),
    )
    assert 'proposed_term' not in (_state(assistant).pending_clarification or {})

    assistant2 = _assistant()
    state2 = _state(assistant2)
    _run(assistant2, 'Có học phần PLC và SCADA không?')
    _run(
        assistant2,
        raw,
        _candidate(state2.session_id, raw, 'ý mình là PLC'),
    )
    assert 'proposed_term' not in (_state(assistant2).pending_clarification or {})


def test_session_reset_invalidates_old_proposal():
    assistant = _assistant()
    state = _state(assistant)
    _run(assistant, 'Có học phần PLC không?')
    raw = 'ý mình là dnc'
    _run(assistant, raw, _candidate(state.session_id, raw, 'ý mình là PLC'))
    assert _state(assistant).pending_clarification
    assistant.session_manager.end_session(reason='test_reset')
    _run(assistant, 'đúng')
    assert _state(assistant).pending_clarification is None


def test_pending_requires_single_bounded_occurrence():
    state = SimpleNamespace(
        session_id='s1',
        pending_clarification={
            'session_id': 's1',
            'original_user_question': 'So sánh bio-c và bio-c trong điều khiển robot',
            'heard_term': 'bio-c',
        },
    )
    meta = {'term': 'PLC', 'anchored_old': 'bio-c'}
    assert speech_ctx.select_asr_candidate_frame(state, meta) is None

    state.pending_clarification['original_user_question'] = 'So sánh bio-c và PLC trong điều khiển robot'
    frame = speech_ctx.select_asr_candidate_frame(state, meta)
    assert frame == {'original': state.pending_clarification['original_user_question'], 'slot': 'bio-c'}


def test_pending_rejects_absent_or_bad_heard():
    state = SimpleNamespace(
        session_id='s1',
        pending_clarification={
            'session_id': 's1',
            'original_user_question': 'So sánh bio-c và PLC trong điều khiển robot',
            'heard_term': 'PLC',
        },
    )
    meta = {'term': 'PLC', 'anchored_old': 'bio-c'}
    assert speech_ctx.select_asr_candidate_frame(state, meta) is None

    state.pending_clarification['heard_term'] = 123
    assert speech_ctx.select_asr_candidate_frame(state, meta) is None

    state.pending_clarification['heard_term'] = 'bio-c'
    state.pending_clarification['original_user_question'] = 'Không có gì'
    assert speech_ctx.select_asr_candidate_frame(state, meta) is None


def test_secondary_anchor_mismatch_rejected():
    raw = 'không phải SCADA, ý mình là dnc'
    candidate = _candidate('s1', raw, 'không phải PLC, ý mình là PLC')
    assert speech_ctx.validate_asr_candidate(candidate, raw, 's1', True) is None


def test_no_and_yes_sets_updated():
    assert speech_ctx.pending_confirmation_reply('sai rồi') == 'no'
    assert speech_ctx.pending_confirmation_reply('ừm') is None
    assert speech_ctx.pending_confirmation_reply('ừ') == 'yes'

