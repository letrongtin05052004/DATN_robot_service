"""Unit tests for `RoomRegistry` and `NavigationIntentRouter` against real IUH FME data."""

from __future__ import annotations

from pathlib import Path
import sys

AI_ADAM_DIR = Path(__file__).resolve().parents[1]
if str(AI_ADAM_DIR) not in sys.path:
    sys.path.insert(0, str(AI_ADAM_DIR))

from src.navigation.intent_router import IntentKind, NavigationIntentRouter
from src.navigation.room_registry import RoomRegistry
from src.navigation.session_mode_policy import NavMode


def _make_router() -> tuple[RoomRegistry, NavigationIntentRouter]:
    registry = RoomRegistry.from_defaults()
    router = NavigationIntentRouter(registry)
    return registry, router


def test_registry_loads_exact_14_floor3_rooms_plus_home_excludes_balcony_and_marks_floor2():
    registry, _ = _make_router()

    expected_floor3 = {
        "X03.01A": "giao_vu_khoa",
        "X03.01B": "truong_khoa",
        "X03.02A": "pho_truong_khoa_a",
        "X03.02B": "pho_truong_khoa_b",
        "X03.03": "ptn_co_dien_tu",
        "X03.04": "ptn_tu_dong_hoa",
        "X03.05": "khi_nen_thuy_luc_1",
        "X03.06": "bo_mon_co_dien_tu",
        "X03.07": "ptn_nha_may_thong_minh",
        "X03.08": "pth_cad_cam_cae",
        "X03.09": "pth_cnc_1",
        "X03.10": "ptn_do_luong",
        "X03.11": "ptn_cnc_2",
        "X03.12": "ptn_in_3d_edm",
    }

    for code, expected_key in expected_floor3.items():
        entry = registry.get_by_code(code)
        assert entry is not None, f"Missing Floor-3 room {code}"
        assert entry.key == expected_key
        assert entry.navigable is True
        assert entry.pose is not None

    # Utility corridor waypoint `hanh_lang_nam` MUST be excluded from room registry
    assert registry.get_by_key("hanh_lang_nam") is None

    home = registry.get_by_key("home")
    assert home is not None and home.navigable is True
    assert abs(home.pose[0] - 8.0) < 1e-3
    assert abs(home.pose[1] - 10.5) < 1e-3
    assert abs(home.pose[2] - 3.14159) < 1e-3

    floor2 = registry.get_by_code("X02.02")
    assert floor2 is not None
    assert floor2.navigable is False


def test_spoken_vietnamese_room_codes_staff_names_and_honorific_collision_safety():
    registry, router = _make_router()

    m_spoken = registry.resolve("Dẫn mình tới phòng X 3 chấm 8")
    assert m_spoken.status == "EXACT"
    assert m_spoken.room is not None and m_spoken.room.room_code == "X03.08"

    m_words = registry.resolve("Cho em đến phòng X không ba không một A")
    assert m_words.status == "EXACT"
    assert m_words.room is not None
    assert m_words.room.room_code == "X03.01A"
    assert m_words.room.key == "giao_vu_khoa"

    m_dean = registry.resolve("Dẫn em tới gặp thầy Nam trưởng khoa")
    assert m_dean.status == "EXACT"
    assert m_dean.matched_by == "staff_name"
    assert m_dean.room is not None and m_dean.room.room_code == "X03.01B"

    # Staff-name navigation MUST return CONFIRM_NAVIGATION with presence disclaimer
    r_staff = router.route("Dẫn em tới gặp thầy Nam", nav_mode=NavMode.ENGAGED)
    assert r_staff.kind == IntentKind.CONFIRM_NAVIGATION
    assert r_staff.room is not None and r_staff.room.room_code == "X03.01B"
    assert "không rõ thầy/cô có đang ở phòng không" in r_staff.clarification_prompt.lower()

    # Accent-collision guard: "có" / "thấy" MUST NOT false-match honorifics "cô" / "thầy"
    assert registry.resolve("Phòng thực hành có máy tiện vạn năng không?").status == "NONE"
    assert registry.resolve("Em thấy ngành cơ điện tử học có khó không?").status == "NONE"

    m_floor2 = registry.resolve("Dẫn mình tới gặp thầy Đặng Hoàng Minh")
    assert m_floor2.status == "EXACT"
    assert m_floor2.room is not None
    assert m_floor2.room.room_code == "X02.02"
    assert m_floor2.room.navigable is False


def test_ambiguous_vice_dean_and_cnc_lab_request_clarification():
    _, router = _make_router()

    r_vd = router.route("Dẫn mình đến phòng phó trưởng khoa", nav_mode=NavMode.ENGAGED)
    assert r_vd.kind == IntentKind.CLARIFY_ROOM
    assert "X03.02A" in r_vd.clarification_prompt or "X03.02B" in r_vd.clarification_prompt

    # Polite particle "ạ" must NEVER be treated as Vice Dean suffix A
    r_vd_polite = router.route("dẫn em tới phòng phó trưởng khoa ạ", nav_mode=NavMode.ENGAGED)
    assert r_vd_polite.kind == IntentKind.CLARIFY_ROOM
    assert {c.room_code for c in r_vd_polite.candidates} == {"X03.02A", "X03.02B"}

    # Explicit literal A/B resolves to X03.02A / X03.02B
    r_vd_a = router.route("dẫn em tới phòng phó trưởng khoa A", nav_mode=NavMode.ENGAGED)
    assert r_vd_a.kind == IntentKind.NAVIGATE
    assert r_vd_a.room is not None and r_vd_a.room.room_code == "X03.02A"

    r_cnc = router.route("Dẫn mình đến phòng CNC", nav_mode=NavMode.ENGAGED)
    assert r_cnc.kind == IntentKind.CLARIFY_ROOM
    assert "X03.09" in r_cnc.clarification_prompt or "X03.11" in r_cnc.clarification_prompt


def test_t0_controls_accent_safety_dung_collisions_and_ket_thuc_questions():
    _, router = _make_router()

    # Informational question naming a room MUST remain QA_CHAT
    qa_res = router.route("Phòng X03.08 dạy môn gì và có thiết bị gì?", nav_mode=NavMode.ENGAGED)
    assert qa_res.kind == IntentKind.QA_CHAT

    # Explicit guidance verb with explicit room -> NAVIGATE
    nav_res = router.route("Dẫn mình tới phòng X03.08", nav_mode=NavMode.ENGAGED)
    assert nav_res.kind == IntentKind.NAVIGATE
    assert nav_res.room is not None and nav_res.room.room_code == "X03.08"

    # Floor-2 non-navigable room -> NON_NAVIGABLE_ROOM verbal direction
    non_nav = router.route("Dẫn mình tới phòng X02.02", nav_mode=NavMode.ENGAGED)
    assert non_nav.kind == IntentKind.NON_NAVIGABLE_ROOM
    assert "lầu" in non_nav.clarification_prompt.lower() or "tầng" in non_nav.clarification_prompt.lower()

    # T0 safety stop intercepted in GUIDING_MOVING, ARRIVED_REACQUIRE, ENGAGED, GUIDING_PAUSED
    for idx, mode in enumerate(
        (NavMode.GUIDING_MOVING, NavMode.ARRIVED_REACQUIRE, NavMode.ENGAGED, NavMode.GUIDING_PAUSED)
    ):
        t = 10.0 + idx * 5.0
        res = router.route("Dừng lại", nav_mode=mode, now_mono=t)
        assert res.kind == IntentKind.CONTROL_PAUSE
        # Duplicate within 2.0s cooldown -> CONTROL_NOOP
        dup = router.route("Dừng lại", nav_mode=mode, now_mono=t + 0.8)
        assert dup.kind == IntentKind.CONTROL_NOOP

    # Single-word accented "Dừng!" + natural emergency stop phrases with particles/questions
    # ("Dừng lại nào", "Khoan đã, có ai kìa", "Dừng lại, sao đi nhanh thế?") MUST trigger CONTROL_PAUSE!
    for s_idx, stop_utt in enumerate(
        (
            "Dừng!",
            "Dừng lại nào",
            "Khoan đã, có ai kìa",
            "Dừng lại, sao đi nhanh thế?",
        )
    ):
        acc_stop = router.route(
            stop_utt, nav_mode=NavMode.GUIDING_MOVING, now_mono=40.0 + s_idx * 3.0
        )
        assert acc_stop.kind == IntentKind.CONTROL_PAUSE, f"Expected CONTROL_PAUSE for {stop_utt!r}"
        assert NavigationIntentRouter.is_homing_stop_or_cancel_phrase(stop_utt) is True

    # N3 Regression: "Đúng rồi", "Phòng nào dùng máy CNC?", "Cô Dung ở đâu?" MUST NEVER trigger CONTROL_PAUSE!
    for mode in (NavMode.ENGAGED, NavMode.GUIDING_MOVING):
        assert NavigationIntentRouter.is_emergency_stop_phrase("Đúng rồi") is False
        assert NavigationIntentRouter.is_emergency_stop_phrase("Phòng nào dùng máy CNC?") is False
        assert NavigationIntentRouter.is_emergency_stop_phrase("Cô Dung ở đâu?") is False

        r_dung_cnc = router.route("Phòng nào dùng máy CNC?", nav_mode=mode, now_mono=55.0)
        assert r_dung_cnc.kind == IntentKind.QA_CHAT

        r_co_dung = router.route("Cô Dung ở đâu?", nav_mode=mode, now_mono=56.0)
        assert r_co_dung.kind == IntentKind.QA_CHAT

    # "Đúng rồi" MUST resolve to CONTROL_CONFIRM when awaiting_confirmation=True (both ENGAGED & GUIDING_PAUSED)
    for mode in (NavMode.ENGAGED, NavMode.GUIDING_PAUSED):
        r_dung_roi = router.route(
            "Đúng rồi", nav_mode=mode, awaiting_confirmation=True, now_mono=58.0
        )
        assert r_dung_roi.kind == IntentKind.CONTROL_CONFIRM

    # Cancel phrase during HOMING maps to CONTROL_PAUSE (never ENGAGED)
    homing_cancel = router.route("Không đi nữa", nav_mode=NavMode.HOMING, now_mono=62.0)
    assert homing_cancel.kind == IntentKind.CONTROL_PAUSE
    assert NavigationIntentRouter.is_homing_stop_or_cancel_phrase("không đi nữa") is True

    # Standalone thanks vs explicit standalone farewell while moving
    thanks_res = router.route("Cảm ơn em nhé", nav_mode=NavMode.GUIDING_MOVING, now_mono=66.0)
    assert thanks_res.kind == IntentKind.POLITE_THANKS_IN_MOTION
    bye_res = router.route("Tạm biệt Adam", nav_mode=NavMode.GUIDING_MOVING, now_mono=68.0)
    assert bye_res.kind == IntentKind.FAREWELL_DURING_NAV

    # N4 Regression: Questions containing "kết thúc" or "bye" MUST stay QA_CHAT while moving!
    ket_thuc_q = "Đợt đăng ký học phần kết thúc khi nào?"
    assert NavigationIntentRouter.is_standalone_farewell(ket_thuc_q) is False
    assert NavigationIntentRouter.is_farewell_or_stop_utterance(ket_thuc_q) is False
    r_ket_thuc = router.route(ket_thuc_q, nav_mode=NavMode.GUIDING_MOVING, now_mono=66.0)
    assert r_ket_thuc.kind == IntentKind.QA_CHAT

    # Strict confirmation: standalone "Có ạ" confirms, but question containing "có" does NOT
    confirm_yes = router.route(
        "Có ạ", nav_mode=NavMode.ENGAGED, awaiting_confirmation=True, now_mono=70.0
    )
    assert confirm_yes.kind == IntentKind.CONTROL_CONFIRM

    confirm_question = router.route(
        "Phòng đó có máy phay không?",
        nav_mode=NavMode.ENGAGED,
        awaiting_confirmation=True,
        now_mono=72.0,
    )
    assert confirm_question.kind != IntentKind.CONTROL_CONFIRM


def test_two_turn_anaphora_requires_explicit_demonstrative_and_requests_confirmation():
    _, router = _make_router()

    # Turn 1: Q&A mentions X03.08 (recorded via route + observe_qa_turn without double-counting turns)
    q1 = router.route("Phòng X03.08 có những thiết bị thực hành nào?", nav_mode=NavMode.ENGAGED)
    assert q1.kind == IntentKind.QA_CHAT
    observed = router.observe_qa_turn(
        "Phòng X03.08 có những thiết bị thực hành nào?",
        "Phòng X03.08 là phòng thực hành CAD/CAM/CAE.",
    )
    assert observed is not None and observed.room_code == "X03.08"

    # Non-demonstrative destination ("dẫn tôi đi vệ sinh") MUST NOT hijack to X03.08!
    not_anaphora = router.route("Dẫn tôi đi vệ sinh", nav_mode=NavMode.ENGAGED)
    assert not_anaphora.kind == IntentKind.QA_CHAT

    # Turn 2 within 2-turn window with explicit demonstrative ("tới phòng đó") -> CONFIRM_NAVIGATION
    follow = router.route("Vậy dẫn mình tới phòng đó đi", nav_mode=NavMode.ENGAGED)
    assert follow.kind == IntentKind.CONFIRM_NAVIGATION
    assert follow.room is not None and follow.room.room_code == "X03.08"


def test_cnc2_glued_digits_mechatronics_office_and_unknown_room_clarification():
    """Task 4: Voice log regression tests for CNC2, Mechatronics office X03.06, and unknown room."""
    registry, router = _make_router()

    for utt in (
        "Bạn hãy dẫn mình đến phòng CNC2 đi.",
        "Bạn hãy dẫn mình đến phòng thực hành CNC2 đi.",
        "Dẫn em tới phòng CNC hai",
    ):
        res = router.route(utt, nav_mode=NavMode.ENGAGED)
        assert res.kind == IntentKind.NAVIGATE, f"Expected NAVIGATE for {utt!r}, got {res}"
        assert res.room is not None and res.room.room_code == "X03.11"

    # Mechatronics department room MUST resolve to X03.06 (never X03.10 or X03.07)
    res_cdt = router.route("Dẫn mình đến phòng bộ môn cơ điện tử", nav_mode=NavMode.ENGAGED)
    assert res_cdt.kind == IntentKind.NAVIGATE
    assert res_cdt.room is not None and res_cdt.room.room_code == "X03.06"

    # Explicit guide verb + explicit room noun ('phòng ...') that does not match any room -> CLARIFY_ROOM
    res_unknown_room = router.route("Bạn hãy dẫn mình đến phòng thí nghiệm vũ trụ đi", nav_mode=NavMode.ENGAGED)
    assert res_unknown_room.kind == IntentKind.CLARIFY_ROOM

    # 'hướng dẫn' is an informational verb ('instruct'), NOT physical navigation 'dẫn'
    res_huong_dan = router.route("Bạn hướng dẫn mình đăng ký phòng lab với", nav_mode=NavMode.ENGAGED)
    assert res_huong_dan.kind == IntentKind.QA_CHAT

    # Full phrase 'phòng thí nghiệm cơ điện tử' must resolve to X03.03 (PTN. Cơ Điện Tử), never X03.06
    res_ptn_cdt = router.route("Dẫn mình đến phòng thí nghiệm cơ điện tử", nav_mode=NavMode.ENGAGED)
    assert res_ptn_cdt.kind == IntentKind.NAVIGATE
    assert res_ptn_cdt.room is not None and res_ptn_cdt.room.room_code == "X03.03"


if __name__ == "__main__":
    test_registry_loads_exact_14_floor3_rooms_plus_home_excludes_balcony_and_marks_floor2()
    test_spoken_vietnamese_room_codes_staff_names_and_honorific_collision_safety()
    test_ambiguous_vice_dean_and_cnc_lab_request_clarification()
    test_t0_controls_accent_safety_dung_collisions_and_ket_thuc_questions()
    test_two_turn_anaphora_requires_explicit_demonstrative_and_requests_confirmation()
    print("ALL test_navigation_room_and_intent TESTS PASSED")
