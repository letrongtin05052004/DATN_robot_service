#!/usr/bin/env python3
"""ROBOT ADAM - TỦY SỐNG NHÚNG ADAM_SPINE (PI 5 EMBEDDED DAEMON).

Runs natively on Raspberry Pi 5 (NO ROS 2, NO Docker, <50MB RAM, <5% CPU).
Manages USB-Serial communication with ESP32 C8+A1 firmware (@230400 baud).
Performs local safety reflex (<0.20m obstacle cut with hysteresis, 0.50s LiDAR
stale fail-safe), 120ms command watchdog, and network bridge to ROS 2 Laptop
via lightweight TCP socket.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import select
import socket
import threading
import time
from typing import Any, Callable

# Cơ khí tiêu chuẩn khớp với C8+A1 firmware_config.h & URDF
WHEEL_RADIUS_M = 0.050       # D = 0.100 m (R = 50 mm)
WHEEL_SEPARATION_M = 0.400   # B = 0.400 m (400 mm)
TICKS_PER_REV = 998.4        # D2_CPR = 998.4 counts/wheel rev
SERIAL_BAUD = 230400
DEFAULT_PORT = "/dev/adam_esp32"
BRIDGE_PORT = 9090           # TCP Port bridge to Laptop
DEFAULT_WHEEL_MAP = "m1_left"

# Cờ trạng thái (status_flags bitmask)
IMU_VALID_FLAG = 0x04
ESP_FAULT_FLAG = 0x08
LIDAR_DOWN_FLAG = 0x40
LINK_DOWN_FLAG = 0x80

# Ánh xạ mã trạng thái số từ gói $T sang chuỗi chuẩn đồng nhất với JSON status
ESP_STATE_NAMES: dict[int, str] = {
    0: "IDLE",
    1: "MOVE",
    2: "SPEED",
    3: "STOPPING",
    4: "FAULT",
    5: "VEL",
}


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


class SerialLineReader:
    """Non-blocking line framer with bounded buffer and overflow discard."""

    def __init__(self, max_len: int = 4096) -> None:
        self.max_len = max_len
        self._buf = bytearray()
        self._discarding = False

    def feed(self, chunk: bytes) -> list[str]:
        lines: list[str] = []
        for b in chunk:
            if b == 0x0A:  # '\n'
                if not self._discarding and self._buf:
                    lines.append(self._buf.decode("ascii", errors="ignore"))
                self._buf.clear()
                self._discarding = False
            elif b != 0x0D:  # ignore '\r'
                if not self._discarding:
                    if len(self._buf) < self.max_len:
                        self._buf.append(b)
                    else:
                        self._buf.clear()
                        self._discarding = True
        return lines


class AdamSpineDaemon:
    def __init__(
        self,
        port: str = DEFAULT_PORT,
        mock: bool = False,
        host: str = "0.0.0.0",
        bridge_port: int = BRIDGE_PORT,
        wheel_map: str = DEFAULT_WHEEL_MAP,
        serial_factory: Callable[[], Any] | None = None,
        require_lidar: bool | None = None,
    ) -> None:
        if wheel_map not in ("m1_left", "m1_right"):
            raise ValueError(f"Unsupported wheel_map: {wheel_map}")
        self.port = port
        self.mock = mock
        self.host = host
        self.bridge_port = bridge_port
        self.wheel_map = wheel_map
        self._serial_factory = serial_factory
        self.require_lidar = (not mock) if require_lidar is None else require_lidar

        self.serial_conn: Any = None
        self.line_reader = SerialLineReader(max_len=4096)
        self.running = False
        self.last_reconnect_attempt: float = 0.0
        self.last_telem_req_time: float = 0.0
        self.last_status_req_time: float = 0.0

        # Định danh phiên ESP32 & bộ đếm gói
        self.boot_id: str | None = None
        self.req_id: int = 0
        self.esp_ready: bool = False
        self.require_zero_cmd_after_boot: bool = False
        self.last_t_seq: int | None = None
        self.t_seq_drops: int = 0
        self.esp_tx_dropped: int = 0
        self.vel_nack_count: int = 0
        self.garbage_lines: int = 0

        # Trạng thái bánh xe (đã quy về frame tiến của xe + giữ liên tục qua các lần reset MCU)
        self.enc_offset_l: int = 0
        self.enc_offset_r: int = 0
        self.last_raw_c_l: int = 0
        self.last_raw_c_r: int = 0
        self.enc_l_accum: int = 0
        self.enc_r_accum: int = 0
        self.pos_l_rad: float = 0.0
        self.pos_r_rad: float = 0.0
        self.vel_l_rad_s: float = 0.0
        self.vel_r_rad_s: float = 0.0

        # Cảm biến & Trạng thái
        self.gyro_z: float = 0.0
        self.accel_x: float = 0.0
        self.accel_y: float = 0.0
        self.v_bat_mv: int = -1
        self.status_flags: int = 0
        self.esp_state: str = "IDLE"
        self.esp_fault: int = 0
        self.enc_ms: int = 0

        # Lệnh điều khiển
        self.target_w_l: float = 0.0
        self.target_w_r: float = 0.0
        self.last_cmd_time: float = 0.0
        self.cmd_watchdog_s: float = 0.120  # 120ms heartbeat watchdog

        # Phản xạ an toàn tại chỗ (Local Safety Reflex với trễ mở chốt & fail-safe LiDAR)
        self.min_laser_dist_m: float = 99.0
        self.safety_reflex_limit_m: float = 0.20
        self.safety_reflex_release_m: float = 0.25
        self.safety_reflex_release_hold_s: float = 0.30
        self.lidar_stale_timeout_s: float = 0.50
        self.last_scan_time: float | None = None
        self.lidar_down: bool = False
        self.manual_estop: bool = False
        self.emergency_stop: bool = False
        self._clear_since: float | None = None
        self.latest_scan_ranges: list[float] = [float("inf")] * 360
        self.lidar_port = "/dev/rplidar"
        self.lidar_enabled = os.path.exists(self.lidar_port)

        self._lock = threading.Lock()
        self._serial_write_lock = threading.Lock()

    def _next_req_id(self) -> int:
        self.req_id = (self.req_id % 2147483647) + 1
        return self.req_id

    def _map_lr_to_m1_m2(self, wl: float, wr: float) -> tuple[float, float]:
        if self.wheel_map == "m1_left":
            return wl, wr
        return wr, wl

    def _map_m1_m2_to_lr(self, m1: float, m2: float) -> tuple[float, float]:
        if self.wheel_map == "m1_left":
            return m1, m2
        return m2, m1

    def _map_counts_m1_m2_to_lr(self, c1: int, c2: int) -> tuple[int, int]:
        if self.wheel_map == "m1_left":
            return c1, c2
        return c2, c1

    def _write_serial(self, data: bytes) -> bool:
        """Thread-safe serial write with automatic LINK_DOWN handling on failure."""
        if self.mock:
            return False
        with self._serial_write_lock:
            conn = self.serial_conn
            if conn is None:
                return False
            try:
                conn.write(data)
                return True
            except Exception:
                try:
                    conn.close()
                except Exception:
                    pass
                self.serial_conn = None
                with self._lock:
                    self.status_flags |= LINK_DOWN_FLAG
                    self.esp_ready = False
                return False

    def connect_serial(self, now: float | None = None) -> bool:
        if self.mock:
            print("[adam_spine] Running in MOCK mode (No serial hardware connected).")
            return True

        if now is None:
            now = time.time()

        try:
            if self._serial_factory is not None:
                s = self._serial_factory()
            else:
                import serial  # type: ignore

                s = serial.Serial()

            # Bắt buộc tắt DTR/RTS TRƯỚC khi open() để hạn chế giật reset CH340
            s.port = self.port
            s.baudrate = SERIAL_BAUD
            s.dtr = False
            s.rts = False
            s.timeout = 0
            try:
                s.exclusive = True
            except Exception:
                pass
            s.open()

            with self._serial_write_lock:
                self.serial_conn = s
            with self._lock:
                self.status_flags &= ~LINK_DOWN_FLAG
                self.esp_ready = False
            self._send_init_handshake(now)
            print(f"[adam_spine] Connected to ESP32 on {self.port} @ {SERIAL_BAUD} baud.")
            return True
        except Exception as e:
            print(f"[adam_spine] Failed to open {self.port}: {e}. Keeping real mode (LINK_DOWN).")
            with self._serial_write_lock:
                self.serial_conn = None
            with self._lock:
                self.status_flags |= LINK_DOWN_FLAG
                self.esp_ready = False
            return False

    def _send_raw_cmd(self, verb_and_args: str) -> bool:
        if self.mock:
            return False
        rid = self._next_req_id()
        line = f"{rid} {verb_and_args}\n".encode("ascii")
        return self._write_serial(line)

    def _send_init_handshake(self, now: float | None = None) -> None:
        if now is None:
            now = time.time()
        self.last_status_req_time = now
        self.last_telem_req_time = now
        self._send_raw_cmd("STATUS")
        self._send_raw_cmd("TELEM 1")

    def maybe_retry_telem(self, now: float | None = None) -> bool:
        """Gửi lại TELEM 1 mỗi 1.0s nếu chưa nhận được ACK hoặc gói $T."""
        if self.mock:
            return False
        if now is None:
            now = time.time()
        with self._lock:
            ready = self.esp_ready
        if not ready and (now - self.last_telem_req_time) >= 1.0:
            self.last_telem_req_time = now
            return self._send_raw_cmd("TELEM 1")
        return False

    def build_vel_line(self, req_id: int, wl: float, wr: float) -> bytes:
        if not (math.isfinite(wl) and math.isfinite(wr)):
            wl, wr = 0.0, 0.0
        w1, w2 = self._map_lr_to_m1_m2(wl, wr)
        body = f"{req_id} VEL {w1:.4f} {w2:.4f}"
        crc = crc16_ccitt(body.encode("ascii"))
        return f"{body} {crc}\n".encode("ascii")

    def build_vel_packet(self, wl: float, wr: float) -> bytes:
        return self.build_vel_line(self._next_req_id(), wl, wr)

    def _update_wheel_state_locked(self, raw_c1: int, raw_c2: int, rpm1: float, rpm2: float) -> None:
        c_l, c_r = self._map_counts_m1_m2_to_lr(raw_c1, raw_c2)
        rpm_l, rpm_r = self._map_m1_m2_to_lr(rpm1, rpm2)

        self.last_raw_c_l = c_l
        self.last_raw_c_r = c_r
        self.enc_l_accum = self.enc_offset_l + c_l
        self.enc_r_accum = self.enc_offset_r + c_r

        # counts & rpm từ C8+A1 đã chuẩn hóa chiều tiến xe (+ là tiến), không đảo dấu
        self.pos_l_rad = (self.enc_l_accum / TICKS_PER_REV) * 2.0 * math.pi
        self.pos_r_rad = (self.enc_r_accum / TICKS_PER_REV) * 2.0 * math.pi
        self.vel_l_rad_s = (rpm_l * 2.0 * math.pi) / 60.0
        self.vel_r_rad_s = (rpm_r * 2.0 * math.pi) / 60.0

    def on_boot_change(self, new_boot: str, now: float | None = None) -> None:
        with self._lock:
            if self.boot_id is not None and self.boot_id != new_boot:
                # Bảo toàn vị trí odom liên tục khi MCU vừa reset về counts = 0
                self.enc_offset_l += self.last_raw_c_l
                self.enc_offset_r += self.last_raw_c_r
                self.last_raw_c_l = 0
                self.last_raw_c_r = 0
                self.esp_ready = False
                # Chặn xe tự chạy lại sau khi MCU reset cho tới khi esp_ready & có lệnh 0
                self.require_zero_cmd_after_boot = True
                self.target_w_l = 0.0
                self.target_w_r = 0.0
            self.boot_id = new_boot
        self._send_init_handshake(now)

    def parse_t_packet(self, line: str) -> bool:
        line = line.strip()
        if not line.startswith("$T,"):
            return False

        last_comma = line.rfind(",")
        if last_comma == -1:
            return False

        payload = line[:last_comma].encode("ascii")
        crc_str = line[last_comma + 1 :]
        try:
            received_crc = int(crc_str, 16)
        except ValueError:
            return False

        if crc16_ccitt(payload) != received_crc:
            return False

        parts = line[:last_comma].split(",")
        # Định dạng 13 trường trước CRC:
        # $T,seq,enc_ms,c1,c2,rpm1,rpm2,gz,imu_valid,state,fault,pwm1,pwm2
        if len(parts) != 13:
            return False

        try:
            seq = int(parts[1])
            enc_ms = int(parts[2])
            c1 = int(parts[3])
            c2 = int(parts[4])
            rpm1 = float(parts[5])
            rpm2 = float(parts[6])
            gz = float(parts[7])
            imu_valid = int(parts[8]) != 0
            state_code = int(parts[9])
            fault_code = int(parts[10])
        except ValueError:
            return False

        with self._lock:
            self.esp_ready = True
            if self.last_t_seq is not None and seq > self.last_t_seq + 1:
                self.t_seq_drops += seq - self.last_t_seq - 1
            self.last_t_seq = seq
            self.enc_ms = enc_ms
            self._update_wheel_state_locked(c1, c2, rpm1, rpm2)
            self.gyro_z = gz
            self.esp_fault = fault_code
            self.esp_state = ESP_STATE_NAMES.get(state_code, f"UNKNOWN_{state_code}")
            if imu_valid:
                self.status_flags |= IMU_VALID_FLAG
            else:
                self.status_flags &= ~IMU_VALID_FLAG
            if fault_code != 0:
                self.status_flags |= ESP_FAULT_FLAG
            else:
                self.status_flags &= ~ESP_FAULT_FLAG
        return True

    def parse_telemetry_packet(self, line: str) -> bool:
        return self.parse_t_packet(line)

    def parse_status_json(self, obj: dict[str, Any]) -> bool:
        boot = obj.get("boot")
        if isinstance(boot, str) and boot != self.boot_id:
            self.on_boot_change(boot)

        counts = obj.get("counts")
        rpm = obj.get("rpm")
        if not (isinstance(counts, list) and len(counts) == 2 and isinstance(rpm, list) and len(rpm) == 2):
            return False

        try:
            c1 = int(counts[0])
            c2 = int(counts[1])
            rpm1 = float(rpm[0])
            rpm2 = float(rpm[1])
        except (ValueError, TypeError):
            return False

        imu = obj.get("imu")
        gz = 0.0
        imu_valid = False
        if isinstance(imu, dict):
            imu_valid = bool(imu.get("valid", False))
            gyro = imu.get("gyro")
            if isinstance(gyro, list) and len(gyro) >= 3:
                try:
                    gz = float(gyro[2])
                except (ValueError, TypeError):
                    pass

        with self._lock:
            self._update_wheel_state_locked(c1, c2, rpm1, rpm2)
            self.gyro_z = gz
            self.esp_state = str(obj.get("state", "IDLE"))
            self.esp_fault = int(obj.get("fault", 0))
            if "tx_dropped" in obj:
                try:
                    self.esp_tx_dropped = int(obj["tx_dropped"])
                except (ValueError, TypeError):
                    pass
            if imu_valid:
                self.status_flags |= IMU_VALID_FLAG
            else:
                self.status_flags &= ~IMU_VALID_FLAG
            if self.esp_fault != 0:
                self.status_flags |= ESP_FAULT_FLAG
            else:
                self.status_flags &= ~ESP_FAULT_FLAG
        return True

    def parse_ack_json(self, obj: dict[str, Any]) -> bool:
        boot = obj.get("boot")
        if isinstance(boot, str) and boot != self.boot_id:
            self.on_boot_change(boot)

        cmd = obj.get("command")
        ok = bool(obj.get("ok", False))
        with self._lock:
            if cmd == "TELEM" and ok:
                self.esp_ready = True
            elif cmd == "VEL" and not ok:
                self.vel_nack_count += 1
        return True

    def dispatch_line(self, line: str) -> bool:
        s = line.strip()
        if not s:
            return False
        if s.startswith("$T,"):
            return self.parse_t_packet(s)
        if s.startswith("{"):
            try:
                obj = json.loads(s)
            except Exception:
                self.garbage_lines += 1
                return False
            if not isinstance(obj, dict):
                return False
            msg_type = obj.get("type")
            if msg_type == "status":
                return self.parse_status_json(obj)
            if msg_type == "ack":
                return self.parse_ack_json(obj)
            return False
        self.garbage_lines += 1
        return False

    def trigger_estop(self) -> None:
        """Kích hoạt dừng khẩn cấp tức thời (chốt manual_estop cho tới khi nhận RESET)."""
        send_bang = False
        with self._lock:
            self.manual_estop = True
            self.target_w_l = 0.0
            self.target_w_r = 0.0
            self._clear_since = None
            if not self.emergency_stop:
                self.emergency_stop = True
                send_bang = True
        if send_bang:
            self._write_serial(b"!")

    def reset_estop(self, now: float | None = None) -> bool:
        """Mở chốt manual_estop tường minh (chỉ mở emergency_stop nếu LiDAR đang an toàn)."""
        if now is None:
            now = time.time()
        with self._lock:
            self.manual_estop = False
            self._clear_since = None
            lidar_safe = (not self.lidar_down) and (self.min_laser_dist_m > self.safety_reflex_release_m)
            if lidar_safe:
                self.emergency_stop = False
            return not self.emergency_stop

    def check_lidar_health(self, now: float | None = None) -> bool:
        """Kiểm tra độ tươi dữ liệu LiDAR (fail-closed nếu thiếu hoặc quá 0.50s)."""
        if now is None:
            now = time.time()
        send_bang = False
        with self._lock:
            stale = (self.last_scan_time is None) or ((now - self.last_scan_time) > self.lidar_stale_timeout_s)
            if stale:
                self.lidar_down = True
                self.status_flags |= LIDAR_DOWN_FLAG
                self._clear_since = None
                if not self.emergency_stop:
                    self.emergency_stop = True
                    send_bang = True
            else:
                self.lidar_down = False
                self.status_flags &= ~LIDAR_DOWN_FLAG

        if send_bang:
            self._write_serial(b"!")
        return not stale

    def update_reflex(self, min_dist_m: float, now: float | None = None) -> None:
        if now is None:
            now = time.time()
        if not math.isfinite(min_dist_m):
            min_dist_m = 99.0
        send_bang = False
        with self._lock:
            self.last_scan_time = now
            self.lidar_down = False
            self.status_flags &= ~LIDAR_DOWN_FLAG
            self.min_laser_dist_m = min_dist_m
            if min_dist_m < self.safety_reflex_limit_m:
                self._clear_since = None
                if not self.emergency_stop:
                    self.emergency_stop = True
                    send_bang = True
            elif self.emergency_stop and not self.manual_estop:
                if min_dist_m > self.safety_reflex_release_m:
                    if self._clear_since is None:
                        self._clear_since = now
                    elif now - self._clear_since >= self.safety_reflex_release_hold_s:
                        self.emergency_stop = False
                        self._clear_since = None
                else:
                    self._clear_since = None

        if send_bang:
            self._write_serial(b"!")

    def start_lidar_thread(self) -> None:
        """Background thread reading live RPLiDAR A1M8 scans and evaluating local reflex."""
        if not self.lidar_enabled:
            print("[adam_spine] WARNING: RPLiDAR device not found! Fail-safe LIDAR_DOWN active.")
            if self.require_lidar:
                self.check_lidar_health(time.time())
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
                        bins = [float("inf")] * 360
                        valid_dists = []
                        for _, angle, dist_mm in scan:
                            if dist_mm > 100:
                                dist_m = dist_mm / 1000.0
                                idx = int(round(angle)) % 360
                                bins[idx] = dist_m
                                valid_dists.append(dist_m)

                        with self._lock:
                            self.latest_scan_ranges = bins
                        min_d = min(valid_dists) if valid_dists else 99.0
                        self.update_reflex(min_d, time.time())

                    lidar.stop()
                    lidar.stop_motor()
                    lidar.disconnect()
                except Exception as e:
                    if self.running:
                        print(f"[adam_spine] RPLiDAR error: {e}. Fail-safe LIDAR_DOWN active, retrying in 2s...")
                        if self.require_lidar:
                            self.check_lidar_health(time.time())
                        time.sleep(2.0)

        t = threading.Thread(target=lidar_worker, daemon=True)
        t.start()

    def update_command(self, wl: float, wr: float, now: float | None = None) -> None:
        if now is None:
            now = time.time()
        # Lọc NaN/Inf từ mạng trước khi lưu lệnh
        if not (math.isfinite(wl) and math.isfinite(wr)):
            wl, wr = 0.0, 0.0
        with self._lock:
            if self.esp_ready and abs(wl) < 1e-4 and abs(wr) < 1e-4:
                self.require_zero_cmd_after_boot = False
            self.target_w_l = wl
            self.target_w_r = wr
            self.last_cmd_time = now

    def resolve_command(self, now: float | None = None) -> tuple[float, float]:
        if now is None:
            now = time.time()
        if self.require_lidar:
            self.check_lidar_health(now)
        with self._lock:
            if (
                now - self.last_cmd_time > self.cmd_watchdog_s
                or self.emergency_stop
                or self.manual_estop
                or self.require_zero_cmd_after_boot
            ):
                return 0.0, 0.0
            return self.target_w_l, self.target_w_r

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
                "t_seq_drops": self.t_seq_drops,
                "tx_dropped": self.esp_tx_dropped,
                "esp_state": self.esp_state,
                "esp_fault": self.esp_fault,
            }

    def step_once(self, now: float, dt: float) -> None:
        wl, wr = self.resolve_command(now)
        if self.mock:
            with self._lock:
                self.pos_l_rad += wl * dt
                self.pos_r_rad += wr * dt
                self.vel_l_rad_s = wl
                self.vel_r_rad_s = wr
            return

        if self.serial_conn is None:
            if now - self.last_reconnect_attempt >= 1.0:
                self.last_reconnect_attempt = now
                self.connect_serial(now)
            return

        # Gửi lại TELEM 1 mỗi 1.0s nếu chưa nhận được xác nhận hoặc gói $T
        self.maybe_retry_telem(now)

        # Ở chế độ compact, chỉ hỏi STATUS mỗi 5.0s khi xe đang dừng để tránh nghẽn TX queue
        with self._lock:
            ready = self.esp_ready
        if ready and abs(wl) < 1e-4 and abs(wr) < 1e-4 and (now - self.last_status_req_time) >= 5.0:
            self.last_status_req_time = now
            self._send_raw_cmd("STATUS")

        pkt = self.build_vel_packet(wl, wr)
        if not self._write_serial(pkt):
            return

        try:
            conn = self.serial_conn
            if conn is not None:
                waiting = conn.in_waiting
                if waiting > 0:
                    chunk = conn.read(waiting)
                    for line in self.line_reader.feed(chunk):
                        self.dispatch_line(line)
        except Exception as e:
            print(f"[adam_spine] Serial read error: {e}")
            with self._serial_write_lock:
                if self.serial_conn is not None:
                    try:
                        self.serial_conn.close()
                    except Exception:
                        pass
                    self.serial_conn = None
            with self._lock:
                self.status_flags |= LINK_DOWN_FLAG
                self.esp_ready = False

    def handle_tcp_line(self, line: str, now: float | None = None) -> None:
        """Xử lý một dòng lệnh từ kết nối TCP Laptop/Bench."""
        s = line.strip()
        if not s:
            return
        if s == "!" or s == "ESTOP":
            self.trigger_estop()
            return
        if s == "RESET" or s == "RESET_ESTOP":
            self.reset_estop(now=now)
            return
        if s == "DIAG":
            self._send_raw_cmd("STATUS")
            return
        if s.startswith("CMD,"):
            parts = s.split(",")
            if len(parts) >= 3:
                try:
                    wl = float(parts[1])
                    wr = float(parts[2])
                except ValueError:
                    wl, wr = 0.0, 0.0
                self.update_command(wl, wr, now=now)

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
                    r, _, _ = select.select([client], [], [], 0.02)
                    if r:
                        data = client.recv(1024).decode("utf-8", errors="ignore")
                        if not data:
                            break
                        buf += data
                        while "\n" in buf:
                            line, buf = buf.split("\n", 1)
                            self.handle_tcp_line(line)
                    telem = self.get_telemetry_dict()
                    resp = (
                        f"STATE,{telem['pos_l_rad']:.4f},{telem['pos_r_rad']:.4f},"
                        f"{telem['vel_l_rad_s']:.4f},{telem['vel_r_rad_s']:.4f},"
                        f"{telem['gyro_z_rad_s']:.4f},{telem['v_bat_mv']},{telem['status_flags']},"
                        f"{telem['t_seq_drops']},{telem['tx_dropped']},{telem['esp_state']},{telem['esp_fault']}\n"
                    )
                    try:
                        client.sendall(resp.encode("utf-8"))

                        now_bridge = time.time()
                        if now_bridge - last_scan_sent >= 0.10:
                            last_scan_sent = now_bridge
                            with self._lock:
                                scan_copy = list(self.latest_scan_ranges)
                            scan_str = ",".join(
                                f"{r:.3f}" if math.isfinite(r) else "inf" for r in scan_copy
                            )
                            client.sendall(f"SCAN,{scan_str}\n".encode("utf-8"))
                    except (BrokenPipeError, ConnectionResetError):
                        break
                    time.sleep(0.02)
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    print(f"[adam_spine] Bridge connection error: {e}")

    def run(self) -> None:
        self.running = True
        self.connect_serial()
        self.start_lidar_thread()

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
                self.step_once(now, dt)
        except KeyboardInterrupt:
            print("\n[adam_spine] Shutting down...")
        finally:
            self.running = False
            self._write_serial(b"!")
            with self._serial_write_lock:
                if self.serial_conn and not self.mock:
                    try:
                        self.serial_conn.close()
                    except Exception:
                        pass
            print("[adam_spine] Stopped.")


def main() -> None:
    parser = argparse.ArgumentParser(description="ROBOT ADAM Spine Daemon for Raspberry Pi 5.")
    parser.add_argument("--port", type=str, default=DEFAULT_PORT, help="Serial port for ESP32.")
    parser.add_argument("--mock", action="store_true", help="Run in mock mode without physical hardware.")
    parser.add_argument("--bridge-port", type=int, default=BRIDGE_PORT, help="TCP port for Laptop bridge.")
    parser.add_argument(
        "--wheel-map",
        type=str,
        default=DEFAULT_WHEEL_MAP,
        choices=["m1_left", "m1_right"],
        help="Mapping between left/right wheels and M1/M2 motor channels.",
    )
    args = parser.parse_args()

    daemon = AdamSpineDaemon(
        port=args.port,
        mock=args.mock,
        bridge_port=args.bridge_port,
        wheel_map=args.wheel_map,
    )
    daemon.run()


if __name__ == "__main__":
    main()
