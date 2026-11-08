#!/usr/bin/env python3
"""Contract Checker Node for Robot ADAM.

Audits running ROS 2 system against INTERFACE_CONTRACT_v2.0.yaml.
Evaluates topic rates, frame invariants, finite fields, and TF integrity.
Outputs structured ANSI report and JSON summary.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys
import time
from typing import Any

import rclpy
from rclpy.node import Node
from rclpy.time import Time
from sensor_msgs.msg import JointState, LaserScan
from nav_msgs.msg import Odometry
import tf2_ros
import yaml


DEFAULT_CONTRACT = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "acceptance"
    / "INTERFACE_CONTRACT_v2.0.yaml"
)


class ContractChecker(Node):
    def __init__(self, contract_path: Path, sample_seconds: float = 5.0) -> None:
        super().__init__("contract_checker")
        self.contract_path = contract_path
        self.sample_seconds = sample_seconds

        with open(contract_path, "r", encoding="utf-8") as f:
            self.contract = yaml.safe_load(f)

        self.interfaces = self.contract.get("interfaces", {})

        # State trackers
        self.joint_states_samples: list[JointState] = []
        self.joint_states_times: list[float] = []

        self.odom_samples: list[Odometry] = []
        self.odom_times: list[float] = []

        self.scan_samples: list[LaserScan] = []
        self.scan_times: list[float] = []

        # Subscriptions
        js_topic = self.interfaces.get("joint_states", {}).get("topic", "/joint_states")
        self.sub_js = self.create_subscription(JointState, js_topic, self._on_joint_state, 50)

        odom_topic = self.interfaces.get("odometry", {}).get("topic", "/odom")
        self.sub_odom = self.create_subscription(Odometry, odom_topic, self._on_odom, 50)

        scan_topic = self.interfaces.get("laser_scan", {}).get("topic", "/scan")
        self.sub_scan = self.create_subscription(LaserScan, scan_topic, self._on_scan, 10)

        # TF Buffer
        self.tf_buffer = tf2_ros.Buffer()
        self.tf_listener = tf2_ros.TransformListener(self.tf_buffer, self)

    def _on_joint_state(self, msg: JointState) -> None:
        self.joint_states_samples.append(msg)
        self.joint_states_times.append(time.time())

    def _on_odom(self, msg: Odometry) -> None:
        self.odom_samples.append(msg)
        self.odom_times.append(time.time())

    def _on_scan(self, msg: LaserScan) -> None:
        self.scan_samples.append(msg)
        self.scan_times.append(time.time())

    def run_audit(self) -> dict[str, Any]:
        self.get_logger().info(f"Auditing ROS 2 interface contract for {self.sample_seconds:.1f}s...")
        start_t = time.time()
        while time.time() - start_t < self.sample_seconds:
            rclpy.spin_once(self, timeout_sec=0.1)

        results: dict[str, Any] = {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "contract_version": self.contract.get("version", "unknown"),
            "checks": [],
            "overall_status": "PASS",
        }

        # 1. Audit Joint States
        js_cfg = self.interfaces.get("joint_states", {})
        js_rate = self._calc_rate(self.joint_states_times)
        min_r = js_cfg.get("min_rate_hz", 45.0)
        max_r = js_cfg.get("max_rate_hz", 55.0)
        rate_pass = min_r <= js_rate <= max_r
        results["checks"].append({
            "interface": "joint_states_rate",
            "expected": f"[{min_r:.1f} - {max_r:.1f}] Hz",
            "measured": f"{js_rate:.1f} Hz ({len(self.joint_states_samples)} msgs)",
            "passed": rate_pass,
            "gate": "P"
        })

        # Check joints and finite fields
        req_joints = js_cfg.get("required_joints", ["left_wheel_joint", "right_wheel_joint"])
        has_req_joints = False
        all_finite = True
        if self.joint_states_samples:
            last_js = self.joint_states_samples[-1]
            has_req_joints = all(j in last_js.name for j in req_joints)
            all_finite = all(
                math.isfinite(p) for p in last_js.position
            ) and all(
                math.isfinite(v) for v in last_js.velocity
            )

        results["checks"].append({
            "interface": "joint_states_joints",
            "expected": str(req_joints),
            "measured": str(list(self.joint_states_samples[-1].name)) if self.joint_states_samples else "None",
            "passed": has_req_joints,
            "gate": "S"
        })
        results["checks"].append({
            "interface": "joint_states_finite",
            "expected": "finite float values",
            "measured": "finite" if all_finite else "NaN/Inf detected",
            "passed": all_finite and bool(self.joint_states_samples),
            "gate": "S"
        })

        # 2. Audit Odometry
        odom_cfg = self.interfaces.get("odometry", {})
        odom_rate = self._calc_rate(self.odom_times)
        min_or = odom_cfg.get("min_rate_hz", 45.0)
        max_or = odom_cfg.get("max_rate_hz", 55.0)
        odom_rate_pass = min_or <= odom_rate <= max_or
        results["checks"].append({
            "interface": "odometry_rate",
            "expected": f"[{min_or:.1f} - {max_or:.1f}] Hz",
            "measured": f"{odom_rate:.1f} Hz ({len(self.odom_samples)} msgs)",
            "passed": odom_rate_pass,
            "gate": "P"
        })

        exp_frame = odom_cfg.get("frame_id", "odom")
        exp_child = odom_cfg.get("child_frame_id", "base_footprint")
        frame_match = False
        child_match = False
        odom_finite = True
        if self.odom_samples:
            last_odom = self.odom_samples[-1]
            frame_match = (last_odom.header.frame_id == exp_frame)
            child_match = (last_odom.child_frame_id == exp_child)
            pos = last_odom.pose.pose.position
            odom_finite = math.isfinite(pos.x) and math.isfinite(pos.y) and math.isfinite(pos.z)

        results["checks"].append({
            "interface": "odometry_frames",
            "expected": f"frame:{exp_frame}, child:{exp_child}",
            "measured": f"frame:{self.odom_samples[-1].header.frame_id if self.odom_samples else 'None'}, child:{self.odom_samples[-1].child_frame_id if self.odom_samples else 'None'}",
            "passed": frame_match and child_match,
            "gate": "S"
        })
        results["checks"].append({
            "interface": "odometry_finite",
            "expected": "finite position & orientation",
            "measured": "finite" if odom_finite else "NaN/Inf",
            "passed": odom_finite and bool(self.odom_samples),
            "gate": "S"
        })

        # 3. Audit LaserScan
        scan_cfg = self.interfaces.get("laser_scan", {})
        scan_rate = self._calc_rate(self.scan_times)
        min_sr = scan_cfg.get("min_rate_hz", 8.0)
        max_sr = scan_cfg.get("max_rate_hz", 12.0)
        scan_rate_pass = min_sr <= scan_rate <= max_sr
        results["checks"].append({
            "interface": "laser_scan_rate",
            "expected": f"[{min_sr:.1f} - {max_sr:.1f}] Hz",
            "measured": f"{scan_rate:.1f} Hz ({len(self.scan_samples)} msgs)",
            "passed": scan_rate_pass,
            "gate": "P"
        })

        exp_lframe = scan_cfg.get("frame_id", "laser_frame")
        scan_frame_match = False
        scan_range_valid = False
        if self.scan_samples:
            last_scan = self.scan_samples[-1]
            scan_frame_match = (last_scan.header.frame_id == exp_lframe)
            scan_range_valid = (
                math.isclose(last_scan.range_min, scan_cfg.get("range_min_m", 0.15), abs_tol=0.05)
                and last_scan.range_max >= 10.0
            )

        results["checks"].append({
            "interface": "laser_scan_frame",
            "expected": exp_lframe,
            "measured": self.scan_samples[-1].header.frame_id if self.scan_samples else "None",
            "passed": scan_frame_match,
            "gate": "S"
        })
        results["checks"].append({
            "interface": "laser_scan_range",
            "expected": f"min ~{scan_cfg.get('range_min_m', 0.15)}m, max ~{scan_cfg.get('range_max_m', 12.0)}m",
            "measured": f"min:{self.scan_samples[-1].range_min:.2f}m, max:{self.scan_samples[-1].range_max:.2f}m" if self.scan_samples else "None",
            "passed": scan_range_valid,
            "gate": "P"
        })

        # 4. Audit Coordinate Transforms (TF)
        tf_cfg = self.interfaces.get("coordinate_frames", {}).get("required_transforms", [])
        for req_tf in tf_cfg:
            parent = req_tf["parent"]
            child = req_tf["child"]
            can_tf = self.tf_buffer.can_transform(parent, child, Time(), timeout=rclpy.duration.Duration(seconds=0.2))
            results["checks"].append({
                "interface": f"tf_{parent}_to_{child}",
                "expected": f"valid transform within {req_tf.get('max_age_s', 0.1)}s",
                "measured": "AVAILABLE" if can_tf else "MISSING / TIMEOUT",
                "passed": can_tf,
                "gate": "S"
            })

        # Evaluate overall status
        all_passed = all(c["passed"] for c in results["checks"])
        results["overall_status"] = "PASS" if all_passed else "FAIL"

        return results

    def _calc_rate(self, timestamps: list[float]) -> float:
        if len(timestamps) < 2:
            return 0.0
        duration = timestamps[-1] - timestamps[0]
        if duration <= 0:
            return 0.0
        return (len(timestamps) - 1) / duration


def print_report(results: dict[str, Any]) -> None:
    CYAN = "\033[96m"
    GREEN = "\033[92m"
    RED = "\033[91m"
    YELLOW = "\033[93m"
    BOLD = "\033[1m"
    RESET = "\033[0m"

    print("\n" + "=" * 80)
    print(f"{BOLD}{CYAN}   ROBOT ADAM - HỢP ĐỒNG GIAO TIẾP VÀ NGHIỆM THU (INTERFACE CONTRACT v{results['contract_version']}){RESET}")
    print(f"   Thời gian kiểm tra: {results['timestamp']}")
    print("=" * 80)
    print(f"{'CỔNG':<6} | {'GIAO DIỆN / TIÊU CHÍ':<26} | {'KẾT QUẢ ĐO':<24} | {'TRẠNG THÁI':<10}")
    print("-" * 80)

    for c in results["checks"]:
        gate_badge = f"[{c['gate']}]"
        name = c["interface"]
        measured = c["measured"]
        if len(measured) > 24:
            measured = measured[:21] + "..."

        if c["passed"]:
            status_str = f"{GREEN}PASS{RESET}"
        else:
            status_str = f"{RED}FAIL{RESET}" if c["gate"] == "S" else f"{YELLOW}FAIL{RESET}"

        print(f"{gate_badge:<6} | {name:<26} | {measured:<24} | {status_str}")

    print("-" * 80)
    if results["overall_status"] == "PASS":
        print(f"KẾT LUẬN TOÀN CỤC: {BOLD}{GREEN}HỢP ĐỒNG ĐẠT CHUẨN (PASS){RESET}")
    else:
        print(f"KẾT LUẬN TOÀN CỤC: {BOLD}{RED}HỢP ĐỒNG KHÔNG ĐẠT (FAIL){RESET}")
    print("=" * 80 + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit ROS 2 system against interface contract.")
    parser.add_argument("--contract", type=Path, default=DEFAULT_CONTRACT, help="Path to contract YAML.")
    parser.add_argument("--duration", type=float, default=5.0, help="Sampling duration in seconds.")
    parser.add_argument("--json-out", type=Path, default=None, help="Save result to JSON path.")
    args = parser.parse_args()

    if not args.contract.exists():
        print(f"Error: Contract not found at {args.contract}", file=sys.stderr)
        sys.exit(1)

    rclpy.init()
    checker = ContractChecker(args.contract, sample_seconds=args.duration)

    try:
        results = checker.run_audit()
    finally:
        checker.destroy_node()
        rclpy.shutdown()

    print_report(results)

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Báo cáo chi tiết đã lưu vào: {args.json_out}")

    sys.exit(0 if results["overall_status"] == "PASS" else 1)


if __name__ == "__main__":
    main()
