"""TDD regression & architectural tests for Unified Entity & Relation Resolver,
FTS5 Vietnamese đ/Đ indexing, and CNC2 / X03.06 RAG retrieval accuracy.
"""

from __future__ import annotations

from pathlib import Path
import sqlite3
import sys
import yaml

AI_ADAM_DIR = Path(__file__).resolve().parents[1]
if str(AI_ADAM_DIR) not in sys.path:
    sys.path.insert(0, str(AI_ADAM_DIR))

from src.conversation.entity_memory import EntityMemory
from src.conversation.session_state import SessionState
from src.db_tools import fast_search_khoa, route_structured_tool_query, tra_cuu_phong_ban
from src.retrieval import (
    HybridRetriever,
    _query_terms,
    classify_query_intent,
    expand_natural_query,
    requires_verified_internal_source,
)


DB_PATH = AI_ADAM_DIR / "data" / "khoa_co_khi.db"
WAYPOINTS_PATH = (
    AI_ADAM_DIR.parent / "ROS2" / "src" / "adam_bringup" / "config" / "iuh_x03_waypoints.yaml"
)


def test_ground_truth_x0306_and_x0310_synced_with_waypoints():
    """Task 1: X03.06 is the sole office of Bộ môn Cơ điện tử; X03.10 is strictly PTN. Đo Lường."""
    assert DB_PATH.exists()
    assert WAYPOINTS_PATH.exists()

    with open(WAYPOINTS_PATH, "r", encoding="utf-8") as f:
        wp_data = yaml.safe_load(f) or {}
    waypoints = wp_data.get("waypoints") or {}

    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    try:
        r06 = conn.execute(
            "SELECT * FROM phong_ban WHERE ma_phong = 'X03.06'"
        ).fetchone()
        r10 = conn.execute(
            "SELECT * FROM phong_ban WHERE ma_phong = 'X03.10'"
        ).fetchone()
        assert r06 is not None
        assert r10 is not None

        aliases_06 = (r06["aliases"] or "").lower()
        assert "van phong bo mon co dien tu" in aliases_06
        assert "phong bo mon co dien tu" in aliases_06

        # X03.10 must strictly be PTN. Đo Lường without Bộ môn Cơ điện tử office pollution
        assert "bộ môn cơ điện tử" not in (r10["ten_tieng_viet"] or "").lower()
        aliases_10 = [a.strip() for a in (r10["aliases"] or "").lower().split(",")]
        assert "bo mon co dien tu" not in aliases_10
        assert "van phong bo mon co dien tu" not in aliases_10

        # All Floor-3 room codes in waypoints YAML must exist in SQLite phong_ban
        db_codes = {
            row["ma_phong"]
            for row in conn.execute("SELECT ma_phong FROM phong_ban").fetchall()
        }
        for wp_key, wp_info in waypoints.items():
            if wp_key in ("home", "hanh_lang_nam"):
                continue
            name_vi = str((wp_info or {}).get("name_vi") or "")
            if "(X03." in name_vi:
                code = name_vi.split("(")[-1].rstrip(")").strip()
                assert code in db_codes, f"Waypoint room {code} ({wp_key}) missing in SQLite"
    finally:
        conn.close()


def test_fts5_searches_vietnamese_d_stroke_and_alphanumeric_tokens():
    """Task 1: FTS5 must index đ->d folded tokens so 'điện', 'đo', 'Đặng', and 'CNC2' match."""
    retriever = HybridRetriever()

    # 1. Searching for Mechatronics department head must hit nhan_su (TS. Lê Ngọc Trân) and X03.06
    fts_items_cdt = retriever._fts_search("Trưởng bộ môn cơ điện tử là ai?", limit=10)
    entity_types = {it.source.entity_type for it in fts_items_cdt}
    assert "nhan_su" in entity_types, "FTS5 missed 100% of nhan_su on 'cơ điện tử' due to đ/d mismatch"
    assert any("Lê Ngọc Trân" in it.content for it in fts_items_cdt)

    # 2. Searching for Mechatronics major must hit nganh_dao_tao
    fts_items_major = retriever._fts_search("Ngành công nghệ kỹ thuật cơ điện tử", limit=10)
    assert any(it.source.entity_type == "nganh_dao_tao" for it in fts_items_major)

    # 3. Searching for glued alphanumeric "CNC2" must hit X03.11 (PTN. CNC 2)
    fts_items_cnc2 = retriever._fts_search("Phòng thực hành CNC2", limit=10)
    assert any("X03.11" in it.content for it in fts_items_cnc2)


def test_query_normalizer_splits_alphanumeric_preserves_digits_and_extracts_slots():
    """Task 2: QueryNormalizer splits CNC2 -> cnc 2, strips pronouns/question words, and detects slot."""
    from src.entity_resolver import QueryNormalizer

    q1 = QueryNormalizer.normalize("ai phụ trách phòng bộ môn cơ điện tử?")
    assert q1.slot == "ask_who"
    assert q1.room_category_hint in ("dept_office", "head_office")
    assert "co" in q1.content_tokens
    assert "dien" in q1.content_tokens
    assert "tu" in q1.content_tokens
    assert "ai" not in q1.content_tokens
    assert "phu" not in q1.content_tokens
    assert "trach" not in q1.content_tokens

    q2 = QueryNormalizer.normalize("Bạn hãy dẫn mình đến phòng thực hành CNC2 đi.")
    assert q2.slot == "guide"
    assert "cnc" in q2.content_tokens
    assert "2" in q2.content_tokens
    assert "minh" not in q2.content_tokens
    assert "ban" not in q2.content_tokens


def test_entity_resolver_near_entity_relational_fallback_and_exact_matches():
    """Task 2: EntityResolver resolves 'phòng bộ môn cơ điện tử' -> X03.06 (never X03.07/X03.10)
    and joins relational head_staff (TS. Lê Ngọc Trân).
    """
    from src.entity_resolver import get_entity_resolver

    resolver = get_entity_resolver()

    # Case 1: User's primary bug report
    res_cdt = resolver.resolve_room("ai phụ trách phòng bộ môn cơ điện tử?")
    assert res_cdt.status in ("NEAR", "EXACT")
    assert res_cdt.primary is not None
    assert res_cdt.primary["ma_phong"] == "X03.06"
    head_names = [s["ho_ten"] for s in res_cdt.primary.get("head_staff", [])]
    assert "Lê Ngọc Trân" in head_names

    # Case 2: Log bug report — CNC2 & phòng thực hành CNC2
    for utt in ("Bạn hãy dẫn mình đến phòng CNC2 đi.", "Bạn hãy dẫn mình đến phòng thực hành CNC2 đi."):
        res_cnc2 = resolver.resolve_room(utt)
        assert res_cnc2.status == "EXACT", f"Failed on {utt!r}: {res_cnc2}"
        assert res_cnc2.primary is not None
        assert res_cnc2.primary["ma_phong"] == "X03.11"

    # Case 3: Relational staff join on X03.08 (PGS.TS. Nguyễn Khoa Triều) & X02.02 (PGS.TS. Đặng Hoàng Minh)
    res_cad = resolver.resolve_room("ai phụ trách phòng thực hành CAD/CAM/CAE?")
    assert res_cad.primary is not None and res_cad.primary["ma_phong"] == "X03.08"
    assert any("Nguyễn Khoa Triều" in s["ho_ten"] for s in res_cad.primary.get("head_staff", []))

    res_cstkm = resolver.resolve_room("ai phụ trách phòng bộ môn cơ sở thiết kế máy?")
    assert res_cstkm.primary is not None and res_cstkm.primary["ma_phong"] == "X02.02"
    assert any("Đặng Hoàng Minh" in s["ho_ten"] for s in res_cstkm.primary.get("head_staff", []))


def test_db_tools_and_fast_search_khoa_answer_who_is_in_charge_accurately():
    """Task 2: End-to-end structured lookup for 'ai phụ trách phòng bộ môn cơ điện tử?' and 'CNC2'."""
    q_who = "ai phụ trách phòng bộ môn cơ điện tử?"
    assert classify_query_intent(q_who) == "structured"
    assert requires_verified_internal_source(q_who) is True

    route_res = route_structured_tool_query(q_who)
    assert route_res is not None
    direct = route_res.get("direct_answer") or ""
    assert "X03.06" in direct
    assert "Trưởng bộ môn Cơ điện tử" in direct
    assert "Lê Ngọc Trân" in direct
    assert "Nhà Máy Thông Minh" not in direct
    assert "X03.07" not in direct

    fast_res = fast_search_khoa(q_who)
    assert "X03.06" in fast_res
    assert "Lê Ngọc Trân" in fast_res
    assert "X03.07" not in fast_res

    # Direct room lookup tool must also rank X03.06 #1
    pb_res = tra_cuu_phong_ban.invoke({"tu_khoa": q_who})
    assert "X03.06" in pb_res.splitlines()[0]
    assert "Lê Ngọc Trân" in pb_res

    # CNC2 location query
    q_cnc2 = "Phòng thực hành CNC2 ở đâu?"
    route_cnc2 = route_structured_tool_query(q_cnc2)
    assert route_cnc2 is not None
    direct_cnc2 = route_cnc2.get("direct_answer") or ""
    assert "X03.11" in direct_cnc2
    assert "X02.02" not in direct_cnc2

    fast_cnc2 = fast_search_khoa(q_cnc2)
    assert "X03.11" in fast_cnc2
    assert "X02.02" not in fast_cnc2


def test_entity_memory_tracks_x0306_and_x0311_without_pollution():
    """Task 2: EntityMemory must record X03.06 (not X03.07/X03.10) and X03.11 (not X02.02)."""
    mem = EntityMemory(str(DB_PATH))

    state_cdt = SessionState(session_id="test_cdt")
    mem.update_state(state_cdt, "ai phụ trách phòng bộ môn cơ điện tử?", "")
    assert state_cdt.active_room is not None
    assert state_cdt.active_room["code"] == "X03.06"

    state_cnc2 = SessionState(session_id="test_cnc2")
    mem.update_state(state_cnc2, "Bạn hãy dẫn mình đến phòng thực hành CNC2 đi.", "")
    assert state_cnc2.active_room is not None
    assert state_cnc2.active_room["code"] == "X03.11"


def test_expand_natural_query_and_hybrid_retriever_ranking():
    """Task 3: expand_natural_query must not inject KLTN submission words into general room queries,
    and HybridRetriever must rank X03.06 / Lê Ngọc Trân and X03.11 at the top.
    """
    exp = expand_natural_query("Bạn hãy dẫn mình đến phòng thực hành CNC2 đi.")
    assert "phòng nộp" not in exp.lower()

    retriever = HybridRetriever()
    terms_cnc2 = _query_terms("Bạn hãy dẫn mình đến phòng thực hành CNC2 đi.")
    assert "cnc" in terms_cnc2
    assert "2" in terms_cnc2

    terms_cdt = _query_terms("ai phụ trách phòng bộ môn cơ điện tử?")
    assert "co" in terms_cdt
    assert "dien" in terms_cdt

    ret_cdt = retriever.retrieve("ai phụ trách phòng bộ môn cơ điện tử?", top_k=5)
    assert ret_cdt.accepted is True
    assert ret_cdt.items
    top_text = " ".join(it.content for it in ret_cdt.items[:2])
    assert "X03.06" in top_text or "Lê Ngọc Trân" in top_text
    assert "X03.07" not in ret_cdt.items[0].content

    ret_cnc2 = retriever.retrieve("Phòng thực hành CNC2 ở đâu?", top_k=5)
    assert ret_cnc2.accepted is True
    assert ret_cnc2.items
    assert "X03.11" in ret_cnc2.items[0].content


def test_claude_r1_review_regression_cases():
    """Verify all P0 and P1 edge cases identified in Claude's R1 architectural review."""
    import os
    from src.db_tools import get_db_connection
    from src.entity_resolver import FactAssembler, QueryNormalizer, get_entity_resolver

    resolver = get_entity_resolver()

    # 1. P0-1: "phòng tự động hóa" & "máy tự động" must NOT turn "tự" into "4" or "năm" into "5"
    nq_tdh = QueryNormalizer.normalize("phòng tự động hóa ở đâu?")
    assert "4" not in nq_tdh.folded
    assert "tu" in nq_tdh.content_tokens
    res_tdh = resolver.resolve_room("phòng tự động hóa ở đâu?")
    assert res_tdh.status == "EXACT"
    assert res_tdh.primary is not None and res_tdh.primary["ma_phong"] == "X03.04"

    nq_do = QueryNormalizer.normalize("phòng đo lường ở đâu?")
    assert "do" in nq_do.content_tokens
    res_do = resolver.resolve_room("phòng đo lường ở đâu?")
    assert res_do.status == "EXACT"
    assert res_do.primary is not None and res_do.primary["ma_phong"] == "X03.10"

    # 2. P0-2: FactAssembler must NEVER invent a person in charge for labs that only have a managing department
    res_cnc2_who = resolver.resolve_room("ai phụ trách phòng CNC 2?")
    assert res_cnc2_who.primary is not None and res_cnc2_who.primary["ma_phong"] == "X03.11"
    ans_cnc2_who = FactAssembler.format_room_answer(res_cnc2_who, "ai phụ trách phòng CNC 2?")
    assert "Bộ môn Chế tạo máy" in ans_cnc2_who
    assert "Nguyễn Khoa Triều" not in ans_cnc2_who

    res_sf_who = resolver.resolve_room("ai phụ trách PTN Nhà máy Thông minh?")
    assert res_sf_who.primary is not None and res_sf_who.primary["ma_phong"] == "X03.07"
    ans_sf_who = FactAssembler.format_room_answer(res_sf_who, "ai phụ trách PTN Nhà máy Thông minh?")
    assert "Bộ môn Cơ điện tử" in ans_sf_who
    assert "Lê Ngọc Trân" not in ans_sf_who

    # 3. P0-3: get_db_connection() must NOT mutate database mtime on read connections
    mtime_before = os.path.getmtime(str(DB_PATH))
    conn = get_db_connection()
    conn.execute("SELECT COUNT(*) FROM phong_ban").fetchone()
    conn.close()
    mtime_after = os.path.getmtime(str(DB_PATH))
    assert mtime_after == mtime_before, "get_db_connection() mutated SQLite DB mtime on read!"

    # 4. P1-1: Department room list query ("bộ môn cơ điện tử có những phòng nào?") must return multiple rooms
    res_list = resolver.resolve_room("bộ môn cơ điện tử có những phòng nào?")
    cand_codes = {r["ma_phong"] for r in res_list.candidates}
    assert {"X03.03", "X03.06", "X03.07"}.issubset(cand_codes)
    pb_list_str = tra_cuu_phong_ban.invoke({"tu_khoa": "bộ môn cơ điện tử có những phòng nào?"})
    assert "X03.06" in pb_list_str and "X03.03" in pb_list_str and "X03.07" in pb_list_str

    # 5. P1-2: Asking for a LAB of Bộ môn Cơ điện tử must NOT return office X03.06
    res_lab_cdt = resolver.resolve_room("phòng thí nghiệm của bộ môn cơ điện tử")
    assert res_lab_cdt.primary is not None
    assert res_lab_cdt.primary["ma_phong"] != "X03.06"
    assert all(r["ma_phong"] != "X03.06" for r in res_lab_cdt.candidates)
    assert any(r["ma_phong"] == "X03.03" for r in res_lab_cdt.candidates)

    # 6. P1-3: "phòng CNC ở đâu" without 1/2 must return AMBIGUOUS {X03.09, X03.11}
    res_cnc_amb = resolver.resolve_room("phòng CNC ở đâu?")
    assert res_cnc_amb.status == "AMBIGUOUS"
    assert {r["ma_phong"] for r in res_cnc_amb.candidates} == {"X03.09", "X03.11"}

    # 7. P1-6: format_person_display must not add a period after spelled-out degrees like "Cử nhân"
    disp = FactAssembler.format_person_display(
        {"hoc_ham_hoc_vi": "Cử nhân", "ho_ten": "Phạm Thị Nhẹ", "chuc_vu": "Giáo vụ"}
    )
    assert "Cử nhân." not in disp
    assert "Cử nhân Phạm Thị Nhẹ" in disp

    # 8. R2 Blocker: "ai phụ trách xưởng cơ điện?" and "xưởng cơ điện ở đâu?" must NOT assert X03.03
    res_xcd = resolver.resolve_room("ai phụ trách xưởng cơ điện?")
    assert res_xcd.is_confident_match is False
    assert FactAssembler.format_room_answer(res_xcd, "ai phụ trách xưởng cơ điện?") == ""
    route_xcd_who = route_structured_tool_query("ai phụ trách xưởng cơ điện?")
    assert route_xcd_who is None or "X03.03" not in (route_xcd_who.get("direct_answer") or "")
    route_xcd_where = route_structured_tool_query("xưởng cơ điện ở đâu?")
    assert route_xcd_where is None or "X03.03" not in (route_xcd_where.get("direct_answer") or "")
    fast_xcd_who = fast_search_khoa("ai phụ trách xưởng cơ điện?")
    assert "X03.03" not in fast_xcd_who
    assert "Ngô Văn Cường" in fast_xcd_who

    # 9. R2 Polish: "phòng thiết kế máy ở đâu?", "phòng phó trưởng khoa A", and multi-dept X03.10
    res_tkm = resolver.resolve_room("phòng thiết kế máy ở đâu?")
    assert res_tkm.is_confident_match is True
    assert res_tkm.primary is not None and res_tkm.primary["ma_phong"] == "X02.02"

    res_ptk_a = resolver.resolve_room("phòng phó trưởng khoa A")
    assert res_ptk_a.status == "EXACT"
    assert res_ptk_a.primary is not None and res_ptk_a.primary["ma_phong"] == "X03.02A"

    res_ctm_list = resolver.resolve_room("bộ môn chế tạo máy có những phòng nào?")
    assert "X03.10" in {r["ma_phong"] for r in res_ctm_list.candidates}

    # 10. R3 Blocker 1: Singleton rooms with numbers in name ("P. Khí Nén - Thủy Lực 1", "PTN. IN 3D/EDM")
    for q_kn in ("phòng khí nén ở đâu?", "phòng thủy lực ở đâu?"):
        res_kn = resolver.resolve_room(q_kn)
        assert res_kn.status == "EXACT", f"Failed {q_kn!r}: {res_kn}"
        assert res_kn.primary is not None and res_kn.primary["ma_phong"] == "X03.05"
        assert "X03.05" in fast_search_khoa(q_kn)
        assert "X03.05" in tra_cuu_phong_ban.invoke({"tu_khoa": q_kn})

    assert "X03.12" in tra_cuu_phong_ban.invoke({"tu_khoa": "edm"})

    # 11. R3 Blocker 2: Polite particle "ạ" must NOT be treated as Vice Dean suffix A
    res_ptk_polite = resolver.resolve_room("cho em hỏi phòng phó trưởng khoa ạ")
    assert res_ptk_polite.status == "AMBIGUOUS"
    assert {r["ma_phong"] for r in res_ptk_polite.candidates} == {"X03.02A", "X03.02B"}


def test_dialogue_sequence_cnc2_and_confirmation():
    """Verify the exact 4-turn dialogue sequence reported by user:
    1. STT repair: 'phòng c c 2' -> 'phòng CNC 2'.
    2. Confirmation utterance: 'Đúng rồi, bạn dẫn mình đi đi.' -> IntentKind.CONTROL_CONFIRM.
    3. Direct navigate: 'Bạn hãy dẫn mình đến phòng CNC2 đi.' -> IntentKind.NAVIGATE to ptn_cnc_2.
    4. Direct navigate: 'Bạn hãy dẫn mình đến phòng thực hành CNC2 đi.' -> IntentKind.NAVIGATE to ptn_cnc_2.
    """
    from src.voice_listener import repair_stt_semantic
    from src.navigation.intent_router import NavigationIntentRouter, NavMode, IntentKind
    from src.navigation.room_registry import RoomRegistry

    # 1. STT repair
    res = repair_stt_semantic(
        "Trong hàng đợi của bạn có phòng c c 2, bây giờ bạn hãy dẫn mình đến đó đi.", []
    )
    assert "CNC 2" in res.get("normalized_query", "")

    res_cc2 = repair_stt_semantic("phòng CC 2 ở đâu", [])
    assert "CNC 2" in res_cc2.get("normalized_query", "")

    res_cctv = repair_stt_semantic("phòng c c t v ở đâu", [])
    assert "CNC" not in res_cctv.get("normalized_query", "")

    # 2. Intent routing & confirmation
    reg = RoomRegistry.from_defaults()
    router = NavigationIntentRouter(reg)

    # Standalone / affirmative confirmations
    for conf_text in (
        "Đúng rồi, bạn dẫn mình đi đi.",
        "dẫn mình đi đi",
        "Vâng, bạn dẫn mình đi nhé",
        "ừ dẫn em đi luôn",
        "đúng rồi phòng CNC 2",
        "đúng, dẫn mình đi",
        "đúng dẫn mình đi đi",
    ):
        route_c = router.route(conf_text, nav_mode=NavMode.ENGAGED, awaiting_confirmation=True)
        assert route_c.kind == IntentKind.CONTROL_CONFIRM, f"Failed confirm {conf_text!r}"

    # Denials when awaiting confirmation
    for deny_text in (
        "không về trạm home đâu",
        "không phải phòng CNC 2",
        "không, không phải phòng X03.08",
        "thôi khỏi dẫn",
    ):
        route_d = router.route(deny_text, nav_mode=NavMode.ENGAGED, awaiting_confirmation=True)
        assert route_d.kind == IntentKind.CONTROL_DENY, f"Failed deny {deny_text!r}"

    # Non-confirmations when awaiting confirmation: new room, home, or non-room guidance
    route_diff_room1 = router.route(
        "dẫn mình đi phòng CNC 1 đi",
        nav_mode=NavMode.ENGAGED,
        awaiting_confirmation=True,
    )
    assert route_diff_room1.kind == IntentKind.NAVIGATE
    assert route_diff_room1.room is not None and route_diff_room1.room.room_code == "X03.09"

    route_diff_room2 = router.route(
        "dẫn mình đi đến phòng đo lường đi",
        nav_mode=NavMode.ENGAGED,
        awaiting_confirmation=True,
    )
    assert route_diff_room2.kind == IntentKind.NAVIGATE
    assert route_diff_room2.room is not None and route_diff_room2.room.room_code == "X03.10"

    route_home = router.route(
        "dẫn mình đi về trạm home đi",
        nav_mode=NavMode.ENGAGED,
        awaiting_confirmation=True,
    )
    assert route_home.kind == IntentKind.CONTROL_GO_HOME

    for non_target in ("dẫn em đi vệ sinh đi", "dẫn mình đi ăn trưa đi"):
        route_nt = router.route(non_target, nav_mode=NavMode.ENGAGED, awaiting_confirmation=True)
        assert route_nt.kind != IntentKind.CONTROL_CONFIRM, f"Must not confirm for {non_target!r}"

    # Negation guard when NOT awaiting confirmation
    assert router.route("không về trạm home đâu", nav_mode=NavMode.ENGAGED).kind != IntentKind.CONTROL_GO_HOME
    assert router.route("đừng dẫn mình tới phòng đo lường", nav_mode=NavMode.ENGAGED).kind == IntentKind.QA_CHAT

    route_cnc2_1 = router.route(
        "Bạn hãy dẫn mình đến phòng CNC2 đi.",
        nav_mode=NavMode.ENGAGED,
    )
    assert route_cnc2_1.kind == IntentKind.NAVIGATE
    assert route_cnc2_1.room is not None
    assert route_cnc2_1.room.key == "ptn_cnc_2"

    route_cnc2_2 = router.route(
        "Bạn hãy dẫn mình đến phòng thực hành CNC2 đi.",
        nav_mode=NavMode.ENGAGED,
    )
    assert route_cnc2_2.kind == IntentKind.NAVIGATE
    assert route_cnc2_2.room is not None
    assert route_cnc2_2.room.key == "ptn_cnc_2"

    route_where = router.route(
        "phòng thực hành CNC2 ở đâu?",
        nav_mode=NavMode.ENGAGED,
    )
    assert route_where.kind == IntentKind.AMBIGUOUS_DIRECTION
    assert route_where.room is not None
    assert route_where.room.key == "ptn_cnc_2"
    assert "X03.11" in route_where.clarification_prompt


