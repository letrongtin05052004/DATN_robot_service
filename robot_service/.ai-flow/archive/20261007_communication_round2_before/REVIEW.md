CHANGES_REQUIRED

## Verdict E2E cuối 07/10/2026

- Backend sau repair: 593 passed, 2 skipped, 47 subtests; Pi mic → MQTT/STT → backend `cloud_first` → TTS/loa có chuỗi ba lượt đúng lúc 22:38–22:39, Pi ACK `played` chín segment. Provider từng lượt chưa được log. Chi tiết `docs/improve communication.md`.
- Chưa PASS ổn định: 22:36:07 STT nhận `hướng hệ thống` thay `mình muốn hướng hệ thống`, Adam đáp fallback; 22:36:24 nhận `nói vậy` thay `tại sao em nói vậy`, Adam đáp ngoài phạm vi. `log/voice_listener.log` có timestamp và transcript; Pi `journalctl -u audio-service.service` ghi publish/ACK. Một lời đáp thành công 22:39:49 kết thúc bằng dấu phẩy.
- Repair tiếp theo cần điều tra input âm học/VAD cắt đầu từ, kiểm resolver cho lựa chọn rút gọn chỉ khi có antecedent hợp lệ, và kiểm giới hạn output; không nới guard blocked/IUH. Đã đạt `max_iterations=3`, dừng hỏi người dùng. Không tự sửa STT task cũ chưa PASS.

# Verification cuối — communication 07/10/2026

## Kiểm thử E2E bổ sung 22:12–22:13

- `/set_query` ba lượt trên backend mới và broker/loa Pi thật: câu đầu 22:12:34 trả lời lúc 22:13:05. Cùng lúc `No face and no speech detected for 30.9s`, `Conversation became inactive; session memory was cleared.` tại `AI ADAM/src/voice_listener.py:163`. Lượt `mình muốn hướng hệ thống` và `tại sao em nói vậy` đều trả lời ngoài phạm vi. Pi ACK `played` cho lượt đầu; `/set_query` chưa kiểm mic/STT.
- Sửa tối thiểu: không tính thời gian backend `thinking`/`speaking` vào idle timeout, thêm regression test. Chạy lại E2E và mic riêng. Verdict PASS cũ chỉ đúng unit/API fixture, không đúng runtime E2E.

- Diff backend trong ownership: `AI ADAM/src/assistant.py`, `AI ADAM/src/conversation/session_state.py`, `AI ADAM/tests/test_communication_followup.py`; không sửa Flutter, STT, dữ liệu hoặc Pi. Giữ các thay đổi sẵn có của người dùng. `git diff --check` sạch.
- `AI ADAM> .\venv\Scripts\python.exe -m pytest tests/test_communication_followup.py tests/test_scope_routing.py tests/test_conversation_session.py -q`: 55 passed, 15 subtests passed.
- `AI ADAM> .\venv\Scripts\python.exe -m pytest tests -q`: 588 passed, 2 skipped, 47 subtests passed; hai deprecation warning từ `speech_recognition`.
- Live DeepSeek sau repair: ba lượt đúng câu hỏi log, `mình muốn hướng hệ thống`, `tại sao em nói vậy` đều provider `deepseek`, giải thích nối tiếp, không từ chối. Test negative chuyển chủ đề/blocked/injection/IUH, local fallback và reset phiên PASS. Chi tiết `docs/improve communication.md`.
- Giới hạn: SSH Pi thành công với `pi5`; `mosquitto` và audio-service active, mic đang bận. Chưa deploy/restart hoặc kiểm mic–MQTT–loa. PASS cho source/backend + API thật tại máy phát triển, không xác nhận robot Pi đã cập nhật.
