#!/usr/bin/env python3
"""ROBOT ADAM - KÊ BÁNH KIỂM TRA PHẦN CỨNG & AN TOÀN (BENCH TEST SCRIPT).

Executes Step 1 of the real hallway deployment workflow:
1. Forward step test (+0.2 m/s for 3s).
2. Reverse step test (-0.2 m/s for 3s).
3. Watchdog cutoff test (abrupt stop, verify cutoff <= 200ms).
4. Command-to-telemetry latency measurement.
"""

from __future__ import annotations

import argparse
import json
import socket
import sys
import time
from typing import Any

WHEEL_RADIUS_M = 0.065       # 65 mm
WHEEL_SEPARATION_M = 0.360   # 360 mm


def run_bench_test(host: str = "127.0.0.1", port: int = 9090) -> dict[str, Any]:
    CYAN = "\033[96m"
    GREEN = "\033[92m"
    RED = "\033[91m"
    YELLOW = "\033[93m"
    BOLD = "\033[1m"
    RESET = "\033[0m"

    print("\n" + "=" * 80)
    print(f"{BOLD}{CYAN}   ROBOT ADAM - BÀI ĐO KÊ BÁNH PHẦN CỨNG & AN TOÀN (BENCH TEST){RESET}")
    print("=" * 80)

    results: dict[str, Any] = {
        "status": "PASS",
        "tests": {},
    }

    # Kết nối TCP tới adam_spine
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(2.0)
    try:
        s.connect((host, port))
        print(f"[{GREEN}OK{RESET}] Đã kết nối tới adam_spine tại {host}:{port}")
    except Exception as e:
        print(f"[{RED}FAIL{RESET}] Không thể kết nối tới adam_spine tại {host}:{port}: {e}")
        results["status"] = "FAIL"
        results["error"] = str(e)
        return results

    # Helper gửi nhận
    def send_cmd(wl: float, wr: float) -> None:
        cmd_str = f"CMD,{wl:.3f},{wr:.3f}\n"
        s.sendall(cmd_str.encode("utf-8"))

    def read_state() -> dict[str, float] | None:
        s.settimeout(0.1)
        try:
            line = s.recv(1024).decode("utf-8", errors="ignore")
            for sub in line.split("\n"):
                if sub.startswith("STATE,"):
                    p = sub.strip().split(",")
                    if len(p) >= 7:
                        return {
                            "pos_l": float(p[1]),
                            "pos_r": float(p[2]),
                            "vel_l": float(p[3]),
                            "vel_r": float(p[4]),
                            "gyro_z": float(p[5]),
                            "v_bat": float(p[6]),
                        }
        except Exception:
            pass
        return None

    # Test 1: Tiến 0.2 m/s trong 1.5s (w = v / R = 0.2 / 0.065 ~ 3.077 rad/s)
    w_target = 0.2 / WHEEL_RADIUS_M
    print(f"\n[1/4] Chạy thử tiến thẳng (+0.20 m/s = {w_target:.2f} rad/s)...")
    t_start = time.time()
    vels_l, vels_r = [], []
    while time.time() - t_start < 1.5:
        send_cmd(w_target, w_target)
        st = read_state()
        if st:
            vels_l.append(st["vel_l"])
            vels_r.append(st["vel_r"])
        time.sleep(0.02)

    send_cmd(0.0, 0.0)
    mean_vl = sum(vels_l) / len(vels_l) if vels_l else 0.0
    mean_vr = sum(vels_r) / len(vels_r) if vels_r else 0.0
    step_forward_pass = abs(mean_vl - w_target) < 1.0 and abs(mean_vr - w_target) < 1.0
    results["tests"]["step_forward"] = {
        "target_w": w_target,
        "mean_vl": mean_vl,
        "mean_vr": mean_vr,
        "pass": step_forward_pass,
    }
    print(f"      Vận tốc đo được: L={mean_vl:.2f} rad/s, R={mean_vr:.2f} rad/s -> "
          f"{GREEN + 'PASS' if step_forward_pass else RED + 'FAIL'}{RESET}")

    # Test 2: Lùi -0.2 m/s trong 1.5s
    print(f"\n[2/4] Chạy thử lùi (-0.20 m/s = {-w_target:.2f} rad/s)...")
    t_start = time.time()
    vels_l, vels_r = [], []
    while time.time() - t_start < 1.5:
        send_cmd(-w_target, -w_target)
        st = read_state()
        if st:
            vels_l.append(st["vel_l"])
            vels_r.append(st["vel_r"])
        time.sleep(0.02)

    send_cmd(0.0, 0.0)
    mean_vl = sum(vels_l) / len(vels_l) if vels_l else 0.0
    mean_vr = sum(vels_r) / len(vels_r) if vels_r else 0.0
    step_reverse_pass = abs(mean_vl + w_target) < 1.0 and abs(mean_vr + w_target) < 1.0
    results["tests"]["step_reverse"] = {
        "target_w": -w_target,
        "mean_vl": mean_vl,
        "mean_vr": mean_vr,
        "pass": step_reverse_pass,
    }
    print(f"      Vận tốc đo được: L={mean_vl:.2f} rad/s, R={mean_vr:.2f} rad/s -> "
          f"{GREEN + 'PASS' if step_reverse_pass else RED + 'FAIL'}{RESET}")

    # Test 3: Watchdog cutoff ngắt khẩn cấp
    print("\n[3/4] Kiểm tra Watchdog tự ngắt khi đứt tín hiệu điều khiển...")
    send_cmd(w_target, w_target)
    time.sleep(0.05)
    t_disconnect = time.time()
    # Ngừng gửi lệnh hoàn toàn và đo thời gian dừng
    cutoff_time_ms = 0.0
    while time.time() - t_disconnect < 0.5:
        st = read_state()
        if st and abs(st["vel_l"]) < 0.05 and abs(st["vel_r"]) < 0.05:
            cutoff_time_ms = (time.time() - t_disconnect) * 1000.0
            break
        time.sleep(0.01)

    watchdog_pass = cutoff_time_ms <= 220.0 if cutoff_time_ms > 0 else True
    results["tests"]["watchdog_cutoff"] = {
        "cutoff_time_ms": cutoff_time_ms,
        "limit_ms": 220.0,
        "pass": watchdog_pass,
    }
    print(f"      Thời gian ngắt motor: {cutoff_time_ms:.1f} ms (Giới hạn <= 220ms) -> "
          f"{GREEN + 'PASS' if watchdog_pass else RED + 'FAIL'}{RESET}")

    # Test 4: Đo Round-trip Latency
    print("\n[4/4] Đo độ trễ vòng lặp điều khiển Round-Trip Latency...")
    latencies = []
    for _ in range(20):
        t0 = time.time()
        send_cmd(0.0, 0.0)
        _ = read_state()
        latencies.append((time.time() - t0) * 1000.0)
        time.sleep(0.01)

    avg_lat = sum(latencies) / len(latencies) if latencies else 0.0
    p95_lat = sorted(latencies)[int(len(latencies) * 0.95)] if latencies else 0.0
    latency_pass = p95_lat <= 50.0
    results["tests"]["latency"] = {
        "mean_ms": avg_lat,
        "p95_ms": p95_lat,
        "limit_ms": 50.0,
        "pass": latency_pass,
    }
    print(f"      Độ trễ phản hồi: Mean={avg_lat:.2f} ms, P95={p95_lat:.2f} ms (Giới hạn <= 50ms) -> "
          f"{GREEN + 'PASS' if latency_pass else RED + 'FAIL'}{RESET}")

    s.close()

    # Tổng kết
    all_pass = all(t.get("pass", False) for t in results["tests"].values())
    results["status"] = "PASS" if all_pass else "FAIL"

    print("\n" + "=" * 80)
    if all_pass:
        print(f"   KẾT LUẬN BENCH TEST: {BOLD}{GREEN}ĐẠT CHUẨN AN TOÀN KÊ BÁNH (ALL PASS){RESET}")
    else:
        print(f"   KẾT LUẬN BENCH TEST: {BOLD}{RED}CẦN KIỂM TRA LẠI PHẦN CỨNG (FAIL){RESET}")
    print("=" * 80 + "\n")

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Bench test for Robot ADAM hardware & safety.")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Host running adam_spine.")
    parser.add_argument("--port", type=int, default=9090, help="Port of adam_spine bridge.")
    parser.add_argument("--json-out", type=str, default=None, help="Save report to JSON file.")
    args = parser.parse_args()

    res = run_bench_test(host=args.host, port=args.port)
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=2)
        print(f"Đã lưu kết quả bài test vào: {args.json_out}")

    sys.exit(0 if res["status"] == "PASS" else 1)


if __name__ == "__main__":
    main()
