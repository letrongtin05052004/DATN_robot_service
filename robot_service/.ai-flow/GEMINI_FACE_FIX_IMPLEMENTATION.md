# Backend Face E2E — implementation handoff

## Phạm vi và file đổi trong batch

- `AI ADAM/src/camera_server.py`: PUBACK timeout chấp nhận Pi ACK cached đúng message_id (queued/playing/played), kể cả race cuối retry; terminal wait hiện có nhận late ACK sau publishFalse; callback queued/playing cập nhật segment locally failed.
- `AI ADAM/robot_backend.py`: giữ caption tentative tới terminal wait hữu hạn; chỉ played ID thuộc registry lượt hiện tại hòa giải publishFalse, phục hồi response/verdict; ID chưa played bị clear caption và vẫn failure. Không publish lại audio khi hòa giải.
- `AI ADAM/src/user_affect.py`: thay lời khẳng định tâm trạng suy từ camera bằng lời mời trung tính; giữ routing/cooldown/choreography.
- `AI ADAM/tests/test_audio_delivery_reliability.py`: 5 regression exact cached ACK, race cuối attempt, wrong ACK, late played sau False và wrong-turn played.
- `AI ADAM/tests/test_user_affect.py`: thay expectation cũ đòi lời suy đoán tâm trạng bằng kiểm tra mọi template không khẳng định tâm trạng từ camera.
- Báo cáo này. `test_social_followup_integration.py` chỉ chạy, không sửa.

Dirty edits có trước được giữ nguyên; tổng Git diff không đại diện riêng batch này. Không sửa Flutter/Audio_service/guard/gain/VAD hoặc tăng timeout. Không restart/deploy/play hay đổi phase.

## Giới hạn và acceptance

PUBACK broker không phải Pi playback ACK. Hòa giải dùng registry và message_id hiện có, trong final terminal wait của lượt hiện tại; không watcher nền vô hạn. Sau terminal timeout thật, lượt vẫn failure; không cam kết phục hồi caption/verdict nếu ACK đến sau finalization. queued/playing chứng minh Pi nhận nhưng không thay yêu cầu played để hoàn tất lượt. Wrong/stale ID không làm lượt hiện tại thành công. Không thêm API ba trạng thái hay dependency.

Camera label không được coi là self-report. Expectation template cũ cố yêu cầu “chưa thoải mái” được đổi có chủ đích, không chứng nhận camera đo được tâm trạng. Social integration hiện có vẫn chạy nguyên vẹn.

## Lệnh và kết quả

Mỗi lệnh pytest dùng PowerShell:

```powershell
$env:PYTHONUTF8='1'
$env:PYTHONPATH='D:\robot_service\AI ADAM;D:\robot_service\AI ADAM\src'
```

Targeted:

```powershell
& 'AI ADAM/venv/Scripts/python.exe' -m pytest 'AI ADAM/tests/test_audio_delivery_reliability.py' 'AI ADAM/tests/test_social_followup_integration.py' 'AI ADAM/tests/test_user_affect.py' -q
```

- Lần đầu tool timeout sau 14.4s, không có kết quả pytest cuối.
- Lần kế: 1 failed, 93 passed, 7 subtests passed. `test_initial_publish_fails_tracked_and_retried_by_finalizer` đòi status failed nhưng nhận timeout. Sửa finalizer giữ failed khi không có ACK; không đổi expectation.
- Rerun: 98 passed, 2 warnings, 7 subtests passed trong 23.92s. Regression wrong-turn cuối được thêm sau khi run này bắt đầu; kiểm riêng và full bên dưới bao phủ bản cuối.

```powershell
& 'AI ADAM/venv/Scripts/python.exe' -m pytest 'AI ADAM/tests/test_audio_delivery_reliability.py' -k 'exact_pi_ack or final_attempt_ack or wrong_ack or late_played_after or late_wrong_turn' -q
```

5 passed, 59 deselected, 2 warnings trong 1.29s.

```powershell
& 'AI ADAM/venv/Scripts/python.exe' -m pytest 'AI ADAM/tests' -q
```

1341 passed, 3 skipped, 2 warnings, 109 subtests passed trong 92.19s; exit 0. Warnings: deprecated stdlib aifc/audioop từ speech_recognition.

`git diff --check`: exit 0; chỉ cảnh báo LF/CRLF trong dirty tree, không whitespace error.

## Bàn giao / rủi ro

Backend coding kết thúc; parent có thể giao Flutter worker tiếp. Tools functions.exec → tools.shell_command/apply_patch hoạt động, không aborted trong batch. Không E2E PASS: runtime chưa nạp batch mới; cần parent verification độc lập và live exact-ID ACK/caption/face/voice sau reload được phép. Late-after-False regression dùng fixture registry trong bounded final wait, không thay thế kiểm chứng MQTT/Pi thật.
