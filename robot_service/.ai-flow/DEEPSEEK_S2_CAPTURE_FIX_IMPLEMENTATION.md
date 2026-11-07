# implementation — S2 capture / real widget handoff

Contract: section cuối PLAN `Repair S2 reminder evidence — request mới nhất, 13/10/2026`, ưu tiên lịch sử. Chỉ sửa 3 file ownership dưới và báo cáo này. Giữ dirty edits có trước; Git diff tổng không phải diff riêng batch (runner có 11 dòng thay đổi baseline trước). Không sửa backend app/Flutter app/STATE, không dependencies, ADB thật, build/deploy/restart/play. Human voice deferred; acoustic/live chờ kịch bản user mới. Không Muse.

## File và quyết định

- `Adam_face_tablet/apptest/test/robot_socket_audio_events_test.dart`: thêm ONE testWidgets với real SubtitleWidget, service 11 segment completed, gaze80ms liên tục, reminder active đúng8s; sau AnimatedSwitcher150ms text reminder và #FF007F đúng, caption11 biến mất. Answer mới color absent/null đổi text và giữ pink đúng contract; reminder text biến mất. Không tái hiện bug app; không tạo app diff.
- `artifacts/deploy_20261008/communication_live_runner.py`: chỉ capture helper và stdlib UUID import. Giữ bool API. Exec-out kiểm rc/signature/size; fallback remote UUID và local temp UUID, screencap rc khác0 không pull, pull rc khác0 không success. PNG mới hợp lệ mới replace final destination; failure giữ old destination. Sidecar `<stem>.capture.json` ghi branch/device/remote_path/capture_begin_time/capture_end_time/returncodes/error. Cleanup chỉ UUID temp lượt này; local OSError và remote cleanup failure không làm bool API crash, không dùng cleanup làm bằng chứng capture. Timeouts giữ 10s capture/pull và5s cleanup. PNG check là signature+size>1000, không claim decoder/frame freshness toàn diện.
- `AI ADAM/tests/test_communication_live_runner.py`: tests TOOLING capture: stale remote+failed screencap, failed pull với old local, valid exec/fallback, invalid PNG; device pin/unique paths/provenance/old destination preservation. Invalid-PNG fake pull thật sự ghi1200 byte invalid vào temp, assert đúng error `invalid PNG signature/size`.
- `.ai-flow/DEEPSEEK_S2_CAPTURE_FIX_IMPLEMENTATION.md`: báo cáo này.

## RED / GREEN và exact commands

Cwd `D:/robot_service`:
```powershell
& 'AI ADAM/venv/Scripts/python.exe' -m pytest 'AI ADAM/tests/test_communication_live_runner.py' -k capture_fresh_png_and_provenance -q
```
RED trước helper fix: 4 failed/40 deselected. Failed screencap và failed pull vẫn True; success cases thiếu provenance/pull thẳng destination.

```powershell
& 'AI ADAM/venv/Scripts/python.exe' -m pytest 'AI ADAM/tests/test_communication_live_runner.py' -q
& 'AI ADAM/venv/Scripts/python.exe' -m pytest 'AI ADAM/tests/test_communication_live_runner.py' -k 'capture_fresh_png or capture_invalid_png' -q
& 'AI ADAM/venv/Scripts/python.exe' tools/test_e2e_la1_acoustic_audit.py -v
git diff --check
```
GREEN bản cuối: runner45/45 PASS (25.47s), gồm invalid-PNG fake pull và collect-level regression bổ sung dưới. Targeted capture5/5 PASS/39 deselected trước caller amendment; audit5/5 PASS (0.058s). Diff check bản cuối exit0, chỉ cảnh báo LF/CRLF dirty tree.

Cwd `D:/robot_service/Adam_face_tablet/apptest`:
```powershell
& 'C:/src/flutter/flutter/bin/flutter.bat' test --no-pub test/robot_socket_audio_events_test.dart test/continuous_gaze_reminder_diagnostic_test.dart --reporter expanded
& 'C:/src/flutter/flutter/bin/flutter.bat' analyze --no-pub
```
38/38 PASS (37 cũ + real widget mới), analyze `No issues found!`, exit0. Assertions cũ nguyên vẹn.

## Giới hạn / provenance

Đã chứng minh lỗi fail-open capture bằng mock RED/GREEN, chưa chứng minh ảnh S2 lịch sử thực sự stale hay root cause UI runtime. Widget baseline PASS không đóng S2 live gate. Không sửa raw historical artifacts. Parent/Gemini verification độc lập tiếp; chưa live E2E PASS.

Tools không abort trong batch; RED pytest exit1 là regression chủ đích trước fix, không tool/provider failure. Không live ADB; subprocess capture tests mock toàn bộ. Coding kết thúc sau bàn giao.

## Amendment caller — failed capture không lộ old screenshot

Ownership user mở đúng ONE callsite trong `runner.collect`: `evaluate_in_session_reminder(... screenshot_path=rem_shot_file if rem_shot_ok else None ...)`, thống nhất với `tablet_evidence.reminder_screenshot`. Không sửa evaluator/acceptance.

`test_collect_failed_reminder_capture_never_exposes_old_screenshot` dùng old destination có sẵn, capture=False, activated log marker, exact Published ID và journal ACK played thật trong fixtures; không mock complete condition. Lần fixture đầu thiếu ACK nên fail ở complete assertion, đã sửa fixtures (không hạ assertion). RED hợp lệ trên old callsite: complete=True, tablet evidence screenshot=None nhưng reminder screenshot vẫn old path. GREEN conditional: hai screenshot fields None, activated marker vẫn giữ, old bytes nguyên vẹn.

Final full runner pytest lệnh phía trên: 45/45 PASS, exit0. Final Flutter38/38, analyze PASS và audit5/5 giữ kết quả đã chạy, không app edits sau đó. Chốt handoff duy nhất này; không thêm edits hoặc runtime operations.
