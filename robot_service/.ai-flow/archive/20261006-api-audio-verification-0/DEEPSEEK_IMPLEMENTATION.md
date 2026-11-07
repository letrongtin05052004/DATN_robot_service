# DeepSeek backend implementation

- Trạng thái: `ready_for_antigravity`
- Task: B2a4 regression. Add at most two focused tests: (1) Pi ACK playing/played toggles WS speaking and mouth, queued does not; (2) process_question when second TTS segment empty/publish fail does not emit subtitle as spoken and closes mouth while first remains valid. Existing test patterns. If code adjustment needed, only minimal within allowed robot_backend. JSON edits compact/unique.
- Vòng thực hiện: 1

## File đã thay đổi
- `AI ADAM/tests/test_audio_delivery_reliability.py`

## Tóm tắt
- Thêm 2 test hồi quy B2a4: (1) ACK playing/played điều khiển WS speaking/mouth còn queued thì không; (2) process_question khi segment TTS thứ hai rỗng/publish fail thì không đánh dấu phụ đề là đã nói, đóng miệng, segment đầu vẫn hợp lệ. Không cần sửa code robot_backend vì hành vi hiện tại đã đúng.

## Kiểm thử
- `AI ADAM> D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest tests/test_audio_delivery_reliability.py tests/test_deepseek_tts_delivery.py -q`: PASS (exit 0)
