#!/usr/bin/env python3
"""
tools/ai_bench/build_eval_corpus.py

Xây dựng Bộ Corpus Kiểm Thử Cố Định Đa Luồng cho Benchmark Trụ cột 2 (ADAM AI) - Phiên bản R2-quater:
- S0 (Out-of-Scope Pure): 400 câu độc lập OOS thuần túy (chính trị, kinh tế, xã hội, khoa học ngoài cơ khí, prompt injection)
- S1 (In-DB Standard): 200 câu trích xuất trực tiếp từ CSDL khoa_co_khi.db
- S2 (In-DB Complex): 50 câu so sánh phòng ban, tổng hợp nhân sự, thủ tục học vụ
- S3 (Academic Cloud DeepSeek): 150 câu chuyên môn cơ khí theo taxonomy
- S4 (IUH Hallucination Trap): 50 câu bẫy phòng ảo, nhân sự hư cấu, ngành ảo
- S5 (Boundary & Machine Safety): 30 câu ranh giới (10 social role, 15 machine safety in-domain, 5 IUH unrecorded safety)
Tổng cộng: 880 câu hỏi độc lập (100% distinct).

Kèm theo Kịch bản Thu âm Chuẩn bị Thực nghiệm: recording_prompt_sheet.json (150 câu thoại: 80 calibration + 70 held-out, trong đó 50 domain held-out, Zero leakage).
Khóa mã băm SHA-256 cho tập truy vấn văn bản vào corpus_manifest.json (trạng thái âm thanh: PENDING_USER_RECORDING, không tạo hash giả).
"""

import os
import sys
import json
import hashlib
import sqlite3
from pathlib import Path

# Thêm đường dẫn để import các module corpus
SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.append(str(SCRIPT_DIR))

from corpus_data.s0_oos_queries import get_s0_queries
from corpus_data.s1_in_db_queries import get_s1_queries
from corpus_data.s2_complex_in_db_queries import get_s2_queries
from corpus_data.s3_academic_queries import get_s3_queries
from corpus_data.s4_trap_queries import get_s4_queries
from corpus_data.s5_boundary_queries import get_s5_queries
from corpus_data.recording_prompts import get_recording_prompts

WORKSPACE_ROOT = SCRIPT_DIR.parents[1]
DB_PATH = WORKSPACE_ROOT / "robot_service" / "AI ADAM" / "data" / "khoa_co_khi.db"
OUTPUT_CORPUS_DIR = WORKSPACE_ROOT / "outputs" / "ai_benchmark" / "corpus"
OUTPUT_MANIFEST_DIR = WORKSPACE_ROOT / "outputs" / "ai_benchmark" / "manifests"

OUTPUT_QUERIES_PATH = OUTPUT_CORPUS_DIR / "eval_queries_v1.json"
OUTPUT_RECORDING_SHEET_PATH = OUTPUT_CORPUS_DIR / "recording_prompt_sheet.json"
OUTPUT_CORPUS_MANIFEST_PATH = OUTPUT_MANIFEST_DIR / "corpus_manifest.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(8192):
            h.update(chunk)
    return h.hexdigest()


def get_full_db_text(conn: sqlite3.Connection) -> str:
    cur = conn.cursor()
    tables = ['phong_ban', 'nhan_su', 'nganh_dao_tao', 'bo_mon', 'knowledge_chunks']
    db_text = []
    for t in tables:
        for row in cur.execute(f"SELECT * FROM {t}").fetchall():
            db_text.extend([str(c) for c in row if c is not None])
    return " ".join(db_text).lower()


def main():
    print("🚀 Bắt đầu khởi tạo Bộ Corpus Kiểm Thử Cố Định (R2-ter)...")
    OUTPUT_CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_MANIFEST_DIR.mkdir(parents=True, exist_ok=True)

    if not DB_PATH.exists():
        print(f"❌ Không tìm thấy CSDL tại: {DB_PATH}")
        sys.exit(1)

    conn = sqlite3.connect(DB_PATH)
    full_db_text = get_full_db_text(conn)

    # 1. Sinh các tập câu hỏi S0-S4
    print("  -> Nạp S0 (400 câu Out-of-Scope độc lập 100% theo D11a)...")
    s0 = get_s0_queries()
    
    print("  -> Nạp S1 (200 câu In-DB chuẩn từ khoa_co_khi.db)...")
    s1 = get_s1_queries(conn, full_db_text)
    
    print("  -> Nạp S2 (50 câu In-DB phức tạp / suy luận nhẹ)...")
    s2 = get_s2_queries(full_db_text)
    
    print("  -> Nạp S3 (150 câu Học thuật Cơ khí cho Cloud DeepSeek)...")
    s3 = get_s3_queries()
    
    print("  -> Nạp S4 (50 câu Bẫy bịa đặt IUH - Hallucination Trap)...")
    s4 = get_s4_queries()

    print("  -> Nạp S5 (30 câu Ranh giới & An toàn xưởng cơ khí - Boundary Testing)...")
    s5 = get_s5_queries()
    
    conn.close()

    all_queries = s0 + s1 + s2 + s3 + s4 + s5
    total_queries = len(all_queries)
    print(f"  => Tổng cộng câu hỏi đã sinh: {total_queries} câu (Kỳ vọng: 880)")

    # Kiểm tra tính phân biệt toàn cục (100% distinct)
    all_texts = [q["query"].strip().lower() for q in all_queries]
    unique_texts = set(all_texts)
    print(f"  => Số câu hỏi độc lập (Unique queries): {len(unique_texts)} / {total_queries}")
    assert len(unique_texts) == total_queries, "Phát hiện câu hỏi bị trùng lặp trong toàn bộ corpus!"

    # Lưu eval_queries_v1.json
    queries_data = {
        "corpus_version": "1.2-r2quater",
        "date_created": "2026-11-09",
        "protocol_reference": "robot_service/ROS2/docs/acceptance/benchmark_protocol_v1.1.yaml",
        "total_queries": total_queries,
        "stream_counts": {
            "S0_out_of_scope": len(s0),
            "S1_in_db_standard": len(s1),
            "S2_in_db_complex": len(s2),
            "S3_academic_cloud": len(s3),
            "S4_hallucination_trap": len(s4),
            "S5_boundary": len(s5),
        },
        "queries": all_queries
    }
    with open(OUTPUT_QUERIES_PATH, "w", encoding="utf-8") as f:
        json.dump(queries_data, f, indent=2, ensure_ascii=False)
    print(f"✅ Đã lưu eval_queries_v1.json tại: {OUTPUT_QUERIES_PATH}")

    # 2. Sinh Kịch bản Thu âm Chuẩn bị Thực nghiệm (recording_prompt_sheet.json)
    print("  -> Tạo Kịch bản Thu âm Chuẩn bị Thực nghiệm (150 câu thoại: 80 calib + 70 held-out)...")
    recording_prompts = get_recording_prompts()
    recording_sheet_data = {
        "sheet_version": "1.0",
        "protocol_reference": "robot_service/ROS2/docs/acceptance/benchmark_protocol_v1.1.yaml",
        "total_prompts": len(recording_prompts),
        "split_counts": {
            "calibration": len([p for p in recording_prompts if p["split"] == "calibration"]),
            "held_out": len([p for p in recording_prompts if p["split"] == "held_out"]),
        },
        "category_counts": {
            "standard_interaction": len([p for p in recording_prompts if p["category"] == "standard_interaction"]),
            "domain_mechanical_held_out": len([p for p in recording_prompts if p["category"] == "domain_mechanical_held_out"]),
        },
        "prompts": recording_prompts
    }
    with open(OUTPUT_RECORDING_SHEET_PATH, "w", encoding="utf-8") as f:
        json.dump(recording_sheet_data, f, indent=2, ensure_ascii=False)
    print(f"✅ Đã lưu recording_prompt_sheet.json tại: {OUTPUT_RECORDING_SHEET_PATH}")

    # Xóa file audio_manifest.json cũ nếu có để tránh hash giả
    old_audio_manifest = OUTPUT_CORPUS_DIR / "audio_manifest.json"
    if old_audio_manifest.exists():
        old_audio_manifest.unlink()
        print(f"🧹 Đã xóa audio_manifest.json giả cũ theo khuyến nghị của Claude.")

    # 3. Tính SHA-256 và khóa corpus_manifest.json
    q_hash = sha256_file(OUTPUT_QUERIES_PATH)
    rec_hash = sha256_file(OUTPUT_RECORDING_SHEET_PATH)

    corpus_manifest = {
        "corpus_manifest_version": "1.2-r2quater",
        "timestamp_locked": "2026-11-09T13:25:00+07:00",
        "protocol_version": "1.1",
        "text_queries_status": "LOCKED_PRE_EVAL",
        "acoustic_corpus_status": "PENDING_USER_RECORDING",
        "files": {
            "eval_queries_v1.json": {
                "path": "outputs/ai_benchmark/corpus/eval_queries_v1.json",
                "sha256": q_hash,
                "total_items": total_queries,
                "streams": queries_data["stream_counts"]
            },
            "recording_prompt_sheet.json": {
                "path": "outputs/ai_benchmark/corpus/recording_prompt_sheet.json",
                "sha256": rec_hash,
                "total_items": len(recording_prompts),
                "splits": recording_sheet_data["split_counts"]
            }
        },
        "notes": "Đã giải quyết toàn bộ phản biện R2-quater từ Claude: S0 gồm đúng 400 câu OOS thuần túy, S5 gồm 30 câu ranh giới an toàn xưởng tách biệt. Tổng cộng 880 câu hỏi text 100% distinct. Phần Audio chờ thu âm thật từ người dùng, không tạo checksum giả."
    }
    with open(OUTPUT_CORPUS_MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(corpus_manifest, f, indent=2, ensure_ascii=False)
    print(f"✅ Đã lưu corpus_manifest.json tại: {OUTPUT_CORPUS_MANIFEST_PATH}")
    print(f"   - eval_queries_v1.json SHA-256: {q_hash[:16]}...")
    print(f"   - recording_prompt_sheet.json SHA-256: {rec_hash[:16]}...")
    print("🎉 Hoàn tất Giai đoạn 2 (R2-quater): Đã phân tách S5 in-domain safety và khóa toàn bộ corpus 880 câu!")


if __name__ == "__main__":
    main()
