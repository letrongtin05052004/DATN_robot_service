# Chương Trình Điều Khiển Hệ Thống Robot Dịch Vụ Thông Minh ADAM

> **Đồ Án Tốt Nghiệp – Khoa Cơ Khí, Trường Đại học Công nghiệp TP.HCM (IUH)**  
> **Phạm vi triển khai:** Hành lang Tầng 3 – Nhà X (IUH X03)  
> **Repository mã nguồn:** `https://github.com/letrongtin05052004/DATN_robot_service`

Kho lưu trữ này tổng hợp toàn bộ mã nguồn chương trình điều khiển, cấu hình điều hướng tự hành, hệ thống hội thoại AI, thị giác – âm thanh biên, ứng dụng giao diện người dùng và firmware nhúng của **Robot dịch vụ thông minh ADAM**.

---

## 1. Kiến Trúc Tổng Thể 4 Phân Hệ Phần Mềm

Chương trình điều khiển hệ thống được tổ chức thành **4 phân hệ độc lập** chạy trên **4 thiết bị phần cứng**, tương ứng trực tiếp với các phân hệ **① ② ③ ④** và **8 chương trình con (C1–C8)** trong thuyết minh:

| Phân hệ | Thiết bị / HĐH | Ngôn ngữ & Framework | Vai trò chính | Thư mục mã nguồn |
|---|---|---|---|---|
| **① Điều phối & giám sát trung tâm** | Laptop (RTX 3050) / Ubuntu 24.04 LTS | Python 3.12, ROS 2 Jazzy (Nav2, SLAM Toolbox), Ollama, SQLite FTS5, ChromaDB, FastAPI | Hội thoại AI (C1), điều hướng tự hành Nav2 & cầu nối ROS 2 (C2), Dashboard quản trị CDT14 & Supervisor tự phục hồi (C3) | [`robot_service/AI ADAM/`](robot_service/AI%20ADAM/)<br>[`robot_service/ROS2/`](robot_service/ROS2/)<br>[`robot_service/cdt14_dashboard/`](robot_service/cdt14_dashboard/) |
| **② Bộ điều khiển trung tâm** | Raspberry Pi 5 (4 GB) / Raspberry Pi OS | Python 3, Picamera2 + IMX500, MediaPipe, OpenCV, ALSA (I²S), PySerial, Mosquitto | Lõi điều khiển nhúng & an toàn LiDAR/Odometry (C6), thu–phát âm thanh bán song công (C5), thị giác hai tầng IMX500 + cảm xúc/danh tính (C4), giám sát sức khỏe Pi | [`robot_service/adam_spine/`](robot_service/adam_spine/)<br>[`robot_service/Audio_service/`](robot_service/Audio_service/)<br>[`robot_service/Computer_vision_1/`](robot_service/Computer_vision_1/) |
| **③ Giao diện người dùng** | Samsung Galaxy Tab A6 / Android | Dart, Flutter SDK (≥ 3.9), `CustomPainter`, WebSocket | Hiển thị khuôn mặt biểu cảm tham số hóa, đồng bộ khẩu hình miệng (lip-sync), hướng nhìn (gaze), phụ đề và tương tác chạm (C7) | [`robot_service/Adam_face_tablet/apptest/`](robot_service/Adam_face_tablet/apptest/) |
| **④ Vi điều khiển & truyền động** | ESP32 DevKit / FreeRTOS (Arduino-ESP32) | C/C++, `esp_timer`, LEDC PWM, Wire (I²C), ngắt GPIO | Điều khiển vòng kín tốc độ hai bánh PI + bù thuận (FF) + chống bão hòa tích phân, đọc encoder & MPU6050, giám sát pin 6S, CRC16 & watchdog an toàn (C8) | [`robot_service/firmware_esp32/`](robot_service/firmware_esp32/) |

### Kênh truyền thông chuẩn hóa giữa các phân hệ

| Kênh | Giao thức / Cổng | Nội dung truyền nhận | Cơ chế tin cậy & an toàn |
|---|---|---|---|
| **② ⇄ ④** | UART `230400 bps` | ② → ④: `VEL` ($\omega^*_l, \omega^*_r$) + CRC16, dừng khẩn · ④ → ②: `$T` (50 Hz: encoder, tốc độ, $g_z$, lỗi, PWM), `$B` (1 Hz: pin) | CRC16-CCITT; watchdog tại ④: **150 ms** dừng mềm, **480 ms** ngắt driver |
| **② ⇄ ①** *(tự hành)* | TCP `:9090` | ② → ①: `SCAN2` (360 tia 1°), `ODOM`, `STATE` · ① → ②: `CMD` ($\omega^*_l, \omega^*_r$), dừng khẩn / reset | Watchdog tại ②: **150 ms** giảm dần, **350 ms** cắt hẳn; mất LiDAR > **0,5 s** dừng khẩn |
| **② ⇄ ①** *(hội thoại & giám sát)* | MQTT (Broker trên ② `:1883`) | Âm thanh thu/phát & `ack`, kết quả nhận diện, pin, sức khỏe Pi | QoS 1 cho âm thanh; chống trùng theo mã gói; non-retained |
| **① nội bộ** *(AI ⇄ Nav2)* | MQTT `:1883` | Lệnh dẫn đường (`goal`, `cancel`), trạng thái (`status`, `moving`) | QoS 1 cho trạng thái; tín hiệu di chuyển có thời hạn hiệu lực (GoalLease) |
| **① ⇄ ③** | WebSocket `:8765` | ① → ③: biểu cảm, hướng nhìn, khẩu hình, phụ đề, pin · ③ → ①: `wake_up`, `stop_speaking` | Tablet tự kết nối lại sau **2 s** khi mất mạng |

---

## 2. Bản Đồ Mã Nguồn Chi Tiết (Tra Cứu Nhanh)

### Phân hệ ① – Điều phối & Giám sát trung tâm (Laptop Ubuntu)

- **Điều phối hội thoại AI & Hybrid RAG (C1)** – [`robot_service/AI ADAM/`](robot_service/AI%20ADAM/)
  - [`robot_backend.py`](robot_service/AI%20ADAM/robot_backend.py): Chương trình điều phối trung tâm (MQTT + WebSocket `:8765`, quản lý phiên, STT/TTS, lệnh dẫn đường).
  - [`src/assistant.py`](robot_service/AI%20ADAM/src/assistant.py): Bộ xử lý hội thoại Local-first LLM (Ollama `qwen2.5:3b`, dự phòng DeepSeek) kết hợp Hybrid RAG.
  - [`src/retrieval.py`](robot_service/AI%20ADAM/src/retrieval.py) & [`data/khoa_co_khi.db`](robot_service/AI%20ADAM/data/khoa_co_khi.db): Tra cứu lai SQLite FTS5 + ChromaDB (`mxbai-embed-large`) về Khoa Cơ Khí – IUH.
  - [`src/language_policy.py`](robot_service/AI%20ADAM/src/language_policy.py), [`src/tts_stream.py`](robot_service/AI%20ADAM/src/tts_stream.py), [`src/ws_server.py`](robot_service/AI%20ADAM/src/ws_server.py): Kiểm soát ngôn ngữ, tổng hợp giọng nói `edge-tts` kèm mốc thời gian từ và máy chủ WebSocket gửi sang Tablet.

- **Tự hành ROS 2 Jazzy, SLAM & Nav2 (C2)** – [`robot_service/ROS2/`](robot_service/ROS2/)
  - [`scripts/adam_spine_bridge.py`](robot_service/ROS2/scripts/adam_spine_bridge.py): Cầu nối TCP `:9090` ⇄ ROS 2 (`/scan`, `/odom`, `/cmd_vel`, TF `odom → base_footprint`).
  - [`scripts/adam_nav_bridge.py`](robot_service/ROS2/scripts/adam_nav_bridge.py) & [`scripts/adam_nav_bridge_core.py`](robot_service/ROS2/scripts/adam_nav_bridge_core.py): Cầu nối MQTT ⇄ Nav2 Action (`NavigateToPose`), cách ly hoàn toàn AI với `/cmd_vel`.
  - [`src/adam_description/`](robot_service/ROS2/src/adam_description/): Mô hình URDF/Xacro & lưới 3D của robot ADAM.
  - [`src/adam_bringup/launch/real_navigation.launch.py`](robot_service/ROS2/src/adam_bringup/launch/real_navigation.launch.py) & [`real_slam.launch.py`](robot_service/ROS2/src/adam_bringup/launch/real_slam.launch.py): Launch file chạy điều hướng & lập bản đồ trên robot thật.
  - [`src/adam_bringup/config/real/nav2_real_params.yaml`](robot_service/ROS2/src/adam_bringup/config/real/nav2_real_params.yaml): Tham số cấu hình Nav2 (AMCL, SmacPlanner2D, RegulatedPurePursuit, VelocitySmoother, CollisionMonitor).
  - [`maps/`](robot_service/ROS2/maps/): Bản đồ tầng 3 tòa X (`floor_x3_map.pgm/.yaml`, vùng cấm `floor_x3_keepout.*`, 15 điểm đến `floor_x3_waypoints.yaml`).

- **Dashboard quản trị & Supervisor tự phục hồi (C3)** – [`robot_service/cdt14_dashboard/`](robot_service/cdt14_dashboard/)
  - [`app.py`](robot_service/cdt14_dashboard/app.py), [`ros_node.py`](robot_service/cdt14_dashboard/ros_node.py), [`hybrid_goto.py`](robot_service/cdt14_dashboard/hybrid_goto.py), [`safety.py`](robot_service/cdt14_dashboard/safety.py): Web Dashboard (FastAPI + uvicorn `:8080`) giám sát bản đồ, pin, lái tay AUTO/MANUAL có watchdog và dừng khẩn.
  - [`supervisor/recovery_coordinator.py`](robot_service/cdt14_dashboard/supervisor/recovery_coordinator.py) & [`supervisor/runtime.py`](robot_service/cdt14_dashboard/supervisor/runtime.py): Dịch vụ `adam-supervisor` giám sát và tự phục hồi khi kẹt/mất định vị.

### Phân hệ ② – Bộ điều khiển trung tâm (Raspberry Pi 5)

- **Lõi điều khiển nhúng & Sức khỏe Pi (C6, C3)** – [`robot_service/adam_spine/`](robot_service/adam_spine/)
  - [`adam_spine.py`](robot_service/adam_spine/adam_spine.py): Giao tiếp UART với ESP32 (`VEL + CRC16`, `$T`, `$B`), đọc RPLIDAR A1M8 (360 tia 1°), tính odometry ghép encoder + $g_z$, mở TCP `:9090` và thực thi bảo vệ vật cản/watchdog cục bộ.
  - [`pi_health_publisher.py`](robot_service/adam_spine/pi_health_publisher.py) & [`self_healing_pi.py`](robot_service/adam_spine/self_healing_pi.py): Giám sát CPU/nhiệt độ/nguồn Pi và tự khôi phục kết nối thiết bị khi an toàn.

- **Thu – phát âm thanh bán song công (C5)** – [`robot_service/Audio_service/`](robot_service/Audio_service/)
  - [`main.py`](robot_service/Audio_service/main.py): Thu âm micro I²S (`INMP441`) kèm VAD, phát loa I²S (`MAX98357A`) theo hàng đợi có `ack`, khóa micro khi loa đang phát (bán song công).

- **Thị giác máy tính hai tầng IMX500 (C4)** – [`robot_service/Computer_vision_1/`](robot_service/Computer_vision_1/)
  - [`emotion_detection.py`](robot_service/Computer_vision_1/emotion_detection.py): Tầng 1 chạy SSD MobileNetV2 trên NPU Sony IMX500 để đóng/mở cổng phát hiện người; Tầng 2 chạy MediaPipe + nhận diện danh tính + phân loại cảm xúc + hướng nhìn trên CPU Pi.

### Phân hệ ③ – Giao diện người dùng (Tablet Android)

- **Ứng dụng khuôn mặt biểu cảm Flutter (C7)** – [`robot_service/Adam_face_tablet/apptest/`](robot_service/Adam_face_tablet/apptest/)
  - [`lib/main.dart`](robot_service/Adam_face_tablet/apptest/lib/main.dart): Entrypoint ứng dụng Android.
  - [`lib/adam/`](robot_service/Adam_face_tablet/apptest/lib/adam/), [`lib/widgets/`](robot_service/Adam_face_tablet/apptest/lib/widgets/), [`lib/services/`](robot_service/Adam_face_tablet/apptest/lib/services/): Vẽ khuôn mặt tham số hóa bằng `CustomPainter`, quản lý kết nối WebSocket tự động nối lại sau 2 s và đồng bộ khẩu hình/phụ đề.

### Phân hệ ④ – Vi điều khiển & Truyền động (ESP32)

- **Firmware điều khiển động cơ & an toàn phần cứng (C8)** – [`robot_service/firmware_esp32/`](robot_service/firmware_esp32/)
  - [`esp32_dual_motor_firmware.ino`](robot_service/firmware_esp32/esp32_dual_motor_firmware.ino) & [`dual_v2_core.h`](robot_service/firmware_esp32/dual_v2_core.h): Chương trình chính trên FreeRTOS, đọc ngắt encoder 16 trạng thái, watchdog 2 mức (150 ms / 480 ms) và xuất PWM LEDC.
  - [`pi_aw_controller.h`](robot_service/firmware_esp32/pi_aw_controller.h) & [`decel_tail_shaper.h`](robot_service/firmware_esp32/decel_tail_shaper.h): Bộ điều khiển tốc độ vòng kín PI + bù thuận (FF) + chống bão hòa tích phân (gain scheduling 2 dải tốc độ) và giới hạn gia tốc/độ giật.
  - [`mpu6050_task.h`](robot_service/firmware_esp32/mpu6050_task.h), [`battery_estimator.h`](robot_service/firmware_esp32/battery_estimator.h), [`charge_detector.h`](robot_service/firmware_esp32/charge_detector.h), [`nav_protocol.h`](robot_service/firmware_esp32/nav_protocol.h): Đọc IMU MPU6050 (100 Hz), ước lượng dung lượng pin 6S Li-ion và giao thức khung UART + CRC16-CCITT.

### Hồ sơ kỹ thuật, sơ đồ & kiểm thử nghiệm thu

- [`urdf_adam/`](urdf_adam/): Hồ sơ cơ khí CAD/STL/URDF gốc của robot ADAM.
- [`docs/`](docs/): Sơ đồ kiến trúc phần mềm, lưu đồ giải thuật (`.drawio`), biên bản và minh chứng nghiệm thu hệ thống ([`docs/acceptance/`](docs/acceptance/)).
- [`BAN_GIAO_GITHUB.md`](BAN_GIAO_GITHUB.md): Hướng dẫn chi tiết cài đặt môi trường và khôi phục hệ thống từ đầu trên Ubuntu 24.04 LTS.

---

## 3. Khởi Chạy Nhanh (Tóm Tắt)

1. **ESP32 (④):** Mở [`robot_service/firmware_esp32/`](robot_service/firmware_esp32/) bằng PlatformIO hoặc Arduino IDE 2 và nạp vào ESP32 DevKit.
2. **Raspberry Pi 5 (②):** Khởi chạy Mosquitto (`:1883`) và các dịch vụ `adam_spine.py`, `Audio_service/main.py`, `Computer_vision_1/emotion_detection.py`, `pi_health_publisher.py`.
3. **Laptop Ubuntu 24.04 (①):**
   - Biên dịch ROS 2 Jazzy: `cd robot_service/ROS2 && colcon build --symlink-install`
   - Khởi chạy các dịch vụ nền: `adam-base`, `adam-nav2`, `adam-ai` (hoặc `./robot_service/start_backend.sh`), `adam-supervisor` và Dashboard CDT14 (`./robot_service/cdt14_dashboard/run_gateway.sh`).
4. **Tablet Android (③):** Cài đặt ứng dụng từ [`robot_service/Adam_face_tablet/apptest/`](robot_service/Adam_face_tablet/apptest/) và kết nối tới `ws://<IP-Laptop>:8765`.

> **Lưu ý bảo mật:** Các tệp chứa khóa API, cấu hình cục bộ (`.env`, `cdt14.toml`), môi trường ảo Python (`.venv/`), sản phẩm biên dịch (`build/`, `install/`) và tệp dữ liệu lớn (`.mcap`, `.mp4`, `vector_db/`) đã được loại trừ khỏi repository qua `.gitignore`. Xem chi tiết cách tái tạo trong [`BAN_GIAO_GITHUB.md`](BAN_GIAO_GITHUB.md).
