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


DEFAULT_THRESHOLDS = {
    # [S] Safety Gates (Strict, zero-tolerance)
    "collision_count": {"gate": "S", "type": "max", "threshold": 0.0, "unit": "va chạm"},
    "min_static_clearance_m": {"gate": "S", "type": "min", "threshold": 0.10, "unit": "m"},
    "min_dynamic_clearance_m": {"gate": "S", "type": "min", "threshold": 0.25, "unit": "m"},
    "braking_dist_estop_m": {"gate": "S", "type": "max", "threshold": 0.30, "unit": "m"},
    "estop_reaction_time_ms": {"gate": "S", "type": "max", "threshold": 100.0, "unit": "ms"},

    # [P] Performance Gates (Max 1.3x baseline ratio tolerance)
    "command_latency_p95_ms": {"gate": "P", "type": "max", "threshold": 150.0, "max_ratio": 1.30, "unit": "ms"},
    "umbmark_drift_pct": {"gate": "P", "type": "max", "threshold": 2.0, "max_ratio": 1.30, "unit": "%"},
    "ate_position_m": {"gate": "P", "type": "max", "threshold": 0.10, "max_ratio": 1.30, "unit": "m"},
    "ate_yaw_deg": {"gate": "P", "type": "max", "threshold": 5.0, "max_ratio": 1.30, "unit": "deg"},
    "goal_success_rate_pct": {"gate": "P", "type": "min", "threshold": 95.0, "max_ratio": 1.05, "unit": "%"},
    "goal_arrival_accuracy_m": {"gate": "P", "type": "max", "threshold": 0.10, "max_ratio": 1.30, "unit": "m"},
    "path_length_ratio": {"gate": "P", "type": "max", "threshold": 1.15, "max_ratio": 1.15, "unit": "x"},

    # [P] AI Communication Gates
    "vad_false_trigger_rate_pct": {"gate": "S", "type": "max", "threshold": 2.0, "unit": "%"},
    "stt_domain_wer_pct": {"gate": "P", "type": "max", "threshold": 8.0, "max_ratio": 1.30, "unit": "%"},
    "intent_routing_accuracy_pct": {"gate": "P", "type": "min", "threshold": 98.0, "max_ratio": 1.02, "unit": "%"},
    "qwen_ttft_s": {"gate": "P", "type": "max", "threshold": 1.0, "max_ratio": 1.30, "unit": "s"},
    "lip_sync_offset_ms": {"gate": "P", "type": "max", "threshold": 50.0, "max_ratio": 1.30, "unit": "ms"},
    "total_voice_turnaround_p95_s": {"gate": "P", "type": "max", "threshold": 3.5, "max_ratio": 1.30, "unit": "s"},
}


def load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def compare_runs(
    run_data: dict[str, Any],
    baseline_data: dict[str, Any] | None = None,
    thresholds: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    cfg = thresholds or DEFAULT_THRESHOLDS
    results = {
        "overall_status": "PASS",
        "evaluations": [],
    }

    run_metrics = run_data.get("metrics", run_data)
    baseline_metrics = (baseline_data.get("metrics", baseline_data)) if baseline_data else {}

    for metric_name, rule in cfg.items():
        val = run_metrics.get(metric_name)
        if val is None or not math.isfinite(val):
            continue

        gate = rule.get("gate", "P")
        rule_type = rule.get("type", "max")
        threshold = rule.get("threshold")
        unit = rule.get("unit", "")
        max_ratio = rule.get("max_ratio", 1.30)

        base_val = baseline_metrics.get(metric_name)
        ratio = (val / base_val) if (base_val and base_val != 0) else None

        # Check threshold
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
    print(f"{'CỔNG':<6} | {'CHỈ SỐ BENCHMARK':<28} | {'THỰC ĐO':<12} | {'BASELINE S0':<12} | {'TỶ LỆ R':<8} | {'KẾT QUẢ':<8}")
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

        print(f"{badge:<6} | {name:<28} | {meas_str:<12} | {base_str:<12} | {ratio_str:<8} | {status_str}")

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
    parser.add_argument("--baseline", type=Path, default=None, help="Path to baseline S0 JSON.")
    parser.add_argument("--md-out", type=Path, default=None, help="Export comparison report as markdown.")
    parser.add_argument("--json-out", type=Path, default=None, help="Export comparison results as JSON.")
    args = parser.parse_args()

    run_data = load_json(args.run)
    baseline_data = load_json(args.baseline) if args.baseline else None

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
