# Triển khai Kiến trúc Benchmark Xử lý ảnh 3 Tầng (3-Tier CV Benchmark) cho Robot ADAM

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Xây dựng bộ công cụ đo đạc kiểm chuẩn 3 tầng (3-Tier CV Benchmark Suite) đạt tính lặp lại 100% (Repeatable) và phản ánh trung thực hiệu năng thời gian thực (Microsecond Telemetry, Jitter, Resource, Noise Robustness) của pipeline thị giác Robot ADAM trên Raspberry Pi 5 + Sony IMX500.

**Architecture:** 
- **Tầng 1 (T1 - Offline Accuracy & Robustness):** Đánh giá độ chính xác & kiểm tra độ suy giảm hiệu năng trước các biến thể nhiễu môi trường (ImageNet-C: Motion Blur, Low Light, Brightness, Gaussian Noise) cho FER, Gated Blendshape Fusion và SFace.
- **Tầng 2 (T2 - Record-Replay Backbone & Microsecond Telemetry):** Trừu tượng hóa `FrameSource` (`LiveCameraSource`, `ReplayFrameSource`) giữ nguyên 100% luồng xử lý thực tế; tích hợp `VisionTelemetryRecorder` đo đạc micro-giây từng chặng ($\Delta t_{\text{Gating}} \to \Delta t_{\text{Landmark}} \to \Delta t_{\text{SFace}} \to \Delta t_{\text{FER}} \to \Delta t_{\text{Fusion}} \to \Delta t_{\text{Gaze}} \to \Delta t_{\text{Gesture}} \to \Delta t_{\text{MQTT}}$), đo Jitter, FPS 1% Low, và tài nguyên Pi 5 (CPU per-core, RAM RSS, Nhiệt độ SoC, Throttling) qua 3 chế độ tải.
- **Tầng 3 (T3 - In-the-loop Optical & Hardware Gating):** Đo độ trễ quang học photon-to-MQTT và kiểm chứng cơ chế IMX500 Motion Gating hạ tải CPU khi robot di chuyển.

**Tech Stack:** Python 3.12, MediaPipe Tasks Vision, OpenCV (SFace ONNX), TensorFlow Lite (FER), Picamera2 / Sony IMX500, NumPy, pytest, psutil.

**Spec:** Kế hoạch thực nghiệm Đồ án Tốt nghiệp Kỹ sư IUH Khoa Cơ khí (ADAM Service Robot).

---

## Global Constraints

- Không sửa đổi làm phá vỡ logic nghiệp vụ hiện hữu của `process_vision_step(...)` hay các topic MQTT `robot/vision/detections`, `robot/vision/person_boxes`.
- `LiveCameraSource` phải tương thích ngược hoàn toàn với `PiCameraStream` (tất cả 43 test hiện hữu tiếp tục PASS 100%).
- Bộ đo thời gian phải dùng `time.perf_counter_ns()` hoặc `time.perf_counter()`, overhead đo lường $\le 0.1\ \mu\text{s}$ trên mỗi frame, không gây nghẽn I/O (zero-blocking telemetry accumulation).
- Môi trường chạy test chuẩn: `env -u PYTHONPATH -u AMENT_PREFIX_PATH robot_service/Computer_vision_1/.venv/bin/python -m pytest robot_service/Computer_vision_1/tests/`.

---

## Review Focus

1. **Replay Timing Skew:** Chế độ `realtime_mode=True` trong `ReplayFrameSource` phải đồng bộ với đồng hồ monotonic để tránh hiện tượng dồn frame hoặc phát quá tốc độ.
2. **Missing IMX500 Metadata Simulation:** `ReplayFrameSource` khi chạy không có file `.jsonl` metadata phải sinh metadata giả lập an toàn (`npu_active=False` hoặc `post_process_results=[]`) để pipeline không văng exception.
3. **Telemetry Memory Leak:** Việc ghi nhận mảng đo hàng nghìn frame không được dùng phép nối list động gây phân mảnh heap; cần pre-allocate hoặc ghi streaming định kỳ.
4. **Thermal Monitor Safety:** Lệnh đọc nhiệt độ và throttle Pi 5 (`vcgencmd` hoặc `/sys/class/thermal`) phải có cơ chế fallback mềm (graceful degradation) khi chạy trên môi trường giả lập/laptop x86 mà không có phần cứng Pi.
5. **Noise Ingestion Non-destructive:** Việc tạo ảnh nhiễu (ImageNet-C corruptions) chỉ áp dụng trên bản sao ma trận frame tạm thời trong benchmark T1, tuyệt đối không ghi đè dữ liệu gốc.

---

### Task 1: Module `FrameSource` Trừu tượng (`frame_source.py`)

**Files:**
- Create: `robot_service/Computer_vision_1/frame_source.py`
- Test: `robot_service/Computer_vision_1/tests/test_frame_source.py`

**Interfaces:**
- Produces: 
  - `class FrameSource(ABC)`
  - `class LiveCameraSource(FrameSource)` (tách hoặc bọc `PiCameraStream`)
  - `class ReplayFrameSource(FrameSource)`
- Consumes: OpenCV `cv2.VideoCapture`, `picamera2` (optional).

- [ ] **Step 1: Viết test cho `FrameSource` & `ReplayFrameSource`**
  Tạo test đọc video giả lập (tạo mảng numpy thành video ngắn qua `cv2.VideoWriter`) và file metadata JSONL; kiểm tra đọc tuần tự frame, hết video, lặp lại video, và lấy metadata.
- [ ] **Step 2: Chạy test kiểm tra FAIL**
  Chạy: `env -u PYTHONPATH -u AMENT_PREFIX_PATH robot_service/Computer_vision_1/.venv/bin/python -m pytest robot_service/Computer_vision_1/tests/test_frame_source.py`
- [ ] **Step 3: Triển khai `frame_source.py`**
  Định nghĩa `FrameSource`, `ReplayFrameSource` (hỗ trợ `realtime_mode`, `loop`, đọc metadata kèm timestamp), và `LiveCameraSource`.
- [ ] **Step 4: Chạy test kiểm tra PASS**
  Chạy lại pytest đảm bảo tất cả test trong `test_frame_source.py` pass.
- [ ] **Step 5: Commit**
  `git add robot_service/Computer_vision_1/frame_source.py robot_service/Computer_vision_1/tests/test_frame_source.py`
  `git commit -m "feat(vision): add FrameSource abstraction and ReplayFrameSource for repeatable benchmark"`

---

### Task 2: Bộ đo Microsecond Telemetry & Giám sát Phần cứng Pi 5 (`vision_telemetry.py`)

**Files:**
- Create: `robot_service/Computer_vision_1/vision_telemetry.py`
- Test: `robot_service/Computer_vision_1/tests/test_vision_telemetry.py`

**Interfaces:**
- Produces:
  - `class LatencyBreakdown(NamedTuple / Dataclass)`
  - `class VisionTelemetryRecorder`
    - `record_step(...)`
    - `get_summary() -> dict`
    - `export_json(path: Path)`
    - `export_csv(path: Path)`
    - `get_hardware_telemetry() -> dict` (CPU per core, RAM RSS, SoC Temp, Throttled flag)

- [ ] **Step 1: Viết test cho `VisionTelemetryRecorder`**
  Kiểm tra tính toán chính xác Mean, Median, P90, P95, P99, Jitter ($\sigma$), FPS trung bình, FPS 1% Low, xuất định dạng JSON và CSV.
- [ ] **Step 2: Chạy test kiểm tra FAIL**
  Chạy: `env -u PYTHONPATH -u AMENT_PREFIX_PATH robot_service/Computer_vision_1/.venv/bin/python -m pytest robot_service/Computer_vision_1/tests/test_vision_telemetry.py`
- [ ] **Step 3: Triển khai `vision_telemetry.py`**
  Dùng `time.perf_counter_ns()`, hàm tính phân vị NumPy, thư viện `psutil`, đọc `/sys/class/thermal/thermal_zone0/temp` và gọi `vcgencmd` an toàn.
- [ ] **Step 4: Chạy test kiểm tra PASS**
  Chạy lại pytest cho `test_vision_telemetry.py`.
- [ ] **Step 5: Commit**
  `git add robot_service/Computer_vision_1/vision_telemetry.py robot_service/Computer_vision_1/tests/test_vision_telemetry.py`
  `git commit -m "feat(vision): implement microsecond telemetry and Pi 5 hardware resource recorder"`

---

### Task 3: Tích hợp `FrameSource` & Telemetry Hook vào `emotion_detection.py`

**Files:**
- Modify: `robot_service/Computer_vision_1/emotion_detection.py`
- Test: `robot_service/Computer_vision_1/tests/test_emotion_detection_gating_loop.py`
- Test: `robot_service/Computer_vision_1/tests/test_picamera_imx500_stream.py`

**Interfaces:**
- Modifies:
  - Cho phép `process_vision_step(...)` nhận tham số tùy chọn `telemetry_collector: Optional[VisionTelemetryRecorder] = None`.
  - Cho phép `run(...)` nhận tham số `camera: Optional[FrameSource] = None`, `telemetry_recorder: Optional[VisionTelemetryRecorder] = None`.
  - Giữ nguyên bí danh: `PiCameraStream = LiveCameraSource` để tương thích 100%.

- [ ] **Step 1: Viết test kiểm chứng tương thích ngược và đo thời gian từng chặng**
  Cập nhật `test_emotion_detection_gating_loop.py` để verify rằng khi truyền `telemetry_collector`, từng chặng thời gian được ghi nhận đầy đủ.
- [ ] **Step 2: Thực thi sửa đổi trong `emotion_detection.py`**
  Gắn các mốc `perf_counter_ns()` đo: gating, tracking/landmarks, SFace identity, FER, fusion, gaze, gesture, mqtt.
- [ ] **Step 3: Chạy toàn bộ test suite hiện hữu**
  Chạy: `env -u PYTHONPATH -u AMENT_PREFIX_PATH robot_service/Computer_vision_1/.venv/bin/python -m pytest robot_service/Computer_vision_1/tests/`
  Đảm bảo: Toàn bộ 43 test cũ + các test mới đều PASS 100%.
- [ ] **Step 4: Commit**
  `git add robot_service/Computer_vision_1/emotion_detection.py robot_service/Computer_vision_1/tests/`
  `git commit -m "feat(vision): integrate FrameSource and telemetry instrumentation into emotion_detection"`

---

### Task 4: Kịch bản Đánh giá Tầng 1 - Offline Accuracy & Khả năng Chịu nhiễu (`benchmarks/benchmark_t1_accuracy_noise.py`)

**Files:**
- Create: `robot_service/Computer_vision_1/benchmarks/benchmark_t1_accuracy_noise.py`
- Test: `robot_service/Computer_vision_1/tests/test_benchmark_t1.py`

**Interfaces:**
- Produces:
  - ImageNet-C corruptions: `apply_motion_blur`, `apply_brightness`, `apply_gaussian_noise`, `apply_contrast`.
  - FER evaluation on test dataset (Accuracy, Macro-F1, Confusion Matrix, Neutral Rate).
  - SFace verification curve (TAR @ FAR=1% and 0.1%).

- [ ] **Step 1: Viết test cho các hàm inject nhiễu ImageNet-C**
  Đảm bảo ảnh sau khi làm mờ, chỉnh sáng, thêm nhiễu không bị tràn ma trận hoặc biến đổi kiểu dữ liệu.
- [ ] **Step 2: Triển khai module `benchmark_t1_accuracy_noise.py`**
  Thực thi pipeline nạp dataset ảnh/nhãn, chạy inference, xuất bảng so sánh độ suy giảm F1 qua các mức độ nhiễu.
- [ ] **Step 3: Chạy test xác nhận**
  Chạy pytest cho `test_benchmark_t1.py`.
- [ ] **Step 4: Commit**
  `git add robot_service/Computer_vision_1/benchmarks/benchmark_t1_accuracy_noise.py robot_service/Computer_vision_1/tests/test_benchmark_t1.py`
  `git commit -m "feat(vision): implement Tier-1 offline accuracy and ImageNet-C noise robustness benchmark"`

---

### Task 5: Kịch bản Chạy Benchmark Tầng 2 - Record – Replay trên Pi 5 (`benchmarks/run_cv_replay_benchmark.py`)

**Files:**
- Create: `robot_service/Computer_vision_1/benchmarks/run_cv_replay_benchmark.py`
- Test: `robot_service/Computer_vision_1/tests/test_run_cv_replay_benchmark.py`

**Interfaces:**
- Produces:
  - Script CLI chạy benchmark chuẩn hóa:
    ```bash
    python run_cv_replay_benchmark.py --video sample.mp4 --metadata sample.jsonl --scenario vision_only --duration 60 --out results/
    ```
  - Hỗ trợ 3 kịch bản:
    - (a) `vision_only`: Đo pipeline đơn lẻ.
    - (b) `voice_co_run`: Giả lập tải STT/TTS chạy nền.
    - (c) `thermal_stress`: Chạy tải liên tục 15 phút, vẽ đồ thị suy giảm FPS và tăng nhiệt độ SoC.

- [ ] **Step 1: Viết test cho runner CLI**
  Dùng video giả lập 5 frame để kiểm tra kịch bản chạy sinh đúng file JSON báo cáo summary.
- [ ] **Step 2: Triển khai `run_cv_replay_benchmark.py`**
  Đọc video qua `ReplayFrameSource`, lặp qua `process_vision_step`, định kỳ ghi nhận hardware telemetry mỗi 1 giây, xuất kết quả chi tiết.
- [ ] **Step 3: Chạy test xác nhận PASS**
  Chạy pytest cho `test_run_cv_replay_benchmark.py`.
- [ ] **Step 4: Commit**
  `git add robot_service/Computer_vision_1/benchmarks/run_cv_replay_benchmark.py robot_service/Computer_vision_1/tests/test_run_cv_replay_benchmark.py`
  `git commit -m "feat(vision): implement Tier-2 record-replay benchmark runner with Pi 5 telemetry"`

---

### Task 6: Kịch bản Kiểm chứng Tầng 3 - In-the-loop Optical & Hardware Gating (`benchmarks/benchmark_t3_optical_gating.py`)

**Files:**
- Create: `robot_service/Computer_vision_1/benchmarks/benchmark_t3_optical_gating.py`
- Test: `robot_service/Computer_vision_1/tests/test_benchmark_t3.py`

**Interfaces:**
- Produces:
  - Kiểm tra độ trễ photon-to-MQTT (phát flash frame trên màn hình, nhận diện frame sáng qua camera, tính latency đến khi có MQTT event).
  - Kiểm chứng hiệu quả IMX500 Gating: Giả lập cờ `robot_moving` từ ROS2, đo mức giảm tải CPU và đo thời gian trễ khôi phục (Resume Latency).

- [ ] **Step 1: Viết test mô phỏng kiểm chứng cơ chế gating suppression và latency đo đạc**
- [ ] **Step 2: Triển khai script `benchmark_t3_optical_gating.py`**
- [ ] **Step 3: Chạy test xác nhận PASS**
- [ ] **Step 4: Commit**
  `git add robot_service/Computer_vision_1/benchmarks/benchmark_t3_optical_gating.py robot_service/Computer_vision_1/tests/test_benchmark_t3.py`
  `git commit -m "feat(vision): implement Tier-3 optical latency and IMX500 motion gating verification"`
