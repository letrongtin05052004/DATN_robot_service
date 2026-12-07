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
from collections import deque
import json
import math
import os
import queue
import select
import socket
import threading
import time
import uuid
from typing import Any, Callable

try:
    from pi_health_publisher import read_power_throttled
    from self_healing_pi import (
        BreakerStore,
        EstopOriginTracker,
        PiHealFlags,
        PiHealFSM,
        PowerMonitor,
        build_p0_heal_payload,
        format_heal_ack_tcp_line,
        format_heal_tcp_line,
        read_system_boot_id,
        verify_distinct_usb_path,
    )
except ImportError:
    from .pi_health_publisher import read_power_throttled
    from .self_healing_pi import (
        BreakerStore,
        EstopOriginTracker,
        PiHealFlags,
        PiHealFSM,
        PowerMonitor,
        build_p0_heal_payload,
        format_heal_ack_tcp_line,
        format_heal_tcp_line,
        read_system_boot_id,
        verify_distinct_usb_path,
    )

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

BATTERY_PERCENT_STATES: dict[int, str] = {
    0: "unknown",
    1: "settling",
    2: "live",
    3: "held",
    4: "charging",
}

BATTERY_CHARGE_STATES: dict[int, bool | None] = {
    0: None,
    1: False,
    2: True,
}

BATTERY_CHARGE_BASES: dict[int, str | None] = {
    0: None,
    1: "step",
    2: "slope",
    3: "full",
}

DEFAULT_MQTT_HOST = "127.0.0.1"
DEFAULT_MQTT_PORT = 1883
BATTERY_MQTT_TOPIC = "robot/system/battery"
BATTERY_ONLINE_TOPIC = "robot/system/battery/online"


class BatteryMqttPublisher:
    """Non-blocking daemon thread publishing battery snapshots to local Mosquitto.

    Never blocks the 50Hz serial loop: uses queue(maxsize=1) drop-oldest semantics
    and swallows all broker/network errors while counting them.
    """

    def __init__(
        self,
        host: str = DEFAULT_MQTT_HOST,
        port: int = DEFAULT_MQTT_PORT,
        topic: str = BATTERY_MQTT_TOPIC,
        online_topic: str = BATTERY_ONLINE_TOPIC,
    ) -> None:
        self.host = str(host)
        self.port = int(port)
        self.topic = str(topic)
        self.online_topic = str(online_topic)
        self._queue: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=1)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._client: Any = None
        self.publish_count: int = 0
        self.publish_errors: int = 0

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="BatteryMqttThread", daemon=True)
        self._thread.start()

    def publish_nowait(self, payload: dict[str, Any]) -> None:
        """Enqueue latest battery payload without blocking."""
        try:
            self._queue.put_nowait(dict(payload))
        except queue.Full:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self._queue.put_nowait(dict(payload))
            except queue.Full:
                pass

    def _run(self) -> None:
        try:
            import paho.mqtt.client as mqtt  # type: ignore
        except Exception as exc:
            self.publish_errors += 1
            print(f"[adam_spine] BatteryMqttPublisher disabled (paho-mqtt unavailable): {exc}")
            return

        try:
            try:
                client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
            except AttributeError:
                client = mqtt.Client()
            client.will_set(self.online_topic, payload="0", qos=1, retain=False)
            client.connect_async(self.host, self.port, keepalive=30)
            client.loop_start()
            self._client = client
        except Exception as exc:
            self.publish_errors += 1
            print(f"[adam_spine] BatteryMqttPublisher connect error ({self.host}:{self.port}): {exc}")
            return

        while not self._stop_event.is_set():
            try:
                payload = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                info = client.publish(
                    self.topic,
                    json.dumps(payload, ensure_ascii=False),
                    qos=0,
                    retain=False,
                )
                if getattr(info, "rc", 0) == 0:
                    self.publish_count += 1
                else:
                    self.publish_errors += 1
            except Exception:
                self.publish_errors += 1

        try:
            client.publish(self.online_topic, payload="0", qos=1, retain=False)
        except Exception:
            pass
        try:
            client.loop_stop()
            client.disconnect()
        except Exception:
            pass
        self._client = None

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None


class HealMqttPublisher:
    """Non-blocking MQTT publisher for `robot/system/heal` (retained) + LWT `robot/system/heal/online` (retained)."""

    def __init__(
        self,
        host: str,
        port: int = DEFAULT_MQTT_PORT,
        topic: str = "robot/system/heal",
        online_topic: str = "robot/system/heal/online",
        client_id: str = "adam_spine_heal",
    ) -> None:
        self.host = host
        self.port = int(port)
        self.topic = topic
        self.online_topic = online_topic
        self.client_id = client_id
        self._queue: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=1)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._client: Any = None
        self._payload_lock = threading.Lock()
        self._last_payload: dict[str, Any] | None = None
        self.publish_count: int = 0
        self.publish_errors: int = 0

    def _on_connect(self, client: Any, _userdata: Any, _flags: Any, rc: Any = 0, _props: Any = None) -> None:
        if rc != 0:
            self.publish_errors += 1
            return
        try:
            self._publish_online(client)
            with self._payload_lock:
                snap = dict(self._last_payload) if self._last_payload is not None else None
            if snap is not None:
                self._publish_payload(client, snap)
        except Exception:
            self.publish_errors += 1

    def _configure_client(self, client: Any) -> None:
        client.will_set(self.online_topic, payload="0", qos=1, retain=True)
        client.on_connect = self._on_connect

    def _publish_online(self, client: Any) -> None:
        client.publish(self.online_topic, payload="1", qos=1, retain=True)

    def _publish_payload(self, client: Any, payload: dict[str, Any]) -> bool:
        with self._payload_lock:
            self._last_payload = dict(payload)
        info = client.publish(
            self.topic,
            payload=json.dumps(payload, separators=(",", ":")),
            qos=1,
            retain=True,
        )
        return getattr(info, "rc", 0) == 0

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="adam-heal-mqtt", daemon=True)
        self._thread.start()

    def publish_latest(self, payload: dict[str, Any]) -> None:
        try:
            self._queue.get_nowait()
        except queue.Empty:
            pass
        try:
            self._queue.put_nowait(payload)
        except queue.Full:
            pass

    def _run(self) -> None:
        try:
            import paho.mqtt.client as mqtt  # type: ignore
        except Exception:
            self.publish_errors += 1
            return

        if hasattr(mqtt, "CallbackAPIVersion"):
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=self.client_id)
        else:
            client = mqtt.Client(client_id=self.client_id)
        self._client = client
        try:
            self._configure_client(client)
            client.connect_async(self.host, self.port, keepalive=30)
            client.loop_start()
        except Exception:
            self.publish_errors += 1

        while not self._stop_event.is_set():
            try:
                payload = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                if self._publish_payload(client, payload):
                    self.publish_count += 1
                else:
                    self.publish_errors += 1
            except Exception:
                self.publish_errors += 1

        try:
            client.publish(self.online_topic, payload="0", qos=1, retain=True)
        except Exception:
            pass
        try:
            client.loop_stop()
            client.disconnect()
        except Exception:
            pass
        self._client = None

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None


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


class EspClockMapper:
    """Map ESP32 32-bit enc_ms onto Pi wall clock using a 10s lower-envelope estimator."""

    def __init__(self, window_s: float = 10.0) -> None:
        self.window_s = float(window_s)
        self._last_enc_ms: int | None = None
        self._unwrapped_ms: int = 0
        self._samples: deque[tuple[float, float]] = deque()
        self.offset_s: float | None = None

    def reset(self) -> None:
        self._last_enc_ms = None
        self._unwrapped_ms = 0
        self._samples.clear()
        self.offset_s = None

    def map_enc_ms(self, enc_ms: int, rx_time: float) -> float:
        enc_i = int(enc_ms) & 0xFFFFFFFF
        if self._last_enc_ms is None:
            self._last_enc_ms = enc_i
            self._unwrapped_ms = enc_i
        else:
            delta_ms = (enc_i - self._last_enc_ms) & 0xFFFFFFFF
            if delta_ms > 0x7FFFFFFF:
                # Backward or reboot jump: re-anchor cleanly
                self._samples.clear()
                self._unwrapped_ms = enc_i
            else:
                self._unwrapped_ms += delta_ms
            self._last_enc_ms = enc_i

        enc_s = self._unwrapped_ms / 1000.0
        diff = float(rx_time) - enc_s
        self._samples.append((float(rx_time), diff))
        cutoff = float(rx_time) - self.window_s
        while self._samples and self._samples[0][0] < cutoff:
            self._samples.popleft()
        self.offset_s = min(d for _, d in self._samples)
        return enc_s + self.offset_s


class LaptopClockEstimator:
    """Estimate Laptop->Pi clock offset via 10s sliding lower envelope for CMD age filtering."""

    def __init__(self, window_s: float = 10.0) -> None:
        self.window_s = float(window_s)
        self._samples: deque[tuple[float, float]] = deque()
        self.offset_s: float | None = None

    def reset(self) -> None:
        self._samples.clear()
        self.offset_s = None

    def estimate_age(self, t_laptop: float, rx_now: float) -> float:
        diff = float(rx_now) - float(t_laptop)
        self._samples.append((float(rx_now), diff))
        cutoff = float(rx_now) - self.window_s
        while self._samples and self._samples[0][0] < cutoff:
            self._samples.popleft()
        self.offset_s = min(d for _, d in self._samples)
        est_arrival_baseline = float(t_laptop) + self.offset_s
        return max(0.0, float(rx_now) - est_arrival_baseline)


def _normalize_angle(angle: float) -> float:
    return math.atan2(math.sin(angle), math.cos(angle))


def format_final_done_line(
    seq: int, x_err: float, y_err: float, yaw_err_deg: float, elapsed_s: float, yaw_src: str = "gyro"
) -> str:
    return f"FINAL_DONE,{int(seq)},{float(x_err):.4f},{float(y_err):.4f},{float(yaw_err_deg):.2f},{float(elapsed_s):.3f},{yaw_src}\n"


def format_final_fail_line(seq: int, reason: str, dist_m: float, yaw_err_deg: float) -> str:
    return f"FINAL_FAIL,{int(seq)},{reason},{float(dist_m):.4f},{float(yaw_err_deg):.2f}\n"


def format_face_done_line(
    seq: int, actual_delta_rad: float, yaw_err_deg: float, elapsed_s: float, yaw_src: str = "gyro"
) -> str:
    return (
        f"FACE_DONE,{int(seq)},{float(actual_delta_rad):.5f},"
        f"{float(yaw_err_deg):.2f},{float(elapsed_s):.3f},{yaw_src}\n"
    )


def format_face_fail_line(seq: int, reason: str, actual_delta_rad: float, yaw_err_deg: float) -> str:
    return f"FACE_FAIL,{int(seq)},{reason},{float(actual_delta_rad):.5f},{float(yaw_err_deg):.2f}\n"


def raw_lidar_bin_to_base_xy(
    raw_deg: int,
    dist_m: float,
    yaw_offset_deg: float = 180.0,
    invert_angles: bool = True,
    lidar_x_m: float = 0.165,
    lidar_y_m: float = 0.020,
) -> tuple[float, float, float]:
    """Convert raw RPLiDAR bin angle and range to base_link (ros_signed_deg, x_m, y_m).

    Matches `adam_spine_bridge._shift_scan_bins` convention:
    `ros_deg = ((offset - raw_deg) if invert_angles else (raw_deg + offset)) % 360`.
    """
    offset = int(round(yaw_offset_deg))
    ros_deg = ((offset - int(raw_deg)) if invert_angles else (int(raw_deg) + offset)) % 360
    ros_signed_deg = ((ros_deg + 180.0) % 360.0) - 180.0
    theta = math.radians(ros_signed_deg)
    x_base = float(lidar_x_m) + float(dist_m) * math.cos(theta)
    y_base = float(lidar_y_m) + float(dist_m) * math.sin(theta)
    return ros_signed_deg, x_base, y_base


class FinalPoseController:
    """Pi-side 50Hz closed-loop controller for final <=0.50m approach and single-direction <1deg yaw lock."""

    def __init__(
        self,
        wheel_radius_m: float = 0.0507,
        track_width_m: float = 0.399,
        max_approach_dist_m: float = 0.50,
        xy_tol_m: float = 0.015,
        yaw_tol_rad: float = math.radians(0.8),
        max_v_mps: float = 0.22,
        min_v_mps: float = 0.14,
        kp_dist: float = 0.7,
        kp_heading: float = 1.6,
        kp_yaw: float = 1.45,
        min_omega_rad_s: float = 0.28,
        max_omega_rad_s: float = 1.00,
        timeout_s: float = 20.0,
        max_done_yaw_rad: float = math.radians(3.0),
    ) -> None:
        self.wheel_radius_m = float(wheel_radius_m)
        self.track_width_m = float(track_width_m)
        self.max_approach_dist_m = float(max_approach_dist_m)
        self.xy_tol_m = float(xy_tol_m)
        self.yaw_tol_rad = float(yaw_tol_rad)
        self.max_v_mps = float(max_v_mps)
        self.min_v_mps = float(min_v_mps)
        self.kp_dist = float(kp_dist)
        self.kp_heading = float(kp_heading)
        self.kp_yaw = float(kp_yaw)
        self.min_omega_rad_s = float(min_omega_rad_s)
        self.max_omega_rad_s = float(max_omega_rad_s)
        self.timeout_s = float(timeout_s)
        self.max_done_yaw_rad = float(max_done_yaw_rad)

        self.active: bool = False
        self.seq: int = 0
        self.goal_x: float = 0.0
        self.goal_y: float = 0.0
        self.goal_yaw: float = 0.0
        self.phase: str = "IDLE"
        self.start_time: float = 0.0
        self._yaw_dir: int = 0
        self._xy_reached: bool = False
        self._settle_until: float = 0.0

    def _vw_to_wheels(self, v: float, omega: float) -> tuple[float, float]:
        half_b = 0.5 * self.track_width_m
        wl = (v - omega * half_b) / self.wheel_radius_m
        wr = (v + omega * half_b) / self.wheel_radius_m
        return wl, wr

    def start(
        self,
        seq: int,
        gx: float,
        gy: float,
        gyaw: float,
        cur_x: float,
        cur_y: float,
        cur_yaw: float,
        now: float,
    ) -> tuple[bool, str]:
        if not all(math.isfinite(val) for val in (gx, gy, gyaw, cur_x, cur_y, cur_yaw, now)):
            return False, "invalid_goal"
        dist = math.hypot(float(gx) - float(cur_x), float(gy) - float(cur_y))
        if dist > self.max_approach_dist_m:
            return False, "too_far"

        self.seq = int(seq)
        self.goal_x = float(gx)
        self.goal_y = float(gy)
        self.goal_yaw = _normalize_angle(float(gyaw))
        self.start_time = float(now)
        self._yaw_dir = 0
        self._settle_until = 0.0
        self.active = True
        if dist <= self.xy_tol_m:
            self._xy_reached = True
            self.phase = "FINAL_YAW"
        else:
            self._xy_reached = False
            self.phase = "TURN_TO_POINT"
        return True, "started"

    def cancel(self) -> int | None:
        if not self.active:
            return None
        old_seq = self.seq
        self.active = False
        self.phase = "IDLE"
        self._yaw_dir = 0
        self._xy_reached = False
        self._settle_until = 0.0
        return old_seq

    def current_error(self, cur_x: float, cur_y: float, cur_yaw: float) -> tuple[float, float]:
        dist = math.hypot(self.goal_x - float(cur_x), self.goal_y - float(cur_y))
        yaw_err_deg = math.degrees(_normalize_angle(self.goal_yaw - float(cur_yaw)))
        return dist, yaw_err_deg

    def step(
        self, cur_x: float, cur_y: float, cur_yaw: float, now: float
    ) -> tuple[float, float, str | None, dict[str, Any]]:
        if not self.active:
            return 0.0, 0.0, None, {}

        dx = self.goal_x - float(cur_x)
        dy = self.goal_y - float(cur_y)
        dist = math.hypot(dx, dy)
        e_yaw = _normalize_angle(self.goal_yaw - float(cur_yaw))
        elapsed = max(0.0, float(now) - self.start_time)

        if elapsed > self.timeout_s:
            seq = self.seq
            self.cancel()
            return (
                0.0,
                0.0,
                "FAIL",
                {
                    "seq": seq,
                    "reason": "timeout",
                    "dist_m": dist,
                    "yaw_err_deg": math.degrees(e_yaw),
                },
            )

        if float(now) < self._settle_until:
            return 0.0, 0.0, None, {}

        if self.phase == "TURN_TO_POINT":
            if dist <= self.xy_tol_m or self._xy_reached:
                self._xy_reached = True
                self.phase = "FINAL_YAW"
            else:
                heading_err = _normalize_angle(math.atan2(dy, dx) - float(cur_yaw))
                turn_exit_rad = math.radians(8.0) if dist < 0.20 else math.radians(15.0)
                if abs(heading_err) <= turn_exit_rad:
                    self.phase = "DRIVE_TO_POINT"
                else:
                    mag = max(
                        self.min_omega_rad_s,
                        min(self.max_omega_rad_s, self.kp_heading * abs(heading_err)),
                    )
                    omega = math.copysign(mag, heading_err)
                    wl, wr = self._vw_to_wheels(0.0, omega)
                    return wl, wr, None, {}

        if self.phase == "DRIVE_TO_POINT":
            heading_err = _normalize_angle(math.atan2(dy, dx) - float(cur_yaw))
            stop_tol_m = max(self.xy_tol_m, 0.022)
            if dist <= stop_tol_m or (math.cos(heading_err) < 0.0 and dist <= 0.06):
                self._xy_reached = True
                self.phase = "FINAL_YAW"
                if abs(e_yaw) > self.yaw_tol_rad:
                    self._settle_until = float(now) + 0.24
                    return 0.0, 0.0, None, {}
            elif abs(heading_err) > math.radians(22.0):
                self.phase = "TURN_TO_POINT"
                mag = max(
                    self.min_omega_rad_s,
                    min(self.max_omega_rad_s, self.kp_heading * abs(heading_err)),
                )
                omega = math.copysign(mag, heading_err)
                wl, wr = self._vw_to_wheels(0.0, omega)
                return wl, wr, None, {}
            else:
                if dist <= 0.07:
                    frac = max(0.0, min(1.0, (dist - stop_tol_m) / max(1e-6, 0.07 - stop_tol_m)))
                    v_floor = 0.085 + frac * (self.min_v_mps - 0.085)
                else:
                    v_floor = self.min_v_mps
                v_raw = max(v_floor, min(self.max_v_mps, self.kp_dist * dist))
                v = max(v_floor, v_raw * math.cos(heading_err))
                omega = max(-0.10, min(0.10, self.kp_heading * heading_err))
                wl, wr = self._vw_to_wheels(v, omega)
                return wl, wr, None, {}

        # FINAL_YAW: strict single-direction rotation without sign reversal
        if self._yaw_dir == 0:
            if abs(e_yaw) <= self.yaw_tol_rad:
                seq = self.seq
                self.cancel()
                return (
                    0.0,
                    0.0,
                    "DONE",
                    {
                        "seq": seq,
                        "x_err": dx,
                        "y_err": dy,
                        "yaw_err_deg": math.degrees(e_yaw),
                        "elapsed_s": elapsed,
                    },
                )
            self._yaw_dir = 1 if e_yaw > 0.0 else -1

        if abs(e_yaw) <= self.yaw_tol_rad:
            seq = self.seq
            self.cancel()
            return (
                0.0,
                0.0,
                "DONE",
                {
                    "seq": seq,
                    "x_err": dx,
                    "y_err": dy,
                    "yaw_err_deg": math.degrees(e_yaw),
                    "elapsed_s": elapsed,
                },
            )
        if (e_yaw * self._yaw_dir) <= 0.0:
            seq = self.seq
            self.cancel()
            if abs(e_yaw) <= self.max_done_yaw_rad:
                return (
                    0.0,
                    0.0,
                    "DONE",
                    {
                        "seq": seq,
                        "x_err": dx,
                        "y_err": dy,
                        "yaw_err_deg": math.degrees(e_yaw),
                        "elapsed_s": elapsed,
                    },
                )
            return (
                0.0,
                0.0,
                "FAIL",
                {
                    "seq": seq,
                    "reason": "overshoot",
                    "dist_m": dist,
                    "yaw_err_deg": math.degrees(e_yaw),
                },
            )

        mag = max(self.min_omega_rad_s, min(self.max_omega_rad_s, self.kp_yaw * abs(e_yaw)))
        omega = float(self._yaw_dir) * mag
        wl, wr = self._vw_to_wheels(0.0, omega)
        return wl, wr, None, {}


class OdomIntegrator:
    """Sensor-clock DiffDrive + IMU odometry integrator running on Pi 5 per $T packet."""

    def __init__(
        self,
        wheel_radius_m: float = 0.0507,
        track_width_m: float = 0.399,
        max_gyro_seq_gap: int = 5,
        zupt_hold_s: float = 0.50,
        zupt_gyro_thresh_rad_s: float = 0.02,
        zupt_bias_alpha: float = 0.02,
        gyro_scale: float = 1.0,
    ) -> None:
        self.wheel_radius_m = float(wheel_radius_m)
        self.track_width_m = float(track_width_m)
        self.max_gyro_seq_gap = int(max_gyro_seq_gap)
        self.zupt_hold_s = float(zupt_hold_s)
        self.zupt_gyro_thresh_rad_s = float(zupt_gyro_thresh_rad_s)
        self.zupt_bias_alpha = float(zupt_bias_alpha)
        self.gyro_scale = float(gyro_scale)

        self.x: float = 0.0
        self.y: float = 0.0
        self.yaw: float = 0.0
        self.vx: float = 0.0
        self.wz: float = 0.0
        self.yaw_src: str = "enc"
        self.gyro_bias: float = 0.0

        self._prev_seq: int | None = None
        self._prev_enc_ms: int | None = None
        self._prev_pos_l: float | None = None
        self._prev_pos_r: float | None = None
        self._prev_gz_corr: float | None = None
        self._prev_imu_valid: bool = False
        self._stationary_elapsed_s: float = 0.0

    def reset_tracking(self) -> None:
        """Reset continuity trackers after MCU reboot without zeroing accumulated pose."""
        self._prev_seq = None
        self._prev_enc_ms = None
        self._prev_pos_l = None
        self._prev_pos_r = None
        self._prev_gz_corr = None
        self._prev_imu_valid = False
        self._stationary_elapsed_s = 0.0

    def step(
        self,
        seq: int,
        enc_ms: int,
        pos_l_rad: float,
        pos_r_rad: float,
        vel_l_rad_s: float,
        vel_r_rad_s: float,
        gz_rad_s: float,
        imu_valid: bool,
        cmd_zero: bool = True,
    ) -> dict[str, Any]:
        # When firmware IMU transitions from uncalibrated -> calibrated, reset residual bias.
        if imu_valid and not self._prev_imu_valid:
            self.gyro_bias = 0.0
            self._prev_gz_corr = None
        self._prev_imu_valid = bool(imu_valid)

        if self._prev_enc_ms is None or self._prev_seq is None:
            self._prev_seq = int(seq)
            self._prev_enc_ms = int(enc_ms)
            self._prev_pos_l = float(pos_l_rad)
            self._prev_pos_r = float(pos_r_rad)
            self._prev_gz_corr = ((float(gz_rad_s) - self.gyro_bias) * self.gyro_scale) if imu_valid else None
            self.vx = 0.0
            self.wz = 0.0
            self.yaw_src = "gyro" if imu_valid else "enc"
            return self.snapshot()

        seq_gap = (int(seq) - self._prev_seq) & 0xFFFFFFFF
        dt_ms = (int(enc_ms) - self._prev_enc_ms) & 0xFFFFFFFF
        if seq_gap == 0 or dt_ms == 0:
            return self.snapshot()

        d_pos_l = float(pos_l_rad) - float(self._prev_pos_l)
        d_pos_r = float(pos_r_rad) - float(self._prev_pos_r)

        self._prev_seq = int(seq)
        self._prev_enc_ms = int(enc_ms)
        self._prev_pos_l = float(pos_l_rad)
        self._prev_pos_r = float(pos_r_rad)

        # Reject huge encoder jumps (>20 rad) indicative of MCU reboot;
        # for USB stalls (dt_ms > 1000) with continuous encoders, still integrate ds & dtheta_enc!
        if abs(d_pos_l) > 20.0 or abs(d_pos_r) > 20.0:
            self._prev_gz_corr = ((float(gz_rad_s) - self.gyro_bias) * self.gyro_scale) if imu_valid else None
            self._stationary_elapsed_s = 0.0
            return self.snapshot()

        dt = dt_ms / 1000.0
        dl = d_pos_l * self.wheel_radius_m
        dr = d_pos_r * self.wheel_radius_m
        ds = 0.5 * (dl + dr)
        dtheta_enc = (dr - dl) / self.track_width_m

        self.vx = 0.5 * (float(vel_l_rad_s) + float(vel_r_rad_s)) * self.wheel_radius_m
        wz_enc = (float(vel_r_rad_s) - float(vel_l_rad_s)) * self.wheel_radius_m / self.track_width_m

        if dt_ms > 1000:
            self._stationary_elapsed_s = 0.0
            dtheta = dtheta_enc
            self.wz = wz_enc
            self.yaw_src = "enc"
            self._prev_gz_corr = ((float(gz_rad_s) - self.gyro_bias) * self.gyro_scale) if imu_valid else None
            mid_yaw = self.yaw + 0.5 * dtheta
            self.x += ds * math.cos(mid_yaw)
            self.y += ds * math.sin(mid_yaw)
            self.yaw = math.atan2(math.sin(self.yaw + dtheta), math.cos(self.yaw + dtheta))
            return self.snapshot()

        wheels_still = (
            abs(d_pos_l) < 1e-4
            and abs(d_pos_r) < 1e-4
            and abs(float(vel_l_rad_s)) < 0.02
            and abs(float(vel_r_rad_s)) < 0.02
            and bool(cmd_zero)
        )
        if wheels_still:
            self._stationary_elapsed_s += dt
        else:
            self._stationary_elapsed_s = 0.0

        if wheels_still and self._stationary_elapsed_s >= self.zupt_hold_s:
            if imu_valid and abs(float(gz_rad_s) - self.gyro_bias) < self.zupt_gyro_thresh_rad_s:
                self.gyro_bias += self.zupt_bias_alpha * (float(gz_rad_s) - self.gyro_bias)
            dtheta = 0.0
            self.wz = 0.0
            self.yaw_src = "zupt"
            self._prev_gz_corr = 0.0 if imu_valid else None
        elif imu_valid and 1 <= seq_gap <= self.max_gyro_seq_gap:
            gz_corr = (float(gz_rad_s) - self.gyro_bias) * self.gyro_scale
            if self._prev_gz_corr is not None:
                dtheta = 0.5 * (self._prev_gz_corr + gz_corr) * dt
            else:
                dtheta = gz_corr * dt
            self.wz = gz_corr
            self.yaw_src = "gyro"
            self._prev_gz_corr = gz_corr
        else:
            dtheta = dtheta_enc
            self.wz = wz_enc
            self.yaw_src = "enc"
            self._prev_gz_corr = ((float(gz_rad_s) - self.gyro_bias) * self.gyro_scale) if imu_valid else None

        mid_yaw = self.yaw + 0.5 * dtheta
        self.x += ds * math.cos(mid_yaw)
        self.y += ds * math.sin(mid_yaw)
        self.yaw = math.atan2(math.sin(self.yaw + dtheta), math.cos(self.yaw + dtheta))
        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        return {
            "x": self.x,
            "y": self.y,
            "yaw": self.yaw,
            "vx": self.vx,
            "wz": self.wz,
            "yaw_src": self.yaw_src,
            "gyro_bias": self.gyro_bias,
        }


def format_odom_line(rec: dict[str, Any]) -> str:
    """Format a canonical ODOM wire line for Laptop bridge."""
    return (
        f"ODOM,{int(rec['seq'])},{float(rec['t_pi']):.6f},"
        f"{float(rec['x']):.6f},{float(rec['y']):.6f},{float(rec['yaw']):.6f},"
        f"{float(rec['vx']):.4f},{float(rec['wz']):.4f},"
        f"{float(rec['pos_l']):.4f},{float(rec['pos_r']):.4f},"
        f"{float(rec['vel_l']):.4f},{float(rec['vel_r']):.4f},"
        f"{int(rec['flags'])},{rec['yaw_src']},{rec['esp_state']},{int(rec['esp_fault'])}\n"
    )


def format_scan2_line(seq: int, t_mid: float, scan_period: float, ranges: list[float]) -> str:
    """Format a canonical SCAN2 wire line with midpoint timestamp and measured period."""
    scan_str = ",".join(f"{r:.3f}" if math.isfinite(r) else "inf" for r in ranges)
    return f"SCAN2,{int(seq)},{float(t_mid):.6f},{float(scan_period):.4f},{scan_str}\n"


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
        obstacle_stop_enabled: bool = True,
        dir_sign: int = 1,
        self_mask_rear_deg: float = 0.0,
        self_mask_half_deg: float = 45.0,
        self_mask_dist_m: float = 0.0,
        scan_yaw_offset_deg: float = 180.0,
        invert_scan_angles: bool = True,
        lidar_x_m: float = 0.165,
        lidar_y_m: float = 0.020,
        robot_radius_m: float = 0.255,
        face_turn_clearance_m: float = 0.10,
        face_turn_self_radius_m: float = 0.27,
        face_turn_fov_half_deg: float = 108.0,
        wheel_radius_m: float = 0.0507,
        track_width_m: float = 0.399,
        gyro_scale: float = 1.0,
        mqtt_host: str | None = None,
        mqtt_port: int = DEFAULT_MQTT_PORT,
        battery_publish_override: Callable[[dict[str, Any]], None] | None = None,
        heal_pi_enable: bool | None = None,
        heal_publish_override: Callable[[dict[str, Any]], None] | None = None,
        heal_flags: PiHealFlags | None = None,
        heal_state_path: str | os.PathLike[str] | None = None,
        offline_wav_path: str | os.PathLike[str] | None = None,
        offline_wav_sender: Any = None,
    ) -> None:
        if wheel_map not in ("m1_left", "m1_right"):
            raise ValueError(f"Unsupported wheel_map: {wheel_map}")
        if dir_sign not in (1, -1):
            raise ValueError(f"Unsupported dir_sign: {dir_sign}")
        self.port = port
        self.mock = mock
        self.host = host
        self.bridge_port = bridge_port
        self.wheel_map = wheel_map
        self._serial_factory = serial_factory
        self.require_lidar = (not mock) if require_lidar is None else require_lidar
        self.obstacle_stop_enabled = obstacle_stop_enabled
        self.dir_sign = dir_sign
        self.self_mask_rear_deg = float(self_mask_rear_deg)
        self.self_mask_half_deg = float(self_mask_half_deg)
        self.self_mask_dist_m = float(self_mask_dist_m)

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
        self.battery_telemetry: dict[str, Any] | None = None
        self.battery_rx_mono: float | None = None
        self.b_parse_errors: int = 0
        self.mqtt_host: str | None = mqtt_host
        self.mqtt_port: int = int(mqtt_port)
        self._battery_publish_override = battery_publish_override
        self._battery_publisher: BatteryMqttPublisher | None = (
            BatteryMqttPublisher(host=mqtt_host, port=mqtt_port)
            if (mqtt_host and battery_publish_override is None)
            else None
        )
        self.status_flags: int = 0
        self.esp_state: str = "IDLE"
        self.esp_fault: int = 0
        self.enc_ms: int = 0

        # Lệnh điều khiển (Soft Watchdog 0.15s -> 0.35s + CMD v2 seq/age filter cho Tailscale)
        self.target_w_l: float = 0.0
        self.target_w_r: float = 0.0
        self.last_cmd_time: float = 0.0
        self.cmd_watchdog_soft_s: float = 0.150
        self.cmd_watchdog_s: float = 0.350  # Total watchdog cutoff with soft linear taper
        self.cmd_max_age_s: float = 0.400
        self.laptop_clock = LaptopClockEstimator(window_s=10.0)
        self._last_cmd_seq: int | None = None
        self.cmd_stale_drops: int = 0
        self.cmd_oob_drops: int = 0
        self.pivot_hold_kp: float = 4.5
        self.pivot_hold_max_rad_s: float = 1.2
        self._pivot_sum_rad: float | None = None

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
        self.scan_seq: int = 0
        self.latest_scan_t_mid: float = 0.0
        self.latest_scan_period: float = 0.143
        self.lidar_port = "/dev/rplidar"
        self.lidar_enabled = os.path.exists(self.lidar_port)

        # Odometry tích phân trực tiếp trên Pi 5 theo đồng hồ cảm biến enc_ms của ESP32
        self.odom = OdomIntegrator(
            wheel_radius_m=wheel_radius_m,
            track_width_m=track_width_m,
            gyro_scale=gyro_scale,
        )
        self.esp_clock = EspClockMapper(window_s=10.0)
        self._odom_queue: deque[dict[str, Any]] = deque(maxlen=256)
        self.final_ctrl = FinalPoseController(
            wheel_radius_m=wheel_radius_m,
            track_width_m=track_width_m,
        )
        self.face_ctrl = FinalPoseController(
            wheel_radius_m=wheel_radius_m,
            track_width_m=track_width_m,
            yaw_tol_rad=math.radians(1.5),
            kp_yaw=3.6,
            min_omega_rad_s=0.65,
            max_omega_rad_s=1.45,
            timeout_s=3.0,
            max_done_yaw_rad=math.radians(5.0),
        )
        self.face_turn_max_delta_rad: float = math.radians(45.0)
        self.scan_yaw_offset_deg: float = float(scan_yaw_offset_deg)
        self.invert_scan_angles: bool = bool(invert_scan_angles)
        self.lidar_x_m: float = float(lidar_x_m)
        self.lidar_y_m: float = float(lidar_y_m)
        self.robot_radius_m: float = float(robot_radius_m)
        self.face_turn_clearance_m: float = float(face_turn_clearance_m)
        self.face_turn_self_body_radius_m: float = float(face_turn_self_radius_m)
        self.face_turn_fov_half_deg: float = float(face_turn_fov_half_deg)
        self.face_turn_stationary_vel_rad_s: float = 0.15
        self._face_start_yaw: float = 0.0
        self._event_queue: deque[str] = deque(maxlen=64)
        self._last_imu_cal_time: float | None = None
        self.imu_cal_cooldown_s: float = 10.0
        self.imu_cal_idle_hold_s: float = 2.0
        self._last_nonzero_cmd_time: float | None = None
        self._mock_seq: int = 0
        self._mock_enc_ms: int = 0

        self._lock = threading.Lock()
        self._serial_write_lock = threading.Lock()

        # Phase P0/P1 Self-Healing telemetry & Tier-1 FSM (all flags default OFF -> zero new bytes)
        def _env_bool(name: str) -> bool:
            return os.getenv(name, "false").strip().lower() in ("1", "true", "yes")

        env_heal = _env_bool("ADAM_HEAL_PI_ENABLE")
        self.heal_pi_enable: bool = env_heal if heal_pi_enable is None else bool(heal_pi_enable)
        self._pi_boot_id: str = read_system_boot_id()
        self._estop_origin = EstopOriginTracker()
        self._power_monitor = PowerMonitor()
        self._latest_power_raw: dict[str, Any] = {
            "throttled_hex": None,
            "undervoltage_now": None,
            "undervoltage_occurred": None,
        }
        self._power_thread: threading.Thread | None = None
        self._power_stop_event = threading.Event()
        self._heal_seq: int = 0
        self._last_heal_emit_time: float = -1e9
        self._last_heal_sig: tuple[Any, ...] | None = None
        self._heal_tcp_queue: deque[str] = deque(maxlen=16)
        self._heal_publish_override = heal_publish_override
        self._heal_publisher: HealMqttPublisher | None = (
            HealMqttPublisher(host=mqtt_host, port=mqtt_port)
            if (self.heal_pi_enable and mqtt_host and heal_publish_override is None)
            else None
        )
        self._tcp_client_connected: bool = False
        self._tcp_ever_connected: bool = False
        self._tcp_disconnected_since: float | None = time.monotonic()
        self._standstill_since: float | None = time.monotonic()
        self._lidar_reopen_requested = threading.Event()
        self._lidar_fresh_since: float | None = None
        self._offline_wav_path: str = (
            str(offline_wav_path)
            if offline_wav_path is not None
            else os.getenv("ADAM_HEAL_OFFLINE_WAV_PATH", "").strip()
        )
        self._offline_wav_sender: Any = offline_wav_sender
        self._offline_wav_inflight = threading.Lock()
        self._offline_wav_sent_count: int = 0
        self._offline_wav_active_work_at_drop: bool = False
        self._was_tcp_connected_prev: bool = False
        if self.heal_pi_enable:
            eff_flags = heal_flags if heal_flags is not None else PiHealFlags(
                pi_enable=True,
                split_reset=_env_bool("ADAM_HEAL_SPLIT_RESET"),
                block_raw_clear=_env_bool("ADAM_HEAL_BLOCK_RAW_CLEAR"),
                autoclear_soft=_env_bool("ADAM_HEAL_PI_AUTOCLEAR_SOFT"),
                standalone_release=_env_bool("ADAM_HEAL_PI_STANDALONE_RELEASE"),
                allow_ambiguous=_env_bool("ADAM_HEAL_AMBIGUOUS"),
                power_hard=_env_bool("ADAM_HEAL_POWER_HARD"),
                lidar_recover=_env_bool("ADAM_HEAL_LIDAR_RECOVER"),
                linkloss_hold=_env_bool("ADAM_HEAL_LINKLOSS_HOLD"),
                final_linkloss_abort=_env_bool("ADAM_HEAL_FINAL_LINKLOSS_ABORT"),
            )
            state_path = heal_state_path or os.getenv("ADAM_HEAL_STATE_PATH", "/var/lib/adam/heal_state.json")
            self._heal_fsm: PiHealFSM | None = PiHealFSM(
                boot_id=self._pi_boot_id,
                flags=eff_flags,
                store=BreakerStore(state_path),
            )
        else:
            self._heal_fsm = None

    def _next_req_id(self) -> int:
        self.req_id = (self.req_id % 2147483647) + 1
        return self.req_id

    def _effective_m1_is_left(self) -> bool:
        # Rotating vehicle forward frame 180 deg (dir_sign == -1) flips both sign AND left/right wheels
        return (self.wheel_map == "m1_left") ^ (self.dir_sign == -1)

    def _map_lr_to_m1_m2(self, wl: float, wr: float) -> tuple[float, float]:
        if self._effective_m1_is_left():
            return wl, wr
        return wr, wl

    def _map_m1_m2_to_lr(self, m1: float, m2: float) -> tuple[float, float]:
        if self._effective_m1_is_left():
            return m1, m2
        return m2, m1

    def _map_counts_m1_m2_to_lr(self, c1: int, c2: int) -> tuple[int, int]:
        if self._effective_m1_is_left():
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
        # Bật $T ngay (không gửi STATUS 2KB song song vì sẽ làm tràn hàng đợi TX khi $T chạy 50Hz)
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

    def maybe_calibrate_imu(self, now: float | None = None) -> bool:
        """Gửi IMU_CALIBRATE khi IMU chưa hợp lệ, CHỈ KHI ESP IDLE và xe đứng yên (tối đa 1 lần / 10s)."""
        if self.mock or self.serial_conn is None:
            return False
        if now is None:
            now = time.time()
        should_send = False
        with self._lock:
            imu_valid = bool(self.status_flags & IMU_VALID_FLAG)
            stationary = (
                abs(self.vel_l_rad_s) < 0.02
                and abs(self.vel_r_rad_s) < 0.02
                and abs(self.target_w_l) < 1e-4
                and abs(self.target_w_r) < 1e-4
            )
            cooldown_ok = (
                self._last_imu_cal_time is None
                or (now - self._last_imu_cal_time) >= self.imu_cal_cooldown_s
            )
            cmd_idle_ok = (
                self._last_nonzero_cmd_time is None
                or (now - self._last_nonzero_cmd_time) >= self.imu_cal_idle_hold_s
            )
            if (
                self.esp_ready
                and not imu_valid
                and self.esp_state == "IDLE"
                and self.esp_fault == 0
                and stationary
                and cmd_idle_ok
                and cooldown_ok
            ):
                self._last_imu_cal_time = now
                should_send = True
        if should_send:
            return self._send_raw_cmd("IMU_CALIBRATE")
        return False

    def build_vel_line(self, req_id: int, wl: float, wr: float) -> bytes:
        if not (math.isfinite(wl) and math.isfinite(wr)):
            wl, wr = 0.0, 0.0
        s = float(self.dir_sign)
        w1, w2 = self._map_lr_to_m1_m2(wl * s, wr * s)
        body = f"{req_id} VEL {w1:.4f} {w2:.4f}"
        crc = crc16_ccitt(body.encode("ascii"))
        return f"{body} {crc}\n".encode("ascii")

    def build_vel_packet(self, wl: float, wr: float) -> bytes:
        return self.build_vel_line(self._next_req_id(), wl, wr)

    def _update_wheel_state_locked(self, raw_c1: int, raw_c2: int, rpm1: float, rpm2: float) -> None:
        c_l, c_r = self._map_counts_m1_m2_to_lr(raw_c1, raw_c2)
        rpm_l, rpm_r = self._map_m1_m2_to_lr(rpm1, rpm2)
        c_l *= self.dir_sign
        c_r *= self.dir_sign
        rpm_l *= self.dir_sign
        rpm_r *= self.dir_sign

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
                self.odom.reset_tracking()
                self.esp_clock.reset()
                self._pivot_sum_rad = None
                self._last_imu_cal_time = None
            self.boot_id = new_boot
        self._send_init_handshake(now)

    def parse_t_packet(self, line: str, rx_time: float | None = None) -> bool:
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

        rx_wall = time.time() if rx_time is None else float(rx_time)
        with self._lock:
            t_pi = self.esp_clock.map_enc_ms(enc_ms, rx_wall)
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
            cmd_zero = abs(self.target_w_l) < 1e-4 and abs(self.target_w_r) < 1e-4
            odom_snap = self.odom.step(
                seq=seq,
                enc_ms=enc_ms,
                pos_l_rad=self.pos_l_rad,
                pos_r_rad=self.pos_r_rad,
                vel_l_rad_s=self.vel_l_rad_s,
                vel_r_rad_s=self.vel_r_rad_s,
                gz_rad_s=gz,
                imu_valid=imu_valid,
                cmd_zero=cmd_zero,
            )
            self._odom_queue.append(
                {
                    "seq": seq,
                    "t_pi": t_pi,
                    "x": odom_snap["x"],
                    "y": odom_snap["y"],
                    "yaw": odom_snap["yaw"],
                    "vx": odom_snap["vx"],
                    "wz": odom_snap["wz"],
                    "pos_l": self.pos_l_rad,
                    "pos_r": self.pos_r_rad,
                    "vel_l": self.vel_l_rad_s,
                    "vel_r": self.vel_r_rad_s,
                    "flags": self.status_flags,
                    "yaw_src": odom_snap["yaw_src"],
                    "esp_state": self.esp_state,
                    "esp_fault": self.esp_fault,
                }
            )
        return True

    def parse_telemetry_packet(self, line: str) -> bool:
        return self.parse_t_packet(line)

    def parse_b_packet(self, line: str, rx_time: float | None = None) -> bool:
        """Parse compact 1Hz $B battery telemetry packet from ESP32."""
        line = line.strip()
        if not line.startswith("$B,"):
            return False

        last_comma = line.rfind(",")
        if last_comma == -1:
            self.b_parse_errors += 1
            return False

        payload_bytes = line[:last_comma].encode("ascii", errors="ignore")
        crc_str = line[last_comma + 1 :]
        try:
            received_crc = int(crc_str, 16)
        except ValueError:
            self.b_parse_errors += 1
            return False

        if crc16_ccitt(payload_bytes) != received_crc:
            self.b_parse_errors += 1
            return False

        parts = line[:last_comma].split(",")
        # $B,seq,boot,v_mv,pct_x10,target_x10,warn,state,flags,adc_status,adc_mv,age_ms
        if len(parts) != 12:
            self.b_parse_errors += 1
            return False

        try:
            seq = int(parts[1])
            boot = str(parts[2]).strip()
            v_mv = int(parts[3])
            pct_x10 = int(parts[4])
            _target_x10 = int(parts[5])
            warn = int(parts[6])
            state_code = int(parts[7])
            flags = int(parts[8])
            _adc_status = int(parts[9])
            _adc_mv = int(parts[10])
            age_ms = max(0, int(parts[11]))
        except ValueError:
            self.b_parse_errors += 1
            return False

        if not boot or warn not in (0, 1, 2):
            self.b_parse_errors += 1
            return False

        valid = bool(flags & 0x01) and v_mv >= 0
        pct_known = valid and bool(flags & 0x02) and pct_x10 >= 0
        chg_hw_present = bool(flags & 0x04)
        chg_det_level = bool(flags & 0x08)
        chg_state_code = (flags >> 4) & 0x03
        chg_basis_code = (flags >> 6) & 0x03

        if not valid:
            charging: bool | None = None
            charging_source = "none"
            charging_basis: str | None = None
        elif chg_hw_present:
            charging = chg_det_level
            charging_source = "chg_det"
            charging_basis = None
        else:
            charging = BATTERY_CHARGE_STATES.get(chg_state_code)
            charging_source = "heuristic"
            charging_basis = BATTERY_CHARGE_BASES.get(chg_basis_code)

        percent = max(0, min(100, int(round(pct_x10 / 10.0)))) if pct_known else None
        voltage_v = round(v_mv / 1000.0, 3) if valid else None
        percent_state = BATTERY_PERCENT_STATES.get(state_code, "unknown") if valid else "unknown"

        msg = {
            "type": "battery",
            "v": 1,
            "seq": seq,
            "boot": boot,
            "status": "ok" if valid else "unknown",
            "percent": percent,
            "percent_state": percent_state,
            "voltage_v": voltage_v,
            "warning": warn if valid else 0,
            "charging": charging,
            "charging_source": charging_source,
            "charging_basis": charging_basis,
            "age_ms": age_ms,
        }

        rx_mono = time.monotonic() if rx_time is None else float(rx_time)
        with self._lock:
            self.v_bat_mv = v_mv if valid else -1
            self.battery_telemetry = msg
            self.battery_rx_mono = rx_mono

        if self._battery_publish_override is not None:
            try:
                self._battery_publish_override(dict(msg))
            except Exception:
                pass
        elif self._battery_publisher is not None:
            self._battery_publisher.publish_nowait(msg)
        return True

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
        if s.startswith("$B,"):
            return self.parse_b_packet(s)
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

    def _face_turn_lidar_blocked_locked(self, now: float) -> tuple[bool, str]:
        """Check LiDAR freshness and axle-centered footprint clearance for pure in-place FACE_TURN.

        Uses the exact same angle transform (`scan_yaw_offset_deg`, `invert_scan_angles`) and
        LiDAR mount offset (`lidar_x_m`, `lidar_y_m`) as `adam_spine_bridge.py`.
        Rays outside `±face_turn_fov_half_deg` (default ±108 deg) are occluded by the rear robot
        body on hardware and are skipped; this residual rear blind zone is acceptable because
        FACE_TURN is a slow pure in-place pivot around the near-circular axle footprint.
        """
        if not self.mock:
            if self.last_scan_time is None or (now - self.last_scan_time) > self.lidar_stale_timeout_s:
                return True, "lidar_stale"
        min_clearance_r = self.robot_radius_m + self.face_turn_clearance_m
        for raw_deg, r in enumerate(self.latest_scan_ranges):
            if not math.isfinite(r) or r <= 0.10:
                continue
            ros_signed_deg, x_base, y_base = raw_lidar_bin_to_base_xy(
                raw_deg,
                r,
                yaw_offset_deg=self.scan_yaw_offset_deg,
                invert_angles=self.invert_scan_angles,
                lidar_x_m=self.lidar_x_m,
                lidar_y_m=self.lidar_y_m,
            )
            if abs(ros_signed_deg) > self.face_turn_fov_half_deg:
                continue
            r_c = math.hypot(x_base, y_base)
            if r_c <= self.face_turn_self_body_radius_m:
                continue
            if r_c <= min_clearance_r:
                return True, "lidar_obstacle"
        return False, ""

    def _cancel_face_ctrl_locked(self, reason: str) -> None:
        if not self.face_ctrl.active:
            return
        _, yaw_err_deg = self.face_ctrl.current_error(self.odom.x, self.odom.y, self.odom.yaw)
        actual_delta = _normalize_angle(self.odom.yaw - self._face_start_yaw)
        seq = self.face_ctrl.cancel()
        if seq is not None:
            self._event_queue.append(format_face_fail_line(seq, reason, actual_delta, yaw_err_deg))

    def _on_tcp_client_disconnected(self) -> None:
        with self._lock:
            was_active = self.final_ctrl.active or self.face_ctrl.active
            self._cancel_face_ctrl_locked("link_lost")
            if self.final_ctrl.active:
                dist, yaw_err_deg = self.final_ctrl.current_error(
                    self.odom.x, self.odom.y, self.odom.yaw
                )
                seq = self.final_ctrl.cancel()
                if seq is not None:
                    self._event_queue.append(
                        format_final_fail_line(seq, "link_lost", dist, yaw_err_deg)
                    )
            if (
                was_active
                and self._heal_fsm is not None
                and self._heal_fsm.flags.final_linkloss_abort
            ):
                self._heal_fsm.final_status_label = "ABORTED_LINK_LOSS"
                self.target_w_l = 0.0
                self.target_w_r = 0.0
                self._last_heal_emit_time = -1e9

    def trigger_estop(self, now: float | None = None) -> None:
        """Kích hoạt dừng khẩn cấp tức thời (chốt manual_estop cho tới khi nhận RESET)."""
        send_bang = False
        with self._lock:
            self.manual_estop = True
            self._estop_origin.on_estop("human_legacy", now=now)
            self.target_w_l = 0.0
            self.target_w_r = 0.0
            self._clear_since = None
            if self.final_ctrl.active:
                dist, yaw_err_deg = self.final_ctrl.current_error(self.odom.x, self.odom.y, self.odom.yaw)
                seq = self.final_ctrl.cancel()
                if seq is not None:
                    self._event_queue.append(format_final_fail_line(seq, "estop", dist, yaw_err_deg))
            self._cancel_face_ctrl_locked("estop")
            if not self.emergency_stop:
                self.emergency_stop = True
                send_bang = True
        if send_bang:
            self._write_serial(b"!")

    def _is_p1_act_enabled(self) -> bool:
        if self._heal_fsm is None:
            return False
        f = self._heal_fsm.flags
        return any(
            [
                f.split_reset,
                f.autoclear_soft,
                f.standalone_release,
                f.allow_ambiguous,
                f.power_hard,
                f.lidar_recover,
                f.linkloss_hold,
                f.final_linkloss_abort,
            ]
        )

    def step_heal_fsm(self, now: float, dt: float) -> bool:
        """Advance Tier-1 PiHealFSM (standstill, fault notify, local SOFT auto-clear, probation).

        Returns True iff a local `CLEAR` command was sent to ESP32.
        """
        if self._heal_fsm is None:
            return False
        now_mono = float(now) if now < 1e8 else time.monotonic()
        send_clear = False
        with self._lock:
            moving_meas = abs(self.vel_l_rad_s) > 0.02 or abs(self.vel_r_rad_s) > 0.02
            if moving_meas:
                self._standstill_since = None
            elif self._standstill_since is None:
                self._standstill_since = now_mono
            standstill_s = self._standstill_duration_s(now_mono)

            self._heal_fsm.on_esp_fault(self.esp_fault, lidar_front_m=self.min_laser_dist_m if self.lidar_enabled else None)

            moving_cmd = abs(self.target_w_l) > 0.02 or abs(self.target_w_r) > 0.02
            v_lin = 0.5 * (self.vel_l_rad_s + self.vel_r_rad_s) * WHEEL_RADIUS_M
            w_ang = (self.vel_r_rad_s - self.vel_l_rad_s) * WHEEL_RADIUS_M / WHEEL_SEPARATION_M
            self._heal_fsm.step_timers(
                moving_cmd=moving_cmd,
                d_dist_m=abs(v_lin * max(0.0, dt)),
                d_yaw_rad=abs(w_ang * max(0.0, dt)),
                standstill_s=standstill_s,
            )

            # Phase P3 link-loss handling (FINAL/FACE abort > 1.0s, HOLD_NO_SUPERVISOR > 3.0s)
            if self._tcp_client_connected:
                self._tcp_ever_connected = True
                self._was_tcp_connected_prev = True
                self._offline_wav_sent_count = 0
                self._offline_wav_active_work_at_drop = False
            elif self._was_tcp_connected_prev:
                self._was_tcp_connected_prev = False
                wall_now = float(self._heal_fsm._wall_clock())
                recent_motion = (
                    self._heal_fsm.had_motion_ts > 0.0
                    and (wall_now - self._heal_fsm.had_motion_ts) <= 60.0
                )
                self._offline_wav_active_work_at_drop = bool(
                    self._heal_fsm.lease_active
                    or recent_motion
                    or self.final_ctrl.active
                    or self.face_ctrl.active
                )

            lost_s = (
                max(0.0, now_mono - self._tcp_disconnected_since)
                if (not self._tcp_client_connected and self._tcp_disconnected_since is not None)
                else 0.0
            )
            link_ev = self._heal_fsm.step_link_health(
                laptop_connected=self._tcp_client_connected,
                laptop_lost_s=lost_s,
                final_or_face_active=self.final_ctrl.active or self.face_ctrl.active,
                now=now_mono,
            )
            trigger_offline_wav = (
                bool(link_ev.get("trigger_offline_wav"))
                and self._tcp_ever_connected
                and self._offline_wav_active_work_at_drop
            )
            abort_final_linkloss = bool(link_ev.get("abort_final_and_face"))
            if abort_final_linkloss:
                if self.final_ctrl.active:
                    dist, yaw_err_deg = self.final_ctrl.current_error(self.odom.x, self.odom.y, self.odom.yaw)
                    seq = self.final_ctrl.cancel()
                    if seq is not None:
                        self._event_queue.append(format_final_fail_line(seq, "link_loss", dist, yaw_err_deg))
                self._cancel_face_ctrl_locked("link_loss")
                self.target_w_l = 0.0
                self.target_w_r = 0.0

            # Local SOFT auto-clear: immediate in standalone_release, else after 3.0s supervisor wait
            f = self._heal_fsm.flags
            lidar_action: str | None = None
            if f.lidar_recover:
                if self.lidar_down:
                    self._lidar_fresh_since = None
                    fresh_s = 0.0
                else:
                    if self._lidar_fresh_since is None:
                        self._lidar_fresh_since = float(now)
                    fresh_s = max(0.0, float(now) - self._lidar_fresh_since)
                l_state, lidar_action = self._heal_fsm.lidar_ladder.step(
                    lidar_down=self.lidar_down,
                    lidar_fresh_s=fresh_s,
                )
                if l_state == "HW_FAIL" and self._heal_fsm.breakers.state("lidar:hw_fail") != "OPEN":
                    self._heal_fsm.breakers.record_fault("lidar:hw_fail", "HARD", why="lidar_ladder_exhausted")
                    self._heal_fsm.heal_state = "HARD_STOP"
                    self._heal_fsm.mark_dirty()

            if (
                f.autoclear_soft
                and self.esp_fault != 0
                and self._heal_fsm.active_fault_class == "SOFT"
                and not self.manual_estop
                and not self._heal_fsm.recovering_interlock
                and self._heal_fsm._fault_since_mono is not None
            ):
                wait_s = 0.0 if (f.standalone_release or not self._tcp_client_connected) else 3.0
                fsm_now = float(self._heal_fsm._clock())
                if (fsm_now - self._heal_fsm._fault_since_mono) >= wait_s:
                    ok_c, code_c = self._heal_fsm.try_clear(
                        origin="pi_local",
                        epoch=self._heal_fsm.recovery_epoch,
                        manual_estop=self.manual_estop,
                        serial_alive=self.serial_conn is not None,
                        standstill_s=standstill_s,
                        final_or_face_active=self.final_ctrl.active or self.face_ctrl.active,
                    )
                    if ok_c and code_c == "OK":
                        send_clear = True
        if abort_final_linkloss:
            self._write_serial(b"!")
        if trigger_offline_wav:
            self._trigger_offline_wav_async(now_mono)
        if lidar_action == "reopen":
            self._lidar_reopen_requested.set()
        elif lidar_action == "usb_reset":
            self._trigger_lidar_usb_reset_async()
        if send_clear:
            self._send_raw_cmd("CLEAR")
        return send_clear

    def _trigger_offline_wav_async(self, now_mono: float | None = None) -> None:
        """Send pre-recorded Vietnamese link-loss WAV to local Audio_service via Mosquitto (non-blocking)."""
        if not self._offline_wav_path:
            return
        if not self._offline_wav_inflight.acquire(blocking=False):
            return

        def _worker() -> None:
            try:
                if self._offline_wav_sender is not None:
                    self._offline_wav_sender.send_wav_file(self._offline_wav_path)
                    return
                try:
                    import paho.mqtt.client as mqtt  # type: ignore
                except Exception as exc:
                    print(f"[adam_spine] offline wav paho-mqtt unavailable: {exc}", file=sys.stderr)
                    return
                try:
                    from offline_wav_alert import AUDIO_ACK_TOPIC, OfflineWavAlertSender
                except ImportError:
                    from .offline_wav_alert import AUDIO_ACK_TOPIC, OfflineWavAlertSender

                if hasattr(mqtt, "CallbackAPIVersion"):
                    client = mqtt.Client(
                        mqtt.CallbackAPIVersion.VERSION2,
                        client_id="adam_spine_offline_wav",
                    )
                else:
                    client = mqtt.Client(client_id="adam_spine_offline_wav")
                sender = OfflineWavAlertSender(
                    lambda topic, payload: getattr(client.publish(topic, payload=payload, qos=1), "rc", 1) == 0
                )
                client.on_message = lambda _c, _u, msg: sender.on_ack_message(msg.payload)
                client.connect("127.0.0.1", int(self.mqtt_port), keepalive=15)
                client.subscribe(AUDIO_ACK_TOPIC, qos=1)
                client.loop_start()
                try:
                    ok_s, code_s, _ = sender.send_wav_file(self._offline_wav_path)
                    if not ok_s:
                        print(f"[adam_spine] offline wav alert not queued: {code_s}", file=sys.stderr)
                finally:
                    client.loop_stop()
                    client.disconnect()
            except Exception as exc:
                print(f"[adam_spine] offline wav alert failed: {exc}", file=sys.stderr)
            finally:
                self._offline_wav_inflight.release()

        threading.Thread(target=_worker, name="adam-offline-wav", daemon=True).start()

    def _trigger_lidar_usb_reset_async(self) -> None:
        """Run restricted sudoers USB unbind/bind outside real-time lock; fail-soft if unavailable."""
        lidar_bp = os.getenv("ADAM_LIDAR_BY_PATH", "").strip()
        esp_bp = os.getenv("ADAM_ESP32_BY_PATH", "").strip()
        if not verify_distinct_usb_path(lidar_bp, esp_bp):
            return

        def _worker() -> None:
            import subprocess
            try:
                subprocess.run(
                    ["sudo", "-n", "/usr/local/sbin/adam-lidar-usb-reset", lidar_bp],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5.0,
                    check=False,
                )
            except Exception:
                pass
            self._lidar_reopen_requested.set()

        threading.Thread(target=_worker, name="adam-lidar-usb-reset", daemon=True).start()

    def flush_heal_store(self, *, force: bool = False, clean_shutdown: bool = False) -> bool:
        """Persist dirty breaker state strictly OUTSIDE self._lock so fsync never stalls 50 Hz or ESTOP."""
        if self._heal_fsm is None or self._heal_fsm._store is None:
            return True
        with self._lock:
            snap = self._heal_fsm.pop_persist_snapshot(force=force, clean_shutdown=clean_shutdown)
            store = self._heal_fsm._store
        if snap is None:
            return True
        ok, err = store.save(snap)
        with self._lock:
            if self._heal_fsm is not None:
                self._heal_fsm.apply_persist_result(ok, err)
        return ok

    def _standstill_duration_s(self, now_mono: float) -> float:
        if self._standstill_since is None:
            return 0.0
        return max(0.0, now_mono - self._standstill_since)

    def _enqueue_heal_ack(self, cmd_id: str, ok: bool, code: str, epoch: str) -> None:
        if self.heal_pi_enable and cmd_id:
            with self._lock:
                self._heal_tcp_queue.append(format_heal_ack_tcp_line(cmd_id, ok, code, epoch))

    def reset_estop(self, now: float | None = None, cmd_id: str | None = None, operator: str = "") -> bool:
        """Mở chốt manual_estop tường minh (xóa fault MCU nếu có & chỉ mở emergency_stop nếu LiDAR đang an toàn)."""
        if now is None:
            now = time.time()
        now_mono = float(now) if now < 1e8 else time.monotonic()
        need_clear = False
        ack_info: tuple[bool, str, str] | None = None
        with self._lock:
            self.manual_estop = False
            self._estop_origin.on_reset_estop()
            self._clear_since = None
            has_fault = (self.esp_fault != 0 or self.esp_state == "FAULT") and (self.serial_conn is not None)
            if self._heal_fsm is not None and self._heal_fsm.flags.split_reset:
                if has_fault:
                    ok_clr, code_clr = self._heal_fsm.try_clear(
                        origin="human",
                        epoch=self._heal_fsm.recovery_epoch,
                        manual_estop=False,
                        serial_alive=self.serial_conn is not None,
                        standstill_s=self._standstill_duration_s(now_mono),
                        final_or_face_active=self.final_ctrl.active or self.face_ctrl.active,
                    )
                    need_clear = ok_clr
                    ack_info = (ok_clr, code_clr, self._heal_fsm.recovery_epoch)
                else:
                    ack_info = (True, "OK", self._heal_fsm.recovery_epoch)
            else:
                need_clear = has_fault
                if self._heal_fsm is not None:
                    self._heal_fsm.on_human_reset()
                    ack_info = (True, "OK", self._heal_fsm.recovery_epoch)
            lidar_safe = (not self.lidar_down) and (
                (not self.obstacle_stop_enabled) or (self.min_laser_dist_m > self.safety_reflex_release_m)
            )
            if lidar_safe:
                self.emergency_stop = False
            ok = not self.emergency_stop
        if need_clear:
            self._send_raw_cmd("CLEAR")
        if cmd_id and ack_info is not None:
            self._enqueue_heal_ack(cmd_id, ack_info[0], ack_info[1], ack_info[2])
        return ok

    def is_self_occluded_ray(self, angle_deg: float, dist_m: float) -> bool:
        """Ignore fixed superstructure (camera stand/tablet) behind LiDAR for reflex check."""
        if self.self_mask_dist_m <= 0.0 or dist_m > self.self_mask_dist_m:
            return False
        diff = ((float(angle_deg) - self.self_mask_rear_deg + 180.0) % 360.0) - 180.0
        return abs(diff) <= self.self_mask_half_deg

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
            if not self.obstacle_stop_enabled:
                self._clear_since = None
                if self.emergency_stop and not self.manual_estop and not self.lidar_down:
                    self.emergency_stop = False
            elif min_dist_m < self.safety_reflex_limit_m:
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
                lidar = None
                try:
                    lidar = RPLidar(self.lidar_port, baudrate=115200, timeout=3)
                    try:
                        lidar.stop()
                    except Exception:
                        pass
                    time.sleep(0.1)
                    lidar.clean_input()
                    time.sleep(0.1)
                    print("[adam_spine] RPLiDAR initialized successfully.")
                    self._lidar_reopen_requested.clear()

                    prev_scan_end: float | None = None
                    for scan in lidar.iter_scans(max_buf_meas=4000):
                        if not self.running:
                            break
                        if self._lidar_reopen_requested.is_set():
                            self._lidar_reopen_requested.clear()
                            break
                        t_end = time.time()
                        if prev_scan_end is not None:
                            period = t_end - prev_scan_end
                            if not (0.08 <= period <= 0.30):
                                period = 0.143
                        else:
                            period = 0.143
                        prev_scan_end = t_end
                        t_mid = t_end - 0.5 * period

                        bins = [float("inf")] * 360
                        valid_dists = []
                        for _, angle, dist_mm in scan:
                            if dist_mm > 100:
                                dist_m = dist_mm / 1000.0
                                idx = int(round(angle)) % 360
                                bins[idx] = dist_m
                                if not self.is_self_occluded_ray(angle, dist_m):
                                    valid_dists.append(dist_m)

                        with self._lock:
                            self.latest_scan_ranges = bins
                            self.scan_seq += 1
                            self.latest_scan_t_mid = t_mid
                            self.latest_scan_period = period
                        min_d = min(valid_dists) if valid_dists else 99.0
                        self.update_reflex(min_d, t_end)
                except Exception as e:
                    if self.running:
                        print(f"[adam_spine] RPLiDAR error: {e}. Fail-safe LIDAR_DOWN active, retrying in 2s...")
                        if self.require_lidar:
                            self.check_lidar_health(time.time())
                        time.sleep(2.0)
                finally:
                    if lidar is not None:
                        for fn in (lidar.stop, lidar.stop_motor, lidar.disconnect):
                            try:
                                fn()
                            except Exception:
                                pass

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
            if abs(wl) >= 1e-4 or abs(wr) >= 1e-4:
                self._last_nonzero_cmd_time = now
            self.target_w_l = wl
            self.target_w_r = wr
            self.last_cmd_time = now

    def _apply_pivot_hold_locked(self, wl: float, wr: float) -> tuple[float, float]:
        """Keep (pos_l + pos_r) constant during pure in-place rotation so chassis center never walks."""
        if abs(wl) < 1e-4 and abs(wr) < 1e-4:
            self._pivot_sum_rad = None
            return 0.0, 0.0
        # Pure in-place rotation: equal and opposite wheel velocity command (v_cmd == 0, omega_cmd != 0)
        if abs(wl + wr) < 1e-3 and abs(wl - wr) > 1e-3:
            cur_sum = self.pos_l_rad + self.pos_r_rad
            if self._pivot_sum_rad is None:
                self._pivot_sum_rad = cur_sum
            err_sum = cur_sum - self._pivot_sum_rad
            w_sync = -max(
                -self.pivot_hold_max_rad_s,
                min(self.pivot_hold_max_rad_s, self.pivot_hold_kp * err_sum),
            )
            out_l = wl + w_sync
            out_r = wr + w_sync
            return out_l, out_r
        # Any translational command releases the pivot anchor
        self._pivot_sum_rad = None
        return wl, wr

    def resolve_command(self, now: float | None = None) -> tuple[float, float]:
        if now is None:
            now = time.time()
        if self.require_lidar:
            self.check_lidar_health(now)
        with self._lock:
            interlock_reason: str | None = None
            if self.manual_estop:
                interlock_reason = "estop"
            elif self.lidar_down:
                interlock_reason = "lidar_down"
            elif self.emergency_stop:
                interlock_reason = "obstacle"
            elif self.esp_fault != 0:
                interlock_reason = "fault"
            elif self.require_zero_cmd_after_boot:
                interlock_reason = "boot_interlock"
            elif self._heal_fsm is not None and self._is_p1_act_enabled():
                blocked, heal_reason = self._heal_fsm.should_block_motion()
                if blocked:
                    interlock_reason = heal_reason or "heal_hold"

            if interlock_reason is not None:
                if self.final_ctrl.active:
                    dist, yaw_err_deg = self.final_ctrl.current_error(
                        self.odom.x, self.odom.y, self.odom.yaw
                    )
                    seq = self.final_ctrl.cancel()
                    if seq is not None:
                        self._event_queue.append(
                            format_final_fail_line(seq, interlock_reason, dist, yaw_err_deg)
                        )
                self._cancel_face_ctrl_locked(interlock_reason)
                return 0.0, 0.0

            if self.final_ctrl.active:
                wl, wr, ev, info = self.final_ctrl.step(self.odom.x, self.odom.y, self.odom.yaw, now)
                if ev == "DONE":
                    self._event_queue.append(
                        format_final_done_line(
                            info["seq"],
                            info["x_err"],
                            info["y_err"],
                            info["yaw_err_deg"],
                            info["elapsed_s"],
                            yaw_src=self.odom.yaw_src,
                        )
                    )
                elif ev == "FAIL":
                    self._event_queue.append(
                        format_final_fail_line(
                            info["seq"],
                            info["reason"],
                            info["dist_m"],
                            info["yaw_err_deg"],
                        )
                    )
                if abs(wl) >= 1e-4 or abs(wr) >= 1e-4:
                    self._last_nonzero_cmd_time = now
                return self._apply_pivot_hold_locked(wl, wr)

            if self.face_ctrl.active:
                lidar_blocked, lidar_reason = self._face_turn_lidar_blocked_locked(now)
                if lidar_blocked:
                    self._cancel_face_ctrl_locked(lidar_reason)
                    return 0.0, 0.0
                wl, wr, ev, info = self.face_ctrl.step(self.odom.x, self.odom.y, self.odom.yaw, now)
                actual_delta = _normalize_angle(self.odom.yaw - self._face_start_yaw)
                if ev == "DONE":
                    self._event_queue.append(
                        format_face_done_line(
                            info["seq"],
                            actual_delta,
                            info["yaw_err_deg"],
                            info["elapsed_s"],
                            yaw_src=self.odom.yaw_src,
                        )
                    )
                elif ev == "FAIL":
                    self._event_queue.append(
                        format_face_fail_line(
                            info["seq"],
                            info["reason"],
                            actual_delta,
                            info["yaw_err_deg"],
                        )
                    )
                if abs(wl) >= 1e-4 or abs(wr) >= 1e-4:
                    self._last_nonzero_cmd_time = now
                return self._apply_pivot_hold_locked(wl, wr)

            dt_cmd = now - self.last_cmd_time
            if dt_cmd >= self.cmd_watchdog_s:
                return 0.0, 0.0
            if dt_cmd > self.cmd_watchdog_soft_s and self.cmd_watchdog_s > self.cmd_watchdog_soft_s:
                scale = (self.cmd_watchdog_s - dt_cmd) / (self.cmd_watchdog_s - self.cmd_watchdog_soft_s)
                scale = max(0.0, min(1.0, scale))
                return self._apply_pivot_hold_locked(self.target_w_l * scale, self.target_w_r * scale)
            return self._apply_pivot_hold_locked(self.target_w_l, self.target_w_r)

    def get_telemetry_dict(self) -> dict[str, Any]:
        now_mono = time.monotonic()
        with self._lock:
            v_bat_mv = self.v_bat_mv
            if self.battery_rx_mono is None or (now_mono - self.battery_rx_mono) > 5.0:
                v_bat_mv = -1
            return {
                "pos_l_rad": self.pos_l_rad,
                "pos_r_rad": self.pos_r_rad,
                "vel_l_rad_s": self.vel_l_rad_s,
                "vel_r_rad_s": self.vel_r_rad_s,
                "gyro_z_rad_s": self.gyro_z,
                "v_bat_mv": v_bat_mv,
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
                self._mock_seq += 1
                self._mock_enc_ms = (self._mock_enc_ms + max(1, int(round(dt * 1000.0)))) & 0xFFFFFFFF
                odom_snap = self.odom.step(
                    seq=self._mock_seq,
                    enc_ms=self._mock_enc_ms,
                    pos_l_rad=self.pos_l_rad,
                    pos_r_rad=self.pos_r_rad,
                    vel_l_rad_s=self.vel_l_rad_s,
                    vel_r_rad_s=self.vel_r_rad_s,
                    gz_rad_s=self.gyro_z,
                    imu_valid=bool(self.status_flags & IMU_VALID_FLAG),
                    cmd_zero=(abs(wl) < 1e-4 and abs(wr) < 1e-4),
                )
                self._odom_queue.append(
                    {
                        "seq": self._mock_seq,
                        "t_pi": now,
                        "x": odom_snap["x"],
                        "y": odom_snap["y"],
                        "yaw": odom_snap["yaw"],
                        "vx": odom_snap["vx"],
                        "wz": odom_snap["wz"],
                        "pos_l": self.pos_l_rad,
                        "pos_r": self.pos_r_rad,
                        "vel_l": self.vel_l_rad_s,
                        "vel_r": self.vel_r_rad_s,
                        "flags": self.status_flags,
                        "yaw_src": odom_snap["yaw_src"],
                        "esp_state": self.esp_state,
                        "esp_fault": self.esp_fault,
                    }
                )
            return

        if self.serial_conn is None:
            if now - self.last_reconnect_attempt >= 1.0:
                self.last_reconnect_attempt = now
                self.connect_serial(now)
            return

        # Gửi lại TELEM 1 mỗi 1.0s nếu chưa nhận được xác nhận hoặc gói $T
        self.maybe_retry_telem(now)

        # Tự động hiệu chuẩn IMU khi đứng yên IDLE và IMU_VALID=0 (rate-limit 10s)
        self.maybe_calibrate_imu(now)

        # Ở chế độ compact ($T đang chảy 50Hz), KHÔNG hỏi STATUS định kỳ vì gói JSON ~2KB
        # mất >85ms truyền ở 230400 baud sẽ làm rớt gói $T trên TX queue của ESP32.
        with self._lock:
            ready = self.esp_ready
            has_t = self.last_t_seq is not None
        if ready and (not has_t) and abs(wl) < 1e-4 and abs(wr) < 1e-4 and (now - self.last_status_req_time) >= 5.0:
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

        if self._heal_fsm is not None:
            self.step_heal_fsm(now, dt)

    def handle_tcp_line(self, line: str, now: float | None = None) -> None:
        """Xử lý một dòng lệnh từ kết nối TCP Laptop/Bench."""
        s = line.strip()
        if not s:
            return
        rx_now = time.time() if now is None else float(now)
        if s == "!" or s == "ESTOP":
            self.trigger_estop(now=rx_now)
            return
        if s.startswith("ESTOP_ORIGIN,"):
            origin = s.split(",", 1)[1].strip()
            with self._lock:
                self._estop_origin.on_estop_origin(origin, now=rx_now)
            return
        if s == "RESET" or s == "RESET_ESTOP":
            self.reset_estop(now=rx_now)
            return
        if s.startswith("RESET_ESTOP,"):
            parts = s.split(",", 2)
            cmd_id = parts[1].strip() if len(parts) > 1 else ""
            op = parts[2].strip() if len(parts) > 2 else ""
            self.reset_estop(now=rx_now, cmd_id=cmd_id, operator=op)
            return
        if s == "CLEAR":
            if self._heal_fsm is not None and self._heal_fsm.flags.block_raw_clear:
                now_mono = float(rx_now) if rx_now < 1e8 else time.monotonic()
                with self._lock:
                    ok_clr, _ = self._heal_fsm.try_clear(
                        origin="raw_legacy",
                        epoch=self._heal_fsm.recovery_epoch,
                        manual_estop=self.manual_estop,
                        serial_alive=self.serial_conn is not None,
                        standstill_s=self._standstill_duration_s(now_mono),
                        final_or_face_active=self.final_ctrl.active or self.face_ctrl.active,
                    )
                if ok_clr:
                    self._send_raw_cmd("CLEAR")
                return
            self._send_raw_cmd("CLEAR")
            return
        if s.startswith("ACK_AND_RESUME,") and self._heal_fsm is not None:
            parts = s.split(",", 3)
            cmd_id = parts[1].strip() if len(parts) > 1 else ""
            key = parts[2].strip() if len(parts) > 2 else "*"
            now_mono = float(rx_now) if rx_now < 1e8 else time.monotonic()
            with self._lock:
                ok_a, code_a, ep_a, send_clr = self._heal_fsm.handle_ack_and_resume(
                    cmd_id,
                    key,
                    manual_estop=self.manual_estop,
                    serial_alive=self.serial_conn is not None,
                    standstill_s=self._standstill_duration_s(now_mono),
                    final_or_face_active=self.final_ctrl.active or self.face_ctrl.active,
                    lidar_hw_fail=self._heal_fsm.lidar_ladder.state == "HW_FAIL",
                )
            if send_clr:
                self._send_raw_cmd("CLEAR")
            self._enqueue_heal_ack(cmd_id, ok_a, code_a, ep_a)
            return
        if s.startswith("RECOVER_BEGIN,") and self._heal_fsm is not None:
            parts = s.split(",", 3)
            cmd_id = parts[1].strip() if len(parts) > 1 else ""
            ep_arg = parts[2].strip() if len(parts) > 2 else "new"
            reason = parts[3].strip() if len(parts) > 3 else ""
            with self._lock:
                ok_r, code_r, ep_r = self._heal_fsm.handle_recover_begin(cmd_id, ep_arg, reason)
            if ok_r and ep_arg == "new":
                # Persist newly minted epoch_counter synchronously OUTSIDE self._lock before ACK
                self.flush_heal_store(force=True)
            self._enqueue_heal_ack(cmd_id, ok_r, code_r, ep_r)
            return
        if s.startswith("RECOVER_EXTEND,") and self._heal_fsm is not None:
            parts = s.split(",", 2)
            cmd_id = parts[1].strip() if len(parts) > 1 else ""
            ep_arg = parts[2].strip() if len(parts) > 2 else ""
            with self._lock:
                ok_r, code_r, ep_r = self._heal_fsm.handle_recover_extend(cmd_id, ep_arg)
            self._enqueue_heal_ack(cmd_id, ok_r, code_r, ep_r)
            return
        if s.startswith("RECOVER_END,") and self._heal_fsm is not None:
            parts = s.split(",", 3)
            cmd_id = parts[1].strip() if len(parts) > 1 else ""
            ep_arg = parts[2].strip() if len(parts) > 2 else ""
            outcome = parts[3].strip() if len(parts) > 3 else "fail"
            with self._lock:
                ok_r, code_r, ep_r = self._heal_fsm.handle_recover_end(cmd_id, ep_arg, outcome)
            self._enqueue_heal_ack(cmd_id, ok_r, code_r, ep_r)
            return
        if s.startswith("AUTO_CLEAR,") and self._heal_fsm is not None:
            parts = s.split(",", 3)
            cmd_id = parts[1].strip() if len(parts) > 1 else ""
            ep_arg = parts[2].strip() if len(parts) > 2 else ""
            exp_fault = int(parts[3].strip()) if len(parts) > 3 and parts[3].strip().isdigit() else None
            now_mono = float(rx_now) if rx_now < 1e8 else time.monotonic()
            with self._lock:
                ok_c, code_c = self._heal_fsm.try_clear(
                    origin="auto",
                    epoch=ep_arg,
                    manual_estop=self.manual_estop,
                    serial_alive=self.serial_conn is not None,
                    standstill_s=self._standstill_duration_s(now_mono),
                    final_or_face_active=self.final_ctrl.active or self.face_ctrl.active,
                    expected_fault=exp_fault,
                )
            if ok_c and code_c == "OK":
                self._send_raw_cmd("CLEAR")
            self._enqueue_heal_ack(cmd_id, ok_c, code_c, ep_arg)
            return
        if s.startswith("LEASE_MIRROR,") and self._heal_fsm is not None:
            flag_s = s.split(",", 1)[1].strip()
            with self._lock:
                self._heal_fsm.set_lease_active(flag_s in ("1", "true", "True"))
            self.flush_heal_store(force=True)
            return
        if s == "DIAG":
            self._send_raw_cmd("STATUS")
            return
        if s.startswith("FACE_CANCEL"):
            with self._lock:
                self._cancel_face_ctrl_locked("canceled")
            return
        if s.startswith("FACE_TURN,"):
            parts = s.split(",")
            seq: int | None = None
            if len(parts) >= 2:
                try:
                    seq = int(parts[1])
                except ValueError:
                    seq = None
            if len(parts) < 3 or seq is None:
                if seq is not None:
                    with self._lock:
                        self._event_queue.append(format_face_fail_line(seq, "bad_arg", 0.0, 0.0))
                return
            try:
                delta_yaw = float(parts[2])
            except ValueError:
                with self._lock:
                    self._event_queue.append(format_face_fail_line(seq, "bad_arg", 0.0, 0.0))
                return
            if not math.isfinite(delta_yaw):
                with self._lock:
                    self._event_queue.append(format_face_fail_line(seq, "bad_arg", 0.0, 0.0))
                return
            clamped_delta = max(
                -self.face_turn_max_delta_rad,
                min(self.face_turn_max_delta_rad, delta_yaw),
            )
            req_deg = math.degrees(clamped_delta)
            with self._lock:
                if (
                    self.emergency_stop
                    or self.manual_estop
                    or self.lidar_down
                    or self.esp_fault != 0
                    or self.require_zero_cmd_after_boot
                ):
                    self._event_queue.append(
                        format_face_fail_line(seq, "safety_interlock", 0.0, req_deg)
                    )
                    return
                if not (self.status_flags & IMU_VALID_FLAG):
                    self._event_queue.append(
                        format_face_fail_line(seq, "imu_invalid", 0.0, req_deg)
                    )
                    return
                lidar_blocked, lidar_reason = self._face_turn_lidar_blocked_locked(rx_now)
                if lidar_blocked:
                    self._event_queue.append(
                        format_face_fail_line(seq, lidar_reason, 0.0, req_deg)
                    )
                    return
                cmd_active = (
                    (abs(self.target_w_l) >= 1e-4 or abs(self.target_w_r) >= 1e-4)
                    and (rx_now - self.last_cmd_time) < self.cmd_watchdog_s
                )
                if self.final_ctrl.active or cmd_active:
                    self._event_queue.append(
                        format_face_fail_line(seq, "nav_active", 0.0, req_deg)
                    )
                    return
                if self.face_ctrl.active:
                    self._event_queue.append(
                        format_face_fail_line(seq, "busy", 0.0, req_deg)
                    )
                    return
                if (
                    abs(self.vel_l_rad_s) > self.face_turn_stationary_vel_rad_s
                    or abs(self.vel_r_rad_s) > self.face_turn_stationary_vel_rad_s
                ):
                    self._event_queue.append(
                        format_face_fail_line(seq, "not_stationary", 0.0, req_deg)
                    )
                    return
                self._face_start_yaw = self.odom.yaw
                target_yaw = _normalize_angle(self.odom.yaw + clamped_delta)
                self.face_ctrl.timeout_s = max(
                    2.0,
                    min(4.0, 1.0 + abs(clamped_delta) / max(0.1, self.face_ctrl.min_omega_rad_s) * 1.2),
                )
                ok, reason = self.face_ctrl.start(
                    seq=seq,
                    gx=self.odom.x,
                    gy=self.odom.y,
                    gyaw=target_yaw,
                    cur_x=self.odom.x,
                    cur_y=self.odom.y,
                    cur_yaw=self.odom.yaw,
                    now=rx_now,
                )
                if not ok:
                    self._event_queue.append(format_face_fail_line(seq, reason, 0.0, req_deg))
                else:
                    self.target_w_l = 0.0
                    self.target_w_r = 0.0
            return
        if s.startswith("FINAL_CANCEL"):
            with self._lock:
                if self.final_ctrl.active:
                    dist, yaw_err_deg = self.final_ctrl.current_error(
                        self.odom.x, self.odom.y, self.odom.yaw
                    )
                    seq = self.final_ctrl.cancel()
                    if seq is not None:
                        self._event_queue.append(
                            format_final_fail_line(seq, "canceled", dist, yaw_err_deg)
                        )
            return
        if s.startswith("FINAL,"):
            parts = s.split(",")
            if len(parts) < 5:
                return
            try:
                seq = int(parts[1])
                gx = float(parts[2])
                gy = float(parts[3])
                gyaw = float(parts[4])
            except ValueError:
                return
            with self._lock:
                dist = math.hypot(gx - self.odom.x, gy - self.odom.y) if all(math.isfinite(v) for v in (gx, gy)) else 0.0
                yaw_deg = math.degrees(_normalize_angle(gyaw - self.odom.yaw)) if math.isfinite(gyaw) else 0.0
                if (
                    self.emergency_stop
                    or self.manual_estop
                    or self.lidar_down
                    or self.esp_fault != 0
                    or self.require_zero_cmd_after_boot
                ):
                    self._event_queue.append(
                        format_final_fail_line(seq, "safety_interlock", dist, yaw_deg)
                    )
                    return
                if not (self.status_flags & IMU_VALID_FLAG):
                    self._event_queue.append(
                        format_final_fail_line(seq, "imu_invalid", dist, yaw_deg)
                    )
                    return
                if self.final_ctrl.active:
                    old_dist, old_yaw_deg = self.final_ctrl.current_error(
                        self.odom.x, self.odom.y, self.odom.yaw
                    )
                    old_seq = self.final_ctrl.cancel()
                    if old_seq is not None:
                        self._event_queue.append(
                            format_final_fail_line(old_seq, "superseded", old_dist, old_yaw_deg)
                        )
                self._cancel_face_ctrl_locked("preempted_by_final")
                ok, reason = self.final_ctrl.start(
                    seq=seq,
                    gx=gx,
                    gy=gy,
                    gyaw=gyaw,
                    cur_x=self.odom.x,
                    cur_y=self.odom.y,
                    cur_yaw=self.odom.yaw,
                    now=rx_now,
                )
                if not ok:
                    self._event_queue.append(format_final_fail_line(seq, reason, dist, yaw_deg))
                else:
                    self.target_w_l = 0.0
                    self.target_w_r = 0.0
            return
        if s.startswith("CMD,"):
            parts = s.split(",")
            if len(parts) < 3:
                return
            try:
                wl = float(parts[1])
                wr = float(parts[2])
            except ValueError:
                wl, wr = 0.0, 0.0
            if len(parts) >= 5:
                try:
                    cmd_seq = int(parts[3])
                    t_laptop = float(parts[4])
                except ValueError:
                    return
                if not math.isfinite(t_laptop):
                    return
                with self._lock:
                    if cmd_seq == 1:
                        self._last_cmd_seq = None
                        self.laptop_clock.reset()
                    if self._last_cmd_seq is not None and cmd_seq <= self._last_cmd_seq:
                        self.cmd_oob_drops += 1
                        return
                    age = self.laptop_clock.estimate_age(t_laptop, rx_now)
                    if age > self.cmd_max_age_s:
                        self.cmd_stale_drops += 1
                        return
                    self._last_cmd_seq = cmd_seq
            if abs(wl) >= 1e-4 or abs(wr) >= 1e-4:
                with self._lock:
                    if self.final_ctrl.active:
                        dist, yaw_err_deg = self.final_ctrl.current_error(
                            self.odom.x, self.odom.y, self.odom.yaw
                        )
                        old_seq = self.final_ctrl.cancel()
                        if old_seq is not None:
                            self._event_queue.append(
                                format_final_fail_line(old_seq, "preempted_by_cmd", dist, yaw_err_deg)
                            )
                    self._cancel_face_ctrl_locked("preempted_by_cmd")
            else:
                with self._lock:
                    if self.final_ctrl.active or self.face_ctrl.active:
                        return
            self.update_command(wl, wr, now=rx_now)

    def drain_event_lines(self) -> list[str]:
        """Drain event lines (FINAL_DONE / FINAL_FAIL) to send over TCP."""
        with self._lock:
            lines = list(self._event_queue)
            self._event_queue.clear()
            return lines

    def drain_odom_records(self) -> list[dict[str, Any]]:
        """Drain all newly integrated ODOM records (event-driven per $T packet)."""
        with self._lock:
            recs = list(self._odom_queue)
            self._odom_queue.clear()
            return recs

    def pop_new_scan(self, last_sent_seq: int) -> tuple[int, float, float, list[float]] | None:
        """Return new scan payload only if scan_seq has advanced since last_sent_seq."""
        with self._lock:
            if self.scan_seq == last_sent_seq or self.scan_seq == 0:
                return None
            return (
                self.scan_seq,
                self.latest_scan_t_mid,
                self.latest_scan_period,
                list(self.latest_scan_ranges),
            )

    def _power_poll_worker(self) -> None:
        """Background power/HEAL loop: polls Pi power at 1 Hz and ticks HEAL telemetry at 2 Hz independently of TCP."""
        last_power_poll = -1e9
        while not self._power_stop_event.is_set():
            now_mono = time.monotonic()
            if (now_mono - last_power_poll) >= 1.0:
                last_power_poll = now_mono
                sample = read_power_throttled()
                with self._lock:
                    self._latest_power_raw = sample
            self.tick_heal_telemetry()
            self.flush_heal_store()
            self._power_stop_event.wait(0.5)

    def tick_heal_telemetry(self, now: float | None = None) -> dict[str, Any] | None:
        """Independent 2 Hz / on-change P0 HEAL builder & MQTT publisher (runs even without TCP client)."""
        if not self.heal_pi_enable:
            return None
        t_wall = time.time() if now is None else float(now)
        t_mono = time.monotonic() if now is None else float(now)
        with self._lock:
            batt_v = (self.v_bat_mv / 1000.0) if self.v_bat_mv > 0 else None
            batt_warn = int(self.battery_state.get("warning", 0)) if isinstance(getattr(self, "battery_state", None), dict) else None
            charging = bool(self.battery_state.get("charging", False)) if isinstance(getattr(self, "battery_state", None), dict) else False
            power = self._power_monitor.update(
                self._latest_power_raw.get("undervoltage_now"),
                self._latest_power_raw.get("throttled_hex"),
                batt_v,
                batt_warn,
                charging=charging,
            )
            if self._heal_fsm is not None:
                self._heal_fsm.update_power(power)
            sig = (
                self.manual_estop,
                self._estop_origin.origin,
                self.esp_state,
                self.esp_fault,
                self.lidar_down,
                bool(power.get("undervoltage_now")),
                bool(power.get("undervoltage_hard")),
                bool(power.get("batt_low_hard")),
                self.final_ctrl.active,
                self._tcp_client_connected,
            )
            due = (t_mono - self._last_heal_emit_time) >= 0.50
            changed = sig != self._last_heal_sig
            if not due and not changed:
                return None
            self._last_heal_emit_time = t_mono
            self._last_heal_sig = sig
            self._heal_seq += 1
            lost_s = (
                max(0.0, t_mono - self._tcp_disconnected_since)
                if (not self._tcp_client_connected and self._tcp_disconnected_since is not None)
                else 0.0
            )
            payload = build_p0_heal_payload(
                boot_id=self._pi_boot_id,
                seq=self._heal_seq,
                ts_wall=t_wall,
                ts_mono=t_mono,
                estop_origin=self._estop_origin.origin,
                manual_estop=self.manual_estop,
                esp_state=self.esp_state,
                esp_fault=self.esp_fault,
                power=power,
                lidar_down=self.lidar_down,
                laptop_link_ok=self._tcp_client_connected,
                laptop_lost_s=lost_s,
                final_active=self.final_ctrl.active,
                fsm=self._heal_fsm,
            )
            self._heal_tcp_queue.append(format_heal_tcp_line(payload))
        if self._heal_publish_override is not None:
            self._heal_publish_override(payload)
        elif self._heal_publisher is not None:
            self._heal_publisher.publish_latest(payload)
        return payload

    def drain_heal_lines(self, now: float | None = None) -> list[str]:
        """Return queued P0 HEAL TCP lines. Always [] when ADAM_HEAL_PI_ENABLE=false."""
        if not self.heal_pi_enable:
            return []
        if now is not None:
            self.tick_heal_telemetry(now=now)
        with self._lock:
            if not self._heal_tcp_queue:
                return []
            out = list(self._heal_tcp_queue)
            self._heal_tcp_queue.clear()
            return out

    def start_network_bridge(self) -> None:
        """Lightweight TCP server to interface with Laptop ros2_control hardware interface."""
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((self.host, self.bridge_port))
        server.listen(1)
        server.settimeout(0.5)
        print(f"[adam_spine] Bridge TCP server listening on {self.host}:{self.bridge_port}")

        while self.running:
            client = None
            try:
                client, addr = server.accept()
                client.settimeout(0.25)
                client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                print(f"[adam_spine] Laptop connected from {addr}")
                with self._lock:
                    self._tcp_client_connected = True
                    self._tcp_disconnected_since = None
                    self._last_cmd_seq = None
                    self.laptop_clock.reset()
                    self._odom_queue.clear()
                    self._event_queue.clear()
                    self._heal_tcp_queue.clear()
                    self._last_heal_emit_time = -1e9
                buf = ""
                last_scan_seq_sent = 0
                next_state_tick = time.monotonic()
                send_timeouts = 0
                while self.running:
                    r, _, _ = select.select([client], [], [], 0.005)
                    if r:
                        try:
                            data = client.recv(1024).decode("utf-8", errors="ignore")
                        except socket.timeout:
                            data = ""
                        else:
                            if not data:
                                break
                            buf += data
                            while "\n" in buf:
                                line, buf = buf.split("\n", 1)
                                self.handle_tcp_line(line)

                    chunks: list[str] = []
                    chunks.extend(self.drain_event_lines())
                    chunks.extend(self.drain_heal_lines())
                    odom_recs = self.drain_odom_records()
                    for rec in odom_recs:
                        chunks.append(format_odom_line(rec))

                    now_mono = time.monotonic()
                    if odom_recs or now_mono >= next_state_tick:
                        next_state_tick = now_mono + 0.02
                        telem = self.get_telemetry_dict()
                        chunks.append(
                            f"STATE,{telem['pos_l_rad']:.4f},{telem['pos_r_rad']:.4f},"
                            f"{telem['vel_l_rad_s']:.4f},{telem['vel_r_rad_s']:.4f},"
                            f"{telem['gyro_z_rad_s']:.4f},{telem['v_bat_mv']},{telem['status_flags']},"
                            f"{telem['t_seq_drops']},{telem['tx_dropped']},{telem['esp_state']},{telem['esp_fault']}\n"
                        )

                    new_scan = self.pop_new_scan(last_scan_seq_sent)
                    if new_scan is not None:
                        s_seq, t_mid, s_period, scan_copy = new_scan
                        last_scan_seq_sent = s_seq
                        chunks.append(format_scan2_line(s_seq, t_mid, s_period, scan_copy))

                    if not chunks:
                        continue
                    try:
                        client.sendall("".join(chunks).encode("utf-8"))
                        send_timeouts = 0
                    except socket.timeout:
                        send_timeouts += 1
                        if send_timeouts >= 4:
                            print("[adam_spine] Bridge send stalled >= 1.0s, closing client.")
                            break
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                        break
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    print(f"[adam_spine] Bridge connection error: {e}")
            finally:
                if client is not None:
                    with self._lock:
                        self._tcp_client_connected = False
                        self._tcp_disconnected_since = time.monotonic()
                    self._on_tcp_client_disconnected()
                    try:
                        client.close()
                    except Exception:
                        pass

    def run(self) -> None:
        self.running = True
        self.connect_serial()
        self.start_lidar_thread()
        if self._battery_publisher is not None:
            self._battery_publisher.start()
        if self.heal_pi_enable:
            self._power_stop_event.clear()
            self._power_thread = threading.Thread(
                target=self._power_poll_worker, name="adam-power-poll", daemon=True
            )
            self._power_thread.start()
            if self._heal_publisher is not None:
                self._heal_publisher.start()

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
            self.flush_heal_store(force=True, clean_shutdown=True)
            self._power_stop_event.set()
            if self._power_thread is not None:
                self._power_thread.join(timeout=1.5)
                self._power_thread = None
            if self._heal_publisher is not None:
                self._heal_publisher.stop()
            if self._battery_publisher is not None:
                self._battery_publisher.stop()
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
    parser.add_argument(
        "--dir-sign",
        type=int,
        default=1,
        choices=[1, -1],
        help="Vehicle forward direction sign relative to firmware frame (1 or -1; -1 rotates vehicle frame 180 deg by inverting sign and swapping L/R relative to --wheel-map defined for dir-sign=1).",
    )
    parser.add_argument(
        "--no-obstacle-stop",
        action="store_true",
        help="Bench-only (on blocks): disable <0.20m LiDAR obstacle stop while keeping LiDAR health, ESTOP, and watchdog active.",
    )
    parser.add_argument("--self-mask-rear-deg", type=float, default=0.0, help="Raw LiDAR angle center of rear chassis/camera occlusion.")
    parser.add_argument("--self-mask-half-deg", type=float, default=45.0, help="Half-width (deg) of rear self-occlusion sector.")
    parser.add_argument("--self-mask-dist", type=float, default=0.0, help="Max range (m) ignored as rear self-occlusion for safety reflex.")
    parser.add_argument("--scan-yaw-offset-deg", type=float, default=180.0, help="LiDAR yaw offset (deg) matching adam_spine_bridge.")
    parser.add_argument(
        "--no-invert-scan-angles",
        action="store_true",
        help="Disable LiDAR angle inversion (default True, matching adam_spine_bridge).",
    )
    parser.add_argument("--lidar-x", type=float, default=0.165, help="LiDAR X offset (m) ahead of wheel axle center.")
    parser.add_argument("--lidar-y", type=float, default=0.020, help="LiDAR Y offset (m) left of wheel axle center.")
    parser.add_argument("--robot-radius", type=float, default=0.255, help="Robot footprint radius (m) about wheel axle center.")
    parser.add_argument("--face-turn-clearance", type=float, default=0.10, help="Extra clearance margin (m) beyond robot_radius for FACE_TURN.")
    parser.add_argument("--face-turn-self-radius", type=float, default=0.27, help="Self-body filter radius (m) about wheel axle center.")
    parser.add_argument("--face-turn-fov-half-deg", type=float, default=108.0, help="Valid front LiDAR FOV half-angle (deg) for FACE_TURN.")
    parser.add_argument("--wheel-radius", type=float, default=0.0507, help="Calibrated wheel radius (m) for Pi-side odometry integration.")
    parser.add_argument("--track-width", type=float, default=0.399, help="Calibrated track width (m) for Pi-side odometry integration.")
    parser.add_argument("--gyro-scale", type=float, default=1.005619, help="Calibrated MPU6050 Gyro Z scale factor (360-deg LiDAR wall benchmark).")
    parser.add_argument("--mqtt-host", type=str, default=DEFAULT_MQTT_HOST, help="MQTT broker host for battery telemetry.")
    parser.add_argument("--mqtt-port", type=int, default=DEFAULT_MQTT_PORT, help="MQTT broker port for battery telemetry.")
    args = parser.parse_args()

    daemon = AdamSpineDaemon(
        port=args.port,
        mock=args.mock,
        bridge_port=args.bridge_port,
        wheel_map=args.wheel_map,
        obstacle_stop_enabled=not args.no_obstacle_stop,
        dir_sign=args.dir_sign,
        self_mask_rear_deg=args.self_mask_rear_deg,
        self_mask_half_deg=args.self_mask_half_deg,
        self_mask_dist_m=args.self_mask_dist,
        scan_yaw_offset_deg=args.scan_yaw_offset_deg,
        invert_scan_angles=not args.no_invert_scan_angles,
        lidar_x_m=args.lidar_x,
        lidar_y_m=args.lidar_y,
        robot_radius_m=args.robot_radius,
        face_turn_clearance_m=args.face_turn_clearance,
        face_turn_self_radius_m=args.face_turn_self_radius,
        face_turn_fov_half_deg=args.face_turn_fov_half_deg,
        wheel_radius_m=args.wheel_radius,
        track_width_m=args.track_width,
        gyro_scale=args.gyro_scale,
        mqtt_host=args.mqtt_host,
        mqtt_port=args.mqtt_port,
    )
    daemon.run()


if __name__ == "__main__":
    main()
