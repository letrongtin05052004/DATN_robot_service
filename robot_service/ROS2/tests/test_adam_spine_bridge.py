#!/usr/bin/env python3
"""Unit, regression, and ROS 2 loopback tests for adam_spine_bridge (Phase 0 + F3/F4/F6)."""

from __future__ import annotations

import math
import socket
import sys
import threading
import time
import unittest
from pathlib import Path

import pytest

ROS2_ROOT = Path(__file__).resolve().parents[1]
SPINE_DIR = ROS2_ROOT.parent / "adam_spine"
for p in (str(ROS2_ROOT / "scripts"), str(SPINE_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from adam_spine import AdamSpineDaemon, crc16_ccitt, format_odom_line, format_scan2_line  # noqa: E402
from adam_spine_bridge import (  # noqa: E402
    AdamSpineBridgeNode,
    ClockOffsetEstimator,
    FaceChannelState,
    MonotonicStampGuard,
    SpineBridgeCore,
    apply_box_filter,
    format_face_turn_cmd_line,
    format_final_cmd_line,
    parse_face_status_line,
    parse_final_status_line,
    parse_odom_line,
    parse_scan2_line,
    parse_scan_line,
    parse_state_line,
    should_suppress_cmd_during_final,
    transform_map_goal_to_odom,
)


class TestSpineBridgeCore:
    def test_cmd_vel_to_wheels_kinematics_and_safety_guards(self):
        core = SpineBridgeCore(wheel_radius_m=0.050, track_width_m=0.400, max_wheel_rad_s=12.0)

        wl, wr = core.cmd_vel_to_wheels(0.20, 0.0)
        assert wl == pytest.approx(4.0)
        assert wr == pytest.approx(4.0)

        wl, wr = core.cmd_vel_to_wheels(0.0, 1.0)
        assert wl == pytest.approx(-4.0)
        assert wr == pytest.approx(4.0)

        wl, wr = core.cmd_vel_to_wheels(0.50, 1.5)
        assert max(abs(wl), abs(wr)) == pytest.approx(12.0)
        assert wr > wl

        assert core.cmd_vel_to_wheels(float("nan"), 0.5) == (0.0, 0.0)
        assert core.cmd_vel_to_wheels(0.2, float("inf")) == (0.0, 0.0)

    def test_stale_cmd_vel_never_repeated_past_100ms(self):
        core = SpineBridgeCore(wheel_radius_m=0.050, cmd_fresh_timeout_s=0.100)
        assert core.get_fresh_cmd_line(10.000) is None

        line = core.update_cmd_vel(0.20, 0.0, now=10.000)
        assert line == "CMD,4.0000,4.0000\n"
        assert core.get_fresh_cmd_line(10.050) == "CMD,4.0000,4.0000\n"
        assert core.get_fresh_cmd_line(10.100) == "CMD,4.0000,4.0000\n"
        assert core.get_fresh_cmd_line(10.101) is None
        assert core.get_fresh_cmd_line(11.000) is None

        assert core.update_cmd_vel(0.0, 0.0, now=11.050) == "CMD,0.0000,0.0000\n"
        assert core.get_fresh_cmd_line(11.100) == "CMD,0.0000,0.0000\n"

    def test_state_odometry_integration_and_reconnect_preservation(self):
        core = SpineBridgeCore(wheel_radius_m=0.050, track_width_m=0.400)

        st0 = parse_state_line("STATE,10.0,20.0,0.0,0.0,0.0,12400,0,0,0,IDLE,0")
        assert st0 is not None
        o0 = core.step_odometry(st0)
        assert (o0["x"], o0["y"], o0["yaw"]) == pytest.approx((0.0, 0.0, 0.0))

        st1 = parse_state_line("STATE,30.0,40.0,4.0,4.0,0.0,12400,0,0,0,VEL,0")
        o1 = core.step_odometry(st1)
        assert o1["x"] == pytest.approx(1.0)
        assert o1["y"] == pytest.approx(0.0)
        assert o1["yaw"] == pytest.approx(0.0)
        assert o1["vx"] == pytest.approx(0.20)
        assert o1["wz"] == pytest.approx(0.0)

        st2 = parse_state_line(
            f"STATE,{30.0 - 2.0 * math.pi:.6f},{40.0 + 2.0 * math.pi:.6f},-4.0,4.0,1.0,12400,0,0,0,VEL,0"
        )
        o2 = core.step_odometry(st2)
        assert o2["x"] == pytest.approx(1.0, abs=1e-4)
        assert o2["yaw"] == pytest.approx(math.pi / 2.0, abs=1e-4)
        assert o2["vx"] == pytest.approx(0.0, abs=1e-4)
        assert o2["wz"] == pytest.approx(1.0, abs=1e-4)

        core.on_reconnect()
        st3 = parse_state_line("STATE,0.0,0.0,0.0,0.0,0.0,12400,0,0,0,IDLE,0")
        o3 = core.step_odometry(st3)
        assert o3["x"] == pytest.approx(1.0, abs=1e-4)
        assert o3["yaw"] == pytest.approx(math.pi / 2.0, abs=1e-4)

        assert parse_state_line("STATE,nan,0,0,0,0,0,0,0,0,IDLE,0") is None
        assert parse_state_line("STATE,1,2,3") is None

    def test_gyro_yaw_fusion_zupt_bias_and_slip_detection(self):
        core = SpineBridgeCore(wheel_radius_m=0.0507, track_width_m=0.399, use_gyro_yaw=True)
        t = 10.0
        for _ in range(30):
            st_idle = parse_state_line("STATE,0.0,0.0,0.0,0.0,-0.010,12400,0,0,0,IDLE,0")
            assert st_idle is not None
            o = core.step_odometry(st_idle, now=t)
            t += 0.02
        assert o["yaw"] == pytest.approx(0.0, abs=1e-9)
        assert core._gyro_bias == pytest.approx(-0.010, abs=1e-6)

        pos = 0.0
        for _ in range(50):
            pos += 0.12
            st_mov = parse_state_line(
                f"STATE,{pos:.4f},{pos:.4f},6.0,6.0,+0.080,12400,0,0,0,VEL,0"
            )
            assert st_mov is not None
            o = core.step_odometry(st_mov, now=t)
            t += 0.02
        assert o["yaw"] == pytest.approx(0.09, abs=1e-3)
        assert o["wz"] == pytest.approx(0.09, abs=1e-4)
        assert o["y"] > 0.0

    def test_scan_parse_and_box_filter(self):
        bins = ["inf"] * 360
        bins[0] = "0.180"
        bins[90] = "2.500"
        parsed = parse_scan_line("SCAN," + ",".join(bins), box_enabled=True)
        assert parsed is not None
        raw, filt = parsed
        assert raw[180] == pytest.approx(0.180)
        assert math.isinf(filt[180])
        assert filt[270] == pytest.approx(2.500)

        bins_flip = ["inf"] * 360
        bins_flip[180] = "0.569"
        bins_flip[333] = "0.331"
        parsed_flip = parse_scan_line(
            "SCAN," + ",".join(bins_flip),
            box_enabled=True,
            min_x=-0.38,
            max_x=0.16,
            min_y=-0.25,
            max_y=0.25,
            yaw_offset_deg=180,
            invert_angles=False,
        )
        assert parsed_flip is not None
        raw_f, filt_f = parsed_flip
        assert raw_f[180] == pytest.approx(0.569)
        assert filt_f[180] == pytest.approx(0.569)
        assert math.isinf(filt_f[(153 + 180) % 360])

        bins_cw = ["inf"] * 360
        bins_cw[180] = "1.200"
        bins_cw[90] = "2.100"
        parsed_cw = parse_scan_line(
            "SCAN," + ",".join(bins_cw),
            box_enabled=False,
            yaw_offset_deg=180,
            invert_angles=True,
        )
        assert parsed_cw is not None
        raw_cw, _ = parsed_cw
        assert raw_cw[180] == pytest.approx(1.200)
        assert raw_cw[270] == pytest.approx(2.100)


class TestAdamSpineBridgeV2(unittest.TestCase):
    def test_clock_offset_lower_envelope_ignores_network_burst_jitter(self) -> None:
        est = ClockOffsetEstimator(window_s=10.0)
        self.assertAlmostEqual(est.update(t_pi=100.0, t_recv=102.005), 2.005, places=6)
        self.assertAlmostEqual(est.update(t_pi=100.1, t_recv=102.505), 2.005, places=6)
        self.assertAlmostEqual(est.to_laptop_time(100.1), 102.105, places=6)
        self.assertAlmostEqual(est.update(t_pi=115.0, t_recv=117.010), 2.010, places=6)

    def test_monotonic_stamp_guard_rejects_backward_and_duplicate(self) -> None:
        guard = MonotonicStampGuard()
        self.assertTrue(guard.accept(100.00))
        self.assertTrue(guard.accept(100.02))
        self.assertFalse(guard.accept(100.02))
        self.assertFalse(guard.accept(100.01))
        self.assertFalse(guard.accept(float("nan")))
        self.assertEqual(guard.rejected_count, 3)
        self.assertTrue(guard.accept(100.04))

    def test_base_footprint_box_filter_home_machine_boundary(self) -> None:
        # Measured home geometry: machine front at x_base = -0.233m (r = 0.165 - (-0.233) = 0.398m behind LiDAR)
        shifted = [float("inf")] * 360
        shifted[0] = 0.398     # angle=-pi -> x_base = -0.233m (real machine front at home)
        shifted[1] = 0.265     # angle=-pi+1deg -> x_base ≈ -0.100m (inside chassis)
        shifted[180] = 0.155   # angle=0 -> x_base = +0.320m (outside front bumper)

        # With a shorter measured rear overhang (box_min_x=-0.21), -0.233m machine anchor MUST be kept
        kept_filt = apply_box_filter(
            shifted,
            min_x=-0.21,
            max_x=0.29,
            min_y=-0.29,
            max_y=0.29,
            lidar_x=0.165,
            lidar_y=0.020,
        )
        self.assertAlmostEqual(kept_filt[0], 0.398, places=3)
        self.assertTrue(math.isinf(kept_filt[1]))
        self.assertAlmostEqual(kept_filt[180], 0.155, places=3)

        # With box_min_x=-0.29, -0.233m falls inside box (proving why home must be moved if rear >= 0.26m)
        clipped_filt = apply_box_filter(
            shifted,
            min_x=-0.29,
            max_x=0.29,
            min_y=-0.29,
            max_y=0.29,
            lidar_x=0.165,
            lidar_y=0.020,
        )
        self.assertTrue(math.isinf(clipped_filt[0]))
        self.assertAlmostEqual(clipped_filt[180], 0.155, places=3)

    def test_parse_scan2_line_and_timestamp(self) -> None:
        ranges = [2.0] * 360
        line = format_scan2_line(seq=11, t_mid=1700000100.5, scan_period=0.142, ranges=ranges)
        parsed = parse_scan2_line(
            line,
            box_enabled=True,
            min_x=-0.29,
            max_x=0.29,
            min_y=-0.29,
            max_y=0.29,
            yaw_offset_deg=177,
            invert_angles=True,
            lidar_x=0.165,
            lidar_y=0.020,
        )
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed["seq"], 11)
        self.assertAlmostEqual(parsed["t_mid"], 1700000100.5, places=6)
        self.assertAlmostEqual(parsed["scan_period"], 0.142, places=4)
        self.assertEqual(len(parsed["shifted"]), 360)
        self.assertEqual(len(parsed["filtered"]), 360)

    def test_regression_400ms_burst_end_to_end_spine_to_bridge_yaw_loss_under_half_percent(self) -> None:
        daemon = AdamSpineDaemon(mock=False, require_lidar=False, wheel_map="m1_right")
        clock_est = ClockOffsetEstimator(window_s=10.0)
        guard = MonotonicStampGuard()

        omega = 0.48
        w_wheel = omega * (0.399 * 0.5) / 0.0507
        last_odom = None
        accepted = 0
        for i in range(301):
            t = i * 0.02
            ticks_r = int(round((w_wheel * t) / (2.0 * math.pi) * 998.4))
            rpm_r = w_wheel * 60.0 / (2.0 * math.pi)
            body = f"$T,{i + 1},{i * 20},{ticks_r},{-ticks_r},{rpm_r:.2f},{-rpm_r:.2f},{omega:.5f},1,5,0,0,0"
            crc = crc16_ccitt(body.encode("ascii"))
            t_pi = 5000.0 + t
            daemon.parse_t_packet(f"{body},{crc:04X}\n", rx_time=t_pi)
            if (i + 1) % 20 == 0 or i == 300:
                burst_recv = 5001.200 + t
                for rec in daemon.drain_odom_records():
                    line = format_odom_line(rec)
                    parsed = parse_odom_line(line)
                    self.assertIsNotNone(parsed)
                    assert parsed is not None
                    clock_est.update(parsed["t_pi"], burst_recv)
                    stamp_s = clock_est.to_laptop_time(parsed["t_pi"])
                    if guard.accept(stamp_s):
                        accepted += 1
                        last_odom = parsed

        self.assertGreaterEqual(accepted, 280)
        self.assertIsNotNone(last_odom)
        assert last_odom is not None
        expected_yaw = math.atan2(math.sin(omega * 6.0), math.cos(omega * 6.0))
        yaw_err = abs(math.atan2(math.sin(last_odom["yaw"] - expected_yaw), math.cos(last_odom["yaw"] - expected_yaw)))
        self.assertLess(yaw_err / (omega * 6.0), 0.005)
        self.assertEqual(last_odom["yaw_src"], "gyro")
        self.assertTrue(last_odom["imu_valid"])

    def test_cmd_v2_transform_and_final_status_helpers(self) -> None:
        core_v2 = SpineBridgeCore(
            wheel_radius_m=0.050, track_width_m=0.400, include_cmd_meta=True
        )
        w1 = core_v2.update_cmd_vel(0.20, 0.0, now=10.0, wall_time=1700000000.5)
        self.assertEqual(w1, "CMD,4.0000,4.0000,1,1700000000.500000\n")
        w2 = core_v2.get_fresh_cmd_line(now=10.05, wall_time=1700000000.55)
        self.assertEqual(w2, "CMD,4.0000,4.0000,2,1700000000.550000\n")
        core_v2.on_reconnect()
        w3 = core_v2.update_cmd_vel(0.0, 0.0, now=11.0, wall_time=1700000001.0)
        self.assertEqual(w3, "CMD,0.0000,0.0000,1,1700000001.000000\n")

        # map->odom = (1.0, 2.0, +pi/2), goal_map = (1.0, 3.0, +pi/2) -> goal_odom = (1.0, 0.0, 0.0)
        xo, yo, yawo = transform_map_goal_to_odom((1.0, 3.0, math.pi / 2.0), (1.0, 2.0, math.pi / 2.0))
        self.assertAlmostEqual(xo, 1.0, places=6)
        self.assertAlmostEqual(yo, 0.0, places=6)
        self.assertAlmostEqual(yawo, 0.0, places=6)

        self.assertEqual(
            format_final_cmd_line(7, 0.25, -0.1, 1.5),
            "FINAL,7,0.250000,-0.100000,1.500000\n",
        )
        done = parse_final_status_line("FINAL_DONE,7,0.0120,-0.0080,0.45,2.310,gyro\n")
        self.assertIsNotNone(done)
        assert done is not None
        self.assertEqual(done["status"], "DONE")
        self.assertEqual(done["seq"], 7)
        self.assertAlmostEqual(done["yaw_err_deg"], 0.45)
        self.assertEqual(done["yaw_src"], "gyro")

        fail = parse_final_status_line("FINAL_FAIL,7,timeout,0.1200,-4.50\n")
        self.assertIsNotNone(fail)
        assert fail is not None
        self.assertEqual(fail["status"], "FAIL")
        self.assertEqual(fail["reason"], "timeout")

        # Strict FACE_TURN <-> FINAL channel isolation
        self.assertEqual(format_face_turn_cmd_line(3, -0.35), "FACE_TURN,3,-0.350000\n")
        face_done = parse_face_status_line("FACE_DONE,3,-0.34800,1.25,1.420,gyro\n")
        self.assertIsNotNone(face_done)
        assert face_done is not None
        self.assertEqual(face_done["status"], "DONE")
        self.assertEqual(face_done["seq"], 3)
        self.assertAlmostEqual(face_done["actual_delta_rad"], -0.348, places=5)
        self.assertAlmostEqual(face_done["yaw_err_deg"], 1.25, places=2)
        self.assertEqual(face_done["yaw_src"], "gyro")

        face_fail = parse_face_status_line("FACE_FAIL,3,lidar_obstacle,0.00000,20.00\n")
        self.assertIsNotNone(face_fail)
        assert face_fail is not None
        self.assertEqual(face_fail["status"], "FAIL")
        self.assertEqual(face_fail["reason"], "lidar_obstacle")

        # Cross-channel isolation: FACE_* never parses as FINAL_*, FINAL_* never parses as FACE_*
        self.assertIsNone(parse_final_status_line("FACE_DONE,3,-0.34800,1.25,1.420,gyro\n"))
        self.assertIsNone(parse_final_status_line("FACE_FAIL,3,lidar_obstacle,0.00000,20.00\n"))
        self.assertIsNone(parse_face_status_line("FINAL_DONE,7,0.0120,-0.0080,0.45,2.310,gyro\n"))
        self.assertIsNone(parse_face_status_line("FINAL_FAIL,7,timeout,0.1200,-4.50\n"))

    def test_face_channel_state_runtime_isolation_expiry_and_tcp_fail(self) -> None:
        st = FaceChannelState(active_timeout_s=5.0)
        # 1) Rejected while FINAL is active
        ok, seq, wire, payload = st.prepare_turn(
            req_id="ft-1", delta_yaw_rad=0.30, final_active=True, now_mono=10.0
        )
        self.assertFalse(ok)
        self.assertIsNone(seq)
        self.assertIsNone(wire)
        self.assertEqual(payload["reason"], "nav_active")
        self.assertFalse(st.active)

        # 2) Accepted when idle -> ACTIVE payload emitted BEFORE send; tcp_disconnected clears active
        ok, seq, wire, payload = st.prepare_turn(
            req_id="ft-2", delta_yaw_rad=0.30, final_active=False, now_mono=11.0
        )
        self.assertTrue(ok)
        self.assertEqual(seq, 1)
        self.assertEqual(wire, "FACE_TURN,1,0.300000\n")
        self.assertEqual(payload["status"], "ACTIVE")
        self.assertTrue(st.active)
        fail_p = st.mark_send_failed(seq, "ft-2")
        self.assertEqual(fail_p["reason"], "tcp_disconnected")
        self.assertFalse(st.active)

        # 3) Zero CMD suppressed while active; stale FACE_DONE for old seq does NOT clear newer active turn
        ok, seq2, _, _ = st.prepare_turn(
            req_id="ft-3", delta_yaw_rad=-0.25, final_active=False, now_mono=20.0
        )
        self.assertTrue(ok and seq2 == 2)
        self.assertTrue(st.should_suppress_zero_cmd(0.0, 0.0, now_mono=21.0))
        self.assertFalse(st.should_suppress_zero_cmd(0.1, 0.0, now_mono=21.0))

        old_done = st.handle_status_line("FACE_DONE,1,0.30000,1.00,1.100,gyro\n")
        self.assertIsNotNone(old_done)
        self.assertTrue(st.active)  # seq 1 must NOT clear seq 2

        # Matching seq clears active and attaches req_id
        cur_done = st.handle_status_line("FACE_DONE,2,-0.24900,0.80,1.050,gyro\n")
        self.assertIsNotNone(cur_done)
        assert cur_done is not None
        self.assertEqual(cur_done["req_id"], "ft-3")
        self.assertFalse(st.active)

        # 4) Auto-expiry after 5.0s if FACE event lost
        st.prepare_turn(req_id="ft-4", delta_yaw_rad=0.20, final_active=False, now_mono=30.0)
        self.assertTrue(st.active)
        self.assertTrue(st.should_suppress_zero_cmd(0.0, 0.0, now_mono=34.5))
        self.assertFalse(st.should_suppress_zero_cmd(0.0, 0.0, now_mono=35.1))
        self.assertFalse(st.active)

    def test_p1a_circular_self_filter_keeps_diagonal_030m_obstacles(self) -> None:
        # P1-a: 4 diagonal obstacles at r_base=0.30m (45, 135, 225, 315 deg) MUST ALL BE KEPT with radius_m=0.27
        # while a ray inside chassis (r_base=0.25m at 45 deg) IS REMOVED
        lidar_x, lidar_y = 0.165, 0.020
        shifted = [float("inf")] * 360
        angle_min = -math.pi
        angle_inc = (2.0 * math.pi) / 360.0

        diag_indices: list[tuple[int, float]] = []
        for deg in (45, 135, 225, 315):
            th = math.radians(deg)
            dx = 0.30 * math.cos(th) - lidar_x
            dy = 0.30 * math.sin(th) - lidar_y
            r_laser = math.hypot(dx, dy)
            idx = int(round((math.atan2(dy, dx) - angle_min) / angle_inc)) % 360
            shifted[idx] = r_laser
            diag_indices.append((idx, r_laser))

        # Interior chassis point at 0.25m, 0 deg (idx 180 -> ahead of laser: x = 0.165 + 0.085 = 0.250 <= 0.27)
        shifted[180] = 0.085  # < 0.10m range_min in filter -> use angle +pi/2 (left side inside R=0.27)
        # x_base=0.165, y_base=0.200 -> hypot=0.259 <= 0.27 -> r_laser = 0.180m
        idx_in = int(round(((math.pi / 2.0) - angle_min) / angle_inc)) % 360
        shifted[idx_in] = 0.180

        filtered = apply_box_filter(
            shifted,
            lidar_x=lidar_x,
            lidar_y=lidar_y,
            radius_m=0.27,
        )
        for idx, expected_r in diag_indices:
            self.assertAlmostEqual(filtered[idx], expected_r, places=4)
        self.assertTrue(math.isinf(filtered[idx_in]))

    def test_p1b_suppress_residual_cmd_vel_during_early_final(self) -> None:
        self.assertFalse(should_suppress_cmd_during_final(False, 0.20, 0.0, 0.1))
        self.assertTrue(should_suppress_cmd_during_final(True, 0.0, 0.0, 2.0))
        self.assertTrue(should_suppress_cmd_during_final(True, 0.25, -0.30, 0.30))
        self.assertFalse(should_suppress_cmd_during_final(True, 0.40, 0.0, 0.30))
        self.assertFalse(should_suppress_cmd_during_final(True, 0.10, 0.0, 0.70))

    def test_urdf_waist_slot_fov_and_min_range_self_filter(self) -> None:
        # URDF robot_casing.stl waist slot open FOV [-108, +108] deg + R=0.27m + min_range=0.15m
        shifted = [float("inf")] * 360
        # index = angle_deg + 180
        shifted[0] = 1.80        # -180 deg (rear multipath reflection behind shell) -> MUST REMOVE
        shifted[40] = 1.50       # -140 deg (occluded by rear casing) -> MUST REMOVE
        shifted[71] = 2.00       # -109 deg (grazing waist slot lip) -> MUST REMOVE
        shifted[80] = 2.00       # -100 deg (open waist slot, far wall) -> MUST KEEP
        shifted[180] = 0.12      # 0 deg, r=0.12m (< 0.15m min_range_m lip reflection) -> MUST REMOVE
        shifted[185] = 1.25      # +5 deg, open front wall -> MUST KEEP
        shifted[280] = 2.10      # +100 deg, open left wall -> MUST KEEP
        shifted[289] = 2.10      # +109 deg (grazing waist slot lip) -> MUST REMOVE
        shifted[320] = 1.60      # +140 deg (occluded by rear casing) -> MUST REMOVE

        filtered = apply_box_filter(
            shifted,
            lidar_x=0.165,
            lidar_y=0.020,
            radius_m=0.27,
            fov_min_deg=-108.0,
            fov_max_deg=108.0,
            min_range_m=0.15,
        )
        for blocked_idx in (0, 40, 71, 180, 289, 320):
            self.assertTrue(math.isinf(filtered[blocked_idx]), f"idx {blocked_idx} should be inf")
        self.assertAlmostEqual(filtered[80], 2.00, places=4)
        self.assertAlmostEqual(filtered[185], 1.25, places=4)
        self.assertAlmostEqual(filtered[280], 2.10, places=4)


class TestRos2LoopbackBridge:
    def test_ros2_odom_tf_cmd_vel_and_estop_loopback(self):
        rclpy = pytest.importorskip("rclpy")
        from geometry_msgs.msg import PoseStamped, Twist
        from nav_msgs.msg import Odometry
        from std_msgs.msg import String
        from std_srvs.srv import Trigger
        from tf2_msgs.msg import TFMessage

        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]

        received_cmds: list[str] = []
        stop_srv = threading.Event()

        def fake_spine():
            srv.settimeout(2.0)
            conn, _ = srv.accept()
            conn.settimeout(0.05)
            pos_l = 0.0
            pos_r = 0.0
            sent_final_done = False
            try:
                while not stop_srv.is_set():
                    try:
                        data = conn.recv(4096).decode("utf-8", errors="ignore")
                        for ln in data.splitlines():
                            s = ln.strip()
                            if s:
                                received_cmds.append(s)
                                if s.startswith("FINAL,") and not sent_final_done:
                                    seq = s.split(",")[1]
                                    # Wait 0.18s so loopback exercises P1-b residual /cmd_vel suppression before DONE
                                    time.sleep(0.18)
                                    conn.sendall(f"FINAL_FAIL,999,superseded,0.0100,0.10\n".encode())
                                    conn.sendall(f"FINAL_DONE,{seq},0.0050,-0.0040,0.35,1.250,gyro\n".encode())
                                    sent_final_done = True
                    except socket.timeout:
                        pass
                    pos_l += 0.08
                    pos_r += 0.08
                    conn.sendall(
                        f"STATE,{pos_l:.4f},{pos_r:.4f},4.0000,4.0000,0.0000,12400,0,0,0,VEL,0\n".encode()
                    )
                    time.sleep(0.02)
            except OSError:
                pass
            finally:
                conn.close()

        t_srv = threading.Thread(target=fake_spine, daemon=True)
        t_srv.start()

        rclpy.init(
            args=[
                "--ros-args",
                "-p", "spine_host:=127.0.0.1",
                "-p", f"spine_port:={port}",
                "-p", "wheel_radius_m:=0.050",
                "-p", "cmd_fresh_timeout_s:=0.100",
            ]
        )
        node = AdamSpineBridgeNode()
        tester = rclpy.create_node("test_spine_bridge_client")

        odoms: list[Odometry] = []
        tfs: list[TFMessage] = []
        final_statuses: list[str] = []
        tester.create_subscription(Odometry, "/odom", odoms.append, 10)
        tester.create_subscription(TFMessage, "/tf", tfs.append, 10)
        tester.create_subscription(String, "/adam/final_status", lambda m: final_statuses.append(m.data), 10)
        cmd_pub = tester.create_publisher(Twist, "/cmd_vel", 10)
        final_pub = tester.create_publisher(PoseStamped, "/adam/final_goal", 10)
        estop_cli = tester.create_client(Trigger, "/adam/estop")
        reset_cli = tester.create_client(Trigger, "/adam/reset_estop")

        try:
            t_end = time.monotonic() + 2.5
            while time.monotonic() < t_end and (len(odoms) < 5 or len(tfs) < 5):
                rclpy.spin_once(node, timeout_sec=0.02)
                rclpy.spin_once(tester, timeout_sec=0.02)

            assert len(odoms) >= 5
            assert odoms[-1].pose.pose.position.x > 0.0
            assert odoms[-1].child_frame_id == "base_footprint"
            assert any(
                tr.header.frame_id == "odom" and tr.child_frame_id == "base_footprint"
                for msg in tfs
                for tr in msg.transforms
            )

            tw = Twist()
            tw.linear.x = 0.20
            tw.angular.z = 0.0
            cmd_pub.publish(tw)
            t_pub = time.monotonic()
            while time.monotonic() - t_pub < 0.35:
                rclpy.spin_once(node, timeout_sec=0.01)
                rclpy.spin_once(tester, timeout_sec=0.01)

            cmd_v2_matches = [c for c in received_cmds if c.startswith("CMD,4.0000,4.0000,")]
            assert 1 <= len(cmd_v2_matches) <= 7
            seqs = [int(c.split(",")[3]) for c in cmd_v2_matches]
            assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)

            t_idle = time.monotonic()
            while time.monotonic() - t_idle < 0.20:
                rclpy.spin_once(node, timeout_sec=0.01)
            assert len([c for c in received_cmds if c.startswith("CMD,4.0000,4.0000,")]) == len(cmd_v2_matches)

            # Publish /adam/final_goal in odom frame + residual /cmd_vel within 0.6s -> suppressed, FINAL finishes DONE
            fg = PoseStamped()
            fg.header.frame_id = "odom"
            fg.pose.position.x = 1.25
            fg.pose.position.y = -0.15
            fg.pose.orientation.w = 1.0
            cmds_before_final = len(received_cmds)
            final_pub.publish(fg)
            # Wait one spin so _on_final_goal executes before injecting residual decel twist
            t_spin = time.monotonic() + 0.06
            while time.monotonic() < t_spin:
                rclpy.spin_once(node, timeout_sec=0.01)
                rclpy.spin_once(tester, timeout_sec=0.01)
            tw_res = Twist()
            tw_res.linear.x = 0.20
            cmd_pub.publish(tw_res)

            t_fg = time.monotonic() + 1.5
            while time.monotonic() < t_fg and not any('"DONE"' in s for s in final_statuses):
                rclpy.spin_once(node, timeout_sec=0.01)
                rclpy.spin_once(tester, timeout_sec=0.01)
            assert any(c.startswith("FINAL,1,1.250000,-0.150000,") for c in received_cmds)
            # Residual 0.20 m/s inside 0.6s window must NOT be forwarded as CMD
            assert not any(c.startswith("CMD,") for c in received_cmds[cmds_before_final:])
            assert any('"DONE"' in s and '"yaw_err_deg": 0.35' in s and '"yaw_src": "gyro"' in s for s in final_statuses)

            assert estop_cli.wait_for_service(timeout_sec=1.0)
            fut = estop_cli.call_async(Trigger.Request())
            t_wait = time.monotonic() + 1.0
            while not fut.done() and time.monotonic() < t_wait:
                rclpy.spin_once(node, timeout_sec=0.01)
                rclpy.spin_once(tester, timeout_sec=0.01)
            assert fut.done() and fut.result().success
            deadline = time.monotonic() + 0.5
            while "ESTOP" not in received_cmds and time.monotonic() < deadline:
                time.sleep(0.01)
            assert "ESTOP" in received_cmds

            fut_rst = reset_cli.call_async(Trigger.Request())
            t_wait = time.monotonic() + 1.0
            while not fut_rst.done() and time.monotonic() < t_wait:
                rclpy.spin_once(node, timeout_sec=0.01)
                rclpy.spin_once(tester, timeout_sec=0.01)
            assert fut_rst.done() and fut_rst.result().success
            deadline = time.monotonic() + 0.5
            while "RESET_ESTOP" not in received_cmds and time.monotonic() < deadline:
                time.sleep(0.01)
            assert "RESET_ESTOP" in received_cmds
        finally:
            stop_srv.set()
            node.destroy_node()
            tester.destroy_node()
            rclpy.shutdown()
            srv.close()


if __name__ == "__main__":
    unittest.main()
