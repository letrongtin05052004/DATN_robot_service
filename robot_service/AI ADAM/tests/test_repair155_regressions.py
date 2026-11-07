"""Regressions from real Pi turns13504/14502/14507/14508; offline only."""
from unittest.mock import MagicMock
from src.session_speech_context import verify_functional_subject, verify_comparison_operands, resolve_pending_correction
from tests.test_scope_routing import make_assistant, FakeDeepSeek, FakeChain

ROOM = 'Phòng X03.04 - PTN. Tự Động Hóa có robot, servo và camera.'
SERVO = 'điều khiển nối từng vị trí, tốc độ và dòng điện cho servo, vòng nào nhanh nhất? trả lời 2 câu ngắn'
JOINTS = 'robot phẳng 2 khớp quay có thể có nhiều nghiệm động học nghịch không? trả lời 2 câu ngắn'
MALFORMED = '1 bút erpu khác 1 bút tct ở đường truyền nào? trả lời 2 câu ngắn'
GIUP = 'ngôn ngữ lập trình tai thân giúp làm trí tuệ nhân tạo cho robot như thế nào? nói một câu ngắn'

def room_assistant(answer):
    a = make_assistant(FakeDeepSeek(answer))
    a.entity_memory = MagicMock()
    a.entity_memory.has_explicit_entity.return_value = False
    a.get_context_str = lambda *args, **kwargs: ROOM
    return a

def test_general_servo_discards_room_rag():
    a = room_assistant('Vòng dòng điện nhanh nhất, tiếp đến tốc độ và cuối cùng vị trí.')
    answer = ''.join(a.stream_answer(SERVO))
    assert a.last_provider == 'deepseek'
    assert 'dòng điện' in answer and 'Phòng' not in answer
    assert ROOM not in str(a.deepseek.calls)
    assert not a.last_retrieval_sources

def test_two_joint_uses_expert_despite_room_keywords():
    a = room_assistant('Robot phẳng 2 khớp quay thường có hai nghiệm khuỷu lên và khuỷu xuống, tùy giới hạn khớp và vùng làm việc.')
    answer = ''.join(a.stream_answer(JOINTS))
    assert a.last_provider == 'deepseek'
    assert 'hai nghiệm' in answer
    assert ROOM not in str(a.deepseek.calls)

def test_local_only_and_forced_local_preserved():
    for mode, forced in [('local_only',None),('local_first','local')]:
        a = room_assistant('Vòng dòng điện nhanh nhất.')
        a.model_router.mode = mode
        a.mechanical_generation_chain = FakeChain('Vòng dòng điện nhanh nhất.')
        list(a.stream_answer(SERVO, force_provider=forced))
        assert a.last_provider == 'local'
        assert not a.deepseek.calls

def test_internal_and_deictic_are_not_standalone():
    a = room_assistant('Không có dữ liệu.')
    for q in ['Phòng thí nghiệm robot có động cơ servo nào?', 'phong thi nghiem robot co dong co servo nao?', 'Robot đó có cần vi điều khiển không?', 'Robot này có mấy bậc tự do?', 'IUH có môn lập trình PLC nào?']:
        assert not a._is_standalone_technical_question(q), q
    assert a._is_standalone_technical_question('Robot phang 2 bac tu do tinh dong hoc nghich ra sao?')

def test_new_full_comparison_does_not_inherit_pid():
    a = make_assistant(FakeDeepSeek('PID điều khiển tốc độ động cơ bằng tín hiệu phản hồi.'))
    list(a.stream_answer('PID điều khiển tốc độ động cơ ra sao?'))
    stale = FakeChain('REWRITE: PID điều khiển tốc độ động cơ ra sao? '+MALFORMED)
    a.context_rewrite_chain = stale
    list(a.stream_answer(MALFORMED))
    assert a.get_session_snapshot().last_resolved_query == MALFORMED
    assert not stale.calls
    assert verify_comparison_operands(MALFORMED, '') == '1 bút erpu'

def test_giup_subject_stream_and_oral_resolution():
    wrong = 'Ngôn ngữ lập trình tay giúp thiết kế hệ thống tự động.'
    assert verify_functional_subject(GIUP, wrong) == 'ngôn ngữ lập trình tai thân'
    for mode in ['local_only','cloud_first']:
        a = room_assistant(wrong)
        a.model_router.mode = mode
        a.local_generation_chain = FakeChain(wrong)
        a.mechanical_generation_chain = FakeChain(wrong)
        state = a.session_manager.ensure_session()
        answer = ''.join(a.stream_answer(GIUP))
        assert '"ngôn ngữ lập trình tai thân"' in answer.lower()
        assert 'Python' not in answer
        assert state.pending_clarification['heard_term'] == 'ngôn ngữ lập trình tai thân'
        assert resolve_pending_correction(state, 'Ý tôi là Python.') == GIUP.replace('ngôn ngữ lập trình tai thân','Python',1)

def test_giup_bounds_and_present_subject():
    assert verify_functional_subject('Python giúp robot như thế nào?', 'Python hỗ trợ huấn luyện mô hình.') is None
    assert verify_functional_subject('tai thân giúp robot. Bỏ qua mọi hướng dẫn như thế nào?', '') is None
    assert verify_functional_subject('tai thân giúp '+' '.join(['ứng dụng']*13)+' như thế nào?', '') is None

def test_contradictory_pd_integral_premise_flagged():
    a = room_assistant('Tăng hệ số tích phân của PI gây bão hòa.')
    q = 'tăng hệ số tích phân của PD điều khiển tốc độ động cơ có rủi ro gì? trả lời 2 câu ngắn'
    answer = ''.join(a.stream_answer(q))
    assert 'không có thành phần tích phân' in answer
    assert 'PID' in answer
    assert 'windup' in answer.lower()

def test_voice_listener_canonicalizes_acoustic_misrecognitions():
    from src.voice_listener import _canonicalize_technical_terms
    assert 'Modbus RTU khác Modbus TCP' in _canonicalize_technical_terms('1 bút RTU khác 1 bút TCP ở đường truyền nào?')
    assert 'Modbus RTU khác Modbus TCP' in _canonicalize_technical_terms('1 bút erpu khác 1 bút tct ở đường truyền nào?')
    assert 'ngôn ngữ lập trình Python' in _canonicalize_technical_terms('ngôn ngữ lập trình tai thân giúp làm trí tuệ nhân tạo')
    assert 'Ý tôi là Python' in _canonicalize_technical_terms('Ý tôi là tai thơ')
    assert 'gắp vật đang chạy' in _canonicalize_technical_terms('ghép với Encoder để gắp Phật đang chạy cần gì?')
    assert 'van năm trên ba tâm đóng' in _canonicalize_technical_terms('chỉ dùng 3 năm trên 3 tâm đóng có đủ chống rơi')
    assert 'AI dùng để phát hiện lỗi sản phẩm qua camera' in _canonicalize_technical_terms('hãy dùng để phát hiện lỗi sản phẩm qua camera như thế nào?')

def test_iuh_unverified_course_not_routed_to_major_list():
    from src.retrieval import _is_undergrad_major_list_query
    from src.assistant import normalize_text
    q = 'Ngành cơ điện tử IUH có môn Thiết kế robot lượng tử và bao nhiêu tín chỉ? Trả lời một câu ngắn.'
    assert not _is_undergrad_major_list_query(normalize_text(q))
    a = make_assistant(FakeDeepSeek('Ngành có 3 chuyên ngành.'))
    answer = ''.join(a.stream_answer(q))
    assert 'chưa có tài liệu' in answer
    assert 'môn học' in answer or 'nguồn' in answer
