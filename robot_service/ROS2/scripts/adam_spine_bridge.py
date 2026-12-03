#!/usr/bin/env python3
"""ROS 2 Bridge Node connecting to adam_spine on Raspberry Pi 5.

Single-socket TCP bridge (port 9090) closing the full real-robot ROS 2 loop:
  - Receives `STATE,...` (50Hz) -> integrates DiffDrive Odometry -> publishes `/odom`,
    `/joint_states`, and dynamic TF `odom -> base_footprint`.
  - Receives `SCAN,...` (10Hz) -> publishes `/scan` and box-filtered `/scan_filtered`.
  - Subscribes `/cmd_vel` -> sends `CMD,wl,wr\n` only while commands are fresh (<= 100ms),
    never repeating stale commands so `adam_spine.py` 120ms watchdog remains intact.
  - Exposes ROS 2 services `/adam/estop` (`ESTOP`) and `/adam/reset_estop` (`RESET_ESTOP`).
"""

from __future__ import annotations

from collections import deque
import json
import math
import os
import select
import socket
import threading
import time
from typing import Any

IMU_VALID_FLAG = 0x04


def normalize_angle(angle: float) -> float:
    """Wrap angle in radians into [-pi, pi]."""
    return math.atan2(math.sin(angle), math.cos(angle))


def transform_map_goal_to_odom(
    goal_map: tuple[float, float, float],
    map_to_odom: tuple[float, float, float],
) -> tuple[float, float, float]:
    """Compute goal_odom = inv(map->odom) * goal_map."""
    gx, gy, gyaw = float(goal_map[0]), float(goal_map[1]), float(goal_map[2])
    tx, ty, tyaw = float(map_to_odom[0]), float(map_to_odom[1]), float(map_to_odom[2])
    dx = gx - tx
    dy = gy - ty
    c = math.cos(tyaw)
    s = math.sin(tyaw)
    x_odom = c * dx + s * dy
    y_odom = -s * dx + c * dy
    yaw_odom = normalize_angle(gyaw - tyaw)
    return x_odom, y_odom, yaw_odom


def format_final_cmd_line(seq: int, x_odom: float, y_odom: float, yaw_odom: float) -> str:
    return f"FINAL,{int(seq)},{float(x_odom):.6f},{float(y_odom):.6f},{float(yaw_odom):.6f}\n"


def format_face_turn_cmd_line(seq: int, delta_yaw_rad: float) -> str:
    return f"FACE_TURN,{int(seq)},{float(delta_yaw_rad):.6f}\n"


def parse_face_status_line(line: str) -> dict[str, Any] | None:
    """Parse `FACE_DONE,...` or `FACE_FAIL,...` from Pi 5 spine (strictly isolated from FINAL_*)."""
    parts = line.strip().split(",")
    if parts[0] == "FACE_DONE" and len(parts) >= 5:
        try:
            return {
                "status": "DONE",
                "seq": int(parts[1]),
                "actual_delta_rad": float(parts[2]),
                "yaw_err_deg": float(parts[3]),
                "elapsed_s": float(parts[4]),
                "yaw_src": parts[5] if len(parts) >= 6 else "unknown",
            }
        except ValueError:
            return None
    if parts[0] == "FACE_FAIL" and len(parts) >= 5:
        try:
            return {
                "status": "FAIL",
                "seq": int(parts[1]),
                "reason": parts[2],
                "actual_delta_rad": float(parts[3]),
                "yaw_err_deg": float(parts[4]),
            }
        except ValueError:
            return None
    return None


class FaceChannelState:
    """Pure-Python state machine for `/adam/face_*` channel in AdamSpineBridgeNode."""

    def __init__(self, active_timeout_s: float = 5.0, max_req_map: int = 64) -> None:
        self.active_timeout_s = float(active_timeout_s)
        self.max_req_map = int(max_req_map)
        self.seq: int = 0
        self.active: bool = False
        self.start_mono: float = 0.0
        self.seq_to_req_id: dict[int, str] = {}

    def expire_if_stale(self, now_mono: float) -> bool:
        if self.active and (float(now_mono) - self.start_mono) >= self.active_timeout_s:
            self.active = False
            return True
        return False

    def prepare_turn(
        self,
        *,
        req_id: str,
        delta_yaw_rad: float,
        final_active: bool,
        now_mono: float,
    ) -> tuple[bool, int | None, str | None, dict[str, Any]]:
        if not math.isfinite(delta_yaw_rad):
            return False, None, None, {"status": "FAIL", "req_id": req_id, "reason": "bad_arg"}
        if final_active:
            return False, None, None, {"status": "FAIL", "req_id": req_id, "reason": "nav_active"}
        self.seq += 1
        seq = self.seq
        self.active = True
        self.start_mono = float(now_mono)
        if req_id:
            self.seq_to_req_id[seq] = req_id
            if len(self.seq_to_req_id) > self.max_req_map:
                oldest = next(iter(self.seq_to_req_id))
                self.seq_to_req_id.pop(oldest, None)
        wire = format_face_turn_cmd_line(seq, delta_yaw_rad)
        active_payload = {
            "status": "ACTIVE",
            "seq": seq,
            "req_id": req_id,
            "delta_yaw_rad": round(delta_yaw_rad, 5),
        }
        return True, seq, wire, active_payload

    def mark_send_failed(self, seq: int, req_id: str) -> dict[str, Any]:
        if seq == self.seq:
            self.active = False
        self.seq_to_req_id.pop(seq, None)
        return {"status": "FAIL", "seq": seq, "req_id": req_id, "reason": "tcp_disconnected"}

    def handle_status_line(self, line: str) -> dict[str, Any] | None:
        parsed = parse_face_status_line(line)
        if parsed is None:
            return None
        seq = parsed.get("seq")
        if seq == self.seq:
            self.active = False
        req_id = self.seq_to_req_id.pop(int(seq), "") if seq is not None else ""
        if req_id:
            parsed["req_id"] = req_id
        return parsed

    def should_suppress_zero_cmd(self, linear_x: float, angular_z: float, now_mono: float) -> bool:
        self.expire_if_stale(now_mono)
        return self.active and abs(linear_x) < 1e-4 and abs(angular_z) < 1e-4

    def clear_active(self) -> None:
        self.active = False


def should_suppress_cmd_during_final(
    final_active: bool,
    linear_x: float,
    angular_z: float,
    elapsed_s: float,
    suppress_s: float = 0.60,
    max_v: float = 0.30,
) -> bool:
    """Suppress trailing zero and Nav2/smoother decel residual commands during early FINAL handoff."""
    if not final_active:
        return False
    if abs(linear_x) < 1e-4 and abs(angular_z) < 1e-4:
        return True
    if elapsed_s < suppress_s and abs(linear_x) <= max_v:
        return True
    return False


def parse_final_status_line(line: str) -> dict[str, Any] | None:
    """Parse `FINAL_DONE,...` or `FINAL_FAIL,...` from Pi 5 spine."""
    parts = line.strip().split(",")
    if parts[0] == "FINAL_DONE" and len(parts) >= 6:
        try:
            return {
                "status": "DONE",
                "seq": int(parts[1]),
                "x_err": float(parts[2]),
                "y_err": float(parts[3]),
                "yaw_err_deg": float(parts[4]),
                "elapsed_s": float(parts[5]),
                "yaw_src": parts[6] if len(parts) >= 7 else "unknown",
            }
        except ValueError:
            return None
    if parts[0] == "FINAL_FAIL" and len(parts) >= 5:
        try:
            return {
                "status": "FAIL",
                "seq": int(parts[1]),
                "reason": parts[2],
                "dist_m": float(parts[3]),
                "yaw_err_deg": float(parts[4]),
            }
        except ValueError:
            return None
    return None


class ClockOffsetEstimator:
    """Estimate Pi->Laptop clock offset via sliding-window lower envelope min(t_recv - t_pi)."""

    def __init__(self, window_s: float = 10.0) -> None:
        self.window_s = float(window_s)
        self._samples: deque[tuple[float, float]] = deque()
        self.offset_s: float | None = None

    def update(self, t_pi: float, t_recv: float) -> float:
        diff = float(t_recv) - float(t_pi)
        self._samples.append((float(t_recv), diff))
        cutoff = float(t_recv) - self.window_s
        while self._samples and self._samples[0][0] < cutoff:
            self._samples.popleft()
        self.offset_s = min(d for _, d in self._samples)
        return self.offset_s

    def to_laptop_time(self, t_pi: float) -> float:
        if self.offset_s is None:
            return float(t_pi)
        return float(t_pi) + self.offset_s


class MonotonicStampGuard:
    """Reject non-monotonic timestamps (<= last accepted stamp)."""

    def __init__(self) -> None:
        self.last_stamp: float | None = None
        self.rejected_count: int = 0

    def accept(self, stamp_s: float) -> bool:
        if not math.isfinite(stamp_s):
            self.rejected_count += 1
            return False
        if self.last_stamp is not None and stamp_s <= self.last_stamp:
            self.rejected_count += 1
            return False
        self.last_stamp = float(stamp_s)
        return True


def parse_odom_line(line: str) -> dict[str, Any] | None:
    """Parse one `ODOM,...` frame integrated on Pi 5."""
    parts = line.strip().split(",")
    if len(parts) < 16 or parts[0] != "ODOM":
        return None
    try:
        seq = int(parts[1])
        t_pi = float(parts[2])
        x = float(parts[3])
        y = float(parts[4])
        yaw = float(parts[5])
        vx = float(parts[6])
        wz = float(parts[7])
        pos_l = float(parts[8])
        pos_r = float(parts[9])
        vel_l = float(parts[10])
        vel_r = float(parts[11])
        flags = int(parts[12])
        yaw_src = parts[13]
        esp_state = parts[14]
        esp_fault = int(parts[15])
        if not all(math.isfinite(v) for v in (t_pi, x, y, yaw, vx, wz, pos_l, pos_r, vel_l, vel_r)):
            return None
        return {
            "seq": seq,
            "t_pi": t_pi,
            "x": x,
            "y": y,
            "yaw": yaw,
            "qz": math.sin(yaw * 0.5),
            "qw": math.cos(yaw * 0.5),
            "vx": vx,
            "wz": wz,
            "pos_l": pos_l,
            "pos_r": pos_r,
            "vel_l": vel_l,
            "vel_r": vel_r,
            "flags": flags,
            "imu_valid": bool(flags & IMU_VALID_FLAG),
            "yaw_src": yaw_src,
            "esp_state": esp_state,
            "esp_fault": esp_fault,
        }
    except (ValueError, TypeError):
        return None


def parse_state_line(line: str) -> dict[str, Any] | None:
    """Parse one `STATE,...` frame from adam_spine into validated telemetry dict."""
    parts = line.strip().split(",")
    if len(parts) < 12 or parts[0] != "STATE":
        return None
    try:
        vals = [float(parts[i]) for i in range(1, 6)]
        if not all(math.isfinite(v) for v in vals):
            return None
        return {
            "pos_l": vals[0],
            "pos_r": vals[1],
            "vel_l": vals[2],
            "vel_r": vals[3],
            "gyro_z": vals[4],
            "v_bat_mv": int(parts[6]),
            "flags": int(parts[7]),
            "t_seq_drops": int(parts[8]),
            "tx_dropped": int(parts[9]),
            "esp_state": parts[10],
            "esp_fault": int(parts[11]),
        }
    except (ValueError, TypeError):
        return None


def apply_box_filter(
    shifted: list[float],
    min_x: float = -0.27,
    max_x: float = 0.27,
    min_y: float = -0.27,
    max_y: float = 0.27,
    lidar_x: float = 0.0,
    lidar_y: float = 0.0,
    radius_m: float | None = None,
    fov_min_deg: float = -180.0,
    fov_max_deg: float = 180.0,
    min_range_m: float = 0.0,
) -> list[float]:
    """URDF-matched self-filter: angular waist-slot FOV mask + min-range gate + chassis circle/box."""
    filtered = list(shifted)
    angle_min = -math.pi
    angle_inc = (2.0 * math.pi) / 360.0
    use_radius = radius_m is not None and float(radius_m) > 0.0
    r_lim = float(radius_m) if use_radius else 0.0
    fov_lo = float(fov_min_deg)
    fov_hi = float(fov_max_deg)
    r_min_gate = float(min_range_m)
    for i in range(360):
        angle = angle_min + i * angle_inc
        angle_deg = math.degrees(angle)
        if angle_deg < fov_lo or angle_deg > fov_hi:
            filtered[i] = float("inf")
            continue
        r = shifted[i]
        if not math.isfinite(r) or r > 12.0:
            continue
        if r_min_gate > 0.0 and r < r_min_gate:
            filtered[i] = float("inf")
            continue
        if r < 0.10:
            continue
        x = lidar_x + r * math.cos(angle)
        y = lidar_y + r * math.sin(angle)
        if use_radius:
            if math.hypot(x, y) <= r_lim:
                filtered[i] = float("inf")
        elif min_x <= x <= max_x and min_y <= y <= max_y:
            filtered[i] = float("inf")
    return filtered


def _shift_scan_bins(ranges: list[float], yaw_offset_deg: int, invert_angles: bool) -> list[float]:
    shifted = [float("inf")] * 360
    offset = int(round(yaw_offset_deg))
    for raw_deg in range(360):
        ros_deg = ((offset - raw_deg) if invert_angles else (raw_deg + offset)) % 360
        shifted[(ros_deg + 180) % 360] = ranges[raw_deg]
    return shifted


def parse_scan_line(
    line: str,
    box_enabled: bool = True,
    min_x: float = -0.27,
    max_x: float = 0.27,
    min_y: float = -0.27,
    max_y: float = 0.27,
    yaw_offset_deg: int = 0,
    invert_angles: bool = False,
    lidar_x: float = 0.0,
    lidar_y: float = 0.0,
    radius_m: float | None = None,
    fov_min_deg: float = -180.0,
    fov_max_deg: float = 180.0,
    min_range_m: float = 0.0,
) -> tuple[list[float], list[float]] | None:
    """Parse legacy `SCAN,...` (360 deg bins) and return `(raw_shifted, filtered_ranges)`."""
    parts = line.strip().split(",")
    if len(parts) < 361 or parts[0] != "SCAN":
        return None
    try:
        ranges = [float(x) for x in parts[1:361]]
    except ValueError:
        return None

    shifted = _shift_scan_bins(ranges, yaw_offset_deg, invert_angles)
    filtered = (
        apply_box_filter(
            shifted,
            min_x,
            max_x,
            min_y,
            max_y,
            lidar_x=lidar_x,
            lidar_y=lidar_y,
            radius_m=radius_m,
            fov_min_deg=fov_min_deg,
            fov_max_deg=fov_max_deg,
            min_range_m=min_range_m,
        )
        if box_enabled
        else list(shifted)
    )
    return shifted, filtered


def parse_scan2_line(
    line: str,
    box_enabled: bool = True,
    min_x: float = -0.27,
    max_x: float = 0.27,
    min_y: float = -0.27,
    max_y: float = 0.27,
    yaw_offset_deg: int = 0,
    invert_angles: bool = False,
    lidar_x: float = 0.165,
    lidar_y: float = 0.020,
    radius_m: float | None = 0.27,
    fov_min_deg: float = -180.0,
    fov_max_deg: float = 180.0,
    min_range_m: float = 0.0,
) -> dict[str, Any] | None:
    """Parse `SCAN2,seq,t_mid,scan_period,r0..r359` with midpoint timestamp and URDF self-filter."""
    parts = line.strip().split(",")
    if len(parts) < 364 or parts[0] != "SCAN2":
        return None
    try:
        seq = int(parts[1])
        t_mid = float(parts[2])
        scan_period = float(parts[3])
        if not (math.isfinite(t_mid) and math.isfinite(scan_period) and scan_period > 0.0):
            return None
        ranges = [float(x) for x in parts[4:364]]
    except ValueError:
        return None

    shifted = _shift_scan_bins(ranges, yaw_offset_deg, invert_angles)
    filtered = (
        apply_box_filter(
            shifted,
            min_x,
            max_x,
            min_y,
            max_y,
            lidar_x=lidar_x,
            lidar_y=lidar_y,
            radius_m=radius_m,
            fov_min_deg=fov_min_deg,
            fov_max_deg=fov_max_deg,
            min_range_m=min_range_m,
        )
        if box_enabled
        else list(shifted)
    )
    return {
        "seq": seq,
        "t_mid": t_mid,
        "scan_period": scan_period,
        "shifted": shifted,
        "filtered": filtered,
    }


class SpineBridgeCore:
    """Pure-Python kinematics, odometry integrator, and command freshness gate."""

    def __init__(
        self,
        wheel_radius_m: float = 0.0507,
        track_width_m: float = 0.399,
        cmd_fresh_timeout_s: float = 0.250,
        max_wheel_rad_s: float = 12.0,
        use_gyro_yaw: bool = False,
        include_cmd_meta: bool = False,
    ) -> None:
        if wheel_radius_m <= 0.0 or track_width_m <= 0.0:
            raise ValueError("wheel_radius_m and track_width_m must be > 0")
        self.wheel_radius_m = float(wheel_radius_m)
        self.track_width_m = float(track_width_m)
        self.cmd_fresh_timeout_s = float(cmd_fresh_timeout_s)
        self.max_wheel_rad_s = float(max_wheel_rad_s)
        self.use_gyro_yaw = bool(use_gyro_yaw)
        self.include_cmd_meta = bool(include_cmd_meta)

        self.odom_x = 0.0
        self.odom_y = 0.0
        self.odom_yaw = 0.0
        self._prev_pos_l: float | None = None
        self._prev_pos_r: float | None = None
        self._prev_state_time: float | None = None
        self._gyro_bias = 0.0
        self._gyro_bias_samples = 0

        self._last_cmd_time: float | None = None
        self._last_wl = 0.0
        self._last_wr = 0.0
        self._cmd_seq = 0

    def on_reconnect(self) -> None:
        """Reset encoder delta anchor across TCP reconnects without losing odom pose."""
        self._prev_pos_l = None
        self._prev_pos_r = None
        self._prev_state_time = None
        self._cmd_seq = 0

    def cmd_vel_to_wheels(self, linear_x: float, angular_z: float) -> tuple[float, float]:
        """Convert `/cmd_vel` `(v, omega)` into bounded wheel angular rates `(wl, wr)`."""
        if not (math.isfinite(linear_x) and math.isfinite(angular_z)):
            return 0.0, 0.0
        half_b = 0.5 * self.track_width_m
        wl = (linear_x - angular_z * half_b) / self.wheel_radius_m
        wr = (linear_x + angular_z * half_b) / self.wheel_radius_m

        peak = max(abs(wl), abs(wr))
        if peak > self.max_wheel_rad_s > 0.0:
            scale = self.max_wheel_rad_s / peak
            wl *= scale
            wr *= scale
        return wl, wr

    def _format_cmd_wire(self, wl: float, wr: float, wall_time: float | None = None) -> str:
        if not self.include_cmd_meta:
            return f"CMD,{wl:.4f},{wr:.4f}\n"
        self._cmd_seq += 1
        t_w = time.time() if wall_time is None else float(wall_time)
        return f"CMD,{wl:.4f},{wr:.4f},{self._cmd_seq},{t_w:.6f}\n"

    def update_cmd_vel(
        self, linear_x: float, angular_z: float, now: float, wall_time: float | None = None
    ) -> str:
        """Latch fresh `/cmd_vel` and format immediate `CMD,wl,wr[,seq,t]` wire line."""
        wl, wr = self.cmd_vel_to_wheels(linear_x, angular_z)
        self._last_wl = wl
        self._last_wr = wr
        self._last_cmd_time = float(now)
        return self._format_cmd_wire(wl, wr, wall_time=wall_time)

    def get_fresh_cmd_line(self, now: float, wall_time: float | None = None) -> str | None:
        """Return `CMD,wl,wr[,seq,t]` only while the last `/cmd_vel` is within freshness window."""
        if self._last_cmd_time is None:
            return None
        if (float(now) - self._last_cmd_time) > self.cmd_fresh_timeout_s:
            return None
        return self._format_cmd_wire(self._last_wl, self._last_wr, wall_time=wall_time)

    def step_odometry(self, state: dict[str, Any], now: float | None = None) -> dict[str, Any]:
        """Integrate DiffDrive odometry from wheel radians and optional MPU6050 gyro_z."""
        pos_l = float(state["pos_l"])
        pos_r = float(state["pos_r"])
        vel_l = float(state["vel_l"])
        vel_r = float(state["vel_r"])
        gyro_z = float(state["gyro_z"])

        is_first = self._prev_pos_l is None or self._prev_pos_r is None
        if is_first:
            d_pos_l = 0.0
            d_pos_r = 0.0
        else:
            d_pos_l = pos_l - self._prev_pos_l
            d_pos_r = pos_r - self._prev_pos_r
            # Guard against abrupt counter resets (>20 rad in one 20ms frame = >50 m/s)
            if abs(d_pos_l) > 20.0 or abs(d_pos_r) > 20.0:
                d_pos_l = 0.0
                d_pos_r = 0.0

        self._prev_pos_l = pos_l
        self._prev_pos_r = pos_r

        dl = d_pos_l * self.wheel_radius_m
        dr = d_pos_r * self.wheel_radius_m
        ds = 0.5 * (dl + dr)
        dtheta_enc = (dr - dl) / self.track_width_m
        vx = 0.5 * (vel_l + vel_r) * self.wheel_radius_m
        wz = ((vel_r - vel_l) * self.wheel_radius_m) / self.track_width_m

        dtheta = dtheta_enc
        if self.use_gyro_yaw:
            dt = (float(now) - self._prev_state_time) if (now is not None and self._prev_state_time is not None) else None
            if now is not None:
                self._prev_state_time = float(now)

            is_stationary = (
                abs(vel_l) < 0.02
                and abs(vel_r) < 0.02
                and abs(d_pos_l) < 1e-4
                and abs(d_pos_r) < 1e-4
                and abs(gyro_z - self._gyro_bias) < 0.08
            )
            if is_stationary:
                if self._gyro_bias_samples < 50:
                    self._gyro_bias_samples += 1
                    self._gyro_bias += (gyro_z - self._gyro_bias) / self._gyro_bias_samples
                else:
                    self._gyro_bias += 0.02 * (gyro_z - self._gyro_bias)
                dtheta = 0.0
                wz = 0.0
            elif not is_first and dt is not None and 0.0 < dt <= 0.15:
                gz_corr = gyro_z - self._gyro_bias
                dtheta = gz_corr * dt
                wz = gz_corr

        mid_yaw = self.odom_yaw + 0.5 * dtheta
        self.odom_x += ds * math.cos(mid_yaw)
        self.odom_y += ds * math.sin(mid_yaw)
        self.odom_yaw = normalize_angle(self.odom_yaw + dtheta)

        return {
            "x": self.odom_x,
            "y": self.odom_y,
            "yaw": self.odom_yaw,
            "qz": math.sin(0.5 * self.odom_yaw),
            "qw": math.cos(0.5 * self.odom_yaw),
            "vx": vx,
            "wz": wz,
            "pos_l": pos_l,
            "pos_r": pos_r,
            "vel_l": vel_l,
            "vel_r": vel_r,
        }


def parse_heal_line(line: str) -> dict[str, Any] | None:
    """Parse `HEAL,<json>` line from Pi 5 adam_spine."""
    if not line.startswith("HEAL,"):
        return None
    raw = line[len("HEAL,") :].strip()
    if not raw:
        return None
    try:
        obj = json.loads(raw)
    except Exception:
        return None
    return obj if isinstance(obj, dict) else None


def parse_heal_ack_line(line: str) -> dict[str, Any] | None:
    """Parse `HEAL_ACK,<cmd_id>,<ok>,<code>,<epoch>` line from Pi 5 adam_spine."""
    if not line.startswith("HEAL_ACK,"):
        return None
    parts = line.strip().split(",", 4)
    if len(parts) != 5:
        return None
    return {
        "cmd_id": parts[1],
        "ok": parts[2] == "1",
        "code": parts[3],
        "epoch": parts[4],
    }


class BridgeHealProtocolState:
    """Tracks Pi 5 HEAL handshake and guarantees backward-safe ESTOP framing."""

    def __init__(self) -> None:
        self.pi_heal_supported: bool = False

    def on_connect(self) -> None:
        self.pi_heal_supported = False

    def on_heal_line(self, line: str) -> dict[str, Any] | None:
        parsed = parse_heal_line(line)
        if parsed is not None:
            self.pi_heal_supported = True
        return parsed

    def build_estop_lines(self, origin: str = "human_dash", heal_enabled: bool = False) -> list[str]:
        """Always emit legacy `ESTOP\\n` first so old spines always stop safely."""
        lines = ["ESTOP\n"]
        if heal_enabled and self.pi_heal_supported and origin:
            lines.append(f"ESTOP_ORIGIN,{origin}\n")
        return lines


def format_heal_cmd_to_tcp(
    cmd_obj: dict[str, Any],
    *,
    pi_heal_supported: bool,
) -> tuple[list[str] | None, str | None]:
    """Encode a `/adam/heal/cmd` JSON object into CSV TCP lines respecting Pi handshake."""
    if not isinstance(cmd_obj, dict):
        return None, "BAD_CMD"
    verb = str(cmd_obj.get("cmd", "")).strip().upper()
    if verb == "ESTOP":
        origin = str(cmd_obj.get("origin", "human_dash")).strip()
        lines = ["ESTOP\n"]
        if pi_heal_supported and origin:
            lines.append(f"ESTOP_ORIGIN,{origin}\n")
        return lines, None
    if not pi_heal_supported:
        return None, "PI_HEAL_UNSUPPORTED"
    cmd_id = str(cmd_obj.get("cmd_id", "")).strip()
    if verb == "ACK_AND_RESUME":
        key = str(cmd_obj.get("key", "*")).strip() or "*"
        op = str(cmd_obj.get("operator", "")).strip()
        return [f"ACK_AND_RESUME,{cmd_id},{key},{op}\n"], None
    if verb == "RESET_ESTOP":
        op = str(cmd_obj.get("operator", "")).strip()
        return [f"RESET_ESTOP,{cmd_id},{op}\n"], None
    if verb == "RECOVER_BEGIN":
        ep = str(cmd_obj.get("epoch", "new")).strip() or "new"
        reason = str(cmd_obj.get("reason", "")).strip()
        return [f"RECOVER_BEGIN,{cmd_id},{ep},{reason}\n"], None
    if verb == "RECOVER_EXTEND":
        ep = str(cmd_obj.get("epoch", "")).strip()
        return [f"RECOVER_EXTEND,{cmd_id},{ep}\n"], None
    if verb == "RECOVER_END":
        ep = str(cmd_obj.get("epoch", "")).strip()
        outcome = str(cmd_obj.get("outcome", "fail")).strip()
        return [f"RECOVER_END,{cmd_id},{ep},{outcome}\n"], None
    if verb == "AUTO_CLEAR":
        ep = str(cmd_obj.get("epoch", "")).strip()
        fault = cmd_obj.get("fault", "")
        return [f"AUTO_CLEAR,{cmd_id},{ep},{fault}\n"], None
    if verb == "LEASE_MIRROR":
        active = 1 if bool(cmd_obj.get("active", False)) else 0
        return [f"LEASE_MIRROR,{active}\n"], None
    return None, "UNKNOWN_CMD"


def dispatch_tcp_line(line: str, handlers: dict[str, Any]) -> bool:
    """Route a single TCP line from Pi 5 to its registered handler; ignore unknown prefixes."""
    if line.startswith("ODOM,"):
        fn = handlers.get("odom")
    elif line.startswith("SCAN2,"):
        fn = handlers.get("scan2")
    elif line.startswith("STATE,"):
        fn = handlers.get("state")
    elif line.startswith("SCAN,"):
        fn = handlers.get("scan")
    elif line.startswith("FINAL_DONE,") or line.startswith("FINAL_FAIL,"):
        fn = handlers.get("final")
    elif line.startswith("FACE_DONE,") or line.startswith("FACE_FAIL,"):
        fn = handlers.get("face")
    elif line.startswith("HEAL,"):
        fn = handlers.get("heal")
    elif line.startswith("HEAL_ACK,"):
        fn = handlers.get("heal_ack")
    else:
        return False
    if fn is None:
        return False
    fn(line)
    return True


def _import_ros2():
    import rclpy
    from rclpy.node import Node
    from builtin_interfaces.msg import Time as RosTime
    from geometry_msgs.msg import PoseStamped, TransformStamped, Twist
    from nav_msgs.msg import Odometry
    from sensor_msgs.msg import JointState, LaserScan
    from std_msgs.msg import String
    from std_srvs.srv import Trigger
    from tf2_ros import Buffer, TransformBroadcaster, TransformListener

    return {
        "rclpy": rclpy,
        "Node": Node,
        "RosTime": RosTime,
        "PoseStamped": PoseStamped,
        "TransformStamped": TransformStamped,
        "Twist": Twist,
        "Odometry": Odometry,
        "JointState": JointState,
        "LaserScan": LaserScan,
        "String": String,
        "Trigger": Trigger,
        "Buffer": Buffer,
        "TransformBroadcaster": TransformBroadcaster,
        "TransformListener": TransformListener,
    }


class AdamSpineBridgeNode:
    """ROS 2 node wrapping `SpineBridgeCore` over single Pi 5 TCP socket."""

    def __new__(cls, *args, **kwargs):
        ros = _import_ros2()
        Node = ros["Node"]

        class _Impl(Node):
            def __init__(self) -> None:
                super().__init__("adam_spine_bridge")
                self._ros = ros

                self.declare_parameter("spine_host", "192.168.1.121")
                self.declare_parameter("spine_port", 9090)
                self.declare_parameter("frame_id", "laser_frame")
                self.declare_parameter("odom_frame", "odom")
                self.declare_parameter("base_frame", "base_footprint")
                self.declare_parameter("wheel_radius_m", 0.0507)
                self.declare_parameter("track_width_m", 0.399)
                self.declare_parameter("cmd_fresh_timeout_s", 0.250)
                self.declare_parameter("max_wheel_rad_s", 12.0)
                self.declare_parameter("use_gyro_yaw", False)
                self.declare_parameter("use_cmd_v2", True)
                self.declare_parameter("publish_odom_tf", True)

                self.declare_parameter("box_filter_enabled", True)
                self.declare_parameter("box_in_base_frame", True)
                self.declare_parameter("self_filter_radius_m", 0.27)
                self.declare_parameter("fov_min_deg", -108.0)
                self.declare_parameter("fov_max_deg", 108.0)
                self.declare_parameter("scan_min_range_m", 0.15)
                self.declare_parameter("final_cmd_suppress_s", 0.60)
                self.declare_parameter("final_cmd_suppress_max_v", 0.30)
                self.declare_parameter("lidar_x", 0.165)
                self.declare_parameter("lidar_y", 0.020)
                self.declare_parameter("box_min_x", -0.27)
                self.declare_parameter("box_max_x", 0.27)
                self.declare_parameter("box_min_y", -0.27)
                self.declare_parameter("box_max_y", 0.27)
                self.declare_parameter("scan_yaw_offset_deg", 180)
                self.declare_parameter("invert_scan_angles", True)

                self.spine_host = self.get_parameter("spine_host").get_parameter_value().string_value
                self.spine_port = self.get_parameter("spine_port").get_parameter_value().integer_value
                self.frame_id = self.get_parameter("frame_id").get_parameter_value().string_value
                self.odom_frame = self.get_parameter("odom_frame").get_parameter_value().string_value
                self.base_frame = self.get_parameter("base_frame").get_parameter_value().string_value
                self.publish_odom_tf = self.get_parameter("publish_odom_tf").get_parameter_value().bool_value

                wheel_r = self.get_parameter("wheel_radius_m").get_parameter_value().double_value
                track_b = self.get_parameter("track_width_m").get_parameter_value().double_value
                cmd_to = self.get_parameter("cmd_fresh_timeout_s").get_parameter_value().double_value
                max_w = self.get_parameter("max_wheel_rad_s").get_parameter_value().double_value
                use_gyro_yaw = self.get_parameter("use_gyro_yaw").get_parameter_value().bool_value
                use_cmd_v2 = self.get_parameter("use_cmd_v2").get_parameter_value().bool_value

                self.box_enabled = self.get_parameter("box_filter_enabled").get_parameter_value().bool_value
                self.box_in_base_frame = (
                    self.get_parameter("box_in_base_frame").get_parameter_value().bool_value
                )
                self.self_filter_radius_m = (
                    self.get_parameter("self_filter_radius_m").get_parameter_value().double_value
                )
                self.fov_min_deg = (
                    self.get_parameter("fov_min_deg").get_parameter_value().double_value
                )
                self.fov_max_deg = (
                    self.get_parameter("fov_max_deg").get_parameter_value().double_value
                )
                self.scan_min_range_m = (
                    self.get_parameter("scan_min_range_m").get_parameter_value().double_value
                )
                self.final_cmd_suppress_s = (
                    self.get_parameter("final_cmd_suppress_s").get_parameter_value().double_value
                )
                self.final_cmd_suppress_max_v = (
                    self.get_parameter("final_cmd_suppress_max_v").get_parameter_value().double_value
                )
                self.lidar_x = self.get_parameter("lidar_x").get_parameter_value().double_value
                self.lidar_y = self.get_parameter("lidar_y").get_parameter_value().double_value
                self.min_x = self.get_parameter("box_min_x").get_parameter_value().double_value
                self.max_x = self.get_parameter("box_max_x").get_parameter_value().double_value
                self.min_y = self.get_parameter("box_min_y").get_parameter_value().double_value
                self.max_y = self.get_parameter("box_max_y").get_parameter_value().double_value
                self.scan_yaw_offset_deg = (
                    self.get_parameter("scan_yaw_offset_deg").get_parameter_value().integer_value
                )
                self.invert_scan_angles = (
                    self.get_parameter("invert_scan_angles").get_parameter_value().bool_value
                )

                self.core = SpineBridgeCore(
                    wheel_radius_m=wheel_r,
                    track_width_m=track_b,
                    cmd_fresh_timeout_s=cmd_to,
                    max_wheel_rad_s=max_w,
                    use_gyro_yaw=use_gyro_yaw,
                    include_cmd_meta=use_cmd_v2,
                )
                self.clock_est = ClockOffsetEstimator(window_s=10.0)
                self.odom_stamp_guard = MonotonicStampGuard()
                self.scan_stamp_guard = MonotonicStampGuard()
                self._using_pi_odom = False
                self._last_odom_rx_mono: float | None = None
                self._max_gap_ms: float = 0.0
                self._final_seq: int = 0
                self._final_active: bool = False
                self._final_start_mono: float = 0.0
                self._face_state = FaceChannelState(active_timeout_s=5.0, max_req_map=64)
                self._heal_bridge_enable = os.getenv("ADAM_HEAL_BRIDGE_ENABLE", "false").strip().lower() in (
                    "1",
                    "true",
                    "yes",
                )
                self._heal_proto = BridgeHealProtocolState()
                self._latest_state_meta: dict[str, int] = {
                    "v_bat_mv": -1,
                    "t_seq_drops": 0,
                    "tx_dropped": 0,
                }

                self.scan_pub = self.create_publisher(ros["LaserScan"], "/scan", 10)
                self.filtered_scan_pub = self.create_publisher(ros["LaserScan"], "/scan_filtered", 10)
                self.odom_pub = self.create_publisher(ros["Odometry"], "/odom", 20)
                self.joint_pub = self.create_publisher(ros["JointState"], "/joint_states", 20)
                self.telemetry_pub = self.create_publisher(ros["String"], "/adam/telemetry", 10)
                self.final_status_pub = self.create_publisher(ros["String"], "/adam/final_status", 10)
                self.face_status_pub = self.create_publisher(ros["String"], "/adam/face_status", 10)
                try:
                    from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy

                    heal_qos = QoSProfile(
                        depth=1,
                        reliability=ReliabilityPolicy.RELIABLE,
                        durability=DurabilityPolicy.TRANSIENT_LOCAL,
                    )
                except Exception:
                    heal_qos = 10
                self.heal_status_pub = self.create_publisher(ros["String"], "/adam/heal/status", heal_qos)
                self.heal_ack_pub = self.create_publisher(ros["String"], "/adam/heal/ack", 10)
                self.heal_cmd_sub = self.create_subscription(
                    ros["String"], "/adam/heal/cmd", self._on_heal_cmd, 10
                )
                self._last_telem_pub = 0.0
                self.tf_broadcaster = ros["TransformBroadcaster"](self)
                self.tf_buffer = ros["Buffer"]()
                self.tf_listener = ros["TransformListener"](self.tf_buffer, self, spin_thread=False)

                self.cmd_sub = self.create_subscription(ros["Twist"], "/cmd_vel", self._on_cmd_vel, 10)
                self.final_goal_sub = self.create_subscription(
                    ros["PoseStamped"], "/adam/final_goal", self._on_final_goal, 10
                )
                self.face_turn_sub = self.create_subscription(
                    ros["String"], "/adam/face_turn", self._on_face_turn, 10
                )
                self.estop_srv = self.create_service(ros["Trigger"], "/adam/estop", self._on_estop)
                self.reset_estop_srv = self.create_service(
                    ros["Trigger"], "/adam/reset_estop", self._on_reset_estop
                )
                self.cancel_final_srv = self.create_service(
                    ros["Trigger"], "/adam/cancel_final", self._on_cancel_final
                )
                self.cancel_face_srv = self.create_service(
                    ros["Trigger"], "/adam/cancel_face_turn", self._on_cancel_face_turn
                )
                self.cmd_timer = self.create_timer(0.02, self._on_cmd_timer)

                self.running = True
                self.sock = None
                self._sock_lock = threading.Lock()
                self._state_lock = threading.Lock()
                self.net_thread = threading.Thread(target=self._network_worker, daemon=True)
                self.net_thread.start()

                self.get_logger().info(
                    f"AdamSpineBridgeNode started (R={wheel_r:.4f}m, B={track_b:.4f}m). "
                    f"Connecting to Pi 5 at {self.spine_host}:{self.spine_port}..."
                )

            def _send_tcp_line(self, line: str) -> bool:
                payload = line.encode("utf-8")
                with self._sock_lock:
                    sock = self.sock
                    if sock is None:
                        return False
                    try:
                        sock.sendall(payload)
                        return True
                    except OSError:
                        return False

            def _publish_final_status(self, payload: dict[str, Any]) -> None:
                smsg = self._ros["String"]()
                smsg.data = json.dumps(payload)
                self.final_status_pub.publish(smsg)

            def _publish_face_status(self, payload: dict[str, Any]) -> None:
                smsg = self._ros["String"]()
                smsg.data = json.dumps(payload)
                self.face_status_pub.publish(smsg)

            def _on_face_turn(self, msg) -> None:
                try:
                    data = json.loads(str(msg.data))
                except Exception:
                    return
                if not isinstance(data, dict):
                    return
                req_id = str(data.get("req_id") or "")
                try:
                    delta_yaw = float(data["delta_yaw_rad"])
                except (KeyError, TypeError, ValueError):
                    self._publish_face_status({"status": "FAIL", "req_id": req_id, "reason": "bad_arg"})
                    return

                with self._state_lock:
                    ok, seq, wire, payload = self._face_state.prepare_turn(
                        req_id=req_id,
                        delta_yaw_rad=delta_yaw,
                        final_active=self._final_active,
                        now_mono=time.monotonic(),
                    )
                    if ok:
                        self.core._last_cmd_time = None
                # Publish ACTIVE (or REJECT FAIL) BEFORE TCP send to avoid status race
                self._publish_face_status(payload)
                if not ok or wire is None or seq is None:
                    return
                if not self._send_tcp_line(wire):
                    with self._state_lock:
                        fail_payload = self._face_state.mark_send_failed(seq, req_id)
                    self._publish_face_status(fail_payload)

            def _on_cancel_face_turn(self, request, response):
                with self._state_lock:
                    self._face_state.clear_active()
                ok = self._send_tcp_line("FACE_CANCEL\n")
                response.success = ok
                response.message = (
                    "Sent FACE_CANCEL to adam_spine" if ok else "adam_spine TCP disconnected"
                )
                return response

            def _on_final_goal(self, msg) -> None:
                p = msg.pose.position
                q = msg.pose.orientation
                gyaw = math.atan2(
                    2.0 * (q.w * q.z + q.x * q.y),
                    1.0 - 2.0 * (q.y * q.y + q.z * q.z),
                )
                frame_id = (msg.header.frame_id or "").strip()
                if frame_id in ("", self.odom_frame):
                    x_odom, y_odom, yaw_odom = float(p.x), float(p.y), normalize_angle(gyaw)
                else:
                    try:
                        tf_msg = self.tf_buffer.lookup_transform(
                            frame_id, self.odom_frame, self._ros["RosTime"]()
                        )
                    except Exception:
                        self._publish_final_status({"status": "FAIL", "reason": "tf_unavailable"})
                        return
                    tf_stamp_s = tf_msg.header.stamp.sec + tf_msg.header.stamp.nanosec * 1e-9
                    now_ros_s = self.get_clock().now().nanoseconds * 1e-9
                    if tf_stamp_s > 0.0 and (now_ros_s - tf_stamp_s) > 1.5:
                        self._publish_final_status({"status": "FAIL", "reason": "tf_stale"})
                        return
                    t = tf_msg.transform.translation
                    rot = tf_msg.transform.rotation
                    tyaw = math.atan2(
                        2.0 * (rot.w * rot.z + rot.x * rot.y),
                        1.0 - 2.0 * (rot.y * rot.y + rot.z * rot.z),
                    )
                    x_odom, y_odom, yaw_odom = transform_map_goal_to_odom(
                        (float(p.x), float(p.y), gyaw),
                        (float(t.x), float(t.y), tyaw),
                    )

                with self._state_lock:
                    self._final_seq += 1
                    seq = self._final_seq
                    self._final_active = True
                    self._face_state.clear_active()
                    self._final_start_mono = time.monotonic()
                    self.core._last_cmd_time = None
                wire = format_final_cmd_line(seq, x_odom, y_odom, yaw_odom)
                # Publish ACTIVE before TCP send so seq-filtered listeners always see ACTIVE before DONE/FAIL
                self._publish_final_status(
                    {
                        "status": "ACTIVE",
                        "seq": seq,
                        "x_odom": round(x_odom, 4),
                        "y_odom": round(y_odom, 4),
                        "yaw_odom": round(yaw_odom, 4),
                    }
                )
                if not self._send_tcp_line(wire):
                    with self._state_lock:
                        self._final_active = False
                    self._publish_final_status({"status": "FAIL", "seq": seq, "reason": "tcp_disconnected"})
                    return

            def _on_cancel_final(self, request, response):
                with self._state_lock:
                    self._final_active = False
                ok = self._send_tcp_line("FINAL_CANCEL\n")
                response.success = ok
                response.message = (
                    "Sent FINAL_CANCEL to adam_spine" if ok else "adam_spine TCP disconnected"
                )
                return response

            def _on_cmd_vel(self, msg) -> None:
                now_mono = time.monotonic()
                with self._state_lock:
                    elapsed = max(0.0, now_mono - self._final_start_mono)
                    if should_suppress_cmd_during_final(
                        self._final_active,
                        msg.linear.x,
                        msg.angular.z,
                        elapsed_s=elapsed,
                        suppress_s=self.final_cmd_suppress_s,
                        max_v=self.final_cmd_suppress_max_v,
                    ):
                        return
                    if self._face_state.should_suppress_zero_cmd(msg.linear.x, msg.angular.z, now_mono):
                        return
                    self._final_active = False
                    self._face_state.clear_active()
                    wire = self.core.update_cmd_vel(msg.linear.x, msg.angular.z, now_mono)
                self._send_tcp_line(wire)

            def _on_cmd_timer(self) -> None:
                now_mono = time.monotonic()
                with self._state_lock:
                    self._face_state.expire_if_stale(now_mono)
                    if self._final_active or self._face_state.active:
                        return
                    wire = self.core.get_fresh_cmd_line(now_mono)
                if wire is not None:
                    self._send_tcp_line(wire)

            def _on_estop(self, request, response):
                with self._state_lock:
                    lines = self._heal_proto.build_estop_lines(
                        origin="human_dash",
                        heal_enabled=self._heal_bridge_enable,
                    )
                ok = self._send_tcp_line(lines[0])
                if ok:
                    for meta_ln in lines[1:]:
                        self._send_tcp_line(meta_ln)
                response.success = ok
                response.message = "Sent ESTOP to adam_spine" if ok else "adam_spine TCP disconnected"
                return response

            def _handle_heal_line(self, line: str) -> None:
                with self._state_lock:
                    parsed = self._heal_proto.on_heal_line(line)
                if parsed is not None:
                    smsg = self._ros["String"]()
                    smsg.data = json.dumps(parsed, separators=(",", ":"))
                    self.heal_status_pub.publish(smsg)

            def _handle_heal_ack_line(self, line: str) -> None:
                parsed = parse_heal_ack_line(line)
                if parsed is not None:
                    smsg = self._ros["String"]()
                    smsg.data = json.dumps(parsed, separators=(",", ":"))
                    self.heal_ack_pub.publish(smsg)

            def _on_heal_cmd(self, msg) -> None:
                try:
                    cmd_obj = json.loads(str(msg.data))
                except Exception:
                    return
                with self._state_lock:
                    supported = self._heal_proto.pi_heal_supported
                lines, err = format_heal_cmd_to_tcp(cmd_obj, pi_heal_supported=supported)
                if err is not None or not lines:
                    cmd_id = str(cmd_obj.get("cmd_id", "")) if isinstance(cmd_obj, dict) else ""
                    if cmd_id:
                        smsg = self._ros["String"]()
                        smsg.data = json.dumps(
                            {"cmd_id": cmd_id, "ok": False, "code": err or "BAD_CMD", "epoch": ""},
                            separators=(",", ":"),
                        )
                        self.heal_ack_pub.publish(smsg)
                    return
                for ln in lines:
                    if not self._send_tcp_line(ln):
                        cmd_id = str(cmd_obj.get("cmd_id", "")) if isinstance(cmd_obj, dict) else ""
                        if cmd_id:
                            smsg = self._ros["String"]()
                            smsg.data = json.dumps(
                                {"cmd_id": cmd_id, "ok": False, "code": "TCP_DISCONNECTED", "epoch": ""},
                                separators=(",", ":"),
                            )
                            self.heal_ack_pub.publish(smsg)
                        break

            def _on_reset_estop(self, request, response):
                ok = self._send_tcp_line("RESET_ESTOP\n")
                response.success = ok
                response.message = (
                    "Sent RESET_ESTOP to adam_spine" if ok else "adam_spine TCP disconnected"
                )
                return response

            def _network_worker(self) -> None:
                while self.running:
                    sock = None
                    try:
                        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                        sock.settimeout(3.0)
                        sock.connect((self.spine_host, self.spine_port))
                        sock.settimeout(0.25)
                        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                        with self._state_lock:
                            self.core.on_reconnect()
                            self._final_active = False
                            self._face_state.clear_active()
                            self._heal_proto.on_connect()
                        with self._sock_lock:
                            self.sock = sock
                        self.get_logger().info(
                            f"Connected to Pi 5 adam_spine at {self.spine_host}:{self.spine_port}"
                        )

                        buf = ""
                        last_rx = time.monotonic()
                        tcp_handlers = {
                            "odom": self._handle_odom,
                            "scan2": self._publish_scan2,
                            "state": self._handle_state,
                            "scan": self._publish_scan,
                            "final": self._handle_final_status,
                            "face": self._handle_face_status,
                            "heal": self._handle_heal_line,
                            "heal_ack": self._handle_heal_ack_line,
                        }
                        while self.running:
                            r, _, _ = select.select([sock], [], [], 0.5)
                            if not r:
                                if time.monotonic() - last_rx > 2.0:
                                    self.get_logger().warn(
                                        "Bridge telemetry timeout (>2.0s without STATE/SCAN); reconnecting..."
                                    )
                                    break
                                continue
                            chunk = sock.recv(8192).decode("utf-8", errors="ignore")
                            if not chunk:
                                break
                            last_rx = time.monotonic()
                            buf += chunk
                            while "\n" in buf:
                                line, buf = buf.split("\n", 1)
                                dispatch_tcp_line(line, tcp_handlers)
                    except Exception as e:
                        if self.running:
                            self.get_logger().warn(f"Bridge connection dropped: {e}. Retrying in 2s...")
                    finally:
                        with self._sock_lock:
                            if self.sock is sock:
                                self.sock = None
                        if sock is not None:
                            try:
                                sock.close()
                            except Exception:
                                pass
                        if self.running:
                            time.sleep(2.0)

            def _sec_to_time_msg(self, stamp_sec: float):
                sec = int(math.floor(stamp_sec))
                nsec = int(round((stamp_sec - sec) * 1e9))
                if nsec >= 1_000_000_000:
                    sec += 1
                    nsec -= 1_000_000_000
                elif nsec < 0:
                    nsec = 0
                msg = self._ros["RosTime"]()
                msg.sec = sec
                msg.nanosec = nsec
                return msg

            def _publish_odom_and_joints(
                self,
                odom: dict[str, Any],
                stamp_msg,
                meta: dict[str, Any],
                yaw_src: str,
            ) -> None:
                if self.publish_odom_tf:
                    tf_msg = self._ros["TransformStamped"]()
                    tf_msg.header.stamp = stamp_msg
                    tf_msg.header.frame_id = self.odom_frame
                    tf_msg.child_frame_id = self.base_frame
                    tf_msg.transform.translation.x = odom["x"]
                    tf_msg.transform.translation.y = odom["y"]
                    tf_msg.transform.translation.z = 0.0
                    tf_msg.transform.rotation.x = 0.0
                    tf_msg.transform.rotation.y = 0.0
                    tf_msg.transform.rotation.z = odom["qz"]
                    tf_msg.transform.rotation.w = odom["qw"]
                    self.tf_broadcaster.sendTransform(tf_msg)

                odom_msg = self._ros["Odometry"]()
                odom_msg.header.stamp = stamp_msg
                odom_msg.header.frame_id = self.odom_frame
                odom_msg.child_frame_id = self.base_frame
                odom_msg.pose.pose.position.x = odom["x"]
                odom_msg.pose.pose.position.y = odom["y"]
                odom_msg.pose.pose.orientation.z = odom["qz"]
                odom_msg.pose.pose.orientation.w = odom["qw"]
                odom_msg.pose.covariance[0] = 0.02
                odom_msg.pose.covariance[7] = 0.02
                odom_msg.pose.covariance[35] = 0.05
                odom_msg.twist.twist.linear.x = odom["vx"]
                odom_msg.twist.twist.angular.z = odom["wz"]
                odom_msg.twist.covariance[0] = 0.02
                odom_msg.twist.covariance[35] = 0.05
                self.odom_pub.publish(odom_msg)

                js = self._ros["JointState"]()
                js.header.stamp = stamp_msg
                js.name = ["left_wheel_joint", "right_wheel_joint"]
                js.position = [odom["pos_l"], odom["pos_r"]]
                js.velocity = [odom["vel_l"], odom["vel_r"]]
                self.joint_pub.publish(js)

                now_mono = time.monotonic()
                if now_mono - self._last_telem_pub >= 0.20:
                    self._last_telem_pub = now_mono
                    offset_ms = (
                        round(self.clock_est.offset_s * 1000.0, 2)
                        if self.clock_est.offset_s is not None
                        else 0.0
                    )
                    tmsg = self._ros["String"]()
                    tmsg.data = json.dumps(
                        {
                            "v_bat_mv": meta["v_bat_mv"],
                            "flags": meta["flags"],
                            "imu_valid": bool(meta["flags"] & IMU_VALID_FLAG),
                            "yaw_src": yaw_src,
                            "clock_offset_ms": offset_ms,
                            "max_gap_ms": round(self._max_gap_ms, 2),
                            "odom_rejected": self.odom_stamp_guard.rejected_count,
                            "scan_rejected": self.scan_stamp_guard.rejected_count,
                            "t_seq_drops": meta["t_seq_drops"],
                            "tx_dropped": meta["tx_dropped"],
                            "esp_state": meta["esp_state"],
                            "esp_fault": meta["esp_fault"],
                            "vel_l": round(odom["vel_l"], 4),
                            "vel_r": round(odom["vel_r"], 4),
                        }
                    )
                    self.telemetry_pub.publish(tmsg)

            def _handle_odom(self, line: str) -> None:
                parsed = parse_odom_line(line)
                if parsed is None:
                    return
                self._using_pi_odom = True
                now_wall = time.time()
                now_mono = time.monotonic()
                if self._last_odom_rx_mono is not None:
                    gap_ms = (now_mono - self._last_odom_rx_mono) * 1000.0
                    if gap_ms > self._max_gap_ms:
                        self._max_gap_ms = gap_ms
                self._last_odom_rx_mono = now_mono

                self.clock_est.update(parsed["t_pi"], now_wall)
                stamp_s = self.clock_est.to_laptop_time(parsed["t_pi"])
                if not self.odom_stamp_guard.accept(stamp_s):
                    return

                stamp_msg = self._sec_to_time_msg(stamp_s)
                meta = {
                    "v_bat_mv": self._latest_state_meta["v_bat_mv"],
                    "flags": parsed["flags"],
                    "t_seq_drops": self._latest_state_meta["t_seq_drops"],
                    "tx_dropped": self._latest_state_meta["tx_dropped"],
                    "esp_state": parsed["esp_state"],
                    "esp_fault": parsed["esp_fault"],
                }
                self._publish_odom_and_joints(parsed, stamp_msg, meta, yaw_src=parsed["yaw_src"])

            def _handle_state(self, line: str) -> None:
                parsed = parse_state_line(line)
                if parsed is None:
                    return
                self._latest_state_meta["v_bat_mv"] = parsed["v_bat_mv"]
                self._latest_state_meta["t_seq_drops"] = parsed["t_seq_drops"]
                self._latest_state_meta["tx_dropped"] = parsed["tx_dropped"]
                if self._using_pi_odom:
                    return

                with self._state_lock:
                    odom = self.core.step_odometry(parsed, now=time.monotonic())

                now_s = time.time()
                if not self.odom_stamp_guard.accept(now_s):
                    return
                stamp_msg = self._sec_to_time_msg(now_s)
                self._publish_odom_and_joints(odom, stamp_msg, parsed, yaw_src="legacy_state")

            def _handle_final_status(self, line: str) -> None:
                parsed = parse_final_status_line(line)
                if parsed is None:
                    return
                with self._state_lock:
                    if parsed["seq"] == self._final_seq:
                        self._final_active = False
                self._publish_final_status(parsed)

            def _handle_face_status(self, line: str) -> None:
                with self._state_lock:
                    parsed = self._face_state.handle_status_line(line)
                if parsed is None:
                    return
                self._publish_face_status(parsed)

            def _publish_scan2(self, line: str) -> None:
                lx = self.lidar_x if self.box_in_base_frame else 0.0
                ly = self.lidar_y if self.box_in_base_frame else 0.0
                rad = self.self_filter_radius_m if self.box_in_base_frame else None
                parsed = parse_scan2_line(
                    line,
                    box_enabled=self.box_enabled,
                    min_x=self.min_x,
                    max_x=self.max_x,
                    min_y=self.min_y,
                    max_y=self.max_y,
                    yaw_offset_deg=self.scan_yaw_offset_deg,
                    invert_angles=self.invert_scan_angles,
                    lidar_x=lx,
                    lidar_y=ly,
                    radius_m=rad,
                    fov_min_deg=self.fov_min_deg,
                    fov_max_deg=self.fov_max_deg,
                    min_range_m=self.scan_min_range_m,
                )
                if parsed is None:
                    return
                stamp_s = (
                    self.clock_est.to_laptop_time(parsed["t_mid"])
                    if self.clock_est.offset_s is not None
                    else time.time()
                )
                if not self.scan_stamp_guard.accept(stamp_s):
                    return
                stamp_msg = self._sec_to_time_msg(stamp_s)
                self._emit_scan_msgs(
                    stamp_msg=stamp_msg,
                    scan_time=parsed["scan_period"],
                    time_increment=0.0,
                    shifted_ranges=parsed["shifted"],
                    filtered_ranges=parsed["filtered"],
                )

            def _publish_scan(self, line: str) -> None:
                lx = self.lidar_x if self.box_in_base_frame else 0.0
                ly = self.lidar_y if self.box_in_base_frame else 0.0
                rad = self.self_filter_radius_m if self.box_in_base_frame else None
                parsed = parse_scan_line(
                    line,
                    box_enabled=self.box_enabled,
                    min_x=self.min_x,
                    max_x=self.max_x,
                    min_y=self.min_y,
                    max_y=self.max_y,
                    yaw_offset_deg=self.scan_yaw_offset_deg,
                    invert_angles=self.invert_scan_angles,
                    lidar_x=lx,
                    lidar_y=ly,
                    radius_m=rad,
                    fov_min_deg=self.fov_min_deg,
                    fov_max_deg=self.fov_max_deg,
                    min_range_m=self.scan_min_range_m,
                )
                if parsed is None:
                    return
                shifted_ranges, filtered_ranges = parsed
                now_s = time.time()
                if not self.scan_stamp_guard.accept(now_s):
                    return
                self._emit_scan_msgs(
                    stamp_msg=self._sec_to_time_msg(now_s),
                    scan_time=0.143,
                    time_increment=0.0,
                    shifted_ranges=shifted_ranges,
                    filtered_ranges=filtered_ranges,
                )

            def _emit_scan_msgs(
                self,
                stamp_msg,
                scan_time: float,
                time_increment: float,
                shifted_ranges: list[float],
                filtered_ranges: list[float],
            ) -> None:
                LaserScan = self._ros["LaserScan"]
                msg = LaserScan()
                msg.header.stamp = stamp_msg
                msg.header.frame_id = self.frame_id
                msg.angle_min = -math.pi
                msg.angle_max = math.pi
                msg.angle_increment = (2.0 * math.pi) / 360.0
                msg.time_increment = float(time_increment)
                msg.scan_time = float(scan_time)
                msg.range_min = 0.12
                msg.range_max = 12.0
                msg.ranges = shifted_ranges
                self.scan_pub.publish(msg)

                filtered_msg = LaserScan()
                filtered_msg.header = msg.header
                filtered_msg.angle_min = msg.angle_min
                filtered_msg.angle_max = msg.angle_max
                filtered_msg.angle_increment = msg.angle_increment
                filtered_msg.time_increment = msg.time_increment
                filtered_msg.scan_time = msg.scan_time
                filtered_msg.range_min = msg.range_min
                filtered_msg.range_max = msg.range_max
                filtered_msg.ranges = filtered_ranges
                self.filtered_scan_pub.publish(filtered_msg)

            def destroy_node(self) -> None:
                self.running = False
                with self._sock_lock:
                    if self.sock is not None:
                        try:
                            self.sock.close()
                        except Exception:
                            pass
                        self.sock = None
                super().destroy_node()

        return _Impl(*args, **kwargs)


def main(args=None):
    ros = _import_ros2()
    rclpy = ros["rclpy"]
    rclpy.init(args=args)
    node = AdamSpineBridgeNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
