# DeepSeek backend implementation

- Trạng thái: `ready_for_antigravity`
- Task: Repair R3 source: process_question currently continues after TTS empty/timeout or publish failure, and logs 'Đã trả lời xong' even with missing segments. Track a bounded per-turn delivery_failed flag on both skip paths. At end, if true, show explicit Vietnamese subtitle that audio response is incomplete (not claimed as spoken), log partial failure, prevent social follow-up; do not claim complete success. Keep already played segments and ACK behavior. Small edits, no new dependency. Tests existing.
- Vòng thực hiện: 1

## File đã thay đổi
- `AI ADAM/robot_backend.py`

## Tóm tắt
- Thêm cờ delivery_failed theo lượt cho hai nhánh bỏ segment (TTS rỗng/timeout và publish thất bại), chặn social follow-up khi có lỗi, hiển thị phụ đề cảnh báo tiếng Việt và log partial failure thay vì tuyên bố hoàn tất.

## Kiểm thử
- `AI ADAM> D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest tests/test_audio_delivery_reliability.py tests/test_deepseek_tts_delivery.py -q`: PASS (exit 0)
