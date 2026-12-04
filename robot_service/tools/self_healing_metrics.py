"""Thesis MTTR & fault-recovery metrics aggregator for Robot ADAM Self-Healing (Phase P3).

Parses JSONL audit/supervisor logs and computes:
- Fault counts by class (SOFT / AMBIGUOUS / HARD / SW_DEFECT)
- SOFT auto-recovery rate (%)
- MTTR (mean and p95 in seconds) for recovered incidents
- Circuit-breaker OPEN count
- Manual intervention rate (%)

Usage:
    python3 robot_service/tools/self_healing_metrics.py --input audit.jsonl [--format md|json]
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, Iterable


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    k = (len(sorted_vals) - 1) * (float(pct) / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(sorted_vals[int(k)])
    return float(sorted_vals[f] + (k - f) * (sorted_vals[c] - sorted_vals[f]))


def parse_jsonl_records(lines: Iterable[str]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for raw in lines:
        s = raw.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            records.append(obj)
    return records


def compute_metrics(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    counts_by_class: dict[str, int] = {"SOFT": 0, "AMBIGUOUS": 0, "HARD": 0, "SW_DEFECT": 0, "OTHER": 0}
    soft_total = 0
    soft_auto_recovered = 0
    total_incidents = 0
    manual_interventions = 0
    breaker_open_count = 0
    mttr_samples_s: list[float] = []
    seen_keys: set[tuple[str, str]] = set()

    for rec in records:
        ev = str(rec.get("event", "")).strip().lower()
        # Only count canonical per-(epoch, key) `incident_closed` events (ignore HEAL snapshots / duplicate logs)
        if ev != "incident_closed":
            continue
        ep = str(rec.get("epoch", "")).strip()
        key = str(rec.get("key", "")).strip()
        if ep:
            dk = (ep, key)
            if dk in seen_keys:
                continue
            seen_keys.add(dk)

        if bool(rec.get("breaker_opened", False)):
            breaker_open_count += 1

        fclass = str(rec.get("fault_class", "OTHER")).strip().upper()
        if fclass not in counts_by_class:
            fclass = "OTHER"
        counts_by_class[fclass] += 1
        total_incidents += 1

        outcome = str(rec.get("outcome", "")).strip().upper()
        auto_ok = outcome in ("RECOVERED", "AUTO_RECOVERED", "OK") and not bool(rec.get("manual_required", False))
        needs_manual = outcome in ("NEEDS_HUMAN", "HARD_STOP", "MANUAL") or bool(rec.get("manual_required", False))

        if fclass == "SOFT":
            soft_total += 1
            if auto_ok:
                soft_auto_recovered += 1
        if needs_manual:
            manual_interventions += 1

        mttr = rec.get("mttr_s")
        if mttr is None and rec.get("detected_ts") is not None and rec.get("closed_ts") is not None:
            try:
                mttr = float(rec["closed_ts"]) - float(rec["detected_ts"])
            except (TypeError, ValueError):
                mttr = None
        if auto_ok and mttr is not None:
            try:
                val = float(mttr)
                if math.isfinite(val) and val >= 0.0:
                    mttr_samples_s.append(val)
            except (TypeError, ValueError):
                pass

    mttr_sorted = sorted(mttr_samples_s)
    mttr_mean = (sum(mttr_sorted) / len(mttr_sorted)) if mttr_sorted else 0.0
    mttr_p95 = _percentile(mttr_sorted, 95.0)
    soft_rate_pct = (100.0 * soft_auto_recovered / soft_total) if soft_total > 0 else 0.0
    manual_rate_pct = (100.0 * manual_interventions / total_incidents) if total_incidents > 0 else 0.0

    return {
        "total_incidents": total_incidents,
        "counts_by_class": counts_by_class,
        "soft_total": soft_total,
        "soft_auto_recovered": soft_auto_recovered,
        "soft_auto_recovery_rate_pct": round(soft_rate_pct, 2),
        "mttr_count": len(mttr_sorted),
        "mttr_mean_s": round(mttr_mean, 3),
        "mttr_p95_s": round(mttr_p95, 3),
        "breaker_open_count": breaker_open_count,
        "manual_interventions": manual_interventions,
        "manual_intervention_rate_pct": round(manual_rate_pct, 2),
    }


def format_markdown_table(metrics: dict[str, Any]) -> str:
    cls = metrics["counts_by_class"]
    rows = [
        ("Tổng số sự cố (Total incidents)", str(metrics["total_incidents"])),
        ("Lỗi SOFT / AMBIGUOUS / HARD / SW_DEFECT", f"{cls['SOFT']} / {cls['AMBIGUOUS']} / {cls['HARD']} / {cls['SW_DEFECT']}"),
        ("Tỉ lệ tự phục hồi lỗi SOFT", f"{metrics['soft_auto_recovered']}/{metrics['soft_total']} ({metrics['soft_auto_recovery_rate_pct']:.2f}%)"),
        ("MTTR trung bình (Mean)", f"{metrics['mttr_mean_s']:.3f} s"),
        ("MTTR p95", f"{metrics['mttr_p95_s']:.3f} s"),
        ("Số lần mở Circuit Breaker (OPEN)", str(metrics["breaker_open_count"])),
        ("Tỉ lệ cần can thiệp thủ công", f"{metrics['manual_interventions']}/{metrics['total_incidents']} ({metrics['manual_intervention_rate_pct']:.2f}%)"),
    ]
    lines = ["| Chỉ số (Metric) | Giá trị |", "|---|---|"]
    for k, v in rows:
        lines.append(f"| {k} | {v} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Aggregate Robot ADAM self-healing MTTR & fault metrics from JSONL.")
    ap.add_argument("--input", required=True, help="Path to JSONL log file")
    ap.add_argument("--format", choices=("json", "md"), default="md", help="Output format")
    args = ap.parse_args(argv)

    p = Path(args.input)
    records = parse_jsonl_records(p.read_text(encoding="utf-8").splitlines())
    metrics = compute_metrics(records)
    if args.format == "json":
        print(json.dumps(metrics, indent=2, ensure_ascii=False))
    else:
        print(format_markdown_table(metrics))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
