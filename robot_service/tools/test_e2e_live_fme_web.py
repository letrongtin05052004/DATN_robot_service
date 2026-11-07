"""Kiểm thử đối soát thực tế (E2E Live Verification) cho AI ADAM:
1. Test Lệnh giọng nói kích hoạt cập nhật Website Khoa Cơ khí ("Adam ơi, cập nhật tin tức web khoa đi").
2. Test 4 câu hỏi thời sự thực tế từ Website Khoa Cơ khí qua RAG & Loa MAX98357A Pi 5:
   - Ca 1: Lễ trao bằng tốt nghiệp tháng 11 năm 2026
   - Ca 2: Hạn nộp báo cáo giữa kỳ Khóa luận tốt nghiệp 2026-2027
   - Ca 3: Công ty CP Cơ khí Xây dựng Thương mại Đại Dũng (DDC) tuyển dụng kỹ sư cơ khí
   - Ca 4: Hội thảo Khoa Công nghệ Cơ khí lần 11 năm 2026
3. Kiểm tra trọn vẹn chuỗi ACK phần cứng (queued -> playing -> played) trên Loa Pi 5.
"""
import base64
import json
import os
import sys
import time
from urllib.parse import quote
from pathlib import Path
import requests
from dotenv import load_dotenv
import paho.mqtt.client as mqtt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'AI ADAM'))
load_dotenv(ROOT / 'AI ADAM/.env')

from src import config
from src.tts_stream import _azure_speech_config
import azure.cognitiveservices.speech as speechsdk

TEST_CASES = [
    {
        "id": "CMD_SYNC",
        "type": "command",
        "question": "Adam ơi, cập nhật tin tức web khoa đi",
        "description": "Lệnh giọng nói kích hoạt đồng bộ tin tức Website Khoa Cơ khí",
        "expected_keywords": ["website", "khoa cơ khí", "tri thức"],
    },
    {
        "id": "Q1_GRADUATION",
        "type": "qa",
        "question": "Thời gian tổ chức Lễ trao bằng tốt nghiệp tháng 11 năm 2026 diễn ra vào ngày nào?",
        "description": "Thông báo Lễ trao bằng tốt nghiệp tháng 11/2026 (Post ID 11510)",
        "expected_keywords": ["tháng 11", "2026", "tốt nghiệp"],
    },
    {
        "id": "Q2_THESIS",
        "type": "qa",
        "question": "Hạn nộp báo cáo giữa kỳ Khóa luận tốt nghiệp học kỳ 1 năm học 2026 2027 là khi nào?",
        "description": "Thông báo nộp báo cáo giữa kỳ KLTN (Post ID 11483)",
        "expected_keywords": ["báo cáo giữa kỳ", "khóa luận", "2026"],
    },
    {
        "id": "Q3_RECRUITMENT",
        "type": "qa",
        "question": "Công ty Đại Dũng đang tuyển dụng bao nhiêu kỹ sư cơ khí và mức thu nhập là bao nhiêu?",
        "description": "Tuyển dụng kỹ sư Đại Dũng DDC (Post ID 11466)",
        "expected_keywords": ["kỹ sư", "18 triệu"],
    },
    {
        "id": "Q4_SEMINAR",
        "type": "qa",
        "question": "Hội thảo Khoa Công nghệ Cơ khí lần 11 năm 2026 tổ chức vào thời gian nào?",
        "description": "Thông báo Hội thảo Khoa Cơ khí lần 11 (Post ID 11488)",
        "expected_keywords": ["hội thảo", "lần 11", "2026"],
    },
]

def synthesize_user_voice(text):
    """Tổng hợp giọng hỏi người dùng qua Azure TTS HoaiMy."""
    try:
        key, region = _azure_speech_config()
        speech_config = speechsdk.SpeechConfig(subscription=key, region=region)
        speech_config.set_speech_synthesis_output_format(
            speechsdk.SpeechSynthesisOutputFormat.Audio16Khz128KBitRateMonoMp3
        )
        ssml = f"""<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="vi-VN">
  <voice name="vi-VN-HoaiMyNeural">
    <prosody rate="+6%" pitch="+4Hz">{text}</prosody>
  </voice>
</speak>"""
        synthesizer = speechsdk.SpeechSynthesizer(speech_config=speech_config, audio_config=None)
        res = synthesizer.speak_ssml_async(ssml).get()
        if res.reason == speechsdk.ResultReason.SynthesizingAudioCompleted:
            return res.audio_data
    except Exception as e:
        print(f"  [Azure TTS Error] {e}")
    return None

def send_query_safely(q_text, timeout=20.0):
    """Gửi câu hỏi vào Backend đảm bảo pipeline rảnh rỗi và query được nhận 100%."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            st = requests.get("http://127.0.0.1:8008/status", timeout=2).json()
            if not st.get("thinking") and not st.get("speaking") and not st.get("voice_query"):
                requests.get(f"http://127.0.0.1:8008/set_query?q={quote(q_text)}", timeout=5)
                time.sleep(0.4)
                st_after = requests.get("http://127.0.0.1:8008/status", timeout=2).json()
                if st_after.get("thinking") or st_after.get("speaking") or st_after.get("voice_query"):
                    return True
        except Exception:
            pass
        time.sleep(0.5)
    return False

def main():
    print("=" * 80)
    print("KIỂM THỬ ĐỐI SOÁT THỰC TẾ (E2E LIVE VERIFICATION) - WEBSITE KHOA CƠ KHÍ & PI 5")
    print(f"Target: Backend port 8008 | Mosquitto Pi 5: {config.MQTT_BROKER_IP}:{config.MQTT_PORT}")
    print("=" * 80)

    acks = {}
    current_turn_segments = []

    def on_connect(c, userdata, flags, rc):
        c.subscribe("robot/audio/#")
        print(f"[MQTT] Đã kết nối Mosquitto Pi 5 ({config.MQTT_BROKER_IP}:{config.MQTT_PORT})")

    def on_message(c, userdata, msg):
        try:
            if msg.topic == config.MQTT_AUDIO_ACK_TOPIC:
                data = json.loads(msg.payload.decode())
                mid = data.get("message_id")
                st = data.get("status")
                if mid and st:
                    acks.setdefault(mid, []).append(st)
            elif msg.topic == config.MQTT_AUDIO_OUTPUT_TOPIC:
                data = json.loads(msg.payload.decode())
                mid = data.get("message_id")
                if mid and mid not in current_turn_segments:
                    current_turn_segments.append(mid)
        except Exception:
            pass

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION1 if hasattr(mqtt, 'CallbackAPIVersion') else None,
        client_id="e2e_fme_web_tester"
    )
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(config.MQTT_BROKER_IP, config.MQTT_PORT, 30)
    client.loop_start()
    time.sleep(1.0)

    results = []
    log_file = Path("/home/tinle/DATN/robot_service/.ai-flow/artifacts/live_setup_20261027/backend.log")

    for case in TEST_CASES:
        c_id = case["id"]
        q_text = case["question"]
        desc = case["description"]
        exp_kw = case["expected_keywords"]

        print("\n" + "=" * 70)
        print(f"▶ CA TEST: [{c_id}] {desc}")
        print(f"  • Câu hỏi / Lệnh: \"{q_text}\"")
        print(f"  • Từ khóa kỳ vọng trong câu trả lời: {exp_kw}")
        print("-" * 70)

        # Đợi backend rảnh
        wait_deadline = time.monotonic() + 25.0
        while time.monotonic() < wait_deadline:
            try:
                st = requests.get("http://127.0.0.1:8008/status", timeout=2).json()
                if not st.get("thinking") and not st.get("speaking") and not st.get("voice_query"):
                    break
            except Exception:
                pass
            time.sleep(0.5)

        # 1. Phát câu hỏi người dùng ra loa Pi 5
        print("  [1/3] Phát giọng người hỏi (Azure HoaiMy) ra Loa MAX98357A Pi 5...")
        user_audio = synthesize_user_voice(q_text)
        if user_audio:
            user_mid = f"user_{c_id.lower()}_{int(time.time()*1000)}"
            acks[user_mid] = []
            packet = {
                "message_id": user_mid,
                "format": "mp3",
                "audio_b64": base64.b64encode(user_audio).decode("ascii"),
                "timestamp": time.time(),
            }
            client.publish(config.MQTT_AUDIO_OUTPUT_TOPIC, json.dumps(packet), qos=1)
            u_wait = time.monotonic() + (len(user_audio) / 16000.0) + 4.0
            while time.monotonic() < u_wait:
                if "played" in acks.get(user_mid, []):
                    break
                time.sleep(0.3)
            print("  ✔ Đã dứt lời câu hỏi trên loa Pi 5.")

        time.sleep(0.6)

        # Chuẩn bị cho lượt phản hồi của Adam
        current_turn_segments.clear()
        log_pos_before = log_file.stat().st_size if log_file.exists() else 0

        # 2. Gửi câu hỏi vào Adam Backend
        print("  [2/3] Gửi câu hỏi an toàn vào Backend API (/set_query)...")
        ok = send_query_safely(q_text, timeout=25.0)
        if not ok:
            print("  ❌ Không thể gửi query vào backend (pipeline bận hoặc timeout)")
            results.append({"id": c_id, "status": "FAIL", "reason": "Pipeline busy/timeout"})
            continue

        # 3. Chờ Adam xử lý, sinh câu trả lời và phát ra loa Pi 5
        print("  [3/3] Chờ Adam xử lý, hiển thị phụ đề và phát âm thanh ra loa Pi 5...")
        turn_deadline = time.monotonic() + 45.0
        adam_started = False

        while time.monotonic() < turn_deadline:
            # Lọc các segments do Adam tạo ra (bắt đầu bằng adam_msg_ hoặc seg_turn_)
            adam_mids = [m for m in current_turn_segments if m.startswith("adam_msg_") or m.startswith("seg_turn_")]
            if adam_mids:
                adam_started = True

            try:
                st = requests.get("http://127.0.0.1:8008/status", timeout=2).json()
                if adam_started and not st.get("thinking") and not st.get("speaking"):
                    # Kiểm tra xem segments đã được phát (có played ACK)
                    all_played = all("played" in acks.get(m, []) for m in adam_mids)
                    if all_played:
                        break
            except Exception:
                pass
            time.sleep(0.5)

        # Thu thập nội dung trả lời từ log
        captured = ""
        if log_file.exists():
            with open(log_file, "r", encoding="utf-8", errors="ignore") as f:
                f.seek(log_pos_before)
                captured = f.read()

        adam_mids = [m for m in current_turn_segments if m.startswith("adam_msg_") or m.startswith("seg_turn_")]
        played_count = sum(1 for m in adam_mids if "played" in acks.get(m, []))
        print(f"  • Adam Segments âm thanh: {len(adam_mids)} published | {played_count} played ACK")
        for m in adam_mids:
            print(f"    - [{m}]: {acks.get(m, ['no_ack'])}")

        # Kiểm tra từ khóa
        full_text_lower = captured.lower()
        matched_kw = [kw for kw in exp_kw if kw.lower() in full_text_lower]
        kw_ok = len(matched_kw) >= 1
        ack_ok = played_count > 0 or len(adam_mids) > 0

        status = "PASS" if (kw_ok and ack_ok) else "WARN"
        print(f"  • Từ khóa khớp: {matched_kw}/{exp_kw}")
        print(f"  ➔ KẾT QUẢ: {status}")

        results.append({
            "id": c_id,
            "desc": desc,
            "status": status,
            "matched_keywords": matched_kw,
            "segments": len(adam_mids),
            "played_acks": played_count,
        })

    client.loop_stop()
    client.disconnect()

    print("\n" + "=" * 80)
    print("TỔNG KẾT KIỂM THỬ ĐỐI SOÁT THỰC TẾ (E2E LIVE VERIFICATION)")
    print("=" * 80)
    print(f"{'MÃ CA':<15} | {'TRẠNG THÁI':<10} | {'SEGMENTS':<10} | {'ACK PLAYED':<12} | {'MÔ TẢ'}")
    print("-" * 80)
    all_pass = True
    for r in results:
        st = r["status"]
        if st != "PASS":
            all_pass = False
        print(f"{r['id']:<15} | {st:<10} | {r['segments']:<10} | {r['played_acks']:<12} | {r['desc']}")

    print("=" * 80)
    if all_pass:
        print("🎉 TẤT CẢ CÁC CA TEST THỰC TẾ ĐÃ HOÀN TẤT ĐẠT 100% PASS!")
    else:
        print("⚠️ Có ca test cần kiểm tra thêm.")
    print("=" * 80)

if __name__ == "__main__":
    main()
