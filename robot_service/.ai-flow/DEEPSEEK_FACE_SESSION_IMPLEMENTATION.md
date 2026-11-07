# DeepSeek Tablet Implementation — Owner Presence & Reminder — 2026-10-13

## File đã đổi
- `Adam_face_tablet/apptest/lib/services/robot_socket_service.dart`
- `Adam_face_tablet/apptest/test/robot_socket_audio_events_test.dart`

Không đụng backend/Vision, không thêm dependency, không đổi `pubspec`.

## Thay đổi
- Thêm `_isOwnerFacePresent` (owner presence) + getter `isSessionFacePresent`; giữ `_isFaceDetected` là raw `face_detected` cho chuyển động gaze.
- Thêm `_currentSessionId`. State `conversation_active=true` có `session_id` → lưu; state end (`conversation_active=false`), `resetToWaitingMode`, disconnect, dispose → clear.
- Gaze: nếu có `session_id` non-null khác `_currentSessionId` (khi cả hai phía có ID) → bỏ qua toàn bộ event. Gaze legacy không ID → không kiểm.
- State terminal (`conversation_active=false`) có `session_id` khác phiên hiện tại → bỏ qua TRƯỚC fail-safe `speaking=false`, không đóng phiên mới / không tắt mouth/pink.
- State activation có `session_id` khác phiên hiện tại → `resetToWaitingMode()` dọn caption/segment/reminder/owner cũ rồi activate phiên mới; owner=false tới khi có gaze khớp ID.
- `resetToWaitingMode` clear cả `_isOwnerFacePresent` (không leak owner sang phiên sau).
- Owner presence: explicit `session_face_present == true` (non-bool/null => false); thiếu field chỉ fallback raw `face_detected` khi cả `_currentSessionId` và gaze `session_id` đều null. Modern missing flag => false, không downgrade protocol.
- Activation ID đầu tiên (null → ID) clear owner=false, bảo toàn caption/segment hợp lệ; activation ID khác đã biết vẫn reset toàn bộ như trước.
- Gate reminder (`_startInSessionReminderTimer`, timer callback, `_maybeStartInSessionReminder`): dùng `_isOwnerFacePresent` thay `_isFaceDetected`.
- Owner vắng: hủy pending 8s timer; nếu pink đang hiện → GIỮ, không revert về `_lastAnswerSubtitle`. Owner return khi pink active → không restart timer (`!_isInSessionReminderActive`).
- Giữ nguyên cancel khi genuine new speech/mouth active/session end/disconnect; giữ idempotent 8s (`isInSessionReminderTimerActive` early-return).

## Acceptance đã xử lý
- Pink persist xuyên brief absence/stranger (raw face true, owner false), không flicker về cached answer khi repeated terminal `mouth=false`/`state speaking=false`.
- Owner vắng block pending timer dù raw face present.
- Gaze phiên cũ (`session_id` stale) bị bỏ qua, không bật reminder, không đổi owner presence.
- `session_face_present` non-bool/null => false; thiếu field với current/gaze ID => false; legacy không cả hai ID mới fallback raw.
- Regression mới: legacy service không ID, gaze-only modern ID không fallback, missing flag matching ID hủy pending reminder, ID đầu tiên clear owner mà giữ nguyên caption tới gaze khớp.
- Stale terminal state phiên cũ không đóng phiên mới, không purge pink, không tắt mouth mới.
- New state ID khác clear pink/owner cũ + không leak caption cũ; owner=false tới khi gaze khớp ID.
- Owner presence không leak qua `resetToWaitingMode`; legacy end không ID vẫn đóng đúng.
- New answer / session end / disconnect vẫn cancel (test cũ giữ nguyên, PASS).
- Test cũ `Face absence ... reverts pink` đổi theo user spec (không weaken guard ID/caption/protocol).

## Lệnh & kết quả
- cwd `Adam_face_tablet/apptest`:
  - `C:/src/flutter/flutter/bin/flutter.bat test --no-pub test/robot_socket_audio_events_test.dart --reporter expanded` → exit 0, `All tests passed!` (47 pass; 44 trước repair + 3 regression mới; test fallback sai dưới known ID đã cập nhật theo spec).
  - `C:/src/flutter/flutter/bin/flutter.bat analyze --no-pub` → `No issues found!` (không có warning baseline/new).
- Repo: `git diff --check` trên 2 file → exit 0 (chỉ cảnh báo LF→CRLF của Git, không phải lỗi).

## Blocker / rủi ro
- Không có blocker logic. Xác minh logic offline; live người thật (face E2E) chưa chạy theo phạm vi lượt này — cần tách khỏi kết luận logic.
- Worktree bẩn, còn nhiều thay đổi không liên quan của người dùng; không revert, không đụng file ngoài ownership.
