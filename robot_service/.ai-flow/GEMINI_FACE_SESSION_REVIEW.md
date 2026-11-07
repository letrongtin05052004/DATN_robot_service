# Gemini Final Independent Review — 2026-10-13

## 1. Kết quả kiểm tra Read-Only & Bằng chứng thực tế

### A. Vision Native Pipeline (`Computer_vision_1`)
- **Tập tin xác minh**: `face_identity.py`, `emotion_detection.py`, `tests/test_face_identity.py`.
- **Lệnh thực thi**:
  ```powershell
  & "AI ADAM\venv\Scripts\python.exe" -m unittest discover -s Computer_vision_1/tests -p test_face_identity.py -v
  ```
- **Kết quả**: `Ran 6 tests in 0.212s - OK`
- **Đánh giá logic**:
  - Model SFace ONNX (`face_recognition_sface_2021dec.onnx`) được ghim SHA256 (`0ba9fbfa...`), tải native qua `cv2.FaceRecognizerSF_create`.
  - Bộ đệm RAM 16 templates với TTL 60s; cosine distance threshold 0.363 và margin 0.05 được kiểm tra chặt chẽ.
  - Fail-closed: Model thiếu hoặc hỏng trả về `unavailable, []`; ảnh chất lượng thấp (<0.60) trả về `None` feature; trạng thái mơ hồ trả về `ambiguous, []`.

### B. Backend Owner Presence & Protocol Pipeline (`AI ADAM`)
- **Tập tin xác minh**: `session_state.py`, `session_manager.py`, `camera_server.py`, `gaze_bridge.py`, `ws_server.py`, `voice_listener.py`, `robot_backend.py`.
- **Lệnh thực thi**:
  ```powershell
  & "AI ADAM\venv\Scripts\python.exe" -m pytest tests/test_owner_presence.py -v
  ```
- **Kết quả**: `12 passed in 1.12s` (Exit code 0).
- **Trước đó (toàn bộ 6 files backend)**:
  `228 passed, 2 skipped, 2 warnings, 19 subtests passed in 30.06s` (Exit code 0).
- **Đánh giá luồng xử lý**:
  1. **Strict MQTT boundary**: `camera_server.py` loại bỏ coercion lỏng lẻo (`face_detected` strictly boolean True; `face_count` strictly integer >= 0; `face_ids` list of non-empty strings; `captured_at_ms` numeric).
  2. **Immutable single-owner bind**: Chỉ bind tại start khi `face_count == 1`, `face_detected is True`, `identity_status == 'ok'`, và đúng 1 ID. Cấm tuyệt đối late-bind và re-bind.
  3. **Absence monotonic clock**: Single authority tại `SessionManager.owner_missing_since_mono`. Vắng mặt tạm thời (0.35s / 44.99s) sống sót; đúng 45s liên tục kích hoạt đóng; owner quay lại xóa timer vắng; người lạ không reset timer.
  4. **Freshness & Epoch guard**: Timestamp stale (>2s) hoặc future (>2s) bị loại bỏ; duplicate (`captured_at_ms <= last`) không refresh monotonic clock. Chỉ packet mới tươi hợp lệ mới latch `epoch_retired = True`.
  5. **Atomic decision & end**: `try_expire_owner_absence(timeout=45.0)` kiểm lại timeout và xóa SessionState dưới lock; backend gọi `assistant.end_session` sau đó để xóa audit STT. Không khẳng định bước audit nằm trong cùng lock. Owner trở lại trước quyết định nguyên tử không bị đóng bởi kết quả expiry cũ.
  6. **Callback pipeline ordering**: Callback duy nhất `_on_vision_update` cập nhật presence trước, gắn `session_face_present` + `session_id`, strip semantic gestures khi owner vắng mặt hoặc nhiều mặt, rồi mới forward sang `GazeBridge.handle()`.
  7. **Hạ quyền voice listener**: Đã bỏ lệnh đóng phiên độc lập tại `voice_listener.py`, giải quyết mâu thuẫn 2 authority.

---

## 2. Giới hạn kỹ thuật & Rủi ro chưa kiểm chứng (Limitations)

1. **Dữ liệu kiểm thử Vision mang tính nhân tạo (Synthetic smoke)**:
   - Các unit test của SFace và `alignCrop` sử dụng frame/landmark tổng hợp và mock descriptor. Chưa đo đạc độ chính xác nhận diện thực tế (accuracy/ROC) dưới điều kiện ánh sáng yếu, góc nghiêng đầu lớn (yaw/pitch > 30°), hoặc khi khuôn mặt bị che khuất một phần trong môi trường thực.
2. **Chưa có kiểm thử E2E vật lý (No real E2E)**:
   - Các luồng 45s absence và defer busy được xác nhận logic qua test harness offline. Chưa chạy kiểm thử live trên robot với camera Pi 5 và mic production để đánh giá jitter truyền thông MQTT/WebSocket dưới tải cao.
3. **Giới hạn Speaker Localization**:
   - Robot không có mic array định hướng giọng nói (speaker DOA). Nếu nhiều người đứng trước mặt lúc wake, hệ thống fail-closed về unknown owner (vắng mặt tính từ start 45s) để chống bind nhầm người lạ. Đây là thiết kế an toàn có chủ đích, không phải lỗi logic.

---

## 3. Kết luận Review

- **Logic code**: PASS cho toàn bộ tiêu chí hợp đồng `.ai-flow/FACE_SESSION_PLAN.md`.
- **Trạng thái**: Backend hoàn tất và sẵn sàng. Bàn giao để GPT tổng hợp final review sau khi DeepSeek chốt track tablet.
