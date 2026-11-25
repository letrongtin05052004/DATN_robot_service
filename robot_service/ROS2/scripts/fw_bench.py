#!/usr/bin/env python3
"""ROBOT ADAM - KÊ BÁNH & SÀN KIỂM TRA PHẦN CỨNG & AN TOÀN (BENCH & FLOOR TEST SCRIPT).

Executes Step 1 of the real hallway deployment workflow in safe physical order:
- ON BLOCKS (Kê bánh trên giá đỡ, bánh lơ lửng):
  1. Forward step test (+0.20 m/s steady-state window check).
  2. Reverse step test (-0.20 m/s steady-state window check).
  3. Physical Wheel Mapping check (M1/M2 <-> L/R): commands left wheel only, requires
     both encoder telemetry and physical operator verification ('L' vs 'R') with audit
     source ('tty' or 'cli').
  4. Spine Command Watchdog Cutoff (120ms timeout + D2_VEL soft-stop ramp, never false-PASS)
     and wheel coast time-constant (coast_to_1_over_e_ms) measurement.
  5. Latching Emergency Stop ('!' / ESTOP) override & explicit RESET_ESTOP verification.
  6. True round-trip latency & zero-drop telemetry health check (plus optional --soak N
     seconds with zero-net-displacement symmetric forward/reverse cycles while on blocks).
- ON FLOOR (Đặt xe xuống sàn ở bước cuối cùng):
  7. On-Floor CCW ~30 deg Low-Speed Turn Gyro Z sign check (requires gz > 0.05 rad/s
     and integrated_yaw_deg >= 15.0 deg).
"""

from __future__ import annotations

import argparse
import json
import math
import select
import socket
import sys
import time
from typing import Any

WHEEL_RADIUS_M = 0.050       # 50 mm (100 mm diameter per D2_R_M)
WHEEL_SEPARATION_M = 0.400   # 400 mm (per D2_B_M)


def parse_state_line(line: str) -> dict[str, Any] | None:
    """Parse a single STATE,... line from adam_spine.

    Missing extended health fields default to -1 (fail-closed) so an outdated
    spine binary can never silently pass zero-drop / zero-fault checks.
    """
    s = line.strip()
    if not s.startswith("STATE,"):
        return None
    p = s.split(",")
    if len(p) < 8:
        return None
    try:
        state: dict[str, Any] = {
            "pos_l": float(p[1]),
            "pos_r": float(p[2]),
            "vel_l": float(p[3]),
            "vel_r": float(p[4]),
            "gyro_z": float(p[5]),
            "v_bat": int(float(p[6])),
            "status_flags": int(p[7]),
            "t_seq_drops": int(p[8]) if len(p) > 8 else -1,
            "tx_dropped": int(p[9]) if len(p) > 9 else -1,
            "esp_state": p[10] if len(p) > 10 else "MISSING",
            "esp_fault": int(p[11]) if len(p) > 11 else -1,
        }
        return state
    except (ValueError, TypeError):
        return None


class SpineTcpClient:
    """Line-buffered TCP client that cleanly separates 2.5KB SCAN frames from STATE frames."""

    def __init__(self, sock: socket.socket) -> None:
        self.sock = sock
        self.sock.setblocking(False)
        self._buf = bytearray()

    def send_line(self, line: str) -> None:
        if not line.endswith("\n"):
            line += "\n"
        self.sock.sendall(line.encode("utf-8"))

    def send_cmd(self, wl: float, wr: float) -> None:
        self.send_line(f"CMD,{wl:.3f},{wr:.3f}")

    def _extract_state_lines(self) -> list[dict[str, Any]]:
        states: list[dict[str, Any]] = []
        while True:
            nl = self._buf.find(b"\n")
            if nl == -1:
                break
            raw_line = self._buf[:nl].decode("utf-8", errors="ignore")
            del self._buf[: nl + 1]
            parsed = parse_state_line(raw_line)
            if parsed is not None:
                states.append(parsed)
        return states

    def _pump_nonblocking(self) -> list[dict[str, Any]]:
        while True:
            r, _, _ = select.select([self.sock], [], [], 0.0)
            if not r:
                break
            try:
                chunk = self.sock.recv(8192)
            except BlockingIOError:
                break
            if not chunk:
                break
            self._buf.extend(chunk)
        return self._extract_state_lines()

    def drain_rx(self) -> None:
        """Discard all unread socket data before a round-trip latency probe."""
        self._pump_nonblocking()

    def read_latest_state(self, timeout: float = 0.10) -> dict[str, Any] | None:
        """Drain socket and return the most recent complete STATE frame within timeout."""
        states = self._pump_nonblocking()
        if states:
            return states[-1]

        deadline = time.monotonic() + timeout
        while True:
            rem = deadline - time.monotonic()
            if rem <= 0:
                break
            r, _, _ = select.select([self.sock], [], [], rem)
            if not r:
                break
            try:
                chunk = self.sock.recv(8192)
            except BlockingIOError:
                continue
            if not chunk:
                break
            self._buf.extend(chunk)
            states = self._extract_state_lines()
            if states:
                more = self._pump_nonblocking()
                if more:
                    states.extend(more)
                return states[-1]
        return None

    def wait_next_fresh_state(self, timeout: float = 0.10) -> dict[str, Any] | None:
        """Wait for the first newly arriving complete STATE frame after draining."""
        deadline = time.monotonic() + timeout
        while True:
            rem = deadline - time.monotonic()
            if rem <= 0:
                return None
            r, _, _ = select.select([self.sock], [], [], rem)
            if not r:
                return None
            try:
                chunk = self.sock.recv(8192)
            except BlockingIOError:
                continue
            if not chunk:
                return None
            self._buf.extend(chunk)
            states = self._extract_state_lines()
            if states:
                return states[0]


def evaluate_watchdog_cutoff(
    reached_motion: bool,
    cutoff_time_ms: float | None,
    limit_ms: float = 450.0,
) -> bool:
    """Strict cutoff pass predicate: fails if robot never moved or never stopped."""
    if not reached_motion:
        return False
    if cutoff_time_ms is None or cutoff_time_ms <= 0.0:
        return False
    return cutoff_time_ms <= limit_ms


def evaluate_wheel_map_check(
    mean_vl: float,
    mean_vr: float,
    w_target: float,
    observed_wheel: str | None,
) -> bool:
    """Requires both telemetry agreement AND physical operator observation == 'L'."""
    if observed_wheel is None or observed_wheel.strip().upper() != "L":
        return False
    return (mean_vl > 0.6 * w_target) and (abs(mean_vr) < 0.5)


def evaluate_floor_ccw_gyro_check(
    mean_vl: float,
    mean_vr: float,
    mean_gz: float,
    integrated_yaw_deg: float,
    w_turn: float,
) -> bool:
    """On-floor CCW turn check: requires left reverse, right forward, gz > 0.05 rad/s, yaw >= 15 deg."""
    wheels_ok = (mean_vl < -0.5 * w_turn) and (mean_vr > 0.5 * w_turn)
    gyro_ok = (mean_gz > 0.05) and (integrated_yaw_deg >= 15.0)
    return wheels_ok and gyro_ok


def compute_soak_command(step_idx: int, w_mag: float = 2.5) -> tuple[float, float]:
    """Zero-net-displacement soak profile (forward -> rest -> reverse -> rest)."""
    phase = step_idx % 400
    if phase < 80:
        return w_mag, w_mag
    if phase < 200:
        return 0.0, 0.0
    if phase < 280:
        return -w_mag, -w_mag
    return 0.0, 0.0


def run_bench_test(
    host: str = "127.0.0.1",
    port: int = 9090,
    observed_spinning_wheel: str | None = None,
    run_floor_gyro: bool = True,
    soak_seconds: float = 0.0,
    confirm_on_blocks: bool = False,
    confirm_on_floor: bool = False,
    floor_step7_only: bool = False,
) -> dict[str, Any]:
    CYAN = "\033[96m"
    GREEN = "\033[92m"
    RED = "\033[91m"
    YELLOW = "\033[93m"
    BOLD = "\033[1m"
    RESET = "\033[0m"

    print("\n" + "=" * 80)
    print(f"{BOLD}{CYAN}   ROBOT ADAM - BÀI ĐO KÊ BÁNH & SÀN PHẦN CỨNG (BENCH & FLOOR TEST){RESET}")
    print("=" * 80)

    results: dict[str, Any] = {
        "status": "FAIL",
        "tests": {},
    }

    raw_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    raw_sock.settimeout(2.0)
    try:
        raw_sock.connect((host, port))
        raw_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        print(f"[{GREEN}OK{RESET}] Đã kết nối tới adam_spine tại {host}:{port}")
    except Exception as e:
        print(f"[{RED}FAIL{RESET}] Không thể kết nối tới adam_spine tại {host}:{port}: {e}")
        results["error"] = str(e)
        return results

    client = SpineTcpClient(raw_sock)
    client.send_line("RESET_ESTOP")
    w_target = 0.20 / WHEEL_RADIUS_M  # 4.0 rad/s (+0.20 m/s)

    def settle_zero(duration_s: float = 0.6) -> None:
        t0 = time.monotonic()
        while time.monotonic() - t0 < duration_s:
            client.send_cmd(0.0, 0.0)
            client.read_latest_state(0.03)
            time.sleep(0.02)

    def run_step7_floor_gyro(enabled: bool) -> None:
        print("\n[7/7] [TRÊN SÀN - BƯỚC CUỐI] Quay CCW ~30 độ tốc độ thấp kiểm tra dấu Gyro Z...")
        if not enabled:
            results["tests"]["floor_ccw_gyro"] = {
                "status": "SKIPPED_ON_BLOCKS",
                "confirmation_source": "skipped",
                "pass": False,
            }
            print(f"      {YELLOW}BỎ QUA (chưa chạy trên sàn) -> Chưa đủ điều kiện PASS tổng thể cho Nav2{RESET}")
            return
        floor_confirmed = False
        floor_source = "unverified"
        if sys.stdin.isatty():
            try:
                ans = input(
                    "      [ĐẶT XE XUỐNG SÀN TRỐNG] Gõ [FLOOR] và nhấn Enter khi xe đã đặt an toàn trên sàn: "
                ).strip().upper()
                if ans == "FLOOR":
                    floor_confirmed = True
                    floor_source = "tty"
            except EOFError:
                pass
        elif confirm_on_floor:
            floor_confirmed = True
            floor_source = "cli"

        if not floor_confirmed:
            results["tests"]["floor_ccw_gyro"] = {
                "status": "ABORTED_FLOOR_NOT_CONFIRMED",
                "confirmation_source": floor_source,
                "pass": False,
            }
            print(f"      {RED}HỦY BƯỚC SÀN: Chưa xác nhận đặt xe xuống sàn (--confirm-on-floor hoặc TTY) -> FAIL{RESET}")
            return

        w_turn = 2.0  # 2.0 rad/s -> v = 0.10 m/s per wheel -> omega = 0.50 rad/s (~28.6 deg/s)
        t_start = time.monotonic()
        prev_t = t_start
        turn_vl: list[float] = []
        turn_vr: list[float] = []
        turn_gz: list[float] = []
        integrated_yaw_rad = 0.0
        while True:
            now_t = time.monotonic()
            elapsed = now_t - t_start
            if elapsed >= 1.2:
                break
            client.send_cmd(-w_turn, w_turn)
            st = client.read_latest_state(0.05)
            if st:
                dt = now_t - prev_t
                prev_t = now_t
                integrated_yaw_rad += st["gyro_z"] * dt
                if elapsed >= 0.4:
                    turn_vl.append(st["vel_l"])
                    turn_vr.append(st["vel_r"])
                    turn_gz.append(st["gyro_z"])
            time.sleep(0.02)
        settle_zero(0.6)

        mean_t_vl = sum(turn_vl) / len(turn_vl) if turn_vl else 0.0
        mean_t_vr = sum(turn_vr) / len(turn_vr) if turn_vr else 0.0
        mean_t_gz = sum(turn_gz) / len(turn_gz) if turn_gz else 0.0
        yaw_deg = math.degrees(integrated_yaw_rad)
        floor_gyro_pass = len(turn_gz) >= 8 and evaluate_floor_ccw_gyro_check(
            mean_t_vl, mean_t_vr, mean_t_gz, yaw_deg, w_turn
        )
        results["tests"]["floor_ccw_gyro"] = {
            "mean_vl": mean_t_vl,
            "mean_vr": mean_t_vr,
            "mean_gyro_z": mean_t_gz,
            "integrated_yaw_deg": yaw_deg,
            "confirmation_source": floor_source,
            "pass": floor_gyro_pass,
        }
        print(
            f"      CCW Turn: L={mean_t_vl:.2f}, R={mean_t_vr:.2f}, Gyro Z={mean_t_gz:.3f} rad/s, "
            f"Yaw={yaw_deg:.1f} deg (source={floor_source}) -> {GREEN + 'PASS' if floor_gyro_pass else RED + 'FAIL'}{RESET}"
        )

    if floor_step7_only:
        results["mode"] = "floor_step7_only"
        settle_zero(0.2)
        run_step7_floor_gyro(True)
        raw_sock.close()
        all_pass = bool(results["tests"]) and all(t.get("pass", False) for t in results["tests"].values())
        results["status"] = "PASS" if all_pass else "FAIL"
        print("\n" + "=" * 80)
        if all_pass:
            print(f"   KẾT LUẬN STEP 7 TRÊN SÀN: {BOLD}{GREEN}PASS{RESET}")
        else:
            print(f"   KẾT LUẬN STEP 7 TRÊN SÀN: {BOLD}{RED}FAIL{RESET}")
        print("=" * 80 + "\n")
        return results

    # 1. Forward step (+0.20 m/s for 2.0s, evaluate steady-state window 0.8s..2.0s)
    print(f"\n[1/7] [KÊ BÁNH] Chạy thử tiến thẳng (+0.20 m/s = {w_target:.2f} rad/s)...")
    t_start = time.monotonic()
    vels_l: list[float] = []
    vels_r: list[float] = []
    while True:
        elapsed = time.monotonic() - t_start
        if elapsed >= 2.0:
            break
        client.send_cmd(w_target, w_target)
        st = client.read_latest_state(0.05)
        if st and elapsed >= 0.8:
            vels_l.append(st["vel_l"])
            vels_r.append(st["vel_r"])
        time.sleep(0.02)

    settle_zero(0.6)
    mean_vl = sum(vels_l) / len(vels_l) if vels_l else 0.0
    mean_vr = sum(vels_r) / len(vels_r) if vels_r else 0.0
    step_forward_pass = (
        len(vels_l) >= 10
        and abs(mean_vl - w_target) < 0.8
        and abs(mean_vr - w_target) < 0.8
    )
    results["tests"]["step_forward"] = {
        "samples": len(vels_l),
        "target_w": w_target,
        "mean_vl": mean_vl,
        "mean_vr": mean_vr,
        "pass": step_forward_pass,
    }
    print(
        f"      Vận tốc đo được (n={len(vels_l)}): L={mean_vl:.2f} rad/s, R={mean_vr:.2f} rad/s -> "
        f"{GREEN + 'PASS' if step_forward_pass else RED + 'FAIL'}{RESET}"
    )

    # 2. Reverse step (-0.20 m/s for 2.0s, evaluate steady-state window 0.8s..2.0s)
    print(f"\n[2/7] [KÊ BÁNH] Chạy thử lùi (-0.20 m/s = {-w_target:.2f} rad/s)...")
    t_start = time.monotonic()
    vels_l, vels_r = [], []
    while True:
        elapsed = time.monotonic() - t_start
        if elapsed >= 2.0:
            break
        client.send_cmd(-w_target, -w_target)
        st = client.read_latest_state(0.05)
        if st and elapsed >= 0.8:
            vels_l.append(st["vel_l"])
            vels_r.append(st["vel_r"])
        time.sleep(0.02)

    settle_zero(0.6)
    mean_vl = sum(vels_l) / len(vels_l) if vels_l else 0.0
    mean_vr = sum(vels_r) / len(vels_r) if vels_r else 0.0
    step_reverse_pass = (
        len(vels_l) >= 10
        and abs(mean_vl + w_target) < 0.8
        and abs(mean_vr + w_target) < 0.8
    )
    results["tests"]["step_reverse"] = {
        "samples": len(vels_l),
        "target_w": -w_target,
        "mean_vl": mean_vl,
        "mean_vr": mean_vr,
        "pass": step_reverse_pass,
    }
    print(
        f"      Vận tốc đo được (n={len(vels_l)}): L={mean_vl:.2f} rad/s, R={mean_vr:.2f} rad/s -> "
        f"{GREEN + 'PASS' if step_reverse_pass else RED + 'FAIL'}{RESET}"
    )

    # 3. Physical Wheel Mapping check on blocks (command ONLY left wheel: CMD,w_target,0.0)
    print("\n[3/7] [KÊ BÁNH] Kiểm tra ánh xạ bánh vật lý (WHEEL_MAP)...")
    t_start = time.monotonic()
    left_only_l: list[float] = []
    left_only_r: list[float] = []
    while True:
        elapsed = time.monotonic() - t_start
        if elapsed >= 1.5:
            break
        client.send_cmd(w_target, 0.0)
        st = client.read_latest_state(0.05)
        if st and elapsed >= 0.6:
            left_only_l.append(st["vel_l"])
            left_only_r.append(st["vel_r"])
        time.sleep(0.02)
    settle_zero(0.6)

    mean_lo_l = sum(left_only_l) / len(left_only_l) if left_only_l else 0.0
    mean_lo_r = sum(left_only_r) / len(left_only_r) if left_only_r else 0.0

    obs_wheel: str | None = None
    obs_source = "unverified"
    if sys.stdin.isatty():
        try:
            ans = input("      [XÁC NHẬN VẬT LÝ] Bánh nào trên xe vừa thực sự quay? Nhập [L/R]: ").strip().upper()
            if ans in ("L", "R"):
                obs_wheel = ans
                obs_source = "tty"
        except EOFError:
            pass
    elif observed_spinning_wheel is not None:
        obs_wheel = observed_spinning_wheel.strip().upper()
        obs_source = "cli"

    wheel_map_pass = len(left_only_l) >= 8 and evaluate_wheel_map_check(
        mean_lo_l, mean_lo_r, w_target, obs_wheel
    )
    results["tests"]["wheel_map_physical"] = {
        "left_only_vl": mean_lo_l,
        "left_only_vr": mean_lo_r,
        "observed_spinning_wheel": obs_wheel if obs_wheel else "UNVERIFIED",
        "confirmation_source": obs_source,
        "pass": wheel_map_pass,
    }
    print(
        f"      Telemetry L={mean_lo_l:.2f}, R={mean_lo_r:.2f} | Bánh quan sát={obs_wheel or 'UNVERIFIED'} "
        f"(source={obs_source}) -> {GREEN + 'PASS' if wheel_map_pass else RED + 'FAIL'}{RESET}"
    )

    # 4. Spine Command Watchdog Cutoff (120ms spine timeout + D2_VEL soft-stop) & Coast Tau measurement
    print("\n[4/7] [KÊ BÁNH] Kiểm tra Spine Command Watchdog Cutoff (120ms) & đo hằng số thời gian thả trôi (tau)...")
    t_start = time.monotonic()
    pre_vel_l = 0.0
    pre_vel_r = 0.0
    while time.monotonic() - t_start < 1.2:
        client.send_cmd(w_target, w_target)
        st = client.read_latest_state(0.05)
        if st:
            pre_vel_l = st["vel_l"]
            pre_vel_r = st["vel_r"]
        time.sleep(0.02)

    reached_motion = (pre_vel_l >= 0.5 * w_target) and (pre_vel_r >= 0.5 * w_target)
    v0_mean = 0.5 * (pre_vel_l + pre_vel_r)
    tau_threshold = v0_mean / math.e  # 36.8% of initial speed
    t_disconnect = time.monotonic()
    cutoff_time_ms: float | None = None
    coast_decay_1e_ms: float | None = None
    while time.monotonic() - t_disconnect < 0.8:
        st = client.wait_next_fresh_state(0.05)
        if st:
            now_dt_ms = (time.monotonic() - t_disconnect) * 1000.0
            v_cur = 0.5 * (abs(st["vel_l"]) + abs(st["vel_r"]))
            if reached_motion and coast_decay_1e_ms is None and v_cur <= tau_threshold:
                coast_decay_1e_ms = now_dt_ms
            if abs(st["vel_l"]) < 0.15 and abs(st["vel_r"]) < 0.15:
                cutoff_time_ms = now_dt_ms
                break

    watchdog_pass = evaluate_watchdog_cutoff(reached_motion, cutoff_time_ms, limit_ms=450.0)
    results["tests"]["spine_cmd_watchdog_cutoff"] = {
        "reached_motion": reached_motion,
        "pre_vel_l": pre_vel_l,
        "pre_vel_r": pre_vel_r,
        "coast_to_1_over_e_ms": coast_decay_1e_ms,
        "cutoff_time_ms": cutoff_time_ms,
        "limit_ms": 450.0,
        "pass": watchdog_pass,
    }
    cutoff_str = f"{cutoff_time_ms:.1f} ms" if cutoff_time_ms is not None else "TIMEOUT"
    tau_str = f"{coast_decay_1e_ms:.1f} ms" if coast_decay_1e_ms is not None else "N/A"
    print(
        f"      Pre-vel=({pre_vel_l:.2f}, {pre_vel_r:.2f}), 1/e decay={tau_str}, Cutoff={cutoff_str} (<= 450ms) -> "
        f"{GREEN + 'PASS' if watchdog_pass else RED + 'FAIL'}{RESET}"
    )

    # 5. Immediate '!' / ESTOP latching test & explicit RESET_ESTOP
    print("\n[5/7] [KÊ BÁNH] Kiểm tra phanh khẩn cấp chốt cứng ('!' / ESTOP) & mở chốt RESET_ESTOP...")
    t_start = time.monotonic()
    estop_pre_l = 0.0
    estop_pre_r = 0.0
    while time.monotonic() - t_start < 1.2:
        client.send_cmd(w_target, w_target)
        st = client.read_latest_state(0.05)
        if st:
            estop_pre_l = st["vel_l"]
            estop_pre_r = st["vel_r"]
        time.sleep(0.02)

    estop_reached_motion = (estop_pre_l >= 0.5 * w_target) and (estop_pre_r >= 0.5 * w_target)
    t_estop = time.monotonic()
    client.send_line("ESTOP")
    estop_time_ms: float | None = None
    filtered_vel_ms: float | None = None
    prev_st_t = t_estop
    prev_pos_l = estop_pre_pos_l = 0.0
    prev_pos_r = estop_pre_pos_r = 0.0
    has_prev_pos = False
    still_streak = 0
    candidate_stop_ms: float | None = None
    while time.monotonic() - t_estop < 0.6:
        st = client.wait_next_fresh_state(0.05)
        if not st:
            continue
        now_s = time.monotonic()
        if estop_time_ms is None:
            if st.get("esp_state") != "IDLE":
                prev_pos_l = st["pos_l"]
                prev_pos_r = st["pos_r"]
                prev_st_t = now_s
                has_prev_pos = True
                still_streak = 0
                candidate_stop_ms = None
            elif not has_prev_pos:
                prev_pos_l = st["pos_l"]
                prev_pos_r = st["pos_r"]
                prev_st_t = now_s
                has_prev_pos = True
            else:
                dt_s = now_s - prev_st_t
                if dt_s >= 0.015:
                    inst_vl = abs(st["pos_l"] - prev_pos_l) / dt_s
                    inst_vr = abs(st["pos_r"] - prev_pos_r) / dt_s
                    if inst_vl < 0.15 and inst_vr < 0.15:
                        if still_streak == 0:
                            candidate_stop_ms = (now_s - t_estop) * 1000.0
                        still_streak += 1
                        if still_streak >= 2:
                            estop_time_ms = candidate_stop_ms
                    else:
                        still_streak = 0
                        candidate_stop_ms = None
                    prev_pos_l = st["pos_l"]
                    prev_pos_r = st["pos_r"]
                    prev_st_t = now_s

        if filtered_vel_ms is None and abs(st["vel_l"]) < 0.15 and abs(st["vel_r"]) < 0.15:
            filtered_vel_ms = (now_s - t_estop) * 1000.0
        estop_pre_pos_l = st["pos_l"]
        estop_pre_pos_r = st["pos_r"]
        if estop_time_ms is not None and filtered_vel_ms is not None:
            break

    # Verify ESTOP stays latched for > 0.45s even while streaming non-zero CMD
    latched_while_cmd = True
    t_latch_check = time.monotonic()
    while time.monotonic() - t_latch_check < 0.45:
        client.send_cmd(w_target, w_target)
        st = client.read_latest_state(0.05)
        if st and (
            abs(st["vel_l"]) > 0.25
            or abs(st["vel_r"]) > 0.25
            or abs(st["pos_l"] - estop_pre_pos_l) > 0.05
            or abs(st["pos_r"] - estop_pre_pos_r) > 0.05
        ):
            latched_while_cmd = False
        time.sleep(0.02)

    client.send_line("RESET_ESTOP")
    settle_zero(0.3)

    estop_pass = (
        evaluate_watchdog_cutoff(estop_reached_motion, estop_time_ms, limit_ms=250.0)
        and latched_while_cmd
    )
    results["tests"]["estop_cutoff_and_latch"] = {
        "reached_motion": estop_reached_motion,
        "cutoff_time_ms": estop_time_ms,
        "filtered_vel_cutoff_ms": filtered_vel_ms,
        "latched_while_cmd": latched_while_cmd,
        "limit_ms": 250.0,
        "pass": estop_pass,
    }
    estop_str = f"{estop_time_ms:.1f} ms" if estop_time_ms is not None else "TIMEOUT"
    filt_str = f"{filtered_vel_ms:.1f} ms" if filtered_vel_ms is not None else "TIMEOUT"
    print(
        f"      Thời gian phanh '!': {estop_str} (encoder dừng + IDLE, <= 250ms; lọc RPM={filt_str}), "
        f"Chốt giữ={latched_while_cmd} -> {GREEN + 'PASS' if estop_pass else RED + 'FAIL'}{RESET}"
    )

    # 6. Round-trip latency & zero-drop health check (plus optional soak test) WHILE STILL ON BLOCKS
    soak_label = f" + Soak {soak_seconds:.0f}s (KÊ BÁNH)" if soak_seconds > 0 else ""
    print(f"\n[6/7] [KÊ BÁNH] Đo Round-Trip Latency & Kiểm tra mất gói (tx_dropped / t_seq_drops){soak_label}...")
    blocks_confirmed = True
    blocks_source = "not_required"
    if soak_seconds > 0:
        blocks_confirmed = False
        blocks_source = "unverified"
        if sys.stdin.isatty():
            try:
                ans = input(
                    "      [AN TOÀN SOAK] Xác nhận xe ĐANG ĐƯỢC KÊ BÁNH LƠ LỬNG trước khi chạy soak? Nhập [YES]: "
                ).strip().upper()
                if ans == "YES":
                    blocks_confirmed = True
                    blocks_source = "tty"
            except EOFError:
                pass
        elif confirm_on_blocks:
            blocks_confirmed = True
            blocks_source = "cli"

    if soak_seconds > 0 and not blocks_confirmed:
        results["tests"]["latency_and_health"] = {
            "status": "ABORTED_SOAK_NOT_CONFIRMED_ON_BLOCKS",
            "confirmation_source": blocks_source,
            "pass": False,
        }
        print(f"      {RED}HỦY SOAK: Chưa xác nhận xe đang kê bánh (--confirm-on-blocks hoặc TTY) -> FAIL{RESET}")
    else:
        client.send_line("DIAG")
        time.sleep(0.10)
        latencies: list[float] = []
        last_st: dict[str, Any] | None = None
        t_soak_start = time.monotonic()
        i = 0
        while True:
            if soak_seconds > 0:
                if (time.monotonic() - t_soak_start) >= soak_seconds and (i % 400) == 0:
                    break
            elif i >= 30:
                break
            client.drain_rx()
            t0 = time.monotonic()
            if soak_seconds > 0:
                wl_s, wr_s = compute_soak_command(i, 2.5)
                client.send_cmd(wl_s, wr_s)
            else:
                client.send_cmd(0.0, 0.0)
            st = client.wait_next_fresh_state(0.05)
            if st is not None:
                latencies.append((time.monotonic() - t0) * 1000.0)
                last_st = st
            i += 1
            time.sleep(0.005)

        if soak_seconds > 0:
            settle_zero(0.5)
            client.send_line("DIAG")
            time.sleep(0.10)
            st_final = client.read_latest_state(0.10)
            if st_final is not None:
                last_st = st_final

        soak_elapsed_s = time.monotonic() - t_soak_start
        avg_lat = sum(latencies) / len(latencies) if latencies else 999.0
        p95_lat = sorted(latencies)[int(len(latencies) * 0.95)] if latencies else 999.0
        tx_dropped = last_st["tx_dropped"] if last_st else -1
        t_seq_drops = last_st["t_seq_drops"] if last_st else -1
        esp_fault = last_st["esp_fault"] if last_st else -1
        latency_pass = (
            len(latencies) >= 25
            and p95_lat <= 50.0
            and tx_dropped == 0
            and t_seq_drops == 0
            and esp_fault == 0
        )
        results["tests"]["latency_and_health"] = {
            "samples": len(latencies),
            "soak_elapsed_s": soak_elapsed_s,
            "confirmation_source": blocks_source,
            "mean_ms": avg_lat,
            "p95_ms": p95_lat,
            "limit_ms": 50.0,
            "tx_dropped": tx_dropped,
            "t_seq_drops": t_seq_drops,
            "esp_fault": esp_fault,
            "pass": latency_pass,
        }
        print(
            f"      Latency (n={len(latencies)}): Mean={avg_lat:.2f} ms, P95={p95_lat:.2f} ms | "
            f"tx_dropped={tx_dropped}, t_seq_drops={t_seq_drops}, fault={esp_fault} -> "
            f"{GREEN + 'PASS' if latency_pass else RED + 'FAIL'}{RESET}"
        )

    # 7. LAST STEP: On-Floor CCW ~30 deg Low-Speed Turn Gyro Z sign verification
    run_step7_floor_gyro(run_floor_gyro)

    raw_sock.close()

    all_pass = bool(results["tests"]) and all(t.get("pass", False) for t in results["tests"].values())
    results["status"] = "PASS" if all_pass else "FAIL"

    print("\n" + "=" * 80)
    if all_pass:
        print(f"   KẾT LUẬN BENCH & FLOOR TEST: {BOLD}{GREEN}ĐẠT CHUẨN AN TOÀN THỰC ĐỊA (ALL PASS){RESET}")
    else:
        print(f"   KẾT LUẬN BENCH & FLOOR TEST: {BOLD}{RED}CHƯA ĐẠT ĐỦ ĐIỀU KIỆN CHẠY NAV2 (FAIL){RESET}")
    print("=" * 80 + "\n")

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Bench & floor test for Robot ADAM hardware & safety.")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Host running adam_spine.")
    parser.add_argument("--port", type=int, default=9090, help="Port of adam_spine bridge.")
    parser.add_argument("--json-out", type=str, default=None, help="Save report to JSON file.")
    parser.add_argument(
        "--observed-spinning-wheel",
        type=str,
        choices=["L", "R", "l", "r"],
        default=None,
        help="Non-TTY physical observation of which wheel spun during Step 3 (L or R).",
    )
    parser.add_argument(
        "--confirm-on-blocks",
        action="store_true",
        help="Non-TTY confirmation that robot wheels are safely lifted on blocks for soak test.",
    )
    parser.add_argument(
        "--confirm-on-floor",
        action="store_true",
        help="Non-TTY confirmation that robot is placed on clear floor for Step 7 CCW Gyro test.",
    )
    parser.add_argument(
        "--skip-floor-gyro",
        action="store_true",
        help="Skip Step 7 on-floor CCW Gyro Z check (overall status remains FAIL until floor test is run).",
    )
    parser.add_argument(
        "--floor-step7",
        "--floor-step7-only",
        dest="floor_step7_only",
        action="store_true",
        help="Run ONLY Step 7 on-floor CCW ~30 deg Gyro Z spin-in-place check (skips Steps 1-6).",
    )
    parser.add_argument(
        "--soak",
        type=float,
        default=0.0,
        help="Soak duration in seconds while lifted on blocks (e.g. 600 for 10-minute zero-drop soak).",
    )
    args = parser.parse_args()

    res = run_bench_test(
        host=args.host,
        port=args.port,
        observed_spinning_wheel=args.observed_spinning_wheel,
        run_floor_gyro=not args.skip_floor_gyro,
        soak_seconds=args.soak,
        confirm_on_blocks=args.confirm_on_blocks,
        confirm_on_floor=args.confirm_on_floor,
        floor_step7_only=args.floor_step7_only,
    )
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=2)
        print(f"Đã lưu kết quả bài test vào: {args.json_out}")

    sys.exit(0 if res["status"] == "PASS" else 1)


if __name__ == "__main__":
    main()
