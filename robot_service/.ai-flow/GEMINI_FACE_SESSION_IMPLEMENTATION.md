# Gemini Backend Implementation Report — 2026-10-13

## Phạm vi triển khai & File thay đổi
1. `AI ADAM/src/conversation/session_state.py`: Thêm fields quản lý danh tính và vắng mặt: `started_at_mono`, `vision_epoch`, `owner_face_id`, `owner_bound`, `epoch_retired`, `owner_present`, `owner_missing_since_mono`, `last_captured_at_ms`, `last_vision_packet_mono`. Xóa sạch khi kết thúc phiên.
2. `AI ADAM/src/conversation/session_manager.py`:
   - Ràng buộc bind độc quyền tại start: `_is_valid_bind_candidate` kiểm tra nghiêm ngặt `face_count == 1`, `face_detected is True`, `identity_status == "ok"`, `len(face_ids) == 1`, `vision_epoch` hợp lệ.
   - Cấm hoàn toàn late-bind và re-bind.
   - Quản lý `owner_missing_since_mono` bằng monotonic clock, bắt đầu từ packet vắng mặt đầu tiên (unknown vắng từ lúc start); xóa mốc khi owner trở lại.
   - Kiểm tra freshness 2.0s trước khi xét epoch. Loại bỏ packet tương lai (>2000ms), stale (>2000ms), duplicate (`captured_at_ms <= last_captured_at_ms` không refresh mono).
   - Valid epoch mismatch trên fresh packet chốt vĩnh viễn `epoch_retired = True`; packet stale/future/malformed không được làm latch retire.
   - Thêm helper atomic `try_expire_owner_absence(timeout=45.0)` giải quyết race condition nếu owner trở lại ngay lúc chuẩn bị đóng phiên.
   - Bổ sung validation chặt chẽ cardinality: `raw_fc == len(face_ids) == len(set(face_ids))` và tất cả IDs phải là non-empty string.
3. `AI ADAM/src/camera_server.py`:
   - Chuẩn hóa boundary validation cho MQTT topic không coercion lỏng lẻo (`face_detected` strictly bool, `face_count` strictly non-bool int >= 0, `face_ids` list of non-empty str, `captured_at_ms` numeric). Nếu `raw_fc` không hợp lệ thì set `face_count = 0`, `face_ids = []`, `identity_status = "unavailable"`, không fallback 1.
   - Bổ sung `get_vision_snapshot()` trả về bản sao an toàn có lock.
4. `AI ADAM/src/ws_server.py`:
   - `send_state`: bổ sung tùy chọn `session_id`.
   - `send_gaze`: bổ sung `session_face_present` và `session_id`.
5. `AI ADAM/src/gaze_bridge.py`:
   - Chuyển tiếp `session_face_present` và `session_id` xuống WebSocket tablet.
   - Thêm bypass rate-limit khi trạng thái owner thay đổi (`owner_changed`).
6. `AI ADAM/src/voice_listener.py`:
   - Gỡ bỏ hoàn toàn lệnh đóng phiên độc lập trên timeout idle (`camera_server.STATE["conversation_active"] = False`). Quyền đóng phiên thuộc về backend run loop.
7. `AI ADAM/robot_backend.py`:
   - Sole callback `_on_vision_update`: cập nhật `SessionManager`, derive `session_face_present` trước khi gọi `gaze_bridge.handle`.
   - Gate semantic gestures: strip gesture nếu phiên đang active mà owner vắng mặt hoặc `face_count > 1` trước khi forward sang GazeBridge.
   - Khởi tạo phiên kèm snapshot candidate tại `step_run_loop`.
   - Timeout 45s: gọi `try_expire_owner_absence` nguyên tử dưới lock. Dọn `assistant.end_session(...)` clean audit. Hoãn đóng khi `is_busy` (thinking/speaking), `claimed_query` đang chờ xử lý (`bool(query)`), hoặc có segment âm thanh đang phát (`status not in ("played", "failed")`). Bỏ phụ thuộc vào buffer legacy HTTP `AUDIO_QUEUE`.
   - Tránh double end close bằng việc cập nhật `_last_conversation_active = False` ngay khi đóng phiên 45s.
8. `AI ADAM/tests/test_owner_presence.py`: Bộ 12 unit tests & regression tests kiểm tra toàn bộ tiêu chí chấp nhận.

## Lệnh kiểm thử thực tế & Kết quả
- Chạy 6 file test kế hoạch từ cwd `AI ADAM` với Python `venv`:
```powershell
& "venv\Scripts\python.exe" -m pytest tests/test_owner_presence.py tests/test_conversation_session.py tests/test_voice_listener.py tests/test_task_g_gaze.py tests/test_mouth_sync_and_gesture_e2e.py tests/test_audio_delivery_reliability.py -q
```
- Kết quả:
```
228 passed, 2 skipped, 2 warnings, 19 subtests passed in 30.06s
Exit code: 0
```
- Unit test Computer_vision_1:
```powershell
& "AI ADAM\venv\Scripts\python.exe" -m unittest discover -s Computer_vision_1/tests -p test_face_identity.py -v
```
- Kết quả:
```
Ran 6 tests in 0.175s
OK
```
- Lệnh kiểm tra code quality:
```powershell
git diff --check "AI ADAM"
```
- Kết quả: Exit code 0, không có trailing whitespace hay merge marker.

## Handoff cho DeepSeek Tablet
- WebSocket `type: "gaze"` gửi thêm:
  - `session_face_present`: boolean (`true` nếu đúng chủ phiên hiện diện, `false` nếu vắng mặt/người lạ/mất dấu/unknown).
  - `session_id`: string session UUID đang active (hoặc null nếu ngoài phiên).
- WebSocket `type: "state"` gửi thêm:
  - `session_id`: string ID của phiên đang bật hoặc vừa kết thúc.
- Sẵn sàng bàn giao để DeepSeek sửa 2 dòng protocol legacy gap.
