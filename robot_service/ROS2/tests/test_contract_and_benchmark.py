#!/usr/bin/env python3
"""Unit tests for Contract Checker & Benchmark Comparator."""

from pathlib import Path
import sys
import unittest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from benchmark_compare import compare_runs, generate_markdown_report


class TestContractAndBenchmark(unittest.TestCase):
    def setUp(self) -> None:
        self.contract_path = ROOT / "docs" / "acceptance" / "INTERFACE_CONTRACT_v2.0.yaml"
        self.baseline_path = ROOT / "docs" / "acceptance" / "BENCHMARK_BASELINE_v1.json"

    def test_contract_yaml_schema(self) -> None:
        self.assertTrue(self.contract_path.is_file(), f"Contract missing: {self.contract_path}")
        with open(self.contract_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)

        self.assertEqual(data.get("version"), "2.0")
        self.assertIn("interfaces", data)
        self.assertIn("joint_states", data["interfaces"])
        self.assertIn("odometry", data["interfaces"])
        self.assertIn("laser_scan", data["interfaces"])
        self.assertIn("safety", data)
        self.assertIn("benchmark_gates", data)

    def test_baseline_json_schema(self) -> None:
        self.assertTrue(self.baseline_path.is_file(), f"Baseline missing: {self.baseline_path}")
        import json
        with open(self.baseline_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        self.assertEqual(data.get("contract"), "BENCHMARK_BASELINE_S0")
        self.assertEqual(data.get("status"), "OFFICIALLY_LOCKED")
        self.assertIn("pillar_1_navigation_and_control", data)
        self.assertIn("pillar_2_ai_communication_and_interaction", data)

        res = compare_runs(data, data)
        self.assertEqual(res["overall_status"], "PASS")

    def test_benchmark_comparator_pass(self) -> None:
        run_data = {
            "metrics": {
                "collision_count": 0,
                "min_static_clearance_m": 0.12,
                "min_dynamic_clearance_m": 0.28,
                "command_latency_p95_ms": 110.0,
                "ate_position_m": 0.05,
                "goal_success_rate_pct": 100.0,
                "qwen_ttft_s": 0.75,
            }
        }
        baseline_data = {
            "metrics": {
                "command_latency_p95_ms": 100.0,
                "ate_position_m": 0.04,
            }
        }
        res = compare_runs(run_data, baseline_data)
        self.assertEqual(res["overall_status"], "PASS")

    def test_benchmark_comparator_safety_fail(self) -> None:
        run_data = {
            "metrics": {
                "collision_count": 1,  # Violation of [S]
                "min_static_clearance_m": 0.05,
            }
        }
        res = compare_runs(run_data)
        self.assertEqual(res["overall_status"], "FAIL")

    def test_benchmark_comparator_ratio_tolerance(self) -> None:
        # Latency is 180ms, threshold is 150ms -> Exceeds ratio 1.3x of 100ms baseline (180/100 = 1.8x)
        run_data = {
            "metrics": {
                "collision_count": 0,
                "command_latency_p95_ms": 180.0,
            }
        }
        baseline_data = {
            "metrics": {
                "command_latency_p95_ms": 100.0,
            }
        }
        res = compare_runs(run_data, baseline_data)
        self.assertEqual(res["overall_status"], "WARN")

    def test_markdown_report_generation(self) -> None:
        run_data = {"metrics": {"collision_count": 0, "ate_position_m": 0.04}}
        res = compare_runs(run_data)
        md = generate_markdown_report(res)
        self.assertIn("BÁO CÁO SO SÁNH ĐỐI CHIẾU SIM-TO-REAL", md)
        self.assertIn("collision_count", md)
        self.assertIn("PASS", md)


if __name__ == "__main__":
    unittest.main()
