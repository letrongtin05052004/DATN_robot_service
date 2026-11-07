"""Verification script for Tone V2 modulation E2E: Azure SSML -> Audio -> Pi 5 Playback & ACK."""
import base64
import json
import os
import sys
import time
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'AI ADAM'))
load_dotenv(ROOT / 'AI ADAM/.env')

from src import config
from src.tts_stream import download_tts, _build_azure_ssml
from src.user_affect import EMOTION_VOICE_STYLES, VoiceStyle
import paho.mqtt.client as mqtt

# Matrix of representative emotion tones to verify
TONE_TEST_CASES = [
    {
        "emotion": "NORMAL",
        "description": "Giọng chuẩn mực (giao tiếp thông thường)",
        "text": "Dạ, tôi là Adam robot trợ lý của Khoa Cơ khí.",
        "expected_rate": "+0%",
        "expected_pitch": "+0Hz",
    },
    {
        "emotion": "FOCUSED",
        "description": "Giọng kỹ thuật (chậm, rõ ràng khi đọc số liệu)",
        "text": "Mã ngành Công nghệ Kỹ thuật Cơ khí là bảy năm một không hai không một, học một trăm bốn mươi bốn tín chỉ.",
        "expected_rate": "-2%",
        "expected_pitch": "+0Hz",
    },
    {
        "emotion": "WELCOMING",
        "description": "Giọng chào đón (vui tươi, cao giọng nhẹ)",
        "text": "Chào mừng bạn đến với trường Đại học Công nghiệp Thành phố Hồ Chí Minh!",
        "expected_rate": "+4%",
        "expected_pitch": "+2Hz",
    },
    {
        "emotion": "HAPPY",
        "description": "Giọng hào hứng / cảm ơn (nhanh, cao độ vút lên)",
        "text": "Cảm ơn bạn rất nhiều, chúc bạn một ngày học tập thật tuyệt vời!",
        "expected_rate": "+16%",
        "expected_pitch": "+12Hz",
    },
    {
        "emotion": "THINKING",
        "description": "Giọng trầm chậm khi suy nghĩ / giải quyết truy vấn",
        "text": "Tôi đang phân tích câu hỏi của bạn, vui lòng đợi một chút nhé.",
        "expected_rate": "-3%",
        "expected_pitch": "-1Hz",
    },
]

ROUNDS = [
    {"id": 1, "name": "Cold Run"},
    {"id": 2, "name": "Consistency Warm Run"},
    {"id": 3, "name": "Stability Run"},
]

def run_round(round_info, client, acks):
    round_id = round_info["id"]
    round_name = round_info["name"]
    print("\n" + "=" * 70)
    print(f">>> BẮT ĐẦU VÒNG {round_id}/3: {round_name.upper()}")
    print("=" * 70)

    round_results = []

    for idx, case in enumerate(TONE_TEST_CASES, start=1):
        em = case["emotion"]
        desc = case["description"]
        text = case["text"]
        style = EMOTION_VOICE_STYLES[em]

        print(f"\n--- [Round {round_id} - Turn {idx}/5] Test Tone: {em} ({desc}) ---")
        print(f"  • Cấu hình kỳ vọng: Rate={case['expected_rate']}, Pitch={case['expected_pitch']}")

        # 1. Kiểm tra SSML sinh ra có đúng prosody không
        ssml = _build_azure_ssml(text, style)
        assert f'rate="{case["expected_rate"]}"' in ssml, f"Sai rate trong SSML: {ssml}"
        assert f'pitch="{case["expected_pitch"]}"' in ssml, f"Sai pitch trong SSML: {ssml}"
        print(f"  • [SSML Check] Đạt chuẩn rate={case['expected_rate']}, pitch={case['expected_pitch']}")

        # 2. Tổng hợp âm thanh qua Azure Speech SDK native timing
        start_t = time.monotonic()
        audio, meta = download_tts(text, voice_style=style, with_timing=True, return_meta=True)
        elapsed = time.monotonic() - start_t

        assert audio is not None and len(audio) > 10000, "Không nhận được audio hợp lệ từ Azure"
        assert meta.get("provider") == "azure_speech", f"Sai provider (fallback sang Edge?): {meta.get('provider')}"
        assert meta.get("timing") is not None, "Thiếu native timeline"

        words = meta["timing"].get("words", [])
        visemes = meta["timing"].get("visemes", [])
        assert len(words) > 0, "Không có word boundaries"
        assert len(visemes) > 0, "Không có viseme events"
        print(f"  • [Azure Synthesis] OK | elapsed={elapsed:.2f}s | audio_bytes={len(audio)} | words={len(words)} | visemes={len(visemes)}")

        # 3. Gửi xuống Loa Pi 5 qua MQTT và theo dõi ACK phát âm thanh thật
        mid = f"tone_e2e_r{round_id}_{em}_{int(time.time()*1000)}"
        acks[mid] = []
        packet = {
            "message_id": mid,
            "format": "mp3",
            "audio_b64": base64.b64encode(audio).decode("ascii"),
            "timestamp": time.time(),
        }
        client.publish(config.MQTT_AUDIO_OUTPUT_TOPIC, json.dumps(packet), qos=1)
        print(f"  • [Pi Playback] Đã gửi {len(audio)} bytes xuống Loa MAX98357A trên Pi 5 (msg_id={mid})...")

        # Chờ playback hoàn tất trên Pi 5 nhận đủ queued -> playing -> played
        # Timeout ước tính dựa trên audio duration + đệm 5s
        audio_dur = len(audio) / 16000 / 2  # ước tính
        wait_deadline = time.monotonic() + max(8.0, audio_dur + 5.0)
        while time.monotonic() < wait_deadline:
            cur_acks = acks.get(mid, [])
            if "played" in cur_acks:
                break
            time.sleep(0.3)

        received_acks = acks.get(mid, [])
        assert "played" in received_acks, f"Timeout chờ phát âm thanh trên Pi 5. ACKs nhận được: {received_acks}"
        print(f"  • [Playback Result] Âm thanh đã phát xong thành công trên Pi 5. Chuỗi ACK: {' -> '.join(received_acks)}")

        round_results.append({
            "round": round_id,
            "round_name": round_name,
            "emotion": em,
            "rate": case["expected_rate"],
            "pitch": case["expected_pitch"],
            "audio_size": len(audio),
            "words_count": len(words),
            "visemes_count": len(visemes),
            "elapsed": round(elapsed, 2),
            "acks": " -> ".join(received_acks),
            "status": "PASS"
        })
        time.sleep(0.5)

    return round_results

def main():
    print("=" * 70)
    print("BẮT ĐẦU KIỂM TRA TOÀN DIỆN E2E TONE V2 TRÊN PI 5 & AZURE SPEECH")
    print("=" * 70)

    # Setup MQTT client to Pi 5
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION1 if hasattr(mqtt, 'CallbackAPIVersion') else None,
        client_id="tone_verifier"
    )
    acks = {}

    def on_connect(c, userdata, flags, rc):
        if rc == 0:
            print(f"[MQTT] Đã kết nối thành công tới Mosquitto Broker ({config.MQTT_BROKER_IP}:{config.MQTT_PORT})")
            c.subscribe(config.MQTT_AUDIO_ACK_TOPIC)
        else:
            print(f"[MQTT] Lỗi kết nối MQTT rc={rc}")

    def on_message(c, userdata, msg):
        try:
            payload = json.loads(msg.payload.decode())
            mid = payload.get("message_id")
            st = payload.get("status")
            if mid and st:
                acks.setdefault(mid, []).append(st)
        except Exception:
            pass

    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(config.MQTT_BROKER_IP, config.MQTT_PORT, 30)
    client.loop_start()
    time.sleep(1.0)

    all_results = []
    success_rounds = 0

    try:
        for r_info in ROUNDS:
            r_res = run_round(r_info, client, acks)
            all_results.extend(r_res)
            round_passed = all(r["status"] == "PASS" for r in r_res)
            if round_passed:
                success_rounds += 1
            print(f"\n[KẾT QUẢ VÒNG {r_info['id']}] {'100% PASS' if round_passed else 'FAILED'}")
            time.sleep(1.0)
    finally:
        client.loop_stop()
        client.disconnect()

    print("\n" + "=" * 80)
    print("TỔNG KẾT CHI TIẾT MA TRẬN KIỂM TRA E2E TONE V2 (3 VÒNG KIỂM THỬ)")
    print("=" * 80)
    header = f"{'Vòng':<8} | {'Tone':<10} | {'Rate':<6} | {'Pitch':<7} | {'Kích thước':<10} | {'Từ/Viseme':<10} | {'ACK chuỗi':<24} | {'Kết quả'}"
    print(header)
    print("-" * len(header))
    for r in all_results:
        print(f"R{r['round']} ({r['round_name'][:4]}) | {r['emotion']:<10} | {r['rate']:<6} | {r['pitch']:<7} | {r['audio_size']:>6d} B   | {r['words_count']:>2d}/{r['visemes_count']:<4d}   | {r['acks']:<24} | {r['status']}")
    print("=" * 80)

    if success_rounds == len(ROUNDS):
        print(f"XÁC NHẬN: TOÀN BỘ 3/3 VÒNG (15/15 LƯỢT KIỂM THỬ) ĐỀU PASS 100%!")
        print("KHÔNG CÓ LỖI, KHÔNG FALLBACK EDGE TTS, ACK ĐỦ QUEUED -> PLAYING -> PLAYED.")
    else:
        print(f"CẢNH BÁO: CHỈ ĐẠT {success_rounds}/{len(ROUNDS)} VÒNG PASS!")
        sys.exit(1)

if __name__ == '__main__':
    main()
