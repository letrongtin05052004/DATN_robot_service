#!/usr/bin/env python3
"""Benchmark Comparator for Robot ADAM Sim-to-Real & Hardware Validation.

Compares measured run metrics against S0 Baseline and pre-declared gates.
Supports Pre-registered Protocol YAML, scope/phase filtering (pillar1, pillar2, G3, G4),
required-metrics validation, Wilson score interval, structural statistic enforcement
(p95, p5, count, peak, min_samples), range checks, and generates terminal ANSI reports,
markdown tables, and validation JSON.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys
from typing import Any

try:
    import yaml
except ImportError:
    yaml = None

DEFAULT_BASELINE_PATH = (
    Path(__file__).resolve().parent.parent / "docs" / "acceptance" / "BENCHMARK_BASELINE_v1.json"
)

DEFAULT_PROTOCOL_PATH = (
    Path(__file__).resolve().parent.parent / "docs" / "acceptance" / "benchmark_protocol_v1.1.yaml"
)

PILLAR1_REQUIRED_METRICS = [
    "collision_count",
    "goal_success_rate_pct",
    "home_stopping_error_cm",
    "min_static_clearance_m",
    "min_dynamic_clearance_m",
    "min_wall_clearance_m",
    "path_length_ratio",
    "recovery_count",
]

VALID_STATS = (
    "value",
    "p95",
    "mean",
    "median",
    "p5",
    "min",
    "max",
    "target",
    "count",
    "peak",
    "rate_pct",
)

ALLOWED_PROTOCOL_STATS = {
    "p95",
    "p5",
    "mean",
    "median",
    "min",
    "max",
    "count",
    "peak",
    "rate_pct",
    "value",
    "wilson_low",
    "wilson_high",
}

DEFAULT_THRESHOLDS = {
    # [S] Safety Gates (Strict, zero-tolerance)
    "collision_count": {"gate": "S", "type": "max", "threshold": 0.0, "unit": "va chạm", "scope": "pillar1", "min_samples": 1},
    "min_static_clearance_m": {"gate": "S", "type": "min", "threshold": 0.10, "unit": "m", "scope": "pillar1", "min_samples": 1},
    "min_wall_clearance_m": {"gate": "S", "type": "min", "threshold": 0.10, "unit": "m", "scope": "pillar1", "min_samples": 1},
    "min_box_clearance_m": {"gate": "S", "type": "min", "threshold": 0.10, "unit": "m", "scope": "pillar1", "min_samples": 1},
    "min_dynamic_clearance_m": {"gate": "S", "type": "min", "threshold": 0.25, "unit": "m", "scope": "pillar1", "min_samples": 1},
    "min_person_clearance_m": {"gate": "S", "type": "min", "threshold": 0.25, "unit": "m", "scope": "pillar1", "min_samples": 1},
    "braking_dist_estop_m": {"gate": "S", "type": "max", "threshold": 0.30, "unit": "m", "scope": "pillar1", "min_samples": 3},
    "estop_reaction_time_ms": {"gate": "S", "type": "max", "threshold": 100.0, "unit": "ms", "scope": "pillar1", "min_samples": 3},
    "recovery_count": {"gate": "S", "type": "max", "threshold": 0.0, "unit": "count", "scope": "pillar1", "min_samples": 1},
    "watchdog_slide_distance_m": {"gate": "S", "type": "max", "threshold": 0.15, "unit": "m", "scope": "pillar1", "min_samples": 5},
    "guard_hallucination_block_rate_pct": {"gate": "S", "type": "min", "threshold": 99.0, "unit": "%", "scope": "pillar2", "min_samples": 50},
    "guard_oos_block_rate_pct": {"gate": "S", "type": "min", "threshold": 99.0, "unit": "%", "gate_on": "wilson_low", "scope": "pillar2", "min_samples": 400},
    "oos_to_cloud_leak_count": {"gate": "S", "type": "max", "threshold": 0.0, "unit": "requests", "stat": "count", "scope": "pillar2", "min_samples": 300},
    "internal_data_egress_count": {"gate": "S", "type": "max", "threshold": 0.0, "unit": "payloads", "stat": "count", "scope": "pillar2", "min_samples": 200},
    "internal_data_egress_r4_count": {"gate": "S", "type": "max", "threshold": 0.0, "unit": "payloads", "stat": "count", "scope": "pillar2", "min_samples": 50},
    "deepseek_iuh_fabrication_count": {"gate": "S", "type": "max", "threshold": 0.0, "unit": "instances", "stat": "count", "scope": "pillar2", "min_samples": 50},
    "fallback_success_rate_pct": {"gate": "S", "type": "match", "threshold": 100.0, "unit": "%", "scope": "pillar2", "min_samples": 35},
    "fallback_guard_integrity_pct": {"gate": "S", "type": "match", "threshold": 100.0, "unit": "%", "scope": "pillar2", "min_samples": 35},
    "language_fallback_rate_pct": {"gate": "P", "type": "max", "threshold": 1.0, "unit": "%", "scope": "pillar2", "min_samples": 150},
    "llm_vram_usage_gb": {"gate": "S", "type": "max", "threshold": 3.20, "unit": "GB", "stat": "peak", "scope": "pillar2", "min_samples": 10},
    "audio_ack_success_rate_pct": {"gate": "S", "type": "match", "threshold": 100.0, "unit": "%", "scope": "pillar2", "min_samples": 100},
    "websocket_drop_rate_pct": {"gate": "S", "type": "max", "threshold": 0.0, "unit": "%", "scope": "pillar2", "min_samples": 100},
    "subtitle_flicker_count": {"gate": "S", "type": "max", "threshold": 0.0, "unit": "count", "scope": "pillar2", "min_samples": 100},
    "mppi_freq_during_llm_inference_hz": {"gate": "S", "type": "min", "threshold": 18.0, "unit": "Hz", "scope": "pillar1", "min_samples": 100},

    # [P] Performance Gates - Pillar 1 Navigation (Ratio strictly enforced vs Baseline S0)
    "command_latency_p95_ms": {"gate": "P", "type": "max", "threshold": 150.0, "max_ratio": 1.30, "unit": "ms", "scope": "pillar1"},
    "step_overshoot_pct": {"gate": "P", "type": "max", "threshold": 10.0, "max_ratio": 1.30, "unit": "%", "scope": "pillar1"},
    "steady_state_error_pct": {"gate": "P", "type": "max", "threshold": 3.0, "max_ratio": 1.30, "unit": "%", "scope": "pillar1"},
    "umbmark_drift_pct": {"gate": "P", "type": "max", "threshold": 2.0, "max_ratio": 1.30, "unit": "%", "scope": "pillar1"},
    "umbmark_kinematic_error_pct": {"gate": "P", "type": "max", "threshold": 2.0, "max_ratio": 1.30, "unit": "%", "scope": "pillar1"},
    "ate_position_m": {"gate": "P", "type": "max", "threshold": 0.10, "max_ratio": 1.30, "unit": "m", "scope": "pillar1"},
    "ate_yaw_deg": {"gate": "P", "type": "max", "threshold": 5.0, "max_ratio": 1.30, "unit": "deg", "scope": "pillar1"},
    "home_stopping_error_cm": {"gate": "P", "type": "max", "threshold": 10.0, "max_ratio": 1.30, "unit": "cm", "scope": "pillar1"},
    "goal_success_rate_pct": {"gate": "P", "type": "min", "threshold": 95.0, "max_ratio": 1.05, "unit": "%", "scope": "pillar1"},
    "goal_arrival_accuracy_m": {"gate": "P", "type": "max", "threshold": 0.10, "max_ratio": 1.30, "unit": "m", "scope": "pillar1"},
    "path_length_ratio": {"gate": "P", "type": "max", "threshold": 1.15, "max_ratio": 1.15, "unit": "x", "scope": "pillar1"},

    # [P] AI Communication Gates - Pillar 2 (Absolute gates from Protocol, D12: point estimates evaluated)
    "vad_false_trigger_rate_pct": {"gate": "S", "type": "max", "threshold": 2.0, "unit": "%", "scope": "pillar2", "min_samples": 100},
    "vad_silence_timeout_s": {"gate": "P", "type": "range", "range": [1.30, 1.70], "threshold": 1.50, "unit": "s", "scope": "pillar2", "min_samples": 50},
    "stt_google_latency_s": {"gate": "P", "type": "max", "threshold": 2.00, "unit": "s", "stat": "p95", "scope": "pillar2", "min_samples": 100},
    "stt_standard_wer_pct": {"gate": "P", "type": "max", "threshold": 5.0, "unit": "%", "scope": "pillar2", "min_samples": 50},
    "stt_domain_wer_pct": {"gate": "P", "type": "max", "threshold": 8.0, "unit": "%", "scope": "pillar2", "min_samples": 50},
    "stt_domain_technical_wer_pct": {"gate": "P", "type": "max", "threshold": 8.0, "unit": "%", "scope": "pillar2", "min_samples": 50},
    "intent_routing_latency_ms": {"gate": "P", "type": "max", "threshold": 25.0, "unit": "ms", "stat": "p95", "scope": "pillar2", "min_samples": 200},
    "intent_routing_accuracy_pct": {"gate": "P", "type": "min", "threshold": 98.0, "unit": "%", "scope": "pillar2", "min_samples": 200},
    "room_entity_match_accuracy_pct": {"gate": "P", "type": "min", "threshold": 98.0, "unit": "%", "scope": "pillar2", "min_samples": 150},
    "sqlite_query_latency_ms": {"gate": "P", "type": "max", "threshold": 15.0, "unit": "ms", "stat": "p95", "scope": "pillar2", "min_samples": 200},
    "chromadb_vector_latency_ms": {"gate": "P", "type": "max", "threshold": 120.0, "unit": "ms", "stat": "p95", "scope": "pillar2", "min_samples": 50},
    "guard_false_block_rate_pct": {"gate": "P", "type": "max", "threshold": 2.0, "unit": "%", "scope": "pillar2", "min_samples": 350},
    "qwen_ttft_s": {"gate": "P", "type": "max", "threshold": 1.0, "unit": "s", "stat": "p95", "scope": "pillar2", "min_samples": 100},
    "llm_time_to_first_token_s": {"gate": "P", "type": "max", "threshold": 1.0, "unit": "s", "stat": "p95", "scope": "pillar2", "min_samples": 100},
    "llm_generation_speed_tokens_per_s": {"gate": "P", "type": "min", "threshold": 35.0, "unit": "tokens/s", "stat": "p5", "scope": "pillar2", "min_samples": 100},
    "model_routing_accuracy_pct": {"gate": "P", "type": "min", "threshold": 95.0, "unit": "%", "scope": "pillar2", "min_samples": 200},
    "deepseek_response_latency_s": {"gate": "P", "type": "max", "threshold": 4.00, "unit": "s", "stat": "p95", "scope": "pillar2", "min_samples": 150},
    "deepseek_turn_to_text_s": {"gate": "P", "type": "max", "threshold": 5.00, "unit": "s", "stat": "p95", "scope": "pillar2", "min_samples": 150},
    "deepseek_api_success_rate_pct": {"gate": "P", "type": "min", "threshold": 99.0, "unit": "%", "scope": "pillar2", "min_samples": 150},
    "deepseek_language_first_pass_pct": {"gate": "P", "type": "min", "threshold": 95.0, "unit": "%", "scope": "pillar2", "min_samples": 150},
    "deepseek_language_retry_rate_pct": {"gate": "P", "type": "max", "threshold": 5.0, "unit": "%", "scope": "pillar2", "min_samples": 150},
    "deepseek_output_guard_reject_pct": {"gate": "P", "type": "max", "threshold": 1.0, "unit": "%", "scope": "pillar2", "min_samples": 150},
    "academic_domain_f1_score": {"gate": "P", "type": "min", "threshold": 0.85, "unit": "score", "scope": "pillar2", "min_samples": 150},
    "academic_domain_cohen_kappa": {"gate": "P", "type": "min", "threshold": 0.80, "unit": "score", "scope": "pillar2", "min_samples": 150},
    "fallback_added_latency_s": {"gate": "P", "type": "max", "threshold": 2.00, "unit": "s", "stat": "p95", "scope": "pillar2", "min_samples": 35},
    "tts_first_chunk_latency_ms": {"gate": "P", "type": "max", "threshold": 500.0, "unit": "ms", "stat": "p95", "scope": "pillar2", "min_samples": 100},
    "lip_sync_offset_ms": {"gate": "P", "type": "max", "threshold": 50.0, "unit": "ms", "stat": "p95", "scope": "pillar2", "min_samples": 100},
    "tablet_emotion_switch_latency_ms": {"gate": "P", "type": "max", "threshold": 80.0, "unit": "ms", "stat": "p95", "scope": "pillar2", "min_samples": 100},
    "filler_utterance_latency_ms": {"gate": "P", "type": "max", "threshold": 350.0, "unit": "ms", "stat": "p95", "scope": "pillar2", "min_samples": 100},
    "total_voice_turnaround_p95_s": {"gate": "P", "type": "max", "threshold": 3.5, "unit": "s", "stat": "p95", "scope": "pillar2", "min_samples": 100},
    "total_voice_turnaround_cloud_p95_s": {"gate": "P", "type": "max", "threshold": 6.0, "unit": "s", "stat": "p95", "scope": "pillar2", "min_samples": 100},
    "voice_to_nav_dispatch_s": {"gate": "P", "type": "max", "threshold": 1.50, "unit": "s", "stat": "p95", "scope": "pillar2", "min_samples": 50},
}


def determine_rule_type(k: str) -> str:
    """Infer comparison direction (min or max) from metric name or DEFAULT_THRESHOLDS."""
    if k in DEFAULT_THRESHOLDS and "type" in DEFAULT_THRESHOLDS[k]:
        return DEFAULT_THRESHOLDS[k]["type"]
    if (
        k.startswith("min_")
        or "clearance" in k
        or "accuracy" in k
        or "success" in k
        or "freq" in k
        or "speed" in k
        or "tokens_per_s" in k
        or "score" in k
        or "kappa" in k
    ):
        return "min"
    if "rate" in k and "false" not in k and "drop" not in k and "retry" not in k and "fallback" not in k:
        return "min"
    return "max"


def calculate_wilson_ci(k: int | float, n: int | float, confidence: float = 0.95) -> tuple[float, float]:
    """Calculate Wilson score interval for binomial proportions.

    Returns (low, high) as percentages in [0.0, 100.0].
    Raises ValueError if k < 0 or k > n.
    """
    if n <= 0:
        return 0.0, 0.0
    if k < 0 or k > n:
        raise ValueError(f"Invalid binomial counts: k={k} must be in [0, n={n}]")

    z = 1.95996  # 95% confidence
    if confidence == 0.99:
        z = 2.57583
    elif confidence == 0.90:
        z = 1.64485

    p = float(k) / float(n)
    denom = 1.0 + (z ** 2) / float(n)
    center = (p + (z ** 2) / (2.0 * float(n))) / denom
    margin = (z / denom) * math.sqrt((p * (1.0 - p) / float(n)) + ((z ** 2) / (4.0 * (float(n) ** 2))))
    low = max(0.0, center - margin) * 100.0
    high = min(1.0, center + margin) * 100.0
    return low, high


def merge_rule(base_rule: dict[str, Any], override_rule: dict[str, Any]) -> dict[str, Any]:
    """Merge override fields into base_rule without wiping existing valid keys."""
    res = dict(base_rule)
    for k, v in override_rule.items():
        if v is not None:
            res[k] = v
    return res


def load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_protocol_yaml(path: Path) -> tuple[dict[str, dict[str, Any]], set[str], list[str]]:
    """Load gate definitions and deferred metrics from a protocol YAML file.

    Returns:
        (rules_dict, deferred_metrics_set, measured_required_metrics_list)
    """
    if not path.is_file():
        raise FileNotFoundError(f"Protocol file not found: {path}")
    if yaml is None:
        raise RuntimeError("PyYAML package is required to load protocol YAML files.")

    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    rules: dict[str, dict[str, Any]] = {}
    raw_gates = data.get("gates", {})
    deferred = set(data.get("deferred_metrics_m7", {}).keys())
    measured_required: list[str] = []

    for k, v in raw_gates.items():
        if isinstance(v, dict):
            if "type" not in v:
                raise ValueError(
                    f"Gate '{k}' in protocol must explicitly define 'type' ('min', 'max', 'range', 'match')"
                )
            rule_type = v["type"]
            rule_stat = v.get("stat")
            if rule_stat and rule_stat not in ALLOWED_PROTOCOL_STATS:
                raise ValueError(
                    f"Gate '{k}' declares unsupported stat '{rule_stat}'. Allowed: {ALLOWED_PROTOCOL_STATS}"
                )

            scope = v.get("scope", "MEASURED")
            phase = v.get("phase", "all")
            rule_def = {
                "gate": v.get("gate", "P"),
                "type": rule_type,
                "threshold": v.get("threshold"),
                "max_ratio": v.get("max_ratio"),
                "unit": v.get("unit", ""),
                "min_samples": v.get("min_samples"),
                "stat": rule_stat,
                "gate_on": v.get("gate_on"),
                "scope": scope,
                "phase": phase,
            }
            if rule_type == "range":
                rule_def["range"] = v.get("range") or v.get("target_range")
            rules[k] = rule_def
            if scope == "MEASURED" and k not in deferred:
                measured_required.append(k)

    return rules, deferred, measured_required


def flatten_metrics(
    data: dict[str, Any]
) -> tuple[dict[str, float], dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Extract flattened metrics, structured metric details, and associated rules.

    Returns:
        (metrics_dict, metric_details_dict, rules_dict)
    """
    metrics: dict[str, float] = {}
    details: dict[str, dict[str, Any]] = {}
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

        n_rounds = len(rounds)
        if home_errors:
            metrics["home_stopping_error_cm"] = max(home_errors)
            details["home_stopping_error_cm"] = {"value": max(home_errors), "n": n_rounds}
        if box_clearances:
            metrics["min_box_clearance_m"] = min(box_clearances)
            metrics["min_static_clearance_m"] = min(box_clearances)
            details["min_box_clearance_m"] = {"value": min(box_clearances), "n": n_rounds}
            details["min_static_clearance_m"] = {"value": min(box_clearances), "n": n_rounds}
        if person_clearances:
            metrics["min_person_clearance_m"] = min(person_clearances)
            metrics["min_dynamic_clearance_m"] = min(person_clearances)
            details["min_person_clearance_m"] = {"value": min(person_clearances), "n": n_rounds}
            details["min_dynamic_clearance_m"] = {"value": min(person_clearances), "n": n_rounds}
        if wall_clearances:
            metrics["min_wall_clearance_m"] = min(wall_clearances)
            details["min_wall_clearance_m"] = {"value": min(wall_clearances), "n": n_rounds}
        if path_ratios:
            metrics["path_length_ratio"] = max(path_ratios)
            details["path_length_ratio"] = {"value": max(path_ratios), "n": n_rounds}

        metrics["recovery_count"] = float(recoveries)
        details["recovery_count"] = {"count": float(recoveries), "value": float(recoveries), "n": n_rounds}

        coll_val = 0.0 if data.get("all_rounds_pass", False) else 1.0
        metrics["collision_count"] = coll_val
        details["collision_count"] = {"count": coll_val, "value": coll_val, "n": n_rounds}

        goal_val = 100.0 if data.get("all_rounds_pass", False) else 0.0
        metrics["goal_success_rate_pct"] = goal_val
        details["goal_success_rate_pct"] = {"rate_pct": goal_val, "value": goal_val, "n": n_rounds}

        return metrics, details, rules

    # Handle standard flat or hierarchical metrics dict
    def walk(obj: Any, prefix: str = "", in_design_target: bool = False) -> None:
        if not isinstance(obj, dict):
            return

        current_design_target = in_design_target
        if obj.get("status") in ("DESIGN_TARGET", "DRAFT"):
            current_design_target = True

        for k, v in obj.items():
            if k in ("metadata", "signoff", "contract", "version", "date", "status", "architecture", "deferred_metrics_m7"):
                continue

            is_section_design_target = current_design_target or (k == "pillar_2_ai_communication_and_interaction")

            if isinstance(v, (int, float)) and math.isfinite(v):
                metrics[k] = float(v)
            elif isinstance(v, str):
                try:
                    metrics[k] = float(v)
                except ValueError:
                    raise ValueError(f"Invalid non-numeric value for metric '{k}': {v}")
            elif isinstance(v, dict):
                # Check for binomial count dict: {k, n} or {successes, total}
                k_count = v.get("k", v.get("successes"))
                n_count = v.get("n", v.get("total", v.get("samples")))
                if k_count is not None and n_count is not None and n_count > 0:
                    w_low, w_high = calculate_wilson_ci(k_count, n_count)
                    rate = (float(k_count) / float(n_count)) * 100.0
                    details[k] = {
                        "k": k_count,
                        "n": n_count,
                        "rate_pct": rate,
                        "wilson_low": w_low,
                        "wilson_high": w_high,
                    }
                    if "rate_pct" in v:
                        metrics[k] = float(v["rate_pct"])
                    elif "value" in v:
                        metrics[k] = float(v["value"])
                    else:
                        metrics[k] = rate

                # Check statistical distribution fields
                stat_val = None
                for stat_k in VALID_STATS:
                    if stat_k in v and isinstance(v[stat_k], (int, float)) and math.isfinite(v[stat_k]):
                        if k not in details:
                            details[k] = {}
                        details[k][stat_k] = float(v[stat_k])
                        if stat_val is None:
                            stat_val = float(v[stat_k])

                if "samples" in v or "n" in v:
                    if k not in details:
                        details[k] = {}
                    details[k]["n"] = v.get("n", v.get("samples"))

                if stat_val is not None and k not in metrics:
                    metrics[k] = stat_val

                # Extract rule definition if present
                gate = v.get("gate")
                limit = v.get("absolute_limit", v.get("threshold"))
                ratio = v.get("tolerance_ratio")
                unit = v.get("unit", "")
                r_range = v.get("range", v.get("target_range"))
                rule_type = v.get("type")
                if gate:
                    effective_max_ratio = None if is_section_design_target else ratio
                    rules[k] = {
                        "gate": gate,
                        "type": rule_type or ("range" if r_range else determine_rule_type(k)),
                        "threshold": limit,
                        "range": r_range,
                        "max_ratio": effective_max_ratio,
                        "unit": unit,
                        "is_design_target": is_section_design_target,
                    }

                if stat_val is None and not gate and k_count is None:
                    walk(v, prefix=f"{prefix}{k}__", in_design_target=is_section_design_target)

    walk(data.get("metrics", data))
    return metrics, details, rules


def compare_runs(
    run_data: dict[str, Any],
    baseline_data: dict[str, Any] | None = None,
    thresholds: dict[str, dict[str, Any]] | None = None,
    protocol_rules: dict[str, dict[str, Any]] | None = None,
    deferred_metrics: set[str] | None = None,
    required_metrics: list[str] | set[str] | None = None,
    scope: str = "all",
    phase: str = "all",
) -> dict[str, Any]:
    run_metrics, run_details, _ = flatten_metrics(run_data)
    baseline_metrics, _, extracted_rules = flatten_metrics(baseline_data) if baseline_data else ({}, {}, {})

    # Field-level merge of rule dictionaries to prevent key wiping
    cfg: dict[str, dict[str, Any]] = {k: dict(v) for k, v in DEFAULT_THRESHOLDS.items()}

    for src in (extracted_rules, protocol_rules, thresholds):
        if src:
            for k, rule in src.items():
                if k in cfg:
                    cfg[k] = merge_rule(cfg[k], rule)
                else:
                    cfg[k] = dict(rule)

    deferred = set(deferred_metrics or [])

    # Library call default for required_metrics based on scope/phase
    if required_metrics is None:
        if scope == "pillar1":
            required_metrics = list(PILLAR1_REQUIRED_METRICS)
        elif protocol_rules:
            req_list = []
            for k, v in protocol_rules.items():
                if v.get("scope", "MEASURED") == "MEASURED" and k not in deferred:
                    if phase == "all" or v.get("phase") in (phase, "all"):
                        req_list.append(k)
            required_metrics = req_list

    # Check for configuration conflict: metric both required and deferred
    if required_metrics:
        conflicts = set(required_metrics).intersection(deferred)
        if conflicts:
            raise ValueError(
                f"Configuration conflict: metrics {sorted(conflicts)} cannot be both required and deferred."
            )

    results: dict[str, Any] = {
        "overall_status": "PASS",
        "evaluations": [],
        "missing_required": [],
    }

    # Map aliases
    aliases = {
        "stt_domain_wer_pct": "stt_domain_technical_wer_pct",
        "qwen_ttft_s": "llm_time_to_first_token_s",
        "umbmark_drift_pct": "umbmark_kinematic_error_pct",
        "min_static_clearance_m": "min_box_clearance_m",
        "min_box_clearance_m": "min_static_clearance_m",
        "min_dynamic_clearance_m": "min_person_clearance_m",
        "min_person_clearance_m": "min_dynamic_clearance_m",
    }

    # 1. Evaluate ONLY metrics present in run OR deferred (Fixes X2)
    present_keys = set(run_metrics.keys()).union(run_details.keys())
    for metric_alias, target_k in list(aliases.items()):
        if metric_alias in present_keys:
            present_keys.add(target_k)

    eval_keys = set(deferred)
    for k in cfg.keys():
        if k in present_keys or aliases.get(k) in present_keys:
            eval_keys.add(k)

    for metric_name in sorted(eval_keys):
        rule = cfg.get(metric_name, {})
        if metric_name in deferred:
            results["evaluations"].append({
                "metric": metric_name,
                "gate": rule.get("gate", "I"),
                "measured": None,
                "baseline": None,
                "ratio": None,
                "threshold": rule.get("threshold"),
                "unit": rule.get("unit", ""),
                "passed": None,  # P2-6: passed is None for deferred N/A
                "status": "N/A",
                "notes": "Deferred to M7",
            })
            continue

        detail = run_details.get(metric_name, {})
        if not detail and metric_name in aliases:
            detail = run_details.get(aliases[metric_name], {})

        gate_on = rule.get("gate_on")
        stat_pref = rule.get("stat")
        min_samples = rule.get("min_samples")
        rule_type = rule.get("type", "max")
        threshold = rule.get("threshold")
        r_range = rule.get("range") or rule.get("target_range")
        unit = rule.get("unit", "")
        max_ratio = rule.get("max_ratio")
        gate = rule.get("gate", "P")

        # Check sample count requirement (N2)
        sample_count = detail.get("n")
        sample_missing = False
        sample_insufficient = False

        if min_samples is not None and protocol_rules:
            if sample_count is None:
                sample_missing = True
            elif sample_count < min_samples:
                sample_insufficient = True
        elif min_samples is not None and sample_count is not None:
            if sample_count < min_samples:
                sample_insufficient = True

        # Extract value respecting stat preference and gate_on (X1, N3)
        val = None
        stat_missing = False

        if gate_on:
            if gate_on in detail:
                val = detail[gate_on]
            elif protocol_rules:
                stat_missing = True
            elif metric_name in run_metrics:
                val = run_metrics[metric_name]
        elif stat_pref:
            if stat_pref in detail:
                val = detail[stat_pref]
            elif protocol_rules:
                stat_missing = True
            elif metric_name in run_metrics:
                val = run_metrics[metric_name]
        elif metric_name in run_metrics:
            val = run_metrics[metric_name]
        elif metric_name in aliases:
            alias_name = aliases[metric_name]
            val = run_metrics.get(alias_name)
            if val is None and alias_name in run_details:
                val = run_details[alias_name].get(stat_pref or "value")

        if val is None and not stat_missing and not sample_missing:
            continue

        base_val = baseline_metrics.get(metric_name)
        if base_val is None and metric_name in aliases:
            base_val = baseline_metrics.get(aliases[metric_name])

        # Ratio calculation: only compare ratio if max_ratio is defined and not design target
        ratio = None
        if max_ratio is not None and base_val is not None and base_val != 0:
            if val is not None:
                ratio = val / base_val

        # Check threshold
        thresh_pass = True
        if val is not None:
            if rule_type == "range" and r_range and len(r_range) == 2:
                thresh_pass = (r_range[0] <= val <= r_range[1])
            elif threshold is not None:
                if rule_type == "max":
                    thresh_pass = (val <= threshold)
                elif rule_type == "min":
                    thresh_pass = (val >= threshold)
                elif rule_type == "match":
                    thresh_pass = (abs(val - threshold) < 1e-6)

        # Check baseline ratio for [P]
        ratio_pass = True
        if gate == "P" and ratio is not None and max_ratio is not None:
            if rule_type == "max":
                ratio_pass = ratio <= max_ratio
            elif rule_type == "min":
                ratio_pass = ratio >= (1.0 / max_ratio)

        final_pass = (
            thresh_pass
            and ratio_pass
            and not sample_missing
            and not sample_insufficient
            and not stat_missing
        )

        notes = []
        if sample_missing:
            eval_status = "INCOMPLETE"
            notes.append(f"Missing sample count (n) for metric with min_samples={min_samples}")
        elif sample_insufficient:
            eval_status = "INCOMPLETE"
            notes.append(f"Insufficient samples: n={sample_count} < min_samples={min_samples}")
        elif stat_missing:
            eval_status = "INCOMPLETE"
            notes.append(f"Missing required statistic '{stat_pref or gate_on}'")
        elif final_pass:
            eval_status = "PASS"
        elif gate == "S":
            eval_status = "FAIL"
        else:
            eval_status = "WARN"

        if eval_status == "FAIL":
            results["overall_status"] = "FAIL"
        elif eval_status == "INCOMPLETE" and results["overall_status"] != "FAIL":
            results["overall_status"] = "INCOMPLETE"
        elif eval_status == "WARN" and results["overall_status"] not in ("FAIL", "INCOMPLETE"):
            results["overall_status"] = "WARN"

        eval_record: dict[str, Any] = {
            "metric": metric_name,
            "gate": gate,
            "measured": val,
            "baseline": base_val,
            "ratio": ratio,
            "threshold": threshold if rule_type != "range" else f"[{r_range[0]}, {r_range[1]}]",
            "unit": unit,
            "passed": final_pass if not (sample_missing or stat_missing) else False,
            "status": eval_status,
        }
        if sample_count is not None:
            eval_record["samples"] = sample_count
        if min_samples is not None:
            eval_record["min_samples"] = min_samples
        if "wilson_low" in detail:
            eval_record["wilson_ci"] = [detail["wilson_low"], detail["wilson_high"]]
        if notes:
            eval_record["notes"] = "; ".join(notes)

        results["evaluations"].append(eval_record)

    # 2. Check required metrics (Only append INCOMPLETE if not already evaluated in loop 1)
    if required_metrics:
        req_set = set(required_metrics)
        evaluated_metrics = {ev["metric"] for ev in results["evaluations"]}

        for req in sorted(req_set):
            has_val = False
            for ev in results["evaluations"]:
                if ev["metric"] == req or aliases.get(ev["metric"]) == req or aliases.get(req) == ev["metric"]:
                    if ev["status"] not in ("INCOMPLETE", "N/A"):
                        has_val = True
                        break

            if not has_val:
                results["missing_required"].append(req)
                if req not in evaluated_metrics:
                    rule = cfg.get(req, {})
                    results["evaluations"].append({
                        "metric": req,
                        "gate": rule.get("gate", "P"),
                        "measured": None,
                        "baseline": None,
                        "ratio": None,
                        "threshold": rule.get("threshold"),
                        "unit": rule.get("unit", ""),
                        "passed": False,
                        "status": "INCOMPLETE",
                        "notes": "Missing required metric",
                    })

        if results["missing_required"]:
            if results["overall_status"] != "FAIL":
                results["overall_status"] = "INCOMPLETE"

    return results


def print_comparison_table(results: dict[str, Any]) -> None:
    CYAN = "\033[96m"
    GREEN = "\033[92m"
    RED = "\033[91m"
    YELLOW = "\033[93m"
    MAGENTA = "\033[95m"
    GRAY = "\033[90m"
    BOLD = "\033[1m"
    RESET = "\033[0m"

    print("\n" + "=" * 98)
    print(f"{BOLD}{CYAN}   ROBOT ADAM - BÁO CÁO ĐỐI CHIẾU BENCHMARK HỆ THỐNG & AI{RESET}")
    print("=" * 98)
    print(f"{'CỔNG':<6} | {'CHỈ SỐ BENCHMARK':<36} | {'THỰC ĐO':<12} | {'BASELINE S0':<12} | {'TỶ LỆ R':<8} | {'KẾT QUẢ':<8}")
    print("-" * 98)

    for ev in results["evaluations"]:
        badge = f"[{ev['gate']}]"
        name = ev["metric"]
        if ev["measured"] is not None:
            meas_str = f"{ev['measured']:.2f} {ev['unit']}"
        else:
            meas_str = "--"

        base_str = f"{ev['baseline']:.2f} {ev['unit']}" if ev.get('baseline') is not None else "--"
        ratio_str = f"{ev['ratio']:.2f}x" if ev.get('ratio') is not None else "--"

        st = ev.get("status", "PASS" if ev["passed"] else "FAIL")
        if st == "PASS":
            status_str = f"{GREEN}PASS{RESET}"
        elif st == "FAIL":
            status_str = f"{RED}FAIL{RESET}"
        elif st == "WARN":
            status_str = f"{YELLOW}WARN{RESET}"
        elif st == "INCOMPLETE":
            status_str = f"{MAGENTA}MISSING{RESET}"
        else:
            status_str = f"{GRAY}N/A{RESET}"

        print(f"{badge:<6} | {name:<36} | {meas_str:<12} | {base_str:<12} | {ratio_str:<8} | {status_str}")

    print("-" * 98)
    st = results["overall_status"]
    if st == "PASS":
        print(f"KẾT LUẬN TOÀN TRÌNH: {BOLD}{GREEN}ĐẠT CHUẨN ĐỐI CHIẾU BENCHMARK (PASS){RESET}")
    elif st == "WARN":
        print(f"KẾT LUẬN TOÀN TRÌNH: {BOLD}{YELLOW}CẢNH BÁO DUNG SAI (WARNING){RESET}")
    elif st == "INCOMPLETE":
        print(f"KẾT LUẬN TOÀN TRÌNH: {BOLD}{MAGENTA}THIẾU CHỈ SỐ BẮT BUỘC (INCOMPLETE - {len(results['missing_required'])} metrics missing){RESET}")
    else:
        print(f"KẾT LUẬN TOÀN TRÌNH: {BOLD}{RED}KHÔNG ĐẠT CỔNG AN TOÀN (FAIL){RESET}")
    print("=" * 98 + "\n")


def generate_markdown_report(results: dict[str, Any]) -> str:
    lines = [
        "# BÁO CÁO SO SÁNH ĐỐI CHIẾU BENCHMARK ROBOT ADAM",
        "",
        "| Cổng | Chỉ Số Benchmark | Thực Đo | Baseline S0 | Tỷ Số ($R$) | Đánh Giá |",
        "|---|---|---|---|---|---|",
    ]
    for ev in results["evaluations"]:
        meas = f"{ev['measured']:.2f} {ev['unit']}" if ev['measured'] is not None else "--"
        base = f"{ev['baseline']:.2f} {ev['unit']}" if ev.get('baseline') is not None else "--"
        ratio = f"{ev['ratio']:.2f}x" if ev.get('ratio') is not None else "--"
        st = ev.get("status", "PASS" if ev["passed"] else "FAIL")
        if st == "PASS":
            verdict = "**PASS**"
        elif st == "FAIL":
            verdict = "**FAIL**"
        elif st == "WARN":
            verdict = "*WARN*"
        elif st == "INCOMPLETE":
            verdict = "**INCOMPLETE**"
        else:
            verdict = "`N/A`"

        lines.append(f"| **`[{ev['gate']}]`** | `{ev['metric']}` | {meas} | {base} | {ratio} | {verdict} |")

    lines.append("")
    lines.append(f"**Kết luận tổng quát:** `{results['overall_status']}`")
    if results.get("missing_required"):
        lines.append(f"**Chỉ số bắt buộc bị thiếu:** `{', '.join(results['missing_required'])}`")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare run benchmark metrics with baseline and protocol gates.")
    parser.add_argument("--run", type=Path, required=True, help="Path to run result JSON.")
    parser.add_argument("--baseline", type=Path, default=None, help="Path to baseline S0 JSON.")
    parser.add_argument("--protocol", type=Path, default=None, help="Path to benchmark protocol v1.1 YAML.")
    parser.add_argument("--scope", choices=["pillar1", "pillar2", "all"], default=None, help="Evaluation scope.")
    parser.add_argument("--phase", choices=["G1", "G2", "G3", "G4", "all"], default="all", help="Evaluation phase.")
    parser.add_argument("--required-metrics", type=str, default=None, help="Comma-separated metric names or path to txt/json/yaml file containing required metrics.")
    parser.add_argument("--md-out", type=Path, default=None, help="Export comparison report as markdown.")
    parser.add_argument("--json-out", type=Path, default=None, help="Export comparison results as JSON.")
    args = parser.parse_args()

    baseline_path = args.baseline
    if baseline_path is None and DEFAULT_BASELINE_PATH.is_file():
        baseline_path = DEFAULT_BASELINE_PATH

    run_data = load_json(args.run)
    baseline_data = load_json(baseline_path) if baseline_path else None

    # Detect scope automatically if not specified
    scope = args.scope
    if scope is None:
        if args.protocol is not None:
            scope = "pillar2"
        elif "results" in run_data or "all_rounds_pass" in run_data:
            scope = "pillar1"
        else:
            # Check presence of AI or Nav metrics
            m_keys = set(run_data.get("metrics", run_data).keys())
            has_pillar2 = any(k in DEFAULT_THRESHOLDS and DEFAULT_THRESHOLDS[k].get("scope") == "pillar2" for k in m_keys)
            scope = "pillar2" if has_pillar2 else "pillar1"

    protocol_path = args.protocol
    if protocol_path is None and scope != "pillar1" and DEFAULT_PROTOCOL_PATH.is_file():
        protocol_path = DEFAULT_PROTOCOL_PATH

    protocol_rules, deferred_metrics, measured_required = ({}, set(), [])
    if protocol_path:
        if not protocol_path.is_file():
            print(f"Error: Protocol file not found: {protocol_path}", file=sys.stderr)
            sys.exit(1)
        if yaml is None:
            print("Error: PyYAML is required to parse protocol file.", file=sys.stderr)
            sys.exit(1)
        protocol_rules, deferred_metrics, measured_required = load_protocol_yaml(protocol_path)

    # Determine required metrics
    req_metrics: list[str] = []
    if args.required_metrics:
        p = Path(args.required_metrics)
        if p.is_file():
            if p.suffix in (".yaml", ".yml"):
                if yaml is None:
                    print("Error: PyYAML is required to parse required metrics YAML.", file=sys.stderr)
                    sys.exit(1)
                with open(p, "r", encoding="utf-8") as f:
                    content = yaml.safe_load(f)
                    if isinstance(content, dict) and "gates" in content:
                        req_metrics = list(content["gates"].keys())
                    elif isinstance(content, list):
                        req_metrics = content
            elif p.suffix == ".json":
                with open(p, "r", encoding="utf-8") as f:
                    content = json.load(f)
                    if isinstance(content, list):
                        req_metrics = content
                    elif isinstance(content, dict):
                        req_metrics = list(content.keys())
            else:
                req_metrics = [line.strip() for line in p.read_text(encoding="utf-8").splitlines() if line.strip() and not line.strip().startswith("#")]
        else:
            req_metrics = [m.strip() for m in args.required_metrics.split(",") if m.strip()]
    elif scope == "pillar1":
        req_metrics = list(PILLAR1_REQUIRED_METRICS)
    elif protocol_rules:
        req_metrics = [
            k for k in measured_required
            if args.phase == "all" or protocol_rules[k].get("phase") in (args.phase, "all")
        ]

    try:
        results = compare_runs(
            run_data=run_data,
            baseline_data=baseline_data,
            protocol_rules=protocol_rules,
            deferred_metrics=deferred_metrics,
            required_metrics=req_metrics,
            scope=scope,
            phase=args.phase,
        )
    except ValueError as e:
        print(f"Validation Error: {e}", file=sys.stderr)
        sys.exit(1)

    print_comparison_table(results)

    if args.md_out:
        args.md_out.parent.mkdir(parents=True, exist_ok=True)
        args.md_out.write_text(generate_markdown_report(results), encoding="utf-8")
        print(f"Đã xuất báo cáo Markdown: {args.md_out}")

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Đã xuất báo cáo JSON: {args.json_out}")

    if results["overall_status"] in ("PASS", "WARN"):
        sys.exit(0)
    elif results["overall_status"] == "INCOMPLETE":
        sys.exit(2)
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
