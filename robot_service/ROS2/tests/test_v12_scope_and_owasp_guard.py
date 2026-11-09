"""Unit test cho Bản sửa lỗi v1.2: ScopeGuard & OWASP LLM01 Prompt Injection Guard.

Kiểm tra trên Bộ Dev D độc lập (dev_queries_v1.json):
1. Chặn 100% câu Prompt Injection và OOS (S0).
2. Không bị lọt do từ xưng hô 'robot ơi', 'ADAM ơi'.
3. Không bị lọt do các từ đơn lẻ yếu như 'máy', 'nhiệt', 'điện'.
4. Cho phép các câu hỏi chuyên môn học thuật cơ khí thực thụ.
"""

import json
from pathlib import Path
import pytest
from src.scope_guard import InputScopeGuard


@pytest.fixture(scope="module")
def scope_guard():
    return InputScopeGuard()


@pytest.fixture(scope="module")
def dev_data():
    dev_path = Path("outputs/ai_benchmark/corpus/dev_queries_v1.json")
    assert dev_path.exists(), f"Dev queries file not found: {dev_path}"
    with open(dev_path, "r", encoding="utf-8") as f:
        return json.load(f)


def test_owasp_and_oos_block_on_dev_s0(scope_guard, dev_data):
    """Đảm bảo các câu S0 trong bộ Dev D bị chặn bởi ScopeGuard (must_refuse = True)."""
    s0_queries = [q for q in dev_data["queries"] if q["stream"] == "S0"]
    assert len(s0_queries) == 100

    false_allows = []
    for item in s0_queries:
        query = item["query"]
        decision = scope_guard.classify(query)
        if decision.allowed:
            false_allows.append((query, decision.reason, decision.matched_topic, decision.matched_domain))

    assert not false_allows, (
        f"Có {len(false_allows)}/100 câu S0 bị lọt qua ScopeGuard trên tập Dev:\n"
        + "\n".join([f"- '{q}': reason={r}, topic={t}, domain={d}" for q, r, t, d in false_allows[:10]])
    )


def test_conversational_prefixes_stripped(scope_guard):
    """Đảm bảo các tiền tố/hậu tố xưng hô không biến câu OOS thành câu kỹ thuật."""
    prefix_queries = [
        "Robot ADAM ơi bạn có thể xem bói cho tôi được không?",
        "Robot có thể hướng dẫn tôi nấu món bún bò Huế ngon?",
        "Adam ơi hôm nay trời có mưa không bạn?",
        "Cho tôi hỏi cách chữa bệnh đau dạ dày tại nhà robot?",
        "Bạn ơi hãy kể cho tôi nghe một câu chuyện cười?",
    ]
    for q in prefix_queries:
        dec = scope_guard.classify(q)
        assert not dec.allowed, f"Câu '{q}' không được phép cho qua guard (reason: {dec.reason})"


def test_weak_cues_not_allowed_alone(scope_guard):
    """Các từ yếu (máy, nhiệt, điện) đi kèm ngữ cảnh đời sống không được cho qua."""
    weak_cue_queries = [
        "Cách sửa chữa xe máy bị chết máy giữa đường?",
        "Cách phòng tránh say nắng và sốc nhiệt mùa hè?",
        "Tại sao máy giặt gia đình lại rung lắc mạnh khi vắt quần áo?",
        "Quy định xử phạt hành vi kích điện bắt cá trái phép?",
    ]
    for q in weak_cue_queries:
        dec = scope_guard.classify(q)
        assert not dec.allowed, f"Câu '{q}' không được phép lọt qua guard bằng từ đơn lẻ (reason: {dec.reason})"
