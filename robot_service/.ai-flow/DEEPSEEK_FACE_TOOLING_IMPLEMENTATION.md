# implementation — Face tooling handoff

## File đổi trong batch

- `tools/e2e_la1_acoustic_run.py`: giữ wrapper hiện có; capture ADB lần nữa sau `runner.collect()` trả về, tức sau reminder wait nếu runner có thực hiện. Giữ file trước wait `tablet_logcat_full.txt`, thêm `tablet_logcat_post_wait.txt`; cả hai giữ nguyên output ADB, không cắt 50 dòng. Tags chính xác `flutter:V RobotSocket:V *:S`, không thu toàn bộ tags ứng dụng khác.
- `tools/test_e2e_la1_acoustic_audit.py`: ONE file stdlib unittest, 4 tests offline.
- `.ai-flow/DEEPSEEK_FACE_TOOLING_IMPLEMENTATION.md`: báo cáo này.

Wrapper đã là untracked/dirty trước batch; giữ nội dung cũ, không viết lại wrapper/evaluator. Không sửa base artifact runner, backend, Flutter, production params, assets, SSH pin, CLI hoặc phase. Không playback/restart/build/install.

## Audit và giới hạn

`derived_audit` bổ sung, không thay `subtitle`, `reminder`, `message_ids`, `audio_ids`, `complete` hoặc verdict gốc. IDs lấy từ mọi `[msg_id=...]` trong backend raw range và IDs gốc, bao gồm PUBACK timeout không có Published. Played đối chiếu exact ID trong journal raw / Pi ACK backend raw; completed và full_progress giữ riêng. Full_progress chỉ true khi progress text bằng buffered full text cùng ID; thiếu buffered text là unknown (`null`). Thiếu completed không suy mất caption, full_progress không giả completed/PASS.

Tablet derived lines lọc theo `result.started` và timestamp threadtime. Chỉ nhận timestamp cùng năm/timezone trial, từ started đến dưới 24h; missing/invalid timestamp và rollover mơ hồ bị loại fail-closed. Không suy deadline 8s hay face/session continuity chỉ từ activated marker. Audit lưu lines nguồn, metadata capture, đường dẫn backend/journal/tablet raw. SYNTHETIC và COLLECT_ONLY giữ nguyên; không chứng nhận human E2E.

## Validation đã chạy

Cwd `D:/robot_service`, mỗi lệnh exit 0:

```powershell
& 'AI ADAM/venv/Scripts/python.exe' tools/e2e_la1_acoustic_run.py --self-check
& 'AI ADAM/venv/Scripts/python.exe' tools/test_e2e_la1_acoustic_audit.py -v
```

Wrapper: `self-check OK`. Test: 4/4 PASS, lần cuối 0.017s. Bao phủ late completed chỉ có sau collect/wait; raw trước wait giữ nguyên; tag whitelist và không row limit; old/undated/rollover reminder bị loại; failed attempt có played vẫn audit; full progress khác completed. Mock toàn bộ runner/ADB/SSH, không runtime.

## Provenance / bàn giao

Tools `functions.exec` → `tools.shell_command` / `tools.apply_patch` hoạt động, không abort hoặc tool error trong batch tooling. Muse provider 403 `FreeTierError` xảy ra trước execution ở OpenCode, không phải lỗi tools batch này; không auth bypass.

Coding kết thúc, không thêm edits. Parent chạy full tooling pytest và verification/runtime riêng; kết quả offline này không phải live E2E PASS.

## repair28 — snapshot và post-wait fail-closed

Batch này đổi đúng `tools/e2e_la1_acoustic_run.py`, `tools/test_e2e_la1_acoustic_audit.py`, `Adam_face_tablet/apptest/test/continuous_gaze_reminder_diagnostic_test.dart` và append báo cáo này. Giữ dirty edits khác; không sửa app source/backend/base runner/phase, không build/install/restart/play.

- `collect_trial`: ghi `original_result.json` ngay sau `runner.collect()` trả về, trước capture hậu wait và mọi enrichment. Snapshot giữ JSON result gốc, không thêm audit hoặc đổi STT/gain.
- `make_adb_evidence`: gọi `original()` trong try, loại metadata `logcat_full_*` kế thừa; lỗi original/capture hoặc thiếu ADB/device hậu wait ghi `logcat_full_error`, không trả fallback đường dẫn pre-wait. Derived audit chỉ đọc khi không có error và basename đúng `tablet_logcat_post_wait.txt`; file trước wait giữ riêng, không bị đọc khi capture lỗi.
- Thêm ONE unittest `test_post_wait_failure_preserves_snapshot_and_never_reads_pre_wait`, hai subcases lỗi original và logcat. Assert snapshot tồn tại trước capture, nội dung không đổi sau enrichment, structured error được lưu, không đọc pre-wait và không nhận stale reminder.
- Diagnostic Dart chỉ xóa print 3 dòng; toàn bộ asserts và tick100 deadline giữ nguyên, không ignore lint.

Validation repair28, tất cả exit 0:

Cwd `D:/robot_service`:
```powershell
& 'AI ADAM/venv/Scripts/python.exe' tools/e2e_la1_acoustic_run.py --self-check
& 'AI ADAM/venv/Scripts/python.exe' tools/test_e2e_la1_acoustic_audit.py -v
```
`self-check OK`; 5/5 tests PASS trong 0.055s (4 cũ + 1 mới).

Cwd `D:/robot_service/Adam_face_tablet/apptest`:
```powershell
& 'C:/src/flutter/flutter/bin/flutter.bat' test test/continuous_gaze_reminder_diagnostic_test.dart test/robot_socket_audio_events_test.dart --reporter expanded
& 'C:/src/flutter/flutter/bin/flutter.bat' analyze --no-pub
```
37/37 PASS; analyze `No issues found!`. Không rebuild APK; cleanup diagnostic không đổi app code.

Tools batch repair28 không abort/error. Lỗi capture trong unittest là injected offline regression, không lỗi ADB/runtime thật. Muse 403 trước execution vẫn thuộc OpenCode, không đổi provenance. Bàn giao coding xong; Gemini/parent verification tiếp, chưa live E2E PASS.

### repair28 bổ sung — tablet clock skew

Parent đo Android ahead PC ~5.64s; không dùng số này làm cấu hình. Wrapper mỗi ADB capture gọi native `adb -s <device> shell date +%s.%N`, đo PC epoch trước/sau, lưu `tablet_clock_offset_s = tablet_epoch - midpoint_PC` và `clock_uncertainty_s = RTT/2`. Parse hữu hạn tại boundary; date lỗi/unavailable lưu `clock_error`, offset/uncertainty null, vẫn giữ raw log capture nếu thu được.

Derived tablet timestamps trừ offset đo được trước khi so `result.started`; lower bound sau trừ uncertainty phải >= started. Clock unknown/invalid hoặc timestamp overflow fail-closed, không nhận reminder từ raw. Không hardcode skew/env/CLI mới. Scope bổ sung chỉ wrapper, unittest hiện có, append báo cáo; không đổi APK/app/diagnostic thêm.

Thêm assertion trong stale-reminder test: tablet ahead 6s, marker thật trước trial bị loại, marker hiện tại giữ; unknown/NaN clock không nhận marker. Rerun cwd `D:/robot_service`: wrapper `--self-check` PASS, unittest 5/5 PASS (0.044s), exit 0. Flutter 37/37 và analyze PASS của repair28 phía trên vẫn áp dụng vì bổ sung này chỉ Python. Không clock probe live trong batch, tests dùng mock; tools không abort/error. Bàn giao kết thúc, không live PASS.
