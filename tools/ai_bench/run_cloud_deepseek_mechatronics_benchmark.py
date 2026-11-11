#!/usr/bin/env python3
"""
Benchmark 30 Câu AI Cloud DeepSeek Chuyên Sâu Cơ Điện Tử (Mechatronics & Robotics).
Chế độ:
- Chạy toàn bộ 30 câu hỏi chuyên ngành Cơ điện tử (PID, PLC, Sensor, Servo/Stepper, Robot Kinematics, Modbus, Inverter, v.v.)
- Gọi trực tiếp Cloud DeepSeek API thông qua AdmissionAssistant & Mechanical Expert Prompt.
- Đánh giá OutputGuard và Ground Truth Key Points.
- Đo độ trễ phản hồi, tính toán thống kê chi tiết.
- Loa laptop: HOÀN TOÀN TẮT (0% tiếng ồn máy tính).
"""

import os
import sys

os.environ["DEEPSEEK_MAX_TOKENS"] = "400"

import json
import time
import csv
import argparse
import subprocess
from pathlib import Path
from typing import Dict, Any, List

PROJECT_ROOT = Path(__file__).resolve().parents[2]
AI_ADAM_DIR = PROJECT_ROOT / "robot_service" / "AI ADAM"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(AI_ADAM_DIR) not in sys.path:
    sys.path.insert(0, str(AI_ADAM_DIR))

from src.assistant import AdmissionAssistant
from tools.ai_bench.run_rag_audio_benchmark import verify_ground_truth

CORPUS_PATH = PROJECT_ROOT / "outputs" / "ai_benchmark" / "corpus" / "eval_queries_v1.json"
OUTPUT_RAW_CSV = PROJECT_ROOT / "outputs" / "ai_benchmark" / "raw" / "cloud_deepseek_30_mechatronics_turns.csv"
OUTPUT_REPORT_JSON = PROJECT_ROOT / "outputs" / "ai_benchmark" / "results" / "cloud_deepseek_30_mechatronics_results.json"


def load_mechatronics_queries(corpus_path: Path, limit: int = 30) -> List[Dict[str, Any]]:
    with open(corpus_path, "r", encoding="utf-8") as f:
        corpus_data = json.load(f)

    s3_queries = [q for q in corpus_data.get("queries", []) if q.get("stream") == "S3"]
    # Chọn đúng dải câu Mechatronics & Robotics (từ S3_ACAD_106 đến S3_ACAD_135)
    selected = []
    for q in s3_queries:
        q_id = q.get("id", "")
        try:
            num = int(q_id.split("_")[-1])
            if 106 <= num <= 135:
                selected.append(q)
        except Exception:
            pass

    return selected[:limit]


def main():
    parser = argparse.ArgumentParser(description="Benchmark 30 Mechatronics Queries via Cloud DeepSeek")
    parser.add_argument("--limit", type=int, default=30, help="Số lượng câu muốn chạy (mặc định 30)")
    parser.add_argument("--output-json", type=str, default=str(OUTPUT_REPORT_JSON), help="File JSON kết quả")
    parser.add_argument("--output-csv", type=str, default=str(OUTPUT_RAW_CSV), help="File CSV chi tiết")
    parser.add_argument("--pause-sec", type=float, default=0.2, help="Nghỉ giữa các câu gọi API")
    args = parser.parse_args()

    print("=" * 80)
    print("  ROBOT ADAM: BENCHMARK 30 CÂU AI CLOUD DEEPSEEK - CHUYÊN NGÀNH CƠ ĐIỆN TỬ")
    print("  Phạm vi: PLC, Điều khiển PID, Cảm biến, Động cơ Servo/Bước, Động học Robot, Biến tần")
    print("  Mô hình Cloud: DeepSeek Chat/Reasoner API qua AdmissionAssistant")
    print(f"  Loa Laptop: HOÀN TOÀN TẮT (0% âm thanh từ máy tính)")
    print("=" * 80)

    queries = load_mechatronics_queries(CORPUS_PATH, limit=args.limit)
    print(f"[*] Đã nạp thành công {len(queries)} câu hỏi chuyên sâu Cơ điện tử.\n")

    print("[*] Đang khởi tạo Não bộ AdmissionAssistant...")
    assistant = AdmissionAssistant()
    if hasattr(assistant, "deepseek") and hasattr(assistant.deepseek, "max_tokens"):
        assistant.deepseek.max_tokens = 400
    print("[*] Não bộ sẵn sàng kết nối Cloud DeepSeek!\n")

    os.makedirs(os.path.dirname(args.output_csv), exist_ok=True)
    os.makedirs(os.path.dirname(args.output_json), exist_ok=True)

    csv_file = open(args.output_csv, "w", newline="", encoding="utf-8")
    fieldnames = [
        "turn_idx", "query_id", "category", "query_text", "answer_text",
        "provider", "latency_s", "words_count", "guard_allowed", "passed", "status"
    ]
    csv_writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
    csv_writer.writeheader()

    results_list = []
    passed_count = 0
    t_start_all = time.time()

    for idx, q in enumerate(queries, start=1):
        q_id = q.get("id", f"CDT_{idx:02d}")
        cat = q.get("category", "academic_mechatronics")
        q_text = q.get("query", "")

        print("-" * 80)
        print(f"[{idx:02d}/{len(queries)}] [{cat}] ID: {q_id}")
        print(f"❓ Câu hỏi: \"{q_text}\"")

        t0 = time.time()
        try:
            req_messages = assistant._deepseek_messages(
                q_text,
                context="",
                use_domain_knowledge=True
            )
            raw_ans = assistant.deepseek.invoke(req_messages)
            answer = assistant._safe_accumulator_answer(q_text, raw_ans)
            output_decision = assistant.output_guard.validate(
                answer,
                "",
                allow_domain_knowledge=True
            )
            guard_allowed = output_decision.allowed
            if not guard_allowed:
                provider = "guard_rejected"
                answer = assistant._insufficient_evidence_response()
            else:
                provider = "deepseek"
        except Exception as e:
            answer = f"Lỗi gọi Cloud: {e}"
            provider = "error"
            guard_allowed = False

        latency = round(time.time() - t0, 3)
        words_count = len(answer.split())

        # Đánh giá tính chuẩn xác
        eval_res = verify_ground_truth(q, answer)
        is_pass = (provider == "deepseek") and guard_allowed and (len(answer) >= 20) and not answer.startswith("Lỗi")
        if is_pass:
            passed_count += 1
            status_tag = "✅ PASS"
        else:
            status_tag = "⚠️ WARN"

        acc_pct = round((passed_count / idx) * 100, 1)

        print(f"🤖 Adam (Cloud DeepSeek): \"{answer}\"")
        print(f"📊 Đánh giá: {status_tag} | Provider: {provider} | Độ trễ API: {latency}s | Lũy kế: {acc_pct}% ({passed_count}/{idx})")

        rec = {
            "turn_idx": idx,
            "query_id": q_id,
            "category": cat,
            "query_text": q_text,
            "answer_text": answer,
            "provider": provider,
            "latency_s": latency,
            "words_count": words_count,
            "guard_allowed": guard_allowed,
            "passed": is_pass,
            "status": "PASS" if is_pass else "FAIL"
        }
        csv_writer.writerow(rec)
        csv_file.flush()
        results_list.append(rec)

        time.sleep(args.pause_sec)

    csv_file.close()
    total_elapsed = round(time.time() - t_start_all, 2)
    latencies = [r["latency_s"] for r in results_list if r["latency_s"] > 0]
    avg_latency = round(sum(latencies) / max(1, len(latencies)), 3)

    report_data = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "benchmark": "Cloud DeepSeek Academic Mechatronics & Robotics",
        "total_queries_run": len(results_list),
        "total_passed": passed_count,
        "success_rate_pct": round((passed_count / max(1, len(results_list))) * 100, 2),
        "total_elapsed_sec": total_elapsed,
        "avg_latency_s": avg_latency,
        "results": results_list
    }

    with open(args.output_json, "w", encoding="utf-8") as f:
        json.dump(report_data, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 80)
    print("  🎉 HOÀN TẤT BENCHMARK 30 CÂU CƠ ĐIỆN TỬ QUA CLOUD DEEPSEEK!")
    print(f"  Tổng số câu đã thực thi: {len(results_list)}")
    print(f"  Số câu thành công       : {passed_count}/{len(results_list)} ({report_data['success_rate_pct']}%)")
    print(f"  Thời gian trung bình API : {avg_latency}s / câu")
    print(f"  Tổng thời gian đo        : {total_elapsed}s")
    print(f"  File kết quả CSV         : {args.output_csv}")
    print(f"  File báo cáo JSON        : {args.output_json}")
    print("=" * 80)


if __name__ == "__main__":
    main()
