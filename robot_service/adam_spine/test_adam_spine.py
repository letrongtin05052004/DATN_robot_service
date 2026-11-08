#!/usr/bin/env python3
"""Unit tests for adam_spine daemon."""

import unittest
from adam_spine import AdamSpineDaemon, crc16_ccitt


class TestAdamSpine(unittest.TestCase):
    def test_crc16_computation(self) -> None:
        # Test known string CRC
        data = b"123456789"
        crc = crc16_ccitt(data)
        # CRC16-CCITT for "123456789" (poly 0x1021, init 0xFFFF) is 0x29B1
        self.assertEqual(crc, 0x29B1)

    def test_build_vel_packet(self) -> None:
        daemon = AdamSpineDaemon(mock=True)
        pkt = daemon.build_vel_packet(2.5, -1.25)
        self.assertTrue(pkt.startswith(b"$VEL,2.500,-1.250,"))
        self.assertTrue(pkt.endswith(b"\n"))

    def test_parse_telemetry_valid(self) -> None:
        daemon = AdamSpineDaemon(mock=True)
        # Craft valid packet
        payload = b"$T,1000,2000,0.0150,0.100,-0.050,12500,04"
        crc = crc16_ccitt(payload)
        line = f"{payload.decode('ascii')},{crc:04X}\n"

        ok = daemon.parse_telemetry_packet(line)
        self.assertTrue(ok)
        self.assertEqual(daemon.enc_l_accum, 1000)
        self.assertEqual(daemon.enc_r_accum, 2000)
        self.assertAlmostEqual(daemon.gyro_z, 0.0150, places=4)
        self.assertEqual(daemon.v_bat_mv, 12500)
        self.assertEqual(daemon.status_flags, 4)

    def test_parse_telemetry_invalid_crc(self) -> None:
        daemon = AdamSpineDaemon(mock=True)
        line = "$T,1000,2000,0.0150,0.100,-0.050,12500,04,FFFF\n"
        ok = daemon.parse_telemetry_packet(line)
        self.assertFalse(ok)

    def test_watchdog_and_safety_reflex(self) -> None:
        daemon = AdamSpineDaemon(mock=True)
        daemon.update_command(2.0, 2.0)
        self.assertEqual(daemon.target_w_l, 2.0)
        self.assertEqual(daemon.target_w_r, 2.0)

        # Trigger safety reflex
        daemon.min_laser_dist_m = 0.15  # < 0.20m
        telem = daemon.get_telemetry_dict()
        self.assertIn("safety_stop", telem)


if __name__ == "__main__":
    unittest.main()
