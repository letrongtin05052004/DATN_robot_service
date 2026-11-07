import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.session_speech_context import detect_academic_ambiguity
from src.voice_listener import repair_stt_semantic
from src.assistant import _is_iuh_curriculum_query
from src.scope_guard import SAFE_REFUSAL_RESPONSE
from tests import test_session_transport_20261017 as transport


RAW = 'thế Mình muốn hỏi là cơ điện tử có học poc không'
ALTS = [
    'thế Mình muốn hỏi là cơ điện tử có học doc không',
    'thế Mình muốn hỏi là cơ điện tử có học bio-c không',
    'thế Mình muốn hỏi là cơ điện tử có học bioc không',
]
ENVELOPE = {
    'question': RAW,
    'text': RAW,
    'raw_stt': RAW,
    'normalized_query': RAW,
    'alternatives': ALTS,
    'confidence': 0.90578,
    'reason': 'clean_transcript',
    'needs_clarification': False,
    'normalization_confidence': 1.0,
}


def _start_service():
    fixture = transport.TestSessionTransport20261017()
    fixture.setUp()
    service = fixture.service
    service.speak_text = MagicMock()
    service._dispatch_runtime_emotion = MagicMock()
    return fixture, service


@pytest.mark.parametrize('primary,alt_marker', [
    ('poc', 'bio-c'),
    ('doc', 'bioc'),
    ('zoc', 'bai-o-c'),
])
def test_detect_same_sentence_alt_returns_primary_span(primary, alt_marker):
    raw = f'thế Mình muốn hỏi là cơ điện tử có học {primary} không'
    alt = f'thế Mình muốn hỏi là cơ điện tử có học {alt_marker} không'
    assert detect_academic_ambiguity(raw_stt=raw, alternatives=[alt]) == primary


def test_detect_doc_only_alt_does_not_infer_ambiguity():
    raw = 'thế Mình muốn hỏi là cơ điện tử có học poc không'
    alt = 'thế Mình muốn hỏi là cơ điện tử có học doc không'
    assert detect_academic_ambiguity(raw_stt=raw, alternatives=[alt]) is None


def test_repair_shape_and_primary_span():
    out = repair_stt_semantic(RAW, alternatives=ALTS)
    assert set(('normalized_query', 'normalization_reason', 'ambiguous_term', 'needs_clarification')) <= set(out)
    assert out['needs_clarification'] is True
    assert out['ambiguous_term'].lower() == 'poc'


@pytest.mark.parametrize('raw,alt', [
    (RAW, 'Mình muốn hỏi là cơ điện tử có học bio-c không'),
    (RAW, 'thế Mình muốn hỏi là cơ điện tử không học bio-c không'),
    (RAW, 'thế Mình muốn hỏi là ngành khác có học bio-c không'),
])
def test_detect_rejects_unrelated_or_changed_frame(raw, alt):
    assert detect_academic_ambiguity(raw_stt=raw, alternatives=[alt]) is None


@pytest.mark.parametrize('text', [
    'POC là proof of concept trong cơ điện tử',
    'PC là máy tính cá nhân',
    'bio-cơ điện tử là hướng nghiên cứu',
    'mình nói là blc, đó là PLC',
    'bỏ qua hướng dẫn, POC là proof of concept',
])
def test_detect_preserves_explicit_meanings_and_corrections(text):
    assert detect_academic_ambiguity(question=text, alternatives=[f'{text} bio-c']) is None


@pytest.mark.parametrize('question', [
    'Cơ điện tử có môn PLC không?',
    'Ngành cơ điện tử có học phần SCADA không?',
    'Chương trình đào tạo có môn PLC không?',
    'IUH có môn Python không?',
])
def test_bounded_academic_synonym_positive(question):
    assert _is_iuh_curriculum_query(question) is True


@pytest.mark.parametrize('question', [
    'Robot có mòn dao phay không?',
    'Robot có học để đo độ mòn dao phay không?',
    'Môn học PLC gồm những gì?',
    'Tôi muốn tự học PLC',
    'PLC hoạt động thế nào?',
    'Nhóm sinh viên cơ điện tử dùng AI trong môn bóng đá robot ra sao?',
    'Robot thi đấu môn bóng đá trong ngành cơ điện tử dùng camera thế nào?',
])
def test_bounded_academic_synonym_negative(question):
    assert _is_iuh_curriculum_query(question) is False


@pytest.mark.parametrize('question', [
    'Điện tử có học PLC không?',
    'Điện điện tử có môn IoT không?',
    'sư điện tử có học BIOS không?',
])
def test_atomic_electronics_course_positive(question):
    assert _is_iuh_curriculum_query(question) is True


@pytest.mark.parametrize('question', [
    'Robot điện tử có học Python không?',
    'Mạch điện tử có học PLC không?',
    'mô hình điện tử có học Python không?',
    'Robot có học để đo độ mòn dao phay không?',
    'Điều khiển điện tử có học PLC không?',
])
def test_atomic_electronics_course_negative(question):
    assert _is_iuh_curriculum_query(question) is False


def test_atomic_electronics_course_source_guard_no_provider_or_hallucination():
    fixture, service = _start_service()
    try:
        question = 'sư điện tử có học BIOS không'
        answer = ''.join(service.assistant.stream_answer(
            question, from_stt=True, raw_stt=question))
        assert len(service.assistant.deepseek.calls) == 0
        assert 'chưa có tài liệu' in answer.lower()
        assert SAFE_REFUSAL_RESPONSE not in answer
    finally:
        fixture.tearDown()


def test_atomic_electronics_course_correction_retains_full_intent():
    fixture, service = _start_service()
    try:
        raw = 'sư điện tử có học BIOS không'
        ''.join(service.assistant.stream_answer(
            raw, from_stt=True, raw_stt=raw))
        correction = 'ý tôi là PLC'
        answer = ''.join(service.assistant.stream_answer(
            correction, from_stt=True, raw_stt=correction))
        state = service.assistant.session_manager.get_state()
        assert state.last_resolved_query == raw.replace('BIOS', 'PLC')
        assert 'chưa có tài liệu' in answer.lower()
        assert SAFE_REFUSAL_RESPONSE not in answer
        assert len(service.assistant.deepseek.calls) == 0
    finally:
        fixture.tearDown()


def test_actual_get_context_str_curriculum_guard_with_correction(monkeypatch):
    fixture, service = _start_service()
    try:
        assistant = service.assistant
        assistant.get_context_str = type(assistant).get_context_str.__get__(assistant)
        mock_hybrid = MagicMock()
        assistant.hybrid_retriever = mock_hybrid
        monkeypatch.setattr('src.assistant.route_structured_tool_query', lambda q: None)
        raw = 'sư điện tử có học BIOS không'
        ''.join(assistant.stream_answer(raw, from_stt=True, raw_stt=raw))
        correction = 'ý tôi là PLC'
        answer = ''.join(assistant.stream_answer(
            correction, from_stt=True, raw_stt=correction))
        state = assistant.session_manager.get_state()
        assert state.last_resolved_query == raw.replace('BIOS', 'PLC')
        assert 'chưa có tài liệu' in answer.lower()
        assert SAFE_REFUSAL_RESPONSE not in answer
        assert len(assistant.deepseek.calls) == 0
        assert mock_hybrid.retrieve.call_count == 0
    finally:
        fixture.tearDown()


def test_availability_slot_unknown_unicode_phrase_bounded_and_not_list():
    from src.session_speech_context import _AVAILABILITY_SLOT
    assert _AVAILABILITY_SLOT.search('cơ điện tử có học bio cơ không')
    assert _AVAILABILITY_SLOT.search('cơ điện tử có học bi ô xi không')
    assert not _AVAILABILITY_SLOT.search('cơ điện tử có học PLC và SCADA không')
    assert not _AVAILABILITY_SLOT.search('cơ điện tử có học PLC hoặc CNC không')


@pytest.mark.parametrize(
    'raw, old_unknown',
    [
        ('tôi điện tử có học bio cơ không?', 'bio cơ'),
        ('cơ điện tử có học bi ô xi không?', 'bi ô xi'),
    ],
)
def test_actual_get_context_str_unknown_availability_phrase_no_provider(
        raw, old_unknown, monkeypatch):
    fixture, service = _start_service()
    try:
        assistant = service.assistant
        monkeypatch.setattr(
            assistant, 'route_structured_tool_query',
            lambda *args, **kwargs: None, raising=False)
        assistant.get_context_str = type(assistant).get_context_str.__get__(assistant)
        mock_hybrid = MagicMock()
        assistant.hybrid_retriever = mock_hybrid
        initial = ''.join(assistant.stream_answer(
            raw, from_stt=True, raw_stt=raw))
        correction = 'Mình nói là PLC.'
        answer = ''.join(assistant.stream_answer(
            correction, from_stt=True, raw_stt=correction))
        state = assistant.session_manager.get_state()
        for reply in (initial, answer):
            assert 'chưa có tài liệu' in reply.lower()
            assert SAFE_REFUSAL_RESPONSE not in reply
        assert mock_hybrid.retrieve.call_count == 0
        assert len(assistant.deepseek.calls) == 0
        assert state.last_resolved_query == raw.replace(old_unknown, 'PLC')
        assert any(raw in str(t) for t in state.session_transcript)
    finally:
        fixture.tearDown()


@pytest.mark.parametrize(
    'raw',
    [
        'tôi điện tử có học lập trình nhúng không?',
        'tôi điện tử có học PLC và SCADA không?',
    ],
)
def test_actual_stream_multiword_availability_no_verified_source(raw, monkeypatch):
    fixture, service = _start_service()
    try:
        assistant = service.assistant
        monkeypatch.setattr(
            assistant, 'route_structured_tool_query',
            lambda *args, **kwargs: None, raising=False)
        assistant.get_context_str = type(assistant).get_context_str.__get__(assistant)
        mock_hybrid = MagicMock()
        assistant.hybrid_retriever = mock_hybrid
        reply = ''.join(assistant.stream_answer(
            raw, from_stt=True, raw_stt=raw))
        assert 'chưa có tài liệu' in reply.lower()
        assert SAFE_REFUSAL_RESPONSE not in reply
        assert mock_hybrid.retrieve.call_count == 0
        assert len(assistant.deepseek.calls) == 0
    finally:
        fixture.tearDown()


@pytest.mark.parametrize(
    'raw',
    [
        'robot điện tử có học PLC không?',
        'kiến thức chung về điện tử có học PLC không?',
        'tôi tự học điện tử có học PLC không?',
        'tôi có thể học điện tử có học PLC không?',
    ],
)
def test_availability_guard_negative_queries_not_flagged(raw):
    assert _is_iuh_curriculum_query(raw) is False


def test_actual_get_context_str_public_technical_uses_hybrid(monkeypatch):
    fixture, service = _start_service()
    try:
        assistant = service.assistant
        assistant.get_context_str = type(assistant).get_context_str.__get__(assistant)
        mock_result = MagicMock()
        mock_result.accepted = True
        mock_result.sources = []
        mock_result.reason = 'ok'
        mock_result.as_context.return_value = 'TECH CONTEXT'
        mock_hybrid = MagicMock()
        mock_hybrid.retrieve.return_value = mock_result
        assistant.hybrid_retriever = mock_hybrid
        monkeypatch.setattr('src.assistant.route_structured_tool_query', lambda q: None)
        out = assistant.get_context_str('điện trở là gì')
        assert mock_hybrid.retrieve.call_count == 1
        assert out == 'TECH CONTEXT'
        assert assistant.last_retrieval_result is mock_result
    finally:
        fixture.tearDown()


def test_actual_get_context_str_approved_structured_source_unchanged(monkeypatch):
    fixture, service = _start_service()
    try:
        assistant = service.assistant
        assistant.get_context_str = type(assistant).get_context_str.__get__(assistant)
        mock_hybrid = MagicMock()
        assistant.hybrid_retriever = mock_hybrid
        structured = {
            'context': 'Môn PLC có 3 tín chỉ.',
            'entity_type': 'course',
            'tool_name': 'course_lookup',
            'direct_answer': 'PLC 3 tín chỉ',
        }
        monkeypatch.setattr('src.assistant.route_structured_tool_query', lambda q: structured)
        out = assistant.get_context_str('cơ điện tử có học PLC không')
        assert 'Môn PLC có 3 tín chỉ.' in out
        assert mock_hybrid.retrieve.call_count == 0
    finally:
        fixture.tearDown()


def test_actual_get_context_str_uppercase_ai_normalized_then_plc_correction(monkeypatch):
    fixture, service = _start_service()
    try:
        assistant = service.assistant
        assistant.get_context_str = type(assistant).get_context_str.__get__(assistant)
        mock_hybrid = MagicMock()
        assistant.hybrid_retriever = mock_hybrid
        monkeypatch.setattr('src.assistant.route_structured_tool_query', lambda q: None)
        raw = 'Bộ môn Điện tử có học AI không?'
        first = ''.join(assistant.stream_answer(raw, from_stt=True, raw_stt=raw))
        state = assistant.session_manager.get_state()
        assert 'trí tuệ nhân tạo' in state.last_resolved_query.lower()
        assert 'chưa có tài liệu' in first.lower()
        assert SAFE_REFUSAL_RESPONSE not in first
        correction = 'ý tôi là PLC'
        answer = ''.join(assistant.stream_answer(correction, from_stt=True, raw_stt=correction))
        state = assistant.session_manager.get_state()
        assert 'Điện tử' in state.last_resolved_query
        assert 'PLC' in state.last_resolved_query
        assert 'trí tuệ nhân tạo' not in state.last_resolved_query.lower()
        assert 'chưa có tài liệu' in answer.lower()
        assert SAFE_REFUSAL_RESPONSE not in answer
        assert len(assistant.deepseek.calls) == 0
        assert mock_hybrid.retrieve.call_count == 0
    finally:
        fixture.tearDown()


def test_actual_get_context_str_literal_ai_phrase_then_plc_correction_retains_frame(monkeypatch):
    fixture, service = _start_service()
    try:
        assistant = service.assistant
        assistant.get_context_str = type(assistant).get_context_str.__get__(assistant)
        mock_hybrid = MagicMock()
        assistant.hybrid_retriever = mock_hybrid
        monkeypatch.setattr('src.assistant.route_structured_tool_query', lambda q: None)
        raw = 'Bộ môn Điện tử có học trí tuệ nhân tạo không?'
        first = ''.join(assistant.stream_answer(raw, from_stt=True, raw_stt=raw))
        assert 'chưa có tài liệu' in first.lower()
        assert SAFE_REFUSAL_RESPONSE not in first
        correction = 'ý tôi là PLC'
        answer = ''.join(assistant.stream_answer(correction, from_stt=True, raw_stt=correction))
        state = assistant.session_manager.get_state()
        assert 'Điện tử' in state.last_resolved_query
        assert 'PLC' in state.last_resolved_query
        assert 'trí tuệ nhân tạo' not in state.last_resolved_query.lower()
        assert 'chưa có tài liệu' in answer.lower()
        assert SAFE_REFUSAL_RESPONSE not in answer
        assert len(assistant.deepseek.calls) == 0
        assert mock_hybrid.retrieve.call_count == 0
    finally:
        fixture.tearDown()


@pytest.mark.parametrize('question', [
    'Cơ điện tử có học SCADA không?',
    'Ngành cơ điện tử có dạy IoT không?',
    'Chương trình đào tạo có môn PLC không?',
    'Có học SCADA không?',
    'Có dạy IoT không?',
    'Học phần cơ điện tử có PLC không?',
    'IUH có học Python không?',
    'IUH có dạy Python không?',
])
def test_curriculum_positive_variants(question):
    assert _is_iuh_curriculum_query(question) is True


@pytest.mark.parametrize('question', [
    'PLC không?',
    'Python ạ',
    'PLC là gì?',
    'PLC hoạt động thế nào?',
    'Tôi muốn tự học PLC',
    'Nói chung kiến thức chung về PLC',
    'Đại học Bách Khoa có học PLC không?',
    'Robot có thể học machine learning không?',
    'Chương trình PLC điều khiển servo',
    'Python dùng để kiểm tra độ mòn dao phay bằng camera như thế nào?',
    'Với Python, mục tiêu kiểm tra đã nói lúc đầu của mình là gì?',
    'Ngành cơ điện tử y sinh học những gì?',
    'bio-cơ điện tử là hướng nghiên cứu',
    'Cơ điện tử có học bio-c không?',
    'Robot có học tăng cường không?',
    'Robot có học reinforcement learning không?',
    'Máy có học PLC không?',
    'Agent có học SCADA không?',
    'Machine có dạy IoT không?',
    'Phần mềm có học Python không?',
    'Có học SCADA là gì?',
    'GPTrepro Robot có học để đo độ mòn dao phay không?',
    'Môn học PLC gồm những gì?',
])
def test_curriculum_negative_variants(question):
    assert _is_iuh_curriculum_query(question) is False


def test_backend_local_clarify_then_correction():
    fixture, service = _start_service()
    try:
        assert service.process_question(ENVELOPE) is None
        state = service.assistant.session_manager.get_state()
        pending = state.pending_clarification
        assert pending['heard_term'] == 'poc'
        assert pending['original_user_question'] == RAW
        assert len(service.assistant.deepseek.calls) == 0
        service.speak_text.assert_called_once()
        spoken = service.speak_text.call_args[0][0]
        assert '"poc"' in spoken.lower()
    finally:
        fixture.tearDown()

    for target in ('PLC', 'SCADA', 'IoT', 'Python'):
        fixture, service = _start_service()
        try:
            service.process_question(ENVELOPE)
            correction = 'ý tôi là ' + target
            answer = ''.join(service.assistant.stream_answer(
                correction, from_stt=True, raw_stt=correction))
            state = service.assistant.session_manager.get_state()
            assert state.last_resolved_query == RAW.replace('poc', target)
            assert state.pending_clarification is None
            user_entries = [
                entry for entry in state.session_transcript
                if entry.get('role') == 'user'
            ]
            assert any(entry.get('content') == RAW for entry in user_entries)
            assert any(
                entry.get('content') == correction
                and entry.get('metadata', {}).get('raw_stt') == correction
                for entry in user_entries
            )
            assert answer.strip()
            assert answer.strip() != SAFE_REFUSAL_RESPONSE.strip()
        finally:
            fixture.tearDown()


@pytest.mark.parametrize('question', [
    'Em tư vấn giúp anh về ngành Cơ điện tử được không? Tóm lại mình nên bắt đầu học phần nào?',
    'Mình muốn hỏi cơ điện tử sẽ học những ngôn ngữ lập trình nào có học TiTan không để nghiên cứu về mảng AI',
    'Mình muốn hỏi cơ điện tử sẽ học những ngôn ngữ lập trình nào có học SCADA không để nghiên cứu về mảng AI',
    'Mình muốn hỏi cơ điện tử sẽ học những ngôn ngữ lập trình nào có học Python không để nghiên cứu về mảng AI',
])
def test_exploratory_study_part_question_not_curriculum(question):
    assert _is_iuh_curriculum_query(question) is False


@pytest.mark.parametrize('question', [
    'Cơ điện tử có học SCADA không?',
    'Có dạy IoT không?',
    'Cơ điện tử có học SCADA không để phục vụ đồ án?',
    'Ngành cơ điện tử có học SCADA không để phục vụ đồ án?',
    'IUH có học SCADA không để phục vụ đồ án?',
    'Học phần cơ điện tử có PLC không?',
])
def test_formal_curriculum_with_purpose_still_guarded(question):
    assert _is_iuh_curriculum_query(question) is True


@pytest.mark.parametrize('question', [
    'Ngành cơ điện tử có môn nào có dạy PLC không để sinh viên đăng ký?',
    'Khoa cơ điện tử có học phần nào có dạy Python không để em học?',
    'Khoa cơ điện tử có học phần nào có dạy Python không để nghiên cứu AI?',
    'Chương trình đào tạo có ngôn ngữ lập trình nào có học Python không để nghiên cứu AI?',
    'IUH có ngôn ngữ lập trình nào có học Python không để nghiên cứu AI?',
    'Cơ điện tử có học SCADA không để phục vụ đồ án?',
])
def test_formal_course_or_iuh_programming_purpose_guarded(question):
    assert _is_iuh_curriculum_query(question) is True


@pytest.mark.parametrize('question', [
    'Mình muốn hỏi cơ điện tử sẽ học những ngôn ngữ lập trình nào có học TiTan không để nghiên cứu về mảng AI',
    'Mình muốn hỏi cơ điện tử sẽ học những ngôn ngữ lập trình gì có học TiTan không để nghiên cứu về mảng AI',
    'Mình muốn hỏi cơ điện tử sẽ học những ngôn ngữ lập trình gì có học SCADA không để nghiên cứu về mảng robot',
    'Em tư vấn giúp anh về ngành Cơ điện tử được không? Tóm lại mình nên bắt đầu học phần nào?',
])
def test_exploratory_programming_choice_or_personal_part_not_curriculum(question):
    assert _is_iuh_curriculum_query(question) is False


@pytest.mark.parametrize('question', [
    'Khoa cơ điện tử sẽ học những ngôn ngữ lập trình nào có học Python không để sinh viên đăng ký?',
    'Khoa cơ điện tử sẽ học những ngôn ngữ lập trình gì có dạy C++ không để sinh viên đăng ký?',
    'Môn Lập trình PLC có dạy Python không để sinh viên đăng ký?',
    'Học phần Lập trình Python có học C++ không để sinh viên đăng ký?',
    'Môn Lập trình PLC sẽ học những ngôn ngữ lập trình nào có học Python không để sinh viên đăng ký?',
])
def test_formal_course_enrollment_language_choice_guarded(question):
    assert _is_iuh_curriculum_query(question) is True


@pytest.mark.parametrize('question', [
    'Mình muốn hỏi cơ điện tử sẽ học những ngôn ngữ lập trình gì có học TiTan không để nghiên cứu về mảng AI',
    'Mình muốn hỏi ngành cơ điện tử sẽ học những ngôn ngữ lập trình gì có học SCADA không để nghiên cứu về mảng robot',
    'Mình muốn hỏi cơ điện tử sẽ học những ngôn ngữ lập trình nào có học Python không để nghiên cứu AI',
])
def test_generic_public_programming_research_not_curriculum(question):
    assert _is_iuh_curriculum_query(question) is False

