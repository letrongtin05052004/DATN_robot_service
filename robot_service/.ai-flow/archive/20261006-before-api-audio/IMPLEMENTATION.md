# Báo cáo Triển khai Flutter Track — Universal response lip-sync

- **Agent**: Antigravity (Flutter Track Implementer)
- **Ngày thực hiện**: 2026-10-03
- **Phase tiếp theo**: `verification`

## 1. File đã thay đổi (Flutter Track Ownership)

1. `Adam_face_tablet/apptest/lib/services/robot_socket_service.dart`:
   - Thêm hai biến trạng thái độc lập `_isSpeakingAnswer` (answer-level từ sự kiện `speaking`) và `_isMouthActive` (playback-level từ sự kiện `mouth`), kèm theo hai getter tương ứng `isSpeakingAnswer` và `isMouthActive`.
   - Cung cấp phương thức đồng bộ `_syncSpeakingState()` sử dụng OR logic: `engine.setSpeaking(_isSpeakingAnswer || _isMouthActive)`.
   - Cập nhật xử lý sự kiện `speaking`: cập nhật `_isSpeakingAnswer = speaking`, quản lý activity context (`speaking`/`listening`) và gọi `_syncSpeakingState()`. Nhờ đó, khi `speaking=true`, mouth envelope được kích hoạt ngay lập tức mà không phụ thuộc vào độ trễ của sự kiện `mouth`.
   - Cập nhật xử lý sự kiện `mouth`: cập nhật `_isMouthActive = active` và gọi `_syncSpeakingState()`. Khi sự kiện `mouth=false` đến giữa câu trả lời nhưng `speaking=true` vẫn còn, miệng vẫn tiếp tục cử động, không bị đứng yên.
   - Bảo đảm dọn sạch và đồng bộ tại mọi điểm ngắt: `resetToWaitingMode()`, `_handleDisconnect()`, `sendStopSpeaking()`, `disconnect()` đều đặt cả hai cờ về `false` và gọi `engine.setSpeaking(false)`.
   - Bảo đảm các sự kiện chuyển đổi biểu cảm (`emotion`, `emotion_cue`, `emotion_choreography`, `cancel_choreography`) không can thiệp hay làm mất trạng thái `engine.isSpeaking`.

2. `Adam_face_tablet/apptest/test/gaze_test.dart`:
   - Cập nhật test case cũ và bổ sung 5 regression tests mới bao quát toàn diện các hành vi yêu cầu:
     1. `speaking=true` tự bật mouth envelope ngay lập tức, `mouth=false` khi `speaking=true` không tắt envelope.
     2. `speaking=false` khi `mouth=true` vẫn giữ mouth envelope hoạt động cho đến khi playback thực sự kết thúc.
     3. Sự kiện `mouth=true` đến trước `speaking=true` vẫn bật lip-sync độc lập bám sát playback.
     4. Disconnect, `sendStopSpeaking` và `resetToWaitingMode` xóa sạch cả hai cờ và đưa miệng về trạng thái nghỉ.
     5. Đổi biểu cảm legacy, transient emotion cue, emotion choreography và cancel choreography trong lúc đang nói không làm mất `engine.isSpeaking == true`.
     6. Xác nhận `speaking=true` kích hoạt mouth envelope thành công trên toàn bộ 50 canonical emotions.

3. `Adam_face_tablet/apptest/pubspec.yaml` (Repair phase update):
   - Cập nhật số phiên bản từ `1.0.3+9` lên `1.0.4+10` theo đúng yêu cầu bổ sung trong `REQUEST.md` và `REVIEW.md`.

## 2. Tiêu chí chấp nhận đã xử lý

- [x] **`speaking=true` tự bật mouth envelope**: Hoạt động ngay lập tức trên mọi emotion bất kỳ.
- [x] **`mouth=false` không tắt envelope khi `speaking=true`**: Miệng duy trì nhép tự nhiên trong suốt lượt trả lời.
- [x] **`speaking=false` không tắt envelope khi `mouth=true`**: Miệng tiếp tục nhép nếu audio playback chưa hoàn tất.
- [x] **Cả hai false hoặc disconnect tắt envelope**: Cả hai cờ được reset về `false`, miệng khép mượt mà về trạng thái nghỉ.
- [x] **Thay emotion khi đang trả lời không mất lip-sync**: `engine.isSpeaking` duy trì `true` khi nhận emotion, emotion_cue, choreography.
- [x] **Tất cả 50 canonical emotions phản ứng với mouth envelope**: Đã kiểm chứng qua cả test suite catalog và test socket service.
- [x] **Phiên bản phát hành chính xác**: Đã cập nhật `pubspec.yaml` lên `1.0.4+10` và build APK release thành công. Không cài thêm lên tablet.

## 3. Lệnh test và kết quả

Chạy tại `Adam_face_tablet/apptest`:
1. `dart format --output=none --set-exit-if-changed lib test`:
   - Kết quả: **PASS** (`Formatted 26 files (0 changed)`).
2. `flutter analyze`:
   - Kết quả: **PASS** (`No issues found!`).
3. `flutter test test/gaze_test.dart`:
   - Kết quả: **PASS** (`16/16 tests passed`).
4. `flutter test test/emotion_catalog_v2_test.dart`:
   - Kết quả: **PASS** (`8/8 tests passed`).
5. `flutter test`:
   - Kết quả: **PASS** (`144/144 tests passed`).
6. `flutter build apk --release`:
   - Kết quả: **PASS** (`Built build\app\outputs\flutter-apk\app-release.apk (44.8MB)`).
7. Kiểm tra AndroidManifest merged:
   - `android:versionCode="10"`
   - `android:versionName="1.0.4"`

Chạy tại repo root:
8. `git diff --check`:
   - Kết quả: **PASS** (không có lỗi cú pháp hay whitespace).
9. Process check:
   - Kết quả: Audio Service, Computer Vision và `robot_backend` đều có 0 process đang chạy (đáp ứng đúng ràng buộc).

## 4. Rủi ro và hạn chế

- Không có blocker. Tất cả các yêu cầu logic và phiên bản đóng gói cho ngày mai đã hoàn tất đầy đủ.
- Tuân thủ yêu cầu: không cài đặt hoặc can thiệp thêm vào tablet trong phase này.

## 5. Chuyển giao phase

Toàn bộ các yêu cầu của Flutter track (bao gồm sửa chữa và cập nhật version 1.0.4+10) đã hoàn tất và vượt qua các kiểm tra tích hợp.
Sẵn sàng bàn giao cho Codex kiểm thử cuối cùng. Đổi phase sang `verification`.
