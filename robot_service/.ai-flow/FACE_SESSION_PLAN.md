# Claude/GPT repair contract — 2026-10-13

Latest useramendment14/10: `.ai-flow/REMINDER_5S_PLAN.md` thay cả8s vàowner-display-gate bằng5s tựpink dù không có mặt, trong phiên cònactive. Backend45s vàidentityguards không đổi. Amendment8s bên dưới là lịch sử.

Amendment 14/10/2026 ưu tiên: `.ai-flow/CAFE_REMINDER_REPAIR_PLAN.md` thay riêng pending8s cancellation khi owner absent. Absence chỉ gate hiển thị mới, không reset thời gian từ audio end; đúng owner trở lại sau8s hiện ngay. Backend45s và mọi identity/session guard giữ nguyên. Đoạn cancellation phía dưới là contract lịch sử, không còn áp dụng cho absence.

Claude phương án trên trích đoạn GPT cung cấp (shell Claude aborted), GPT đối chiếu source và chốt contract này. Ưu tiên PLAN lịch sử; user roles override skill defaults. DeepSeek advisory live schema error có usage, không verdict.

Thứ tự coding: GPT Vision → Gemini backend → DeepSeek tablet, không đồng thời. GPT không sửa backend/Flutter. Giữ worktree bẩn, runtime/MQTT, không deploy/restart/acoustic/E2E. Chỉ timeout/owner và reminder; D5 context drift/completed marker ngoài scope, vẫn ghi tồn đọng.

## Protocol

MQTT giữ raw `face_detected`, thêm `vision_epoch` uuid per process, `identity_status` = ok/ambiguous/unavailable, `face_count` số mặt raw, `face_ids` các opaque IDs xác minh được, `captured_at_ms`. Không crop/template/embedding trên MQTT hoặc disk. Khi chất lượng/identity không chắc, không phát ID. Cache template RAM hữu hạn 60s kể từ lần thấy cuối; giới hạn số template, không tự refresh template bằng người ambiguous.

Vision dùng native OpenCV SFace (đã cài OpenCV4.11), ONNX chính thức opencv_zoo, SHA256 pin; không dùng track/geometry/name Khách làm danh tính. Match từng candidate rồi chọn gaze bằng logic cũ; IDs gồm mọi mặt verified, multi-face không bind speaker. Default cosine0.363 chuẩn sample chỉ baseline, accuracy/pose/light/multi-person chờ live. Fail closed khi model thiếu/hỏng.

Session bind chỉ ở start với snapshot fresh, rawface_count==1, statusok, đúng1ID; owner=(epoch,ID) bất biến trong phiên. Unknown không latebind; epoch đổi không rebind. Freshness2s và reject malformed/stale/future/out-of-order timestamps; không fallback raw face để giữ phiên. Owner template/lock clear khi end/new session. Không speaker localization, không khẳng định biết ai nói khi nhiều mặt wake.

Một authority SessionManager giữ `owner_missing_since_mono`: bắt đầu ngay lần observed owner absent đầu tiên; owner trở lại xóa; unknown bắt đầu từ start. Không đếm last_activity_at, không reset từ speech/busy/stranger. Callback packet cập nhật presence để không mất brief missing/return trong lúc runloop đang bận; snapshot/cache xử lý freshness mà không biến repeated sameframe thành presence mới. ≥45s absent đóng ở backend runloop khi không busy/không pending query/audio; busy chỉ hoãn, không reset timer. Lời tạm biệt vẫn kết thúc explicit. Voice listener bỏ independent idle close, không đóng phiên từ bộ đếm speech. Stale/restart không giữ phiên.

WebSocket gaze giữ rawface_detected cho chuyển động; thêm `session_face_present` bool, `session_id` nullable. Backend derive ownerpresence trước GazeBridge, gate semantic gestures trong phiên theo owner. ID không cần gửi tablet. Tablet dùng owner flag nếu có, legacy fallback raw chỉ tương thích payload cũ; trong protocolmới unknown=false. Event khác session bỏ qua khi session IDs có. Pink đang hiện không revert khi owner absent; pending8s timer hủy khi owner absent; return không tái khởi timer nếu pink active; new subtitle/speech/sessionend/disconnect vẫn cancel như cũ.

## Owners / validation

- GPT: `Computer_vision_1/emotion_detection.py`, mới `face_identity.py`, `tests/test_face_identity.py`, model asset + checksum metadata nếu tải được. Không sửa FER/gain/VAD. Test native model loading/smoke offline và mockdescriptor same/different/ambiguous/cacheTTL/lowquality. Không gọi mockidentity là real E2E.
- Gemini: `AI ADAM/src/conversation/session_manager.py`, `session_state.py`, `src/camera_server.py`, `src/voice_listener.py`, `src/gaze_bridge.py`, `src/ws_server.py`, `robot_backend.py`, liên quan tests và `.ai-flow/GEMINI_FACE_SESSION_IMPLEMENTATION.md`. Configtimeout45 giữ nguyên. Không assistant/Audio_service edits. Chỉ cần sửa file có tác động thực; preservetest existing, update old timeout/reminder semantics có lý do.
- DeepSeek: `Adam_face_tablet/apptest/lib/services/robot_socket_service.dart`, `test/robot_socket_audio_events_test.dart`, `.ai-flow/DEEPSEEK_FACE_SESSION_IMPLEMENTATION.md`. Không backend/Vision.
- GPT docs/review/state; Gemini review read-only cuối.

Acceptance:0.35s/44.999s absence alive;45.000 closes; ownerreturn resets; stranger/multiple/restart/invalid/stale không reset/rebind; busy/speech không reset; busy/pending defers close; monotonicclock không ảnh hưởng wallclockjump; new session clears. Reminder text+pink unchanged xuyên false/stranger/repeated terminalACK/state, pending8s gatedowner và idempotent, genuine newspeech/end/disconnect cancel. Không làm yếu ID/caption/protocolguards.

Commands:
- Repo: `AI ADAM/venv/Scripts/python.exe -m unittest discover -s Computer_vision_1/tests -p test_face_identity.py -v`; `AI ADAM/venv/Scripts/python.exe -m compileall -q Computer_vision_1`.
- AI ADAM cwd: `venv/Scripts/python.exe -m pytest tests/test_owner_presence.py tests/test_conversation_session.py tests/test_voice_listener.py tests/test_task_g_gaze.py tests/test_mouth_sync_and_gesture_e2e.py tests/test_audio_delivery_reliability.py -q` (test_owner_presence mới Gemini).
- Fluttercwd: `C:/src/flutter/flutter/bin/flutter.bat test --no-pub test/robot_socket_audio_events_test.dart --reporter expanded`; `C:/src/flutter/flutter/bin/flutter.bat analyze --no-pub`.
- Repo: `git diff --check`.

Baseline GPT: backend80tests+12subtests PASS; Flutter37 PASS (test cũ cố tình expects revertpink, cần đổi theo request). Lệnh backend từ reporoot ban đầu import src lỗi, chạy đúng cwd mới PASS.
Kết luận logic và live phải tách riêng; overallCHANGES_REQUIRED khi live người thật chưa kiểm. Ghim humanvoice; lần tới user cấp mặt để E2E syntheticvoice+realface, không thay humanvoicegate.
