# DeepSeek backend implementation

- Trạng thái: `ready_for_antigravity`
- Task: Fix proven startup transient on resumed microphone capture only. reset_capture_buffer stop/start currently drains only immediately available frames and does not flush 0.1s I2S startup pop measured on Pi. Reuse existing bounded _flush_pop_noise after start and reset VAD debounce; avoid unrelated VAD threshold or playback changes. Add deterministic unit test with fake stream verifying contaminated first frames are discarded, later speech remains, and failure leaves capture safe. Existing dirty code must be preserved. No arbitrary delays or new deps.
- Vòng thực hiện: 1

## File đã thay đổi
- `Audio_service/audio_hardware.py`
- `Audio_service/tests/test_adaptive_vad.py`

## Tóm tắt
- reset_capture_buffer reuse _flush_pop_noise sau start_stream + reset VAD debounce; test fake stream xác nhận xung đầu bị bỏ, speech sau warmup giữ, lỗi restart chỉ log không nuốt speech.

## Kiểm thử
- `.> D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest Audio_service/tests/test_adaptive_vad.py Audio_service/tests/test_audio_ack_protocol.py -q`: PASS (exit 0)
