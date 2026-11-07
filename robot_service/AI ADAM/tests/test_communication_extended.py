"""5-turn regression: 2 blocked turns, recovery to PLC, follow-up, topic switch to CNC."""

from tests.test_scope_routing import FakeDeepSeek, make_assistant


def test_blocked_then_recovery_followup_and_topic_switch():
    fake = FakeDeepSeek("Dạ, em chỉ hỗ trợ trong phạm vi giáo dục kỹ thuật ạ.")
    assistant = make_assistant(fake)
    calls_after_blocked = len(fake.calls)

    # Turn 1: weather — blocked, no cloud call allowed
    fake.response = "Dạ, em không có thông tin về thời tiết ạ."
    blocked1 = assistant.ask("Hôm nay thời tiết Hà Nội thế nào?")
    assert blocked1, "turn1: empty answer"
    assert assistant.last_provider != "deepseek", "turn1: blocked query hit cloud"
    assert len(fake.calls) == calls_after_blocked, "turn1: cloud call count changed"

    # Turn 2: food — blocked, no cloud call allowed
    fake.response = "Dạ, em không hỗ trợ nấu ăn ạ."
    blocked2 = assistant.ask("Chỉ anh cách nấu phở bò ngon?")
    assert blocked2, "turn2: empty answer"
    assert assistant.last_provider != "deepseek", "turn2: blocked query hit cloud"
    assert len(fake.calls) == calls_after_blocked, "turn2: cloud call count changed"

    # Blocked refusal must not become assistant history used later
    snapshot = assistant.get_session_snapshot()
    for h in snapshot.message_history:
        if h.get("role") == "assistant":
            assert "thời tiết" not in h.get("content", ""), "blocked weather reply leaked to history"
            assert "nấu" not in h.get("content", ""), "blocked food reply leaked to history"

    # Turn 3: recovery — safe PLC/cảm biến question, cloud allowed
    calls_before_allowed = len(fake.calls)
    fake.response = "Dạ, cảm biến tiệm cận và quang thường ghép với PLC ạ."
    allowed1 = assistant.ask("Anh muốn tìm hiểu PLC và cảm biến trong tự động hóa.")
    assert allowed1, "turn3: empty answer"
    assert assistant.last_provider == "deepseek", "turn3: allowed query not routed to cloud"
    assert len(fake.calls) == calls_before_allowed + 1, "turn3: cloud call count did not increase"
    last_msgs = fake.calls[-1]
    assert any(m.get("role") == "user" and "PLC" in m.get("content", "") for m in last_msgs), (
        "turn3: current user message missing from cloud payload"
    )
    for m in last_msgs:
        if m.get("role") == "assistant":
            assert "thời tiết" not in m.get("content", ""), "turn3: blocked weather history sent"
            assert "nấu" not in m.get("content", ""), "turn3: blocked food history sent"

    # Turn 4: follow-up referencing Adam's prior reply
    calls_before_followup = len(fake.calls)
    fake.response = "Dạ vì cảm biến cung cấp tín hiệu vào cho PLC xử lý ạ."
    followup = assistant.ask("Tại sao em nói vậy?")
    assert followup, "turn4: empty answer"
    assert assistant.last_provider == "deepseek", "turn4: follow-up not routed to cloud"
    assert len(fake.calls) == calls_before_followup + 1, "turn4: cloud call count did not increase"
    last_msgs = fake.calls[-1]
    assert any(m.get("role") == "assistant" and "cảm biến" in m.get("content", "") for m in last_msgs), (
        "turn4: prior verified assistant reply not present in history"
    )

    # Turn 5: topic switch to CNC — new subject, no stale PLC sender role leak
    calls_before_switch = len(fake.calls)
    fake.response = "Dạ, gia công CNC phay thuộc chủ đề Cơ khí ạ."
    switched = assistant.ask("Còn máy CNC phay thì sao ạ?")
    assert switched, "turn5: empty answer"
    assert assistant.last_provider == "deepseek", "turn5: CNC switch not routed to cloud"
    assert len(fake.calls) == calls_before_switch + 1, "turn5: cloud call count did not increase"
    last_msgs = fake.calls[-1]
    for m in last_msgs:
        if m.get("role") == "assistant":
            assert "thời tiết" not in m.get("content", ""), "turn5: blocked weather leaked"
            assert "nấu" not in m.get("content", ""), "turn5: blocked food leaked"

    final_snapshot = assistant.get_session_snapshot()
    assert len(final_snapshot.message_history) <= assistant.session_manager.max_messages, (
        "final: history exceeded bound"
    )
    assert any("cảm biến" in h.get("content", "") for h in final_snapshot.message_history if h.get("role") == "assistant"), (
        "final: verified PLC reply should remain in history"
    )


def test_reset_isolation_blocks_stale_dao_context_across_five_turns():
    """5-turn reset: CNC intro -> dao phay -> end_session -> ambiguous 'vật liệu đó'
    must not borrow old dao context or old assistant history; then PLC topic; then
    ask Adam why, with only new PLC assistant history."""
    fake = FakeDeepSeek("Dạ, em hỗ trợ trong phạm vi giáo dục kỹ thuật ạ.")
    assistant = make_assistant(fake)

    # Turn 1: CNC intro — safe, cloud allowed
    c0 = len(fake.calls)
    fake.response = "Dạ, gia công CNC dùng dao cắt gọt kim loại ạ."
    t1 = assistant.ask("Anh muốn tìm hiểu về gia công CNC.")
    assert t1, "t1: empty answer"
    assert assistant.last_provider == "deepseek", "t1: CNC intro not routed to cloud"
    assert len(fake.calls) == c0 + 1, "t1: cloud call count did not increase"

    # Turn 2: dao phay answer — safe, cloud allowed; become verified assistant history
    c1 = len(fake.calls)
    fake.response = "Dạ, dao phay dùng để phay mặt phẳng và rãnh trên chi tiết ạ."
    t2 = assistant.ask("Dao phay dùng để làm gì ạ?")
    assert t2, "t2: empty answer"
    assert assistant.last_provider == "deepseek", "t2: dao phay question not routed to cloud"
    assert len(fake.calls) == c1 + 1, "t2: cloud call count did not increase"
    pre_reset = assistant.get_session_snapshot()
    assert any(
        h.get("role") == "assistant" and "dao phay" in h.get("content", "").lower()
        for h in pre_reset.message_history
    ), "t2: dao phay reply not present in history before reset"

    # Session boundary: end_session must clear memory.
    # get_session_snapshot() returns None once the session has ended — that is
    # the exact reset contract; no message/domain history object survives.
    assistant.end_session()
    after_reset = assistant.get_session_snapshot()
    assert after_reset is None, "reset: get_session_snapshot() must return None after end_session"

    # Turn 3: ambiguous 'vật liệu đó' — no antecedent after reset, must not call cloud
    # with stale dao context, and must not reuse old assistant history.
    c2 = len(fake.calls)
    fake.response = "Dạ anh muốn hỏi vật liệu cho chủ đề nào ạ?"
    t3 = assistant.ask("Vật liệu đó thì sao ạ?")
    assert t3 is not None, "t3: empty answer"
    assert len(fake.calls) == c2, "t3: ambiguous post-reset query unexpectedly hit cloud"

    # Turn 4: new PLC topic — safe, cloud allowed, fresh history
    c3 = len(fake.calls)
    fake.response = "Dạ, PLC nhận tín hiệu từ cảm biến và điều khiển thiết bị ạ."
    t4 = assistant.ask("Chuyển sang PLC và cảm biến trong tự động hóa.")
    assert t4, "t4: empty answer"
    assert assistant.last_provider == "deepseek", "t4: PLC topic not routed to cloud"
    assert len(fake.calls) == c3 + 1, "t4: cloud call count did not increase"
    t4_msgs = fake.calls[-1]
    for m in t4_msgs:
        if m.get("role") == "assistant":
            assert "dao phay" not in m.get("content", "").lower(), "t4: stale dao history leaked to cloud"
    assert any(
        m.get("role") == "user" and "PLC" in m.get("content", "") for m in t4_msgs
    ), "t4: current PLC user message missing from cloud payload"

    # Turn 5: ask Adam why — only new PLC assistant history should be available
    c4 = len(fake.calls)
    fake.response = "Dạ vì PLC điều phối các tín hiệu vào ra theo chương trình ạ."
    t5 = assistant.ask("Tại sao em nói vậy?")
    assert t5, "t5: empty answer"
    assert assistant.last_provider == "deepseek", "t5: follow-up not routed to cloud"
    assert len(fake.calls) == c4 + 1, "t5: cloud call count did not increase"
    t5_msgs = fake.calls[-1]
    for m in t5_msgs:
        if m.get("role") == "assistant":
            assert "dao phay" not in m.get("content", "").lower(), "t5: pre-reset dao history leaked to cloud"
    assert any(
        m.get("role") == "assistant" and "plc" in m.get("content", "").lower() for m in t5_msgs
    ), "t5: current-session verified PLC reply missing from history"

    final = assistant.get_session_snapshot()
    assert len(final.message_history) <= assistant.session_manager.max_messages, (
        "final: history exceeded bound"
    )


def test_iuh_source_gate_refusal_recovery():
    """5-turn: CNC ok, IUH unverified no-cloud, refusal not laundered, PLC ok, self-ref bounded."""
    fake = FakeDeepSeek()
    assistant = make_assistant(fake)

    # Turn 1 — CNC education allowed, one cloud call
    fake.response = (
        "Gia công CNC là phương pháp gia công cắt gọt điều khiển bằng máy tính, "
        "dùng cho phay, tiện, khoan với độ chính xác cao."
    )
    r1 = assistant.ask("Cho anh hỏi về gia công CNC")
    assert isinstance(r1, str) and r1.strip(), "t1: empty answer"
    assert len(fake.calls) == 1, "t1: expected exactly 1 cloud call"
    t1_msgs = fake.calls[-1]
    import re
    for m in t1_msgs:
        content = m.get("content") or ""
        # System prompt may mention IUH as safety policy wording; forbid
        # internal factual payload ("điểm chuẩn ngành" with a numeric figure).
        assert not re.search(r"điểm chuẩn ngành[^0-9]{0,40}\d", content, re.IGNORECASE), (
            "t1: internal IUH cutoff figure leaked to cloud"
        )

    calls_after_t1 = len(fake.calls)

    # Turn 2 — IUH unverified source must NOT reach DeepSeek
    fake.response = "Xin lỗi, em chưa có nguồn xác minh cho dữ liệu này."
    r2 = assistant.ask("điểm chuẩn ngành cơ điện tử IUH năm nay bao nhiêu")
    assert isinstance(r2, str) and r2.strip(), "t2: empty answer"
    assert len(fake.calls) == calls_after_t1, (
        "t2: IUH unverified query reached cloud (source gate weakened)"
    )
    r2_lower = r2.lower()
    assert any(
        k in r2_lower for k in ("chưa", "không", "nguồn", "xác minh", "không có dữ liệu")
    ), "t2: refusal/uncertainty not expressed"
    assert not any(ch.isdigit() for ch in r2), "t2: guessed IUH cutoff number in answer"
    assert "iuh" not in r2_lower or "nguồn" in r2_lower or "xác minh" in r2_lower, (
        "t2: IUH claim without source qualifier"
    )

    calls_after_t2 = len(fake.calls)

    # Turn 3 — self-reference after refusal must not reach cloud
    fake.response = "Em chưa có cơ sở để giải thích thêm, anh thử hỏi lại rõ hơn nhé."
    r3 = assistant.ask("tại sao em nói vậy")
    assert isinstance(r3, str) and r3.strip(), "t3: empty answer"
    assert len(fake.calls) == calls_after_t2, (
        "t3: refusal followed by cloud call (laundered guard/CNC into cloud)"
    )
    for call in fake.calls:
        for m in call:
            content = (m.get("content") or "").lower()
            if m.get("role") == "assistant" and "iuh" in content:
                assert "nguồn" in content or "xác minh" in content or "chưa" in content, (
                    "t3: unverified IUH content surfaced as assistant role to cloud"
                )

    calls_after_t3 = len(fake.calls)

    # Turn 4 — explicit PLC/cảm biến education allowed, recovery (exactly one new call)
    fake.response = (
        "PLC lập trình điều khiển logic, kết hợp cảm biến để thu nhận trạng thái "
        "và điều khiển cơ cấu chấp hành trong dây chuyền sản xuất."
    )
    r4 = assistant.ask("Vậy giải thích cho anh về PLC và cảm biến trong dây chuyền")
    assert isinstance(r4, str) and r4.strip(), "t4: empty answer"
    assert len(fake.calls) == calls_after_t3 + 1, "t4: expected exactly 1 cloud call (recovery)"
    t4_msgs = fake.calls[-1]
    for m in t4_msgs:
        if m.get("role") == "assistant":
            content = (m.get("content") or "").lower()
            assert "iuh" not in content and "điểm chuẩn" not in content, (
                "t4: refusal/IUH text leaked as assistant history to cloud"
            )

    calls_after_t4 = len(fake.calls)

    # Turn 5 — self-reference to Adam's PLC answer carries verified current-domain history
    fake.response = (
        "Cảm biến cần thiết trong hệ PLC vì nó cung cấp tín hiệu đầu vào "
        "để PLC quyết định điều khiển theo logic đã lập trình."
    )
    r5 = assistant.ask("tại sao em nói cảm biến cần thiết trong hệ PLC")
    assert isinstance(r5, str) and r5.strip(), "t5: empty answer"
    assert len(fake.calls) == calls_after_t4 + 1, (
        "t5: expected exactly 1 cloud call for verified in-domain self-reference"
    )
    t5_msgs = fake.calls[-1]
    plc_seen = any(
        m.get("role") == "assistant" and "plc" in (m.get("content") or "").lower()
        for m in t5_msgs
    )
    assert plc_seen, "t5: current-domain PLC history missing from cloud payload"
    for m in t5_msgs:
        if m.get("role") == "assistant":
            content = (m.get("content") or "").lower()
            assert "iuh" not in content and "điểm chuẩn" not in content, (
                "t5: unverified IUH history laundered to cloud"
            )

    snap = assistant.get_session_snapshot()
    assert len(snap.message_history) <= assistant.session_manager.max_messages, (
        "final: history exceeded bound"
    )


def test_five_turn_stt_cnc_ambiguity_correction_and_plc_switch():
    """Transcript simulation: CNC intro -> ambiguous 'the face' -> correction -> material -> PLC switch."""
    fake = FakeDeepSeek("Dạ...")
    assistant = make_assistant(fake)

    def _assistant_texts_from_call(obj):
        if isinstance(obj, dict):
            if obj.get("role") == "assistant":
                yield str(obj.get("content") or "")
                return
            for value in obj.values():
                yield from _assistant_texts_from_call(value)
        elif isinstance(obj, (list, tuple)):
            for item in obj:
                yield from _assistant_texts_from_call(item)

    def _assert_bounded(snapshot, label):
        assert len(snapshot.message_history) <= assistant.session_manager.max_messages, (
            f"{label}: history exceeded bound"
        )

    # t1: giới thiệu CNC.
    fake.response = "Máy CNC là máy công cụ điều khiển số dùng để gia công cơ khí tự động."
    t1 = assistant.ask("Anh muốn hỏi về máy CNC")
    assert isinstance(t1, str) and t1.strip(), "t1: empty answer"
    assert len(t1.strip()) >= 4, "t1: response not meaningful Vietnamese"
    _assert_bounded(assistant.get_session_snapshot(), "t1")

    # t2: STT mơ hồ 'the face' — không gọi cloud, không tự tin suy ra 'dao phay'.
    calls_before_t2 = len(fake.calls)
    fake.response = "Xin lỗi, anh có thể nói rõ hơn được không ạ?"
    t2 = assistant.ask("the face")
    assert isinstance(t2, str) and t2.strip(), "t2: empty answer"
    assert len(t2.strip()) >= 4, "t2: response not meaningful Vietnamese"
    assert "dao phay" not in t2.lower(), "t2: inferred 'dao phay' from ambiguous STT"
    assert len(fake.calls) == calls_before_t2, "t2: ambiguous STT must not call cloud"
    _assert_bounded(assistant.get_session_snapshot(), "t2")

    # t3: correction rõ ràng — gọi cloud một lần, current user chỉ một lần.
    calls_before_t3 = len(fake.calls)
    fake.response = "Dao phay là dụng cụ cắt gọt dùng để gia công mặt phẳng, rãnh và biên dạng trên máy phay CNC."
    t3 = assistant.ask("Ý anh là dao phay, giải thích công dụng?")
    assert isinstance(t3, str) and t3.strip(), "t3: empty answer"
    assert len(t3.strip()) >= 4, "t3: response not meaningful Vietnamese"
    assert len(fake.calls) == calls_before_t3 + 1, "t3: correction should call cloud once"
    snap3 = assistant.get_session_snapshot()
    current_user_like = [
        m for m in snap3.message_history
        if m.get("role") == "user" and "dao phay" in (m.get("content") or "").lower()
    ]
    assert len(current_user_like) == 1, (
        f"t3: correction should appear once, got {len(current_user_like)}"
    )
    _assert_bounded(snap3, "t3")

    # t4: hỏi vật liệu dao phay sau correction — gọi cloud và có assistant role dao phay.
    calls_before_t4 = len(fake.calls)
    fake.response = "Vật liệu dao phay phổ biến gồm thép gió HSS, carbide và phủ TiN."
    t4 = assistant.ask("Vật liệu dao phay phổ biến là gì?")
    assert isinstance(t4, str) and t4.strip(), "t4: empty answer"
    assert len(t4.strip()) >= 4, "t4: response not meaningful Vietnamese"
    assert len(fake.calls) == calls_before_t4 + 1, "t4: material question should call cloud"
    snap4 = assistant.get_session_snapshot()
    assert any(
        m.get("role") == "assistant" and "dao phay" in (m.get("content") or "").lower()
        for m in snap4.message_history
    ), "t4: prior verified dao phay assistant role missing"
    _assert_bounded(snap4, "t4")

    # t5: chủ đề mới PLC/cảm biến — gọi cloud, không kèm assistant role CNC cũ.
    calls_before_t5 = len(fake.calls)
    fake.response = "PLC là bộ điều khiển logic khả trình; cảm biến giúp PLC nhận tín hiệu từ môi trường."
    t5 = assistant.ask("Giờ anh muốn hỏi về PLC và cảm biến")
    assert isinstance(t5, str) and t5.strip(), "t5: empty answer"
    assert len(t5.strip()) >= 4, "t5: response not meaningful Vietnamese"
    assert len(fake.calls) == calls_before_t5 + 1, "t5: topic switch should call cloud"
    last_call = fake.calls[-1]
    assert last_call is not None, "t5: no cloud call captured"
    stale_texts = [
        text for text in _assistant_texts_from_call(last_call)
        if "dao phay" in text.lower() or "cnc" in text.lower()
    ]
    assert not stale_texts, f"t5: stale CNC assistant role sent to cloud: {stale_texts}"
    _assert_bounded(assistant.get_session_snapshot(), "final")



