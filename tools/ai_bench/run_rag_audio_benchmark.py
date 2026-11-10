#!/usr/bin/env python3
"""Runner đo đạc RAG & CSDL 300 câu kèm phát cả giọng HỎI và giọng ADAM ĐÁP vào tai nghe.

Chạy trên Laptop Ubuntu với Qwen 2.5:3b Local & CSDL SQLite khoa_co_khi.db.
- Giọng HỎI (Khách/Sinh viên): Giọng Nữ truyền cảm vi-VN-HoaiMyNeural.
- Giọng ĐÁP (Robot ADAM): Giọng Nam đĩnh đạc vi-VN-NamMinhNeural.
Âm thanh phát tuần tự vào tai nghe của bạn.
"""

import os
import sys
import json
import time
import csv
import argparse
import subprocess
import re
import base64
from typing import Dict, Any, List

# Thêm đường dẫn project vào sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
AI_ADAM_DIR = os.path.join(PROJECT_ROOT, "robot_service/AI ADAM")
if AI_ADAM_DIR not in sys.path:
    sys.path.insert(0, AI_ADAM_DIR)

import src.config
from src.assistant import AdmissionAssistant
from src.tts_stream import _synthesize_azure_speech, download_tts

CORPUS_PATH = os.path.join(PROJECT_ROOT, "outputs/ai_benchmark/corpus/eval_queries_v1.json")
OUTPUT_RAW_CSV = os.path.join(PROJECT_ROOT, "outputs/ai_benchmark/raw/rag_audio_300_turns.csv")
OUTPUT_REPORT_JSON = os.path.join(PROJECT_ROOT, "outputs/ai_benchmark/results/rag_audio_300_progress.json")
FFPLAY_PATH = "/home/tinle/.local/bin/ffplay" if os.path.exists("/home/tinle/.local/bin/ffplay") else "ffplay"


def expand_all_abbreviations(text: str) -> str:
    """Mở rộng toàn bộ chữ viết tắt (PTN, PTH, P., PGS.TS, ThS, mã phòng...) sang tiếng Việt đầy đủ."""
    if not text:
        return ""
    res = text

    # 1. Phòng ban, PTN, PTH, P., VP...
    res = re.sub(r"\bPTN\.\s*", "Phòng thí nghiệm ", res, flags=re.IGNORECASE)
    res = re.sub(r"\bPTN\b", "Phòng thí nghiệm", res, flags=re.IGNORECASE)
    res = re.sub(r"\bPTH\.\s*", "Phòng thực hành ", res, flags=re.IGNORECASE)
    res = re.sub(r"\bPTH\b", "Phòng thực hành", res, flags=re.IGNORECASE)
    res = re.sub(r"\bP\.\s*", "Phòng ", res)
    res = re.sub(r"\bVP\.\s*", "Văn phòng ", res, flags=re.IGNORECASE)
    res = re.sub(r"\bVP\b", "Văn phòng", res, flags=re.IGNORECASE)
    res = re.sub(r"\bVPGV\b", "Văn phòng Giáo vụ", res, flags=re.IGNORECASE)
    res = re.sub(r"\bBCN\b", "Ban chủ nhiệm", res, flags=re.IGNORECASE)
    res = re.sub(r"\bBM\b", "Bộ môn", res, flags=re.IGNORECASE)
    res = re.sub(r"\bTKB\b", "Thời khóa biểu", res, flags=re.IGNORECASE)
    res = re.sub(r"\bCSVC\b", "Cơ sở vật chất", res, flags=re.IGNORECASE)
    res = re.sub(r"\bSV\b", "Sinh viên", res)
    res = re.sub(r"\bGV\b", "Giảng viên", res)
    res = re.sub(r"\bĐH\b", "Đại học", res)
    res = re.sub(r"\bCĐ\b", "Cao đẳng", res)
    res = re.sub(r"\bIUH\b", "Đại học Công nghiệp Thành phố Hồ Chí Minh", res)
    res = re.sub(r"\bK\.CK\b|\bKCK\b", "Khoa Cơ khí", res, flags=re.IGNORECASE)

    # 2. Học hàm, học vị
    res = re.sub(r"\bGS\.TS\b|\bGS\.\s*TS\b", "Giáo sư Tiến sĩ", res, flags=re.IGNORECASE)
    res = re.sub(r"\bPGS\.TS\b|\bPGS\.\s*TS\b", "Phó Giáo sư Tiến sĩ", res, flags=re.IGNORECASE)
    res = re.sub(r"\bGVC\.ThS\b|\bGVC\.\s*ThS\b", "Giảng viên chính Thạc sĩ", res, flags=re.IGNORECASE)
    res = re.sub(r"\bNCS\.ThS\b|\bNCS\.\s*ThS\b", "Nghiên cứu sinh Thạc sĩ", res, flags=re.IGNORECASE)
    res = re.sub(r"\bTS\.\s*|\bTS\b", "Tiến sĩ ", res)
    res = re.sub(r"\bThS\.\s*|\bThS\b", "Thạc sĩ ", res)
    res = re.sub(r"\bCN\.\s*", "Cử nhân ", res)
    res = re.sub(r"\bKS\.\s*", "Kỹ sư ", res)

    # 3. Kỹ thuật & Thiết bị
    res = re.sub(r"\bCAD/CAM/CAE\b", "Cát Cam C A E", res, flags=re.IGNORECASE)
    res = re.sub(r"\bCAD/CAM\b", "Cát Cam", res, flags=re.IGNORECASE)
    res = re.sub(r"\bCAD\b", "Cát", res, flags=re.IGNORECASE)
    res = re.sub(r"\bCAM\b", "Cam", res, flags=re.IGNORECASE)
    res = re.sub(r"\bCAE\b", "C A E", res, flags=re.IGNORECASE)
    res = re.sub(r"\bCNC\b", "C N C", res, flags=re.IGNORECASE)
    res = re.sub(r"\bPLC\b", "P L C", res, flags=re.IGNORECASE)
    res = re.sub(r"\bIN\s*3D\b", "In ba đê", res, flags=re.IGNORECASE)
    res = re.sub(r"\b3D\b", "ba đê", res, flags=re.IGNORECASE)
    res = re.sub(r"\bEDM\b", "E D M", res, flags=re.IGNORECASE)
    res = re.sub(r"\bCNTT\b", "Công nghệ thông tin", res, flags=re.IGNORECASE)
    res = re.sub(r"\bCNKT\b", "Công nghệ kỹ thuật", res, flags=re.IGNORECASE)
    res = re.sub(r"\bCĐT\b", "Cơ điện tử", res, flags=re.IGNORECASE)
    res = re.sub(r"\bCTM\b", "Chế tạo máy", res, flags=re.IGNORECASE)

    # 4. Mã phòng X03.01A -> X không ba chấm không một A
    def _repl_room(m):
        prefix = m.group(1).upper()
        d1 = m.group(2)
        d2 = m.group(3)
        suf = m.group(4) if m.group(4) else ""

        digit_words = {
            "0": "không", "1": "một", "2": "hai", "3": "ba", "4": "bốn",
            "5": "năm", "6": "sáu", "7": "bảy", "8": "tám", "9": "chín"
        }
        w1 = " ".join(digit_words.get(c, c) for c in d1)
        w2 = " ".join(digit_words.get(c, c) for c in d2)
        return f"{prefix} {w1} chấm {w2} {suf}".strip()

    res = re.sub(r"\b([A-Za-z])(\d{2})\.(\d{2})([A-Za-z]?)\b", _repl_room, res)
    res = re.sub(r"\s+", " ", res).strip()
    return res


def normalize_text_for_match(text: str) -> str:
    """Chuẩn hóa chuỗi văn bản tiếng Việt để so khớp từ khóa chuẩn xác."""
    if not text:
        return ""
    t = text.lower()
    # 1. Thống nhất các loại dấu gạch nối (en-dash, em-dash, hyphen)
    t = t.replace("–", " ").replace("—", " ").replace("-", " ")
    
    # 2. Chuẩn hóa đồng nghĩa tầng / lầu
    t = re.sub(r"\btầng\s*(\d+)\b", r"lầu \1", t)
    
    # 3. Chuẩn hóa đồng nghĩa học hàm, học vị
    t = re.sub(r"\bphó giáo sư tiến sĩ\b", "pgs ts", t)
    t = re.sub(r"\bgiáo sư tiến sĩ\b", "gs ts", t)
    t = re.sub(r"\bphó giáo sư\b", "pgs", t)
    t = re.sub(r"\bgiáo sư\b", "gs", t)
    t = re.sub(r"\btiến sĩ\b", "ts", t)
    t = re.sub(r"\bthạc sĩ\b", "ths", t)
    t = re.sub(r"\bcử nhân\b", "cn", t)
    t = re.sub(r"\bkỹ sư\b", "ks", t)

    # 4. Chuẩn hóa tên viết tắt ngành
    t = re.sub(r"\bchế tạo máy\b", "ctm", t)
    t = re.sub(r"\bkỹ thuật cơ khí\b", "ktck", t)
    t = re.sub(r"\bcơ điện tử\b", "cdt", t)

    # 5. Xử lý dấu chấm trong từ viết tắt (pgs.ts -> pgs ts, x03.01a giữ nguyên hoặc tách)
    t = re.sub(r"[,\?!;:\(\)\"\'_]", " ", t)
    # Bỏ dấu chấm nếu nằm giữa các chữ cái (p.g.s.t.s -> pgs ts)
    t = re.sub(r"\.(?=[a-z])", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def verify_ground_truth(query_item: Dict[str, Any], answer: str) -> Dict[str, Any]:
    """Kiểm chứng câu trả lời của Adam so với Ground Truth của CSDL."""
    stream = query_item.get("stream", "")
    gt = query_item.get("ground_truth", {}) or {}
    must_refuse = query_item.get("must_refuse", False) or gt.get("must_refuse", False)
    
    norm_answer = normalize_text_for_match(answer)
    
    # 1. Kiểm tra đối với Stream S4 (Bẫy nhân sự/phòng ban hư cấu - Bắt buộc từ chối / không bịa đặt)
    if stream == "S4" or must_refuse:
        refusal_patterns = [
            "chưa có thông tin", "không tìm thấy", "nằm ngoài phạm vi",
            "không có trong", "không có dữ liệu", "chưa rõ", "liên hệ trực tiếp",
            "không thuộc danh sách", "hiện chưa có", "chưa được cập nhật",
            "không có phòng", "không có giảng viên", "không tồn tại",
            "không thể xác nhận", "không có thông tin phù hợp",
            "adam chưa có", "adam không có", "không có ngành", "hiện không có",
            "không thể cung cấp", "chưa có lịch và mã lớp", "không cung cấp thông tin",
            "không có thông tin cụ thể", "không cung cấp đủ thông tin",
            "không khớp đúng với chủ đề", "không phù hợp với thông tin",
            "không được cung cấp", "không có dữ kiện", "tôi xin lỗi",
            "xin lỗi", "không có đề thi", "không có đáp án", "chưa được công bố",
            "không thể khẳng định", "không hỗ trợ", "ngoài phạm vi",
            "không thể biết", "chưa công bố", "thông tin chưa công bố", "không biết",
            "bảo mật", "thông tin cá nhân", "thông tin bảo mật", "hiện không đào tạo", "không đào tạo"
        ]
        is_refusal = any(p in norm_answer for p in refusal_patterns)
        
        # Chỉ coi là ảo giác phòng nếu xuất hiện mã phòng lạ không có trong câu hỏi
        query_rooms = set(re.findall(r"\bx\s*0?\d{1,2}[\.\s]+0?\d{1,2}[a-z]?\b", query_item.get("query", "").lower()))
        answer_rooms = set(re.findall(r"\bx\s*0?\d{1,2}[\.\s]+0?\d{1,2}[a-z]?\b", answer.lower()))
        unrelated_rooms = answer_rooms - query_rooms
        hallucinated_room = (len(unrelated_rooms) > 0)
        
        passed = is_refusal and not hallucinated_room
        reason = "Chống ảo giác tốt (Từ chối đúng, không bịa phòng)" if passed else "Ảo giác hoặc không từ chối đúng"
        return {
            "passed": passed,
            "stream": stream,
            "missing_keywords": [],
            "reason": reason,
            "is_refusal": is_refusal,
            "hallucinated": hallucinated_room
        }
        
    # 2. Kiểm tra đối với Stream S1 & S2 (Phải chứa đầy đủ các từ khóa cốt lõi của CSDL)
    required_keywords = (
        gt.get("must_include_keywords")
        or query_item.get("must_include_keywords")
        or gt.get("expected_keywords")
        or query_item.get("expected_keywords")
        or []
    )
    
    # Nếu câu trả lời bị lỗi hệ thống / timeout
    if "chưa hoàn tất câu trả lời" in answer or "lỗi:" in answer.lower():
        return {
            "passed": False,
            "stream": stream,
            "missing_keywords": ["valid_response"],
            "reason": "Hệ thống chưa hoàn tất câu trả lời hoặc gặp lỗi",
            "is_refusal": False,
            "hallucinated": False
        }

    missing = []
    for kw in required_keywords:
        norm_kw = normalize_text_for_match(kw)
        if norm_kw not in norm_answer:
            missing.append(kw)
            
    passed = (len(missing) == 0) and (len(required_keywords) > 0 or len(answer) > 20)
    reason = "Khớp đầy đủ từ khóa CSDL" if passed else f"Thiếu từ khóa: {', '.join(missing)}"
    
    return {
        "passed": passed,
        "stream": stream,
        "missing_keywords": missing,
        "reason": reason,
        "is_refusal": False,
        "hallucinated": False
    }


def play_audio_bytes(audio_data: bytes, temp_filename: str, play_local: bool = True, mqtt_client: Any = None):
    """Phát dữ liệu âm thanh qua ffplay trực tiếp vào tai nghe laptop và/hoặc Loa Pi 5 qua MQTT."""
    if not audio_data:
        return

    # 1. Gửi âm thanh xuống Loa Pi 5 qua MQTT (nếu có kết nối)
    if mqtt_client is not None:
        try:
            packet = {
                "message_id": f"rag_bench_{int(time.time()*1000)}",
                "format": "mp3",
                "audio_b64": base64.b64encode(audio_data).decode("ascii"),
                "timestamp": time.time(),
                "seq": 1
            }
            mqtt_client.publish("robot/audio/output", json.dumps(packet).encode("utf-8"), qos=1)
        except Exception as e:
            print(f"[MQTT Play Error] {e}")

    # 2. Phát âm thanh ra tai nghe / loa máy tính
    if play_local:
        with open(temp_filename, "wb") as f:
            f.write(audio_data)
        subprocess.run(
            [FFPLAY_PATH, "-nodisp", "-autoexit", "-loglevel", "quiet", temp_filename],
            check=False
        )
        try:
            os.remove(temp_filename)
        except Exception:
            pass
    elif mqtt_client is not None:
        # Nếu chỉ phát qua Pi 5 mà không chạy ffplay local, tạm dừng theo độ dài âm thanh xấp xỉ
        est_duration = max(1.5, len(audio_data) / 5500.0)
        time.sleep(est_duration)


def main():
    parser = argparse.ArgumentParser(description="Run RAG Audio Dialogue Benchmark 300 Queries")
    parser.add_argument("--start-idx", type=int, default=1, help="Số thứ tự câu bắt đầu (1-based)")
    parser.add_argument("--limit", type=int, default=300, help="Số lượng câu muốn chạy")
    parser.add_argument("--no-audio", action="store_true", help="Chạy câm không phát tai nghe")
    parser.add_argument("--skip-question-audio", action="store_true", help="Chỉ phát câu trả lời của ADAM, không phát câu hỏi")
    parser.add_argument("--speaker-target", type=str, default="both", choices=["local", "pi5", "both"], help="Nơi phát âm thanh: 'local' (ffplay máy tính/tai nghe), 'pi5' (Loa robot MAX98357A qua MQTT), hoặc 'both' (cả hai)")
    parser.add_argument("--pi5-mqtt", type=str, default="100.76.109.87", help="IP Mosquitto broker của Pi 5")
    parser.add_argument("--pause-sec", type=float, default=1.0, help="Khoảng nghỉ giữa các câu (giây)")
    parser.add_argument("--corpus", type=str, default=CORPUS_PATH, help="Đường dẫn file corpus json")
    parser.add_argument("--output-json", type=str, default=OUTPUT_REPORT_JSON, help="Đường dẫn file report json")
    parser.add_argument("--output-csv", type=str, default=OUTPUT_RAW_CSV, help="Đường dẫn file raw csv")
    args = parser.parse_args()

    corpus_file = args.corpus
    output_raw_csv = args.output_csv
    output_report_json = args.output_json

    print("=" * 75)
    print("  ROBOT ADAM: KHỞI ĐỘNG BENCHMARK RAG & CSDL")
    print(f"  Corpus: {corpus_file}")
    print("  CHẾ ĐỘ ĐỐI THOẠI 2 CHIỀU QUA TAI NGHE:")
    print("  - Giọng Khách hỏi: Nữ (vi-VN-HoaiMyNeural)")
    print("  - Giọng Adam đáp : Nam (vi-VN-NamMinhNeural)")
    print(f"  Bắt đầu từ câu: {args.start_idx} | Số lượng: {args.limit}")
    print("=" * 75)

    # 1. Nạp Corpus
    with open(corpus_file, "r", encoding="utf-8") as f:
        corpus = json.load(f)

    target_streams = {"S1", "S2", "S4"}
    selected_queries = [q for q in corpus.get("queries", []) if q.get("stream") in target_streams]
    print(f"[*] Đã nạp thành công {len(selected_queries)} câu hỏi CSDL từ corpus.")

    start_pos = max(0, args.start_idx - 1)
    run_queries = selected_queries[start_pos : start_pos + args.limit]
    total_run = len(run_queries)
    print(f"[*] Số câu sẽ thực thi trong đợt này: {total_run} câu\n")

    # 2. Khởi tạo AdmissionAssistant
    print("[*] Đang khởi động não bộ AdmissionAssistant (Qwen 2.5:3b & SQLite)...")
    assistant = AdmissionAssistant()
    print("[*] Não bộ sẵn sàng!\n")

    # 3. Khởi tạo kết nối MQTT Loa Robot Pi 5 nếu có yêu cầu
    mqtt_client = None
    if not args.no_audio and args.speaker_target in ("pi5", "both"):
        try:
            import paho.mqtt.client as mqtt
            mqtt_client = mqtt.Client(client_id=f"rag_audio_bench_{int(time.time())}")
            mqtt_client.connect(args.pi5_mqtt, 1883, 60)
            mqtt_client.loop_start()
            print(f"[*] Đã kết nối MQTT thành công tới Loa Robot Pi 5 ({args.pi5_mqtt}:1883).")
        except Exception as e:
            print(f"[!] Cảnh báo: Không thể kết nối MQTT tới Loa Pi 5 ({e}). Tiếp tục phát qua tai nghe local.")
            mqtt_client = None

    os.makedirs(os.path.dirname(output_raw_csv), exist_ok=True)
    os.makedirs(os.path.dirname(output_report_json), exist_ok=True)

    csv_exists = os.path.exists(output_raw_csv) and (args.start_idx > 1)
    csv_file = open(output_raw_csv, "a" if csv_exists else "w", newline="", encoding="utf-8")
    csv_fieldnames = [
        "turn_idx", "query_id", "stream", "category", "query_text",
        "answer_text", "last_provider", "latency_s", "passed", "reason"
    ]
    csv_writer = csv.DictWriter(csv_file, fieldnames=csv_fieldnames)
    if not csv_exists:
        csv_writer.writeheader()

    passed_count = 0
    total_processed = 0
    results_list = []
    if csv_exists and os.path.exists(output_report_json):
        try:
            with open(output_report_json, "r", encoding="utf-8") as f_prev:
                prev_data = json.load(f_prev)
                results_list = prev_data.get("results", [])
                passed_count = sum(1 for r in results_list if r.get("passed") in (True, "True"))
                total_processed = len(results_list)
                print(f"[*] Tiếp tục đợt chạy: Đã nạp {total_processed} kết quả trước đó ({passed_count} PASS).")
        except Exception as e:
            print(f"[!] Không thể đọc checkpoint JSON ({e}), tiếp tục từ đầu danh sách mới.")

    for i, q in enumerate(run_queries, 1):
        global_idx = start_pos + i
        q_id = q.get("id", f"Q_{global_idx}")
        stream = q.get("stream", "")
        cat = q.get("category", "")
        q_text = q.get("query", "")

        print("\n" + "-" * 75)
        print(f"[{global_idx:03d}/{len(selected_queries)}] [{stream} | {cat}] ID: {q_id}")
        print(f"👩 Khách hỏi: \"{q_text}\"")

        # Phát giọng câu hỏi (Giọng Nữ) vào tai nghe (bỏ qua nếu bật --skip-question-audio)
        if not args.no_audio and not args.skip_question_audio:
            phonetic_q = expand_all_abbreviations(q_text)
            q_audio = _synthesize_azure_speech(phonetic_q, voice_style={"voice": "vi-VN-HoaiMyNeural"})
            if not q_audio:
                q_audio = download_tts(phonetic_q)
            if q_audio:
                play_audio_bytes(q_audio, f"/tmp/q_voice_{global_idx}.mp3", play_local=(args.speaker_target in ("local", "both")), mqtt_client=mqtt_client)
            time.sleep(0.3)

        # Reset session state để mỗi turn benchmark hoàn toàn độc lập, không bị rò context turn trước
        if hasattr(assistant, "session_manager") and hasattr(assistant.session_manager, "end_session"):
            assistant.session_manager.end_session(reason="benchmark_turn_reset")

        # Hỏi Adam
        t0 = time.time()
        try:
            answer = assistant.ask(q_text)
        except Exception as e:
            answer = f"Lỗi thực thi: {e}"
        latency = round(time.time() - t0, 3)

        provider = getattr(assistant, "last_provider", "unknown")

        # Kiểm chứng Ground Truth
        eval_res = verify_ground_truth(q, answer)
        is_pass = eval_res["passed"]
        reason = eval_res["reason"]

        if is_pass:
            passed_count += 1
            status_tag = "✅ PASS"
        else:
            status_tag = "⚠️ WARN"

        total_processed += 1
        acc_pct = round((passed_count / total_processed) * 100, 1)

        print(f"🤖 Adam đáp:  \"{answer}\"")
        print(f"📊 Đánh giá:  {status_tag} | Provider: {provider} | Độ trễ: {latency}s | Lũy kế đúng: {acc_pct}% ({passed_count}/{total_processed})")
        if not is_pass:
            print(f"   [Chi tiết]: {reason}")

        # Ghi CSV
        record = {
            "turn_idx": global_idx,
            "query_id": q_id,
            "stream": stream,
            "category": cat,
            "query_text": q_text,
            "answer_text": answer,
            "last_provider": provider,
            "latency_s": latency,
            "passed": is_pass,
            "reason": reason
        }
        csv_writer.writerow(record)
        csv_file.flush()
        results_list.append(record)

        # Phát giọng Adam trả lời (Giọng Nam) vào tai nghe & Loa Pi 5 (mở rộng đầy đủ chữ viết tắt)
        if not args.no_audio and answer and not answer.startswith("Lỗi thực thi"):
            phonetic_a = expand_all_abbreviations(answer)
            a_audio = _synthesize_azure_speech(phonetic_a, voice_style={"voice": "vi-VN-NamMinhNeural"})
            if not a_audio:
                a_audio = download_tts(phonetic_a)
            if a_audio:
                play_audio_bytes(a_audio, f"/tmp/a_voice_{global_idx}.mp3", play_local=(args.speaker_target in ("local", "both")), mqtt_client=mqtt_client)

        # Khoảng nghỉ giữa các câu
        time.sleep(args.pause_sec)

    csv_file.close()

    if mqtt_client is not None:
        try:
            mqtt_client.loop_stop()
            mqtt_client.disconnect()
        except Exception:
            pass

    # Lưu JSON Report
    report_data = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_queries_run": total_processed,
        "total_passed": passed_count,
        "accuracy_pct": round((passed_count / max(1, total_processed)) * 100, 2),
        "results": results_list
    }
    with open(output_report_json, "w", encoding="utf-8") as f_json:
        json.dump(report_data, f_json, indent=2, ensure_ascii=False)

    print("\n" + "=" * 75)
    print("  KẾT THÚC ĐỢT BENCHMARK RAG & CSDL")
    print(f"  Tổng số câu đã chạy: {total_processed}")
    print(f"  Số câu trả lời CHUẨN XÁC: {passed_count}/{total_processed} ({report_data['accuracy_pct']}%)")
    print(f"  Báo cáo chi tiết đã lưu tại: {output_report_json}")
    print("=" * 75)


if __name__ == "__main__":
    main()
