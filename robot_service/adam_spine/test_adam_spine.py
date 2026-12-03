#!/usr/bin/env python3
"""TDD Unit tests (S1-S13) for adam_spine daemon with C8+A1 VEL protocol."""

from __future__ import annotations

import json
import math
from pathlib import Path
import unittest

import adam_spine
from adam_spine import (
    AdamSpineDaemon,
    FinalPoseController,
    IMU_VALID_FLAG,
    LIDAR_DOWN_FLAG,
    LINK_DOWN_FLAG,
    OdomIntegrator,
    SERIAL_BAUD,
    SerialLineReader,
    TICKS_PER_REV,
    WHEEL_RADIUS_M,
    WHEEL_SEPARATION_M,
    crc16_ccitt,
    format_odom_line,
    format_scan2_line,
)


class FakeSerial:
    """Fake pyserial device recording attribute assignments before open() and TX/RX buffers."""

    def __init__(self, fail_open: bool = False) -> None:
        self.fail_open = fail_open
        self.events: list[str] = []
        self._port: str | None = None
        self._baudrate: int = 9600
        self._dtr: bool = True
        self._rts: bool = True
        self._timeout: float | None = None
        self._exclusive: bool = False
        self.is_open: bool = False
        self.tx_bytes = bytearray()
        self.rx_bytes = bytearray()

    @property
    def port(self) -> str | None:
        return self._port

    @port.setter
    def port(self, val: str) -> None:
        self._port = val
        self.events.append(f"port={val}")

    @property
    def baudrate(self) -> int:
        return self._baudrate

    @baudrate.setter
    def baudrate(self, val: int) -> None:
        self._baudrate = val
        self.events.append(f"baudrate={val}")

    @property
    def dtr(self) -> bool:
        return self._dtr

    @dtr.setter
    def dtr(self, val: bool) -> None:
        self._dtr = val
        self.events.append(f"dtr={val}")

    @property
    def rts(self) -> bool:
        return self._rts

    @rts.setter
    def rts(self, val: bool) -> None:
        self._rts = val
        self.events.append(f"rts={val}")

    @property
    def timeout(self) -> float | None:
        return self._timeout

    @timeout.setter
    def timeout(self, val: float | None) -> None:
        self._timeout = val
        self.events.append(f"timeout={val}")

    @property
    def exclusive(self) -> bool:
        return self._exclusive

    @exclusive.setter
    def exclusive(self, val: bool) -> None:
        self._exclusive = val
        self.events.append(f"exclusive={val}")

    def open(self) -> None:
        self.events.append("open")
        if self.fail_open:
            raise OSError("Simulated serial open failure")
        self.is_open = True

    def close(self) -> None:
        self.is_open = False
        self.events.append("close")

    @property
    def in_waiting(self) -> int:
        return len(self.rx_bytes)

    def read(self, size: int = 1) -> bytes:
        chunk = bytes(self.rx_bytes[:size])
        del self.rx_bytes[:size]
        return chunk

    def write(self, data: bytes) -> int:
        self.tx_bytes.extend(data)
        return len(data)


class TestAdamSpineC8Protocol(unittest.TestCase):
    def setUp(self) -> None:
        vectors_path = (
            Path(__file__).resolve().parent.parent
            / "firmware_esp32"
            / "tests"
            / "protocol_vectors.json"
        )
        with open(vectors_path, "r", encoding="utf-8") as f:
            self.vectors = json.load(f)

    # S1: Mechanical & Serial Constants
    def test_s1_constants(self) -> None:
        self.assertEqual(SERIAL_BAUD, 230400)
        self.assertAlmostEqual(WHEEL_RADIUS_M, 0.050, places=6)
        self.assertAlmostEqual(WHEEL_SEPARATION_M, 0.400, places=6)
        self.assertAlmostEqual(TICKS_PER_REV, 998.4, places=4)

    # S2: DTR and RTS set False BEFORE open()
    def test_s2_dtr_rts_disabled_before_open(self) -> None:
        fake = FakeSerial()
        daemon = AdamSpineDaemon(port="/dev/ttyUSB0", mock=False, serial_factory=lambda: fake)
        ok = daemon.connect_serial()
        self.assertTrue(ok)
        self.assertIn("open", fake.events)
        open_idx = fake.events.index("open")
        dtr_idx = fake.events.index("dtr=False")
        rts_idx = fake.events.index("rts=False")
        self.assertLess(dtr_idx, open_idx)
        self.assertLess(rts_idx, open_idx)
        self.assertEqual(fake.baudrate, 230400)
        self.assertEqual(fake.timeout, 0)

    # S3: Shared golden protocol_vectors.json check
    def test_s3_golden_protocol_vectors(self) -> None:
        std_check = self.vectors["crc_standard_check"]
        self.assertEqual(
            crc16_ccitt(std_check["ascii"].encode("ascii")),
            std_check["crc_dec"],
        )

        daemon = AdamSpineDaemon(mock=True, wheel_map="m1_left")
        for vec in self.vectors["vel_commands"]:
            pkt = daemon.build_vel_line(vec["req_id"], vec["w1"], vec["w2"])
            self.assertEqual(pkt.decode("ascii"), vec["line"])

    # S4 & S5: $T telemetry packet parsing, CRC validation, no sign inversion, RPM -> rad/s
    def test_s4_s5_parse_t_packet_and_units(self) -> None:
        daemon = AdamSpineDaemon(mock=True, wheel_map="m1_left")
        t_vec = self.vectors["t_packets"][0]
        ok = daemon.parse_telemetry_packet(t_vec["line"])
        self.assertTrue(ok)

        # c1 = 998 (~1 rev -> ~2*pi rad), c2 = -499 (~-0.5 rev -> ~-pi rad), NO sign flip
        expected_pos_l = (998 / 998.4) * 2.0 * math.pi
        expected_pos_r = (-499 / 998.4) * 2.0 * math.pi
        self.assertAlmostEqual(daemon.pos_l_rad, expected_pos_l, places=4)
        self.assertAlmostEqual(daemon.pos_r_rad, expected_pos_r, places=4)
        self.assertLess(daemon.pos_r_rad, 0.0)

        # S5: 60 RPM -> 2*pi rad/s, -30 RPM -> -pi rad/s
        self.assertAlmostEqual(daemon.vel_l_rad_s, 2.0 * math.pi, places=4)
        self.assertAlmostEqual(daemon.vel_r_rad_s, -math.pi, places=4)
        self.assertAlmostEqual(daemon.gyro_z, 0.125, places=5)

        # Invalid CRC rejected
        bad_crc = t_vec["payload"] + ",FFFF\n"
        self.assertFalse(daemon.parse_telemetry_packet(bad_crc))

        # Missing fields rejected
        short_pkt = "$T,1,2,3,4\n"
        self.assertFalse(daemon.parse_telemetry_packet(short_pkt))

    # S6: JSON status parsing (legacy mode / 1Hz status)
    def test_s6_parse_status_json(self) -> None:
        daemon = AdamSpineDaemon(mock=True, wheel_map="m1_left")
        status_msg = {
            "type": "status",
            "boot": "A1B2C3D4",
            "state": "VEL",
            "fault": 0,
            "counts": [998, -998],
            "rpm": [60.0, -60.0],
            "imu": {"valid": True, "gyro": [0.0, 0.0, 0.25]},
        }
        ok = daemon.dispatch_line(json.dumps(status_msg))
        self.assertTrue(ok)
        self.assertEqual(daemon.boot_id, "A1B2C3D4")
        self.assertAlmostEqual(daemon.pos_l_rad, (998 / 998.4) * 2.0 * math.pi, places=4)
        self.assertAlmostEqual(daemon.pos_r_rad, (-998 / 998.4) * 2.0 * math.pi, places=4)
        self.assertAlmostEqual(daemon.vel_l_rad_s, 2.0 * math.pi, places=4)
        self.assertAlmostEqual(daemon.vel_r_rad_s, -2.0 * math.pi, places=4)
        self.assertAlmostEqual(daemon.gyro_z, 0.25, places=4)

    # S7: Boot ID change preserves continuous odometry and re-sends TELEM 1
    def test_s7_boot_change_preserves_odometry(self) -> None:
        fake = FakeSerial()
        daemon = AdamSpineDaemon(port="/dev/ttyUSB0", mock=False, serial_factory=lambda: fake)
        daemon.connect_serial()

        msg1 = {
            "type": "status",
            "boot": "BOOT0001",
            "state": "IDLE",
            "fault": 0,
            "counts": [1000, 2000],
            "rpm": [0.0, 0.0],
        }
        daemon.dispatch_line(json.dumps(msg1))
        pos_l_before = daemon.pos_l_rad
        pos_r_before = daemon.pos_r_rad

        fake.tx_bytes.clear()
        # MCU resets -> new boot ID, counts reset to 0
        msg2 = {
            "type": "status",
            "boot": "BOOT0002",
            "state": "IDLE",
            "fault": 0,
            "counts": [0, 0],
            "rpm": [0.0, 0.0],
        }
        daemon.dispatch_line(json.dumps(msg2))
        self.assertAlmostEqual(daemon.pos_l_rad, pos_l_before, places=5)
        self.assertAlmostEqual(daemon.pos_r_rad, pos_r_before, places=5)
        tx_str = fake.tx_bytes.decode("ascii")
        self.assertIn("TELEM 1\n", tx_str)

    # S8: Safety reflex rising-edge writes single b"!" and unlatches after hysteresis
    def test_s8_safety_reflex_edge_and_hysteresis(self) -> None:
        fake = FakeSerial()
        daemon = AdamSpineDaemon(port="/dev/ttyUSB0", mock=False, serial_factory=lambda: fake)
        daemon.connect_serial()
        fake.tx_bytes.clear()

        # Obstacle at 0.15m (< 0.20m): rising edge sends b"!" once
        daemon.update_reflex(0.15, now=10.00)
        self.assertTrue(daemon.emergency_stop)
        self.assertEqual(bytes(fake.tx_bytes), b"!")

        # Subsequent tick still blocked -> does NOT spam b"!"
        fake.tx_bytes.clear()
        daemon.update_reflex(0.15, now=10.02)
        self.assertTrue(daemon.emergency_stop)
        self.assertEqual(bytes(fake.tx_bytes), b"")

        # Clear at 0.30m (> 0.25m) for < 300ms -> stays latched
        daemon.update_reflex(0.30, now=10.10)
        self.assertTrue(daemon.emergency_stop)
        daemon.update_reflex(0.30, now=10.35)
        self.assertTrue(daemon.emergency_stop)

        # Clear for >= 300ms -> unlatches
        daemon.update_reflex(0.30, now=10.42)
        self.assertFalse(daemon.emergency_stop)

    # S9: Soft watchdog tapers 0.15s->0.35s then zeroes velocity past 0.35s
    def test_s9_laptop_watchdog_timeout(self) -> None:
        daemon = AdamSpineDaemon(mock=True)
        daemon.update_command(4.0, 4.0, now=100.0)
        wl, wr = daemon.resolve_command(now=100.10)
        self.assertEqual((wl, wr), (4.0, 4.0))

        # Midpoint of [0.15, 0.35] taper -> linear scale = 0.50 -> (2.0, 2.0)
        wl_taper, wr_taper = daemon.resolve_command(now=100.25)
        self.assertAlmostEqual(wl_taper, 2.0, places=5)
        self.assertAlmostEqual(wr_taper, 2.0, places=5)

        wl_zero, wr_zero = daemon.resolve_command(now=100.36)
        self.assertEqual((wl_zero, wr_zero), (0.0, 0.0))

    # S10: Real serial open failure does NOT fall back to mock, sets LINK_DOWN_FLAG
    def test_s10_no_silent_mock_fallback_on_serial_failure(self) -> None:
        fake = FakeSerial(fail_open=True)
        daemon = AdamSpineDaemon(port="/dev/ttyUSB99", mock=False, serial_factory=lambda: fake)
        ok = daemon.connect_serial()
        self.assertFalse(ok)
        self.assertFalse(daemon.mock)
        self.assertTrue(daemon.status_flags & LINK_DOWN_FLAG)

    # S11: Non-blocking SerialLineReader handles partial lines, garbage, and >4096B overflow
    def test_s11_serial_line_reader(self) -> None:
        reader = SerialLineReader(max_len=4096)
        lines = reader.feed(b'{"type":"ack",')
        self.assertEqual(lines, [])
        lines = reader.feed(b'"ok":true}\n$T,1,2\n')
        self.assertEqual(lines, ['{"type":"ack","ok":true}', "$T,1,2"])

        # Oversized line (>4096B) is discarded without corrupting subsequent line
        huge = b"A" * 5000 + b"\nGOOD_LINE\n"
        lines = reader.feed(huge)
        self.assertEqual(lines, ["GOOD_LINE"])

    # S12: WHEEL_MAP m1_left vs m1_right mapping
    def test_s12_wheel_map(self) -> None:
        d_left = AdamSpineDaemon(mock=True, wheel_map="m1_left")
        pkt_left = d_left.build_vel_line(1, 2.5, -1.25).decode("ascii")
        self.assertTrue(pkt_left.startswith("1 VEL 2.5000 -1.2500 "))

        d_right = AdamSpineDaemon(mock=True, wheel_map="m1_right")
        pkt_right = d_right.build_vel_line(1, 2.5, -1.25).decode("ascii")
        self.assertTrue(pkt_right.startswith("1 VEL -1.2500 2.5000 "))

    # S13: Mock mode kinematic integration preserved
    def test_s13_mock_mode_integration(self) -> None:
        daemon = AdamSpineDaemon(mock=True)
        daemon.update_command(2.0, -2.0, now=10.0)
        daemon.step_once(now=10.02, dt=0.02)
        self.assertAlmostEqual(daemon.pos_l_rad, 0.04, places=5)
        self.assertAlmostEqual(daemon.pos_r_rad, -0.04, places=5)
        self.assertAlmostEqual(daemon.vel_l_rad_s, 2.0, places=5)
        self.assertAlmostEqual(daemon.vel_r_rad_s, -2.0, places=5)

    # S14: Fail-closed when no LiDAR scan has ever been received
    def test_s14_lidar_missing_fail_safe(self) -> None:
        fake = FakeSerial()
        daemon = AdamSpineDaemon(
            port="/dev/ttyUSB0",
            mock=False,
            serial_factory=lambda: fake,
            require_lidar=True,
        )
        daemon.connect_serial(now=1.0)
        fake.tx_bytes.clear()

        daemon.update_command(4.0, 4.0, now=1.02)
        wl, wr = daemon.resolve_command(now=1.04)
        self.assertEqual((wl, wr), (0.0, 0.0))
        self.assertTrue(daemon.emergency_stop)
        self.assertTrue(daemon.lidar_down)
        self.assertTrue(daemon.status_flags & LIDAR_DOWN_FLAG)
        self.assertEqual(bytes(fake.tx_bytes), b"!")

        # Subsequent ticks do not spam b"!"
        fake.tx_bytes.clear()
        daemon.resolve_command(now=1.06)
        self.assertEqual(bytes(fake.tx_bytes), b"")

    # S15: Fail-closed when LiDAR scan becomes stale (> 0.50s)
    def test_s15_lidar_stale_fail_safe(self) -> None:
        fake = FakeSerial()
        daemon = AdamSpineDaemon(
            port="/dev/ttyUSB0",
            mock=False,
            serial_factory=lambda: fake,
            require_lidar=True,
        )
        daemon.connect_serial(now=10.0)
        fake.tx_bytes.clear()

        # Fresh scan at t=10.0 (clear path 1.50m)
        daemon.update_reflex(1.50, now=10.0)
        daemon.update_command(3.5, 3.5, now=10.10)
        wl, wr = daemon.resolve_command(now=10.15)
        self.assertEqual((wl, wr), (3.5, 3.5))
        self.assertFalse(daemon.emergency_stop)
        self.assertFalse(daemon.status_flags & LIDAR_DOWN_FLAG)

        # Scan becomes stale at t=10.55 (> 0.50s since t=10.0) while commands keep arriving
        daemon.update_command(3.5, 3.5, now=10.52)
        fake.tx_bytes.clear()
        wl, wr = daemon.resolve_command(now=10.55)
        self.assertEqual((wl, wr), (0.0, 0.0))
        self.assertTrue(daemon.emergency_stop)
        self.assertTrue(daemon.lidar_down)
        self.assertTrue(daemon.status_flags & LIDAR_DOWN_FLAG)
        self.assertEqual(bytes(fake.tx_bytes), b"!")

        # Fresh scans resume at t=11.00 -> LIDAR_DOWN clears immediately, emergency_stop clears after 0.30s hold
        daemon.update_reflex(1.50, now=11.00)
        self.assertFalse(daemon.lidar_down)
        self.assertFalse(daemon.status_flags & LIDAR_DOWN_FLAG)
        self.assertTrue(daemon.emergency_stop)
        daemon.update_reflex(1.50, now=11.35)
        self.assertFalse(daemon.emergency_stop)

    # S16: TELEM 1 retry, NaN/Inf command filtering, and canonical esp_state string
    def test_s16_telem_retry_nan_filter_and_state_name(self) -> None:
        fake = FakeSerial()
        daemon = AdamSpineDaemon(
            port="/dev/ttyUSB0",
            mock=False,
            serial_factory=lambda: fake,
            require_lidar=False,
        )
        daemon.connect_serial(now=1.0)
        self.assertFalse(daemon.esp_ready)
        fake.tx_bytes.clear()

        # Before 1.0s elapsed -> no retry yet
        daemon.step_once(now=1.5, dt=0.02)
        self.assertNotIn("TELEM 1\n", fake.tx_bytes.decode("ascii"))

        # At 2.05s (>= 1.0s) and esp_ready still False -> retries TELEM 1
        fake.tx_bytes.clear()
        daemon.step_once(now=2.05, dt=0.02)
        self.assertIn("TELEM 1\n", fake.tx_bytes.decode("ascii"))

        # Receiving a valid $T packet marks esp_ready = True and normalizes esp_state to "VEL"
        t_vec = self.vectors["t_packets"][0]
        daemon.dispatch_line(t_vec["line"])
        self.assertTrue(daemon.esp_ready)
        self.assertEqual(daemon.esp_state, "VEL")

        # NaN and Inf commands are sanitized to 0.0
        daemon.update_command(float("nan"), 5.0, now=3.0)
        self.assertEqual(daemon.resolve_command(now=3.01), (0.0, 0.0))
        daemon.update_command(5.0, float("inf"), now=3.02)
        self.assertEqual(daemon.resolve_command(now=3.03), (0.0, 0.0))

    # S17: fw_bench.py strict watchdog evaluation & 2.5KB SCAN interleaved line framing
    def test_s17_fw_bench_guards_and_framer(self) -> None:
        import sys
        import socket

        scripts_dir = str(Path(__file__).resolve().parent.parent / "ROS2" / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import fw_bench  # type: ignore

        # Must NEVER false-PASS when robot did not move or cutoff was not observed
        self.assertFalse(fw_bench.evaluate_watchdog_cutoff(False, 100.0))
        self.assertFalse(fw_bench.evaluate_watchdog_cutoff(True, None))
        self.assertFalse(fw_bench.evaluate_watchdog_cutoff(True, 0.0))
        self.assertFalse(fw_bench.evaluate_watchdog_cutoff(True, 500.0, limit_ms=450.0))
        self.assertTrue(fw_bench.evaluate_watchdog_cutoff(True, 180.0, limit_ms=450.0))

        # Physical wheel map check must FAIL if operator observed 'R' or None even when telemetry says L
        self.assertFalse(fw_bench.evaluate_wheel_map_check(4.0, 0.0, 4.0, None))
        self.assertFalse(fw_bench.evaluate_wheel_map_check(4.0, 0.0, 4.0, "R"))
        self.assertTrue(fw_bench.evaluate_wheel_map_check(4.0, 0.0, 4.0, "L"))

        # Floor CCW gyro check requires left<0, right>0, gz>0.05, yaw>=15 deg
        self.assertFalse(fw_bench.evaluate_floor_ccw_gyro_check(-2.0, 2.0, 0.0, 0.0, 2.0))
        self.assertFalse(fw_bench.evaluate_floor_ccw_gyro_check(-2.0, 2.0, -0.4, -25.0, 2.0))
        self.assertTrue(fw_bench.evaluate_floor_ccw_gyro_check(-2.0, 2.0, 0.45, 28.0, 2.0))

        # Soak profile must have zero net displacement over each 400-tick cycle
        soak_cmds = [fw_bench.compute_soak_command(i, 2.5) for i in range(400)]
        self.assertAlmostEqual(sum(c[0] for c in soak_cmds), 0.0, places=6)
        self.assertAlmostEqual(sum(c[1] for c in soak_cmds), 0.0, places=6)
        self.assertTrue(any(c[0] > 0 for c in soak_cmds))
        self.assertTrue(any(c[0] < 0 for c in soak_cmds))

        # Legacy 8-field STATE packet must default health counters to -1 (fail-closed)
        legacy_st = fw_bench.parse_state_line("STATE,0.0,0.0,0.0,0.0,0.0,12000,4\n")
        self.assertIsNotNone(legacy_st)
        assert legacy_st is not None
        self.assertEqual(legacy_st["tx_dropped"], -1)
        self.assertEqual(legacy_st["t_seq_drops"], -1)
        self.assertEqual(legacy_st["esp_fault"], -1)

        # Test SpineTcpClient with 2.5KB SCAN packet interleaved between STATE packets
        s_server, s_client = socket.socketpair()
        try:
            client = fw_bench.SpineTcpClient(s_client)
            old_state = "STATE,1.0000,1.0000,2.0000,2.0000,0.0000,12000,4,0,0,VEL,0\n"
            big_scan = "SCAN," + ",".join(["2.500"] * 360) + "\n"
            new_state = "STATE,1.5000,1.5000,4.0000,4.0000,0.1200,12000,4,0,0,VEL,0\n"
            s_server.sendall((old_state + big_scan + new_state).encode("utf-8"))

            latest = client.read_latest_state(timeout=0.05)
            self.assertIsNotNone(latest)
            assert latest is not None
            self.assertAlmostEqual(latest["vel_l"], 4.0, places=3)
            self.assertEqual(latest["tx_dropped"], 0)
            self.assertEqual(latest["esp_state"], "VEL")
        finally:
            s_server.close()
            s_client.close()

    # S18: Manual ESTOP latches across clear LiDAR scans until RESET_ESTOP; MCU reset blocks auto-restart
    def test_s18_manual_estop_latch_and_boot_reset_interlock(self) -> None:
        fake = FakeSerial()
        daemon = AdamSpineDaemon(
            port="/dev/ttyUSB0",
            mock=False,
            serial_factory=lambda: fake,
            require_lidar=True,
        )
        daemon.connect_serial(now=1.0)
        daemon.update_reflex(1.50, now=1.0)

        # Trigger manual ESTOP via TCP
        fake.tx_bytes.clear()
        daemon.handle_tcp_line("ESTOP", now=1.1)
        self.assertTrue(daemon.emergency_stop)
        self.assertTrue(daemon.manual_estop)
        self.assertEqual(bytes(fake.tx_bytes), b"!")

        # Clear LiDAR scans for > 0.5s must NOT unlatch manual ESTOP
        daemon.update_reflex(1.50, now=1.2)
        daemon.update_reflex(1.50, now=1.8)
        self.assertTrue(daemon.emergency_stop)
        daemon.update_command(3.0, 3.0, now=1.8)
        self.assertEqual(daemon.resolve_command(now=1.82), (0.0, 0.0))

        # Explicit RESET_ESTOP clears manual ESTOP when LiDAR is clear
        daemon.handle_tcp_line("RESET_ESTOP", now=1.9)
        self.assertFalse(daemon.manual_estop)
        self.assertFalse(daemon.emergency_stop)

        # MCU boot reset interlock: BOOT0001 -> BOOT0002 while moving
        daemon.on_boot_change("BOOT0001", now=2.0)
        daemon.dispatch_line(self.vectors["t_packets"][0]["line"])
        self.assertTrue(daemon.esp_ready)
        daemon.update_command(3.0, 3.0, now=2.1)
        self.assertEqual(daemon.resolve_command(now=2.12), (3.0, 3.0))

        # MCU browns out and reboots as BOOT0002
        daemon.update_reflex(1.50, now=2.2)
        daemon.on_boot_change("BOOT0002", now=2.2)
        self.assertFalse(daemon.esp_ready)
        self.assertTrue(daemon.require_zero_cmd_after_boot)
        # Even after $T arrives (esp_ready=True), non-zero command is blocked until a zero command is sent
        daemon.dispatch_line(self.vectors["t_packets"][0]["line"])
        self.assertTrue(daemon.esp_ready)
        daemon.update_command(3.0, 3.0, now=2.3)
        self.assertEqual(daemon.resolve_command(now=2.32), (0.0, 0.0))

        # Sending a zero command unlocks the post-boot interlock
        daemon.update_command(0.0, 0.0, now=2.35)
        self.assertFalse(daemon.require_zero_cmd_after_boot)
        daemon.update_command(3.0, 3.0, now=2.40)
        self.assertEqual(daemon.resolve_command(now=2.42), (3.0, 3.0))

    # S19: Bench-only --no-obstacle-stop allows <0.20m wall clearance while preserving LIDAR_DOWN & ESTOP
    def test_s19_no_obstacle_stop_bench_flag(self) -> None:
        fake = FakeSerial()
        daemon = AdamSpineDaemon(
            port="/dev/ttyUSB0",
            mock=False,
            serial_factory=lambda: fake,
            require_lidar=True,
            obstacle_stop_enabled=False,
        )
        daemon.connect_serial(now=1.0)
        daemon.update_reflex(0.13, now=1.05)  # Near wall during on-blocks bench test
        self.assertFalse(daemon.emergency_stop)
        self.assertFalse(daemon.lidar_down)

        daemon.update_command(3.0, 3.0, now=1.06)
        self.assertEqual(daemon.resolve_command(now=1.08), (3.0, 3.0))

        # Manual ESTOP still latches and stops even when obstacle_stop_enabled=False
        daemon.handle_tcp_line("ESTOP", now=1.10)
        self.assertTrue(daemon.emergency_stop)
        self.assertEqual(daemon.resolve_command(now=1.11), (0.0, 0.0))

    # S20: dir_sign=-1 rotates forward frame 180 deg (inverts sign AND swaps L/R so CCW yaw sign stays positive)
    def test_s20_dir_sign_inversion(self) -> None:
        daemon = AdamSpineDaemon(mock=True, dir_sign=-1, wheel_map="m1_left")
        # Forward + CCW turn: wl=2.0, wr=4.0 -> rotated 180 deg swaps M1/M2 and negates: w1=-4.0, w2=-2.0
        pkt = daemon.build_vel_line(1, 2.0, 4.0).decode("ascii")
        self.assertTrue(pkt.startswith("1 VEL -4.0000 -2.0000 "))

        # Pure CCW turn in vehicle frame (wl=-2.0, wr=+2.0) -> M1=-2.0, M2=+2.0 (same physical CCW spin!)
        pkt_ccw = daemon.build_vel_line(2, -2.0, 2.0).decode("ascii")
        self.assertTrue(pkt_ccw.startswith("2 VEL -2.0000 2.0000 "))

        # Telemetry with M1=-499 (-30 rpm), M2=-998 (-60 rpm) maps to left=+998 (+60 rpm), right=+499 (+30 rpm)
        daemon._update_wheel_state_locked(-499, -998, -30.0, -60.0)
        self.assertGreater(daemon.pos_l_rad, 6.2)
        self.assertGreater(daemon.pos_r_rad, 3.1)
        self.assertAlmostEqual(daemon.vel_l_rad_s, 2.0 * math.pi, places=4)
        self.assertAlmostEqual(daemon.vel_r_rad_s, math.pi, places=4)

        # CCW physical spin (c1=-499, c2=+499) must yield dtheta_enc > 0 (same sign as gz > 0)
        d_ccw = AdamSpineDaemon(mock=False, require_lidar=False, dir_sign=-1, wheel_map="m1_left")
        d_ccw.parse_t_packet(self._make_t_line(1, 0, 0, 0, 0.0, 0.0, 0.0, imu_valid=0, state=5), rx_time=10.0)
        d_ccw.parse_t_packet(self._make_t_line(2, 20, -100, 100, -30.0, 30.0, 0.5, imu_valid=0, state=5), rx_time=10.02)
        self.assertGreater(d_ccw.odom.yaw, 0.0)

    # S21: Rear superstructure self-mask ignores camera/tablet rays while protecting front/sides
    def test_s21_lidar_rear_self_mask(self) -> None:
        daemon = AdamSpineDaemon(
            mock=True,
            self_mask_rear_deg=0.0,
            self_mask_half_deg=45.0,
            self_mask_dist_m=0.38,
        )
        # Rear camera/tablet hits at 0 deg and 333 deg within 0.38 m are ignored
        self.assertTrue(daemon.is_self_occluded_ray(0.0, 0.196))
        self.assertTrue(daemon.is_self_occluded_ray(359.0, 0.198))
        self.assertTrue(daemon.is_self_occluded_ray(333.0, 0.331))
        # Distant object behind rear bumper (> 0.38 m) or front/side obstacle (< 0.20 m) is NOT ignored
        self.assertFalse(daemon.is_self_occluded_ray(0.0, 0.450))
        self.assertFalse(daemon.is_self_occluded_ray(180.0, 0.180))
        self.assertFalse(daemon.is_self_occluded_ray(90.0, 0.180))

    @staticmethod
    def _make_t_line(
        seq: int,
        enc_ms: int,
        c1: int,
        c2: int,
        rpm1: float,
        rpm2: float,
        gz: float,
        imu_valid: int = 1,
        state: int = 5,
        fault: int = 0,
    ) -> str:
        body = f"$T,{seq},{enc_ms},{c1},{c2},{rpm1:.2f},{rpm2:.2f},{gz:.5f},{imu_valid},{state},{fault},0,0"
        crc = crc16_ccitt(body.encode("ascii"))
        return f"{body},{crc:04X}\n"

    # S22: Pi-side OdomIntegrator is invariant to arrival timing & integrates 360 deg within 0.2 deg
    def test_s22_odom_integrator_burst_independent_and_360_deg(self) -> None:
        # 1) 360 deg turn at constant gz over 20ms steps -> total yaw = 360 deg +- 0.2 deg
        integ = OdomIntegrator(wheel_radius_m=0.0507, track_width_m=0.399)
        omega = 0.50  # rad/s
        steps = int(round((2.0 * math.pi / omega) / 0.02))
        unwrapped = 0.0
        prev_yaw = 0.0
        for i in range(steps + 1):
            t = i * 0.02
            w_wheel = omega * (0.399 * 0.5) / 0.0507
            snap = integ.step(
                seq=i + 1,
                enc_ms=i * 20,
                pos_l_rad=-w_wheel * t,
                pos_r_rad=w_wheel * t,
                vel_l_rad_s=-w_wheel,
                vel_r_rad_s=w_wheel,
                gz_rad_s=omega,
                imu_valid=True,
                cmd_zero=False,
            )
            dy = math.atan2(math.sin(snap["yaw"] - prev_yaw), math.cos(snap["yaw"] - prev_yaw))
            unwrapped += dy
            prev_yaw = snap["yaw"]
        expected_deg = math.degrees(omega * steps * 0.02)
        self.assertAlmostEqual(math.degrees(unwrapped), expected_deg, delta=0.2)

        # 2) Same $T stream arriving steadily vs in 400ms bursts -> identical pose, <0.5% yaw loss
        d_steady = AdamSpineDaemon(mock=False, require_lidar=False, wheel_map="m1_right")
        d_burst = AdamSpineDaemon(mock=False, require_lidar=False, wheel_map="m1_right")
        omega_b = 0.48
        total_steps = 300  # 6.0s -> ~165 deg
        t_lines = []
        for i in range(total_steps + 1):
            t = i * 0.02
            w_wheel = omega_b * (0.399 * 0.5) / 0.0507
            ticks_r = int(round((w_wheel * t) / (2.0 * math.pi) * 998.4))
            rpm_r = w_wheel * 60.0 / (2.0 * math.pi)
            # m1_right: c1=right, c2=left
            t_lines.append(
                self._make_t_line(
                    seq=i + 1,
                    enc_ms=i * 20,
                    c1=ticks_r,
                    c2=-ticks_r,
                    rpm1=rpm_r,
                    rpm2=-rpm_r,
                    gz=omega_b,
                    imu_valid=1,
                    state=5,
                )
            )
        for i, ln in enumerate(t_lines):
            d_steady.parse_t_packet(ln, rx_time=1000.0 + i * 0.02)
            # Simulate 400ms bursts (20 lines sharing nearly the same arrival time)
            burst_rx = 1000.0 + (i // 20) * 0.40 + (i % 20) * 0.0001
            d_burst.parse_t_packet(ln, rx_time=burst_rx)

        self.assertAlmostEqual(d_steady.odom.x, d_burst.odom.x, places=6)
        self.assertAlmostEqual(d_steady.odom.y, d_burst.odom.y, places=6)
        self.assertAlmostEqual(d_steady.odom.yaw, d_burst.odom.yaw, places=6)
        expected_rad = math.atan2(math.sin(omega_b * 6.0), math.cos(omega_b * 6.0))
        err_rad = abs(math.atan2(math.sin(d_burst.odom.yaw - expected_rad), math.cos(d_burst.odom.yaw - expected_rad)))
        self.assertLess(err_rad / (omega_b * 6.0), 0.005)

    # S23: seq gap fallback, imu_valid=0 fallback, and ZUPT bias learning without swallowing 0.03 rad/s
    def test_s23_odom_seq_gap_imu_invalid_and_zupt(self) -> None:
        integ = OdomIntegrator(wheel_radius_m=0.0507, track_width_m=0.399)
        integ.step(1, 0, 0.0, 0.0, 0.0, 0.0, 0.01, imu_valid=True, cmd_zero=True)

        # Stationary for 1.0s with gz=0.012 (< 0.02) -> ZUPT engages at >=0.50s, learns bias & clamps dtheta=0
        yaw_at_zupt = None
        for i in range(1, 51):
            snap = integ.step(i + 1, i * 20, 0.0, 0.0, 0.0, 0.0, 0.012, imu_valid=True, cmd_zero=True)
            if snap["yaw_src"] == "zupt" and yaw_at_zupt is None:
                yaw_at_zupt = snap["yaw"]
        self.assertEqual(snap["yaw_src"], "zupt")
        self.assertIsNotNone(yaw_at_zupt)
        self.assertAlmostEqual(snap["yaw"], yaw_at_zupt, places=6)
        self.assertAlmostEqual(snap["wz"], 0.0, places=6)
        self.assertGreater(integ.gyro_bias, 0.004)

        # Slow rotation 0.03 rad/s with non-zero wheel motion must NOT be swallowed by ZUPT
        w_slow = 0.03 * (0.399 * 0.5) / 0.0507  # ~0.118 rad/s wheel velocity
        yaw_before = integ.yaw
        for k in range(1, 21):
            t = k * 0.02
            snap = integ.step(
                51 + k,
                1000 + k * 20,
                -w_slow * t,
                w_slow * t,
                -w_slow,
                w_slow,
                0.03 + integ.gyro_bias,
                imu_valid=True,
                cmd_zero=False,
            )
        self.assertEqual(snap["yaw_src"], "gyro")
        self.assertGreater(integ.yaw - yaw_before, 0.01)

        # imu_valid=0 -> falls back to encoder
        snap_enc = integ.step(72, 1420, -w_slow * 0.42, w_slow * 0.42, -w_slow, w_slow, 0.99, imu_valid=False, cmd_zero=False)
        self.assertEqual(snap_enc["yaw_src"], "enc")

        # seq gap > 5 -> falls back to encoder even if imu_valid=True
        snap_gap = integ.step(80, 1580, -w_slow * 0.58, w_slow * 0.58, -w_slow, w_slow, 0.03, imu_valid=True, cmd_zero=False)
        self.assertEqual(snap_gap["yaw_src"], "enc")

        # USB stall dt_ms > 1000 with continuous encoder (<20 rad) MUST still integrate ds & dtheta_enc
        integ2 = OdomIntegrator(wheel_radius_m=0.050, track_width_m=0.400)
        integ2.step(1, 100, 0.0, 0.0, 0.0, 0.0, 0.0, imu_valid=True, cmd_zero=False)
        snap_stall = integ2.step(60, 1600, 10.0, 10.0, 6.0, 6.0, 0.0, imu_valid=True, cmd_zero=False)
        self.assertEqual(snap_stall["yaw_src"], "enc")
        self.assertAlmostEqual(snap_stall["x"], 0.50, places=4)

        # EspClockMapper preserves exact 20ms spacing when 2 $T packets arrive in the same USB read
        d_clk = AdamSpineDaemon(mock=False, require_lidar=False, wheel_map="m1_right")
        d_clk.parse_t_packet(self._make_t_line(1, 980, 0, 0, 0.0, 0.0, 0.0, imu_valid=1, state=0), rx_time=499.980)
        d_clk.parse_t_packet(self._make_t_line(2, 1000, 0, 0, 0.0, 0.0, 0.0, imu_valid=1, state=0), rx_time=500.020)
        d_clk.parse_t_packet(self._make_t_line(3, 1020, 0, 0, 0.0, 0.0, 0.0, imu_valid=1, state=0), rx_time=500.020)
        recs = d_clk.drain_odom_records()
        self.assertEqual(len(recs), 3)
        self.assertAlmostEqual(recs[2]["t_pi"] - recs[1]["t_pi"], 0.020, places=6)

    # S24: IMU_CALIBRATE only sent when IDLE & stationary, rate-limited to 10s
    def test_s24_imu_calibrate_idle_only_and_rate_limited(self) -> None:
        fake = FakeSerial()
        daemon = AdamSpineDaemon(
            port="/dev/ttyUSB0",
            mock=False,
            serial_factory=lambda: fake,
            require_lidar=False,
        )
        daemon.connect_serial(now=1.0)
        fake.tx_bytes.clear()

        # Receive $T with imu_valid=0, state=IDLE(0), stationary
        daemon.parse_t_packet(self._make_t_line(1, 20, 0, 0, 0.0, 0.0, 0.01, imu_valid=0, state=0), rx_time=2.0)
        self.assertTrue(daemon.maybe_calibrate_imu(now=2.1))
        self.assertIn("IMU_CALIBRATE\n", fake.tx_bytes.decode("ascii"))

        # Must NOT send again within 10s cooldown
        fake.tx_bytes.clear()
        self.assertFalse(daemon.maybe_calibrate_imu(now=5.0))
        self.assertEqual(bytes(fake.tx_bytes), b"")

        # Must NOT send when moving (VEL state or non-zero rpm) even after cooldown
        daemon.parse_t_packet(self._make_t_line(2, 40, 10, 10, 20.0, 20.0, 0.0, imu_valid=0, state=5), rx_time=15.0)
        self.assertFalse(daemon.maybe_calibrate_imu(now=15.1))
        self.assertEqual(bytes(fake.tx_bytes), b"")

        # Must NOT send when imu_valid=1
        daemon.parse_t_packet(self._make_t_line(3, 60, 10, 10, 0.0, 0.0, 0.0, imu_valid=1, state=0), rx_time=16.0)
        self.assertFalse(daemon.maybe_calibrate_imu(now=16.1))

    # S25: ODOM/SCAN2 wire format and no duplicate scan resend
    def test_s25_odom_scan2_wire_format_and_no_scan_resend(self) -> None:
        odom_line = format_odom_line(
            {
                "seq": 42,
                "t_pi": 1700000000.125,
                "x": 1.25,
                "y": -0.5,
                "yaw": 0.785398,
                "vx": 0.25,
                "wz": 0.1,
                "pos_l": 10.0,
                "pos_r": 12.0,
                "vel_l": 2.0,
                "vel_r": 3.0,
                "flags": IMU_VALID_FLAG,
                "yaw_src": "gyro",
                "esp_state": "VEL",
                "esp_fault": 0,
            }
        )
        self.assertEqual(
            odom_line,
            "ODOM,42,1700000000.125000,1.250000,-0.500000,0.785398,0.2500,0.1000,10.0000,12.0000,2.0000,3.0000,4,gyro,VEL,0\n",
        )
        scan_line = format_scan2_line(7, 1700000000.5, 0.1428, [1.5, float("inf"), 2.25])
        self.assertEqual(scan_line, "SCAN2,7,1700000000.500000,0.1428,1.500,inf,2.250\n")

        daemon = AdamSpineDaemon(mock=True, require_lidar=False)
        self.assertIsNone(daemon.pop_new_scan(0))
        with daemon._lock:
            daemon.scan_seq = 1
            daemon.latest_scan_t_mid = 100.0
            daemon.latest_scan_period = 0.143
        first = daemon.pop_new_scan(0)
        self.assertIsNotNone(first)
        assert first is not None
        self.assertEqual(first[0], 1)
        # Same scan_seq must NOT be resent
        self.assertIsNone(daemon.pop_new_scan(1))

    # S26: CMD v2 seq/age filter + soft watchdog across 300-400ms gaps
    def test_s26_cmd_v2_seq_age_filter_and_400ms_gap(self) -> None:
        daemon = AdamSpineDaemon(mock=True, require_lidar=False)
        # Baseline minimal-RTT arrival: t_laptop=50.0 arrives at rx=100.10 -> offset=+50.10s
        daemon.handle_tcp_line("CMD,4.0,4.0,1,50.000000", now=100.10)
        daemon.handle_tcp_line("CMD,4.0,4.0,2,50.100000", now=100.20)
        self.assertEqual(daemon.resolve_command(now=100.25), (4.0, 4.0))

        # Out-of-order seq <= 2 must be dropped cleanly without overwriting valid target
        daemon.handle_tcp_line("CMD,0.0,0.0,2,50.150000", now=100.25)
        self.assertEqual(daemon.cmd_oob_drops, 1)
        self.assertEqual(daemon.resolve_command(now=100.25), (4.0, 4.0))

        # Queued packet aged > 0.40s above min RTT (sent t=50.15, arrived 100.80 -> age=0.55s) dropped!
        daemon.handle_tcp_line("CMD,-4.0,-4.0,3,50.150000", now=100.80)
        self.assertEqual(daemon.cmd_stale_drops, 1)

        # Fresh cmd at 101.00; across 300ms gap velocity tapers gracefully, reaches 0 at 360ms
        daemon.handle_tcp_line("CMD,6.0,6.0,4,50.900000", now=101.00)
        wl_300, wr_300 = daemon.resolve_command(now=101.30)  # dt=0.30 -> scale = 0.05/0.20 = 0.25 -> 1.5
        self.assertAlmostEqual(wl_300, 1.5, places=4)
        self.assertAlmostEqual(wr_300, 1.5, places=4)
        self.assertEqual(daemon.resolve_command(now=101.36), (0.0, 0.0))

        # Reconnect resets seq=1
        daemon.handle_tcp_line("CMD,2.0,2.0,1,52.000000", now=102.10)
        self.assertEqual(daemon.resolve_command(now=102.15), (2.0, 2.0))

    # S27: FinalPoseController closed-loop convergence (<2.5cm, <1.5deg, zero omega sign reversals + overshoot fail)
    def test_s27_final_pose_controller_converge_and_single_direction_yaw(self) -> None:
        for seq_num, target_yaw, max_ticks in [(1, 1.2, 600), (2, -0.9, 600), (3, 2.95, 950)]:
            daemon = AdamSpineDaemon(mock=True, require_lidar=False, wheel_radius_m=0.0507, track_width_m=0.399)
            daemon.status_flags |= IMU_VALID_FLAG
            daemon.odom = OdomIntegrator(wheel_radius_m=0.0507, track_width_m=0.399)
            daemon.final_ctrl = FinalPoseController(wheel_radius_m=0.0507, track_width_m=0.399)
            # Goal ~0.25m ahead and +0.04m lateral offset, with small/medium/170-deg target yaw
            daemon.handle_tcp_line(f"FINAL,{seq_num},0.25,0.04,{target_yaw}", now=10.0)
            self.assertTrue(daemon.final_ctrl.active)

            final_yaw_omegas: list[float] = []
            events: list[str] = []
            t = 10.0
            for _ in range(max_ticks):
                daemon.step_once(now=t, dt=0.02)
                # Keep OdomIntegrator synced in mock by feeding gyro_z from kinematics
                daemon.gyro_z = daemon.odom.wz = ((daemon.vel_r_rad_s - daemon.vel_l_rad_s) * 0.0507) / 0.399
                if daemon.final_ctrl.phase == "FINAL_YAW" and (abs(daemon.vel_l_rad_s) > 1e-4 or abs(daemon.vel_r_rad_s) > 1e-4):
                    final_yaw_omegas.append(daemon.vel_r_rad_s - daemon.vel_l_rad_s)
                events.extend(daemon.drain_event_lines())
                if events:
                    break
                t += 0.02

            done_lines = [e for e in events if e.startswith(f"FINAL_DONE,{seq_num},")]
            self.assertEqual(len(done_lines), 1, f"Events={events}")
            self.assertTrue(done_lines[0].strip().endswith(",gyro") or done_lines[0].strip().endswith(",enc"))
            self.assertFalse(daemon.final_ctrl.active)
            dist = math.hypot(0.25 - daemon.odom.x, 0.04 - daemon.odom.y)
            yaw_err_deg = abs(math.degrees(math.atan2(math.sin(target_yaw - daemon.odom.yaw), math.cos(target_yaw - daemon.odom.yaw))))
            self.assertLessEqual(dist, 0.025)
            self.assertLess(yaw_err_deg, 1.5)
            self.assertTrue(len(final_yaw_omegas) > 0)
            # Strict single-direction FINAL_YAW: all non-zero omega commands share exact same sign
            signs = {1 if w > 0 else -1 for w in final_yaw_omegas}
            self.assertEqual(len(signs), 1)

        # Overshoot guard: crossing target zero by >3 deg must FAIL with reason="overshoot", not DONE
        ctrl = FinalPoseController()
        ok, _ = ctrl.start(9, 0.0, 0.0, 0.20, 0.0, 0.0, 0.0, now=1.0)
        self.assertTrue(ok)
        ctrl.step(0.0, 0.0, 0.0, now=1.02)  # latches _yaw_dir = +1
        _, _, ev_over, info_over = ctrl.step(0.0, 0.0, 0.30, now=1.04)  # e_yaw = -0.10 rad (-5.73 deg)
        self.assertEqual(ev_over, "FAIL")
        self.assertEqual(info_over["reason"], "overshoot")

    # S28: FinalPoseController bounds, imu_invalid, superseded, timeout, CMD preempt, ESTOP & LiDAR interlocks
    def test_s28_final_pose_timeout_preempt_estop_and_bounds(self) -> None:
        daemon = AdamSpineDaemon(mock=False, require_lidar=False)
        # 0) IMU_VALID=0 must reject FINAL with imu_invalid
        daemon.handle_tcp_line("FINAL,10,0.20,0.0,0.0", now=5.0)
        self.assertFalse(daemon.final_ctrl.active)
        ev0 = daemon.drain_event_lines()
        self.assertTrue(any("FINAL_FAIL,10,imu_invalid," in e for e in ev0))

        daemon.status_flags |= IMU_VALID_FLAG
        # 1) Goal > 0.50m rejected
        daemon.handle_tcp_line("FINAL,1,0.80,0.0,0.0", now=10.0)
        self.assertFalse(daemon.final_ctrl.active)
        ev1 = daemon.drain_event_lines()
        self.assertEqual(len(ev1), 1)
        self.assertIn("FINAL_FAIL,1,too_far,", ev1[0])

        # 2) Trailing zero CMD,0,0 does NOT abort active FINAL; new FINAL emits superseded for old seq
        daemon.handle_tcp_line("FINAL,2,0.20,0.0,0.5", now=20.0)
        self.assertTrue(daemon.final_ctrl.active)
        daemon.handle_tcp_line("CMD,0.0,0.0,1,10.0", now=20.05)
        self.assertTrue(daemon.final_ctrl.active)
        wl, wr = daemon.resolve_command(now=20.06)
        self.assertNotEqual((wl, wr), (0.0, 0.0))

        # Sending FINAL,22 while FINAL,2 is active supersedes seq 2 cleanly
        daemon.handle_tcp_line("FINAL,22,0.20,0.0,0.5", now=21.0)
        ev_sup = daemon.drain_event_lines()
        self.assertTrue(any("FINAL_FAIL,2,superseded," in e for e in ev_sup))
        self.assertEqual(daemon.final_ctrl.seq, 22)

        # 3) Stuck robot past >20.0s emits FINAL_FAIL,22,timeout
        wl_to, wr_to = daemon.resolve_command(now=41.05)
        self.assertEqual((wl_to, wr_to), (0.0, 0.0))
        self.assertFalse(daemon.final_ctrl.active)
        ev2 = daemon.drain_event_lines()
        self.assertTrue(any("FINAL_FAIL,22,timeout," in e for e in ev2))

        # 4) Non-zero CMD preempts active FINAL immediately
        daemon.handle_tcp_line("FINAL,3,0.20,0.0,0.5", now=50.0)
        self.assertTrue(daemon.final_ctrl.active)
        daemon.handle_tcp_line("CMD,3.0,3.0,2,40.0", now=50.05)
        self.assertFalse(daemon.final_ctrl.active)
        ev3 = daemon.drain_event_lines()
        self.assertTrue(any("FINAL_FAIL,3,preempted_by_cmd," in e for e in ev3))
        self.assertEqual(daemon.resolve_command(now=50.06), (3.0, 3.0))

        # 5) LiDAR < 0.20m obstacle and ESTOP abort FINAL immediately
        daemon.update_reflex(1.50, now=60.0)
        daemon.handle_tcp_line("FINAL,4,0.20,0.0,0.5", now=60.0)
        self.assertTrue(daemon.final_ctrl.active)
        daemon.update_reflex(0.15, now=60.1)  # obstacle inside 0.20m
        self.assertEqual(daemon.resolve_command(now=60.12), (0.0, 0.0))
        self.assertFalse(daemon.final_ctrl.active)
        ev4 = daemon.drain_event_lines()
        self.assertTrue(any("FINAL_FAIL,4,obstacle," in e for e in ev4))

        daemon.update_reflex(1.50, now=61.0)
        daemon.update_reflex(1.50, now=61.4)  # release hysteresis
        daemon.handle_tcp_line("FINAL,5,0.20,0.0,0.5", now=62.0)
        self.assertTrue(daemon.final_ctrl.active)
        daemon.trigger_estop()
        self.assertFalse(daemon.final_ctrl.active)
        ev5 = daemon.drain_event_lines()
        self.assertTrue(any("FINAL_FAIL,5,estop," in e for e in ev5))

    # S29: Pivot Center Hold keeps (pos_l + pos_r) locked during pure in-place rotation despite motor asymmetry
    def test_s29_pivot_center_hold_eliminates_wheel_asymmetry_drift(self) -> None:
        daemon = AdamSpineDaemon(mock=False, require_lidar=False, wheel_radius_m=0.0507, track_width_m=0.399)
        daemon.pos_l_rad = 2.0
        daemon.pos_r_rad = 5.0  # initial sum = 7.0 rad
        daemon.update_command(-3.0, 3.0, now=10.0)
        # First tick anchors pivot_sum = 7.0 -> exact (-3.0, +3.0)
        self.assertEqual(daemon.resolve_command(now=10.01), (-3.0, 3.0))

        # Simulate right motor running 10% faster than left during spin over 200 ticks
        for k in range(1, 201):
            t = 10.0 + k * 0.02
            daemon.update_command(-3.0, 3.0, now=t)
            wl, wr = daemon.resolve_command(now=t)
            # Asymmetric physical response: right wheel has +10% gain bias
            daemon.pos_l_rad += wl * 0.02
            daemon.pos_r_rad += (wr * 1.10) * 0.02
            daemon.odom.step(
                seq=k,
                enc_ms=k * 20,
                pos_l_rad=daemon.pos_l_rad,
                pos_r_rad=daemon.pos_r_rad,
                vel_l_rad_s=wl,
                vel_r_rad_s=wr * 1.10,
                gz_rad_s=((wr * 1.10 - wl) * 0.0507) / 0.399,
                imu_valid=True,
                cmd_zero=False,
            )

        # Despite 10% right-motor asymmetry over 4s spin (~12 rad wheel travel), net center drift is < 5 mm!
        net_sum_err_m = 0.5 * abs((daemon.pos_l_rad + daemon.pos_r_rad) - 7.0) * 0.0507
        self.assertLess(net_sum_err_m, 0.005)
        self.assertLess(math.hypot(daemon.odom.x, daemon.odom.y), 0.005)

    # S30: FACE_TURN pure in-place rotation convergence, omega cap, clamp +-45deg, separate FACE_DONE channel
    def test_s30_face_turn_pure_in_place_convergence_and_clamp(self) -> None:
        daemon = AdamSpineDaemon(mock=False, require_lidar=False, wheel_radius_m=0.0507, track_width_m=0.399)
        daemon.status_flags = adam_spine.IMU_VALID_FLAG
        daemon.require_zero_cmd_after_boot = False
        daemon.update_reflex(1.50, now=10.0)

        # 1) Turn +0.40 rad (~+22.9 deg) strictly in-place
        daemon.handle_tcp_line("FACE_TURN,1,0.40", now=10.0)
        self.assertTrue(daemon.face_ctrl.active)
        self.assertFalse(daemon.final_ctrl.active)
        self.assertEqual(daemon.face_ctrl.phase, "FINAL_YAW")

        done_events: list[str] = []
        max_omega_seen = 0.0
        for k in range(1, 200):
            t = 10.0 + k * 0.02
            daemon.update_reflex(1.50, now=t)
            wl, wr = daemon.resolve_command(now=t)
            # Pure in-place: linear velocity v == 0
            v = 0.5 * (wl + wr) * 0.0507
            omega = (wr - wl) * 0.0507 / 0.399
            self.assertAlmostEqual(v, 0.0, places=5)
            max_omega_seen = max(max_omega_seen, abs(omega))
            daemon.pos_l_rad += wl * 0.02
            daemon.pos_r_rad += wr * 0.02
            daemon.odom.step(
                seq=k,
                enc_ms=k * 20,
                pos_l_rad=daemon.pos_l_rad,
                pos_r_rad=daemon.pos_r_rad,
                vel_l_rad_s=wl,
                vel_r_rad_s=wr,
                gz_rad_s=omega,
                imu_valid=True,
                cmd_zero=(abs(wl) < 1e-4 and abs(wr) < 1e-4),
            )
            evs = daemon.drain_event_lines()
            if evs:
                done_events.extend(evs)
                break

        self.assertFalse(daemon.face_ctrl.active)
        self.assertLessEqual(max_omega_seen, 0.381)
        self.assertTrue(any(e.startswith("FACE_DONE,1,") for e in done_events), f"events={done_events}")
        self.assertFalse(any(e.startswith("FINAL_DONE,") for e in done_events))
        self.assertAlmostEqual(daemon.odom.yaw, 0.40, delta=math.radians(4.0))
        self.assertLess(math.hypot(daemon.odom.x, daemon.odom.y), 0.002)

        # 2) Clamp large delta (-1.5 rad) to -45 deg (-0.7854 rad) & dynamic timeout ~4.0s
        start_yaw = daemon.odom.yaw
        daemon.update_reflex(1.50, now=20.0)
        daemon.handle_tcp_line("FACE_TURN,2,-1.50", now=20.0)
        self.assertTrue(daemon.face_ctrl.active)
        expected_goal = adam_spine._normalize_angle(start_yaw - math.radians(45.0))
        self.assertAlmostEqual(daemon.face_ctrl.goal_yaw, expected_goal, places=4)
        self.assertGreaterEqual(daemon.face_ctrl.timeout_s, 3.8)
        self.assertLessEqual(daemon.face_ctrl.timeout_s, 4.0)

    # S31: FACE_TURN isolation from FINAL, axle-frame LiDAR gate, Nav2/CMD preemption, cancel, timeout, ESTOP, IMU
    def test_s31_face_turn_isolation_interlocks_lidar_and_preemption(self) -> None:
        daemon = AdamSpineDaemon(
            mock=False,
            require_lidar=False,
            wheel_radius_m=0.0507,
            track_width_m=0.399,
            self_mask_rear_deg=180.0,
            self_mask_half_deg=45.0,
            self_mask_dist_m=0.45,
        )
        daemon.status_flags = adam_spine.IMU_VALID_FLAG
        daemon.require_zero_cmd_after_boot = False

        # 0) Missing/stale LiDAR scan in real mode rejects with lidar_stale even when require_lidar=False
        daemon.handle_tcp_line("FACE_TURN,9,0.35", now=10.0)
        self.assertFalse(daemon.face_ctrl.active)
        ev = daemon.drain_event_lines()
        self.assertTrue(any("FACE_FAIL,9,lidar_stale," in e for e in ev), f"ev={ev}")

        # 1) Front raw bin 180 (ros=0 deg) @ 0.18m -> x=0.165+0.18=0.345m <= 0.355m -> lidar_obstacle
        daemon.latest_scan_ranges = [float("inf")] * 360
        daemon.latest_scan_ranges[180] = 0.18
        daemon.update_reflex(1.50, now=10.1)
        self.assertFalse(daemon.emergency_stop)
        daemon.handle_tcp_line("FACE_TURN,10,0.35", now=10.2)
        self.assertFalse(daemon.face_ctrl.active)
        ev = daemon.drain_event_lines()
        self.assertTrue(any("FACE_FAIL,10,lidar_obstacle," in e for e in ev), f"ev={ev}")

        # 1b) Front raw bin 180 (ros=0 deg) @ 0.38m -> x=0.545m > 0.355m -> ALLOWED
        daemon.latest_scan_ranges = [float("inf")] * 360
        daemon.latest_scan_ranges[180] = 0.38
        daemon.update_reflex(0.38, now=10.5)
        daemon.handle_tcp_line("FACE_TURN,1001,0.20", now=10.55)
        self.assertTrue(daemon.face_ctrl.active)
        self.assertAlmostEqual(daemon.face_ctrl.timeout_s, 2.0, places=2)
        daemon.handle_tcp_line("FACE_CANCEL", now=10.6)
        daemon.drain_event_lines()

        # 2) Mid-turn side obstacle (raw bin 90 -> ros=+90 deg @ 0.28m -> r_c=0.342m <= 0.355m) aborts FACE_TURN
        daemon.latest_scan_ranges = [float("inf")] * 360
        daemon.update_reflex(1.50, now=11.0)
        daemon.handle_tcp_line("FACE_TURN,11,0.35", now=11.1)
        self.assertTrue(daemon.face_ctrl.active)
        daemon.latest_scan_ranges[90] = 0.28
        daemon.update_reflex(1.50, now=11.2)
        self.assertEqual(daemon.resolve_command(now=11.22), (0.0, 0.0))
        self.assertFalse(daemon.face_ctrl.active)
        ev = daemon.drain_event_lines()
        self.assertTrue(any("FACE_FAIL,11,lidar_obstacle," in e for e in ev), f"ev={ev}")

        # 3) Nav2 FINAL active rejects FACE_TURN without disturbing FINAL; FACE_CANCEL doesn't touch FINAL
        daemon.latest_scan_ranges = [float("inf")] * 360
        daemon.update_reflex(1.50, now=12.0)
        daemon.handle_tcp_line("FINAL,100,0.0,0.0,0.5", now=12.1)
        self.assertTrue(daemon.final_ctrl.active)
        daemon.handle_tcp_line("FACE_TURN,12,0.35", now=12.2)
        self.assertFalse(daemon.face_ctrl.active)
        self.assertTrue(daemon.final_ctrl.active)
        ev = daemon.drain_event_lines()
        self.assertTrue(any("FACE_FAIL,12,nav_active," in e for e in ev), f"ev={ev}")
        self.assertFalse(any("FINAL_FAIL" in e for e in ev))
        daemon.handle_tcp_line("FACE_CANCEL", now=12.25)
        self.assertTrue(daemon.final_ctrl.active)
        daemon.handle_tcp_line("FINAL_CANCEL", now=12.3)
        daemon.drain_event_lines()

        # 4) Active non-zero CMD rejects FACE_TURN
        daemon.update_reflex(1.50, now=13.0)
        daemon.handle_tcp_line("CMD,2.0,2.0,1,13.0", now=13.0)
        daemon.handle_tcp_line("FACE_TURN,13,0.35", now=13.05)
        self.assertFalse(daemon.face_ctrl.active)
        ev = daemon.drain_event_lines()
        self.assertTrue(any("FACE_FAIL,13,nav_active," in e for e in ev), f"ev={ev}")

        # 5) FINAL preempts active FACE_TURN; FINAL_CANCEL does not cancel FACE_TURN
        daemon.update_reflex(1.50, now=15.0)
        daemon.handle_tcp_line("FACE_TURN,14,0.40", now=15.0)
        self.assertTrue(daemon.face_ctrl.active)
        daemon.handle_tcp_line("FINAL_CANCEL", now=15.05)
        self.assertTrue(daemon.face_ctrl.active)
        daemon.handle_tcp_line("FINAL,101,0.0,0.0,0.3", now=15.1)
        self.assertFalse(daemon.face_ctrl.active)
        self.assertTrue(daemon.final_ctrl.active)
        ev = daemon.drain_event_lines()
        self.assertTrue(any("FACE_FAIL,14,preempted_by_final," in e for e in ev), f"ev={ev}")
        daemon.handle_tcp_line("FINAL_CANCEL", now=15.2)
        daemon.drain_event_lines()

        # 6) Non-zero CMD preempts active FACE_TURN; zero CMD does not preempt or overwrite target_w
        daemon.update_reflex(1.50, now=16.0)
        daemon.handle_tcp_line("FACE_TURN,15,0.40", now=16.0)
        daemon.target_w_l = 0.0
        daemon.target_w_r = 0.0
        daemon.last_cmd_time = 15.0
        daemon.handle_tcp_line("CMD,0.0,0.0,2,16.05", now=16.05)
        self.assertTrue(daemon.face_ctrl.active)
        self.assertEqual(daemon.last_cmd_time, 15.0)
        daemon.handle_tcp_line("CMD,2.0,2.0,3,16.10", now=16.10)
        self.assertFalse(daemon.face_ctrl.active)
        ev = daemon.drain_event_lines()
        self.assertTrue(any("FACE_FAIL,15,preempted_by_cmd," in e for e in ev), f"ev={ev}")

        # 7) Timeout aborts FACE_TURN
        daemon.update_reflex(1.50, now=20.0)
        daemon.handle_tcp_line("FACE_TURN,16,0.40", now=20.0)
        self.assertTrue(daemon.face_ctrl.active)
        timeout_s = daemon.face_ctrl.timeout_s
        daemon.update_reflex(1.50, now=20.0 + timeout_s + 0.05)
        self.assertEqual(daemon.resolve_command(now=20.0 + timeout_s + 0.1), (0.0, 0.0))
        self.assertFalse(daemon.face_ctrl.active)
        ev = daemon.drain_event_lines()
        self.assertTrue(any("FACE_FAIL,16,timeout," in e for e in ev), f"ev={ev}")

        # 8) FACE_CANCEL (active + idle) and trigger_estop abort FACE_TURN cleanly
        daemon.update_reflex(1.50, now=25.0)
        daemon.handle_tcp_line("FACE_CANCEL", now=25.0)
        self.assertEqual(daemon.drain_event_lines(), [])  # idle FACE_CANCEL emits nothing
        daemon.handle_tcp_line("FACE_TURN,17,0.40", now=25.05)
        daemon.handle_tcp_line("FACE_CANCEL", now=25.1)
        self.assertFalse(daemon.face_ctrl.active)
        ev = daemon.drain_event_lines()
        self.assertTrue(any("FACE_FAIL,17,canceled," in e for e in ev), f"ev={ev}")

        daemon.update_reflex(1.50, now=26.0)
        daemon.handle_tcp_line("FACE_TURN,18,0.40", now=26.0)
        daemon.trigger_estop()
        self.assertFalse(daemon.face_ctrl.active)
        ev = daemon.drain_event_lines()
        self.assertTrue(any("FACE_FAIL,18,estop," in e for e in ev), f"ev={ev}")

        # 9) IMU invalid rejects FACE_TURN
        daemon.update_reflex(1.50, now=27.0)
        daemon.reset_estop(now=27.0)
        daemon.status_flags = 0
        daemon.handle_tcp_line("FACE_TURN,19,0.40", now=27.1)
        self.assertFalse(daemon.face_ctrl.active)
        ev = daemon.drain_event_lines()
        self.assertTrue(any("FACE_FAIL,19,imu_invalid," in e for e in ev), f"ev={ev}")

    # S32: FACE_TURN edge cases: bad_arg, busy, not_stationary, lidar_down, boot_interlock, link_lost
    def test_s32_face_turn_edge_cases(self) -> None:
        daemon = AdamSpineDaemon(mock=False, require_lidar=False, wheel_radius_m=0.0507, track_width_m=0.399)
        daemon.status_flags = adam_spine.IMU_VALID_FLAG
        daemon.require_zero_cmd_after_boot = False
        daemon.latest_scan_ranges = [float("inf")] * 360
        daemon.update_reflex(1.50, now=10.0)

        # 1) NaN / inf / malformed args emit FACE_FAIL,<seq>,bad_arg
        for bad_line, expected_seq in [
            ("FACE_TURN,20,nan", 20),
            ("FACE_TURN,21,inf", 21),
            ("FACE_TURN,22,abc", 22),
            ("FACE_TURN,23", 23),
        ]:
            daemon.handle_tcp_line(bad_line, now=10.1)
            ev = daemon.drain_event_lines()
            self.assertTrue(any(f"FACE_FAIL,{expected_seq},bad_arg," in e for e in ev), f"{bad_line} -> {ev}")

        # 2) Busy rejection preserves active turn (no abrupt caster reversal)
        daemon.handle_tcp_line("FACE_TURN,24,0.40", now=10.2)
        self.assertTrue(daemon.face_ctrl.active)
        daemon.handle_tcp_line("FACE_TURN,25,-0.40", now=10.25)
        self.assertTrue(daemon.face_ctrl.active)
        self.assertEqual(daemon.face_ctrl.seq, 24)
        ev = daemon.drain_event_lines()
        self.assertTrue(any("FACE_FAIL,25,busy," in e for e in ev), f"ev={ev}")
        daemon.handle_tcp_line("FACE_CANCEL", now=10.3)
        daemon.drain_event_lines()

        # 3) Not stationary rejects FACE_TURN
        daemon.vel_l_rad_s = 0.50
        daemon.handle_tcp_line("FACE_TURN,26,0.35", now=10.35)
        self.assertFalse(daemon.face_ctrl.active)
        ev = daemon.drain_event_lines()
        self.assertTrue(any("FACE_FAIL,26,not_stationary," in e for e in ev), f"ev={ev}")
        daemon.vel_l_rad_s = 0.0

        # 4) lidar_down mid-turn aborts FACE_TURN
        daemon.handle_tcp_line("FACE_TURN,27,0.40", now=10.4)
        self.assertTrue(daemon.face_ctrl.active)
        daemon.lidar_down = True
        self.assertEqual(daemon.resolve_command(now=10.45), (0.0, 0.0))
        self.assertFalse(daemon.face_ctrl.active)
        ev = daemon.drain_event_lines()
        self.assertTrue(any("FACE_FAIL,27,lidar_down," in e for e in ev), f"ev={ev}")
        daemon.lidar_down = False

        # 5) MCU reboot (require_zero_cmd_after_boot) mid-turn aborts FACE_TURN
        daemon.update_reflex(1.50, now=11.0)
        daemon.handle_tcp_line("FACE_TURN,28,0.40", now=11.0)
        self.assertTrue(daemon.face_ctrl.active)
        daemon.require_zero_cmd_after_boot = True
        self.assertEqual(daemon.resolve_command(now=11.05), (0.0, 0.0))
        self.assertFalse(daemon.face_ctrl.active)
        ev = daemon.drain_event_lines()
        self.assertTrue(any("FACE_FAIL,28,boot_interlock," in e for e in ev), f"ev={ev}")
        daemon.require_zero_cmd_after_boot = False

        # 6) TCP client disconnect aborts FACE_TURN with link_lost
        daemon.update_reflex(1.50, now=12.0)
        daemon.handle_tcp_line("FACE_TURN,29,0.40", now=12.0)
        self.assertTrue(daemon.face_ctrl.active)
        daemon._on_tcp_client_disconnected()
        self.assertFalse(daemon.face_ctrl.active)
        ev = daemon.drain_event_lines()
        self.assertTrue(any("FACE_FAIL,29,link_lost," in e for e in ev), f"ev={ev}")

    # S33: Spine LiDAR transform matches adam_spine_bridge._shift_scan_bins & checks front/left/right/rear geometry
    def test_s33_face_turn_lidar_geometry_matches_bridge(self) -> None:
        import importlib.util
        from pathlib import Path

        bridge_path = Path(__file__).resolve().parent.parent / "ROS2" / "scripts" / "adam_spine_bridge.py"
        spec = importlib.util.spec_from_file_location("adam_spine_bridge_crosscheck", bridge_path)
        assert spec is not None and spec.loader is not None
        bridge_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bridge_mod)

        # 1) Cross-check all 360 raw bins against adam_spine_bridge._shift_scan_bins
        raw_ranges = [1.0 + 0.001 * i for i in range(360)]
        shifted = bridge_mod._shift_scan_bins(raw_ranges, yaw_offset_deg=180, invert_angles=True)
        for raw_deg in range(360):
            r = raw_ranges[raw_deg]
            ros_signed, x_b, y_b = adam_spine.raw_lidar_bin_to_base_xy(
                raw_deg, r, yaw_offset_deg=180.0, invert_angles=True, lidar_x_m=0.165, lidar_y_m=0.020
            )
            # In bridge, shifted[(ros_deg + 180) % 360] == raw_ranges[raw_deg], where ros_deg in [0, 360)
            ros_idx = int(round(ros_signed + 180.0)) % 360
            self.assertAlmostEqual(shifted[ros_idx], r, places=6)
            expected_x = 0.165 + r * math.cos(math.radians(ros_signed))
            expected_y = 0.020 + r * math.sin(math.radians(ros_signed))
            self.assertAlmostEqual(x_b, expected_x, places=6)
            self.assertAlmostEqual(y_b, expected_y, places=6)

        # 2) Left (raw 90 -> ros +90) vs Right (raw 270 -> ros -90) with lidar_y=+0.020m
        daemon = AdamSpineDaemon(mock=False, require_lidar=False)
        daemon.status_flags = adam_spine.IMU_VALID_FLAG
        daemon.require_zero_cmd_after_boot = False

        # Left raw 90 @ 0.28m -> r_c = hypot(0.165, 0.300) = 0.342m <= 0.355m -> BLOCKED
        daemon.latest_scan_ranges = [float("inf")] * 360
        daemon.latest_scan_ranges[90] = 0.28
        daemon.update_reflex(1.50, now=10.0)
        daemon.handle_tcp_line("FACE_TURN,30,0.30", now=10.0)
        self.assertFalse(daemon.face_ctrl.active)
        self.assertTrue(any("FACE_FAIL,30,lidar_obstacle," in e for e in daemon.drain_event_lines()))

        # Right raw 270 @ 0.30m -> r_c = hypot(0.165, -0.280) = 0.325m <= 0.355m -> BLOCKED
        daemon.latest_scan_ranges = [float("inf")] * 360
        daemon.latest_scan_ranges[270] = 0.30
        daemon.update_reflex(1.50, now=10.1)
        daemon.handle_tcp_line("FACE_TURN,31,0.30", now=10.1)
        self.assertFalse(daemon.face_ctrl.active)
        self.assertTrue(any("FACE_FAIL,31,lidar_obstacle," in e for e in daemon.drain_event_lines()))

        # Right raw 270 @ 0.40m -> r_c = hypot(0.165, -0.380) = 0.414m > 0.355m -> ALLOWED
        daemon.latest_scan_ranges = [float("inf")] * 360
        daemon.latest_scan_ranges[270] = 0.40
        daemon.update_reflex(1.50, now=10.2)
        daemon.handle_tcp_line("FACE_TURN,32,0.30", now=10.2)
        self.assertTrue(daemon.face_ctrl.active)
        daemon.handle_tcp_line("FACE_CANCEL", now=10.25)
        daemon.drain_event_lines()

        # 3) Rear raw bin 0 (ros=-180 deg):
        #    - Under hardware FOV +-108 deg, rear is masked out (self-occluded body sector).
        #    - Under full 360 deg FOV (fov_half_deg=180.0), raw bin 0 @ 0.48m -> x=-0.315m, r_c=0.316m -> BLOCKED!
        #      And raw bin 180 (front) @ 0.38m -> x=+0.545m, r_c=0.545m -> ALLOWED!
        daemon_360 = AdamSpineDaemon(mock=False, require_lidar=False, face_turn_fov_half_deg=180.0)
        daemon_360.status_flags = adam_spine.IMU_VALID_FLAG
        daemon_360.require_zero_cmd_after_boot = False
        daemon_360.latest_scan_ranges = [float("inf")] * 360
        daemon_360.latest_scan_ranges[0] = 0.48  # rear
        daemon_360.update_reflex(1.50, now=10.0)
        daemon_360.handle_tcp_line("FACE_TURN,33,0.30", now=10.0)
        self.assertFalse(daemon_360.face_ctrl.active)
        self.assertTrue(any("FACE_FAIL,33,lidar_obstacle," in e for e in daemon_360.drain_event_lines()))

        daemon_360.latest_scan_ranges = [float("inf")] * 360
        daemon_360.latest_scan_ranges[180] = 0.38  # front
        daemon_360.update_reflex(1.50, now=10.1)
        daemon_360.handle_tcp_line("FACE_TURN,34,0.30", now=10.1)
        self.assertTrue(daemon_360.face_ctrl.active)


if __name__ == "__main__":
    unittest.main()


# --- Battery $B packet & non-blocking MQTT tests (P2) ---

def _make_b_line(
    seq: int = 1,
    boot: str = "A1B2C3D4",
    v_mv: int = 23280,
    pct_x10: int = 720,
    target_x10: int = 725,
    warn: int = 0,
    state: int = 2,
    flags: int = 0x13,
    adc_status: int = 1,
    adc_mv: int = 2147,
    age_ms: int = 42,
) -> str:
    body = f"$B,{seq},{boot},{v_mv},{pct_x10},{target_x10},{warn},{state},{flags},{adc_status},{adc_mv},{age_ms}"
    crc = adam_spine.crc16_ccitt(body.encode("ascii"))
    return f"{body},{crc:04X}"


def test_parse_b_packet_valid_and_charging() -> None:
    published: list[dict] = []
    daemon = adam_spine.AdamSpineDaemon(
        mock=True,
        battery_publish_override=published.append,
    )
    # valid(0x01) | pct_known(0x02) | chg_charging(2<<4=0x20) | basis_step(1<<6=0x40) = 0x63
    line = _make_b_line(seq=5, v_mv=23820, pct_x10=840, warn=0, state=4, flags=0x63)
    assert daemon.dispatch_line(line) is True
    assert daemon.v_bat_mv == 23820
    assert len(published) == 1
    msg = published[0]
    assert msg["type"] == "battery"
    assert msg["v"] == 1
    assert msg["status"] == "ok"
    assert msg["percent"] == 84
    assert msg["percent_state"] == "charging"
    assert msg["voltage_v"] == 23.82
    assert msg["charging"] is True
    assert msg["charging_source"] == "heuristic"
    assert msg["charging_basis"] == "step"


def test_parse_b_packet_invalid_never_fakes_zero() -> None:
    published: list[dict] = []
    daemon = adam_spine.AdamSpineDaemon(
        mock=True,
        battery_publish_override=published.append,
    )
    # flags=0x00 (invalid), v_mv=-1, pct_x10=-1
    line = _make_b_line(seq=6, v_mv=-1, pct_x10=-1, warn=0, state=0, flags=0x00)
    assert daemon.dispatch_line(line) is True
    assert daemon.v_bat_mv == -1
    msg = published[0]
    assert msg["status"] == "unknown"
    assert msg["percent"] is None
    assert msg["voltage_v"] is None
    assert msg["charging"] is None


def test_parse_b_packet_bad_crc_and_malformed_rejected() -> None:
    published: list[dict] = []
    daemon = adam_spine.AdamSpineDaemon(
        mock=True,
        battery_publish_override=published.append,
    )
    good = _make_b_line(seq=7, v_mv=22500, pct_x10=441, flags=0x13)
    bad_crc = good[:-4] + "0000"
    assert daemon.dispatch_line(bad_crc) is False
    assert daemon.dispatch_line("$B,1,BOOT,22000,DEAD") is False
    assert daemon.v_bat_mv == -1
    assert published == []
    assert daemon.b_parse_errors == 2


def test_battery_mqtt_down_never_blocks_serial_loop() -> None:
    import time
    # Point to closed local port and verify dispatch_line stays sub-millisecond
    daemon = adam_spine.AdamSpineDaemon(
        mock=True,
        mqtt_host="127.0.0.1",
        mqtt_port=1,
    )
    line = _make_b_line(seq=8, v_mv=23100, pct_x10=676, flags=0x13)
    t0 = time.monotonic()
    for _ in range(50):
        assert daemon.dispatch_line(line) is True
    elapsed = time.monotonic() - t0
    assert elapsed < 0.05
    assert daemon.v_bat_mv == 23100


def test_v_bat_mv_resets_when_stale() -> None:
    import time
    daemon = adam_spine.AdamSpineDaemon(mock=True)
    line = _make_b_line(seq=9, v_mv=23400, pct_x10=764, flags=0x13)
    assert daemon.parse_b_packet(line, rx_time=time.monotonic() - 6.0) is True
    assert daemon.get_telemetry_dict()["v_bat_mv"] == -1


def test_b_packet_matches_golden_protocol_vector() -> None:
    import json
    from pathlib import Path
    vec_path = Path(__file__).resolve().parent.parent / "firmware_esp32" / "tests" / "protocol_vectors.json"
    vectors = json.loads(vec_path.read_text(encoding="utf-8"))
    b_vec = vectors["b_packets"][0]
    published: list[dict] = []
    daemon = adam_spine.AdamSpineDaemon(mock=True, battery_publish_override=published.append)
    assert daemon.dispatch_line(b_vec["line"]) is True
    assert daemon.v_bat_mv == b_vec["v_mv"]
    assert published[0]["percent"] == 72
    assert published[0]["boot"] == b_vec["boot"]
