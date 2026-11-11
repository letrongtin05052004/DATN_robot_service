#!/usr/bin/env python3
"""Công cụ kiểm thử logic ngoại tuyến (Offline Regression Tester) cho 200 câu Holdout ADAM.

Chạy trực tiếp 200 câu Holdout qua toàn bộ chu trình xử lý của AdmissionAssistant
(Router, Entity Resolver, SQLite Tools, Local LLM, Output Guards, Semantic Repair)
để thẩm định độ chính xác logic tổng quát, không cần phát loa vật lý trong phòng.
"""

import sys
import os
import json
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "robot_service" / "AI ADAM"))

from tools.ai_bench.run_rag_audio_benchmark import verify_ground_truth
from src.assistant import AdmissionAssistant
from src.voice_listener import _canonicalize_technical_terms

CORPUS_PATH = PROJECT_ROOT / "outputs" / "ai_benchmark" / "corpus" / "holdout_db_queries_v1.json"


def run_offline_test():
    print(f"================================================================================")
    print(f"🤖 BẮT ĐẦU KIỂM THỬ NGOẠI TUYẾN 200 CÂU HOLDOUT (ADAM AI LOGIC BENCHMARK)")
    print(f"================================================================================")

    if not CORPUS_PATH.exists():
        print(f"❌ Không tìm thấy corpus tại: {CORPUS_PATH}")
        sys.exit(1)

    with open(CORPUS_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    corpus = data.get("queries", data) if isinstance(data, dict) else data

    print(f"📦 Đã nạp {len(corpus)} câu hỏi từ Corpus.")
    assistant = AdmissionAssistant()
    print("✅ AdmissionAssistant đã sẵn sàng.")

    total = len(corpus)
    passed = 0
    by_stream = {}

    for idx, item in enumerate(corpus, 1):
        q_id = item.get("id")
        stream = item.get("stream", "unknown")
        speech_text = item.get("speech_text") or item.get("query", "")
        # Loại bỏ tiền tố 'Adam ơi! ' để mô phỏng text sau wake-word
        clean_q = speech_text.replace("Adam ơi! ", "").replace("À Đàm ơi! ", "")
        
        # Mô phỏng pipeline: làm sạch STT -> assistant
        fixed_q = _canonicalize_technical_terms(clean_q)
        
        # Reset assistant session để mỗi câu là độc lập
        assistant.session_manager.end_session(reason="offline_eval_reset")

        t0 = time.monotonic()
        try:
            answer = assistant.ask(fixed_q)
        except Exception as e:
            answer = f"Lỗi exception: {e}"
        dur_s = round(time.monotonic() - t0, 3)

        eval_res = verify_ground_truth(item, answer)
        is_pass = eval_res["passed"] and bool(answer)
        reason = eval_res.get("reason", "")

        if stream not in by_stream:
            by_stream[stream] = {"total": 0, "passed": 0}
        by_stream[stream]["total"] += 1

        if is_pass:
            passed += 1
            by_stream[stream]["passed"] += 1
            status = "✅ PASS"
        else:
            status = "❌ FAIL"

        prov = assistant.last_provider
        print(f"[{idx:03d}/{total}] {status} | {stream} | {q_id} | {dur_s}s | prov={prov}")
        if not is_pass:
            print(f"   Q   : {clean_q}")
            print(f"   Ans : {answer[:120]}...")
            print(f"   Fail: {reason}\n")

    acc_pct = round((passed / max(1, total)) * 100, 2)
    print(f"================================================================================")
    print(f"📊 KẾT QUẢ KIỂM THỬ NGOẠI TUYẾN 200 CÂU HOLDOUT:")
    print(f"   - TỔNG SỐ CÂU ĐẠT     : {passed}/{total} ({acc_pct}%)")
    for s, data in by_stream.items():
        s_acc = round((data["passed"] / max(1, data["total"])) * 100, 2)
        print(f"   - Luồng {s:10s}     : {data['passed']}/{data['total']} ({s_acc}%)")
    print(f"================================================================================")

    return passed, total, acc_pct


if __name__ == "__main__":
    run_offline_test()
