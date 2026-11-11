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
    LIDAR_DOWN_FLAG,
    LINK_DOWN_FLAG,
    SERIAL_BAUD,
    SerialLineReader,
    TICKS_PER_REV,
    WHEEL_RADIUS_M,
    WHEEL_SEPARATION_M,
    crc16_ccitt,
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

    # S9: Laptop command watchdog (120ms) zeroes target velocity
    def test_s9_laptop_watchdog_timeout(self) -> None:
        daemon = AdamSpineDaemon(mock=True)
        daemon.update_command(3.0, 3.0, now=100.0)
        wl, wr = daemon.resolve_command(now=100.05)
        self.assertEqual((wl, wr), (3.0, 3.0))

        wl, wr = daemon.resolve_command(now=100.15)
        self.assertEqual((wl, wr), (0.0, 0.0))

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


if __name__ == "__main__":
    unittest.main()
