# Independent verification — Face fix

## Kết quả độc lập

Không sửa app/runtime; chỉ tạo báo cáo này. Không restart/play/publish/state injection. Parent giữ full backend/analyze/build/reload/E2E verification.

Cwd `D:/robot_service/Adam_face_tablet/apptest`:

```powershell
& 'C:/src/flutter/flutter/bin/flutter.bat' test test/continuous_gaze_reminder_diagnostic_test.dart test/robot_socket_audio_events_test.dart --reporter expanded
```

Exit 0, bộ 37 tests. Diagnostic: `9.04s: face=true, session=true, speaking=false, mouth=false, timer=false, reminder=true`; kiểm riêng reminder active tại 8s cũng đạt. Timer guard dùng Timer.isActive, giữ deadline gốc khi gaze/terminal ACK lặp; cancel/reset vẫn chạy trước những event đổi trạng thái hợp lệ. Timer đã fire không giữ active; không thấy stale-active trap hay idle-orange regression do diff 2 dòng.

Cwd `D:/robot_service`:

```powershell
& 'AI ADAM/venv/Scripts/python.exe' 'tools/test_e2e_la1_acoustic_audit.py'
```

Exit 0: 4 tests OK trong 0.023s. Chỉ fake/offline, không gọi ADB/SSH thật. Kiểm late completed sau reminder wait, stale/undated reminder bị bỏ, failed publish vẫn có thể played, full progress không bị đánh đồng completed/lost caption.

## Source review tooling

Source thật là `tools/e2e_la1_acoustic_run.py`; không có `tools/e2e_la1_acoustic_audit.py`. Base runner: `artifacts/deploy_20261008/communication_live_runner.py`. Lệnh rg đầu dùng tên audit không tồn tại trả exit 2, không aborted; đã đọc đúng wrapper và base runner sau đó.

- Wrapper dòng 115–134: full logcat trước/sau wait lưu riêng `tablet_logcat_full.txt` / `tablet_logcat_post_wait.txt`, không dùng tail truncation.
- Dòng 142–179: chỉ tablet threadtime parse được, từ trial start và trong <24h; reminder cũ/undated bị loại. Subtitle events exact-ID, IDs lấy từ backend append offsets + result IDs, không chỉ Published. Không suy missing completed thành caption mất; verdict luôn COLLECT_ONLY.
- Dòng 290–335: backend/voice đọc từ offsets trước trial; journal lấy từ epoch trước trial 1s; ACK played chỉ gắn các exact IDs thuộc trial. Raw source logs lưu riêng, `subtitle`/`reminder` base result không bị viết lại từ derived audit.

## Findings / evidence caveats

1. Nếu yêu cầu “raw original result” nghĩa toàn bộ result object nguyên trạng, chưa đáp ứng đầy đủ: dòng 323–335 sửa `raw_stt` (giữ raw_stt_legacy nếu có), `gain` và thêm metadata trước lưu duy nhất trial_result.json. Không có snapshot nguyên object trả về từ runner.collect. Các trường subtitle/reminder giữ nguyên, raw logs giữ nguyên; không nên mô tả toàn JSON là raw original. Thay đổi nhỏ cần cân nhắc: lưu original result riêng trước enrichment, không đổi evaluation hiện có.
2. Post-wait capture failure: dòng 116 gọi original() ngoài try; nếu original ném lỗi, trial wrapper dừng và không có derived result. Nếu lỗi ở full-logcat call, trả `logcat_full_error` nhưng info có thể giữ đường dẫn pre-wait từ original(), nên derived audit có thể đọc pre-wait file. Provenance/error còn thấy được, nhưng không thể coi là post-wait evidence thành công. Không có regression failure-path trong 4 tests; cần reviewer kiểm capture.logcat_full_error và đúng basename post_wait trước kết luận reminder/caption.
3. SSH journal failure lưu `[SSH Error]: ...` vào journal_raw.log, không có structured journal success/error flag trong derived capture. Thiếu played khi đó là evidence thiếu, không chứng minh audio chưa phát. Raw_sources cho truy nguyên; COLLECT_ONLY không tự nâng thành PASS.

Không tự sửa tooling thuộc owner khác. Flutter scoped logic/tests đạt; tooling happy-path tests đạt nhưng có giới hạn raw-result/error provenance trên. Backend 1341 passed trước đây là kết quả implementer, không phải parent verification độc lập. Chờ artifact live sau reload; chưa E2E PASS.

## Repair28 — verification độc lập bản cuối

Chạy lại đúng lệnh offline trên: exit 0, 5 tests OK trong 0.049s. Không gọi ADB/SSH thật; chỉ sửa báo cáo này. Đọc trực tiếp wrapper và toàn test file bản cuối.

- `original_result.json` lưu ngay sau runner.collect, trước post-wait capture và mọi enrichment. Failure-path test kiểm snapshot đã tồn tại bên trong capture callback và nội dung nguyên trạng. Finding snapshot phía trên đã xử lý.
- Capture gọi original() trong try, xóa inherited logcat_full_*; lỗi original/logcat trả logcat_full_error, không giữ đường dẫn pre-wait. collect_trial chỉ đọc basename tablet_logcat_post_wait.txt khi không lỗi. Test cả hai failure paths chặn mọi đọc pre-wait; derived tablet source null và không reminder marker. Finding fallback phía trên đã xử lý.
- Mỗi capture lấy native ADB `date +%s.%N`; offset = tablet epoch trừ midpoint PC, uncertainty = nửa thời gian lấy mẫu. Không hardcode 5.64s. Filter trừ offset khỏi threadtime, chỉ nhận khi lower uncertainty bound không trước trial start. Unknown/NaN/clock_error fail-closed phần tablet; backend/Pi exact-ID evidence vẫn độc lập.
- Test skew +6s, uncertainty 0.03s loại reminder cũ tại tablet 16:00:05 và nhận marker 16:00:14. Test clock unknown/NaN không nhận marker. Không đánh đồng offset với network latency.

Giới hạn: threadtime không chứa timezone/year; source gán timezone/year của trial start. Hiện tablet/PC cùng timezone theo parent nên phù hợp run này. Nếu timezone khác hoặc đổi DST/year, không được tái dùng kết luận lọc thời gian này mà chưa bổ sung evidence timezone. Measurement giả định wall clock không nhảy trong sample/trial; uncertainty hiện mô tả sampling RTT, không bảo đảm clock drift dài hạn. SSH failure vẫn truy qua journal_raw.log; thiếu ACK khi capture lỗi không chứng minh playback failure. Chưa kiểm live offset ~5.64s/RTT ~0.058s độc lập (số do parent cung cấp).

Parent báo full backend độc lập 1341 passed; chưa chạy lại backend trong verification này. Scoped tooling findings snapshot/error fallback đã đóng; chờ `artifacts/e2e_face_fixed_20261013` để audit exact-ID/reminder sau reload. Chưa E2E PASS.

## Final runtime blocker

Offline scoped verification PASS: Flutter 37 tests, tooling 5 tests và source review phía trên. Code fixes đã bàn giao; runtime backend chưa nạp bản mới.

Theo parent, Stop-Process + reload cho backend PID 19960 / launcher PID 25024 bị policy REJECTED trước execution. Không retry qua route khác; không stop/restart/play hay runtime mutation từ worker này. Backend vẫn bản cũ. Không phát voice để kiểm E2E khi phiên bản chưa đồng bộ.

Live E2E chưa chạy cho bộ fix mới; overall CHANGES_REQUIRED vì thiếu reload backend và live verification, không phải offline regression lỗi. Người dùng cần tự đóng backend PC cũ và launcher đã xác minh; giữ MQTT PID 5808. Parent chỉ tiếp tục reload/readiness và exact-ID ACK/caption/reminder E2E sau manual stop và xác nhận đúng phiên bản. Việc parent cài APK 1.0.9+16 không chứng minh backend đã reload. Không kết luận E2E fixed/PASS.
