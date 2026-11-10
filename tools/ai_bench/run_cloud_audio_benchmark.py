#!/usr/bin/env python3
"""Runner đo đạc Benchmark 50 câu AI Cloud (DeepSeek Cloud API) cho chuyên ngành Cơ khí.
Chế độ: CHỈ PHÁT ÂM THANH CÂU TRẢ LỜI CỦA ADAM (Giọng Nam vi-VN-NamMinhNeural) vào tai nghe.
Hỗ trợ tiếp tục từ câu đã dừng (start-idx).
"""

import os
import sys
import json
import time
import csv
import argparse
import subprocess
import re

os.environ["DEEPSEEK_MAX_TOKENS"] = "400"

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
AI_ADAM_DIR = os.path.join(PROJECT_ROOT, "robot_service/AI ADAM")
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
if AI_ADAM_DIR not in sys.path:
    sys.path.insert(0, AI_ADAM_DIR)

from src.assistant import AdmissionAssistant
from src.tts_stream import _synthesize_azure_speech, download_tts
from tools.ai_bench.run_rag_audio_benchmark import expand_all_abbreviations

FFPLAY_PATH = "/home/tinle/.local/bin/ffplay" if os.path.exists("/home/tinle/.local/bin/ffplay") else "ffplay"
CORPUS_PATH = os.path.join(PROJECT_ROOT, "outputs/ai_benchmark/corpus/eval_queries_v1.json")
OUTPUT_RAW_CSV = os.path.join(PROJECT_ROOT, "outputs/ai_benchmark/raw/cloud_deepseek_50_turns.csv")
OUTPUT_REPORT_JSON = os.path.join(PROJECT_ROOT, "outputs/ai_benchmark/results/cloud_deepseek_50_results.json")


def play_audio(audio_data: bytes, temp_filename: str):
    if not audio_data:
        return
    with open(temp_filename, "wb") as f:
        f.write(audio_data)
    subprocess.run([FFPLAY_PATH, "-nodisp", "-autoexit", "-loglevel", "quiet", temp_filename], check=False)
    try:
        os.remove(temp_filename)
    except Exception:
        pass


def main():
    parser = argparse.ArgumentParser(description="Benchmark 50 Queries Cloud DeepSeek - Audio Answer Only")
    parser.add_argument("--limit", type=int, default=50, help="Tổng số câu cần chạy (mặc định 50)")
    parser.add_argument("--start-idx", type=int, default=1, help="Số thứ tự câu bắt đầu tiếp tục")
    parser.add_argument("--no-audio", action="store_true", help="Chạy câm không phát tai nghe")
    parser.add_argument("--pause-sec", type=float, default=0.5, help="Khoảng nghỉ giữa các câu")
    args = parser.parse_args()

    print("=" * 80)
    print("  ROBOT ADAM: BENCHMARK AI CLOUD (DEEPSEEK API) - HỌC THUẬT CƠ KHÍ")
    print("  CHẾ ĐỘ ÂM THANH: CHỈ PHÁT GIỌNG ADAM ĐÁP (vi-VN-NamMinhNeural)")
    print(f"  Bắt đầu từ câu: {args.start_idx} | Mục tiêu chạy đến câu: {args.limit}")
    print("=" * 80)

    # 1. Nạp Corpus S3
    with open(CORPUS_PATH, "r", encoding="utf-8") as f:
        corpus_data = json.load(f)

    all_s3 = [q for q in corpus_data.get("queries", []) if q.get("stream") == "S3"]
    seen_texts = set()
    unique_s3 = []
    for q in all_s3:
        txt = q["query"].strip()
        if txt not in seen_texts:
            seen_texts.add(txt)
            unique_s3.append(q)

    total_target = min(args.limit, len(unique_s3))
    start_pos = max(0, args.start_idx - 1)
    run_queries = unique_s3[start_pos : total_target]
    print(f"[*] Tiếp tục chạy {len(run_queries)} câu (từ #{args.start_idx} đến #{total_target}).\n")

    # 2. Khởi tạo AdmissionAssistant
    print("[*] Đang kết nối Cloud DeepSeek API...")
    assistant = AdmissionAssistant()
    print("[*] Não bộ sẵn sàng!\n")

    os.makedirs(os.path.dirname(OUTPUT_RAW_CSV), exist_ok=True)
    os.makedirs(os.path.dirname(OUTPUT_REPORT_JSON), exist_ok=True)

    csv_exists = os.path.exists(OUTPUT_RAW_CSV) and (args.start_idx > 1)
    csv_file = open(OUTPUT_RAW_CSV, "a" if csv_exists else "w", newline="", encoding="utf-8")
    csv_writer = csv.DictWriter(csv_file, fieldnames=[
        "turn_idx", "query_id", "query_text", "answer_text",
        "provider", "latency_s", "passed", "status"
    ])
    if not csv_exists:
        csv_writer.writeheader()

    # Load existing results if resuming
    results_list = []
    if os.path.exists(OUTPUT_REPORT_JSON) and (args.start_idx > 1):
        try:
            with open(OUTPUT_REPORT_JSON, "r", encoding="utf-8") as f:
                old_data = json.load(f)
                results_list = [r for r in old_data.get("results", []) if r.get("turn_idx", 0) < args.start_idx]
        except Exception:
            pass

    passed_count = sum(1 for r in results_list if r.get("passed"))
    total_processed = len(results_list)
    t_start_total = time.time()

    for idx, q_item in enumerate(run_queries, start=args.start_idx):
        q_id = q_item.get("id", f"S3_CLOUD_{idx:02d}")
        q_text = q_item.get("query", "")

        print("\n" + "-" * 80)
        print(f"[{idx:02d}/{total_target}] ID: {q_id}")
        print(f"📋 Câu hỏi lý thuyết: \"{q_text}\"")

        # Gọi trực tiếp Cloud DeepSeek qua prompt chuyên gia cơ khí (Domain Synthesis)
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
            if not output_decision.allowed:
                provider = "guard_rejected"
                answer = assistant._insufficient_evidence_response()
            else:
                provider = "deepseek"
        except Exception as e:
            answer = f"Lỗi gọi Cloud: {e}"
            provider = "error"
        latency = round(time.time() - t0, 3)

        is_pass = (provider == "deepseek") and (len(answer) >= 20) and not answer.startswith("Lỗi")
        if is_pass:
            passed_count += 1
            status_tag = "✅ PASS (Cloud DeepSeek)"
        else:
            status_tag = f"⚠️ WARN (Provider: {provider})"

        total_processed += 1
        acc_pct = round((passed_count / total_processed) * 100, 1)

        print(f"🤖 Adam đáp: \"{answer}\"")
        print(f"📊 Đánh giá: {status_tag} | Độ trễ Cloud: {latency}s | Lũy kế thành công: {acc_pct}% ({passed_count}/{total_processed})")

        # Ghi CSV
        record = {
            "turn_idx": idx,
            "query_id": q_id,
            "query_text": q_text,
            "answer_text": answer,
            "provider": provider,
            "latency_s": latency,
            "passed": is_pass,
            "status": "PASS" if is_pass else "FAIL"
        }
        csv_writer.writerow(record)
        csv_file.flush()
        results_list.append(record)

        # PHÁT ÂM THANH: CHỈ PHÁT CÂU TRẢ LỜI CỦA ADAM (Giọng Nam vi-VN-NamMinhNeural)
        if not args.no_audio and is_pass and answer:
            phonetic_a = expand_all_abbreviations(answer)
            a_audio = _synthesize_azure_speech(phonetic_a, voice_style={"voice": "vi-VN-NamMinhNeural"})
            if not a_audio:
                a_audio = download_tts(phonetic_a)
            if a_audio:
                play_audio(a_audio, f"/tmp/cloud_voice_{idx}.mp3")

        time.sleep(args.pause_sec)

    csv_file.close()
    total_elapsed = round(time.time() - t_start_total, 2)

    # Lưu JSON Report
    report_data = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "model": "deepseek-flash",
        "total_queries_run": total_processed,
        "total_passed": passed_count,
        "success_rate_pct": round((passed_count / max(1, total_processed)) * 100, 2),
        "total_elapsed_sec": total_elapsed,
        "avg_latency_s": round(sum(r["latency_s"] for r in results_list) / max(1, len(results_list)), 3),
        "results": results_list
    }
    with open(OUTPUT_REPORT_JSON, "w", encoding="utf-8") as f:
        json.dump(report_data, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 80)
    print("  🎉 HOÀN TẤT BENCHMARK 50 CÂU AI CLOUD (DEEPSEEK API)!")
    print(f"  Tổng số câu đã chạy    : {total_processed}")
    print(f"  Số câu Cloud thành công: {passed_count}/{total_processed} ({report_data['success_rate_pct']}%)")
    print(f"  Độ trễ trung bình Cloud : {report_data['avg_latency_s']}s")
    print(f"  File báo cáo chi tiết   : {OUTPUT_REPORT_JSON}")
    print("=" * 80)


if __name__ == "__main__":
    main()
