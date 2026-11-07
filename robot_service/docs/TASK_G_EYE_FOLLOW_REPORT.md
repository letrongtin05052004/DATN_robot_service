# Báo cáo triển khai và kiểm thử Task G — Eye-follow trên tablet

## 1. Kết quả

Task G đã được triển khai theo luồng `MediaPipe Pi 5 → MQTT → Laptop → WebSocket → Flutter`. Mắt tablet nhận gaze độc lập với cảm xúc người dùng, trạng thái hội thoại và biểu cảm robot; các luồng âm thanh, LLM, RAG, session và giao thức hiện có không bị thay đổi.

Các đặc tính chính:

- Theo dõi tối đa 4 khuôn mặt và chọn một mục tiêu ổn định.
- Có điểm tích hợp `speaker_x` để ưu tiên người đang nói khi phần cứng xác định hướng âm thanh được bổ sung.
- Làm mượt tọa độ bằng EMA, dead-zone quanh tâm và giới hạn biên an toàn.
- Gửi gaze ổn định ở 12 Hz; chuyển trạng thái thấy/mất mặt được gửi ngay.
- Khi mất mặt, tablet giữ vị trí 450 ms rồi nội suy về tâm.
- Khi idle, mắt chớp theo cơ chế sẵn có và nhìn nhẹ; animation biểu cảm đặc biệt vẫn được ưu tiên.
- Timestamp từ camera được truyền đến tablet để đo độ trễ end-to-end.

## 2. Thiết kế và tính tương thích

### 2.1. Raspberry Pi / Computer Vision

`gaze_tracking.py` chứa logic thuần Python để:

- ưu tiên hướng người nói nếu có;
- giữ mục tiêu hiện tại trong vùng liên tục để tránh nhảy giữa người;
- khi cần bắt mục tiêu mới, ưu tiên khuôn mặt lớn nhất và dùng khoảng cách tới tâm để phá hòa;
- EMA `alpha=0.34`, dead-zone `0.06`, biên `0.85`, nhịp mặc định `12 Hz`.

`emotion_detection.py` vẫn publish topic `robot/vision/detections` và giữ các trường cũ `face_detected`, `face_x`, `face_y`, `emotion`, `name`. Các trường bổ sung là `raw_face_x`, `raw_face_y`, `face_count`, `gaze_updated`, `captured_at_ms`; do đó consumer cũ vẫn hoạt động. `face_x` và `face_y` nay là giá trị đã làm mượt theo đúng Task G.

Các tham số có thể tinh chỉnh bằng biến môi trường:

- `VISION_MAX_FACES` (mặc định `4`)
- `VISION_GAZE_EMA_ALPHA` (mặc định `0.34`)
- `VISION_GAZE_DEAD_ZONE` (mặc định `0.06`)
- `VISION_GAZE_MAX_AMPLITUDE` (mặc định `0.85`)
- `VISION_GAZE_SEND_HZ` (mặc định `12`, luôn ép trong khoảng 10–15 Hz)

### 2.2. Backend

`camera_server.py` giữ nguyên việc cập nhật `STATE` và bổ sung callback vision thread-safe. Trường `user_emotion` được lưu riêng; trường `emotion` cũ vẫn được giữ để tương thích với avatar web và assistant hiện tại.

`GazeBridge` giới hạn lần hai ở backend, hỗ trợ cả payload Pi cũ không có `gaze_updated`, và gọi `send_gaze()` của WebSocket server. Sự kiện mới:

```json
{
  "type": "gaze",
  "x": 0.35,
  "y": -0.12,
  "confidence": 0.91,
  "face_detected": true,
  "source_timestamp_ms": 1790590000000,
  "sent_at_ms": 1790590000012
}
```

Sự kiện này là bổ sung; `emotion`, `speaking`, `subtitle`, `state` và action từ tablet không đổi.

### 2.3. Flutter tablet

`AdamFaceEngine` có state gaze riêng, clamp `[-1, 1]`, nội suy ở tick 16 ms, hold 450 ms khi mất mặt và sau đó trở về tâm. `RobotSocketService` xử lý event `gaze`; khi mất WebSocket cũng kích hoạt cùng cơ chế hold-return.

`AdamFacePainter` truyền gaze cho `EyePainter`. Chỉ tâm của hai mắt được dịch chuyển, vì vậy hình dạng của 19 biểu cảm, khẩu hình nói, phụ đề và tương tác chạm vẫn giữ nguyên. Chuyển động nhìn nhẹ chỉ chạy khi không tracking và robot dùng các trạng thái mắt trung tính.

## 3. Kiểm thử

| Kiểm thử | Kết quả |
|---|---:|
| `py_compile` cho các file Python Task G và các file tích hợp | PASS |
| Unit test chọn mục tiêu, speaker hint, EMA, dead-zone, clamp, 12 Hz | 4/4 PASS |
| Unit/regression toàn bộ `AI ADAM/tests` bằng `.venv` | 51/51 PASS |
| WebSocket localhost thật: state ban đầu, emotion, speaking, subtitle, gaze, action | PASS |
| `flutter analyze` | PASS — không có issue |
| Toàn bộ `flutter test` | 3/3 PASS |

Kiểm thử đã xác nhận:

- khuôn mặt lớn được chọn và mục tiêu không đổi chỉ vì thứ tự detection thay đổi;
- speaker hint có mức ưu tiên cao nhất;
- tọa độ không vượt biên, vùng giữa không gây rung;
- tần suất steady-state không vượt cấu hình và sự kiện mất mặt được gửi ngay;
- timestamp camera được giữ tới WebSocket và tablet tính được `lastGazeLatencyMs`;
- tablet giữ gaze ngắn hạn, sau đó quay về giữa;
- event gaze không làm thay đổi emotion hoặc speaking state.

## 4. Kiểm tra phần cứng trong môi trường hiện tại

- Không tìm thấy `adb`, vì vậy không có Android tablet được kết nối để đo/render trực tiếp.
- MQTT tại `192.168.60.121:1883` timeout trong lần kiểm tra, nên không thể đo con số camera Pi 5 → tablet vật lý trong phiên này.
- Đường truyền đã có `captured_at_ms`, `sent_at_ms` và `AdamFaceEngine.lastGazeLatencyMs`; khi Pi và tablet online có thể đọc trực tiếp độ trễ end-to-end mà không cần đổi giao thức.

Kết quả PASS ở trên bao phủ đường logic, rate limiting, WebSocket thật trên localhost và renderer/state Flutter. Bước nghiệm thu phần cứng còn lại là quan sát độ mượt và ghi số `lastGazeLatencyMs` trên đúng Pi 5/tablet triển khai.

## 5. Lưu ý môi trường

`AI ADAM/venv` đang trỏ tới một Python 3.12 đã bị gỡ. `AI ADAM/.venv` vẫn chạy Python 3.14.7 và đã được dùng cho regression 51 test. Cơ chế `_ensure_project_python()` hiện có vốn kiểm tra interpreter trước khi chọn nên sẽ bỏ qua `venv` hỏng và dùng `.venv`; không cần thay đổi bootstrap cho Task G.

## 6. File chức năng đã thêm hoặc sửa

- `Computer_vision_1/gaze_tracking.py`
- `Computer_vision_1/emotion_detection.py`
- `Computer_vision_1/test_gaze_tracking.py`
- `AI ADAM/src/gaze_bridge.py`
- `AI ADAM/src/camera_server.py`
- `AI ADAM/src/ws_server.py`
- `AI ADAM/robot_backend.py`
- `AI ADAM/test_ws.py`
- `AI ADAM/tests/test_task_g_gaze.py`
- `Adam_face_tablet/apptest/lib/adam/adam_face_engine.dart`
- `Adam_face_tablet/apptest/lib/adam/adam_face.dart`
- `Adam_face_tablet/apptest/lib/adam/painters/adam_face_painter.dart`
- `Adam_face_tablet/apptest/lib/adam/painters/eye_painter.dart`
- `Adam_face_tablet/apptest/lib/services/robot_socket_service.dart`
- `Adam_face_tablet/apptest/test/gaze_test.dart`
- `docs/README.md`
- `docs/plan_development for ADAM version2.md`

`dart format` cũng chuẩn hóa định dạng các file Dart hiện có trong `lib/`; đây chỉ là thay đổi format, không thay đổi logic vận hành.
