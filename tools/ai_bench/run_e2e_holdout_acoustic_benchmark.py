#!/usr/bin/env python3
"""
Benchmark Toàn Trình E2E Âm Học Thực Tế (Acoustic Over-The-Air) cho Bộ CSDL Holdout 200 câu.
- Không phát âm thanh trên loa laptop (Loa laptop hoàn toàn tắt/im lặng).
- Phát câu hỏi mẫu kèm Wake-word ("Adam ơi, ...") bằng giọng Nữ qua Loa Pi 5 vào không khí.
- Micro I2S INMP441 trên Robot thu âm thanh thực tế qua đường truyền sóng âm phòng.
- Backend Laptop (robot_backend.py) nhận gói WAV, nhận diện STT, định tuyến RAG/CSDL, sinh TTS.
- Robot ADAM phát câu trả lời qua Loa I2S MAX98357A bằng giọng Nam đĩnh đạc.
- Đồng bộ khẩu hình và biểu cảm khuôn mặt thời gian thực tới Tablet Android.
"""

import os
import sys
import re
import json
import time
import csv
import argparse
import subprocess
import threading
from pathlib import Path
from typing import Dict, Any, List, Optional

import paho.mqtt.client as mqtt

# Thêm đường dẫn project vào sys.path
PROJECT_ROOT = Path(__file__).resolve().parents[2]
AI_ADAM_DIR = PROJECT_ROOT / "robot_service" / "AI ADAM"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(AI_ADAM_DIR) not in sys.path:
    sys.path.insert(0, str(AI_ADAM_DIR))

from src.tts_stream import _synthesize_azure_speech, download_tts
from tools.ai_bench.run_rag_audio_benchmark import (
    expand_all_abbreviations,
    verify_ground_truth
)

CORPUS_PATH = PROJECT_ROOT / "outputs" / "ai_benchmark" / "corpus" / "holdout_db_queries_v1.json"
OUTPUT_RAW_CSV = PROJECT_ROOT / "outputs" / "ai_benchmark" / "raw" / "holdout_e2e_acoustic_turns.csv"
OUTPUT_REPORT_JSON = PROJECT_ROOT / "outputs" / "ai_benchmark" / "results" / "holdout_e2e_acoustic_results.json"

PI5_SSH = os.getenv("ADAM_PI5_SSH", "pi5@100.76.109.87")
PI5_MQTT_BROKER = os.getenv("ADAM_MQTT_BROKER", "100.76.109.87")
PI5_MQTT_PORT = int(os.getenv("ADAM_MQTT_PORT", "1883"))
LOCAL_PROMPT_DIR = Path("/tmp/adam_e2e_prompts")
REMOTE_PROMPT_DIR = "/tmp/adam_e2e_prompts"
SPEAKER_DEVICE = "plughw:CARD=sndrpigooglevoi,DEV=0"


class AcousticE2EHoldoutRunner:
    def __init__(self, pi5_ssh: str = PI5_SSH, mqtt_broker: str = PI5_MQTT_BROKER, mqtt_port: int = PI5_MQTT_PORT):
        self.pi5_ssh = pi5_ssh
        self.mqtt_broker = mqtt_broker
        self.mqtt_port = mqtt_port

        try:
            from paho.mqtt.enums import CallbackAPIVersion
            self.mqtt_client = mqtt.Client(callback_api_version=CallbackAPIVersion.VERSION2, client_id=f"e2e_acoustic_holdout_{int(time.time())}")
        except Exception:
            self.mqtt_client = mqtt.Client(client_id=f"e2e_acoustic_holdout_{int(time.time())}")

        self.mqtt_client.on_connect = self._on_connect
        self.mqtt_client.on_message = self._on_message

        self._lock = threading.Lock()
        self._current_events: Dict[str, Any] = {}
        self._input_event = threading.Event()
        self._output_event = threading.Event()
        self._telemetry_event = threading.Event()
        self._ack_playing_event = threading.Event()
        self._ack_played_event = threading.Event()

    def _on_connect(self, client, userdata, flags, rc, properties=None):
        if rc == 0:
            client.subscribe("robot/audio/input", qos=1)
            client.subscribe("robot/audio/output", qos=1)
            client.subscribe("robot/audio/ack", qos=1)
            client.subscribe("robot/ai/turn_telemetry", qos=1)
            print(f"[*] [MQTT] Đã kết nối và subscribe các topic giám sát trên broker {self.mqtt_broker}:{self.mqtt_port}")

    def _on_message(self, client, userdata, msg):
        recv_time = time.time()
        topic = msg.topic

        with self._lock:
            if topic == "robot/audio/input":
                self._current_events["t1_input_recv"] = recv_time
                self._current_events["input_bytes_len"] = len(msg.payload)
                self._input_event.set()
            elif topic == "robot/audio/output":
                self._current_events["t7_output_sent"] = recv_time
                self._current_events["output_bytes_len"] = len(msg.payload)
                self._output_event.set()
            elif topic == "robot/ai/turn_telemetry":
                try:
                    payload = json.loads(msg.payload.decode("utf-8"))
                    self._current_events["last_provider"] = payload.get("last_provider", "unknown")
                    self._current_events["raw_stt"] = payload.get("raw_stt", "")
                    self._current_events["cleaned_question"] = payload.get("cleaned_question", "")
                    self._current_events["answer"] = payload.get("answer", "")
                    self._telemetry_event.set()
                except Exception:
                    pass
            elif topic == "robot/audio/ack":
                try:
                    payload = json.loads(msg.payload.decode("utf-8"))
                    status = payload.get("status")
                    ts = payload.get("timestamp", recv_time)
                    if status == "playing":
                        self._current_events["t9_ack_playing"] = ts
                        self._current_events["duration_ms"] = payload.get("duration_ms", 0)
                        self._ack_playing_event.set()
                    elif status == "played":
                        self._current_events["t_played"] = ts
                        self._ack_played_event.set()
                except Exception:
                    pass

    def start_mqtt(self):
        self.mqtt_client.connect(self.mqtt_broker, self.mqtt_port, 60)
        self.mqtt_client.loop_start()
        time.sleep(1.0)

    def stop_mqtt(self):
        self.mqtt_client.loop_stop()
        self.mqtt_client.disconnect()

    def wait_for_speaker_free(self, timeout: float = 30.0) -> bool:
        """Chờ thiết bị ALSA trên Pi 5 rảnh rỗi và cooldown."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            res = subprocess.run(
                ["ssh", "-o", "ConnectTimeout=3", self.pi5_ssh, "fuser /dev/snd/pcmC2D0p 2>/dev/null || true"],
                capture_output=True, text=True
            )
            if not res.stdout.strip():
                time.sleep(1.5)  # Cooldown ngắn
                return True
            time.sleep(0.5)
        return False

    def synthesize_and_sync_prompt(self, idx: int, speech_text: str) -> Optional[str]:
        """Tạo file WAV 16kHz cho câu hỏi (có wakeword) và sync sang Pi 5."""
        LOCAL_PROMPT_DIR.mkdir(parents=True, exist_ok=True)
        local_wav = LOCAL_PROMPT_DIR / f"prompt_{idx:03d}.wav"
        remote_wav = f"{REMOTE_PROMPT_DIR}/prompt_{idx:03d}.wav"

        if not local_wav.exists() or os.getenv("FORCE_REGEN_PROMPTS", "1") == "1":
            phonetic_q = expand_all_abbreviations(speech_text)
            # Dùng 'Adam ơi!' để gTTS phát âm tự nhiên, dứt khoát
            tts_text = phonetic_q
            try:
                from gtts import gTTS
                import io
                fp = io.BytesIO()
                gTTS(text=tts_text, lang="vi").write_to_fp(fp)
                audio_bytes = fp.getvalue()
            except Exception:
                audio_bytes = download_tts(phonetic_q)
            if not audio_bytes:
                print(f"[!] Lỗi: Không thể tổng hợp âm thanh cho câu {idx}")
                return None

            # Convert sang WAV 16kHz mono chuẩn cho aplay kèm 1000ms lead silence chống cắt âm
            proc = subprocess.Popen(
                ["ffmpeg", "-y", "-i", "pipe:0", "-af", "adelay=1000|1000,volume=0.9", "-ar", "16000", "-ac", "1", "-f", "wav", str(local_wav)],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            proc.communicate(input=audio_bytes)

        # Sync sang Pi 5
        subprocess.run(
            ["ssh", "-o", "ConnectTimeout=5", self.pi5_ssh, f"mkdir -p {REMOTE_PROMPT_DIR}"],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        res = subprocess.run(
            ["scp", "-q", "-o", "ConnectTimeout=5", str(local_wav), f"{self.pi5_ssh}:{remote_wav}"],
            capture_output=True
        )
        if res.returncode != 0:
            print(f"[!] Lỗi SCP file sang Pi 5: {res.stderr.decode('utf-8', errors='ignore')}")
            return None

        return remote_wav


def main():
    parser = argparse.ArgumentParser(description="Run E2E Physical Acoustic Benchmark 200 Queries (Holdout DB)")
    parser.add_argument("--start-idx", type=int, default=1, help="Số thứ tự câu bắt đầu (1-based)")
    parser.add_argument("--limit", type=int, default=200, help="Số lượng câu muốn chạy")
    parser.add_argument("--corpus", type=str, default=str(CORPUS_PATH), help="File corpus JSON")
    parser.add_argument("--output-json", type=str, default=str(OUTPUT_REPORT_JSON), help="File JSON kết quả")
    parser.add_argument("--output-csv", type=str, default=str(OUTPUT_RAW_CSV), help="File CSV chi tiết")
    parser.add_argument("--cooldown-sec", type=float, default=2.0, help="Thời gian nghỉ giữa các lượt (giây)")
    args = parser.parse_args()

    print("=" * 80)
    print("  ROBOT ADAM: KHỞI ĐỘNG BENCHMARK TOÀN TRÌNH E2E ÂM HỌC THỰC TẾ")
    print(f"  Corpus: {args.corpus}")
    print("  CƠ CHẾ: PHÁT CÂU HỎI KÈM WAKE-WORD CHO ADAM NGHE QUA MIC VÀ TRẢ LỜI")
    print("  - Loa Laptop: HOÀN TOÀN TẮT (0% tiếng ồn từ máy tính)")
    print("  - Câu hỏi phát qua: Loa Pi 5 (MAX98357A) -> Micro INMP441 thu sóng âm phòng")
    print("  - Wake-word: 'Adam ơi, ...'")
    print("  - Adam đáp qua: Loa Pi 5 (MAX98357A) + Khẩu hình Tablet WebSocket")
    print(f"  Bắt đầu: Câu {args.start_idx} | Số lượng: {args.limit}")
    print("=" * 80)

    # Nạp Corpus
    with open(args.corpus, "r", encoding="utf-8") as f:
        corpus_data = json.load(f)

    target_streams = {"S1", "S2", "S4"}
    queries = [q for q in corpus_data.get("queries", []) if q.get("stream") in target_streams]
    start_pos = max(0, args.start_idx - 1)
    run_queries = queries[start_pos : start_pos + args.limit]

    runner = AcousticE2EHoldoutRunner()
    runner.start_mqtt()

    os.makedirs(os.path.dirname(args.output_csv), exist_ok=True)
    os.makedirs(os.path.dirname(args.output_json), exist_ok=True)

    csv_exists = os.path.exists(args.output_csv) and (args.start_idx > 1)
    csv_file = open(args.output_csv, "a" if csv_exists else "w", newline="", encoding="utf-8")
    fieldnames = [
        "turn_idx", "query_id", "stream", "category", "speech_text", "raw_stt",
        "answer_text", "last_provider", "turnaround_s", "vad_silence_s",
        "ai_compute_s", "duration_ms", "passed", "reason"
    ]
    csv_writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
    if not csv_exists:
        csv_writer.writeheader()

    passed_count = 0
    total_processed = 0
    results_list = []

    if csv_exists and os.path.exists(args.output_json):
        try:
            with open(args.output_json, "r", encoding="utf-8") as f_prev:
                prev_data = json.load(f_prev)
                results_list = prev_data.get("results", [])
                passed_count = sum(1 for r in results_list if r.get("passed") in (True, "True"))
                total_processed = len(results_list)
                print(f"[*] Tiếp tục: Đã nạp {total_processed} lượt trước ({passed_count} PASS).")
        except Exception as e:
            print(f"[!] Không thể đọc checkpoint JSON: {e}")

    try:
        for i, q in enumerate(run_queries, start=1):
            global_idx = start_pos + i
            q_id = q.get("id", f"Q_{global_idx}")
            stream = q.get("stream", "")
            cat = q.get("category", "")
            raw_q = q.get("query", "")

            # Thêm wakeword chuẩn xác
            if not any(raw_q.lower().startswith(w) for w in ["adam ơi", "xin chào adam", "chào adam", "xin chào"]):
                speech_text = f"Adam ơi! {raw_q}"
            else:
                speech_text = raw_q

            print("\n" + "-" * 75)
            print(f"[{global_idx:03d}/{len(queries)}] [{stream} | {cat}] ID: {q_id}")
            print(f"🎤 Đang chuẩn bị và phát câu hỏi: \"{speech_text}\"...")

            # 1. Tổng hợp và sync file WAV
            remote_wav = runner.synthesize_and_sync_prompt(global_idx, speech_text)
            if not remote_wav:
                print(f"  [LỖI] Không thể chuẩn bị âm thanh câu {global_idx}, bỏ qua.")
                continue

            # 2. Chờ loa ALSA rảnh
            runner.wait_for_speaker_free(timeout=30.0)

            # 3. Reset các sự kiện MQTT
            with runner._lock:
                runner._current_events = {}
                runner._input_event.clear()
                runner._output_event.clear()
                runner._telemetry_event.clear()
                runner._ack_playing_event.clear()
                runner._ack_played_event.clear()

            # 4. Phát câu hỏi qua Loa Pi 5 (không dùng loa laptop)
            t0 = time.time()
            play_cmd = f"aplay -q -D {SPEAKER_DEVICE} {remote_wav}"
            subprocess.run(["ssh", "-o", "ConnectTimeout=5", runner.pi5_ssh, play_cmd], check=False)
            t_speech_end = time.time()

            # 5. Chờ micro INMP441 bắt tiếng nói và VAD gửi lên MQTT (timeout 18s)
            got_input = runner._input_event.wait(timeout=18.0)
            t1_input = runner._current_events.get("t1_input_recv", time.time())
            vad_silence = round(max(0.01, t1_input - t_speech_end), 3) if got_input else 0.0

            if not got_input:
                print(f"  ⚠️ [WARN] Micro INMP441 không thu được âm thanh (timeout 18s).")

            # 6. Chờ Backend xử lý STT -> RAG -> TTS và gửi telemetry (timeout 30s)
            got_telemetry = runner._telemetry_event.wait(timeout=30.0)
            t7_output = runner._current_events.get("t7_output_sent", time.time())
            ai_compute = round(max(0.01, t7_output - t1_input), 3) if got_input else 0.0

            raw_stt = runner._current_events.get("raw_stt", "")
            answer = runner._current_events.get("answer", "")
            provider = runner._current_events.get("last_provider", "unknown")

            # 7. Chờ Robot bắt đầu phát trả lời
            got_playing = runner._ack_playing_event.wait(timeout=15.0)
            t9_playing = runner._current_events.get("t9_ack_playing", time.time())
            turnaround_s = round(max(0.01, t9_playing - t_speech_end), 3) if got_playing else 0.0

            # 8. Chờ Robot phát xong câu trả lời
            got_played = runner._ack_played_event.wait(timeout=35.0)
            duration_ms = runner._current_events.get("duration_ms", 0)

            # 9. Đánh giá Ground Truth
            eval_res = verify_ground_truth(q, answer)
            is_pass = eval_res["passed"] and bool(answer)
            reason = eval_res["reason"] if answer else "Chưa nhận được câu trả lời từ Backend"

            if is_pass:
                passed_count += 1
                status_tag = "✅ PASS"
            else:
                status_tag = "⚠️ WARN"

            total_processed += 1
            acc_pct = round((passed_count / max(1, total_processed)) * 100, 1)

            print(f"👂 STT nghe được: \"{raw_stt}\"")
            print(f"🤖 Adam trả lời: \"{answer}\"")
            print(f"📊 Đánh giá: {status_tag} | Provider: {provider} | Turnaround: {turnaround_s}s | AI compute: {ai_compute}s | Lũy kế: {acc_pct}% ({passed_count}/{total_processed})")
            if not is_pass:
                print(f"   [Chi tiết lỗi]: {reason}")

            # Ghi CSV
            record = {
                "turn_idx": global_idx,
                "query_id": q_id,
                "stream": stream,
                "category": cat,
                "speech_text": speech_text,
                "raw_stt": raw_stt,
                "answer_text": answer,
                "last_provider": provider,
                "turnaround_s": turnaround_s,
                "vad_silence_s": vad_silence,
                "ai_compute_s": ai_compute,
                "duration_ms": duration_ms,
                "passed": is_pass,
                "reason": reason
            }
            csv_writer.writerow(record)
            csv_file.flush()
            results_list.append(record)

            time.sleep(args.cooldown_sec)

    finally:
        csv_file.close()
        runner.stop_mqtt()

    # Xuất báo cáo JSON
    report_data = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "protocol": "Physical Acoustic Over-The-Air E2E Benchmark",
        "hardware": "Raspberry Pi 5 (I2S MAX98357A Speaker + I2S INMP441 Microphone)",
        "wakeword": "Adam ơi",
        "laptop_speaker": "OFF",
        "total_queries_run": total_processed,
        "total_passed": passed_count,
        "accuracy_pct": round((passed_count / max(1, total_processed)) * 100, 2),
        "results": results_list
    }
    with open(args.output_json, "w", encoding="utf-8") as f_json:
        json.dump(report_data, f_json, indent=2, ensure_ascii=False)

    print("\n" + "=" * 80)
    print("  HOÀN TẤT ĐỢT BENCHMARK TOÀN TRÌNH E2E ÂM HỌC THỰC TẾ")
    print(f"  Tổng số câu đã thực thi: {total_processed}")
    print(f"  Số câu trả lời CHUẨN XÁC: {passed_count}/{total_processed} ({report_data['accuracy_pct']}%)")
    print(f"  File kết quả CSV: {args.output_csv}")
    print(f"  File báo cáo JSON: {args.output_json}")
    print("=" * 80)


if __name__ == "__main__":
    main()
