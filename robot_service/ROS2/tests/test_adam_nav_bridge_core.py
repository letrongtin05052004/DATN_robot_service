#!/usr/bin/env python3
from __future__ import annotations

import json
import math
from pathlib import Path
import sys

ROS2_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROS2_ROOT / "scripts"))

from adam_nav_bridge_core import (  # noqa: E402
    NavBridgeCore,
    classify_terminal_result,
    compute_user_facing_yaw,
)

WAYPOINTS_YAML = ROS2_ROOT / "src" / "adam_bringup" / "config" / "iuh_x03_waypoints.yaml"


def _approx(a: float, b: float, abs_tol: float = 1e-6) -> bool:
    return math.isclose(float(a), float(b), rel_tol=0.0, abs_tol=abs_tol)


def test_strict_allowlist_has_exact_14_rooms_plus_home_and_excludes_balcony():
    core = NavBridgeCore(WAYPOINTS_YAML)
    assert "home" in core.waypoints
    assert "hanh_lang_nam" not in core.waypoints
    assert len(core.waypoints) == 15  # 14 Floor-3 rooms + home


def test_corridor_quantized_180_yaw_faces_user_in_all_corridors():
    core = NavBridgeCore(WAYPOINTS_YAML)

    # 1) North corridor: walking West from Home (8.0, 10.5) to Truong Khoa (4.75, 11.025)
    # Approach is West (pi) -> snapped + pi = 0.0 (East, facing user walking behind)
    wp_tk = core.waypoints["truong_khoa"]
    yaw_west = compute_user_facing_yaw(
        wp_tk, "truong_khoa", [(8.0, 11.025), (6.0, 11.025), (4.75, 11.025)]
    )
    assert _approx(yaw_west, 0.0)

    # Walking East along North corridor from (-8.25, 11.025) to (-1.25, 11.025)
    # Approach is East (0.0) -> snapped + pi = pi (West, facing user)
    wp_pho_a = core.waypoints["pho_truong_khoa_a"]
    yaw_east = compute_user_facing_yaw(
        wp_pho_a, "pho_truong_khoa_a", [(-8.25, 11.025), (-4.0, 11.025), (-1.25, 11.025)]
    )
    assert _approx(abs(yaw_east), math.pi)

    # 2) West corridor: walking South from (-11.035, 7.25) to CAD/CAM (-11.035, -1.75)
    # Approach is South (-pi/2) -> snapped + pi = +pi/2 (North, facing user)
    wp_cad = core.waypoints["pth_cad_cam_cae"]
    yaw_south = compute_user_facing_yaw(
        wp_cad, "pth_cad_cam_cae", [(-11.035, 7.25), (-11.035, 2.0), (-11.035, -1.75)]
    )
    assert _approx(yaw_south, 0.5 * math.pi)

    # 3) East corridor: walking North from (11.035, -9.75) to CNC 2 (11.035, -1.75)
    wp_cnc2 = core.waypoints["ptn_cnc_2"]
    yaw_north = compute_user_facing_yaw(
        wp_cnc2, "ptn_cnc_2", [(11.035, -9.75), (10.90, -3.25), (11.035, -1.75)]
    )
    assert _approx(yaw_north, -0.5 * math.pi)

    # 4) Home ALWAYS keeps exact YAML yaw 3.14159 regardless of path
    wp_home = core.waypoints["home"]
    assert _approx(
        compute_user_facing_yaw(wp_home, "home", [(0.0, 10.5), (8.0, 10.5)]),
        3.14159,
    )

    # 5) Short path (< 1.0m) falls back to waypoint default yaw
    short_yaw = compute_user_facing_yaw(
        wp_tk, "truong_khoa", [(5.10, 11.025), (4.75, 11.025)]
    )
    assert _approx(short_yaw, wp_tk["pose"][2])


def test_degraded_arrival_classification():
    assert classify_terminal_result("SUCCEEDED", 0.04) == ("SUCCEEDED", "arrived", False)
    assert classify_terminal_result("ABORTED", 0.12) == (
        "SUCCEEDED",
        "arrived_degraded_turn_blocked",
        True,
    )
    assert classify_terminal_result("ABORTED", 0.45) == ("ABORTED", "nav2_aborted", False)
    assert classify_terminal_result("CANCELED", 0.05) == ("CANCELED", "goal_canceled", False)


def test_goal_validation_idempotency_busy_and_cancel():
    core = NavBridgeCore(WAYPOINTS_YAML)
    now_ms = 1_700_000_000_000

    # Retained message ignored
    ign = core.handle_goal_command(b'{"v": 1}', retain=True, now_ms=now_ms)
    assert ign.action == "IGNORE"

    # Cancel when no active goal -> REJECTED (never fabricates CANCELED)
    idle_cancel = core.handle_cancel_command(
        {"v": 1, "request_id": "c-idle", "goal_id": "g-nonexistent"},
        now_ms=now_ms,
    )
    assert idle_cancel.action == "REJECT"
    assert idle_cancel.status_payload["state"] == "REJECTED"
    assert idle_cancel.status_payload["reason"] == "no_active_goal"

    # Unknown or excluded destination (e.g. balcony) rejected
    for bad_key in ("not_a_room", "hanh_lang_nam"):
        bad_dest = core.handle_goal_command(
            {
                "v": 1,
                "request_id": f"r-{bad_key}",
                "goal_id": f"g-{bad_key}",
                "session_id": "s-1",
                "destination_id": bad_key,
                "ts_ms": now_ms,
                "ttl_ms": 5000,
            },
            now_ms=now_ms,
        )
        assert bad_dest.action == "REJECT"
        assert bad_dest.status_payload["reason"] == "unknown_destination"

    # Expired TTL rejected
    expired = core.handle_goal_command(
        {
            "v": 1,
            "request_id": "r-exp",
            "goal_id": "g-exp",
            "session_id": "s-1",
            "destination_id": "truong_khoa",
            "ts_ms": now_ms - 8000,
            "ttl_ms": 5000,
        },
        now_ms=now_ms,
    )
    assert expired.action == "REJECT"
    assert expired.status_payload["reason"] == "ttl_expired"

    # Valid goal accepted
    ok = core.handle_goal_command(
        json.dumps(
            {
                "v": 1,
                "request_id": "r-1",
                "goal_id": "g-1",
                "session_id": "s-1",
                "destination_id": "truong_khoa",
                "ts_ms": now_ms,
                "ttl_ms": 5000,
            }
        ).encode("utf-8"),
        now_ms=now_ms,
    )
    assert ok.action == "ACCEPT"
    assert ok.status_payload["state"] == "ACCEPTED"

    # Duplicate request_id replays cached status without re-accepting
    dup = core.handle_goal_command(
        {
            "v": 1,
            "request_id": "r-1",
            "goal_id": "g-1",
            "session_id": "s-1",
            "destination_id": "truong_khoa",
        },
        now_ms=now_ms + 100,
    )
    assert dup.action == "REPLAY"
    assert dup.status_payload["state"] == "ACCEPTED"

    # Concurrent second goal receives BUSY
    busy = core.handle_goal_command(
        {
            "v": 1,
            "request_id": "r-2",
            "goal_id": "g-2",
            "session_id": "s-1",
            "destination_id": "ptn_do_luong",
            "ts_ms": now_ms + 200,
        },
        now_ms=now_ms + 200,
    )
    assert busy.action == "BUSY"
    assert busy.status_payload["state"] == "BUSY"

    # Wrong goal_id cancel rejected
    bad_cancel = core.handle_cancel_command(
        {"v": 1, "request_id": "c-wrong", "goal_id": "g-999"},
        now_ms=now_ms + 300,
    )
    assert bad_cancel.action == "REJECT"
    assert bad_cancel.status_payload["reason"] == "goal_id_mismatch"

    # Valid cancel marks active goal cancel_requested and emits CANCELING ack
    ok_cancel = core.handle_cancel_command(
        {"v": 1, "request_id": "c-1", "goal_id": "g-1", "reason": "user_pause"},
        now_ms=now_ms + 350,
    )
    assert ok_cancel.action == "CANCEL_ACTIVE"
    assert ok_cancel.status_payload["state"] == "CANCELING"
    assert core.active_goal.cancel_requested is True

    term = core.complete_active_goal(
        "g-1",
        nav2_status="CANCELED",
        dist_to_goal_m=2.5,
        robot_xy=(5.25, 11.025),
    )
    assert term["state"] == "CANCELED"
    assert term["reason"] == "user_pause"
    assert term["robot_xy"] == [5.25, 11.025]
    assert core.active_goal is None


def test_face_turn_arbiter_and_final_status_seq_filter():
    from adam_nav_bridge_core import match_final_status_for_seq

    core = NavBridgeCore(WAYPOINTS_YAML)
    now_ms = 1_700_000_000_000

    # 1) Idle accepts valid face_turn with req_id and fresh ts_ms
    ok = core.handle_face_turn_command(
        {"req_id": "ft-1", "delta_yaw_rad": 0.35, "ts_ms": now_ms - 50}, now_ms=now_ms
    )
    assert ok.action == "ACCEPT"
    assert ok.req_id == "ft-1"
    assert abs(ok.delta_yaw_rad - 0.35) < 1e-6

    # 1b) Duplicate req_id (QoS1 redelivery) rejected with duplicate
    dup_ft = core.handle_face_turn_command(
        {"req_id": "ft-1", "delta_yaw_rad": 0.35, "ts_ms": now_ms}, now_ms=now_ms + 100
    )
    assert dup_ft.action == "REJECT"
    assert dup_ft.status_payload["reason"] == "duplicate"

    # 1c) Missing req_id or missing ts_ms rejected with bad_arg; stale (>1000ms) rejected with stale
    no_req = core.handle_face_turn_command({"delta_yaw_rad": 0.2, "ts_ms": now_ms}, now_ms=now_ms)
    assert no_req.action == "REJECT" and no_req.status_payload["reason"] == "bad_arg"
    no_ts = core.handle_face_turn_command({"req_id": "ft-nots", "delta_yaw_rad": 0.2}, now_ms=now_ms)
    assert no_ts.action == "REJECT" and no_ts.status_payload["reason"] == "bad_arg"
    stale_ft = core.handle_face_turn_command(
        {"req_id": "ft-stale", "delta_yaw_rad": 0.2, "ts_ms": now_ms - 1500}, now_ms=now_ms
    )
    assert stale_ft.action == "REJECT" and stale_ft.status_payload["reason"] == "stale"

    # 2) Retained message ignored; bad_arg rejected
    assert core.handle_face_turn_command(
        {"req_id": "ft-r", "delta_yaw_rad": 0.2, "ts_ms": now_ms}, retain=True
    ).action == "IGNORE"
    bad = core.handle_face_turn_command(
        {"req_id": "ft-bad", "delta_yaw_rad": float("nan"), "ts_ms": now_ms}, now_ms=now_ms
    )
    assert bad.action == "REJECT"
    assert bad.status_payload["reason"] == "bad_arg"

    # 3) Active FINAL pose rejects face_turn with nav_active
    rej_final = core.handle_face_turn_command(
        {"req_id": "ft-2", "delta_yaw_rad": 0.3, "ts_ms": now_ms}, final_pose_active=True, now_ms=now_ms
    )
    assert rej_final.action == "REJECT"
    assert rej_final.status_payload["reason"] == "nav_active"

    # 4) Active Nav2 goal rejects face_turn with nav_active
    g_dec = core.handle_goal_command(
        {
            "v": 1,
            "request_id": "r-nav",
            "goal_id": "g-nav",
            "session_id": "s-nav",
            "destination_id": "truong_khoa",
            "ts_ms": now_ms,
        },
        now_ms=now_ms,
    )
    assert g_dec.action == "ACCEPT"
    rej_nav = core.handle_face_turn_command(
        {"req_id": "ft-3", "delta_yaw_rad": 0.3, "ts_ms": now_ms}, now_ms=now_ms
    )
    assert rej_nav.action == "REJECT"
    assert rej_nav.status_payload["reason"] == "nav_active"
    assert core.handle_face_turn_cancel({}, retain=False).action == "CANCEL"
    assert core.handle_face_turn_cancel({}, retain=True).action == "IGNORE"

    # 5) _on_final_status seq filter ignores stale/wrong seq, handles tcp_disconnected after ACTIVE
    matched, exp = match_final_status_for_seq({"status": "DONE", "seq": 4}, None)
    assert matched is False and exp is None  # stale DONE before ACTIVE ignored
    matched, exp = match_final_status_for_seq({"status": "ACTIVE", "seq": 5}, None)
    assert matched is False and exp == 5
    matched, exp = match_final_status_for_seq({"status": "DONE", "seq": 4}, exp)
    assert matched is False and exp == 5  # mismatched seq ignored
    matched, exp = match_final_status_for_seq({"status": "FAIL", "seq": 5, "reason": "tcp_disconnected"}, exp)
    assert matched is True and exp == 5  # immediate tcp_disconnected after ACTIVE terminates cleanly
    matched, exp = match_final_status_for_seq({"status": "ACTIVE", "seq": 6}, None)
    assert matched is False and exp == 6
    matched, exp = match_final_status_for_seq({"status": "DONE", "seq": 6}, exp)
    assert matched is True and exp == 6
    matched, exp = match_final_status_for_seq({"status": "FAIL", "reason": "tf_unavailable"}, None)
    assert matched is True  # pre-seq FAIL still surfaces


if __name__ == "__main__":
    test_strict_allowlist_has_exact_14_rooms_plus_home_and_excludes_balcony()
    test_corridor_quantized_180_yaw_faces_user_in_all_corridors()
    test_degraded_arrival_classification()
    test_goal_validation_idempotency_busy_and_cancel()
    test_face_turn_arbiter_and_final_status_seq_filter()
    print("test_adam_nav_bridge_core: ALL PASSED")
