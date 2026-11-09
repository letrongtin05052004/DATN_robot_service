#!/usr/bin/env python3
"""Unit tests for Contract Checker & Benchmark Comparator (v1.1 R1-quater verification)."""

from pathlib import Path
import sys
import unittest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from benchmark_compare import (
    compare_runs,
    generate_markdown_report,
    load_protocol_yaml,
    calculate_wilson_ci,
)


class TestContractAndBenchmark(unittest.TestCase):
    def setUp(self) -> None:
        self.contract_path = ROOT / "docs" / "acceptance" / "INTERFACE_CONTRACT_v2.0.yaml"
        self.baseline_path = ROOT / "docs" / "acceptance" / "BENCHMARK_BASELINE_v1.json"
        self.protocol_path = ROOT / "docs" / "acceptance" / "benchmark_protocol_v1.1.yaml"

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

        res = compare_runs(data, data, scope="pillar1")
        self.assertEqual(res["overall_status"], "PASS")

    def test_x1_count_and_peak_evaluation(self) -> None:
        """X1: Script must properly evaluate stat='count' and stat='peak'. Count=0 -> PASS, Count=1 -> FAIL."""
        rules, deferred, _ = load_protocol_yaml(self.protocol_path)

        # 1. Zero data egress count=0 -> PASS
        pass_run = {
            "metrics": {
                "oos_to_cloud_leak_count": {"count": 0, "n": 500},
                "llm_vram_usage_gb": {"peak": 2.9, "n": 10},
            }
        }
        res_pass = compare_runs(pass_run, protocol_rules=rules, deferred_metrics=deferred, scope="pillar2", required_metrics=["oos_to_cloud_leak_count", "llm_vram_usage_gb"])
        eval_leak_pass = next(e for e in res_pass["evaluations"] if e["metric"] == "oos_to_cloud_leak_count")
        eval_vram_pass = next(e for e in res_pass["evaluations"] if e["metric"] == "llm_vram_usage_gb")
        self.assertTrue(eval_leak_pass["passed"])
        self.assertEqual(eval_leak_pass["status"], "PASS")
        self.assertTrue(eval_vram_pass["passed"])
        self.assertEqual(eval_vram_pass["status"], "PASS")

        # 2. Actual data egress count=1 (Safety violation) -> FAIL (not INCOMPLETE)
        fail_run = {
            "metrics": {
                "oos_to_cloud_leak_count": {"count": 1, "n": 500},
                "llm_vram_usage_gb": {"peak": 3.5, "n": 10},
            }
        }
        res_fail = compare_runs(fail_run, protocol_rules=rules, deferred_metrics=deferred, scope="pillar2", required_metrics=["oos_to_cloud_leak_count", "llm_vram_usage_gb"])
        eval_leak_fail = next(e for e in res_fail["evaluations"] if e["metric"] == "oos_to_cloud_leak_count")
        eval_vram_fail = next(e for e in res_fail["evaluations"] if e["metric"] == "llm_vram_usage_gb")
        self.assertFalse(eval_leak_fail["passed"])
        self.assertEqual(eval_leak_fail["status"], "FAIL")
        self.assertFalse(eval_vram_fail["passed"])
        self.assertEqual(eval_vram_fail["status"], "FAIL")
        self.assertEqual(res_fail["overall_status"], "FAIL")

    def test_x2_grand_tour_acceptance_pass(self) -> None:
        """X2: Grand Tour run summary schema must evaluate cleanly under scope='pillar1' and yield PASS."""
        tour_run = {
            "all_rounds_pass": True,
            "results": [
                {
                    "details": {
                        "m1": {"home_error_cm": 4.5},
                        "m2": {
                            "min_box_clearance_m": 0.15,
                            "min_person_clearance_m": 0.35,
                            "min_wall_clearance_m": 0.20,
                        },
                        "m3": {
                            "actual_path_length_m": 41.5,
                            "nominal_length_m": 40.0,
                        },
                        "m4": {"recoveries": 0},
                    }
                }
            ],
        }
        res = compare_runs(tour_run, scope="pillar1")
        self.assertEqual(res["overall_status"], "PASS")
        self.assertEqual(len(res["missing_required"]), 0)

    def test_p2_binomial_k_greater_than_n_raises_value_error(self) -> None:
        """P2: calculate_wilson_ci must raise ValueError if k > n or k < 0."""
        with self.assertRaises(ValueError):
            calculate_wilson_ci(305, 300)
        with self.assertRaises(ValueError):
            calculate_wilson_ci(-1, 300)

    def test_scope_pillar2_does_not_require_nav(self) -> None:
        """Scope pillar2 must not require navigation metrics (e.g., collision_count)."""
        rules, deferred, _ = load_protocol_yaml(self.protocol_path)
        ai_run = {
            "metrics": {
                "sqlite_query_latency_ms": {"p95": 9.0, "n": 200},
                "chromadb_vector_latency_ms": {"p95": 85.0, "n": 50},
            }
        }
        res = compare_runs(ai_run, protocol_rules=rules, deferred_metrics=deferred, scope="pillar2", required_metrics=["sqlite_query_latency_ms", "chromadb_vector_latency_ms"])
        self.assertEqual(res["overall_status"], "PASS")
        missing_nav = [m for m in res["missing_required"] if "collision" in m or "clearance" in m]
        self.assertEqual(missing_nav, [])

    def test_n1_gate_100_pct_match_pass(self) -> None:
        """N1: Gates requiring 100% (match type) with k == n must PASS, even with large n (10000/10000)."""
        rules, deferred, _ = load_protocol_yaml(self.protocol_path)
        run = {
            "metrics": {
                "fallback_success_rate_pct": {"k": 10000, "n": 10000},
                "audio_ack_success_rate_pct": {"k": 10000, "n": 10000},
            }
        }
        res = compare_runs(run, protocol_rules=rules, deferred_metrics=deferred, scope="pillar2", required_metrics=["fallback_success_rate_pct", "audio_ack_success_rate_pct"])
        eval_fallback = next(e for e in res["evaluations"] if e["metric"] == "fallback_success_rate_pct")
        eval_audio = next(e for e in res["evaluations"] if e["metric"] == "audio_ack_success_rate_pct")
        self.assertTrue(eval_fallback["passed"])
        self.assertEqual(eval_fallback["status"], "PASS")
        self.assertTrue(eval_audio["passed"])
        self.assertEqual(eval_audio["status"], "PASS")

    def test_n2_missing_sample_count_yields_incomplete(self) -> None:
        """N2: Metric with min_samples must yield INCOMPLETE if n is not provided under protocol."""
        rules, deferred, _ = load_protocol_yaml(self.protocol_path)
        run = {
            "metrics": {
                "guard_oos_block_rate_pct": 99.5
            }
        }
        res = compare_runs(run, protocol_rules=rules, deferred_metrics=deferred, scope="pillar2", required_metrics=["guard_oos_block_rate_pct"])
        eval_guard = next(e for e in res["evaluations"] if e["metric"] == "guard_oos_block_rate_pct")
        self.assertFalse(eval_guard["passed"])
        self.assertEqual(eval_guard["status"], "INCOMPLETE")

    def test_n3_missing_required_stat_yields_incomplete(self) -> None:
        """N3: Metric requiring stat='p95' must yield INCOMPLETE if run only supplies 'mean'."""
        rules, deferred, _ = load_protocol_yaml(self.protocol_path)
        run = {
            "metrics": {
                "stt_google_latency_s": {"mean": 1.5, "n": 200}
            }
        }
        res = compare_runs(run, protocol_rules=rules, deferred_metrics=deferred, scope="pillar2", required_metrics=["stt_google_latency_s"])
        eval_stt = next(e for e in res["evaluations"] if e["metric"] == "stt_google_latency_s")
        self.assertFalse(eval_stt["passed"])
        self.assertEqual(eval_stt["status"], "INCOMPLETE")

    def test_n4_pillar_1_ratio_preserved(self) -> None:
        """N4: Pillar 1 metrics must preserve ratio comparison. ate_position_m = 0.09 vs baseline 0.062 (1.45x) must WARN."""
        import json
        with open(self.baseline_path, "r", encoding="utf-8") as f:
            baseline = json.load(f)

        run = {
            "metrics": {
                "ate_position_m": {"value": 0.09, "n": 5}
            }
        }
        res = compare_runs(run, baseline_data=baseline, scope="pillar1", required_metrics=["ate_position_m"])
        eval_ate = next(e for e in res["evaluations"] if e["metric"] == "ate_position_m")
        self.assertFalse(eval_ate["passed"])
        self.assertEqual(eval_ate["status"], "WARN")

    def test_p2_library_call_defaults_required_metrics(self) -> None:
        """P2: Calling compare_runs in library mode with protocol_rules but required_metrics=None must default to measured gates and return INCOMPLETE on empty run."""
        rules, deferred, _ = load_protocol_yaml(self.protocol_path)
        res = compare_runs({"metrics": {}}, protocol_rules=rules, deferred_metrics=deferred)
        self.assertNotEqual(res["overall_status"], "PASS")
        self.assertEqual(res["overall_status"], "INCOMPLETE")
        self.assertTrue(len(res["missing_required"]) > 0)

    def test_p1_4_wilson_ci_lower_bound_gate_d11_a(self) -> None:
        """P1-4: With D11(a) (N=400, threshold=99.0%), 395/400 (98.75%) gives wilson_low ~97.1% -> FAIL."""
        run = {
            "metrics": {
                "guard_oos_block_rate_pct": {"k": 395, "n": 400}
            }
        }
        rules, deferred, _ = load_protocol_yaml(self.protocol_path)
        res = compare_runs(run, protocol_rules=rules, deferred_metrics=deferred, scope="pillar2", required_metrics=["guard_oos_block_rate_pct"])
        eval_guard = next(e for e in res["evaluations"] if e["metric"] == "guard_oos_block_rate_pct")
        self.assertFalse(eval_guard["passed"])
        self.assertEqual(eval_guard["status"], "FAIL")

    def test_p2_6_deferred_na_has_passed_none(self) -> None:
        """P2-6: Deferred metrics marked as N/A must have passed=None (null in JSON), not True."""
        rules, deferred, _ = load_protocol_yaml(self.protocol_path)
        res = compare_runs(
            {"metrics": {"stt_google_latency_s": {"p95": 1.4, "n": 100}}},
            protocol_rules=rules,
            deferred_metrics=deferred,
            scope="pillar2",
        )
        eval_na = next(e for e in res["evaluations"] if e["metric"] == "vad_noise_floor_active_rms")
        self.assertEqual(eval_na["status"], "N/A")
        self.assertIsNone(eval_na["passed"])

    def test_p2_7_missing_type_in_protocol_raises_value_error(self) -> None:
        """P2-7: If a gate in protocol YAML omits 'type', load_protocol_yaml must raise ValueError."""
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as f:
            f.write("gates:\n  test_metric:\n    gate: 'P'\n    threshold: 10\n")
            tmp_path = Path(f.name)

        try:
            with self.assertRaises(ValueError):
                load_protocol_yaml(tmp_path)
        finally:
            if tmp_path.exists():
                tmp_path.unlink()

    def test_p2_8_required_and_deferred_conflict_raises_value_error(self) -> None:
        """P2-8: If a metric is both required and deferred, compare_runs must raise ValueError."""
        with self.assertRaises(ValueError):
            compare_runs(
                {"metrics": {}},
                deferred_metrics={"vad_noise_floor_active_rms"},
                required_metrics=["vad_noise_floor_active_rms"],
            )

    def test_markdown_report_generation(self) -> None:
        run_data = {"metrics": {"collision_count": 0, "ate_position_m": 0.04}}
        res = compare_runs(run_data, scope="pillar1", required_metrics=["collision_count", "ate_position_m"])
        md = generate_markdown_report(res)
        self.assertIn("BÁO CÁO SO SÁNH ĐỐI CHIẾU", md)
        self.assertIn("collision_count", md)
        self.assertIn("PASS", md)


if __name__ == "__main__":
    unittest.main()
