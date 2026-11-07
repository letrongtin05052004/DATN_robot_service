PASS

# Verification PLC — 07/10/2026

- Log gốc `log/voice_listener.log`: 13:32:52 STT ghi `blc là gì`, backend từ chối 13:33:04; 13:33:10 ghi `PLC là gì`, backend trả lời PLC 13:33:29; 13:34:36 ghi `blc và vi điều khiển khác nhau như thế nào`. Lỗi thuộc transcript chưa chuẩn trước language/scope guard, không phải dữ liệu taxonomy PLC.
- DeepSeek chỉ đổi `AI ADAM/src/assistant.py:clean_voice_input` và tạo `AI ADAM/tests/test_plc_voice_terms.py`: token riêng `blc`, `bi eo si`, `bê lờ sê`, `be lo se` thành `PLC`. `BC`, `BMC`, `public` và từ dài chứa `blc` giữ nguyên; không đổi guard, STT provider, TTS, wakeword, Pi/Flutter.
- `AI ADAM> venv/Scripts/python.exe -m pytest tests/test_plc_voice_terms.py tests/test_scope_routing.py tests/test_vietnamese_language_policy.py -q`: 218 passed, 3 subtests passed. Bộ mở rộng thêm `test_voice_listener_dedup.py`, `test_voice_query_lifecycle.py`: 238 passed, 2 skipped (test cũ), 3 subtests passed. Không có skipped ở test PLC. `git diff --check` trên file thay đổi: exit 0.
- Check câu từ log: `blc là gì` -> `PLC là gì` (scope allowed); `blc và vi điều khiển khác nhau như thế nào` -> câu PLC (allowed). `bi eo si`/`bê lờ sê` -> PLC (allowed). `BC`/`BMC` giữ nguyên và scope từ chối.
- Backend cũ khởi chạy 13:29 trước bản sửa đã được restart sau lượt goodbye kết thúc; backend mới có listener 8008/8765, tiến trình Python PID 21796, log `log/backend_plc_restart_stdout.log`. Mosquitto giữ nguyên; Pi `audio-service.service` vẫn inactive.
- Giới hạn: chưa phát âm trực tiếp qua mic sau restart. Google STT có thể ghi dạng khác ngoài bốn biến thể đã xử lý; không khẳng định cải thiện nhận dạng âm thanh. Bản sửa xử lý transcript nhận được và giữ guard fail-closed với từ mơ hồ.