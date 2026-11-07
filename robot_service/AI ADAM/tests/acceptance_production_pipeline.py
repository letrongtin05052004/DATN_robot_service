import os
import sys
import time
import json
import uuid

# Cấu hình môi trường
os.environ["PYTHONUTF8"] = "1"
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from src import config
from src.tts_stream import download_tts, is_valid_mp3
from src import camera_server
import paho.mqtt.client as mqtt


def test_edge_tts_live_with_hard_timeout():
    print("\n" + "=" * 60)
    print("1. ACCEPTANCE: EDGE TTS LIVE TEST (SHORT & MULTI-PART)")
    print("=" * 60)

    # 1a. Short text
    short_text = "Xin chào bạn, tôi là trợ lý ảo Adam."
    print(f"[TTS LIVE] Đang tổng hợp câu ngắn: '{short_text}'...")
    t0 = time.monotonic()
    short_audio, short_meta = download_tts(short_text, return_meta=True)
    dur_short = time.monotonic() - t0
    print(f"[TTS LIVE] Kết quả câu ngắn: duration={dur_short:.2f}s, size={len(short_audio) if short_audio else 0}b, meta={short_meta}")
    assert short_audio is not None and len(short_audio) > 500, "TTS câu ngắn phải trả về audio hợp lệ"
    assert is_valid_mp3(short_audio), "Dữ liệu âm thanh phải là MP3 hợp lệ"
    assert short_meta.get("voice") == "vi-VN-NamMinhNeural", "Giọng đọc bắt buộc phải là vi-VN-NamMinhNeural"
    assert dur_short < 15.0, "Hard timeout bảo đảm câu ngắn hoàn thành < 15s"

    # 1b. Multi-part DeepSeek-style text
    multipart_text = (
        "Khoa Cơ khí đào tạo các chuyên ngành Chế tạo máy và Cơ điện tử. "
        "Sinh viên được học tập và nghiên cứu trong các xưởng thực hành hiện đại."
    )
    print(f"\n[TTS LIVE] Đang tổng hợp đoạn multi-part: '{multipart_text}'...")
    t1 = time.monotonic()
    from src.tts_stream import split_text_for_tts
    segments = split_text_for_tts(multipart_text, max_chars=120)
    print(f"[TTS LIVE] Phân đoạn: {len(segments)} segments -> {segments}")
    assert len(segments) >= 2, "Văn bản multi-part phải được chia thành ít nhất 2 segments"

    for idx, seg in enumerate(segments):
        t_seg = time.monotonic()
        seg_audio, seg_meta = download_tts(seg, return_meta=True)
        seg_dur = time.monotonic() - t_seg
        print(f"  [Segment {idx+1}/{len(segments)}] dur={seg_dur:.2f}s, size={len(seg_audio) if seg_audio else 0}b, meta={seg_meta}")
        assert seg_audio is not None and len(seg_audio) > 500, f"Segment {idx+1} phải trả về audio hợp lệ"
        assert is_valid_mp3(seg_audio), f"Segment {idx+1} phải là MP3 hợp lệ"
        assert seg_meta.get("voice") == "vi-VN-NamMinhNeural", "Chỉ được dùng giọng vi-VN-NamMinhNeural"
        assert seg_dur < 15.0, f"Segment {idx+1} phải hoàn tất trong giới hạn hard timeout 15s"

    dur_total = time.monotonic() - t1
    print(f"[TTS LIVE] Hoàn thành multi-part: total_time={dur_total:.2f}s")
    print("-> EDGE TTS LIVE TEST (SHORT & MULTI-PART): PASS\n")
    return short_audio


def test_pi_protocol_10_consecutive_packets(sample_mp3: bytes):
    print("=" * 60)
    print("2. ACCEPTANCE: GỬI 10 PACKET LIÊN TIẾP QUA PROTOCOL TỚI PI")
    print("=" * 60)

    # Khởi động camera_server MQTT client
    camera_server.start(port=8009)
    time.sleep(2.0)

    # Đăng ký lắng nghe ACK độc lập từ broker để đối chiếu
    acks_received = []
    def on_ack_msg(client, userdata, msg):
        try:
            data = json.loads(msg.payload.decode("utf-8"))
            acks_received.append(data)
        except Exception:
            pass

    try:
        from paho.mqtt.enums import CallbackAPIVersion
        monitor_client = mqtt.Client(callback_api_version=CallbackAPIVersion.VERSION2)
    except Exception:
        monitor_client = mqtt.Client()
    monitor_client.on_message = on_ack_msg
    monitor_client.connect(config.MQTT_BROKER_IP, config.MQTT_PORT, 60)
    monitor_client.subscribe(config.MQTT_AUDIO_ACK_TOPIC, qos=1)
    monitor_client.loop_start()

    num_packets = 10
    sent_ids = []
    print(f"[PI PROTOCOL] Bắt đầu gửi {num_packets} packets qua MQTT tới Pi ({config.MQTT_BROKER_IP})...")

    # Dùng frame MP3 thực tế ngắn để loa Pi phát nhanh
    # Slice 800 bytes từ sample_mp3 để tạo dummy packet hợp lệ
    test_chunk = sample_mp3[:800] if len(sample_mp3) >= 800 else sample_mp3

    for i in range(num_packets):
        msg_id = f"acceptance_seq_{i+1:02d}_{uuid.uuid4().hex[:6]}"
        sent_ids.append(msg_id)
        ok = camera_server.publish_audio_to_pi(test_chunk, message_id=msg_id, timeout=4.0)
        print(f"  [Packet {i+1:02d}/{num_packets}] msg_id={msg_id} -> publish result: {ok}")
        assert ok, f"Packet {i+1} phải nhận được PUBACK và ACK queued từ Pi"

    print(f"\n[PI PROTOCOL] Đã gửi đủ {num_packets} packets. Chờ Pi hoàn tất phát packet cuối cùng...")
    last_msg_id = sent_ids[-1]
    played_ok = camera_server.wait_for_audio_playback(last_msg_id, timeout=25.0)
    print(f"[PI PROTOCOL] wait_for_audio_playback cho packet cuối ({last_msg_id}): {played_ok}")

    time.sleep(2.0)
    monitor_client.loop_stop()
    monitor_client.disconnect()

    with camera_server._ACK_LOCK:
        ack_res_copy = dict(camera_server._ACK_RESULTS)
    camera_server.stop()

    print(f"[PI PROTOCOL] Kết quả ACK ghi nhận trên camera_server:")
    for sid in sent_ids:
        st = ack_res_copy.get(sid, {}).get("status")
        print(f"  Packet {sid} -> status={st}")
        assert st in {"queued", "played"}, f"Packet {sid} phải có trạng thái queued hoặc played"

    assert played_ok, f"Packet cuối {last_msg_id} phải được Pi phát thành công"
    assert ack_res_copy.get(last_msg_id, {}).get("status") == "played", f"Packet cuối {last_msg_id} phải có trạng thái played"
    print("-> 10 CONSECUTIVE PACKETS ACCEPTANCE: PASS\n")


if __name__ == "__main__":
    sample_audio = test_edge_tts_live_with_hard_timeout()
    test_pi_protocol_10_consecutive_packets(sample_audio)
    print("TẤT CẢ ACCEPTANCE TESTS 1 VÀ 2 ĐỀU ĐẠT CHUẨN!")
