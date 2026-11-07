# Báo Cáo Thực Nghiệm & Benchmark: Sony IMX500 NPU Hierarchical Vision Gating trên Raspberry Pi 5

- **Ngày thực nghiệm:** `2026-11-02` (`22:17 – 22:31 +07:00`)
- **Thiết bị mục tiêu:** Raspberry Pi 5 (`pi5@192.168.1.121`) — Broadcom BCM2712 (4x Cortex-A76), `Linux pi5 6.18.39+rpt-rpi-2712 #1 SMP PREEMPT aarch64`
- **Cảm biến & NPU vật lý:** Sony IMX500 Intelligent Vision Sensor (`/base/axi/pcie@1000120000/rp1/i2c@88000/imx500@1a`, `libcamera v0.7.2+rpt20260817`, `libpisp v1.7.0`)
- **Firmware NPU trên cảm biến:** `/usr/share/imx500-models/imx500_network_ssd_mobilenetv2_fpnlite_320x320_pp.rpk` (`3,965,824` bytes, cấu hình `/usr/share/rpi-camera-assets/imx500_mobilenet_ssd.json`)
- **Phạm vi an toàn:** Chỉ kiểm định phân hệ thị giác (`PiCameraStream`, `IMX500`, `adam-vision.service`, `mosquitto_sub` thụ động trên `robot/vision/#`). Tuyệt đối **không** tác động tới `audio-service` hay `robot_backend`.

---

## 1. Tổng Quan So Sánh BEFORE vs AFTER trên `adam-vision.service`

Phép đo CPU tiến trình sử dụng bộ đếm hạt nhân `/proc/<MainPID>/stat` (`utime + stime` chia cho `SC_CLK_TCK` trong cửa sổ đúng `10.000s` monotonic wall-clock):

| Chỉ số đo thực tế trên Pi 5 (`192.168.1.121`) | BEFORE (Chưa có IMX500 Gating) | AFTER — Gated-Idle (Không có người gần) | AFTER — Active Engaged (`DWELL=0.50s` mặc định, có người gần) |
|---|---:|---:|---:|
| Thời điểm đo | `22:17:49+07:00` | `22:20:35+07:00` | `22:31:01+07:00` |
| `adam-vision.service` `MainPID` | `1691` | `2802` | `17593` |
| Thời gian CPU tiêu thụ trong `10.000s` | `5.590 s` | `0.450 s` (**-91.95%**) | `1.600 s` (**-71.38%** khi chưa có mặt chính diện) |
| **% CPU tiến trình (quy chiếu 1 nhân A76)** | **55.90%** (`ps`: `54.9%`) | **4.50%** | **16.00%** |
| **% CPU toàn hệ thống (4 nhân BCM2712)** | **13.97%** | **1.12%** | **4.00%** |
| Bộ nhớ RSS (`ps rss`) | `822,928 KB` (~803.6 MB) | `786,576 KB` (~768.1 MB) | `789,840 KB` (~771.3 MB) |
| Nhiệt độ SoC (`vcgencmd measure_temp`) | `59.3°C` | `57.1°C` | `57.1°C` |
| Tần suất MediaPipe `FaceLandmarker` | `12.0 FPS` (chạy mù liên tục) | `0.0 FPS` (ngủ đông hoàn toàn) | `12.0 FPS` (chỉ bật khi `target_engaged` / `holding_target`) |
| Tần suất CNN FER2013 + TTA | `5.9 – 6.1 FPS` (`tta 0.0 – 3.9/s`) | `0.0 FPS` | `0.0 FPS` (khi chưa có mặt chính diện) / `~6 FPS` (khi thấy mặt) |
| Trạng thái `audio-service` & `mosquitto` | `active` / `active` | `active` / `active` | `active` / `active` |

---

## 2. Số Liệu Phần Cứng Trực Tiếp từ Silicon Sony IMX500 (`--mode hardware --frames 90`)

Công cụ `tools/test_imx500_gating_smoke.py --mode hardware --frames 90` được thực thi trực tiếp trên Pi 5 với cảm biến IMX500 vật lý (`RGB888 640x480`, RAW `2028x1520-SRGGB10_1X10`):

### 2.1. Thông số Silicon NPU IMX500 (`MobileNetSSD v2 FPNLite 320x320`)
- **`camera.npu_active`:** `true`
- **Kích thước đầu vào NPU (`imx500.get_input_size()`):** `[320, 320]`
- **Cấu trúc `CnnOutputTensor` thực tế trả về từ chip IMX500:**
  - Tensor 0 (Boxes): `[1, 100, 4]`
  - Tensor 1 (Scores): `[1, 100]`
  - Tensor 2 (Classes): `[1, 100]`
  - Tensor 3 (Num detections): `[1, 1]`
- **Thời gian nạp firmware `.rpk` (3.97 MB qua SPI vào DSP IMX500):**
  - Lần khởi tạo lạnh đầu tiên sau khi bật IMX500: `warmup.wall_seconds = 10.805 s` (`init_wall_seconds = 0.409 s`)
  - Các lần khởi tạo ấm kế tiếp khi SRAM IMX500 đã lưu mạng: `warmup.wall_seconds = 3.058 – 3.059 s` (`init_wall_seconds = 0.395 – 0.406 s`)
- **Độ trễ suy luận phần cứng ngay trên cảm biến (`cnn_kpi_ms` từ `IMX500.get_kpi_info`):**

| Phiên đo (90 khung hình ISP / phiên) | Số mẫu KPI hợp lệ | `dnn_runtime_ms` (Mean / Min / Max) | `dsp_runtime_ms` (Mean / Min / Max) | Tổng thời gian NPU trên cảm biến |
|---|---:|---:|---:|---:|
| **Cold Load Run** (`90` frames) | `45 / 90` | `13.561` / `13.057` / `14.050 ms` | `12.361` / `12.358` / `12.368 ms` | `~25.922 ms` |
| **Gated-Idle Run** (`MIN_BOX_RATIO=0.99`) | `45 / 90` | `13.558` / `13.067` / `14.031 ms` | `12.361` / `12.358` / `12.366 ms` | `~25.919 ms` |
| **Default-Dwell Verified Run** (`DWELL=0.50s` chuẩn) | `45 / 90` | `13.544` / `13.047` / `14.039 ms` | `12.361` / `12.358` / `12.366 ms` | `~25.905 ms` |

> [!NOTE]
> Với tổng thời gian xử lý `DNN (~13.55 ms) + DSP (~12.36 ms) ≈ 25.91 ms` ngay trên chip IMX500, pipeline `libcamera/pisp` đính kèm `CnnOutputTensor` ở nhịp **1:2 khung hình ISP** (`45 / 90` khung hình mang tensor, `post_warmup_tensor_ratio = 0.5056`). `IMX500GatingController.evaluate()` bảo toàn bộ đếm `_dwell_started_at` và trạng thái `holding_target` qua các khung hình ISP xen kẽ (`raw_has_tensor == False`), đồng thời xóa ngay lập tức nếu một khung hình tensor thực (`raw_has_tensor == True`) xác nhận không còn người hợp lệ.

### 2.2. Hiệu năng CPU Tiến Trình (`resource.getrusage(RUSAGE_SELF)`) trên Phần Cứng Thật

| Chế độ vận hành thực tế (90 frames) | Phân bổ trạng thái cổng (`gating_reasons`) | Wall FPS | MediaPipe Calls | `mean_vision_step_ms` | CPU User + Sys (`s`) | **Process CPU %** |
|---|---|---:|---:|---:|---:|---:|
| **Gated-Idle** (Không có người đủ gần) | `no_target: 45`, `target_too_far: 45` | `11.96 FPS` | `0` / `90` | `0.040 ms` | `0.2821 s` / `7.5269 s` | **3.75%** |
| **Default Production (`DWELL=0.50s`, có người gần)** | `no_target: 1`, `waiting_dwell_time: 8`, `target_engaged: 41`, `holding_target: 40` | `11.99 FPS` | `81` / `90` | `5.531 ms` | `0.9752 s` / `7.5082 s` | **12.99%** |

*Các đối tượng thực tế trong phòng được NPU IMX500 phát hiện trực tiếp trên cảm biến trong phiên chuẩn (`208` detections / `45` tensor frames): `person` (`108`, max conf `0.7305`, `box=[280, 19, 353, 454]`), `bottle` (`47`), `chair` (`46`), `suitcase` (`6`), `skateboard` (`1`).*

---

## 3. Bằng Chứng Log Hệ Thống & Gói Tin MQTT Thực Tế

### 3.1. Log BEFORE (`adam-vision.service`, `MainPID=1691` — chưa có gating)
```text
Nov 02 22:17:47 pi5 python[1691]: [Vision PERF] tracking=12.0 FPS, cnn=5.9 FPS, tta=1.4/s
Nov 02 22:17:52 pi5 python[1691]: [Vision PERF] tracking=12.0 FPS, cnn=6.0 FPS, tta=1.4/s
Nov 02 22:17:57 pi5 python[1691]: [Vision PERF] tracking=12.0 FPS, cnn=6.1 FPS, tta=3.9/s
```

### 3.2. Log AFTER — Khi Gated-Idle (`MainPID=2802`)
```text
Nov 02 22:20:15 pi5 python[2802]: Successfully initialized camera using Picamera2 (IMX500 NPU + RGB888).
Nov 02 22:20:25 pi5 python[2802]: [Vision PERF] npu=12.0 FPS, tracking=0.0 FPS, cnn=0.0 FPS, tta=0.0/s, gate=waiting_dwell_time
Nov 02 22:20:30 pi5 python[2802]: [Vision PERF] npu=12.0 FPS, tracking=0.0 FPS, cnn=0.0 FPS, tta=0.0/s, gate=no_target
```

### 3.3. Log AFTER — Khi Có Người Đứng Gần ở Cấu Hình Mặc Định `VISION_GATING_DWELL_SECONDS=0.50` (`MainPID=17593`)
```text
Nov 02 22:30:48 pi5 python[17593]: [1:25:38.867061719] [17615]  INFO RPI pisp.cpp:1186 Registered camera /base/axi/pcie@1000120000/rp1/i2c@88000/imx500@1a to CFE device /dev/media2 and ISP device /dev/media0 using PiSP variant BCM2712_C0
Nov 02 22:30:48 pi5 python[17593]: Successfully initialized camera using Picamera2 (IMX500 NPU + RGB888).
Nov 02 22:30:48 pi5 python[17593]: [Vision MQTT] Kết nối MQTT Broker thành công!
Nov 02 22:30:48 pi5 python[17593]: Bắt đầu MediaPipe + CNN FER (7.5 CNN FPS). Nhấn ESC để thoát...
Nov 02 22:30:53 pi5 python[17593]: [Vision PERF] npu=5.1 FPS, tracking=3.4 FPS, cnn=0.0 FPS, tta=0.0/s, gate=target_engaged
Nov 02 22:30:58 pi5 python[17593]: [Vision PERF] npu=12.0 FPS, tracking=12.0 FPS, cnn=0.0 FPS, tta=0.0/s, gate=target_engaged
Nov 02 22:31:03 pi5 python[17593]: [Vision PERF] npu=12.0 FPS, tracking=12.0 FPS, cnn=0.0 FPS, tta=0.0/s, gate=target_engaged
Nov 02 22:31:08 pi5 python[17593]: [Vision PERF] npu=12.0 FPS, tracking=12.0 FPS, cnn=0.0 FPS, tta=0.0/s, gate=target_engaged
```

### 3.4. Gói tin MQTT thực tế bắt qua `mosquitto_sub -h localhost -t 'robot/vision/#'` (`MainPID=17593`)
```json
robot/vision/person_boxes {"target_box": [284, 25, 353, 443], "box_ratio": 0.509, "confidence": 0.7305, "is_active": true, "reason": "target_engaged", "captured_at_ms": 1793633471349}
robot/vision/detections {"face_detected": false, "face_x": 0.0, "face_y": 0.0, "raw_face_x": 0.0, "raw_face_y": 0.0, "face_count": 0, "gaze_updated": true, "captured_at_ms": 1793633471448, "name": "", "emotion": "neutral", "emotion_confidence": 1.0, "emotion_probabilities": {"angry": 0.0, "disgust": 0.0, "fear": 0.0, "happy": 0.0, "sad": 0.0, "surprise": 0.0, "neutral": 1.0}, "raw_emotion": "neutral", "raw_emotion_confidence": 1.0, "raw_emotion_probabilities": {"angry": 0.0, "disgust": 0.0, "fear": 0.0, "happy": 0.0, "sad": 0.0, "surprise": 0.0, "neutral": 1.0}, "face_quality": 0.0, "face_quality_ok": false, "fer_updated": false, "tta_used": false, "fusion_used": false, "fusion_agreement": false, "expression_guard_used": false, "gesture": null, "gesture_seq": null, "mouth_action_features": {}, "vision_epoch": "c56b13ab7b234fd7a94e8d8f65b3ce6a", "identity_status": "ok", "face_ids": []}
```
