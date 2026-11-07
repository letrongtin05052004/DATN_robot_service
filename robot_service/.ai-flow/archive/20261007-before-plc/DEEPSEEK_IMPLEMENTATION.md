# DeepSeek backend implementation

- Trạng thái: `ready_for_antigravity`
- Task: Repair test-only một helper `_install_followup_publish_interrupt` trong test_social_followup_integration.py: hiện hook nhầm `self.service.ws_server.publish` (không gọi). Backend followup thật gọi `self.service.camera_server.publish_audio_to_pi(audio_bytes, message_id=f_message_id)`. Đổi helper hook camera_server.publish_audio_to_pi với signature (audio_bytes, message_id=None, **kwargs), set interrupt_state khi message_id.startswith('followup-'), _CURRENT_INTERRUPT.set(), return True. Giữ test assertion clear cùng ID, no policy record. Đừng gọi lại MagicMock đã set side_effect gây recursion. JSON replace nhỏ chỉ helper. Test social + audio.
- Vòng thực hiện: 1

## File đã thay đổi
- `AI ADAM/tests/test_social_followup_integration.py`

## Tóm tắt
- Repair test-only helper _install_followup_publish_interrupt to hook camera_server.publish_audio_to_pi with correct signature and set interrupt state on followup- message_id.

## Kiểm thử
- `AI ADAM> D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest tests/test_social_followup_integration.py tests/test_audio_delivery_reliability.py tests/test_mouth_sync_and_gesture_e2e.py -q`: PASS (exit 0)
