import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../src')))

from src.assistant import MECHANICAL_EXPERT_PROMPT
from tests.test_scope_routing import FakeChain, FakeDeepSeek, make_assistant

PRIOR = (
    "Với ngành cơ điện tử bạn khuyên em học vi điều khiển và PLC "
    "mức nào để làm robot?"
)
NEXT_ROBOT = "robot dùng máy tính nhúng có cần vi điều khiển riêng không"
NEXT_PLC = "PLC S7-1200 có cần module truyền thông riêng không"
SAFE_DOMAIN_TEXT = (
    "Máy tính nhúng có thể điều khiển robot qua GPIO hoặc driver; "
    "vi điều khiển riêng không bắt buộc cho mọi robot."
)


def test_standalone_robot_query_exact_chain_none():
    assistant = make_assistant(FakeDeepSeek(SAFE_DOMAIN_TEXT))
    assistant.context_rewrite_chain = None
    assistant.ask(PRIOR)
    assistant.ask(NEXT_ROBOT)
    snapshot = assistant.get_session_snapshot()
    assert snapshot.last_resolved_query == NEXT_ROBOT


def test_standalone_robot_query_ignores_stale_chain():
    assistant = make_assistant(FakeDeepSeek(SAFE_DOMAIN_TEXT))
    assistant.ask(PRIOR)
    stale = FakeChain("REWRITE: " + PRIOR + " " + NEXT_ROBOT)
    assistant.context_rewrite_chain = stale
    assistant.ask(NEXT_ROBOT)
    snapshot = assistant.get_session_snapshot()
    assert snapshot.last_resolved_query == NEXT_ROBOT
    assert stale.calls == []


def test_standalone_plc_query_ignores_stale_chain():
    assistant = make_assistant(FakeDeepSeek(SAFE_DOMAIN_TEXT))
    assistant.ask(PRIOR)
    stale = FakeChain("REWRITE: " + PRIOR + " " + NEXT_PLC)
    assistant.context_rewrite_chain = stale
    assistant.ask(NEXT_PLC)
    snapshot = assistant.get_session_snapshot()
    assert snapshot.last_resolved_query == NEXT_PLC
    assert stale.calls == []


def test_standalone_predicate_excludes_real_ellipsis():
    assistant = make_assistant(FakeDeepSeek(SAFE_DOMAIN_TEXT))
    assert assistant._is_standalone_technical_question(NEXT_ROBOT)
    assert assistant._is_standalone_technical_question(NEXT_PLC)
    for ellipsis in (
        "ngành này học những gì?",
        "vậy tại sao nên học PLC?",
        "hai cái đó khác nhau thế nào?",
        "bạn vừa nói gì về PLC?",
        "hướng đó cần học gì?",
        "dùng nó như thế nào?",
        "nó có cần module riêng không?",
    ):
        assert not assistant._is_standalone_technical_question(ellipsis), ellipsis


def test_ellipsis_nganh_nay_still_uses_history():
    assistant = make_assistant(FakeDeepSeek(SAFE_DOMAIN_TEXT))
    assistant.ask(PRIOR)
    question = "ngành này học những gì?"
    stale = FakeChain("REWRITE: Về ngành cơ điện tử, ngành này học những gì?")
    assistant.context_rewrite_chain = stale
    assistant.ask(question)
    snapshot = assistant.get_session_snapshot()
    assert snapshot.last_resolved_query != question or len(stale.calls) > 0


def test_mechanical_expert_prompt_has_closure_rules():
    prompt = MECHANICAL_EXPERT_PROMPT
    assert "trả lời trực tiếp yêu cầu mới" in prompt
    assert "không bắt buộc cho mọi robot" in prompt
    assert "hỏi làm rõ thay vì tự bịa" in prompt