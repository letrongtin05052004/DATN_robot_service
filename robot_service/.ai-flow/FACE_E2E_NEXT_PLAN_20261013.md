# planning — Face E2E LA1

Claude `ag/claude-opus-5-5-high` đã trả phương án; tool abort 3 lần, 0 direct reads. GPT đối chiếu source/log; Gemini tái hiện timer. Kế hoạch dưới đây chuẩn hóa advisory, không coi Claude đã kiểm source.

## Context và lỗi

- Repair26 đã clear S1 resolver/correction và S2 institutional correction; runtime acoustic13:01 trả đúng nội dung. S2 cap30s giữ full tail, S3 SQLite đúng X03.01A/NhàX/Lầu3.
- Late ACK confirmed: `seg_turn_1791872038424_6_1791872056185`, publish timeout làm clear caption dù Pi played. `AI ADAM/src/camera_server.py` publish383–535/ACK699–745; `AI ADAM/robot_backend.py`1648–1731. Không phải mất audio hoặc DeepSeek không trả lời.
- Timer confirmed unit-level: `Adam_face_tablet/apptest/lib/services/robot_socket_service.dart`433–478, gaze918+. Gaze80ms reset8s;9.04s chưa reminder. GPT chạy diagnostic exit1 ngày13/10. Baseline/cancellation Gemini PASS.
- Vision PiPID1837, headless, `.venv/bin/python3`, camera/MQTT hoạt động; sourceSHA25662cd8a0ca47d25151f14240807f40043d7adace4043a46a63964a8afd278b184. LocalSHA256d061cdc3825fc803b72eec815243b94f4fadddd1dc93bd4d3e5e490995764d1f. Hash khác không vô hiệu diagnostic; chưa deploy overwrite.
- Face run16:24 S1 tự thêm followup suy đoán tâm trạng từ camera. Không dùng nhãn camera làm sự thật về người; cần triage code trước quyết định fix.

## Implementation kế tiếp — chưa thực hiện

1. Gemini sở hữu Flutter/backend, sửa tuần tự. Timer start idempotent khi timer đang active; giữ mọi nhánh cancel hợp lệ,8s và session guards. Không thêm session abstraction nếu state hiện có đủ.
2. Gemini sửa delivery registry/reconciliation theo exact message ID. Đọc ACK đã nhận trước khi retry/chốt failed; xử lý terminal ACK trễ mà không clear vĩnh viễn caption của audio đã phát. Không báo success nếu chỉ PUBACK mà không PiACK. Không coi ACK ID khác là evidence. Test PUBACK timeout+PiACK, final-attempt race, genuine noACK, staleID và caption exact-once.
3. Gemini triage followup suy đoán tâm trạng; đề xuất tối thiểu dùng lời người tự nói hoặc không thêm lời đoán vào câu hỏi kỹ thuật. Chưa đổi choreography/guard chỉ từ nhãn camera.
4. GPT+Gemini verification sau bàn giao: regression, build/install đúng hash, E2E acoustic+face≥12s sau played cuối, exact-ID ACK/subtitle/timer. Không gọi human speech PASS với SYNTHETIC.

## Lệnh và gates

- Cwd `D:/robot_service/Adam_face_tablet/apptest`: `C:/src/flutter/flutter/bin/flutter.bat test test/continuous_gaze_reminder_diagnostic_test.dart --reporter expanded`; cùng Flutter chạy `test test/robot_socket_audio_events_test.dart --reporter expanded`.
- Cwd `D:/robot_service`: `"AI ADAM/venv/Scripts/python.exe" -m pytest "AI ADAM/tests"`; backend/runtime validation sau sửa phải thực chạy, không tái dùng1336PASS cũ.
- Capture `tools/e2e_la1_live_capture.py`; face metadata `tools/e2e_face_presence_capture.py`; acoustic `tools/e2e_la1_acoustic_run.py` S1/S2/S3. Chỉ metadata face, không raw ảnh/identity.
- Giữ MQTT, gain mic/VAD/silence/ALSA/guard/pending sources. Clipping nguồn1.5 cần A/B riêng nguồn demo; không tự chỉnh mic. Người thật/multiple-speaker vẫn gate riêng chưa đạt.
- Hiện `CHANGES_REQUIRED`; không application edits trong lượt planning/diagnostic này. Giữ dirty workspace; không đổi verdict cũ thành PASS.
