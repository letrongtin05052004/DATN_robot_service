# HỒ SƠ PHƯƠNG ÁN TOÀN DIỆN DỰ ÁN ROBOT DỊCH VỤ ADAM
## Kiến Trúc Tủy Sống Thống Nhất, Quy Trình Thực Địa & Bộ Chuẩn Benchmark Toàn Diện (Điều Hướng + AI Communication)

---

## MỤC LỤC
1. [Tổng Hợp Toàn Bộ Ngữ Cảnh & Các Quyết Định Đã Chốt](#1-tổng-hợp-toàn-bộ-ngữ-cảnh--các-quyết-định-đã-chốt)
2. [Kiến Trúc Tủy Sống Thống Nhất (Unified Spine Architecture)](#2-kiến-trúc-tủy-sống-thống-nhất-unified-spine-architecture)
3. [Quy Trình Thực Chiến Ngoài Hành Lang X03 (7 Bước Tuần Tự)](#3-quy-trình-thực-chiến-ngoài-hành-lang-x03-7-bước-tuần-tự)
   - [Bước 1: Kê bánh kiểm tra phần cứng & an toàn (Bench Test)](#bước-1-kê-bánh-kiểm-tra-phần-cứng--an-toàn-bench-test)
   - [Bước 2: Hạ sàn cân Odom (Kinematic Calibration)](#bước-2-hạ-sàn-cân-odom-kinematic-calibration)
   - [Bước 3: Quét bản đồ tĩnh 2D thực tế (Real 2D SLAM Mapping)](#bước-3-quét-bản-đồ-tĩnh-2d-thực-tế-real-2d-slam-mapping)
   - [Bước 4: Nạp bản đồ thật & hiệu chuẩn định vị AMCL](#bước-4-nạp-bản-đồ-thật--hiệu-chuẩn-định-vị-amcl)
   - [Bước 5: Dạy điểm Teachpoints 14 phòng ban & đồng bộ SQLite/YAML](#bước-5-dạy-điểm-teachpoints-14-phòng-ban--đồng-bộ-sqliteyaml)
   - [Bước 6: Chạy thử điểm - điểm tự động & phản xạ vật cản](#bước-6-chạy-thử-điểm---điểm-tự-động--phản-xạ-vật-cản)
   - [Bước 7: Chạy chuỗi tự hành Grand Tour thực địa & ghi log benchmark](#bước-7-chạy-chuỗi-tự-hành-grand-tour-thực-địa--ghi-log-benchmark)
4. [Bộ Chỉ Số Benchmark Toàn Diện Đối Chiếu Sim-to-Real](#4-bộ-chỉ-số-benchmark-toàn-diện-đối-chiếu-sim-to-real)
   - [Trụ Cột I: Benchmark Điều Hướng, Cơ Điện & Hệ Thống (Nhóm A - F)](#trụ-cột-i-benchmark-điều-hướng-cơ-điện--hệ-thống-nhóm-a---f)
   - [Trụ Cột II: Benchmark Truyền Thông & Tương Tác AI (AI Communication - Nhóm G & H)](#trụ-cột-ii-benchmark-truyền-thông--tương-tác-ai-ai-communication---nhóm-g--h)
5. [Lộ Trình Thực Thi Chi Tiết (Milestones M0 → M8)](#5-lộ-trình-thực-thi-chi-tiết-milestones-m0--m8)
6. [Cẩm Nang Hướng Dẫn Kỹ Thuật Dành Cho Bạn](#6-cẩm-nang-hướng-dẫn-kỹ-thuật-dành-cho-bạn)
   - [Sơ đồ đấu nối UART ESP32 ↔ Pi 5](#sơ-đồ-đấu-nối-uart-esp32--pi-5)
   - [Cấu hình 3 dòng Linux Pi 5](#cấu-hình-3-dòng-linux-pi-5)
   - [Tập lệnh vận hành thực tế ngoài hành lang](#tập-lệnh-vận-hành-thực-tế-ngoài-hành-lang)
7. [Quy Tắc Bảo Vệ Chống Hồi Quy (Anti-Regression Rule)](#7-quy-tắc-bảo-vệ-chống-hồi-quy-anti-regression-rule)

---

## 1. TỔNG HỢP TOÀN BỘ NGỮ CẢNH & CÁC QUYẾT ĐỊNH ĐÃ CHỐT

Sau khi khảo sát toàn bộ codebase hiện hữu, đối chiếu thực nghiệm và tổng hợp ý kiến thống nhất từ Bạn:

1. **Vị Trí Xử Lý Tính Toán (Compute Allocation):**
   - **Laptop (Trạm xử lý x86):** Chạy toàn bộ **ROS 2 Jazzy Native, Nav2 MPPI Controller, Corridor Controller, EKF, AMCL và Trung tâm AI ADAM** (Local LLM Qwen 2.5:3b trên GPU rời NVIDIA RTX 3050 4GB VRAM, SQLite `khoa_co_khi.db` + ChromaDB Vector, 3 lớp Guard).
   - **Raspberry Pi 5 (4GB RAM, Thẻ MicroSD):** Chạy Raspberry Pi OS 64-bit nguyên bản. **TUYỆT ĐỐI KHÔNG CÀI ROS 2, KHÔNG CHẠY DOCKER**. Chỉ chạy một daemon siêu nhẹ `adam_spine` (~5% CPU, <50MB RAM), phân hệ `adam-vision` (IMX500 NPU gating giảm 92% CPU), `audio-service` (mic INMP441 I2S + loa phát) và `mosquitto` MQTT broker.
2. **Bảo Vệ Thẻ Nhớ MicroSD Trên Pi 5:**
   - Mount thư mục `/tmp` lên bộ nhớ RAM (`tmpfs`, kích thước 256MB) để ghi tạm file âm thanh WAV/MP3, triệt tiêu 100% việc ghi xóa liên tục xuống thẻ nhớ.
   - Kích hoạt `zram` 2GB swap nén trên RAM. Giới hạn `systemd-journald` tối đa 64MB. Cấm tuyệt đối việc ghi rosbag hay persistent log xuống thẻ SD.
3. **Phần Cứng Giao Tiếp Vi Điều Khiển (ESP32):**
   - ESP32 kết nối với Pi 5 qua **Cáp USB Type-C** (hoặc Hardware UART2 GPIO 16/17 @ 460800 baud).
   - Cổng thiết bị được cố định vĩnh viễn bằng udev rule: `/dev/adam_esp32` (không bao giờ bị tráo cổng với LiDAR USB `/dev/rplidar`).
   - Firmware ESP32 v3 giữ nguyên toàn bộ giải thuật PID Anti-Windup và đọc encoder PCNT phần cứng; tích hợp chế độ nhận vận tốc bánh xe liên tục `D2_VEL`, gói telemetry rút gọn $50\text{ Hz}$ mã `T` và Watchdog ngắt khẩn cấp 200ms.
4. **An Toàn Điện & Dừng Khẩn Cấp (E-Stop 2 Tầng):**
   - **Tầng 1 (Cơ khí):** Nút E-Stop dạng nấm ngắt trực tiếp contactor DC cấp nguồn cho Driver Motor.
   - **Tầng 2 (Màn hình cảm ứng):** Nút STOP trên Tablet gửi lệnh MQTT trực tiếp tới Mosquitto Broker trên Pi 5 qua mạng nội bộ USB dây (`192.168.42.x`) với độ trễ $<1\text{ ms}$ tức thì, tuyệt đối không phụ thuộc vào đường truyền mạng ngoài.
5. **Kiến Trúc Mạng Thống Nhất: Tailscale Mesh Overlay (SIM 4G Trên Tablet):**
   - **Cụm Trên Thân Robot (Tablet + Pi 5):**
     - Tablet Android gắn **SIM 4G** (Viettel/Vina), bật **USB Tethering / Ethernet** chia sẻ mạng và cấp nguồn cho Pi 5.
     - Tablet và Pi 5 nằm chung một lớp mạng nội bộ (`192.168.42.x`).
   - **Laptop Trạm Điều Hành (Mạng Độc Lập):**
     - Laptop có thể bắt bất kỳ mạng nào (WiFi trường, WiFi nhà, phát 4G riêng...), hoàn toàn độc lập với mạng của robot.
   - **Mạng Ảo Tailscale Mesh (WireGuard P2P):**
     - Cả 3 thiết bị (Laptop, Pi 5, Tablet) cùng cài đặt và đăng nhập chung một mạng **Tailscale**, nhận dải IP tĩnh duy nhất dạng `100.x.y.z` không bao giờ thay đổi.
     - **Triệt tiêu 100% lệnh `socat` thủ công:** Ứng dụng Flutter trên Tablet kết nối trực tiếp `ws://100.LAPTOP.IP:8765` qua đường hầm Tailscale mã hóa.
     - Node ROS 2 `adam_hardware` trên Laptop kết nối tới `adam_spine` trên Pi 5 qua địa chỉ `100.PI5.IP:9090`.
     - Thoát hoàn toàn khỏi các rào cản mạng trường đại học (Captive Portal, AP Client Isolation, rớt sóng WiFi).

---

## 2. KIẾN TRÚC TỦY SỐNG THỐNG NHẤT (UNIFIED SPINE ARCHITECTURE)

Sơ đồ phân tầng và luồng dữ liệu thời gian thực giữa 4 thành phần phần cứng:

```
┌───────────────────────────────── ROBOT THỰC TẾ TRÊN SÀN ─────────────────────────────────┐
│                                                                                           │
│  [CẢM BIẾN & CƠ CẤU CHẤP HÀNH]                                                            │
│   • RPLiDAR A1M8 ───────── Cáp USB ────────┐                                              │
│   • Bo MCU ESP32 (Firmware v3) ─ Cáp USB ──┼──► Cắm vào 2 cổng USB 2.0 RASPBERRY PI 5 4GB │
│     (Udev rules cố định: /dev/rplidar và /dev/adam_esp32)  (Raspberry Pi OS 64-bit Native)│
│                                                                                           │
│  [TIẾN TRÌNH CHẠY TRÊN PI 5 4GB]                                                          │
│   ┌────────────────────────────────────────────────────────────────────────────────────┐  │
│   │ adam_spine (Daemon Tủy Sống - Ăn ~5% CPU, <50MB RAM, KHÔNG CẦN CÀI ROS)            │  │
│   │  ├─ 1. Quản lý cổng phần cứng cố định: /dev/adam_esp32 và /dev/rplidar             │  │
│   │  ├─ 2. Phản xạ an toàn cục bộ (Local Reflex): Đọc tia laser LiDAR tại chỗ,         │  │
│   │  │     tự ngắt motor nếu phát hiện vật cản trong vùng nguy hiểm (<0.20m)           │  │
│   │  │     mà không cần chờ lệnh từ Laptop.                                            │  │
│   │  ├─ 3. Watchdog nhịp tim 150ms: Tự giảm tốc về 0 nếu Laptop bị rớt gói/mất mạng.   │  │
│   │  ├─ 4. Đẩy dữ liệu lên: Scan nén + Gói T 50Hz (Xung encoder tích lũy, Gyro MPU6050)│  │
│   │  └─ 5. Nhận lệnh từ Laptop: Lệnh VEL (w_left, w_right) ──► Bắn xuống ESP32.       │  │
│   └────────────────────────────────────────────────────────────────────────────────────┘  │
│   • adam-vision.service: IMX500 NPU Gating (-92% CPU khi rảnh) + SFace + FER.             │
│   • audio-service: Thu âm INMP441 I2S + VAD + Loa phát + Đồng bộ ACK message_id.          │
│   • Mosquitto MQTT Broker: Cài đặt ngay trên Pi 5 (Port 1883).                            │
│                                                                                           │
│  [GIAO DIỆN TABLET ANDROID (Tailscale IP: 100.A.B.TABLET)]                                │
│   • Gắn SIM 4G phát mạng Ethernet / USB Tethering cho Pi 5 qua cổng USB 3.0.              │
│   • Nút STOP cảm ứng: Bắn lệnh MQTT trực tiếp vào Pi 5 qua mạng dây nội bộ (<1ms).        │
│   • Ứng dụng Flutter: Kết nối WebSocket thẳng ws://100.X.Y.LAPTOP:8765 qua Tailscale.     │
└─────────────────────────────────────────────┬─────────────────────────────────────────────┘
                                              │
              MẠNG ẢO ĐA ĐIỂM TAILSCALE MESH OVERLAY (WIREGUARD P2P QUA 4G)
              (Triệt tiêu hoàn toàn lệnh socat, IP tĩnh 100.x.y.z vĩnh viễn)
                                              │
┌─────────────────────────────────────────────┴─────────────────────────────────────────────┐
│                 LAPTOP TRẠM ĐIỀU HÀNH & TỰ HÀNH (Tailscale IP: 100.X.Y.LAPTOP)            │
│                                                                                           │
│  [HỆ THỐNG TỰ HÀNH ROS 2 JAZZY NATIVE (Ubuntu 24.04 x86)]                                 │
│   • adam_hardware (ros2_control SystemInterface nhận/gửi với adam_spine qua Zenoh).       │
│   • Định vị & Lọc trạng thái: EKF (robot_localization) + AMCL hạt hạt trên Map X03.      │
│   • Tự hành Nav2: MPPI Controller + adam_corridor_controller + Dynamic Speed Guard.       │
│   • adam_nav_bridge.py: Nhận mục tiêu từ AI Backend ➔ Ra lệnh cho Nav2 di chuyển.         │
│                                                                                           │
│  [TRUNG TÂM TRÍ TUỆ NHÂN TẠO AI ADAM]                                                     │
│   • Local LLM: Qwen 2.5:3b chạy 100% trên card rời NVIDIA RTX 3050 (4GB VRAM).            │
│   • Bộ nhớ RAG: SQLite (khoa_co_khi.db) + ChromaDB dẫn xuất (3 lớp Guard).                │
│   • STT / TTS Cloud Client + WebSocket Server 8765 kết nối Tablet.                        │
│   • RViz2: Hiển thị bản đồ hành lang, đám mây hạt AMCL, tia laser và vị trí robot.        │
└───────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. QUY TRÌNH THỰC CHIẾN NGOÀI HÀNH LANG X03 (7 BƯỚC TUẦN TỰ)

Quy trình triển khai thực tế trên hành lang Tầng 3 Nhà X (IUH X03) được thiết kế mạch lạc, tường minh theo 7 bước tuần tự:

```
Bước 1: Kê bánh (Bench Test) ──► Bước 2: Cân Odom (Thước dây 5m & UMBmark)
  └──► Bước 3: Quét Map 2D (slam_toolbox) ──► Bước 4: Nạp Map & AMCL
        └──► Bước 5: Dạy Teachpoints 14 Phòng ──► Bước 6: Chạy Thử Điểm-Điểm
              └──► Bước 7: Grand Tour Tự Động & Trích Xuất Benchmark
```

---

### Bước 1: Kê bánh kiểm tra phần cứng & an toàn (Bench Test)
- **Mục tiêu:** Kiểm tra toàn bộ cơ cấu chấp hành, giao tiếp truyền thông và phản xạ bảo vệ trước khi đặt robot xuống sàn.
- **Thực hiện:**
  1. Đặt robot lên giá kê sao cho 2 bánh dẫn động chủ động lơ lửng trên không.
  2. Bật nguồn: Kiểm tra kết nối UART2 460800 baud giữa Pi 5 và ESP32 (`/dev/adam_esp32`).
  3. Chạy script kiểm thử `fw_bench.py`:
     - Phát lệnh quay tiến $0.2\text{ m/s}$ trong $3\text{ s}$ $\rightarrow$ Quan sát bánh quay đúng chiều.
     - Phát xung đảo chiều $-0.2\text{ m/s}$ $\rightarrow$ Kiểm tra bù deadband và không bị vọt lố.
     - Kiểm tra ngắt Watchdog: Cắt kết nối bất ngờ, bộ điều khiển ESP32 phải tự động ngắt PWM sau tối đa $200\text{ ms}$.
  4. Nhấn nút E-Stop cơ khí: Kiểm tra rơ-le contactor ngắt dứt khoát nguồn động lực của motor, trong khi Pi 5 và ESP32 vẫn duy trì tín hiệu.
  5. Bật RPLiDAR A1M8: Chạy `laser_filters` để cấu hình vùng góc chết (box filter loại bỏ các tia quét trúng khung xe robot).

---

### Bước 2: Hạ sàn cân Odom (Kinematic Calibration)
- **Mục tiêu:** Triệt tiêu sai số cơ khí chế tạo (đường kính bánh, khoảng cách 2 bánh, độ trượt của sàn gạch).
- **Thực hiện:**
  1. **Hiệu chỉnh bán kính bánh xe (Chạy thẳng $5\text{ m}$):**
     - Dán vạch mốc trên sàn gạch hành lang X03, kéo thước dây chuẩn dài $5.000\text{ m}$.
     - Đặt robot tại vạch xuất phát, phát lệnh chạy thẳng quãng đường $5\text{ m}$.
     - Đọc quãng đường thực tế đo bằng thước dây $D_{\text{thực}}$ và quãng đường Odom báo cáo $D_{\text{odom}}$.
     - Cập nhật hệ số hiệu chỉnh: 
       $$\text{wheel\_radius\_multiplier} = \frac{D_{\text{thực}}}{D_{\text{odom}}}$$
  2. **Hiệu chỉnh khoảng cách trục bánh (Xoay tại chỗ 10 vòng):**
     - Đặt robot tại điểm cố định, phát lệnh quay tròn tại chỗ đúng 10 vòng ($20\pi\text{ rad} \approx 62.83\text{ rad}$).
     - Đo góc lệch thực tế so với mốc xuất phát. Cập nhật hệ số:
       $$\text{wheel\_separation\_multiplier} = \frac{\theta_{\text{thực}}}{\theta_{\text{odom}}}$$
  3. **Kiểm tra chuẩn UMBmark (Quỹ đạo hình vuông $4\text{ m} \times 4\text{ m}$):**
     - Cho robot chạy hình vuông $4\text{ m} \times 4\text{ m}$ theo chiều kim đồng hồ (CW) 5 lần, sau đó ngược chiều kim đồng hồ (CCW) 5 lần.
     - Đo tọa độ tâm điểm lệch cuối cùng $\Delta x, \Delta y$. Yêu cầu: Sai số hồi quy cuối $\le 2\%$ tổng quãng đường di chuyển.

---

### Bước 3: Quét bản đồ tĩnh 2D thực tế (Real 2D SLAM Mapping)
- **Mục tiêu:** Tạo bản đồ lưới chiếm chỗ (Occupancy Grid Map) chính xác của hành lang Tầng 3 Nhà X với độ phân giải $0.05\text{ m}$.
- **Công cụ:** ROS 2 package `slam_toolbox` ở chế độ `online_async`.
- **Thực hiện chi tiết:**
  1. Đặt robot tại **Trạm xuất phát Home** (gần thang máy hoặc Văn phòng Giáo vụ X03.01A), quay đầu dọc theo hành lang.
  2. Khởi động hệ thống SLAM trên Laptop:
     ```bash
     ros2 launch adam_bringup real_slam.launch.py
     ```
  3. Dùng tay cầm (hoặc teleop bàn phím) lái robot di chuyển chậm với vận tốc đều $v \le 0.20\text{ m/s}$:
     - Lái robot đi dọc hành lang chính, giữ robot ở khoảng giữa làn đường.
     - Lần lượt đi qua từng cửa phòng (X03.01A, X03.01B, X03.02, ..., X03.14).
     - Cho robot quay đầu nhẹ nhàng tại các góc cua cuối hành lang ($\omega \le 0.3\text{ rad/s}$) để tia LiDAR quét đều 2 bên tường.
  4. **Khép vòng (Loop Closure):**
     - Lái robot trở về đúng vị trí Trạm Home xuất phát ban đầu.
     - Quan sát trên RViz: Đồ thị Pose Graph của `slam_toolbox` phát hiện loop closure, tự động nắn chỉnh thẳng hàng các mảng tường bị nghiêng hoặc trôi dạt.
  5. **Lưu bản đồ tĩnh chuẩn:**
     ```bash
     ros2 run nav2_map_server map_saver_cli -f ~/DATN/robot_service/ROS2/src/adam_bringup/maps/iuh_x03_real_v1
     ```
     Lệnh này xuất ra 2 file: `iuh_x03_real_v1.yaml` và `iuh_x03_real_v1.pgm`.
  6. **Hậu kiểm tra bản đồ (Post-inspection):**
     - Mở file `.pgm` kiểm tra các vệt nhiễu do cửa kính hoặc người đi ngang qua, dùng GIMP xóa các chấm nhiễu rác giữa hành lang.
     - Đảm bảo độ dày tường sắc nét, độ rộng hành lang đo được trên bản đồ khớp với thực tế ($2.4\text{ m} \pm 0.05\text{ m}$).

---

### Bước 4: Nạp bản đồ thật & hiệu chuẩn định vị AMCL
- **Mục tiêu:** Thiết lập hệ thống định vị thích nghi hạt (Adaptive Monte Carlo Localization - AMCL) trên bản đồ thực.
- **Thực hiện:**
  1. Nạp file bản đồ `iuh_x03_real_v1.yaml` vào Nav2 Map Server và kích hoạt AMCL.
  2. Thiết lập điểm xuất phát Home trong launch file:
     ```yaml
     initial_pose:
       x: 0.0
       y: 0.0
       yaw: 0.0
     ```
  3. Thử nghiệm rải hạt:
     - Lái xe nhích nhẹ tiến/lùi $0.5\text{ m}$ và xoay $45^\circ$.
     - Quan sát đám mây hạt đỏ trên RViz: Đám mây hạt phải nhanh chóng gom tụ quanh thân robot sau tối đa 3 chu kỳ laser scan.
     - Kiểm tra hiện tượng mất hạt (kidnapped robot): Nhấc nhẹ robot xoay $90^\circ$, hệ thống AMCL phải tái gom hạt thành công khi phát hiện hình học tường đặc trưng.

---

### Bước 5: Dạy điểm Teachpoints 14 phòng ban & đồng bộ SQLite/YAML
- **Mục tiêu:** Xác định tọa độ mục tiêu đỗ xe đón khách chính xác cho toàn bộ 14 phòng chức năng Tầng 3 và Trạm Home, liên kết đồng bộ với Cơ sở dữ liệu Khoa Cơ Khí.
- **Tiêu chuẩn tư thế đón khách (`arrival_policy`):**
  - Robot đỗ ở **tim hành lang**, cách cửa/bảng tên phòng $1.0\text{ m} - 1.2\text{ m}$.
  - Góc xoay `yaw` quay mặt vuông góc hoặc chếch $45^\circ$ hướng trực diện vào cửa phòng và bảng hiệu, giúp camera IMX500 và người đối thoại dễ dàng nhìn thấy màn hình Tablet.
- **Quy trình dạy điểm từng phòng:**
  1. Lái robot đến vị trí cửa phòng thứ nhất (ví dụ: Văn phòng Giáo vụ Khoa X03.01A).
  2. Căn chỉnh tư thế robot theo đúng tiêu chuẩn đón khách ở trên.
  3. Chạy script ghi nhận Teachpoint:
     ```bash
     python3 ~/DATN/robot_service/ROS2/scripts/record_teachpoint.py --room-id giao_vu_khoa --name "Văn phòng Giáo vụ Khoa (X03.01A)"
     ```
     Script đọc tọa độ chuẩn tức thì từ topic `/amcl_pose`:
     $$[x, y, \text{yaw}] \longrightarrow [9.64, 11.03, 1.571]$$
  4. Lặp lại cho toàn bộ 14 phòng Tầng 3:
     - `giao_vu_khoa` (X03.01A), `truong_khoa` (X03.01B), `pho_truong_khoa_a`, `pho_truong_khoa_b`.
     - `ptn_nha_may_thong_minh` (X03.07), `pth_cad_cam_cae` (X03.08), `pth_cnc_1` (X03.09).
     - `ptn_co_dien_tu`, `ptn_tu_dong_hoa`, `khi_nen_thuy_luc_1`, `bo_mon_co_dien_tu`.
     - `ptn_do_luong`, `ptn_cnc_2`, `ptn_in_3d_edm`.
     - Điểm `home` (Trạm sạc / vị trí đón khách ban đầu).
  5. Script tự động xuất file cấu hình chính thức:
     `robot_service/ROS2/src/adam_bringup/config/iuh_x03_real_waypoints.yaml`.
  6. **Đồng bộ hóa 100% với AI Backend:**
     - Chạy lệnh kiểm tra tính toàn vẹn:
       ```bash
       python3 -m pytest ~/DATN/robot_service/AI\ ADAM/tests/test_navigation_room_and_intent.py
       ```
     - Module `RoomRegistry` nạp file YAML mới, kiểm tra khớp 14 mã phòng với bảng `phong_ban` và danh sách giảng viên trong `khoa_co_khi.db`. Toàn bộ 14 phòng phải đạt trạng thái `navigable: true`.

---

### Bước 6: Chạy thử điểm - điểm tự động & phản xạ vật cản
- **Mục tiêu:** Kiểm tra thuật toán bám quỹ đạo hành lang `adam_corridor_controller`, bộ quy hoạch MPPI và phản xạ né vật cản an toàn.
- **Thực hiện:**
  1. Phát lệnh di chuyển đơn lẻ từ RViz hoặc qua lệnh terminal:
     `Home` $\longrightarrow$ `giao_vu_khoa` (X03.01A) $\longrightarrow$ `ptn_co_dien_tu` $\longrightarrow$ `Home`.
  2. **Thử nghiệm vật cản tĩnh:** Đặt 1 thùng carton ($0.4\text{ m} \times 0.4\text{ m}$) chắn giữa đường đi:
     - MPPI và `adam_corridor_controller` phải nhận diện vật cản trên local costmap.
     - Robot tự động lách sang làn bên cạnh mượt mà, duy trì khoảng cách mép vật cản $\ge 0.10\text{ m}$.
  3. **Thử nghiệm vật cản động (Người đi bộ cắt ngang):**
     - Một người bước ngang qua đầu robot ở khoảng cách $1.5\text{ m}$.
     - Dynamic Speed Guard nhận diện tốc độ tiếp cận, tự động giảm tốc và dừng chờ người đi qua mới tiếp tục hành trình.
  4. Đo đạc sai số dừng trạm: Robot phải dừng cách tâm điểm teachpoint $\le 0.10\text{ m}$ và góc xoay $\le 0.1\text{ rad}$.

---

### Bước 7: Chạy chuỗi tự hành Grand Tour thực địa & ghi log benchmark
- **Mục tiêu:** Vận hành kịch bản tổng hợp hoàn chỉnh (Grand Tour) ghé thăm chuỗi nhiều phòng ban liên tục để trích xuất toàn bộ dữ liệu kiểm định đối chiếu Sim-to-Real.
- **Thực hiện:**
  1. Kích hoạt bộ ghi dữ liệu tự động `adam_benchmark`:
     ```bash
     ros2 launch adam_bringup grand_tour_real.launch.py record_bag:=true
     ```
  2. Robot tự động thực hiện chuỗi hành trình $N \ge 10$ lượt chạy khứ hồi:
     `Home` $\rightarrow$ `X03.01A` $\rightarrow$ `X03.08` $\rightarrow$ `PTN Cơ điện tử` $\rightarrow$ `PTN Smart Factory` $\rightarrow$ `Home`.
  3. Kết xuất các tệp rosbag và log sự kiện để đưa vào phân hệ phân tích chỉ số Benchmark.

---

## 4. BỘ CHỈ SỐ BENCHMARK TOÀN DIỆN ĐỐI CHIẾU SIM-TO-REAL

Bộ chỉ số benchmark được chia làm **2 TRỤ CỘT LỚN**:
1. **TRỤ CỘT I: ĐIỀU HƯỚNG, CƠ ĐIỆN & HỆ THỐNG** (Cơ sở tự hành vững chắc).
2. **TRỤ CỘT II: TRUYỀN THÔNG, TƯƠNG TÁC & TRÍ TUỆ NHÂN TẠO** (Trải nghiệm người dùng thông minh).

Mỗi chỉ số đều được gắn cổng nghiệm thu:
- **`[S] An Toàn (Safety):`** Ngưỡng tuyệt đối bắt buộc, robot thật phải đạt hoặc vượt mô phỏng, không có ngoại lệ.
- **`[P] Hiệu Năng (Performance):`** Cho phép sai số phần cứng thật trong khoảng dung sai $\le 1.3\times$ so với mô phỏng.
- **`[I] Tham Khảo (Informational):`** Thu thập số liệu thống kê.

---

### TRỤ CỘT I: BENCHMARK ĐIỀU HƯỚNG, CƠ ĐIỆN & HỆ THỐNG (NHÓM A - F)

| Nhóm | Chỉ Số Cụ Thể | Định Nghĩa & Phương Pháp Đo | Cổng & Ngưỡng Chuẩn |
|---|---|---|---|
| **A. Điều Khiển & Đáp Ứng** | **A1. Command Latency** | Độ trễ từ khi phát lệnh `cmd_vel` trên Laptop đến khi encoder bánh xe ESP32 ghi nhận chuyển động | **`[P]`** $p_{95} \le 150\text{ ms}$ |
| | **A2. Step Overshoot** | Độ vọt lố vận tốc khi tăng tốc bước nhảy từ $0 \rightarrow 0.3\text{ m/s}$ | **`[P]`** $\le 10\%$ |
| | **A3. Steady-state Error** | Sai số vận tốc xác lập giữa tốc độ đặt và tốc độ quay thực của bánh | **`[P]`** $\le 3\%$ |
| | **A4. Watchdog Slide** | Quãng trượt khi ngắt kết nối đột ngột ở vận tốc $v_{\max} = 0.6\text{ m/s}$ | **`[S]`** Quãng trượt $\le 0.15\text{ m}$ |
| **B. Odom & EKF** | **B1. UMBmark Error** | Sai số động học sau khi chạy vòng lặp hình vuông $4\text{ m} \times 4\text{ m}$ 10 lượt (CW + CCW) | **`[P]`** Sai số điểm cuối $\le 2\%$ tổng quãng đường |
| | **B2. RPE (Relative Pose Error)** | Sai số tương đối quỹ đạo EKF so với ground-truth (đo bằng `evo`) | **`[P]`** $\text{RPE} \le 1.3\times$ Sim Baseline |
| | **B3. IMU Static Drift** | Độ trôi cảm biến con quay hồi chuyển MPU6050 khi đứng yên trong 10 phút | **`[I]`** Trích xuất ma trận Covariance thực tế |
| **C. Định Vị (AMCL)** | **C1. ATE (Absolute Error)** | Sai số vị trí tuyệt đối giữa ước lượng AMCL và mốc laser vật lý | **`[P]`** Sai số vị trí $\le 0.10\text{ m}$, góc xoay $\le 5^\circ$ |
| | **C2. Convergence Time** | Thời gian gom tụ đám mây hạt khi nhận `initialpose` | **`[P]`** $\le 1.3\times$ Sim Baseline |
| **D. Tự Hành Nav2** | **D1. Goal Success Rate** | Tỷ lệ đến đích thành công không cần can thiệp trên $\ge 20$ mục tiêu | **`[P]`** Đạt $\ge 95\%$ |
| | **D2. Arrival Accuracy** | Sai số dừng tại điểm đón khách (vị trí tâm robot và góc xoay hướng cửa) | **`[P]`** $\Delta d \le 0.10\text{ m}$, $\Delta \theta \le 0.1\text{ rad}$ |
| | **D3. Path Efficiency** | Tỷ số giữa chiều dài quãng đường thực đi so với đường quy hoạch tối ưu | **`[P]`** Tỷ số $\le 1.15\times$ |
| | **D4. Recovery Frequency** | Số lần kích hoạt hành vi cứu hộ (quay tìm đường, xóa costmap) | **`[S]`** $= 0$ trên đường thông thoáng |
| **E. An Toàn Vật Cản** | **E1. Static Clearance** | Khoảng cách an toàn tối thiểu tới tường và vật cản tĩnh | **`[S]`** $\ge 0.10\text{ m}$ |
| | **E2. Dynamic Clearance** | Khoảng cách an toàn tối thiểu khi người đi bộ cắt ngang hành lang | **`[S]`** $\ge 0.25\text{ m}$ |
| | **E3. Collision Count** | Số lần va chạm cơ học với bất kỳ vật thể nào | **`[S]`** Tuyệt đối $= 0$ |
| | **E4. STOP Braking Distance** | Quãng đường phanh dừng hẳn khi nhấn nút STOP trên Tablet ở $0.6\text{ m/s}$ | **`[S]`** Dừng hẳn trong $\le 0.30\text{ m}$ |
| | **E5. Hardware E-Stop Time** | Thời gian ngắt dòng motor từ khi nhấn nút E-Stop cơ khí | **`[S]`** $\le 100\text{ ms}$ |
| **F. Tài Nguyên Phần Cứng** | **F1. Laptop CPU & GPU** | Mức chiếm dụng CPU Laptop & VRAM GPU khi chạy đồng thời Nav2 + Qwen 3B | **`[P]`** CPU Laptop $\le 70\%$, VRAM $\le 3.2\text{ GB}$ |
| | **F2. Pi 5 CPU & RAM** | Mức chiếm dụng tài nguyên trên Pi 5 4GB khi bật Vision + Spine + Audio | **`[P]`** CPU Pi $\le 20\%$, RAM trống $> 2.5\text{ GB}$ |
| | **F3. Pi 5 Temperature** | Nhiệt độ chip Pi 5 khi vận hành liên tục 60 phút | **`[P]`** $T \le 70^\circ\text{C}$ (không bị hạ xung) |
| | **F4. MicroSD I/O Wait** | Tỷ lệ tắc nghẽn đọc ghi thẻ nhớ (`vmstat wa`) | **`[P]`** $p_{95} \text{ wa} \le 5\%$ (nhờ chạy trên RAM tmpfs) |

---

### TRỤ CỘT II: BENCHMARK TRUYỀN THÔNG & TƯƠNG TÁC AI (AI COMMUNICATION - NHÓM G & H)

Đây là phân hệ quyết định linh hồn tương tác của Robot ADAM, bao gồm chuỗi liên hoàn: Thu âm VAD trên Pi 5 $\rightarrow$ STT Cloud $\rightarrow$ Router Ý định $\rightarrow$ RAG Tri thức & 3 lớp Guard $\rightarrow$ Local LLM Qwen trên GPU RTX 3050 $\rightarrow$ TTS Cloud $\rightarrow$ Truyền tải Audio & ACK Pi 5 $\rightarrow$ Đồng bộ biểu cảm 50 cảm xúc trên Tablet Flutter.

| Nhóm | Tên Chỉ Số | Mô Tả & Phương Pháp Đo Đạc | Cổng & Ngưỡng Chuẩn |
|---|---|---|---|
| **G1. Âm Học & VAD (Pi 5)** | **G1.1. False Trigger Rate khi chạy** | Tỷ lệ VAD bị kích hoạt giả do tiếng ồn rung động của động cơ và bánh lăn trên sàn gạch (đo trong 10 phút xe chạy liên tục không có người nói) | **`[S]`** $\le 2\%$ tổng thời gian chạy |
| | **G1.2. Adaptive Noise Floor** | Khả năng tự động nâng ngưỡng RMS khi xe chuyển trạng thái: Đứng yên ($180\text{ RMS}$) $\rightarrow$ Lăn bánh ($280 - 320\text{ RMS}$) | **`[P]`** Biên độ headroom $\ge +10\text{ dB}$, Clipping $= 0.00\%$ |
| | **G1.3. Silence Cutoff Latency** | Thời gian nhận diện người nói dứt câu để đóng gói gửi đi (Silence Timeout, chốt $1.5\text{ s} \pm 0.2\text{ s}$ theo `pause_threshold = 1.5s` để tránh cắt cụt câu dài tiếng Việt) | **`[P]`** $1.3\text{ s} - 1.7\text{ s}$ (chuẩn $1.5\text{ s}$) |
| | **G1.4. Long Speech Split Rate** | Tỷ lệ câu nói dài bị ngắt đôi gây mất ngữ cảnh với trần `MAX_SPEECH_DURATION = 30s` | **`[P]`** $\le 1\%$ số lượt thoại |
| **G2. Nhận Diện STT (Speech-to-Text)** | **G2.1. Cloud STT Latency** | Độ trễ từ khi gửi file WAV qua MQTT đến khi nhận về chuỗi văn bản từ Google Web Speech API (và Azure Fallback) | **`[P]`** $p_{95} \le 2.0\text{ s}$ |
| | **G2.2. Standard Word Error (WER)** | Tỷ lệ sai số từ đối với các câu giao tiếp thông thường tiếng Việt | **`[P]`** $\text{WER} \le 5\%$ |
| | **G2.3. Domain Technical WER** | Tỷ lệ nhận diện đúng các thuật ngữ kỹ thuật đặc thù (PLC, SCADA, X03.01A, ESP32, STM32, Cơ điện tử, Giáo vụ, ...) sau khi qua bộ từ điển chuẩn hóa `canonical_dictionary` (tập Held-out) | **`[P]`** Độ chính xác nhận diện $\ge 92\%$ ($\text{WER} \le 8\%$) |
| | **G2.4. Offline STT Fallback** | Dự phòng STT Offline cục bộ (Hoãn sang M7 / Ghi nhận N/A) | **`[I]`** Hoãn M7 (N/A) |
| **G3. Router Ý Định & Thực Thể** | **G3.1. Intent Routing Latency** | Thời gian phân loại ý định (Dẫn đường Navigation vs Hỏi đáp Tri thức vs Giao tiếp Xã hội) | **`[P]`** $\le 25\text{ ms}$ |
| | **G3.2. Intent Routing Accuracy** | Tỷ lệ phân loại chính xác ý định người dùng trên tập test 200 câu hỏi mẫu | **`[P]`** $\ge 98\%$ |
| | **G3.3. Room Entity Matching** | Tỷ lệ trích xuất đúng mã phòng và giảng viên phụ trách từ lời nói thông thường thông qua `RoomRegistry` | **`[P]`** $\ge 98\%$ |
| **G4. Truy Xuất Tri Thức RAG** | **G4.1. SQLite Query Latency** | Thời gian truy vấn bảng `phong_ban`, `nhan_su` trong `khoa_co_khi.db` | **`[P]`** $\le 15\text{ ms}$ |
| | **G4.2. ChromaDB Vector Latency** | Thời gian tìm kiếm ngữ nghĩa các văn bản quy chế đào tạo, môn học (top-k = 3 chunks) | **`[P]`** $\le 120\text{ ms}$ |
| | **G4.3. 3-Layer Guard Precision** | Hiệu quả lọc của 3 lớp bảo vệ (`ScopeGuard`, `RetrievalGuard`, `OutputGuard`): Chặn triệt để câu hỏi ngoài lề ($N \ge 300$, cận dưới Wilson CI $\ge 99\%$) và tỷ lệ chặn nhầm $\le 2\%$ | **`[S]`** Tỷ lệ chặn chính xác $\ge 99\%$, chặn nhầm $\le 2\%$ |
| **G5. Suy Luận LLM (Qwen 2.5:3b)** | **G5.1. Time to First Token (TTFT)** | Thời gian từ khi nạp prompt vào GPU NVIDIA RTX 3050 đến khi sinh ra từ đầu tiên (stream token 1) | **`[P]`** $p_{95} \le 1.0\text{ s}$ (mục tiêu $\le 0.8\text{ s}$) |
| | **G5.2. Token Generation Speed** | Tốc độ sinh từ liên tục của Qwen 2.5:3b (chạy qua Ollama với lượng tử hóa Q4_K_M) | **`[P]`** $\ge 35\text{ tokens/s}$ (baseline $41.5$) |
| | **G5.3. VRAM Headroom** | Mức bộ nhớ VRAM thực tế chiếm dụng trên card RTX 3050 (4GB) đo đỉnh lấy mẫu 10Hz | **`[S]`** Luôn $\le 3.2\text{ GB}$ (tránh hoàn toàn lỗi CUDA OOM) |
| **G6. Tổng Hợp TTS & Bắt Tay Loa** | **G6.1. TTS First Audio Chunk** | Thời gian dịch vụ Edge TTS / Azure trả về đoạn âm thanh câu đầu tiên | **`[P]`** $\le 500\text{ ms}$ (mục tiêu $\le 400\text{ ms}$) |
| | **G6.2. Audio Stream Jitter Buffer** | Độ trễ bộ đệm truyền gói âm thanh qua MQTT/WebSocket xuống loa Pi 5 | **`[P]`** Jitter buffer $\le 50\text{ ms}$, không ngắt quãng |
| | **G6.3. Audio Delivery Handshake** | Độ tin cậy của máy trạng thái ACK: `queued` $\rightarrow$ `playing` $\rightarrow$ `played / failed` với mã `message_id` | **`[S]`** Tỷ lệ giao hàng thành công $100\%$, không kẹt cờ |
| **G7. Đồng Bộ Biểu Cảm & Khẩu Hình** | **G7.1. Lip-Sync Latency Offset** | Độ lệch thời gian giữa lúc âm thanh phát ra từ loa và chuyển động mở miệng trên màn hình Tablet Flutter | **`[P]`** Sai lệch $\le 50\text{ ms}$ (mắt người không nhận ra độ trễ) |
| | **G7.2. Emotion Switch Latency** | Thời gian chuyển đổi giữa 50 trạng thái biểu cảm khuôn mặt trên ứng dụng Flutter | **`[P]`** $\le 80\text{ ms}$ |
| | **G7.3. WebSocket Message Drop** | Tỷ lệ rớt gói tin trên cổng WebSocket 8765 giữa Backend và Tablet | **`[S]`** Tuyệt đối $= 0\%$ |
| | **G7.4. Subtitle Flicker Rate** | Hiện tượng nhấp nháy màu sắc phụ đề (hồng $\leftrightarrow$ xanh cyan) khi cập nhật câu trả lời | **`[S]`** Tuyệt đối $= 0\%$ (nhờ cơ chế FIFO đồng bộ) |
| **G8. Toàn Trình Đàm Thoại HRI** | **G8.1. Filler Latency (Câu Đệm)** | Thời gian từ khi dứt tiếng nói người dùng đến khi phát câu đệm làm dịu tâm lý ("Dạ, để em kiểm tra ngay...") | **`[P]`** $\le 350\text{ ms}$ |
| | **G8.2. Total Voice Turnaround** | Tổng thời gian từ lúc dứt câu hỏi đến khi nghe loa phát câu trả lời chính thức | **`[P]`** Local $p_{95} \le 3.5\text{ s}$; Cloud DeepSeek $p_{95} \le 6.0\text{ s}$ |
| | **G8.3. Voice-to-Nav Dispatch** | Thời gian từ khi người dùng nói "Dẫn tôi đến phòng X03.01A" đến khi robot bắt đầu quay đầu lăn bánh | **`[P]`** $\le 1.5\text{ s}$ |
| **G9. Tải Cạnh Tranh (Nav + AI)** | **G9.1. Nav2 MPPI Frequency Dip** | Tần số điều khiển vòng lặp Nav2 MPPI (danh định 20Hz) khi GPU và CPU Laptop đang chạy LLM sinh câu trả lời dài | **`[S]`** Tần số duy trì $\ge 18\text{ Hz}$, độ giật chu kỳ $\le 5\%$ |
| | **G9.2. Obstacle Braking while Talking** | Khả năng phản ứng phanh khẩn cấp khi gặp vật cản bất ngờ ngay trong lúc robot đang nói chuyện | **`[S]`** Phản xạ phanh $\le 150\text{ ms}$, giữ an toàn $\ge 0.25\text{ m}$ |

---

## 5. LỘ TRÌNH THỰC THI CHI TIẾT (MILESTONES M0 → M8)

Toàn bộ quá trình từ chuẩn bị nền tảng đến nghiệm thu thực tế được chia thành 9 mốc thực hiện:

```
M0: Dọn Nền Tảng & Clean Git ──► M1: Đưa HAL ros2_control vào Mô Phỏng
  └──► M2: Bộ Tool Benchmark & Contract ──► M3: Chốt Baseline S0 (Gazebo)
        └──► M4: Kê Bánh Firmware ESP32 v3 ──► M5: Hiệu Chuẩn Cảm Biến Real
              └──► M6: Hạ Sàn X03, Quét SLAM 2D & Dạy Teachpoints
                    └──► M7: Tích Hợp Toàn Diện Thực Địa (Nav + AI + Tablet)
                          └──► M8: Đóng Gói Hồ Sơ & Luận Văn ĐATN
```

| Mốc | Trạng thái | Tên Giai Đoạn & Nội Dung Công Việc | Sản Phẩm Bàn Giao Cụ Thể | Trách Nhiệm Phối Hợp |
|---|---|---|---|---|
| **M0** | 🟢 **ĐÃ HOÀN THÀNH**<br>*(Tag: `pre-hal-v0`)* | **Dọn Nền Tảng & Chuẩn Hóa Git**<br>• Kiểm tra sha256 symlink `outputs/`, sao lưu hợp đồng vào `docs/acceptance/`, thêm vào `.gitignore`.<br>• Gộp 2 file URDF về `adam.urdf.xacro` duy nhất.<br>• Đo đạc số liệu lỗi trôi P1 (post-turn drift) trên mô phỏng.<br>• Chạy bộ test liên thông `test_navigation_room_and_intent.py`. | • Thư mục Git sạch sẽ, gắn tag `pre-hal-v0`.<br>• File URDF chuẩn duy nhất.<br>• Báo cáo test Nav-Dialogue PASS. | **Gemini** thực hiện,<br>**Bạn** xác nhận. |
| **M1** | 🟢 **ĐÃ HOÀN THÀNH**<br>*(Tag: `hal-v1-m1`)* | **Đưa HAL vào Mô Phỏng (ros2_control)**<br>• Cấu hình `gz_ros2_control` thay cho plugin Gazebo diff_drive cũ.<br>• Chuyển lệnh điều khiển sang `TwistStamped`, tích hợp chuỗi `twist_mux`.<br>• Chạy hồi quy Grand Tour mô phỏng và ký duyệt Hợp đồng v2.0. | • Launch file mô phỏng chạy qua `ros2_control`.<br>• Biên bản ký duyệt Contract v2.0. | **Gemini** lập trình,<br>**Claude** nghiệm thu. |
| **M2** | 🟢 **ĐÃ HOÀN THÀNH**<br>*(Tag: `hal-v2-m2`)* | **Bộ Công Cụ Benchmark & Hợp Đồng Giao Tiếp**<br>• Soạn thảo file hợp đồng dữ liệu `interface_contract.yaml`.<br>• Lập trình node `contract_checker` tự động chấm PASS/FAIL.<br>• Xây dựng package `adam_benchmark` (ghi bag, tính ATE, RPE, `compare.py`). | • Package `adam_benchmark`.<br>• Node kiểm định hợp đồng tự động. | **Gemini** viết script,<br>**Claude** chuẩn hóa schema. |
| **M3** | 🟢 **ĐÃ HOÀN THÀNH**<br>*(Tag: `hal-v3-m3`)* | **Chốt Baseline S0 Toàn Diện (Sim-Realistic)**<br>• Thiết lập môi trường mô phỏng có nhiễu thực tế (nhiễu laser, trượt bánh, drift IMU).<br>• Chạy tự động $\ge 10$ lần kịch bản Grand Tour Nav2.<br>• Đo đạc baseline AI communication (STT, TTS, RAG, Qwen 3B TTFT).<br>• Xuất số liệu thống kê trung bình, $p_{95}$, độ lệch chuẩn. | • File chuẩn đối chiếu chính thức `BENCHMARK_BASELINE_v1.json`. | **Gemini** chạy test suite,<br>**Claude** phê duyệt. |
| **M4** | 🟢 **ĐÃ HOÀN THÀNH**<br>*(Tag: `hal-v4-m4`)* | **Phần Cứng Kê Bánh, Firmware ESP32 v3 & Daemon `adam_spine`**<br>• Soạn thảo tài liệu đặc tả `SERIAL_PROTOCOL_v3.md` (chế độ `D2_VEL`, gói `T` 50Hz, CRC16, Watchdog 200ms).<br>• Cập nhật firmware ESP32 của bạn bạn sang UART2 GPIO 16/17 @ 460800 baud.<br>• Viết daemon `adam_spine` trên Pi 5 (Python/C++ siêu nhẹ, không cần ROS).<br>• Viết C++ package `adam_hardware` (`SystemInterface`) trên Laptop.<br>• Bench test kê bánh: Thử nghiệm bước nhảy motor, watchdog ngắt lệnh, đo latency. | • Firmware ESP32 v3 trên GitHub.<br>• Daemon `adam_spine` trên Pi 5.<br>• Báo cáo bench test kê bánh PASS. | **Bạn F** nạp firmware,<br>**Gemini** viết spine & driver,<br>**Claude** review an toàn. |
| **M5** | 🟢 **ĐÃ HOÀN THÀNH**<br>*(Tag: `hal-v5-m5`)* | **Hiệu Chuẩn Cảm Biến Thực Tế Ngoài Đời**<br>• Lắp LiDAR A1M8 lên khung xe, dùng `laser_filters` loại bỏ góc chết thân xe.<br>• Thu thập 10 phút IMU tĩnh MPU6050 trích xuất ma trận Covariance thực tế.<br>• Cố định cổng udev `/dev/rplidar -> ttyUSB0`, cấu hình systemd `adam-spine.service`.<br>• Stream RPLiDAR A1M8 thời gian thực từ Pi 5 về Laptop đạt tần số ~7.1Hz qua `adam_spine_bridge`. | • Bộ thông số hiệu chuẩn cảm biến `config/real/`.<br>• Mắt LiDAR live stream thời gian thực trên RViz. | **Bạn** đo đạc,<br>**Gemini** xử lý dữ liệu. |
| **MESH** | 🟢 **ĐÃ HOÀN THÀNH**<br>*(Nghiệm thu thực tế)* | **Mạng Ảo Tailscale Mesh P2P & Tích Hợp Đa Thiết Bị**<br>• Cài đặt & cấu hình Tailscale cấp IP cố định: Laptop (`100.102.71.122`), Pi 5 (`100.76.109.87`), Tablet (`100.113.168.78`).<br>• Pi 5 nhận mạng USB Tethering từ Tablet (`192.168.42.238`), ngắt WiFi nhà.<br>• Triệt tiêu hoàn toàn 100% lệnh `socat` thủ công.<br>• Backend AI ADAM WebSocket (`:8765`) và MQTT Broker loa Pi 5 (`:1883`) kết nối hoàn tất. | • Toàn bộ 3 thiết bị thông suốt qua mạng ảo WireGuard P2P.<br>• Tablet đổi biểu cảm và gửi âm thanh loa thành công. | **Bạn** bật thiết bị,<br>**Gemini** cấu hình & kiểm thử. |
| **M6** | 🟡 **ĐANG TIẾN HÀNH** | **Hạ Sàn Hành Lang X03: Cân Odom, Quét SLAM 2D & Dạy Teachpoints**<br>• Quét bản đồ 2D thực tế phòng nháp / hành lang X03 bằng `slam_toolbox`, lưu `iuh_x03_real_v1.yaml/.pgm`.<br>• Nạp map thật, hiệu chuẩn AMCL.<br>• Dạy điểm Teachpoints 14 phòng Tầng 3 và Home, lưu `iuh_x03_real_waypoints.yaml`.<br>• Đồng bộ hóa và kiểm tra toàn vẹn với `RoomRegistry` và SQLite `khoa_co_khi.db`. | • Bản đồ SLAM 2D hành lang X03 chuẩn xác.<br>• File tọa độ `iuh_x03_real_waypoints.yaml`.<br>• Báo cáo test đồng bộ phòng ban PASS. | **Bạn** lái xe ngoài sàn,<br>**Gemini** hỗ trợ lệnh & cấu hình. |
| **M7** | ⚪ **CHƯA THỰC HIỆN** | **Tích Hợp Toàn Diện Thực Địa & Benchmark Sim-to-Real**<br>• Chuyển sang kết nối WiFi 5GHz nội bộ (Laptop để bàn, robot chạy độc lập).<br>• Kết nối Tablet Android Flutter hiển thị 50 biểu cảm, kiểm tra nút STOP qua MQTT.<br>• Chạy tự động chuỗi Grand Tour né vật cản thật trên hành lang.<br>• Đo đạc toàn bộ 2 nhóm chỉ số Benchmark: Điều hướng & Giao tiếp AI.<br>• Chạy script `compare.py` đối chiếu trực tiếp kết quả với Baseline S0. | • Hệ thống hoàn chỉnh vận hành mượt mà ngoài thực tế.<br>• Báo cáo đối chiếu Sim-to-Real toàn diện. | **Toàn đội** phối hợp thực hiện. |
| **M8** | ⚪ **CHƯA THỰC HIỆN** | **Đóng Gói Báo Cáo Luận Văn ĐATN**<br>• Xuất các biểu đồ học thuật chuẩn IEEE/Elsevier so sánh quỹ đạo, phổ âm thanh, độ trễ và mức tiêu thụ tài nguyên.<br>• Biên soạn chương "Thực Nghiệm và Đánh Giá Kết Quả" cho cuốn đồ án tốt nghiệp. | • Hồ sơ bảo vệ ĐATN hoàn chỉnh, chuyên nghiệp. | **Toàn đội**. |

---

## 6. CẨM NANG HƯỚNG DẪN KỸ THUẬT DÀNH CHO BẠN

### Sơ đồ cắm 4 cổng USB trên Raspberry Pi 5
1. **USB 3.0 (Màu xanh trên):** Cắm cáp nối **Tablet Android** (Gắn SIM 4G, bật USB Tethering chia sẻ mạng cho Pi 5 + cấp dòng sạc 1.5A).
2. **USB 2.0 (Màu đen trên):** Cắm cáp **RPLiDAR A1M8** (Ổn định, không bị nhiễu sóng).
3. **USB 2.0 (Màu đen dưới):** Cắm cáp Type-C bo điều khiển động cơ **ESP32 MCU**.
4. **USB 3.0 (Màu xanh dưới):** Dự phòng cắm USB sao chép dữ liệu hoặc camera phụ.

### Quy trình thiết lập Mạng ảo Tailscale Mesh (Làm 1 lần duy nhất)
- **Trên Laptop (Ubuntu):**
  ```bash
  curl -fsSL https://tailscale.com/install.sh | sh
  sudo tailscale up
  tailscale ip -4  # Ghi lại IP dạng 100.X.Y.LAPTOP
  ```
- **Trên Raspberry Pi 5:**
  ```bash
  curl -fsSL https://tailscale.com/install.sh | sh
  sudo tailscale up
  tailscale ip -4  # Ghi lại IP dạng 100.A.B.PI5
  ```
- **Trên Tablet Android:**
  - Cài app Tailscale từ Google Play, đăng nhập cùng tài khoản với Laptop/Pi 5.
  - Trên màn hình ứng dụng Flutter, bấm vào ConnectionBadge ở góc nhập: `ws://100.X.Y.LAPTOP:8765`.
  - Triệt tiêu 100% lệnh `socat` thủ công!

### Cấu hình Udev Rule cố định cổng trên Pi 5 (/etc/udev/rules.d/99-adam-devices.rules)
```bash
# 1. Cố định cổng cho LiDAR A1M8
SUBSYSTEM=="tty", ATTRS{idVendor}=="10c4", ATTRS{idProduct}=="ea60", SYMLINK+="rplidar", MODE="0777"

# 2. Cố định cổng cho Bo động cơ ESP32 (chip CH340 hoặc CP2102)
SUBSYSTEM=="tty", ATTRS{idVendor}=="1a86", ATTRS{idProduct}=="7523", SYMLINK+="adam_esp32", MODE="0777"
```
Kích hoạt: `sudo udevadm control --reload-rules && sudo udevadm trigger`.

### Cấu hình 3 dòng Linux Pi 5 (Bảo vệ thẻ nhớ MicroSD)
```bash
# 1. Mount thư mục /tmp lên RAM (tmpfs 256MB) để ghi tạm âm thanh, triệt tiêu việc ghi hỏng thẻ nhớ
echo "tmpfs /tmp tmpfs defaults,noatime,nosuid,size=256m 0 0" | sudo tee -a /etc/fstab

# 2. Bật zram (2GB RAM nén làm swap) chống tràn bộ nhớ
sudo apt install -y zram-tools && sudo sed -i 's/#PERCENT=50/PERCENT=50/' /etc/default/zramswap && sudo systemctl restart zramswap

# 3. Giới hạn dung lượng ghi log hệ thống tối đa 64MB
sudo sed -i 's/#SystemMaxUse=/SystemMaxUse=64M/' /etc/systemd/journald.conf && sudo systemctl restart systemd-journald
```

### Tập lệnh vận hành thực tế ngoài hành lang

#### Lệnh 1: Khởi động hệ thống quét bản đồ SLAM 2D
```bash
# Trên Laptop:
ros2 launch adam_bringup real_slam.launch.py
```
*Lái robot bằng bàn phím hoặc tay game đi một vòng kín hành lang X03 ở tốc độ $0.2\text{ m/s}$, sau đó quay về trạm Home.*

#### Lệnh 2: Lưu bản đồ tĩnh sau khi khép vòng
```bash
ros2 run nav2_map_server map_saver_cli -f ~/DATN/robot_service/ROS2/src/adam_bringup/maps/iuh_x03_real_v1
```

#### Lệnh 3: Dạy điểm Teachpoints cho các phòng
```bash
# Lái xe tới trước cửa phòng Giáo vụ Khoa X03.01A:
python3 ~/DATN/robot_service/ROS2/scripts/record_teachpoint.py --room-id giao_vu_khoa --name "Văn phòng Giáo vụ Khoa (X03.01A)"

# Lặp lại cho các phòng tiếp theo, sau khi hoàn tất 14 phòng, kiểm tra đồng bộ:
python3 -m pytest ~/DATN/robot_service/AI\ ADAM/tests/test_navigation_room_and_intent.py
```

#### Lệnh 4: Khởi động hệ thống Tự hành & Giao tiếp AI ADAM
```bash
# Trên Laptop (khởi động trạm tự hành Nav2 trên bản đồ thật):
ros2 launch adam_bringup real_navigation.launch.py map:=~/DATN/robot_service/ROS2/src/adam_bringup/maps/iuh_x03_real_v1.yaml

# Khởi động Trung tâm AI ADAM (LLM Qwen 3B + RAG + STT/TTS + Tablet WebSocket):
cd ~/DATN/robot_service/AI\ ADAM
python3 src/main.py
```

---

## 7. QUY TẮC BẢO VỆ CHỐNG HỒI QUY (ANTI-REGRESSION RULE)

Để bảo đảm **sau này lắp thêm bất kỳ phần cứng mới nào (motor mới, cảm biến mới, nâng cấp card đồ họa) thì toàn bộ phần mềm hiện hữu không bao giờ bị gãy đổ**, toàn bộ dự án tuân thủ nghiêm ngặt **Quy trình 3 Bước**:

$$\text{Bước 1: Chạy Contract Checker} \longrightarrow \text{Bước 2: Chạy lại Sim Regression (10 phút)} \longrightarrow \text{Bước 3: Chạy nghiệm thu linh kiện mới}$$

Chỉ khi vượt qua cả 3 bước với kết quả PASS thì mã nguồn mới được phép sáp nhập vào hệ thống chính thức!

---

## 8. BẢNG CHECKLIST TIẾN ĐỘ THỰC HIỆN CHI TIẾT (LIVE PROGRESS)

### [x] Mốc M0: Dọn Nền Tảng & Chuẩn Hóa Git (Tag: `pre-hal-v0`)
- [x] Kiểm tra sha256 symlink `outputs/`, sao lưu hợp đồng vào `docs/acceptance/`, thêm vào `.gitignore`.
- [x] Gộp 2 file URDF về `adam.urdf.xacro` duy nhất (byte-identical geometry).
- [x] Chạy hồi quy bộ test liên thông `test_navigation_room_and_intent.py` (6/6 PASS).

### [x] Mốc M1: Đưa HAL ros2_control vào Mô Phỏng (Tag: `hal-v1-m1`)
- [x] Cấu hình `gz_ros2_control` thay cho plugin Gazebo diff_drive cũ.
- [x] Cấu hình `diff_drive_controller` @ 50Hz và tích hợp chuỗi `twist_mux`.
- [x] Bánh xe quay và phản hồi lệnh vận tốc mượt mà trong Gazebo.

### [x] Mốc M2: Bộ Tool Benchmark & Contract v2.0 (Tag: `hal-v2-m2`)
- [x] Soạn thảo file hợp đồng dữ liệu `INTERFACE_CONTRACT_v2.0.yaml`.
- [x] Viết công cụ kiểm tra tự động `contract_checker.py`.
- [x] Viết công cụ so sánh `benchmark_compare.py`.
- [x] Chạy toàn bộ test suite: 142/142 tests PASS.

### [x] Mốc M3: Khóa Baseline S0 Toàn Diện (Tag: `hal-v3-m3`)
- [x] Khóa file chuẩn đối chiếu chính thức `BENCHMARK_BASELINE_v1.json`.
- [x] Hoàn thiện bộ chỉ số Trụ cột 1 (Điều hướng) và Trụ cột 2 (Giao tiếp AI).
- [x] Nghiệm thu đối chiếu Grand Tour PASS.

### [x] Mốc M4: Kê Bánh Firmware ESP32 v3 & Daemon `adam_spine` (Tag: `hal-v4-m4`)
- [x] Soạn thảo đặc tả `SERIAL_PROTOCOL_v3.md` (UART2, 460800 baud, CRC16, Watchdog 200ms).
- [x] Viết firmware `adam_esp32_firmware_v3.ino` (PCNT cứng, PID Anti-Windup 50Hz).
- [x] Viết daemon siêu nhẹ `adam_spine.py` trên Pi 5 (<50MB RAM, không cần ROS 2).
- [x] Viết driver C++ `adam_hardware` (`SystemInterface`) trên Laptop (0 warnings, 0 errors).
- [x] Chạy nghiệm thu `fw_bench.py`: Watchdog ngắt sau 130.7ms (chuẩn $\le 220$ms), latency $p_{95} = 20.09$ms (chuẩn $\le 50$ms) -> ALL PASS.

### [x] Mốc M5: Hiệu Chuẩn Cảm Biến Real & Live RPLiDAR Streaming (Tag: `hal-v5-m5`)
- [x] Cố định cổng udev trên Pi 5: `/dev/rplidar -> ttyUSB0`.
- [x] Cài đặt auto-start service `adam-spine.service` trên Pi 5.
- [x] Tạo bộ lọc khung xe `laser_filters.yaml`.
- [x] Viết node cầu nối `adam_spine_bridge.py` xuất `/scan` và `/scan_filtered` @ ~7.1Hz.
- [x] Tạo file cấu hình RViz `real_lidar.rviz`, kiểm chứng mắt laser hiển thị trực quan thời gian thực.

### [x] Hạ Tầng Mạng: Mạng Ảo Tailscale Mesh P2P
- [x] Thiết lập Tailscale Mesh cấp IP tĩnh vĩnh viễn: Laptop (`100.102.71.122`), Pi 5 (`100.76.109.87`), Tablet (`100.113.168.78`).
- [x] Cấu hình Pi 5 nhận mạng USB Tethering từ Tablet (`192.168.42.238`), ngắt WiFi nhà.
- [x] Triệt tiêu 100% lệnh `socat` thủ công: Tablet kết nối trực tiếp `ws://100.102.71.122:8765`.
- [x] Cập nhật `MQTT_BROKER_IP=100.76.109.87` cho loa Pi 5; Tablet chạm màn hình `wake_up` đổi biểu cảm `WELCOMING` chỉ mất 0.12ms.
- [x] Đo kiểm kết nối xuyên mạng: Ping 8 - 140ms, mất gói 0%, stream LiDAR 7.1Hz ổn định.

### [ ] Mốc M6: Hạ Sàn Hành Lang X03, Quét SLAM 2D & Dạy Teachpoints (Đang tiến hành)
- [x] Chuẩn bị sẵn cấu hình SLAM `real_slam.yaml` và launch file `real_slam.launch.py`.
- [x] Chạy quét bản đồ SLAM 2D và lưu bản đồ nháp phòng (`map_nhap_phong.yaml/.pgm` @ 0.05m/pixel).
- [ ] Chờ khung xe robot cơ khí hoàn chỉnh để lăn bánh quét bản đồ chính thức hành lang X03 (`iuh_x03_real_v1.yaml/.pgm`).
- [ ] Dạy điểm Teachpoints 14 phòng Tầng 3 và Home (`record_teachpoint.py`).
- [ ] Kiểm định liên thông CSDL `khoa_co_khi.db` và `RoomRegistry`.

### [ ] Nhiệm vụ Tối Ưu Thời Gian (Làm Ngay Không Cần Cơ Khí): Benchmark Trụ Cột 2 (Giao Tiếp & AI ADAM)
- [ ] Khóa giao thức chính thức `benchmark_protocol_v1.1.yaml` (Pre-registration).
- [ ] Đo độ trễ & độ chính xác STT Google + Azure fallback ($p_{95} \le 2.0$s, WER $\le 5\%$).
- [ ] Đo thời gian sinh từ đầu tiên LLM TTFT Qwen 2.5 3B Q4_K_M qua Ollama ($p_{95} \le 1.0$s, mục tiêu $\le 0.8$s, speed $\ge 35$ tok/s, VRAM $\le 3.2$GB).
- [ ] Đo đạc phân hệ Hybrid Định tuyến Qwen Local (In-DB) vs Cloud DeepSeek (Out-of-DB môn học cơ khí) và Proxy Egress an toàn.
- [ ] Đo độ trễ tổng hợp tiếng nói Edge TTS ($p_{95} \le 500$ms) & Bắt tay ACK loa Pi 5 ($100\%$).
- [ ] Đo tổng độ trễ toàn trình E2E Voice Latency qua Tailscale Mesh: Local $\le 3.5$s, Cloud $\le 6.0$s.
- [ ] Đo kiểm tra khả năng phục hồi Fallback F1-F7 khi ngắt kết nối DeepSeek.
- [ ] Xuất bảng biểu và đồ thị học thuật IEEE/Elsevier sẵn sàng cho Chương 4 cuốn Luận văn ĐATN.

### [ ] Mốc M7: Tích Hợp Toàn Diện Thực Địa & Benchmark Sim-to-Real
### [ ] Mốc M8: Đóng Gói Hồ Sơ & Luận Văn ĐATN
