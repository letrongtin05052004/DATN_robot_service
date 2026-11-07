# DeepSeek implementation — repair nhắc 8s sau clarify trong café (14/10/2026)

Phase: implementation (repair). Owner: DeepSeek. Contract: `.ai-flow/CAFE_REMINDER_REPAIR_PLAN.md`.

## File đã đổi (2)

- `Adam_face_tablet/apptest/lib/services/robot_socket_service.dart`
- `Adam_face_tablet/apptest/test/robot_socket_audio_events_test.dart`

Không sửa backend/Vision/tooling/Flutter UI. Không build/install/restart/play audio. Không đụng dirty changes ngoài ownership.

## Thay đổi logic (tối thiểu, native)

- Thêm cờ `_inSessionReminderElapsed` (getter `isInSessionReminderElapsed`) + giữ one-shot `Timer` 8s sẵn có. Không thêm dependency/clock/DateTime.
- 8s tính từ lúc audio cuối kết thúc (`mouth active=false` khi hết segment tracking). Arm timer không còn phụ thuộc owner presence — speech kết thúc lúc absent vẫn tính đủ 8s.
- Owner absence/stranger chỉ gate hiển thị qua `_maybeShowInSessionReminder()`; không hủy và không dời deadline, không reset thời gian đã chờ. Hết deadline lúc absent: owner đã xác minh của phiên quay lại hiện pink ngay trong cùng event.
- Pink đang active vẫn giữ qua absence/stranger (không revert).
- Cancellation thật xóa cả timer lẫn cờ elapsed: subtitle/audio mới, mouth active, speaking=true, session end/rollover, idle/reset, disconnect/dispose, pause/abort/stop/interrupted/failed/error, sendWakeUp/sendStopSpeaking.
- Giữ nguyên toàn bộ guard cũ: session ID/stale gaze, owner/session checks, pending segments, ACK duplicate không tạo deadline mới, các security guard khác.
- Note cho reviewer: nhánh `_cancelInSessionReminder(revertSubtitle: true)` giờ không còn caller (trước đây chỉ gaze-absence gọi); giữ nguyên code, không refactor.

## Test

- Cmd: `C:/src/flutter/flutter/bin/flutter.bat test --no-pub test/robot_socket_audio_events_test.dart --reporter expanded`
- Kết quả: 50 PASS / 0 FAIL (`All tests passed!`), EXIT=0
- Log: `artifacts/face_session_live_20261014/deepseek-cafe-targeted.log`

Test cũ đã cập nhật (assert timer hủy khi absence -> assert gate display, deadline giữ nguyên):

- `Face absence cancels pending 8s timer...` -> `Owner absence keeps the 8s deadline gated; pink shows immediately on owner return`
- `Legit cancellation unchanged: new speech, face loss and session end...` -> face loss chỉ gate; new speech/session end vẫn cancel
- `Owner absent with raw face present blocks the pending 8s timer` -> `Audio ending while owner absent still counts 8s...`
- `Missing owner flag with matching modern ID cancels pending reminder` -> giữ deadline, gate pink, owner quay lại hiện ngay
- `Gaze from stale session_id...`: timer chạy độc lập; GIỮ assert owner=false và không pink suốt
- `First explicit session ID clears legacy owner...`: owner quay lại hiện pink ngay, không tính lại deadline

Regression mới:

- `Clarify playback events then owner jitter at t=3/t=6 keeps one deadline; pink exactly at t=8` (synthetic events, chuỗi clarify subtitle + mouth true/false, gap 100ms, pink đúng t=8 khi owner present)
- `Overdue while absent: verified owner return lights pink synchronously; stranger shapes stay gated` (malformed owner flag, stranger, stale session đều bị gate; owner verified quay lại hiện ngay cùng event)
- `Expired deadline is cleared by genuine audio, session rollover, session end and disconnect`

## Analyzer / build

- `flutter analyze --no-pub`: CHƯA chạy (parent chạy full + analyze).
- `git diff --check`, full suite, APK build 1.0.11+18: parent.

## Blocker / rủi ro

- Không có blocker code/test.
- Chưa có bằng chứng live café E2E (synthetic/replay only); live case do parent xác nhận.
