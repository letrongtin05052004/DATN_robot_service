# DeepSeek backend implementation

- Trạng thái: `ready_for_antigravity`
- Task: B2a1 chỉ sửa WS speaking: đang bật trước publish ở segment. Chỉ Pi ACK playing mới gửi speaking=True, ACK played/failed mới False; mouth_active callback sẵn có. Không đổi Pi camera status/logic khác. Một edit tối đa 1500 ký tự, JSON ngắn. Test hiện có.
- Vòng thực hiện: 1

## File đã thay đổi
- `AI ADAM/robot_backend.py`

## Tóm tắt
- Chỉ sửa WS speaking trong robot_backend.py: bỏ send_speaking(True) trước publish; chỉ Pi ACK playing mới bật speaking, ACK played/failed mới tắt; giữ nguyên mouth_active và logic khác.

## Kiểm thử
- `AI ADAM> D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest tests/test_audio_delivery_reliability.py tests/test_deepseek_tts_delivery.py -q`: PASS (exit 0)
