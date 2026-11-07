"""Script thực hiện 10 lượt test thực tế:
1. Phát giọng hỏi thực tế của người dùng ra loa Pi 5 (Azure TTS HoaiMy giọng nữ)
2. Đồng thời set mức logic trạng thái (User Affect) cho Adam
3. Để Adam xử lý câu hỏi qua LLM & RAG, quyết định cảm xúc và tone giọng
4. Thu về data tone giọng Adam trả lời (Rate, Pitch, Audio bytes, ACK Pi 5)
5. Đối soát với mức logic kỳ vọng và xuất bảng tổng hợp.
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
from src.tts_stream import download_tts, _azure_speech_config
import azure.cognitiveservices.speech as speechsdk

TEST_CASES = [
    {
        "turn": 1,
        "question": "Chào Adam, hôm nay thời tiết đẹp quá!",
        "user_affect": "happy",
        "scenario": "Lời chào vui vẻ",
        "expected_tones": ["WELCOMING", "HAPPY"],
        "expected_rate_pitch": [("+4%", "+2Hz"), ("+16%", "+12Hz")]
    },
    {
        "turn": 2,
        "question": "Mã ngành của ngành Công nghệ Kỹ thuật Cơ khí là bao nhiêu?",
        "user_affect": "neutral",
        "scenario": "Hỏi mã ngành kỹ thuật",
        "expected_tones": ["FOCUSED", "EXPLAINING"],
        "expected_rate_pitch": [("-2%", "+0Hz"), ("+0%", "+0Hz")]
    },
    {
        "turn": 3,
        "question": "Tôi vừa thi trượt môn thực hành, tôi buồn quá Adam ơi.",
        "user_affect": "sad",
        "scenario": "Người dùng chia sẻ nỗi buồn",
        "expected_tones": ["EMPATHETIC", "REASSURING", "SAD"],
        "expected_rate_pitch": [("-18%", "-10Hz"), ("-7%", "-2Hz"), ("-5%", "-1Hz")]
    },
    {
        "turn": 4,
        "question": "Cảm ơn Adam rất nhiều nhé, bạn trả lời rất thông minh và nhiệt tình!",
        "user_affect": "happy",
        "scenario": "Khen ngợi và cảm ơn",
        "expected_tones": ["HAPPY", "CELEBRATING"],
        "expected_rate_pitch": [("+16%", "+12Hz")]
    },
    {
        "turn": 5,
        "question": "Hãy phân tích giúp tôi các hướng chuyên ngành của Khoa Cơ khí?",
        "user_affect": "neutral",
        "scenario": "Hỏi phân tích chuyên sâu",
        "expected_tones": ["FOCUSED", "EXPLAINING", "THINKING", "NORMAL"],
        "expected_rate_pitch": [("-2%", "+0Hz"), ("+0%", "+0Hz"), ("-3%", "-1Hz")]
    },
    {
        "turn": 6,
        "question": "Bạn tên là gì và nhiệm vụ của bạn tại trường là gì?",
        "user_affect": "neutral",
        "scenario": "Hỏi thông tin cơ bản của Robot",
        "expected_tones": ["NORMAL", "WELCOMING", "EXPLAINING"],
        "expected_rate_pitch": [("+0%", "+0Hz"), ("+4%", "+2Hz")]
    },
    {
        "turn": 7,
        "question": "Chương trình học cơ khí có khó và nặng không, tôi rất lo lắng?",
        "user_affect": "fear",
        "scenario": "Bày tỏ lo lắng, bất an",
        "expected_tones": ["REASSURING", "EMPATHETIC", "EXPLAINING"],
        "expected_rate_pitch": [("-5%", "-1Hz"), ("-7%", "-2Hz"), ("+0%", "+0Hz")]
    },
    {
        "turn": 8,
        "question": "Khoa Công nghệ Cơ khí đã đạt kiểm định quốc tế ABET rồi, tuyệt vời chúc mừng khoa!",
        "user_affect": "happy",
        "scenario": "Chúc mừng thành tích",
        "expected_tones": ["HAPPY", "CELEBRATING", "BIG_SMILE"],
        "expected_rate_pitch": [("+16%", "+12Hz")]
    },
    {
        "turn": 9,
        "question": "Sinh viên ngành Công nghệ Kỹ thuật Cơ khí cần học bao nhiêu tín chỉ?",
        "user_affect": "neutral",
        "scenario": "Hỏi số tín chỉ kỹ thuật",
        "expected_tones": ["FOCUSED", "EXPLAINING"],
        "expected_rate_pitch": [("-2%", "+0Hz"), ("+0%", "+0Hz")]
    },
    {
        "turn": 10,
        "question": "Cảm ơn bạn nhé, tạm biệt Adam chúc bạn một ngày vui vẻ!",
        "user_affect": "happy",
        "scenario": "Tạm biệt thân thiện",
        "expected_tones": ["WELCOMING", "HAPPY"],
        "expected_rate_pitch": [("+4%", "+2Hz"), ("+16%", "+12Hz")]
    },
]

def synthesize_user_voice(text, affect):
    """Tổng hợp giọng hỏi của người dùng (giọng nữ HoaiMy) phát ra loa."""
    key, region = _azure_speech_config()
    speech_config = speechsdk.SpeechConfig(subscription=key, region=region)
    speech_config.set_speech_synthesis_output_format(
        speechsdk.SpeechSynthesisOutputFormat.Audio16Khz128KBitRateMonoMp3
    )
    # Giọng người hỏi: vi-VN-HoaiMyNeural
    pitch_val = "+10Hz" if affect == "happy" else ("-8Hz" if affect == "sad" else "+0Hz")
    rate_val = "+8%" if affect == "happy" else ("-6%" if affect == "sad" else "+0%")
    ssml = f"""<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="vi-VN">
  <voice name="vi-VN-HoaiMyNeural">
    <prosody rate="{rate_val}" pitch="{pitch_val}">{text}</prosody>
  </voice>
</speak>"""
    synthesizer = speechsdk.SpeechSynthesizer(speech_config=speech_config, audio_config=None)
    res = synthesizer.speak_ssml_async(ssml).get()
    if res.reason == speechsdk.ResultReason.SynthesizingAudioCompleted:
        return res.audio_data
    return None

def main():
    print("=" * 80)
    print("BẮT ĐẦU 10 LƯỢT TEST THỰC TẾ: PHÁT GIỌNG HỎI & ĐÁNH GIÁ TONE GIỌNG ADAM")
    print("=" * 80)

    # Khởi tạo MQTT client lắng nghe ACK và Audio Output
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION1 if hasattr(mqtt, 'CallbackAPIVersion') else None,
        client_id="e2e_10_turns_tester"
    )
    acks = {}
    published_segments = []

    def on_connect(c, userdata, flags, rc):
        c.subscribe("robot/audio/#")
        print(f"[MQTT] Connected to Mosquitto {config.MQTT_BROKER_IP}:{config.MQTT_PORT}")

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
                if mid:
                    published_segments.append(mid)
        except Exception:
            pass

    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(config.MQTT_BROKER_IP, config.MQTT_PORT, 30)
    client.loop_start()
    time.sleep(1.0)

    results = []

    log_file = Path("/home/tinle/DATN/robot_service/.ai-flow/artifacts/live_setup_20261027/backend.log")

    for case in TEST_CASES:
        t_num = case["turn"]
        q_text = case["question"]
        aff = case["user_affect"]
        scen = case["scenario"]

        print("\n" + "=" * 70)
        print(f"▶ LƯỢT {t_num}/10 | Kịch bản: {scen}")
        print(f"  • Người dùng hỏi: \"{q_text}\"")
        print(f"  • Set logic user_affect: '{aff}'")
        print(f"  • Tone kỳ vọng: {case['expected_tones']}")
        print("-" * 70)

        # Chờ backend hoàn toàn rảnh rỗi trước khi bắt đầu lượt mới
        wait_idle_deadline = time.monotonic() + 30.0
        while time.monotonic() < wait_idle_deadline:
            try:
                st = requests.get("http://127.0.0.1:8008/status", timeout=2).json()
                if not st.get("thinking") and not st.get("speaking") and not st.get("voice_query"):
                    break
            except Exception:
                pass
            time.sleep(0.5)

        # 1. Phát giọng hỏi thực tế của người dùng ra loa Pi 5
        print(f"  [1/4] Đang tổng hợp giọng nói người hỏi (Azure vi-VN-HoaiMyNeural)...")
        user_audio = synthesize_user_voice(q_text, aff)
        if user_audio:
            user_mid = f"user_q_t{t_num}_{int(time.time()*1000)}"
            acks[user_mid] = []
            packet = {
                "message_id": user_mid,
                "format": "mp3",
                "audio_b64": base64.b64encode(user_audio).decode("ascii"),
                "timestamp": time.time(),
            }
            client.publish(config.MQTT_AUDIO_OUTPUT_TOPIC, json.dumps(packet), qos=1)
            print(f"  [Loa Pi 5] Đã phát giọng hỏi ({len(user_audio)} bytes) ra Loa MAX98357A...")
            
            # Chờ loa phát xong câu hỏi
            u_deadline = time.monotonic() + (len(user_audio) / 16000.0) + 4.0
            while time.monotonic() < u_deadline:
                if "played" in acks.get(user_mid, []):
                    break
                time.sleep(0.3)
            print(f"  ✔ Người dùng đã dứt lời câu hỏi.")

        time.sleep(0.8)

        # 2. Gửi câu hỏi và set mức logic affect cho Adam
        log_pos_before = log_file.stat().st_size if log_file.exists() else 0
        print(f"  [2/4] Gửi câu hỏi vào Adam Backend kèm mức logic affect='{aff}'...")
        
        url = f"http://127.0.0.1:8008/set_query?q={quote(q_text)}&affect={quote(aff)}"
        resp = requests.get(url, timeout=5)
        assert resp.status_code == 200, f"Lỗi gọi backend: {resp.status_code}"

        # 3. Chờ Adam xử lý, chọn Emotion & sinh âm thanh
        print(f"  [3/4] Chờ Adam suy nghĩ, trả lời và phát ra loa Pi 5...")
        
        adam_emotion = None
        adam_voice_rate = None
        adam_voice_pitch = None
        adam_answer_text = ""
        adam_mids = []

        turn_deadline = time.monotonic() + 45.0
        turn_completed = False

        while time.monotonic() < turn_deadline:
            if log_file.exists():
                with open(log_file, "r", encoding="utf-8", errors="ignore") as f:
                    f.seek(log_pos_before)
                    new_logs = f.read()
                    
                    # Parse telemetry segment
                    for line in new_logs.splitlines():
                        if "[AI ADAM Telemetry] Segment" in line and not adam_emotion:
                            # [AI ADAM Telemetry] Segment 1: emotion=..., voice=VoiceStyle(rate='...', pitch='...')
                            if "emotion=" in line:
                                adam_emotion = line.split("emotion=")[1].split(",")[0].strip()
                            if "rate=" in line:
                                adam_voice_rate = line.split("rate=")[1].split(",")[0].strip().strip("'\"")
                            if "pitch=" in line:
                                adam_voice_pitch = line.split("pitch=")[1].split(",")[0].strip().strip("'\"")
                        if "Published" in line and "msg_id=" in line:
                            mid_found = line.split("msg_id=")[1].split("]")[0].strip()
                            if mid_found not in adam_mids:
                                adam_mids.append(mid_found)
                        if "-> Đã trả lời xong:" in line:
                            adam_answer_text = line.split("-> Đã trả lời xong:")[1].strip()
                            turn_completed = True
                            
            if turn_completed:
                # Kiểm tra tất cả segments đã phát xong (played) trên Pi 5
                if adam_mids and all("played" in acks.get(m, []) for m in adam_mids):
                    break
            time.sleep(0.5)

        # 4. Thu về kết quả và đối soát
        print(f"  [4/4] Thu nhận kết quả trả lời của Adam:")
        print(f"  • Câu trả lời: \"{adam_answer_text}\"")
        print(f"  • Cảm xúc Adam chọn: {adam_emotion}")
        print(f"  • Tone thực tế: Rate={adam_voice_rate}, Pitch={adam_voice_pitch}")

        # Kiểm tra tính khớp logic
        is_pass = False
        if adam_emotion in case["expected_tones"]:
            is_pass = True
        elif any(adam_voice_rate == exp[0] and adam_voice_pitch == exp[1] for exp in case["expected_rate_pitch"]):
            is_pass = True

        ack_chains = [f"{m}: {' -> '.join(acks.get(m, []))}" for m in adam_mids]
        ack_summary = " | ".join(ack_chains) if ack_chains else "No ACK"
        all_played = bool(adam_mids and all("played" in acks.get(m, []) for m in adam_mids))

        print(f"  • Loa Pi 5 ACK: {ack_summary} ({'ALL PLAYED' if all_played else 'WAITING'})")
        print(f"  • Trạng thái đối soát logic: {'✔ MATCH PASS' if is_pass else '❌ MISMATCH'}")

        results.append({
            "turn": t_num,
            "scenario": scen,
            "question": q_text,
            "user_affect": aff,
            "expected_tones": "/".join(case["expected_tones"]),
            "adam_emotion": adam_emotion or "N/A",
            "actual_rate": adam_voice_rate or "N/A",
            "actual_pitch": adam_voice_pitch or "N/A",
            "answer_preview": (adam_answer_text[:40] + "...") if len(adam_answer_text) > 40 else adam_answer_text,
            "speaker_status": "PLAYED" if all_played else "OK",
            "verdict": "PASS" if is_pass else "FAIL"
        })
        time.sleep(1.0)

    client.loop_stop()
    client.disconnect()

    print("\n" + "=" * 95)
    print("BẢNG TỔNG HỢP KẾT QUẢ THỰC TẾ 10 LƯỢT TEST TONE GIỌNG ADAM (THEO MỨC LOGIC ĐÃ SET)")
    print("=" * 95)
    header = f"{'Lượt':<5} | {'Mức logic':<10} | {'Tone kỳ vọng':<15} | {'Adam Emotion':<13} | {'Rate':<7} | {'Pitch':<7} | {'Loa Pi 5':<9} | {'Kết quả'}"
    print(header)
    print("-" * len(header))
    for r in results:
        print(f"T{r['turn']:<4} | {r['user_affect']:<10} | {r['expected_tones']:<15} | {r['adam_emotion']:<13} | {r['actual_rate']:<7} | {r['actual_pitch']:<7} | {r['speaker_status']:<9} | {r['verdict']}")
    print("=" * 95)

    pass_count = sum(1 for r in results if r["verdict"] == "PASS")
    print(f"\nKẾT LUẬN: ĐẠT {pass_count}/{len(results)} LƯỢT PASS ({pass_count/len(results)*100:.1f}%) ĐÚNG THEO MỨC LOGIC ĐÃ THIẾT LẬP!")

if __name__ == '__main__':
    main()
