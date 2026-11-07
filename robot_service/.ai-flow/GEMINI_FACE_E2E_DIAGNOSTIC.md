# Face reminder diagnostic — CHANGES_REQUIRED

- Chỉ tạo `Adam_face_tablet/apptest/test/continuous_gaze_reminder_diagnostic_test.dart` và báo cáo này. Không đổi app/source/tests cũ/backend/remote; không restart/play/stop. Giữ dirty edits.
- Source `robot_socket_service.dart`: gaze face=true gọi `_maybeStartInSessionReminder` khi session active/hasSpoken; hàm đó gọi `_startInSessionReminderTimer`; start hủy timer cũ vô điều kiện rồi đặt deadline mới8s. Gaze80ms (~12.5Hz) do đó liên tục đẩy deadline. State conversation_active=true cũng gọi maybeStart; đây là đường reset tương tự cần xem khi plan fix.
- Test fake_async dùng service thật, session active + face=true; subtitle/mouth active rồi mouth false (playback complete). Sau đó113 gaze-only packets cách80ms, tổng9.04s; không gesture/new speech/session change/face loss. Timer ban đầu active. Kết quả9.04s: `face=true, session=true, speaking=false, mouth=false, timer=true, reminder=false`; expectation reminder đã bật tại8s FAIL. Giữ expectation desired, không skip/xfail/làm yếu test.
- Đây là causal proof unit-level, không evidence người thật/liveCV. Source có legitimate cancel khi face mất/new speech/session end/disconnect; gaze giữ face=true không thuộc các trường hợp đó.

## Lệnh từ `D:\robot_service\Adam_face_tablet\apptest`

```powershell
& 'C:/src/flutter/flutter/bin/flutter.bat' test test/continuous_gaze_reminder_diagnostic_test.dart --reporter expanded
```

Exit1: `Expected: true; Actual: false` tại8s, log state9.04s như trên.

```powershell
& 'C:/src/flutter/flutter/bin/flutter.bat' test test/robot_socket_audio_events_test.dart --plain-name '8s in-session reminder transitions subtitle to pink #FF007F and avoids 15s idle reset in active session' --reporter expanded
```

Exit0, 1 test PASS: baseline chỉ có gaze ban đầu, reminder bật8s. Lần đầu timeout14.4s khi khởi Flutter; chạy lại timeout60s hoàn tất4.2s.

```powershell
& 'C:/src/flutter/flutter/bin/flutter.bat' test test/robot_socket_audio_events_test.dart --name 'Face absence cancels|New mouth active or speaking|Session end conversation_active|Disconnect or dispose' --reporter expanded
```

Exit0, 4 tests PASS: legitimate cancel do face absence/new speech/session end/disconnect-dispose vẫn được kiểm riêng.

## Bàn giao

- Diagnostic mới cố ý đang đỏ: cần parent/Claude cấp scope app fix riêng. Gợi ý plan: start phải idempotent khi timer đã chạy; giữ legitimate cancellation, không đổi8s thành deadline trượt theo gaze.
- Parent thu actual-face gaze timeline và reminder sau câu trả lời cuối, đối chiếu không speech/gesture/audio pending. Không suy live PASS từ synthetic/unit test.
- Publish false-negative/subtitle S1 cũ là bug độc lập, không sửa trong diagnostic này.
