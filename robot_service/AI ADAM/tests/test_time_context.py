"""Unit & integration tests cho nhận biết thời gian thực (time-aware dialogue) của Robot Adam."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import threading
import time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

import robot_backend
from src import assistant as assistant_mod
from src import social_dialogue, time_context
from src.time_context import (
    DayPart,
    VN_TZ,
    clock_is_reliable,
    day_part,
    daypart_conflicts,
    detect_time_query,
    format_time_query_answer,
    get_time_context,
    now_vn,
)


# ---------------------------------------------------------------------------
# 1. Unit tests cho src/time_context.py
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "hour,minute,expected",
    [
        (4, 59, DayPart.LATE_NIGHT),
        (5, 0, DayPart.MORNING),
        (10, 59, DayPart.MORNING),
        (11, 0, DayPart.NOON),
        (12, 59, DayPart.NOON),
        (13, 0, DayPart.AFTERNOON),
        (17, 59, DayPart.AFTERNOON),
        (18, 0, DayPart.EVENING),
        (21, 59, DayPart.EVENING),
        (22, 0, DayPart.LATE_NIGHT),
        (0, 0, DayPart.LATE_NIGHT),
    ],
)
def test_day_part_boundaries(hour: int, minute: int, expected: DayPart):
    dt = datetime(2026, 12, 7, hour, minute, tzinfo=VN_TZ)
    assert day_part(dt) == expected


def test_utc_aware_converts_to_vn_time():
    utc_dt = datetime(2026, 12, 7, 14, 30, tzinfo=timezone.utc)
    converted = now_vn(utc_dt)
    assert converted.hour == 21
    assert converted.minute == 30
    assert day_part(utc_dt) == DayPart.EVENING


def test_unreliable_clock_year_2000():
    bad_dt = datetime(2000, 1, 1, 10, 0, tzinfo=VN_TZ)
    assert clock_is_reliable(bad_dt) is False
    ctx = get_time_context(bad_dt)
    assert ctx.reliable is False
    assert ctx.prompt_line() == ""


def test_zoneinfo_fallback_returns_utc_plus_7():
    def _boom(_name: str):
        raise RuntimeError("tzdata missing")

    tz = time_context._resolve_vn_tz(zoneinfo_cls=_boom)
    sample = datetime(2026, 12, 7, 12, 0, tzinfo=tz)
    assert sample.utcoffset() == timedelta(hours=7)


def test_daypart_conflicts_rules():
    assert daypart_conflicts("Chúc anh/chị một ngày tốt lành", DayPart.EVENING) != []
    assert daypart_conflicts("Chúc anh/chị một ngày tốt lành", DayPart.LATE_NIGHT) != []
    assert daypart_conflicts("Chúc anh/chị một ngày tốt lành", DayPart.MORNING) == []
    # P2: các biến thể chúc ngày tốt lành / khoảng cách dài hơn 4 từ
    for sentence in (
        "Chúc anh/chị ngày tốt lành ạ!",
        "Một ngày tốt lành nhé anh/chị!",
        "Chúc anh chị và gia đình có một ngày thật vui ạ.",
    ):
        assert daypart_conflicts(sentence, DayPart.EVENING) != [], sentence
        assert daypart_conflicts(sentence, DayPart.LATE_NIGHT) != [], sentence
    # Không nhầm "tôi" với "tối" khi bỏ dấu
    assert daypart_conflicts("Em chào tạm biệt, tôi rất vui", DayPart.EVENING) == []
    assert daypart_conflicts("Em chào tạm biệt, tôi rất vui", DayPart.MORNING) == []
    # Không chặn "một ngày nào đó" không đi kèm "chúc"
    assert daypart_conflicts("Hẹn gặp lại anh/chị một ngày nào đó ạ", DayPart.EVENING) == []


def test_spoken_date_all_seven_weekdays():
    expected = [
        (7, "Thứ Hai"),
        (8, "Thứ Ba"),
        (9, "Thứ Tư"),
        (10, "Thứ Năm"),
        (11, "Thứ Sáu"),
        (12, "Thứ Bảy"),
        (13, "Chủ Nhật"),
    ]
    for day, weekday_vi in expected:
        ctx = get_time_context(datetime(2026, 12, day, 9, 0, tzinfo=VN_TZ))
        assert ctx.spoken_date() == f"{weekday_vi}, ngày {day} tháng 12 năm 2026"


# ---------------------------------------------------------------------------
# 2. Lint toàn bộ pool trong social_dialogue.py
# ---------------------------------------------------------------------------

def test_lint_all_social_dialogue_pools_no_daypart_conflicts():
    pool_pairs = [
        ("greeting", social_dialogue.GREETING_BY_PART, social_dialogue.GREETING_NEUTRAL),
        ("farewell_thanks", social_dialogue.FAREWELL_THANKS_BY_PART, social_dialogue.FAREWELL_THANKS_NEUTRAL),
        ("farewell_standard", social_dialogue.FAREWELL_STANDARD_BY_PART, social_dialogue.FAREWELL_STANDARD_NEUTRAL),
    ]
    for part in DayPart:
        # Wake greeting
        wake = social_dialogue.WAKE_GREETING_BY_PART[part]
        assert daypart_conflicts(wake, part) == [], f"Wake conflict for {part}: {wake}"
        assert daypart_conflicts(social_dialogue.WAKE_GREETING_NEUTRAL, part) == []

        for name, by_part, neutral in pool_pairs:
            assert len(by_part[part]) >= 4, f"Bucket {name}[{part}] quá ít câu"
            for sentence in by_part[part] + neutral:
                conflicts = daypart_conflicts(sentence, part)
                assert conflicts == [], f"Conflict in {name}[{part}]: {sentence!r} -> {conflicts}"
                if part == DayPart.LATE_NIGHT:
                    assert "hôm nay" not in sentence.lower(), (
                        f"Không dùng 'hôm nay' trong pool khuya ({name}): {sentence!r}"
                    )


# ---------------------------------------------------------------------------
# 3. Selection behavior trong social_dialogue.py
# ---------------------------------------------------------------------------

def test_farewell_selection_at_23h_no_conflicts_and_no_consecutive_repeat():
    late = datetime(2026, 12, 7, 23, 15, tzinfo=VN_TZ)
    prev = None
    for _ in range(200):
        resp = social_dialogue.get_social_farewell_response("Tạm biệt Adam", now=late)
        assert daypart_conflicts(resp, DayPart.LATE_NIGHT) == []
        assert resp != prev
        prev = resp


def test_unreliable_clock_only_uses_neutral_pools():
    bad_dt = datetime(2000, 1, 1, 23, 0, tzinfo=VN_TZ)
    assert social_dialogue.get_wake_greeting(now=bad_dt) == social_dialogue.WAKE_GREETING_NEUTRAL
    for _ in range(50):
        assert (
            social_dialogue.get_social_farewell_response("Tạm biệt", now=bad_dt)
            in social_dialogue.FAREWELL_STANDARD_NEUTRAL
        )
        assert (
            social_dialogue.get_social_farewell_response("Cảm ơn tạm biệt", now=bad_dt)
            in social_dialogue.FAREWELL_THANKS_NEUTRAL
        )
        assert (
            social_dialogue.get_social_greeting_response("Xin chào", now=bad_dt)
            in social_dialogue.GREETING_NEUTRAL
        )


# ---------------------------------------------------------------------------
# 4. Assistant integration (prompts, social guard, time_ack)
# ---------------------------------------------------------------------------

class _FakeSocialChain:
    def __init__(self, reply: str):
        self.reply = reply
        self.calls: list[dict] = []

    def stream(self, payload: dict):
        self.calls.append(payload)
        yield self.reply


def _make_light_assistant(clock_dt: datetime):
    from tests.test_scope_routing import FakeDeepSeek, make_assistant

    deepseek = FakeDeepSeek()
    inst = make_assistant(deepseek)
    inst._clock = lambda: clock_dt
    return inst, deepseek


def test_social_farewell_guard_retries_and_falls_back_on_evening_conflict():
    evening = datetime(2026, 12, 7, 21, 0, tzinfo=VN_TZ)
    inst, _ = _make_light_assistant(evening)
    bad_chain = _FakeSocialChain("Dạ em chào tạm biệt, chúc anh/chị một ngày tốt lành ạ!")
    inst.social_farewell_chain = bad_chain

    answer = "".join(inst.stream_answer("Tạm biệt Adam"))
    assert len(bad_chain.calls) == 2
    assert "buổi tối" in bad_chain.calls[1]["question"]
    assert daypart_conflicts(answer, DayPart.EVENING) == []


def test_prompt_renders_time_context_at_evening():
    evening = datetime(2026, 12, 7, 21, 35, tzinfo=VN_TZ)
    inst, deepseek = _make_light_assistant(evening)
    from langchain_core.prompts import ChatPromptTemplate

    prompt = ChatPromptTemplate.from_messages([
        ("system", assistant_mod.SYSTEM_PROMPT),
        ("human", "Câu hỏi: {question}"),
    ])
    inputs = inst._generation_inputs("Khoa Cơ khí ở đâu?", "Văn phòng khoa ở X3.02.")
    messages = prompt.format_messages(**inputs)
    sys_text = messages[0].content
    assert "buổi tối" in sys_text
    assert "21 giờ 35" in sys_text

    # Kiểm tra cả 2 nhánh _deepseek_messages không bị KeyError
    domain_msgs = inst._deepseek_messages(
        "Nguyên lý hộp số hành tinh là gì?", "", use_domain_knowledge=True
    )
    assert "buổi tối" in domain_msgs[0]["content"]
    rag_msgs = inst._deepseek_messages(
        "Khoa Cơ khí ở đâu?", "Văn phòng khoa ở X3.02.", use_domain_knowledge=False
    )
    assert "buổi tối" in rag_msgs[0]["content"]
    assert len(deepseek.calls) == 0


def test_time_query_routes_to_time_ack_without_calling_llm():
    evening = datetime(2026, 12, 7, 21, 35, tzinfo=VN_TZ)
    inst, deepseek = _make_light_assistant(evening)

    ans_time = "".join(inst.stream_answer("Bây giờ là mấy giờ?"))
    assert "21 giờ 35" in ans_time
    assert inst.last_provider == "time_ack"
    assert len(deepseek.calls) == 0

    ans_weekday = "".join(inst.stream_answer("Hôm nay thứ mấy?"))
    assert "Thứ Hai" in ans_weekday
    assert inst.last_provider == "time_ack"
    assert len(deepseek.calls) == 0


def test_domain_time_questions_do_not_trigger_time_ack():
    # Câu nghiệp vụ / di chuyển / cơ khí không được bắt nhầm thành hỏi giờ/ngày
    for sentence in (
        "Phòng thí nghiệm mở cửa mấy giờ?",
        "Hôm nay thứ mấy có lịch học?",
        "Thời gian nộp báo cáo khóa luận khi nào?",
        "Em đi thang máy rồi lên tầng 3 phải không?",
        "Bữa nay thử máy tiện được không?",
        "Hôm nay là ngày khai giảng à?",
        "Hôm nay là ngày cuối nộp hồ sơ phải không?",
        "Bây giờ thang máy hả em?",
        "Hôm nay thang máy à?",
        "Thầy Hùng đến lúc mấy giờ rồi?",
    ):
        assert detect_time_query(sentence) is None, sentence


def test_time_query_variants_with_particles():
    assert detect_time_query("Hôm nay thứ mấy vậy em?") == "weekday"
    assert detect_time_query("Mấy giờ rồi Adam?") == "time"
    assert detect_time_query("Bây giờ thì mấy giờ rồi em?") == "time"
    assert detect_time_query("Em thấy bây giờ là mấy giờ?") == "time"
    assert detect_time_query("Hôm nay ngày bao nhiêu vậy bạn?") == "date"
    assert detect_time_query("Tháng này là tháng mấy rồi?") == "date"
    assert detect_time_query("Tháng này tháng mấy?") == "date"
    assert detect_time_query("Bây giờ là tháng mấy?") == "date"


def test_time_query_with_unreliable_clock_refuses_without_digits():
    bad_dt = datetime(2000, 1, 1, 9, 15, tzinfo=VN_TZ)
    inst, deepseek = _make_light_assistant(bad_dt)

    ans = "".join(inst.stream_answer("Bây giờ là mấy giờ?"))
    assert inst.last_provider == "time_ack"
    assert "đồng bộ" in ans
    assert not any(ch.isdigit() for ch in ans)
    assert len(deepseek.calls) == 0


# ---------------------------------------------------------------------------
# 5. RobotBackendService integration (__greeting__, prewarm, fast goodbye)
# ---------------------------------------------------------------------------

def test_backend_greeting_and_prewarm_at_23h(monkeypatch):
    late = datetime(2026, 12, 7, 23, 10, tzinfo=VN_TZ)
    monkeypatch.setattr(time_context, "_clock", lambda: late)

    # Prewarm gọi download_tts đúng 6 lần, câu đầu là buổi khuya
    warmed: list[str] = []

    def _fake_download_tts(text, **kwargs):
        warmed.append(text)
        return b"MP3", {"cache_hit": False}

    svc = robot_backend.RobotBackendService.__new__(robot_backend.RobotBackendService)
    with patch.object(robot_backend, "download_tts", side_effect=_fake_download_tts):
        th = svc._prewarm_static_tts()
        th.join(timeout=3.0)

    assert len(warmed) == 6
    assert warmed[0] == social_dialogue.WAKE_GREETING_BY_PART[DayPart.LATE_NIGHT]

    # __greeting__ lúc 23h dùng WAKE_GREETING_BY_PART[LATE_NIGHT]
    import queue as _queue

    svc.camera_server = MagicMock()
    svc.camera_server.STATE = {"conversation_active": True, "face_detected": False, "thinking": False, "speaking": False}
    svc.camera_server.STATE_LOCK = threading.Lock()
    svc.camera_server.claim_voice_query.return_value = "__greeting__"
    svc.camera_server.get_turn_segments.return_value = []
    svc.query_queue = _queue.Queue()
    svc._playing_segments = {}
    svc.ws_server = MagicMock()
    svc.social_policy = MagicMock()
    svc.assistant = MagicMock()
    svc.assistant.session_manager.has_active_session.return_value = True
    svc.assistant.session_manager.get_state.return_value = SimpleNamespace(session_id="s1", owner_bound=False)
    svc.assistant.session_manager.check_expiry.return_value = None
    svc.assistant.session_manager.begin_busy.return_value = True
    svc.speak_text = MagicMock()
    svc._dispatch_runtime_emotion = MagicMock()
    svc._last_conversation_active = True
    svc._last_interaction_time = time.monotonic()

    svc.step_run_loop()
    svc.speak_text.assert_called_once()
    spoken = svc.speak_text.call_args.args[0]
    assert spoken == social_dialogue.WAKE_GREETING_BY_PART[DayPart.LATE_NIGHT]


def test_backend_fast_goodbye_at_23h_no_conflict_and_low_latency(monkeypatch):
    late = datetime(2026, 12, 7, 23, 20, tzinfo=VN_TZ)
    monkeypatch.setattr(time_context, "_clock", lambda: late)

    svc = robot_backend.RobotBackendService.__new__(robot_backend.RobotBackendService)
    svc.camera_server = MagicMock()
    svc.camera_server.STATE = {"conversation_active": True}
    svc.camera_server.STATE_LOCK = threading.Lock()
    svc.ws_server = MagicMock()
    svc.social_policy = MagicMock()
    svc.assistant = MagicMock()
    svc.assistant._is_real_goodbye.return_value = True
    svc.assistant._has_continuation_intent.return_value = False
    svc.assistant.scope_guard.classify.return_value = SimpleNamespace(
        allowed=True, matched_domain="social"
    )
    svc.speak_text = MagicMock()
    svc._finalize_goodbye_session = MagicMock()

    durations_ms: list[float] = []
    for _ in range(100):
        t0 = time.perf_counter()
        handled = svc._try_fast_goodbye("Tạm biệt Adam nhé")
        durations_ms.append((time.perf_counter() - t0) * 1000.0)
        assert handled is True
        spoken = svc.speak_text.call_args.args[0]
        assert daypart_conflicts(spoken, DayPart.LATE_NIGHT) == []

    durations_ms.sort()
    p95_ms = durations_ms[94]
    assert p95_ms < 2.0, f"Fast goodbye p95 quá cao: {p95_ms:.3f} ms"
