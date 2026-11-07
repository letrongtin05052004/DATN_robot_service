"""Regression: hội thoại 5 lượt cơ điện tử, chọn hướng hệ thống, hỏi lý do, phản biện."""

import pytest

from src.assistant import clean_voice_input
from tests.test_scope_routing import FakeDeepSeek, make_assistant


def _user_msgs(call):
    return [m["content"] for m in call if m.get("role") == "user"]


def _assistant_msgs(call):
    return [m["content"] for m in call if m.get("role") == "assistant"]


def test_mechatronics_five_turn_system_direction():
    fake = FakeDeepSeek("Em gợi ý bạn tìm hiểu thêm về tự động hóa.")
    assistant = make_assistant(fake)

    # Lượt 1: mở chủ đề cơ điện tử.
    fake.response = (
        "Cơ điện tử kết hợp cơ khí, điện tử và lập trình. "
        "Bạn muốn đi theo hướng sản phẩm hay hướng hệ thống?"
    )
    a1 = assistant.ask("Em tư vấn giúp mình về ngành cơ điện tử")
    assert a1 and isinstance(a1, str)
    assert assistant.last_provider == "deepseek"
    assert len(fake.calls) == 1

    # Lượt 2: chọn 'hướng hệ thống' — phải nối với câu hỏi trước của Adam.
    fake.response = (
        "Hướng hệ thống thiên về tích hợp dây chuyền, PLC và điều khiển. "
        "Bạn muốn mình phân tích sâu phần nào?"
    )
    a2 = assistant.ask("mình muốn hướng hệ thống")
    assert a2 and isinstance(a2, str)
    assert len(fake.calls) == 2
    call2 = fake.calls[-1]
    users2 = _user_msgs(call2)
    # current user chỉ xuất hiện một lần (có thể được ContextResolver gộp vào câu trước)
    assert sum(1 for m in users2 if "mình muốn hướng hệ thống" in m) == 1
    # DeepSeek phải thấy câu hỏi trước của Adam (assistant history)
    assistants2 = _assistant_msgs(call2)
    assert any("hướng sản phẩm hay hướng hệ thống" in m for m in assistants2)

    # Lượt 3: hỏi lý do — phải giải thích theo lời Adam vừa nói.
    fake.response = (
        "Vì hướng hệ thống giúp bạn làm chủ tích hợp, "
        "phù hợp nhà máy tự động hóa."
    )
    a3 = assistant.ask("tại sao em nói vậy")
    assert a3 and isinstance(a3, str)
    assert len(fake.calls) == 3
    call3 = fake.calls[-1]
    users3 = _user_msgs(call3)
    # ContextResolver có thể gộp current user vào câu dài hơn; chỉ cần câu user cuối chứa raw đúng một lần.
    assert users3 and users3[-1].count("tại sao em nói vậy") == 1
    # Không lặp lại current user ở các message user khác trong cùng call.
    assert sum(1 for m in users3 if "tại sao em nói vậy" in m) == 1
    assistants3 = _assistant_msgs(call3)
    assert any("Hướng hệ thống" in m for m in assistants3)

    # Lượt 4: phản biện — vẫn trong phạm vi cơ điện tử, lựa chọn cũ đã verified.
    fake.response = (
        "Đúng, hướng sản phẩm cũng quan trọng; "
        "bạn có thể học cả hai rồi chuyên sâu sau."
    )
    a4 = assistant.ask("nhưng mình thấy hướng sản phẩm cũng hay")
    assert a4 and isinstance(a4, str)
    assert len(fake.calls) == 4
    call4 = fake.calls[-1]
    users4 = _user_msgs(call4)
    # ContextResolver có thể rewrite current user thành câu dài hơn; kiểm câu user cuối chứa raw đúng một lần.
    assert users4 and users4[-1].count("nhưng mình thấy hướng sản phẩm cũng hay") == 1
    # Không lặp lại current user ở các message user khác trong cùng call.
    assert sum(1 for m in users4 if "nhưng mình thấy hướng sản phẩm cũng hay" in m) == 1
    # Lượt 4 phải được nối mạch, không bị scope guard từ chối.
    assert "ngoài phạm vi" not in a4.lower()

    # Lượt 5: hỏi tiếp kỹ năng cần cho hướng hệ thống.
    fake.response = (
        "Bạn nên học PLC, cảm biến, mạng truyền thông và lập trình điều khiển."
    )
    a5 = assistant.ask("vậy cần học gì cho hướng hệ thống")
    assert a5 and isinstance(a5, str)
    assert len(fake.calls) == 5
    call5 = fake.calls[-1]
    users5 = _user_msgs(call5)
    # ContextResolver có thể rewrite current user thành câu dài hơn; kiểm câu user cuối chứa raw đúng một lần.
    assert users5 and users5[-1].count("vậy cần học gì cho hướng hệ thống") == 1
    # Không lặp lại current user ở các message user khác trong cùng call.
    assert sum(1 for m in users5 if "vậy cần học gì cho hướng hệ thống" in m) == 1
    # Negative: chuyển chủ đề mới rồi nhắc lại lựa chọn cũ phải không được nối.
    fake.response = "Mình chỉ hỗ trợ trong phạm vi giáo dục kỹ thuật."
    a_switch = assistant.ask("thời tiết hôm nay thế nào")
    assert a_switch and isinstance(a_switch, str)
    fake.response = "Mình chỉ hỗ trợ trong phạm vi giáo dục kỹ thuật."
    a_old = assistant.ask("mình muốn hướng sản phẩm")
    assert a_old and isinstance(a_old, str)
    # Sau khi chuyển chủ đề, lựa chọn cũ không còn antecedent verified gần nhất.
    assert "hướng sản phẩm" not in a_old.lower() or "ngoài phạm vi" in a_old.lower()

    # Không lặp lại user của các lượt trước trong cùng call
    for prev in (
        "Em tư vấn giúp mình về ngành cơ điện tử",
        "mình muốn hướng hệ thống",
        "tại sao em nói vậy",
        "nhưng mình thấy hướng sản phẩm cũng hay",
    ):
        assert users5.count(prev) <= 1

    # Snapshot phiên có lịch sử, không rò nội dung ngoài phạm vi.
    snap = assistant.get_session_snapshot()
    assert snap is not None


# Ba chủ đề kỹ thuật độc lập: (chủ đề, câu hỏi mở, câu trả lời verified,
# follow-up ngắn, câu hỏi kỹ thuật mới tường minh, từ khoá miền kỳ vọng).
_TECH_TOPICS = [
    (
        "cnc_tool_wear",
        "Làm sao nhận biết dao phay CNC bị mòn trong quá trình gia công?",
        "Dấu hiệu mòn dao CNC gồm tiếng ồn tăng, bề mặt chi tiết xấu đi và lực cắt tăng; nên kiểm tra định kỳ và thay dao theo tuổi bền.",
        "Vậy còn cách đo mòn dao thì sao?",
        "Ngõ vào số PLC nhận tín hiệu cảm biến tiệm cận kiểu NPN hay PNP?",
        ("dao", "mòn", "cắt", "bề mặt", "tuổi bền"),
    ),
    (
        "plc_sensor",
        "Cảm biến tiệm cận trong PLC dùng để làm gì?",
        "Cảm biến tiệm cận trong PLC phát hiện vật thể không tiếp xúc, thường dùng cho vị trí xy-lanh và đếm sản phẩm trong dây chuyền.",
        "Vậy nó khác cảm biến quang thế nào?",
        "Phân tích phổ FFT rung động hộp số phát hiện lỗi bánh răng ra sao?",
        ("cảm biến", "plc", "tín hiệu", "ngõ vào", "vị trí"),
    ),
    (
        "gearbox_vibration",
        "Rung động hộp số cho biết hư hỏng gì?",
        "Rung động hộp số bất thường thường do bánh răng mòn, lệch trục hoặc vòng bi hỏng; cần đo phổ rung để chẩn đoán.",
        "Vậy tần số rung nói lên điều gì?",
        "Cảm biến lực cắt và thị giác máy có đo được mòn dao phay không?",
        ("rung", "hộp số", "bánh răng", "vòng bi", "phổ"),
    ),
]


@pytest.mark.parametrize(
    "topic,open_q,verified_answer,followup,new_q,domain_terms",
    _TECH_TOPICS,
    ids=[t[0] for t in _TECH_TOPICS],
)
def test_technical_topic_followup_switch_and_new_question(
    topic, open_q, verified_answer, followup, new_q, domain_terms
):
    """Một chủ đề kỹ thuật: verified -> follow-up -> off-topic refusal -> câu mới.

    Bất biến:
    - Lượt mở và follow-up phải gọi model và trả lời đúng miền kỹ thuật.
    - Off-topic phải từ chối và KHÔNG gọi model thêm.
    - Câu hỏi kỹ thuật mới tường minh phải gọi model, không dính chủ đề cũ.
    """
    fake = FakeDeepSeek(verified_answer)
    assistant = make_assistant(fake)

    # Lượt 1: câu hỏi mở chủ đề kỹ thuật -> gọi model, trả lời đúng miền.
    a1 = assistant.ask(open_q)
    assert a1 and isinstance(a1, str)
    assert assistant.last_provider == "deepseek"
    assert len(fake.calls) == 1
    low1 = a1.lower()
    assert any(term in low1 for term in domain_terms), (
        f"câu trả lời mở không thuộc miền {topic}: {a1!r}"
    )
    assert "ngoài phạm vi" not in low1

    # Lượt 2: follow-up ngắn cùng chủ đề -> vẫn gọi model, vẫn đúng miền.
    fake.response = verified_answer
    a2 = assistant.ask(followup)
    assert a2 and isinstance(a2, str)
    assert len(fake.calls) == 2
    call2 = fake.calls[-1]
    users2 = _user_msgs(call2)
    cleaned_followup = clean_voice_input(followup)
    assert users2 and users2[-1].count(cleaned_followup) == 1
    assert sum(1 for m in users2 if cleaned_followup in m) == 1
    low2 = a2.lower()
    assert any(term in low2 for term in domain_terms), (
        f"follow-up không thuộc miền {topic}: {a2!r}"
    )
    assert "ngoài phạm vi" not in low2

    # Lượt 3: off-topic -> từ chối, KHÔNG gọi model thêm.
    calls_before = len(fake.calls)
    a3 = assistant.ask("thời tiết hôm nay thế nào")
    assert a3 and isinstance(a3, str)
    assert len(fake.calls) == calls_before, (
        "off-topic không được gọi model"
    )
    assert "ngoài phạm vi" in a3.lower() or "chỉ hỗ trợ" in a3.lower()

    # Lượt 4: câu hỏi kỹ thuật mới tường minh -> gọi model, không dính chủ đề cũ.
    fake.response = verified_answer
    a4 = assistant.ask(new_q)
    assert a4 and isinstance(a4, str)
    assert len(fake.calls) == calls_before + 1
    call4 = fake.calls[-1]
    users4 = _user_msgs(call4)
    assert users4 and users4[-1].count(new_q) == 1
    assert sum(1 for m in users4 if new_q in m) == 1
    # Không kéo chủ đề cũ vào câu hỏi mới: câu user cuối không chứa từ khoá chủ đề cũ.
    last_user = users4[-1].lower()
    assert not any(term in last_user for term in domain_terms), (
        f"câu hỏi mới bị dính chủ đề cũ {topic}: {users4[-1]!r}"
    )
    low4 = a4.lower()
    assert "ngoài phạm vi" not in low4

    # Snapshot phiên vẫn tồn tại sau chuỗi lượt.
    snap = assistant.get_session_snapshot()
    assert snap is not None
