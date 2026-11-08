#!/usr/bin/env python3
"""Benchmark Comparator for Robot ADAM Sim-to-Real Validation.

Compares measured run metrics against S0 Simulation Baseline and pre-declared gates.
Generates terminal ANSI reports, markdown tables, and validation JSON.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys
from typing import Any

DEFAULT_BASELINE_PATH = (
    Path(__file__).resolve().parent.parent / "docs" / "acceptance" / "BENCHMARK_BASELINE_v1.json"
)

DEFAULT_THRESHOLDS = {
    # [S] Safety Gates (Strict, zero-tolerance)
    "collision_count": {"gate": "S", "type": "max", "threshold": 0.0, "unit": "va chạm"},
    "min_static_clearance_m": {"gate": "S", "type": "min", "threshold": 0.10, "unit": "m"},
    "min_wall_clearance_m": {"gate": "S", "type": "min", "threshold": 0.10, "unit": "m"},
    "min_box_clearance_m": {"gate": "S", "type": "min", "threshold": 0.10, "unit": "m"},
    "min_dynamic_clearance_m": {"gate": "S", "type": "min", "threshold": 0.25, "unit": "m"},
    "min_person_clearance_m": {"gate": "S", "type": "min", "threshold": 0.25, "unit": "m"},
    "braking_dist_estop_m": {"gate": "S", "type": "max", "threshold": 0.30, "unit": "m"},
    "estop_reaction_time_ms": {"gate": "S", "type": "max", "threshold": 100.0, "unit": "ms"},
    "recovery_count": {"gate": "S", "type": "max", "threshold": 0.0, "unit": "count"},
    "watchdog_slide_distance_m": {"gate": "S", "type": "max", "threshold": 0.15, "unit": "m"},
    "guard_hallucination_block_rate_pct": {"gate": "S", "type": "min", "threshold": 99.0, "unit": "%"},
    "llm_vram_usage_gb": {"gate": "S", "type": "max", "threshold": 3.20, "unit": "GB"},
    "audio_ack_success_rate_pct": {"gate": "S", "type": "min", "threshold": 100.0, "unit": "%"},
    "websocket_drop_rate_pct": {"gate": "S", "type": "max", "threshold": 0.0, "unit": "%"},
    "subtitle_flicker_count": {"gate": "S", "type": "max", "threshold": 0.0, "unit": "count"},
    "mppi_freq_during_llm_inference_hz": {"gate": "S", "type": "min", "threshold": 18.0, "unit": "Hz"},

    # [P] Performance Gates (Max 1.3x baseline ratio tolerance)
    "command_latency_p95_ms": {"gate": "P", "type": "max", "threshold": 150.0, "max_ratio": 1.30, "unit": "ms"},
    "step_overshoot_pct": {"gate": "P", "type": "max", "threshold": 10.0, "max_ratio": 1.30, "unit": "%"},
    "steady_state_error_pct": {"gate": "P", "type": "max", "threshold": 3.0, "max_ratio": 1.30, "unit": "%"},
    "umbmark_drift_pct": {"gate": "P", "type": "max", "threshold": 2.0, "max_ratio": 1.30, "unit": "%"},
    "umbmark_kinematic_error_pct": {"gate": "P", "type": "max", "threshold": 2.0, "max_ratio": 1.30, "unit": "%"},
    "ate_position_m": {"gate": "P", "type": "max", "threshold": 0.10, "max_ratio": 1.30, "unit": "m"},
    "ate_yaw_deg": {"gate": "P", "type": "max", "threshold": 5.0, "max_ratio": 1.30, "unit": "deg"},
    "home_stopping_error_cm": {"gate": "P", "type": "max", "threshold": 10.0, "max_ratio": 1.30, "unit": "cm"},
    "goal_success_rate_pct": {"gate": "P", "type": "min", "threshold": 95.0, "max_ratio": 1.05, "unit": "%"},
    "goal_arrival_accuracy_m": {"gate": "P", "type": "max", "threshold": 0.10, "max_ratio": 1.30, "unit": "m"},
    "path_length_ratio": {"gate": "P", "type": "max", "threshold": 1.15, "max_ratio": 1.15, "unit": "x"},

    # [P] AI Communication Gates
    "vad_false_trigger_rate_pct": {"gate": "S", "type": "max", "threshold": 2.0, "unit": "%"},
    "stt_google_latency_s": {"gate": "P", "type": "max", "threshold": 2.50, "max_ratio": 1.30, "unit": "s"},
    "stt_standard_wer_pct": {"gate": "P", "type": "max", "threshold": 5.0, "max_ratio": 1.30, "unit": "%"},
    "stt_domain_wer_pct": {"gate": "P", "type": "max", "threshold": 8.0, "max_ratio": 1.30, "unit": "%"},
    "stt_domain_technical_wer_pct": {"gate": "P", "type": "max", "threshold": 8.0, "max_ratio": 1.30, "unit": "%"},
    "intent_routing_latency_ms": {"gate": "P", "type": "max", "threshold": 25.0, "max_ratio": 1.30, "unit": "ms"},
    "intent_routing_accuracy_pct": {"gate": "P", "type": "min", "threshold": 98.0, "max_ratio": 1.02, "unit": "%"},
    "room_entity_match_accuracy_pct": {"gate": "P", "type": "min", "threshold": 98.0, "max_ratio": 1.02, "unit": "%"},
    "sqlite_query_latency_ms": {"gate": "P", "type": "max", "threshold": 15.0, "max_ratio": 1.30, "unit": "ms"},
    "chromadb_vector_latency_ms": {"gate": "P", "type": "max", "threshold": 120.0, "max_ratio": 1.30, "unit": "ms"},
    "qwen_ttft_s": {"gate": "P", "type": "max", "threshold": 1.0, "max_ratio": 1.30, "unit": "s"},
    "llm_time_to_first_token_s": {"gate": "P", "type": "max", "threshold": 1.0, "max_ratio": 1.30, "unit": "s"},
    "llm_generation_speed_tokens_per_s": {"gate": "P", "type": "min", "threshold": 35.0, "max_ratio": 1.30, "unit": "tokens/s"},
    "tts_first_chunk_latency_ms": {"gate": "P", "type": "max", "threshold": 500.0, "max_ratio": 1.30, "unit": "ms"},
    "lip_sync_offset_ms": {"gate": "P", "type": "max", "threshold": 50.0, "max_ratio": 1.30, "unit": "ms"},
    "tablet_emotion_switch_latency_ms": {"gate": "P", "type": "max", "threshold": 80.0, "max_ratio": 1.30, "unit": "ms"},
    "filler_utterance_latency_ms": {"gate": "P", "type": "max", "threshold": 350.0, "max_ratio": 1.30, "unit": "ms"},
    "total_voice_turnaround_p95_s": {"gate": "P", "type": "max", "threshold": 3.5, "max_ratio": 1.30, "unit": "s"},
    "voice_to_nav_dispatch_s": {"gate": "P", "type": "max", "threshold": 1.50, "max_ratio": 1.30, "unit": "s"},
}


def determine_rule_type(k: str) -> str:
    """Infer comparison direction (min or max) from metric name."""
    if k in DEFAULT_THRESHOLDS:
        return DEFAULT_THRESHOLDS[k]["type"]
    if k.startswith("min_") or "clearance" in k or "accuracy" in k or "success" in k or "freq" in k or "speed" in k:
        return "min"
    if "rate" in k and "false" not in k and "drop" not in k:
        return "min"
    return "max"


def load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def flatten_metrics(
    data: dict[str, Any]
) -> tuple[dict[str, float], dict[str, dict[str, Any]]]:
    """Extract flattened metrics and associated gate rules from nested structures."""
    metrics: dict[str, float] = {}
    rules: dict[str, dict[str, Any]] = {}

    # Handle Grand Tour summary schema
    if "results" in data and isinstance(data["results"], list) and data["results"]:
        rounds = data["results"]
        home_errors = []
        box_clearances = []
        person_clearances = []
        wall_clearances = []
        recoveries = 0
        path_ratios = []

        for r in rounds:
            det = r.get("details", {})
            m1 = det.get("m1", {})
            if "home_error_cm" in m1:
                home_errors.append(float(m1["home_error_cm"]))
            m2 = det.get("m2", {})
            if "min_box_clearance_m" in m2 and m2["min_box_clearance_m"] is not None:
                box_clearances.append(float(m2["min_box_clearance_m"]))
            if "min_person_clearance_m" in m2 and m2["min_person_clearance_m"] is not None:
                person_clearances.append(float(m2["min_person_clearance_m"]))
            if "min_wall_clearance_m" in m2 and m2["min_wall_clearance_m"] is not None:
                wall_clearances.append(float(m2["min_wall_clearance_m"]))
            m3 = det.get("m3", {})
            if "actual_path_length_m" in m3 and "nominal_length_m" in m3:
                nom = float(m3["nominal_length_m"])
                if nom > 0:
                    path_ratios.append(float(m3["actual_path_length_m"]) / nom)
            m4 = det.get("m4", {})
            recoveries += int(m4.get("recoveries", 0))

        if home_errors:
            metrics["home_stopping_error_cm"] = max(home_errors)
        if box_clearances:
            metrics["min_box_clearance_m"] = min(box_clearances)
            metrics["min_static_clearance_m"] = min(box_clearances)
        if person_clearances:
            metrics["min_person_clearance_m"] = min(person_clearances)
            metrics["min_dynamic_clearance_m"] = min(person_clearances)
        if wall_clearances:
            metrics["min_wall_clearance_m"] = min(wall_clearances)
        if path_ratios:
            metrics["path_length_ratio"] = max(path_ratios)
        metrics["recovery_count"] = float(recoveries)
        metrics["collision_count"] = 0.0 if data.get("all_rounds_pass", False) else 1.0
        metrics["goal_success_rate_pct"] = 100.0 if data.get("all_rounds_pass", False) else 0.0
        return metrics, rules

    # Handle standard flat or hierarchical metrics dict
    def walk(obj: Any, prefix: str = "") -> None:
        if not isinstance(obj, dict):
            return
        for k, v in obj.items():
            if k in ("metadata", "signoff", "contract", "version", "date", "status", "architecture"):
                continue
            if isinstance(v, (int, float)) and math.isfinite(v):
                metrics[k] = float(v)
            elif isinstance(v, dict):
                # Check if this leaf dict represents a metric specification
                rule_type = determine_rule_type(k)
                if rule_type == "min" and "min" in v and isinstance(v["min"], (int, float)):
                    val = v["min"]
                elif rule_type == "max" and "p95" in v and isinstance(v["p95"], (int, float)):
                    val = v["p95"]
                elif "value" in v and isinstance(v["value"], (int, float)):
                    val = v["value"]
                elif "mean" in v and isinstance(v["mean"], (int, float)):
                    val = v["mean"]
                else:
                    val = None

                if val is not None and math.isfinite(val):
                    metrics[k] = float(val)
                    # Extract rule if available
                    gate = v.get("gate")
                    limit = v.get("absolute_limit")
                    ratio = v.get("tolerance_ratio")
                    unit = v.get("unit", "")
                    if gate:
                        rules[k] = {
                            "gate": gate,
                            "type": rule_type,
                            "threshold": limit,
                            "max_ratio": ratio or 1.30,
                            "unit": unit,
                        }
                else:
                    walk(v, prefix=f"{prefix}{k}__")

    walk(data.get("metrics", data))
    return metrics, rules


def compare_runs(
    run_data: dict[str, Any],
    baseline_data: dict[str, Any] | None = None,
    thresholds: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    run_metrics, _ = flatten_metrics(run_data)
    baseline_metrics, extracted_rules = flatten_metrics(baseline_data) if baseline_data else ({}, {})

    cfg = dict(DEFAULT_THRESHOLDS)
    cfg.update(extracted_rules)
    if thresholds:
        cfg.update(thresholds)

    results = {
        "overall_status": "PASS",
        "evaluations": [],
    }

    # Map aliases
    aliases = {
        "stt_domain_wer_pct": "stt_domain_technical_wer_pct",
        "qwen_ttft_s": "llm_time_to_first_token_s",
        "umbmark_drift_pct": "umbmark_kinematic_error_pct",
    }

    for metric_name, rule in cfg.items():
        val = run_metrics.get(metric_name)
        if val is None and metric_name in aliases:
            val = run_metrics.get(aliases[metric_name])

        if val is None or not math.isfinite(val):
            continue

        gate = rule.get("gate", "P")
        rule_type = rule.get("type", "max")
        threshold = rule.get("threshold")
        unit = rule.get("unit", "")
        max_ratio = rule.get("max_ratio", 1.30)

        base_val = baseline_metrics.get(metric_name)
        if base_val is None and metric_name in aliases:
            base_val = baseline_metrics.get(aliases[metric_name])

        ratio = (val / base_val) if (base_val and base_val != 0) else None

        # Check threshold
        thresh_pass = True
        if threshold is not None:
            if rule_type == "max":
                thresh_pass = val <= threshold
            else:
                thresh_pass = val >= threshold

        # Check baseline ratio for [P]
        ratio_pass = True
        if gate == "P" and ratio is not None:
            if rule_type == "max":
                ratio_pass = ratio <= max_ratio
            else:
                ratio_pass = ratio >= (1.0 / max_ratio)

        final_pass = thresh_pass and ratio_pass
        if not final_pass and gate == "S":
            results["overall_status"] = "FAIL"
        elif not final_pass and results["overall_status"] != "FAIL":
            results["overall_status"] = "WARN"

        results["evaluations"].append({
            "metric": metric_name,
            "gate": gate,
            "measured": val,
            "baseline": base_val,
            "ratio": ratio,
            "threshold": threshold,
            "unit": unit,
            "passed": final_pass,
        })

    return results


def print_comparison_table(results: dict[str, Any]) -> None:
    CYAN = "\033[96m"
    GREEN = "\033[92m"
    RED = "\033[91m"
    YELLOW = "\033[93m"
    BOLD = "\033[1m"
    RESET = "\033[0m"

    print("\n" + "=" * 90)
    print(f"{BOLD}{CYAN}   ROBOT ADAM - BÁO CÁO ĐỐI CHIẾU BENCHMARK SIM-TO-REAL{RESET}")
    print("=" * 90)
    print(f"{'CỔNG':<6} | {'CHỈ SỐ BENCHMARK':<32} | {'THỰC ĐO':<12} | {'BASELINE S0':<12} | {'TỶ LỆ R':<8} | {'KẾT QUẢ':<8}")
    print("-" * 90)

    for ev in results["evaluations"]:
        badge = f"[{ev['gate']}]"
        name = ev["metric"]
        meas_str = f"{ev['measured']:.2f} {ev['unit']}"
        base_str = f"{ev['baseline']:.2f} {ev['unit']}" if ev['baseline'] is not None else "--"
        ratio_str = f"{ev['ratio']:.2f}x" if ev['ratio'] is not None else "--"

        if ev["passed"]:
            status_str = f"{GREEN}PASS{RESET}"
        elif ev["gate"] == "S":
            status_str = f"{RED}FAIL{RESET}"
        else:
            status_str = f"{YELLOW}WARN{RESET}"

        print(f"{badge:<6} | {name:<32} | {meas_str:<12} | {base_str:<12} | {ratio_str:<8} | {status_str}")

    print("-" * 90)
    st = results["overall_status"]
    if st == "PASS":
        print(f"KẾT LUẬN TOÀN TRÌNH: {BOLD}{GREEN}ĐẠT CHUẨN SIM-TO-REAL (PASS){RESET}")
    elif st == "WARN":
        print(f"KẾT LUẬN TOÀN TRÌNH: {BOLD}{YELLOW}CẢNH BÁO DUNG SAI (WARNING){RESET}")
    else:
        print(f"KẾT LUẬN TOÀN TRÌNH: {BOLD}{RED}KHÔNG ĐẠT CỔNG AN TOÀN (FAIL){RESET}")
    print("=" * 90 + "\n")


def generate_markdown_report(results: dict[str, Any]) -> str:
    lines = [
        "# BÁO CÁO SO SÁNH ĐỐI CHIẾU SIM-TO-REAL (ROBOT ADAM)",
        "",
        "| Cổng | Chỉ Số Benchmark | Thực Đo | Baseline S0 | Tỷ Số ($R$) | Đánh Giá |",
        "|---|---|---|---|---|---|",
    ]
    for ev in results["evaluations"]:
        meas = f"{ev['measured']:.2f} {ev['unit']}"
        base = f"{ev['baseline']:.2f} {ev['unit']}" if ev['baseline'] is not None else "--"
        ratio = f"{ev['ratio']:.2f}x" if ev['ratio'] is not None else "--"
        verdict = "**PASS**" if ev["passed"] else ("**FAIL**" if ev["gate"] == "S" else "*WARN*")
        lines.append(f"| **`[{ev['gate']}]`** | `{ev['metric']}` | {meas} | {base} | {ratio} | {verdict} |")

    lines.append("")
    lines.append(f"**Kết luận tổng quát:** `{results['overall_status']}`")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare run benchmark metrics with baseline.")
    parser.add_argument("--run", type=Path, required=True, help="Path to run result JSON.")
    parser.add_argument("--baseline", type=Path, default=None, help="Path to baseline S0 JSON (defaults to docs/acceptance/BENCHMARK_BASELINE_v1.json).")
    parser.add_argument("--md-out", type=Path, default=None, help="Export comparison report as markdown.")
    parser.add_argument("--json-out", type=Path, default=None, help="Export comparison results as JSON.")
    args = parser.parse_args()

    baseline_path = args.baseline
    if baseline_path is None and DEFAULT_BASELINE_PATH.is_file():
        baseline_path = DEFAULT_BASELINE_PATH

    run_data = load_json(args.run)
    baseline_data = load_json(baseline_path) if baseline_path else None

    results = compare_runs(run_data, baseline_data)
    print_comparison_table(results)

    if args.md_out:
        args.md_out.parent.mkdir(parents=True, exist_ok=True)
        args.md_out.write_text(generate_markdown_report(results), encoding="utf-8")
        print(f"Đã xuất báo cáo Markdown: {args.md_out}")

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Đã xuất báo cáo JSON: {args.json_out}")

    sys.exit(0 if results["overall_status"] in ("PASS", "WARN") else 1)


if __name__ == "__main__":
    main()
