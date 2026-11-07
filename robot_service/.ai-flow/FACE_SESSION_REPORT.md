# Repair phiên đúng người và reminder — 13/10/2026

Logic mục tiêu PASS; overall CHANGES_REQUIRED vì E2E người thật chưa chạy và một lỗi full Flutter lần đầu chưa xác định được nguyên nhân. Code local, chưa deploy/restart/build APK; không đổi runtime/MQTT/gain/VAD/guard.

## Đạt local

- GPT review → Claude kế hoạch → GPT Vision → Gemini backend → DeepSeek tablet; coding tuần tự, không Muse. GPT/Gemini review và kiểm logic cuối. Claude tools lỗi nên plan dựa nguồn GPT cung cấp; không giả là Claude tự đọc. DeepSeek advisory live lỗi schema, có usage/error, không dùng làm verdict.
- Timeout đo bằng monotonic từ lần đầu không thấy đúng owner, không dùng last_activity_at. Owner quay lại xóa bộ đếm; stranger/speech/busy không reset. Busy/pending query/audio chỉ hoãn đóng; ≥45s vắng và hết bận thì đóng nguyên tử. Voice listener không tự đóng từ timer riêng; audit STT xóa khi end.
- Owner bind một lần ở start khi đúng một mặt xác minh được, frame fresh. Unknown không late-bind; epoch restart không tự rebind. Missing/malformed/stale/duplicate không giữ phiên; packet cũ thời gian không retire epoch nhầm.
- SFace native OpenCV, asset hash pin theo official LFS, template RAM16/TTL60s, UUID opaque. Không publish embedding/crop, không DB danh tính. Mặt lớn nhất/track ID không thay identity.
- Pink đang hiện không revert cachedanswer khi owner absent/stranger; pending8s timer gate theo owner, idempotent. Gaze/endstate phiên cũ bỏ qua; phiên mới dọn owner/caption/reminder. Modern protocol thiếu ownerflag=false; rawface fallback chỉ legacy không sessionID.

## GPT kiểm trực tiếp bản cuối

| Track | Lệnh / kết quả |
| --- | --- |
| Backend | AI ADAM cwd: `venv/Scripts/python.exe -m pytest tests/test_owner_presence.py tests/test_conversation_session.py tests/test_voice_listener.py tests/test_task_g_gaze.py tests/test_mouth_sync_and_gesture_e2e.py tests/test_audio_delivery_reliability.py -q -rs` → 228 PASS, 2 skipped, 19 subtests PASS, 2 deprecation warnings;33.95s. |
| Vision | Repo cwd: `AI ADAM/venv/Scripts/python.exe -m unittest discover -s Computer_vision_1/tests -v` →18 PASS; gồm6 identitychecks/native model+alignCrop trên frame nhân tạo. |
| Flutter | Full suite `flutter test --no-pub --reporter json` →192 PASS/exit0 ở cả lượt tuần tự và lượt đồng thời backend. Target service47 PASS theo DeepSeek. `flutter analyze --no-pub` GPT chạy lại →No issues found. |
| Hygiene | `compileall` Vision/backend PASS; `git diff --check` toàn repo PASS, chỉ LF/CRLF warnings. |

Hai skipped cũ: `test_voice_listener.py:439` thiếu retry helper; `:875` thiếu reference WAV. Không tính skipped là PASS. Không thêm dependency hay sửa test để né hai skip.

## GHIM chưa clear / chưa làm

- Full Flutter lần đầu chạy đồng thời backend/native:191 PASS/1 FAIL. Command chỉ giữ Tail15 nên thiếu tên test/assertion; KHÔNG biết nguyên nhân, KHÔNG quy CPU hay gọi đã fix. Ba lượt kiểm lại không thấy lỗi; hai lượt JSON có192 PASS, một trong số đó đồng thời backend. Claude chốt kiểm hữu hạn/capture JSON assertion/testID, giữ incident unreproduced; không sửa ứng dụng theo phỏng đoán. Lượt lỗi cũ không có raw đầy đủ nên không thể khôi phục assertion.
- Chưa E2E mặt thật: same-person accuracy, mặt khác đứng thay, quay đi0.35s/44s/45s, lighting/pose/che mặt, FPS Pi, MQTT/WS jitter. Native smoke/mock chỉ chứng minh plumbing/logic, không nhận diện thật PASS. Ngưỡng0.363 baseline OpenCV chưa calibrate trên user.
- Nhiều mặt lúc wake chưa xác định ai nói: unknown owner, không bind nhầm. Không speaker localization/voice authentication. Đây là giới hạn, không tuyên bố nhận đúng speaker nhiều người.
- Chưa nạp model/source Vision lên Pi, chưa reload backend, chưa build/cài APK mới. Runtime hiện tại vẫn bản đã chạy trước repair này.
- **GHIM human voice** riêng để user+GPT kiểm sau; syntheticvoice+realface không thay humanvoice PASS. Không thu acoustic data mới lượt này.
- D5 chuyển sai ngành vừa khuyên và missing final-caption completed marker từ hội thoại cũ vẫn ngoài scope sửa lần này, chưa clear.

Handoff: `FACE_SESSION_PLAN.md`, `GPT_VISION_FACE_SESSION_IMPLEMENTATION.md`, `GEMINI_FACE_SESSION_IMPLEMENTATION.md`, `DEEPSEEK_FACE_SESSION_IMPLEMENTATION.md`, `GEMINI_FACE_SESSION_REVIEW.md`. Dừng chờ user lượt E2E mặt thật theo request, không tự chạy live.
