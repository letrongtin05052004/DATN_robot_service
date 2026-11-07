# DeepSeek backend implementation

- Trạng thái: `ready_for_antigravity`
- Task: B2a3 chỉ sửa speak_text và social follow-up trong robot_backend.py: không gửi WS speaking=True trước Pi ACK playing; dùng callback _on_audio_ack đã sửa. Không hiển thị phụ đề như đã nói nếu TTS rỗng hoặc publish thất bại. Giữ camera status an toàn. Tối đa 3 edits nhỏ, JSON ngắn, old_text duy nhất.
- Vòng thực hiện: 1

## File đã thay đổi
- `AI ADAM/robot_backend.py`

## Tóm tắt
- Sửa speak_text và social follow-up: không bật speaking trước ACK playing, dùng _on_audio_ack, không hiển thị phụ đề khi TTS rỗng/publish thất bại, giữ camera status an toàn.

## Kiểm thử
- `AI ADAM> D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest tests/test_audio_delivery_reliability.py tests/test_deepseek_tts_delivery.py -q`: PASS (exit 0)
