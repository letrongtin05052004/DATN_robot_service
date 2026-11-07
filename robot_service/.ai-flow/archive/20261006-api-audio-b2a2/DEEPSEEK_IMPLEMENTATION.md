# DeepSeek backend implementation

- Trạng thái: `ready_for_antigravity`
- Task: B2a2 chỉ sửa segment subtitle trong robot_backend.process_question: nếu TTS status empty/error/timeout hoặc publish_audio_to_pi trả False, không chạy vòng phụ đề từng từ, không ghi đoạn đó vào full_response như đã phát. Ghi lỗi có segment_index, dừng/cleanup hợp lý. Chỉ khi published True mới hiển thị phụ đề và đúng đoạn. Không thay callback ACK hay follow-up. Tối đa 2 edits ngắn; old_text unique.
- Vòng thực hiện: 1

## File đã thay đổi
- `AI ADAM/robot_backend.py`

## Tóm tắt
- Chặn phụ đề từng từ khi TTS empty/error/timeout hoặc publish thất bại; chỉ hiển thị phụ đề và ghi full_response khi published True, ghi log kèm segment_index và cleanup.

## Kiểm thử
- `AI ADAM> D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest tests/test_audio_delivery_reliability.py tests/test_deepseek_tts_delivery.py -q`: PASS (exit 0)
