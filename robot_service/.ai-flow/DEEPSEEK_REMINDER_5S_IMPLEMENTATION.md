# DeepSeek implementation — reminder 5s không gate owner (14/10/2026)

Phase: implementation. Owner: DeepSeek. Contract: `.ai-flow/REMINDER_5S_PLAN.md` (ưu tiên hơn 8s/owner-display-gate cũ).

## File đã đổi (3)

- `Adam_face_tablet/apptest/lib/services/robot_socket_service.dart`
- `Adam_face_tablet/apptest/test/robot_socket_audio_events_test.dart`
- `Adam_face_tablet/apptest/test/continuous_gaze_reminder_diagnostic_test.dart`

Không sửa backend/Vision/MQTT/UI widget; không refactor; không thêm dependency/clock; không build/install/rollout.

## Thay đổi source (tối thiểu)

- `inSessionReminderDuration`: 8s -> 5s.
- `_maybeShowInSessionReminder()`: bỏ `!_isOwnerFacePresent` khỏi guard, chỉ còn `if (!_isConversationActive) return;` cùng các guard quiet/speaking/tracking cũ. Pink hiện tại 5.000s dù owner absent, raw face false, chưa từng có gaze hay stranger.
- Giữ nguyên one-shot `Timer` + cờ `_inSessionReminderElapsed` (chặn hiện sớm và chặn re-arm/deadline mới); cancellation thật (subtitle/audio mới, mouth active, speaking=true, session end/rollover, idle/reset, disconnect/dispose, pause/abort/stop/interrupted/failed/error, sendWakeUp/sendStopSpeaking) vẫn xóa timer + elapsed.
- Giữ nguyên identity/session/gaze/gesture/backend: không đổi owner verification, stale-session drop, gaze, gesture, timeout 45s, gain/VAD.
- Comment trong source đã cập nhật 8s -> 5s và bỏ mô tả gate theo owner.

## Test đã cập nhật (contract mới)

- Group `In-Session Listening Reminder (5s) Tests`; các test tên 8s đổi sang 5s; các mốc elapse 8s -> 5s (inverted ACK, session end, new mouth/speaking, stale terminal state, session rollover, duplicate ACK: t=3s duplicate -> 4.5s chưa nổ -> 5.0s nổ).
- `Owner absence does not delay the 5s reminder; pink appears at 5s and persists`: owner absent từ t=2s, pink vẫn nổ tại 5s, không gate, không restart khi owner quay lại.
- `Audio ending while owner absent fires pink at 5s without owner verification`: giữ assert `isSessionFacePresent == false`, nhưng pink nổ tại 5s.
- `Stale gaze does not flip owner state and no longer blocks the 5s pink`: giữ assert stale gaze không đổi owner; bỏ assert "no pink past deadline" cũ; pink nổ 5s và giữ tiếp sau 10s.
- `Missing owner flag with matching modern ID keeps the 5s deadline and still shows pink`.
- `First explicit session ID clears legacy owner but preserves valid caption`: pink nổ 5s dù legacy owner đã clear; identity vẫn false.
- `Legit cancellation unchanged...`: face loss không cancel/không gate; new speech + session end vẫn cancel.
- `Clarify playback events then owner jitter at t=2/t=4 keeps one deadline; pink exactly at t=5` (chuỗi clarify subtitle + mouth true/false, jitter 100ms, 4.9s chưa nổ / 5.0s nổ).
- `Boundary while absent: no pink at 4.999s, pink at 5.000s despite stranger/malformed/stale gaze`: 4.999s chưa nổ; malformed owner flag/stranger/stale session giữ identity false nhưng không chặn pink; 5.000s pink.
- `Boundary with no gaze ever: no pink at 4.999s, pink at 5.000s while session active`: chưa từng nhận gaze, owner false, vẫn nổ đúng 5.000s.
- `Pending segment before the 5s deadline cancels the reminder (no pink)`: mouth ACK trước subtitle -> pending, timer cancel, không pink sau 10s.
- `Expired deadline is cleared by genuine audio, session rollover, session end and disconnect`: helper `answerThenExpireWhileAbsent` nay kỳ vọng elapsed=true + pink ngay tại 5s; 4 case cancellation giữ nguyên.
- `continuous_gaze_reminder_diagnostic_test.dart`: đổi 8s -> 5s, giữ traffic gaze 80ms; assert biên tick 62 (4.96s) chưa nổ và tick 63 (5.04s) đã nổ, vòng lặp vẫn 113 tick để chứng minh gaze không reset deadline.

## Test widget '11 completed segments'

Test này đã có sẵn trong working tree từ trước task 5s (không phải do DeepSeek thêm trong task này). DeepSeek chỉ đổi title 8s -> 5s và tick biên (tick 62 false / tick 63 true); giữ nguyên toàn bộ luồng widget/null-color inheritance, không sửa widget hay UI.

## Trạng thái kiểm thử (thật, không suy diễn)

- Targeted 2 file SAU khi sửa 5s: CHƯA chạy (đã dừng theo yêu cầu parent). Không có kết quả PASS/FAIL cho bản 5s.
- Lần chạy targeted gần nhất (bản 8s trước đó): `flutter test --no-pub test/robot_socket_audio_events_test.dart --reporter expanded` -> 50 PASS / 0 FAIL, EXIT=0, log `artifacts/face_session_live_20261014/deepseek-cafe-targeted.log`. Đây KHÔNG phải bằng chứng cho bản 5s.
- `flutter analyze --no-pub`: CHƯA chạy.
- `git diff --check`, full suite, build APK 1.0.12+19, install/hash/reverse: CHƯA chạy (parent).

## Blocker / rủi ro

- Không blocker tool. Rủi ro chính: test 5s chưa từng được execute -> cần parent chạy targeted/full để xác nhận trước khi kết luận.
- Live café E2E 5s chưa có; không kế thừa kết quả live 8s.
