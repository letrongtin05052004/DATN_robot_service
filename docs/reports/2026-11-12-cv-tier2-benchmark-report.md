# TỔNG HỢP KẾT QUẢ BENCHMARK TẦNG 2 THỰC TẾ TRÊN RASPBERRY PI 5 + SONY IMX500

## 1. Bảng So sánh Hiệu năng & Tài nguyên giữa 3 Kịch bản
| Chỉ số Thực nghiệm | Kịch bản 1 (Vision Only) | Kịch bản 2 (Voice Co-run) | Kịch bản 3 (Thermal Stress) |
|---|---|---|---|
| **Tổng số frames xử lý** | 683 | 683 | 3,905 |
| **Số frames tương tác (Active)** | 674 | 674 | 3,896 |
| **Số frames không người (Idle)** | 9 | 9 | 9 |
| **FPS trung bình (Mean FPS)** | 21.97 FPS | 20.20 FPS | 21.70 FPS |
| **FPS 1% Low** | 19.37 FPS | 13.98 FPS | 19.26 FPS |
| **Độ trễ Active Pipeline (P50)** | 45.88 ms | 47.05 ms | 46.31 ms |
| **Độ trễ Active Pipeline (P90)** | 48.22 ms | 59.33 ms | 48.24 ms |
| **Độ trễ Active Pipeline (P99)** | 50.76 ms | 70.01 ms | 50.82 ms |
| **Độ trễ khi Vắng mặt (Idle P50)** | 0.066 ms (66.4 µs) | 0.072 ms (71.6 µs) | 0.066 ms (66.1 µs) |
| **Jitter độ trễ σ(Δt)** | 6.12 ms | 8.98 ms | 5.45 ms |
| **CPU Tiến trình (Mean / Max)** | 219.6% / 235.2% | 205.9% / 217.9% | 222.9% / 235.8% |
| **CPU Toàn hệ thống (Mean)** | 56.1% | 64.8% | 56.9% |
| **RAM RSS Tối đa** | 778.1 MB | 777.6 MB | 782.1 MB |
| **Nhiệt độ SoC (Mean / Max)** | 67.1°C / 70.0°C | 71.2°C / 74.3°C | 72.8°C / 76.0°C |
| **Sụt xung nhiệt (Throttled)** | KHÔNG (0x0) | KHÔNG (0x0) | KHÔNG (0x0) |

## 2. Chi tiết Độ trễ Từng Chặng (Latency Breakdown P50) - Kịch bản Cơ sở (Vision Only)
| Chặng Xử lý (Stage) | Mô hình / Thuật toán | Thiết bị Thực thi | Độ trễ P50 (ms) | Tỷ trọng (%) |
|---|---|---|---|---|
| IMX500 Motion Gating | Bounding Box & Dwell Check | Sony IMX500 On-Sensor + CPU | 0.052 ms | 0.1% |
| Face Landmarker | MediaPipe FaceLandmarker Task | CPU Multi-core (XNNPACK) | 23.445 ms | 51.1% |
| Face Identity (SFace) | SFace ONNX (112x112 alignCrop) | CPU OpenCV DNN Engine | 18.467 ms | 40.3% |
| FER Emotion CNN | FER2013 TFLite Quantized | CPU TFLite Engine | 1.677 ms | 3.7% |
| Gated Blendshape Fusion | Analytical Soft-gate Logic | CPU Python Native | 0.106 ms | 0.2% |
| Gaze Tracking | Iris Landmark Vectors | CPU Python Native | 0.018 ms | 0.0% |
| Eye Gesture Detector | State Machine Hysteresis | CPU Python Native | 0.005 ms | 0.0% |
| Phụ phí Khung hình / Chuyển tiếp | Image Decode & Memory Buffer | RAM / Linux Kernel | 2.863 ms | 6.2% |
| **TỔNG ĐỘ TRỄ ACTIVE** | **Toàn bộ Pipeline ADAM** | **Pi 5 SoC** | **45.88 ms** | **100.0%** |
