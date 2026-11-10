#!/usr/bin/env python3
"""tools/ai_bench/mcnemar_compare.py

Thực hiện Kiểm định Thống kê McNemar (Paired Nominal Data) giữa 2 phiên bản Before và After:
- Đọc 2 file JSON kết quả chi tiết từng câu (`before_results.json` và `after_results.json`).
- Lập Bảng Tiếp liên 2x2 (Contingency Matrix):
                After PASS    After FAIL
  Before PASS      n_11          n_10
  Before FAIL      n_01          n_00
- Tính thống kê McNemar chi-squared có hiệu chỉnh liên tục Edwards:
  chi2 = (|n_01 - n_10| - 1)^2 / (n_01 + n_10)
- Tính p-value 2 phía (two-tailed p-value).
- Đánh giá mức độ ý nghĩa thống kê (p < 0.05, p < 0.01, p < 0.001) cho từng stream và toàn bộ corpus.
"""

import json
import math
import argparse
from pathlib import Path
from collections import defaultdict


def chi2_sf_1df(x: float) -> float:
    """Survival function (p-value) cho phân phối Chi-squared 1 bậc tự do: p = 2 * (1 - Phi(sqrt(x)))."""
    if x <= 0:
        return 1.0
    z = math.sqrt(x)
    # Xấp xỉ hàm Gauss error function
    return math.erfc(z / math.sqrt(2.0))


def _get_record_key(r: dict) -> str:
    for k in ("query_id", "id", "turn_idx", "idx", "query_text"):
        v = r.get(k)
        if v is not None and str(v).strip():
            return str(v)
    return ""


def calculate_mcnemar(before_records: list, after_records: list) -> dict:
    # So khớp theo query_id, id, turn_idx hoặc query_text
    b_map = {}
    for r in before_records:
        k = _get_record_key(r)
        if k:
            b_map[k] = r

    a_map = {}
    for r in after_records:
        k = _get_record_key(r)
        if k:
            a_map[k] = r

    common_keys = [k for k in b_map if k in a_map]
    if not common_keys:
        return {"error": "Không tìm thấy câu hỏi chung giữa Before và After"}

    streams = sorted(list(set(b_map[k]["stream"] for k in common_keys)))
    streams.append("ALL")

    analysis = {}
    for st in streams:
        n_11 = 0  # Cả hai PASS
        n_00 = 0  # Cả hai FAIL
        n_01 = 0  # Before FAIL, After PASS (Cải thiện)
        n_10 = 0  # Before PASS, After FAIL (Thoái lui)

        b_pass_cnt = 0
        a_pass_cnt = 0
        tot = 0

        for k in common_keys:
            b_item = b_map[k]
            a_item = a_map[k]
            if st != "ALL" and b_item["stream"] != st:
                continue

            tot += 1
            b_p = b_item["passed"]
            a_p = a_item["passed"]

            if b_p:
                b_pass_cnt += 1
            if a_p:
                a_pass_cnt += 1

            if b_p and a_p:
                n_11 += 1
            elif not b_p and not a_p:
                n_00 += 1
            elif not b_p and a_p:
                n_01 += 1
            elif b_p and not a_p:
                n_10 += 1

        discordant = n_01 + n_10
        if discordant == 0:
            chi2 = 0.0
            p_val = 1.0
        else:
            # Hiệu chỉnh liên tục Edwards
            num = max(0.0, abs(n_01 - n_10) - 1.0) ** 2
            chi2 = num / discordant
            p_val = chi2_sf_1df(chi2)

        sig = "n.s. (không có ý nghĩa)"
        if p_val < 0.001:
            sig = "*** (p < 0.001 cực kỳ có ý nghĩa)"
        elif p_val < 0.01:
            sig = "** (p < 0.01 rất có ý nghĩa)"
        elif p_val < 0.05:
            sig = "* (p < 0.05 có ý nghĩa thống kê)"

        analysis[st] = {
            "total": tot,
            "before_pass": b_pass_cnt,
            "before_rate": round(b_pass_cnt / tot * 100, 2) if tot > 0 else 0,
            "after_pass": a_pass_cnt,
            "after_rate": round(a_pass_cnt / tot * 100, 2) if tot > 0 else 0,
            "delta_rate": round((a_pass_cnt - b_pass_cnt) / tot * 100, 2) if tot > 0 else 0,
            "matrix": {
                "both_pass_n11": n_11,
                "both_fail_n00": n_00,
                "improved_n01": n_01,
                "regressed_n10": n_10,
            },
            "mcnemar_chi2": round(chi2, 4),
            "p_value": round(p_val, 6),
            "significance": sig,
        }

    return analysis


def print_mcnemar_report(analysis: dict, before_file: str, after_file: str):
    print("\n" + "=" * 90)
    print(f"📊 BÁO CÁO KIỂM ĐỊNH THỐNG KÊ MCNEMAR: BEFORE VS AFTER")
    print(f"🔹 Before: {Path(before_file).name}")
    print(f"🔹 After:  {Path(after_file).name}")
    print("=" * 90)
    print(f"{'Stream':<8} | {'Tổng':<5} | {'Before %':<9} | {'After %':<9} | {'Delta':<7} | {'+ (n01)':<7} | {'- (n10)':<7} | {'Chi2':<7} | {'p-value':<9} | {'Ý nghĩa'}")
    print("-" * 90)

    for st, row in analysis.items():
        if st == "ALL":
            print("-" * 90)
        tot = row["total"]
        br = f"{row['before_rate']:.1f}%"
        ar = f"{row['after_rate']:.1f}%"
        dt = f"{row['delta_rate']:+.1f}%"
        n01 = row["matrix"]["improved_n01"]
        n10 = row["matrix"]["regressed_n10"]
        c2 = f"{row['mcnemar_chi2']:.2f}"
        pv = f"{row['p_value']:.4f}"
        sig = row["significance"].split()[0]
        print(f"{st:<8} | {tot:<5} | {br:<9} | {ar:<9} | {dt:<7} | {n01:<7} | {n10:<7} | {c2:<7} | {pv:<9} | {sig}")

    print("=" * 90)
    all_row = analysis.get("ALL", {})
    print(f"📌 KẾT LUẬN TOÀN CỤC: Chi2 = {all_row.get('mcnemar_chi2')}, p-value = {all_row.get('p_value')}")
    print(f"   Đánh giá: {all_row.get('significance')}")
    print("=" * 90)


def main():
    parser = argparse.ArgumentParser(description="Kiểm định thống kê McNemar so sánh Before vs After")
    parser.add_argument("--before", type=str, required=True, help="File JSON kết quả Before")
    parser.add_argument("--after", type=str, required=True, help="File JSON kết quả After")
    parser.add_argument("--output", type=str, default=None, help="File JSON lưu báo cáo McNemar")
    args = parser.parse_args()

    with open(args.before, "r", encoding="utf-8") as f:
        b_data = json.load(f)
    with open(args.after, "r", encoding="utf-8") as f:
        a_data = json.load(f)

    b_records = b_data.get("results") or b_data.get("query_records", [])
    a_records = a_data.get("results") or a_data.get("query_records", [])

    analysis = calculate_mcnemar(b_records, a_records)
    if "error" in analysis:
        print(f"❌ Lỗi: {analysis['error']}")
        return
    print_mcnemar_report(analysis, args.before, args.after)

    if args.output:
        out_p = Path(args.output)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        with open(out_p, "w", encoding="utf-8") as f:
            json.dump(analysis, f, ensure_ascii=False, indent=2)
        print(f"💾 Đã lưu báo cáo McNemar tại: {out_p}")


if __name__ == "__main__":
    main()
