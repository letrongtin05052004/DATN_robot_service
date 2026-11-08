#!/usr/bin/env python3
"""ROBOT ADAM - TỦY SỐNG NHÚNG ADAM_SPINE (PI 5 EMBEDDED DAEMON).

Runs natively on Raspberry Pi 5 (NO ROS 2, NO Docker, <50MB RAM, <5% CPU).
Manages hardware UART2 communication with ESP32 (@460800 baud).
Performs local safety reflex (<0.20m obstacle cut), 150ms watchdog,
and network bridge to ROS 2 Laptop via lightweight TCP/UDP socket.
"""

from __future__ import annotations

import argparse
import math
import os
from pathlib import Path
import select
import socket
import sys
import threading
import time
from typing import Any

# Cơ khí tiêu chuẩn
WHEEL_RADIUS_M = 0.065       # 65 mm
WHEEL_SEPARATION_M = 0.360   # 360 mm
TICKS_PER_REV = 1320.0
SERIAL_BAUD = 460800
DEFAULT_PORT = "/dev/adam_esp32"
BRIDGE_PORT = 9090           # TCP Port bridge to Laptop


def crc16_ccitt(data: bytes) -> int:
    """CRC16-CCITT algorithm (poly 0x1021, init 0xFFFF)."""
    crc = 0xFFFF
    for b in data:
        crc ^= (b << 8) & 0xFFFF
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


class AdamSpineDaemon:
    def __init__(self, port: str = DEFAULT_PORT, mock: bool = False, host: str = "0.0.0.0", bridge_port: int = BRIDGE_PORT) -> None:
        self.port = port
        self.mock = mock
        self.host = host
        self.bridge_port = bridge_port

        self.serial_conn: Any = None
        self.running = False

        # Trạng thái bánh xe
        self.enc_l_accum: int = 0
        self.enc_r_accum: int = 0
        self.pos_l_rad: float = 0.0
        self.pos_r_rad: float = 0.0
        self.vel_l_rad_s: float = 0.0
        self.vel_r_rad_s: float = 0.0

        # Cảm biến
        self.gyro_z: float = 0.0
        self.accel_x: float = 0.0
        self.accel_y: float = 0.0
        self.v_bat_mv: int = 12600
        self.status_flags: int = 0

        # Lệnh điều khiển
        self.target_w_l: float = 0.0
        self.target_w_r: float = 0.0
        self.last_cmd_time: float = 0.0
        self.cmd_watchdog_s: float = 0.120  # 120ms heartbeat watchdog (ensures cutoff < 200ms)

        # Phản xạ an toàn tại chỗ (Local Safety Reflex)
        self.min_laser_dist_m: float = 99.0
        self.safety_reflex_limit_m: float = 0.20
        self.emergency_stop: bool = False
        self.latest_scan_ranges: list[float] = [float('inf')] * 360
        self.lidar_port = "/dev/rplidar"
        self.lidar_enabled = os.path.exists(self.lidar_port)

        self._lock = threading.Lock()

    def start_lidar_thread(self) -> None:
        """Background thread reading live RPLiDAR A1M8 scans and evaluating local reflex."""
        if not self.lidar_enabled:
            print("[adam_spine] RPLiDAR device not found, skipping lidar thread.")
            return

        def lidar_worker() -> None:
            print(f"[adam_spine] Starting RPLiDAR thread on {self.lidar_port}...")
            from rplidar import RPLidar
            while self.running:
                try:
                    lidar = RPLidar(self.lidar_port, baudrate=115200, timeout=3)
                    lidar.clean_input()
                    time.sleep(0.2)
                    print("[adam_spine] RPLiDAR initialized successfully.")

                    for scan in lidar.iter_scans(max_buf_meas=500):
                        if not self.running:
                            break
                        # Populate 360 degree bins
                        bins = [float('inf')] * 360
                        valid_dists = []
                        for _, angle, dist_mm in scan:
                            if dist_mm > 100:  # Valid reading > 10cm
                                dist_m = dist_mm / 1000.0
                                idx = int(round(angle)) % 360
                                bins[idx] = dist_m
                                valid_dists.append(dist_m)

                        with self._lock:
                            self.latest_scan_ranges = bins
                            if valid_dists:
                                self.min_laser_dist_m = min(valid_dists)
                                self.emergency_stop = (self.min_laser_dist_m < self.safety_reflex_limit_m)
                            else:
                                self.min_laser_dist_m = 99.0
                                self.emergency_stop = False

                    lidar.stop()
                    lidar.stop_motor()
                    lidar.disconnect()
                except Exception as e:
                    if self.running:
                        print(f"[adam_spine] RPLiDAR error: {e}. Retrying in 2s...")
                        time.sleep(2.0)

        t = threading.Thread(target=lidar_worker, daemon=True)
        t.start()

    def connect_serial(self) -> bool:
        if self.mock:
            print("[adam_spine] Running in MOCK mode (No serial hardware connected).")
            return True

        try:
            import serial  # type: ignore
            self.serial_conn = serial.Serial(self.port, SERIAL_BAUD, timeout=0.05)
            print(f"[adam_spine] Connected to ESP32 on {self.port} @ {SERIAL_BAUD} baud.")
            return True
        except Exception as e:
            print(f"[adam_spine] Failed to open {self.port}: {e}. Falling back to MOCK mode.")
            self.mock = True
            return True

    def build_vel_packet(self, wl: float, wr: float) -> bytes:
        payload = f"$VEL,{wl:.3f},{wr:.3f}".encode("ascii")
        crc = crc16_ccitt(payload)
        return payload + f",{crc:04X}\n".encode("ascii")

    def parse_telemetry_packet(self, line: str) -> bool:
        line = line.strip()
        if not line.startswith("$T,"):
            return False

        last_comma = line.rfind(",")
        if last_comma == -1:
            return False

        payload = line[:last_comma].encode("ascii")
        crc_str = line[last_comma + 1:]
        try:
            received_crc = int(crc_str, 16)
        except ValueError:
            return False

        if crc16_ccitt(payload) != received_crc:
            return False

        parts = line[:last_comma].split(",")
        if len(parts) != 8:
            return False

        try:
            with self._lock:
                self.enc_l_accum = int(parts[1])
                self.enc_r_accum = int(parts[2])
                self.gyro_z = float(parts[3])
                self.accel_x = float(parts[4])
                self.accel_y = float(parts[5])
                self.v_bat_mv = int(parts[6])
                self.status_flags = int(parts[7], 16)

                # Chuyển đổi sang rad
                self.pos_l_rad = (self.enc_l_accum / TICKS_PER_REV) * 2.0 * math.pi
                self.pos_r_rad = (self.enc_r_accum / TICKS_PER_REV) * 2.0 * math.pi
            return True
        except ValueError:
            return False

    def update_command(self, wl: float, wr: float) -> None:
        with self._lock:
            self.target_w_l = wl
            self.target_w_r = wr
            self.last_cmd_time = time.time()

    def get_telemetry_dict(self) -> dict[str, Any]:
        with self._lock:
            return {
                "pos_l_rad": self.pos_l_rad,
                "pos_r_rad": self.pos_r_rad,
                "vel_l_rad_s": self.vel_l_rad_s,
                "vel_r_rad_s": self.vel_r_rad_s,
                "gyro_z_rad_s": self.gyro_z,
                "v_bat_mv": self.v_bat_mv,
                "status_flags": self.status_flags,
                "safety_stop": self.emergency_stop,
            }

    def start_network_bridge(self) -> None:
        """Lightweight TCP server to interface with Laptop ros2_control hardware interface."""
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((self.host, self.bridge_port))
        server.listen(1)
        server.settimeout(0.5)
        print(f"[adam_spine] Bridge TCP server listening on {self.host}:{self.bridge_port}")

        while self.running:
            try:
                client, addr = server.accept()
                client.setblocking(False)
                print(f"[adam_spine] Laptop connected from {addr}")
                buf = ""
                last_scan_sent = 0.0
                while self.running:
                    r, _, _ = select.select([client], [], [], 0.05)
                    if r:
                        data = client.recv(1024).decode("utf-8", errors="ignore")
                        if not data:
                            break
                        buf += data
                        while "\n" in buf:
                            line, buf = buf.split("\n", 1)
                            # Parse command: CMD,<wl>,<wr>
                            if line.startswith("CMD,"):
                                parts = line.split(",")
                                if len(parts) >= 3:
                                    try:
                                        self.update_command(float(parts[1]), float(parts[2]))
                                    except ValueError:
                                        pass
                    # Send periodic feedback
                    telem = self.get_telemetry_dict()
                    resp = (
                        f"STATE,{telem['pos_l_rad']:.4f},{telem['pos_r_rad']:.4f},"
                        f"{telem['vel_l_rad_s']:.4f},{telem['vel_r_rad_s']:.4f},"
                        f"{telem['gyro_z_rad_s']:.4f},{telem['v_bat_mv']},{telem['status_flags']}\n"
                    )
                    try:
                        client.sendall(resp.encode("utf-8"))

                        # Stream laser scan at 10Hz
                        now_bridge = time.time()
                        if now_bridge - last_scan_sent >= 0.10:
                            last_scan_sent = now_bridge
                            with self._lock:
                                scan_copy = list(self.latest_scan_ranges)
                            scan_str = ",".join(f"{r:.3f}" if math.isfinite(r) else "inf" for r in scan_copy)
                            client.sendall(f"SCAN,{scan_str}\n".encode("utf-8"))
                    except (BrokenPipeError, ConnectionResetError):
                        break
                    time.sleep(0.02)  # 50Hz
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    print(f"[adam_spine] Bridge connection error: {e}")

    def run(self) -> None:
        self.running = True
        self.connect_serial()
        self.start_lidar_thread()

        # Start network bridge thread
        bridge_thread = threading.Thread(target=self.start_network_bridge, daemon=True)
        bridge_thread.start()

        prev_time = time.time()
        print("[adam_spine] Daemon started successfully @ 50Hz.")

        try:
            while self.running:
                now = time.time()
                dt = now - prev_time
                if dt < 0.020:
                    time.sleep(max(0.0, 0.020 - dt))
                    now = time.time()
                    dt = now - prev_time
                prev_time = now

                # 1. Kiểm tra Watchdog kết nối từ Laptop (150ms)
                with self._lock:
                    if now - self.last_cmd_time > self.cmd_watchdog_s:
                        wl, wr = 0.0, 0.0
                    else:
                        wl, wr = self.target_w_l, self.target_w_r

                    # 2. Phản xạ an toàn LiDAR cục bộ (<0.20m ngắt cứng)
                    if self.min_laser_dist_m < self.safety_reflex_limit_m:
                        wl, wr = 0.0, 0.0
                        self.emergency_stop = True
                    else:
                        self.emergency_stop = False

                # 3. Gửi lệnh xuống ESP32
                if self.mock:
                    # Mô phỏng tích hợp động học
                    with self._lock:
                        self.pos_l_rad += wl * dt
                        self.pos_r_rad += wr * dt
                        self.vel_l_rad_s = wl
                        self.vel_r_rad_s = wr
                else:
                    pkt = self.build_vel_packet(wl, wr)
                    self.serial_conn.write(pkt)

                    # 4. Đọc Telemetry từ ESP32
                    while self.serial_conn.in_waiting > 0:
                        raw_line = self.serial_conn.readline().decode("ascii", errors="ignore")
                        self.parse_telemetry_packet(raw_line)

        except KeyboardInterrupt:
            print("\n[adam_spine] Shutting down...")
        finally:
            self.running = False
            if self.serial_conn and not self.mock:
                # Gửi lệnh ngắt vận tốc trước khi thoát
                self.serial_conn.write(self.build_vel_packet(0.0, 0.0))
                self.serial_conn.close()
            print("[adam_spine] Stopped.")


def main() -> None:
    parser = argparse.ArgumentParser(description="ROBOT ADAM Spine Daemon for Raspberry Pi 5.")
    parser.add_argument("--port", type=str, default=DEFAULT_PORT, help="Serial port for ESP32.")
    parser.add_argument("--mock", action="store_true", help="Run in mock mode without physical hardware.")
    parser.add_argument("--bridge-port", type=int, default=BRIDGE_PORT, help="TCP port for Laptop bridge.")
    args = parser.parse_args()

    daemon = AdamSpineDaemon(port=args.port, mock=args.mock, bridge_port=args.bridge_port)
    daemon.run()


if __name__ == "__main__":
    main()
