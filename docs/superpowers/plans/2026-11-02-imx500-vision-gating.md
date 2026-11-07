# Kế hoạch Triển khai: Tích hợp NPU IMX500 Phân tầng (Hierarchical Vision Gating)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Xây dựng kiến trúc phân tầng (Hierarchical Edge AI) tận dụng NPU trên camera Sony IMX500 để phát hiện mục tiêu ở tầng cảm biến (Sensor-level Gating), chỉ kích hoạt pipeline MediaPipe và FER CNN trên CPU Pi 5 khi có người ở cự ly tương tác, kiểm chứng thực tế trên Pi 5 (`192.168.1.121`) độc lập với `robot_backend`, `audio_service` và ROS2.

**Architecture:** Tách biệt hoàn toàn hai khâu: Khâu phát hiện mục tiêu (Detection) chạy trên NPU của IMX500 thông qua `picamera2.devices.imx500.IMX500` nạp firmware `.rpk` (`/usr/share/imx500-models/imx500_network_ssd_mobilenetv2_fpnlite_320x320_pp.rpk`) và giải mã `CnnOutputTensor` sang danh sách `post_process_results` chuẩn hóa `[x, y, w, h]`; khâu phân tích chuyên sâu (Analysis: MediaPipe 478 Mesh, Gated Fusion FER 70/30, SFace) chạy trên CPU Pi 5 theo cơ chế hướng sự kiện (Event-driven) điều khiển bởi `IMX500GatingController`. Giữ nguyên phương thức `PiCameraStream.read()` trả về 2-tuple `(ok, frame)` để tương thích ngược với `collect_vietnamese_fer.py`, đồng thời bổ sung `read_with_metadata()` trả về 3-tuple `(ok, frame, metadata)`.

**Tech Stack:** Python 3.12/3.13, Picamera2 0.3.37 (`picamera2.devices.imx500.IMX500`), Sony IMX500 RPK (`ssd_mobilenetv2_fpnlite_320x320_pp.rpk`), MediaPipe, TensorFlow Lite / FER, Paho-MQTT, Pytest.

**Spec:** `tongquanduan.md`, `Computer_vision_1/emotion_detection.py`.

## Global Constraints

- Không sửa đổi hoặc phá vỡ cấu trúc mô hình `Gated Fusion 70/30` (CNN + Blendshapes), `EmotionSmoother`, `GazeSignalProcessor`, `GestureDetector` và `FaceIdentity` (SFace ONNX) hiện tại trong `Computer_vision_1/emotion_detection.py`.
- Giữ tương thích ngược tuyệt đối cho `PiCameraStream.read() -> tuple[bool, np.ndarray | None]` (được gọi bởi `collect_vietnamese_fer.py`); phương thức đọc kèm metadata NPU là `PiCameraStream.read_with_metadata() -> tuple[bool, np.ndarray | None, dict]`.
- Trên Raspberry Pi 5 (`picamera2 0.3.37`), `Picamera2.create_preview_configuration()` KHÔNG nhận tham số `post_process_file`; việc kích hoạt NPU IMX500 bắt buộc khởi tạo `imx500 = IMX500(rpk_path)` TRƯỚC `Picamera2(imx500.camera_num)`, hỗ trợ đọc `network_file` từ file JSON (`/usr/share/rpi-camera-assets/imx500_mobilenet_ssd.json`) hoặc trỏ trực tiếp tới `.rpk` (`/usr/share/imx500-models/imx500_network_ssd_mobilenetv2_fpnlite_320x320_pp.rpk`).
- Fallback tự động: nếu chạy trên môi trường không có phần cứng IMX500 (Laptop Ubuntu / Webcam / CI) hoặc `VISION_ENABLE_IMX500=0`, `PiCameraStream` gán `npu_active = False` và `IMX500GatingController` hoạt động ở chế độ pass-through (`bypass_when_no_npu=True`) mà không crash.
- Giữ nguyên hoàn toàn định dạng payload JSON trên MQTT topic `robot/vision/detections` (bao gồm `vision_epoch`, `identity_status`, `face_ids`, `gaze_updated` khi không có mặt).
- Không import cứng `rclpy` hay phụ thuộc vào `robot_backend` / `audio_service`; hỗ trợ nhận trạng thái di chuyển tùy chọn qua MQTT topic `robot/navigation/moving` (mặc định `False`).
- Lệnh chạy pytest chuẩn từ thư mục gốc repo (`robot_service`): `PYTHONPATH="Computer_vision_1" ./Computer_vision_1/.venv/bin/pytest -p no:launch_testing`.

## Review Focus

1. **Khởi động trên máy không có IMX500 (Laptop Dev / Webcam / Mock):** Khi `picamera2.devices.imx500` không tồn tại hoặc không có thiết bị `/dev/v4l-subdev` IMX500, `PiCameraStream` phải fallback an toàn về Picamera2 thường / GStreamer / `cv2.VideoCapture(0)` với `npu_active = False`, và `IMX500GatingController` khi `npu_active=False` phải pass-through (`is_active=True`, `reason="npu_bypass"`).
2. **Hiện tượng nhấp nháy mục tiêu (Bounding Box Jitter & Hysteresis Hold):** Khi đang ở trạng thái engaged (`is_active=True`) mà NPU rớt mục tiêu trong vài frame (do người nghiêng đầu hoặc nhiễu), controller phải giữ `is_active=True` trong khoảng `hold_seconds` (mặc định `1.2` giây) với `reason="holding_target"` trước khi chuyển về `no_target`.
3. **Người ở quá xa hoặc chỉ đi lướt ngang (False Positive Engagement):** Box có `category != "person"` hoặc `confidence < min_confidence` (`0.55`) bị bỏ qua; người có tỷ lệ diện tích box `< min_box_ratio` (`0.06` mặc định thực tế cho khung toàn thân/bán thân ở <2m, cấu hình được) trả về `reason="target_too_far"`; người chưa đứng đủ `min_dwell_seconds` trả về `reason="waiting_dwell_time"`.
4. **Tương thích khi robot đang di chuyển (`robot_moving=True`):** Khi `set_robot_moving(True)` được bật, dù có người đủ gần và đủ dwell time thì `evaluate()` vẫn trả về `is_active=False`, `reason="suppressed_by_robot_movement"`, nhưng vẫn trả kèm `target_box` để tầng điều hướng có thể đọc vị trí người nếu cần, và reset trạng thái engaged.
5. **Giải phóng tài nguyên buffer `CompletedRequest` trong Picamera2:** Trong `PiCameraStream.read_with_metadata()`, đối tượng `req = self.picam2.capture_request()` bắt buộc phải gọi `req.release()` trong khối `try...finally` ngay cả khi `make_array` hoặc giải mã tensor NPU gặp ngoại lệ.

---

### Task 1: Bộ điều khiển Lọc Ngữ cảnh Gating (`IMX500GatingController`)

**Files:**
- Create: `Computer_vision_1/imx500_gating.py`
- Create: `Computer_vision_1/tests/test_imx500_gating.py`

**Interfaces:**
- Consumes: `metadata: dict` (chứa khóa `"post_process_results": list[dict]` với mỗi phần tử `{"category": str, "confidence": float, "box": [x, y, w, h]}` và tùy chọn `"npu_active": bool`), `now: float` (monotonic seconds).
- Produces:
  - `@dataclass(frozen=True) class GatingDecision`:
    - `is_active: bool`
    - `target_box: Optional[tuple[int, int, int, int]]`
    - `reason: str` (`"npu_bypass"`, `"suppressed_by_robot_movement"`, `"no_target"`, `"target_too_far"`, `"waiting_dwell_time"`, `"target_engaged"`, `"holding_target"`)
    - `box_ratio: float = 0.0`
    - `confidence: float = 0.0`
  - `class IMX500GatingController`:
    - `__init__(self, frame_size: tuple[int, int] = (640, 480), min_confidence: float = 0.55, min_box_ratio: float = 0.06, min_dwell_seconds: float = 0.5, hold_seconds: float = 1.2, npu_active: bool = True)`
    - `set_robot_moving(self, moving: bool) -> None`
    - `set_npu_active(self, active: bool) -> None`
    - `reset(self) -> None`
    - `evaluate(self, metadata: Optional[dict], now: float) -> GatingDecision`
  - `def parse_navigation_moving_payload(raw_payload: bytes | str) -> Optional[bool]` (hỗ trợ `"1"`, `"true"`, `"0"`, `"false"` và JSON `{"moving": true/false}` hoặc `{"linear_velocity": 0.12}`; trả về `None` nếu payload lỗi).

- [ ] **Step 1: Viết bộ unit test đầy đủ trong `Computer_vision_1/tests/test_imx500_gating.py`**

Bao phủ toàn bộ 7 kịch bản:
1. `test_no_detection_returns_idle`: `metadata={}` -> `not decision.is_active`, `target_box is None`, `reason == "no_target"`.
2. `test_non_person_or_low_confidence_ignored`: category `"chair"` conf `0.95` và `"person"` conf `0.40` (< `0.55`) -> `reason == "no_target"`.
3. `test_small_box_filtered_out`: `min_box_ratio=0.10`, `frame_size=(640, 480)`, box `[100, 100, 30, 30]` -> `not decision.is_active`, `reason == "target_too_far"`, `target_box == (100, 100, 30, 30)`.
4. `test_valid_box_requires_dwell_time_and_picks_largest_person`: `min_box_ratio=0.05`, `min_dwell_seconds=0.5`, 2 person boxes -> chọn person có diện tích clip trong khung hình lớn nhất; tại `t=1.0` trả `waiting_dwell_time`, tại `t=1.6` trả `is_active=True`, `reason == "target_engaged"`.
5. `test_hysteresis_hold_prevents_flicker_then_expires`: sau khi đã `target_engaged` tại `t=2.0` (`hold_seconds=1.2`), mất detection tại `t=2.5` vẫn trả `is_active=True` và `reason == "holding_target"`; tới `t=3.3` (> `2.0 + 1.2`) trả `is_active=False` và `reason == "no_target"`, đồng thời yêu cầu dwell lại từ đầu khi có người mới.
6. `test_robot_moving_suppresses_engagement_and_clears_hold`: sau khi đã engaged, gọi `set_robot_moving(True)` -> `not decision.is_active`, `reason == "suppressed_by_robot_movement"`, `target_box == (100, 100, 200, 200)`; khi `set_robot_moving(False)` và metadata rỗng thì không còn giữ hold cũ (`reason == "no_target"`).
7. `test_npu_bypass_and_navigation_payload_parser`: khi `npu_active=False` (hoặc `metadata={"npu_active": False}`), `evaluate` trả `is_active=True`, `reason == "npu_bypass"`; kiểm tra `parse_navigation_moving_payload` với `"true"`, `"0"`, `'{"moving": true}'`, `'{"linear_velocity": 0.08}'`, `'{"linear_velocity": 0.01}'`, và chuỗi hỏng `"invalid-json"` (`None`).

- [ ] **Step 2: Chạy pytest xác nhận RED (test FAIL)**

Run: `PYTHONPATH="Computer_vision_1" ./Computer_vision_1/.venv/bin/pytest -p no:launch_testing Computer_vision_1/tests/test_imx500_gating.py -v`
Expected: FAIL với `ModuleNotFoundError: No module named 'imx500_gating'`

- [ ] **Step 3: Triển khai `Computer_vision_1/imx500_gating.py`**

Triển khai `GatingDecision`, `IMX500GatingController`, và `parse_navigation_moving_payload` thuần Python thread-safe (`threading.Lock` bảo vệ `_robot_moving`), clip bounding box vào kích thước `(frame_width, frame_height)` trước khi tính `box_ratio`, xử lý khoảng trống giữa các frame khi đang đếm dwell (nếu gián đoạn quá `hold_seconds` thì reset mốc bắt đầu dwell).

- [ ] **Step 4: Chạy pytest xác nhận GREEN (test PASS)**

Run: `PYTHONPATH="Computer_vision_1" ./Computer_vision_1/.venv/bin/pytest -p no:launch_testing Computer_vision_1/tests/ -v`
Expected: PASS (toàn bộ test cũ + mới đều xanh, không warning)

- [ ] **Step 5: Commit Task 1**

```bash
git add Computer_vision_1/imx500_gating.py Computer_vision_1/tests/test_imx500_gating.py
git commit -m "feat(vision): add IMX500 context-aware gating controller"
```

---

### Task 2: Nâng cấp `PiCameraStream` tích hợp Driver NPU `picamera2.devices.imx500.IMX500`

**Files:**
- Modify: `Computer_vision_1/emotion_detection.py` (Class `PiCameraStream` và hàm helper giải mã IMX500)
- Create: `Computer_vision_1/tests/test_picamera_imx500_stream.py`

**Interfaces:**
- Consumes:
  - Biến môi trường:
    - `VISION_ENABLE_IMX500` (mặc định `"1"`, tắt khi `"0"`/`"false"`)
    - `IMX500_CONFIG_PATH` (mặc định `"/usr/share/rpi-camera-assets/imx500_mobilenet_ssd.json"`)
    - `IMX500_MODEL_PATH` (mặc định `"/usr/share/imx500-models/imx500_network_ssd_mobilenetv2_fpnlite_320x320_pp.rpk"`)
- Produces:
  - `resolve_imx500_model_config(config_path: str, fallback_rpk_path: str) -> tuple[Optional[str], list[str], float]`:
    - Nếu `config_path` tồn tại và là `.json`: đọc `"imx500_object_detection"` -> lấy `"network_file"`, `"classes"` (mặc định `["person"]` ở index 0), `"threshold"` (mặc định `0.55`); kiểm tra file `.rpk` tồn tại.
    - Nếu `config_path` là `.rpk` tồn tại hoặc `fallback_rpk_path` tồn tại: trả về đường dẫn `.rpk` đó với nhãn mặc định COCO (`index 0 = "person"`).
    - Nếu không tìm thấy file `.rpk` nào: trả về `(None, [], 0.55)`.
  - `decode_imx500_detections(imx500_dev, picam2_dev, raw_metadata: dict, labels: Sequence[str], min_score: float = 0.30, stream: str = "main") -> list[dict]`:
    - Gọi `np_outputs = imx500_dev.get_outputs(raw_metadata, add_batch=True)`. Nếu `None` hoặc `< 3` tensors, trả về `[]`.
    - Lấy `boxes, scores, classes = np_outputs[0][0], np_outputs[1][0], np_outputs[2][0]`. Chuẩn hóa shape `boxes` về `(N, 4)` (nếu `(4, N)` thì `.T`).
    - Kiểm tra `intrinsics = getattr(imx500_dev, "network_intrinsics", None)`: nếu `(intrinsics and getattr(intrinsics, "bbox_normalization", False))` hoặc `np.max(np.abs(boxes)) > 1.5`, chia `boxes` cho `input_h` (từ `imx500_dev.get_input_size()`). Nếu `getattr(intrinsics, "bbox_order", None) == "xy"`, đảo cột `boxes[:, [1, 0, 3, 2]]`.
    - Với mỗi detection có `score >= min_score`: gọi `x, y, w, h = imx500_dev.convert_inference_coords(tuple(box), raw_metadata, picam2_dev, stream=stream)` và tạo `{"category": category_name, "confidence": float(score), "box": [int(x), int(y), int(w), int(h)]}` (bỏ qua nếu `w <= 0` hoặc `h <= 0`).
  - `PiCameraStream`:
    - Thuộc tính `self.npu_active: bool`, `self.imx500 = None`.
    - Khi `VISION_ENABLE_IMX500 != "0"` và tìm thấy `.rpk`: thử khởi tạo `self.imx500 = IMX500(rpk_path)` TRƯỚC `self.picam2 = Picamera2(self.imx500.camera_num)` (nếu `IMX500` lỗi thì fallback sang `Picamera2()` thường với `self.npu_active = False`).
    - `read_with_metadata(self) -> tuple[bool, Optional[np.ndarray], dict]`:
      - Nếu `self.use_picam2`: dùng `req = self.picam2.capture_request()`, trong `try...finally: req.release()` lấy `frame = req.make_array("main")` và `raw_meta = req.get_metadata()`; nếu `self.npu_active and self.imx500 is not None`, giải mã `post_process_results = decode_imx500_detections(...)` và `cnn_kpi_ms = self.imx500.get_kpi_info(raw_meta)`; trả về `(True, frame, {"npu_active": self.npu_active, "post_process_results": detections, "cnn_kpi_ms": cnn_kpi_ms, "raw_has_tensor": "CnnOutputTensor" in raw_meta})`.
      - Nếu dùng fallback OpenCV `self.cap`: trả về `(ok, frame, {"npu_active": False, "post_process_results": []})`.
    - `read(self) -> tuple[bool, Optional[np.ndarray]]`: gọi `ok, frame, _ = self.read_with_metadata(); return ok, frame`.

- [ ] **Step 1: Viết unit test mock phần cứng trong `Computer_vision_1/tests/test_picamera_imx500_stream.py`**

Kiểm tra:
1. `test_resolve_imx500_model_config_parses_json_and_fallback_rpk`: tạo file JSON và `.rpk` giả trong `tmp_path`, kiểm tra đọc đúng `network_file`, `classes`, `threshold`, và trả `None` khi thiếu file `.rpk`.
2. `test_decode_imx500_detections_converts_person_boxes`: fake `imx500_dev` + `picam2_dev` trả về 3 output tensors (`boxes`, `scores`, `classes`), xác nhận lọc đúng `min_score`, xử lý cả normalized `[0,1]` và unnormalized `[0,320]`, gọi `convert_inference_coords` và trả về `[{"category": "person", "confidence": ..., "box": [x, y, w, h]}]`.
3. `test_picamera_stream_releases_request_even_on_decode_error`: gắn fake `picam2` có `capture_request()` vào instance `PiCameraStream`, xác nhận:
   - `read()` trả đúng 2-tuple `(True, frame)` (tương thích `collect_vietnamese_fer.py`).
   - `read_with_metadata()` trả đúng 3-tuple `(True, frame, metadata)` và luôn gọi `req.release()` đúng 1 lần ngay cả khi `make_array` hoặc `decode_imx500_detections` ném lỗi.
4. `test_picamera_stream_opencv_fallback_sets_npu_inactive`: khi chạy qua `self.cap` giả lập, `npu_active` là `False` và `read_with_metadata()` trả `{"npu_active": False, "post_process_results": []}`.

- [ ] **Step 2: Chạy pytest xác nhận RED (test FAIL)**

Run: `PYTHONPATH="Computer_vision_1" ./Computer_vision_1/.venv/bin/pytest -p no:launch_testing Computer_vision_1/tests/test_picamera_imx500_stream.py -v`
Expected: FAIL vì `resolve_imx500_model_config` / `decode_imx500_detections` / `read_with_metadata` chưa tồn tại.

- [ ] **Step 3: Triển khai các hàm helper và nâng cấp `PiCameraStream` trong `Computer_vision_1/emotion_detection.py`**

Đảm bảo `release()` của `PiCameraStream` đóng an toàn `self.picam2` (gọi cả `stop()` và `close()` trong `try...except`) và giải phóng tham chiếu `self.imx500 = None`.

- [ ] **Step 4: Chạy pytest xác nhận GREEN**

Run: `PYTHONPATH="Computer_vision_1" ./Computer_vision_1/.venv/bin/pytest -p no:launch_testing Computer_vision_1/tests/ -v`
Expected: PASS

- [ ] **Step 5: Commit Task 2**

```bash
git add Computer_vision_1/emotion_detection.py Computer_vision_1/tests/test_picamera_imx500_stream.py
git commit -m "feat(vision): integrate Picamera2 IMX500 NPU driver and metadata stream"
```

---

### Task 3: Tích hợp Gating vào Vòng lặp Chính (`emotion_detection.py`)

**Files:**
- Modify: `Computer_vision_1/emotion_detection.py`
- Create: `Computer_vision_1/tests/test_emotion_detection_gating_loop.py`

**Interfaces:**
- Consumes:
  - `IMX500GatingController`, `parse_navigation_moving_payload` từ `imx500_gating.py`
  - `camera.read_with_metadata()` từ Task 2
  - Biến môi trường cấu hình Gating:
    - `VISION_GATING_MIN_CONF` (mặc định `"0.55"`)
    - `VISION_GATING_MIN_BOX_RATIO` (mặc định `"0.06"`)
    - `VISION_GATING_DWELL_SECONDS` (mặc định `"0.50"`)
    - `VISION_GATING_HOLD_SECONDS` (mặc định `"1.20"`)
    - `VISION_IDLE_SLEEP_SECONDS` (mặc định `"0.03"`)
    - `VISION_IDLE_MQTT_INTERVAL` (mặc định `"1.0"`)
    - `VISION_NAV_MOVING_TOPIC` (mặc định `"robot/navigation/moving"`)
    - `VISION_PERSON_BOX_TOPIC` (mặc định `"robot/vision/person_boxes"`, publish khi có `target_box` và hạn chế tối đa 10 Hz)
- Produces:
  - `process_vision_step(...) -> dict`: tách 1 bước xử lý trong vòng lặp thành hàm có thể test đơn vị độc lập (nhận `frame`, `metadata`, `now`, `gating`, `tracker`, `fer_detector`, `fusion`, `smoother`, `gaze_processor`, `gesture_detector`, `state`), trả về dict kết quả bước (`gated_idle: bool`, `should_publish_detection: bool`, `payload: Optional[dict]`, `person_box_payload: Optional[dict]`, `decision: GatingDecision`).
  - Trong `run()`:
    - Khi `gated_idle == True`:
      - KHÔNG gọi `tracker.track(...)` (MediaPipe), KHÔNG gọi `fer_detector` (CNN), KHÔNG gọi `SFace` feature extraction.
      - Nếu vừa chuyển từ `last_face_seen == True` sang idle hoặc đã quá `VISION_IDLE_MQTT_INTERVAL` (`1.0s`): tạo missing-face payload chuẩn (gồm `empty_payload()`, `vision_epoch`, `identity_status`, `face_ids` từ `tracker.identity.identify([], now)`, `gaze_updated` từ `gaze_processor.missing(now)`, reset `smoother` và `tracker.target_selector.reset()`), publish lên `robot/vision/detections`.
      - Sleep `VISION_IDLE_SLEEP_SECONDS` (`0.03s` khi headless) để giải phóng CPU Pi 5.
    - Cập nhật log `[Vision PERF]` mỗi 5 giây hiển thị rõ cả NPU & CPU:
      `[Vision PERF] npu={npu_frame_count / elapsed:.1f} FPS, tracking={frame_count / elapsed:.1f} FPS, cnn={cnn_count / elapsed:.1f} FPS, tta={tta_count / elapsed:.1f}/s, gate={decision.reason}`

- [ ] **Step 1: Viết unit test vòng lặp Gating trong `Computer_vision_1/tests/test_emotion_detection_gating_loop.py`**

Kiểm tra:
1. `test_idle_gate_skips_mediapipe_and_cnn_and_throttles_mqtt`: truyền chuỗi 10 frames rỗng qua `process_vision_step` trong 1.5 giây -> `tracker.track` được gọi `0` lần, `fer_detector.detect_emotions` được gọi `0` lần, MQTT chỉ emit ở frame đầu và sau mốc `1.0s` với đầy đủ các khóa `face_detected == False`, `vision_epoch`, `identity_status`, `face_ids`, `gaze_updated`.
2. `test_engaged_gate_wakes_mediapipe_and_resets_cleanly_on_exit`: khi metadata có person đủ lớn và vượt dwell time -> `tracker.track` được gọi, trả về payload `face_detected == True`; khi người rời đi và hết `hold_seconds` -> ngay lập tức emit 1 gói `face_detected == False`, gọi `smoother.reset()` và `tracker.target_selector.reset()`, rồi quay về chế độ ngủ.
3. `test_robot_moving_emits_person_box_without_running_mediapipe`: khi `gating.set_robot_moving(True)` và có person box -> `tracker.track` gọi `0` lần, `gated_idle == True`, nhưng `person_box_payload` có tọa độ `target_box` và `reason == "suppressed_by_robot_movement"`.

- [ ] **Step 2: Chạy pytest xác nhận RED (test FAIL)**

Run: `PYTHONPATH="Computer_vision_1" ./Computer_vision_1/.venv/bin/pytest -p no:launch_testing Computer_vision_1/tests/test_emotion_detection_gating_loop.py -v`
Expected: FAIL vì `process_vision_step` chưa tồn tại.

- [ ] **Step 3: Triển khai `process_vision_step`, MQTT navigation hook và cập nhật `run()` trong `Computer_vision_1/emotion_detection.py`**

Giữ nguyên 100% logic tính toán cảm xúc, TTA, Gated Fusion 70/30, Gaze và Gesture khi `decision.is_active == True`. Đăng ký callback `on_message` trên MQTT client cho `VISION_NAV_MOVING_TOPIC` gọi `parse_navigation_moving_payload` -> `gating.set_robot_moving(...)` an toàn trong `try...except`.

- [ ] **Step 4: Chạy pytest xác nhận GREEN**

Run: `PYTHONPATH="Computer_vision_1" ./Computer_vision_1/.venv/bin/pytest -p no:launch_testing Computer_vision_1/tests/ -v`
Expected: PASS

- [ ] **Step 5: Commit Task 3**

```bash
git add Computer_vision_1/emotion_detection.py Computer_vision_1/tests/test_emotion_detection_gating_loop.py
git commit -m "feat(vision): wire IMX500 hierarchical gating into main detection loop"
```

---

### Task 4: Kiểm thử Smoke Local & Triển khai Thực nghiệm Camera Thật trên Raspberry Pi 5 (`192.168.1.121`)

**Files:**
- Create: `tools/test_imx500_gating_smoke.py`
- Create: `docs/IMX500_HIERARCHICAL_GATING_BENCHMARK.md`

**Interfaces:**
- Consumes:
  - Code từ Tasks 1–3
  - SSH tới Raspberry Pi 5 thật: `ssh -i ~/.ssh/adam_pi5_ed25519 pi5@192.168.1.121` (thư mục `/home/pi5/Computer_vision_1`, service `adam-vision.service`).
- Produces:
  - `tools/test_imx500_gating_smoke.py`:
    - Chế độ `--mode synthetic` (mặc định trên Laptop): chạy kịch bản 3 pha (Idle -> Engaged -> Exit) xác minh số lần gọi MediaPipe/CNN và payload JSON hợp lệ.
    - Chế độ `--mode hardware` (chạy trên Pi 5 với camera thật khi tạm dừng `adam-vision.service`): mở `PiCameraStream()` với IMX500 NPU thật, đọc N khung hình vật lý (`--frames 60`), kiểm tra `camera.npu_active == True`, xác minh nhận được `CnnOutputTensor` từ chip IMX500 (`raw_has_tensor == True`), ghi nhận thời gian xử lý NPU (`cnn_kpi_ms` DNN/DSP runtime trực tiếp từ silicon IMX500), đo % CPU tiến trình và kiểm tra payload đầu ra.
  - `docs/IMX500_HIERARCHICAL_GATING_BENCHMARK.md`: Báo cáo kỹ thuật ghi lại số liệu thực tế đo trực tiếp trên Raspberry Pi 5 (`192.168.1.121`) trước và sau khi bật IMX500 NPU Gating (FPS, DNN/DSP ms trên cảm biến IMX500, % CPU Pi 5, trạng thái `adam-vision.service`, MQTT `robot/vision/detections`).

- [ ] **Step 1: Viết `tools/test_imx500_gating_smoke.py` hỗ trợ cả `--mode synthetic` và `--mode hardware`**

Đảm bảo script in báo cáo JSON + tóm tắt rõ ràng và trả exit code `0` khi mọi kiểm tra đạt, khác `0` nếu `npu_active` thất bại ở chế độ `--mode hardware`.

- [ ] **Step 2: Chạy smoke test `--mode synthetic` trên Laptop**

Run: `PYTHONPATH="Computer_vision_1" ./Computer_vision_1/.venv/bin/python tools/test_imx500_gating_smoke.py --mode synthetic`
Expected: PASS với xác nhận MediaPipe = 0 lần ở pha Idle/Exit và chỉ kích hoạt ở pha Engaged.

- [ ] **Step 3: Triển khai lên Pi 5 (`192.168.1.121`) và đo kiểm phần cứng Camera IMX500 thực tế (KHÔNG đụng `robot_backend` hay `audio-service`)**

1. Ghi nhận baseline CPU & log hiện tại của `adam-vision.service` trên `192.168.1.121`.
2. Backup `/home/pi5/Computer_vision_1/emotion_detection.py` -> `emotion_detection.py.bak_pre_imx500` trên Pi 5.
3. Copy `imx500_gating.py`, `emotion_detection.py`, các file test mới và `test_imx500_gating_smoke.py` lên `/home/pi5/Computer_vision_1/`.
4. Chạy `pytest` ngay trên môi trường ảo của Pi 5 (`/home/pi5/Computer_vision_1/.venv/bin/pytest`).
5. Tạm dừng `adam-vision.service` (`sudo systemctl stop adam-vision.service`), chạy `test_imx500_gating_smoke.py --mode hardware --frames 90` trực tiếp với cảm biến IMX500 vật lý để thu thập bằng chứng `npu_active=True`, `raw_has_tensor=True`, `cnn_kpi_ms` (DNN/DSP runtime trên chip IMX500) và % CPU.
6. Khởi động lại `adam-vision.service` (`sudo systemctl start adam-vision.service`), kiểm tra `systemctl is-active adam-vision.service`, đọc log `journalctl -u adam-vision.service` và bắt gói tin thực trên `mosquitto_sub -t 'robot/vision/#' -C 5 -W 8` trên Pi 5 (tuyệt đối không can thiệp `audio-service` hay `robot_backend`).

- [ ] **Step 4: Ghi báo cáo kết quả thực nghiệm thật vào `docs/IMX500_HIERARCHICAL_GATING_BENCHMARK.md`**

Lưu toàn bộ số liệu đo thật từ Pi 5 (`192.168.1.121`) vào tài liệu báo cáo.

- [ ] **Step 5: Commit Task 4**

```bash
git add tools/test_imx500_gating_smoke.py docs/IMX500_HIERARCHICAL_GATING_BENCHMARK.md
git commit -m "test(vision): verify IMX500 NPU gating on Pi 5 hardware and record benchmark"
```
