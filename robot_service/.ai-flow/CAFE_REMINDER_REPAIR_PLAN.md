# repair — lời nhắc sau clarify trong café, 14/10/2026

GPT đối chiếu source, WS và video round2. Sau clarify có ACK played; các đoạn owner-present liên tục cuối chỉ dài tối đa5.92s, pending8s bị hủy mỗi ownerfalse. Video không có pink sau cyan45.783s tới idle131.817s. Claude đề xuất giữ deadline qua absence (shell Claude aborted, không phải source review độc lập).

Contract này thay riêng yêu cầu cũ `pending8s timer hủy khi owner absent` trong FACE_SESSION_PLAN.md/REQUEST.md. 8s tính từ audio cuối kết thúc, không yêu cầu8s thấy mặt liên tục. Owner absence chỉ chặn kích hoạt mới, không xóa thời gian đã chờ. Deadline hết lúc absent: chỉ chính owner đã xác minh của phiên trở lại mới hiện ngay. Speech kết thúc lúc absent vẫn tính8s. Pink đã active vẫn giữ qua absence. Giữ nguyên owner/session checks, stale gaze, pending segments, new subtitle/audio cancellation, disconnect/dispose và session-end reset. Duplicate terminal ACK/state không tạo deadline mới. Backend owner-absence45s không đổi; không sửa gain/VAD/identity thresholds.

Owner implementation: DeepSeek chỉ `Adam_face_tablet/apptest/lib/services/robot_socket_service.dart`, `test/robot_socket_audio_events_test.dart`, `.ai-flow/DEEPSEEK_CAFE_REMINDER_IMPLEMENTATION.md`. Không sửa backend/Vision/tooling. Một coding agent, không ghi đè dirty edits. Ưu tiên native one-shot Timer + cờ elapsed được reset tại cancellation thật; không thêm dependency/clock abstraction nếu không cần. Cờ elapsed chỉ cho phép hiển thị khi mọi guard hợp lệ. Cập nhật test old absence-cancels có lý do contract, giữ assertion identity/display và thêm regression clarify/gaps, returnbefore/after8s, audioendwhileabsent, stranger/malformed/stalesession, newaudio/sessionend/disconnect/sessionrollover clearing elapsed.

Gemini rà backend read-only. GPT reviewdiff và chạy validation độc lập:
- Fluttercwd: `C:/src/flutter/flutter/bin/flutter.bat test --no-pub test/robot_socket_audio_events_test.dart --reporter expanded`
- Fluttercwd: `C:/src/flutter/flutter/bin/flutter.bat test --no-pub --reporter json`
- Fluttercwd: `C:/src/flutter/flutter/bin/flutter.bat analyze --no-pub`
- Fluttercwd: `C:/src/flutter/flutter/bin/flutter.bat build apk --release --no-pub --build-name=1.0.11 --build-number=18`
- Repo: `git diff --check -- Adam_face_tablet/apptest/lib/services/robot_socket_service.dart Adam_face_tablet/apptest/test/robot_socket_audio_events_test.dart`

Rollout tablet install-r giữdata, reverse8765, verify version/hash. Không restart backend/MQTT/Vision. Live syntheticvoice+realface chỉ khi user sẵn sàng; không thay humanvoicegate bằng fakeevents. Overall CHANGES_REQUIRED khi live cafécase chưa xác nhận; ghi riêng test logic/replay/deployed/live.
