# Historical marker / Flutter — GPT plan

## Amendment rollout/live —14/10/2026

User sau đó yêu cầu cập nhật/mở lại tiến trình và báo sẵn sàng cùng test. Quyền này thay giới hạn không deploy/live của lượt local phía dưới. Rollout `artifacts/rollout_marker_20261014/REPORT.md`; E2E `artifacts/e2e_marker_live_20261014/REPORT.md`:20/20IDs đủ played/completed gồm socialfollowup, không code edits giữa live. User xác nhận chủ động rời camera cuối lượt; đóng phiên phù hợp thao tác này, không ghi lỗi nhận diện/timer và không coi là đo lại chính xác45s. Hai lỗi hội thoại, STT mất vế đầu và Flutter lịch sử vẫn tách khỏi marker PASS; cần kế hoạch/đối chiếu bổ sung trước sửa.

Phase: repair. GPT thay Claude theo yêu cầu mới nhất; Gemini chính backend/event, DeepSeek hỗ trợ coding/test. Không coding song song.

## Context / evidence

- Segment `followup-9015b4a277ce4d74a3e0c1fa8617523c`: tablet có full progress 22:14:07.101, Pi played 22:14:07, nhưng không có completed kể cả log bổ sung đến 22:21. Chưa chứng minh mất chữ/âm thanh.
- Flutter `_clearActiveSpeakingFailSafe()` xóa active playback ID; `_finalizeSubtitleTyping()` cũng bỏ ID trên subtitle. Terminal mouth theo ID tới sau có thể không còn nhận ra segment. Đây là giả thuyết cần regression, không kết luận ordering lịch sử.
- Full Flutter cũ 191 PASS / 1 FAIL chỉ giữ Tail15, chưa có tên/assertion. DeepSeek tìm evidence; nếu mất dữ liệu, ghi chưa tái hiện, không gọi fixed.

## Ownership / thứ tự

1. Gemini read-only kiểm backend terminal ordering và nguyên nhân có thể; GPT spot-check Flutter; DeepSeek read-only tìm log lỗi cũ.
2. Gemini/GPT xác nhận race tại `camera_server.run_camera.on_message`: publish ACK cache, signal waiters và cập nhật turn terminal trước callback. Luồng kết thúc có thể phát speaking=false / mouthfalse không ID trước terminal có ID. Chỉ dời waiter.set chưa đủ vì cache có fast-path. Ưu tiên sửa tại nguồn; không thêm Flutter fallback.
3. DeepSeek qua structured executor sở hữu `AI ADAM/tests/test_camera_ack_ordering.py` (mới) để tái hiện RED trên handler MQTT thật, mocked client không kết nối mạng. Sau RED, sở hữu thêm `AI ADAM/src/camera_server.py` để callback terminal chạy trước khi cache/turn terminal và waiters được công bố. Không giữ ACK_LOCK trong callback; không thay completion/failure semantics. Gemini review chính backend. Flutter source/test không sửa trong lượt này. Manifest Flutter RED đã bị validator từ chối trước execution, không có code edit.
4. GPT chạy lại targeted/full Flutter và analyze, giữ toàn bộ JSON/stdout/stderr/exit code. Gemini review độc lập. Báo cáo phân biệt logic local PASS, nguyên nhân lịch sử chưa chắc chắn và deployment chưa làm.

## Acceptance / commands

- Terminal cùng ID sau fail-safe hoàn tất đúng subtitle nếu hợp lệ; không invent completion khi clear/failure/unknown/stale/duplicate.
- Regression reminder5s, prepared next segment, stale ACK và failure không suy yếu.
- Cwd `Adam_face_tablet/apptest`: `C:/src/flutter/flutter/bin/flutter.bat test --no-pub test/robot_socket_audio_events_test.dart --reporter expanded`; full `test --no-pub --reporter json`; `analyze --no-pub`.
- Full backend so cùng baseline chạy từ gốc repo: `"AI ADAM/venv/Scripts/python.exe" -m pytest "AI ADAM/tests" -q -rs`, PYTHONPATH gồm `AI ADAM` và `AI ADAM/src`. Test reference WAV dùng đường dẫn tương đối từ gốc; chạy trong `AI ADAM` phát sinh thêm một skip vì thiếu artifact, không phải lỗi bản sửa.
- Evidence ở `artifacts/historical_marker_20261014/`; không chỉ giữ tail. Không đổi runtime/gain/Vision/5s/45s; không deploy/restart/sound.
