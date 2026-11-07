# DeepSeek Flutter Face E2E — implementation handoff

Phạm vi: chỉ timer idempotency cho in-session reminder 8s. Không backend/Audio_service/gain/VAD/README/refactor/dependency. Không build/install/restart/play/đổi phase; parent lo runtime.

## File đã đổi

- `Adam_face_tablet/apptest/lib/services/robot_socket_service.dart` (+2 dòng): guard ở đầu `_startInSessionReminderTimer()` trước `_cancelInSessionReminderTimer()`: `if (isInSessionReminderTimerActive) return;`. Timer đang chạy giữ nguyên deadline 8s gốc; gaze ~12Hz và ACK played lặp không reset.
- `Adam_face_tablet/apptest/test/robot_socket_audio_events_test.dart` (+3 test trong group reminder): deadline không bị reset bởi gaze liên tục sau playback; duplicate terminal mouth=false lúc quiet không reset; legit cancellation vẫn nguyên (new speech/face loss/session end).
- `.ai-flow/DEEPSEEK_FACE_FIX_IMPLEMENTATION.md` (báo cáo này).

`test/continuous_gaze_reminder_diagnostic_test.dart` không sửa: diagnostic gốc vẫn đỏ→xanh nguyên vẹn, không skip/đổi expectation.

## Bằng chứng quyết định

- `rg` trên `Adam_face_tablet/apptest`: `_startInSessionReminderTimer` chỉ 1 caller duy nhất (dòng 480 trong `_maybeStartInSessionReminder`). Guard đặt trong `_start` tương đương guard trong `_maybeStart`, và vẫn chặn được mọi caller tương lai; `_maybeStart` giữ nguyên `if (_isInSessionReminderActive) return;`.
- Mọi nhánh cancel hợp lệ vẫn gọi `_cancelInSessionReminder`/`_cancelInSessionReminderTimer` (face absence, subtitle/mouth mới, session end, disconnect, dispose, interrupt) nên không bị guard che.
- Idle cam và out-of-session giữ nguyên: guard chỉ chạy khi timer reminder đang active.

## Lệnh và kết quả

Cwd `D:/robot_service/Adam_face_tablet/apptest`

```powershell
& 'C:/src/flutter/flutter/bin/flutter.bat' test test/continuous_gaze_reminder_diagnostic_test.dart test/robot_socket_audio_events_test.dart --reporter expanded
```

- Run lần đầu fail compile: gõ nhầm `_isInSessionReminderTimer` (field thật là `_inSessionReminderTimer`). Sửa sang getter public `isInSessionReminderTimerActive`; không đổi logic.
- Run cuối: `00:00 +37: All tests passed!` exit 0 (~5s). Diagnostic in `9.04s: face=true, session=true, speaking=false, mouth=false, timer=false, reminder=true` — reminder nổ đúng 8s, không còn bị đẩy sang 9.04s.
- `git diff --stat` hai file sở hữu: service +2, test +111/-2. Chỉ cảnh báo LF/CRLF, không lỗi whitespace.

## Blocker/rủi ro

Không có blocker. Không E2E PASS tại đây: runtime chưa nạp; cần Gemini verify độc lập và parent reload/runtime sau. Không đổi phase, không tạo commit.

