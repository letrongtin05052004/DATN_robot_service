# CHECKLIST NGHIỆM THU TỰ HÀNH, TEACHPOINT & CHẠY THỰC TẾ (SIM-TO-REAL) — ROBOT ADAM

- **Dự án:** Robot Dịch vụ Tự hành ADAM (`robot_service`)
- **Phiên bản Firmware ESP32:** `DUAL-C8-A1-PACKAGED-20261110` (`D2_VEL` PI Velocity Control + 50Hz `$T` Telemetry)
- **Phiên bản Spine Daemon (Pi 5):** `adam_spine.py` (`230400` baud, $R = 0.050\text{ m}$, $B = 0.400\text{ m}$, $\text{CPR} = 998.4$)
- **Biên soạn & Kiểm định:** Argon (Gemini) & Claude (Dual-Agent Verification)

---

## 1. Đánh giá Sẵn sàng Sim-to-Real & Xác suất Thực thi

> [!IMPORTANT]
> **Kết luận cốt lõi:** Mô phỏng Gazebo và bộ điều khiển PI tốc độ (`firmware_esp32` + `adam_spine.py`) đều đã PASS 100% kiểm thử tĩnh/unit test, nhưng **nếu giữ nguyên các file launch/bridge ROS 2 hiện tại để ráp vào xe thật chạy SLAM/Nav2 ngay thì xác suất chạy được là 0%** do 4 lỗi chặn (Sim-to-Real Blockers) ở tầng cầu nối ROS 2. Bắt buộc xử lý xong **Phase 0 (4 Blockers)** trước khi đưa xe xuống sàn.

| Kịch bản triển khai | Đánh giá xác suất | Nguyên nhân kỹ thuật |
| :--- | :---: | :--- |
| **Kịch bản A:** Giữ nguyên code ROS 2 hiện tại, ráp vào bật SLAM / Nav2 ngay | **0% (Chắc chắn lỗi)** | Không có node chuyển `/cmd_vel` thành `CMD,wl,wr`; TF `odom -> base_footprint` bị gán cứng bằng `0` trong `real_slam.launch.py`; `use_sim_time: True` làm Nav2 đứng chờ `/clock`. |
| **Kịch bản B:** Chạy kiểm thử phần cứng + PI tốc độ độc lập qua `fw_bench.py` (kê bánh) | **~50% – 70%** ngay lần cắm đầu tiên; **>95%** sau 1 vòng chỉnh cấu hình | Lần đầu nối phần cứng thực tế thường lộ ra 1–3 điểm vật lý chưa biết trước: ánh xạ kênh bánh `m1_left`/`m1_right`, cực tính trục Z của MPU6050 tùy hướng lắp mạch, hoặc hằng số thời gian thả trôi $\tau$. `fw_bench.py` được thiết kế để bắt toàn bộ các điểm này trên giá kê trong 15 phút. |
| **Kịch bản C:** Hoàn tất **Phase 0 (sửa B1–B4)** và đi tuần tự **Phase 1 $\rightarrow$ Phase 5** | **Khả năng thành công cao (~85% – 90%)**, mỗi Phase 1–2 vòng tinh chỉnh | Khi cầu nối ROS 2 đã khép kín, rủi ro còn lại chỉ nằm ở sai số cơ khí thực tế ($R, B$ hiệu dụng trên nền gạch), trượt bánh và nhiễu LiDAR do cửa kính/bề mặt bóng ngoài hành lang. |

---

## 2. Danh sách 4 Sim-to-Real Blockers cần đóng ở Phase 0

- [ ] **Blocker B1 — Hợp nhất Cầu nối TCP đơn luồng & Khép kín `/cmd_vel` $\leftrightarrow$ `/odom`:**
  - **Hiện trạng:**
    - `adam_spine.py` (`start_network_bridge`) chỉ chấp nhận **1 kết nối TCP duy nhất** tại một thời điểm trên cổng `9090` và gửi chung cả `STATE,...` (50Hz) lẫn `SCAN,...` (~2.5KB, 10Hz) trên cùng một socket.
    - `robot_service/ROS2/scripts/adam_spine_bridge.py` hiện chỉ đọc `SCAN,` để phát `/scan` và `/scan_filtered`; **chưa subscribe `/cmd_vel`** để gửi `CMD,wl,wr\n` và **chưa đọc `STATE,`** để tích phân Odometry phát `/odom` + TF `odom -> base_footprint`.
    - Plugin C++ `adam_hardware.cpp` đọc thẳng `char buf[512]` không tách dòng (bị tràn bởi gói `SCAN,` 2.5KB) và không thể kết nối song song với `adam_spine_bridge.py`.
  - **Hướng xử lý:** Bỏ `ros2_control` trên xe thật. Dùng duy nhất node `adam_spine_bridge.py` giữ kết nối TCP tới cổng `9090` với bộ đệm tách dòng an toàn:
    1. Subscribe `/cmd_vel` $\rightarrow$ quy đổi $\omega_L = (v - \omega B / 2)/R$, $\omega_R = (v + \omega B / 2)/R$ $\rightarrow$ gửi `CMD,wl,wr\n` (chỉ gửi lệnh còn tươi $\le 100\text{ ms}$, tuyệt đối không lặp lại lệnh cũ để giữ nguyên hiệu lực watchdog `120ms` của `adam_spine.py`).
    2. Đọc `STATE,` $\rightarrow$ tích phân Odometry 50Hz $\rightarrow$ publish `/odom`, `/joint_states` và dynamic TF `odom -> base_footprint`.
    3. Đọc `SCAN,` $\rightarrow$ publish `/scan` và `/scan_filtered`.
    4. Cung cấp ROS 2 service `/adam/estop` (`ESTOP`) và `/adam/reset_estop` (`RESET_ESTOP`).

- [ ] **Blocker B2 — Xóa Static TF `odom -> base_footprint` giả và sửa lệch tọa độ LiDAR:**
  - **Hiện trạng:**
    - `real_slam.launch.py` đang phát `static_transform_publisher` gán cứng `odom -> base_footprint = (0, 0, 0)`.
    - `real_slam.launch.py` và `real_lidar.launch.py` đang đặt `base_link -> laser_frame` tại `x = 0.0, z = 0.28`, trong khi URDF thực tế (`adam.urdf.xacro`) là `x = 0.125, z = 0.215` (lệch 12.5 cm dọc trục X).
  - **Hướng xử lý:** Xóa cả hai `static_transform_publisher` thủ công này; chạy `robot_state_publisher` từ `adam.urdf.xacro` làm nguồn duy nhất cho cây TF tĩnh (`base_footprint -> base_link -> laser_link -> laser_frame`), còn dynamic TF `odom -> base_footprint` do `adam_spine_bridge.py` phát.

- [ ] **Blocker B3 — Tách cấu hình `use_sim_time: false` và Launch điều hướng xe thật:**
  - **Hiện trạng:** `nav2_params.yaml` đang để `use_sim_time: True`; `adam_nav_bridge.py` mặc định `ADAM_USE_SIM_TIME = 1`; bản đồ `iuh_x03_map.yaml` và `iuh_x03_waypoints.yaml` được sinh từ file Gazebo SDF (`iuh_x03_realistic.sdf`).
  - **Hướng xử lý:** Tạo `real_navigation.launch.py` ép `use_sim_time := false` cho toàn bộ node Nav2; chạy `adam_nav_bridge.py` với `ADAM_USE_SIM_TIME=0`; quét lại bản đồ thật ở Phase 3 và lấy lại Teachpoint thực tế ở Phase 4.

- [ ] **Blocker B4 — Đồng bộ giới hạn vận tốc & trễ đảo chiều `D2_VEL` trong Nav2:**
  - **Hiện trạng:** `velocity_smoother` trong `nav2_params.yaml` cho phép `max_velocity: [0.35, 0.0, 1.0]` (vận tốc bánh ngoài lên tới $0.55\text{ m/s} > 0.50\text{ m/s}$) và `min_velocity: [-0.15, 0.0, -1.0]`. Firmware `D2_VEL` cần dừng qua 0 trong 60ms + ramp khi đảo chiều (~0.5–1.3s) và có vùng chết `1.9 RPM` ($\approx 0.01\text{ m/s}$).
  - **Hướng xử lý:**
    - Đặt `min_vel_x: 0.0` trong `DWBLocalPlanner` và `velocity_smoother` (tắt tự ý đi lùi khi đang bám đường; chỉ cho phép plugin recovery `BackUp` lùi chậm $\le 0.10\text{ m/s}$).
    - Giới hạn $|v| + 0.2|\omega| \le 0.45\text{ m/s}$ (Phase 2–3: $\le 0.20\text{ m/s}$; Phase 4: $\le 0.25\text{ m/s}$; Phase 5: $\le 0.35\text{ m/s}$).
    - Giữ `xy_goal_tolerance >= 0.15\text{ m}` để xe không bị kẹt gần đích do lệnh vận tốc nhỏ rơi vào deadband.

---

## 3. Bảng Checklist Thực thi Từng Giai đoạn (Phase 0 $\rightarrow$ Phase 5)

> [!WARNING]
> **Quy tắc Cổng Kiểm Soát (Gate Rule):**
> 1. Một Phase chỉ được phép bắt đầu khi **100% hạng mục của Phase liền trước đã tích `[x]` PASS** và có log/JSON lưu lại.
> 2. Hạng mục nào **FAIL** thì dừng lại khắc phục và chạy lại đúng hạng mục đó, tuyệt đối không bỏ qua.

---

### PHASE 0: Sẵn sàng Code, Build & Môi trường (Chạy trên Laptop + Pi 5, chưa cần xe)

| Mã | Trạng thái | Hạng mục kiểm tra | Lệnh thực thi / Kiểm chứng | Tiêu chí PASS định lượng | Ghi chú / Kết quả thực tế |
| :---: | :---: | :--- | :--- | :--- | :--- |
| **0.1** | - [ ] | Sửa dứt điểm 4 Blocker **B1–B4** và viết unit test cho `adam_spine_bridge.py` | `pytest robot_service/ROS2/scripts/test_adam_spine_bridge.py -v` | Test `/cmd_vel` $\rightarrow$ `CMD`, `STATE` $\rightarrow$ `/odom` + TF, lệnh cũ $>100\text{ ms}$ không lặp lại đều PASS; Claude review PASS. | |
| **0.2** | - [ ] | Kiểm tra biên dịch Firmware ESP32 (`D2_VEL`) | `pio run -e esp32dev` (hoặc Arduino CLI tương đương) | Biên dịch thành công `0 error`, lưu lại dung lượng RAM / Flash. | |
| **0.3** | - [ ] | Chạy toàn bộ bộ test tĩnh Firmware & Spine | `bash robot_service/firmware_esp32/tests/run_all_tests.sh && pytest robot_service/adam_spine/test_adam_spine.py -v` | `77/51200`, `23`, `21` (firmware) và `17 passed` (`adam_spine`) đều PASS 100%. | Đã PASS tĩnh ngày 11/11/2026 |
| **0.4** | - [ ] | Build ROS 2 workspace & Kiểm tra cây TF với `adam_spine.py --mock` | `colcon build --symlink-install` $\rightarrow$ chạy `adam_spine.py --mock` + `real_slam.launch.py` $\rightarrow$ `ros2 run tf2_tools view_frames` | Cây TF liền mạch `map -> odom -> base_footprint -> base_link -> laser_link -> laser_frame`; không có node nào dùng `use_sim_time: True`. | |
| **0.5** | - [ ] | Đồng bộ thời gian thực (NTP / Chrony) giữa Laptop và Raspberry Pi 5 | `chronyc tracking` trên cả Laptop và Pi 5 | Độ lệch đồng hồ hệ thống giữa Laptop và Pi 5 $< 5\text{ ms}$. | |

---

### PHASE 1: Kiểm định Phần cứng & PI Tốc độ trên Bàn Kê Bánh (`fw_bench.py`)

> [!CAUTION]
> **An toàn bắt buộc:** Kê cao 2 bánh chủ động của robot lên khỏi mặt sàn (bánh quay tự do trong không khí) từ mục **1.1** đến **1.7**.

| Mã | Trạng thái | Hạng mục kiểm tra | Lệnh thực thi | Tiêu chí PASS định lượng | Ghi chú / Thông số đo được |
| :---: | :---: | :--- | :--- | :--- | :--- |
| **1.1** | - [ ] | Nạp Firmware vào ESP32 & Kiểm tra `STATUS` | Nạp code, mở serial hoặc chạy `fw_bench.py` | `build = DUAL-C8-A1-PACKAGED-20261110`, `fault = 0`, `boot` ID ổn định (không bị reset khi mở cổng). | `boot = ...` |
| **1.2** | - [ ] | **Bench Step 1 & 2:** Handshake `TELEM 1` & Bám vận tốc $\pm 0.20\text{ m/s}$ | `python3 robot_service/ROS2/scripts/fw_bench.py --port /dev/ttyUSB0 --soak 60` | Tần số gói `$T` $\ge 45\text{ Hz}$, `crc_fail = 0`; sai số vận tốc trung bình mỗi bánh ở $+0.20\text{ m/s}$ và $-0.20\text{ m/s} \le 10\%$. | `v_l = ...`, `v_r = ...` |
| **1.3** | - [ ] | **Bench Step 3:** Xác nhận Ánh xạ Bánh xe Vật lý (`WHEEL_MAP`) | Quan sát bánh quay thực tế khi Step 3 cấp lệnh `+0.15 m/s` cho kênh Left, nhập `L` hoặc `R` vào terminal | Người vận hành xác nhận đúng bánh **Trái (`L`)** quay và telemetry trả về `abs(v_l) >= 0.10`, `abs(v_r) <= 0.03`. (Nếu ngược: đổi `--wheel-map m1_right`). | `wheel_map = ...` |
| **1.4** | - [ ] | **Bench Step 4:** Watchdog 150ms & Đo thời gian thả trôi $\tau$ (`coast_to_1_over_e_ms`) | Tự động trong `fw_bench.py` Step 4 | Ngắt lệnh `VEL` $\rightarrow$ trạng thái về `IDLE` trong $\le 450\text{ ms}$; ghi lại `coast_to_1_over_e_ms`. *(Nếu $\tau > 500\text{ ms}$ phải báo lại để tăng margin đảo chiều)*. | `coast_ms = ...` |
| **1.5** | - [ ] | **Bench Step 5:** Phản xạ phanh khẩn cấp `!` / `ESTOP` & Chốt khóa `RESET` | Tự động trong `fw_bench.py` Step 5 | Gửi `!` khi đang chạy $0.25\text{ m/s}$ $\rightarrow$ dừng trong $\le 250\text{ ms}$; gửi lại `VEL` phải bị từ chối cho tới khi gửi `RESET`. | |
| **1.6** | - [ ] | **Bench Step 6:** Soak Test 10 phút liên tục trên giá kê (`--soak 600`) | `python3 robot_service/ROS2/scripts/fw_bench.py --port /dev/ttyUSB0 --soak 600` | `tx_dropped = 0`, `t_seq_drops = 0`, `fault = 0`, `p95_dt_ms <= 50 ms`, tổng quãng đường tích phân sau chu kỳ đối xứng $\approx 0\text{ m}$. | `p95_dt_ms = ...` |
| **1.7** | - [ ] | Kiểm tra Đảo chiều liên tục $\pm 0.40\text{ m/s}$ (20 chu kỳ) | Cấp lệnh đảo chiều $+0.40 \leftrightarrow -0.40\text{ m/s}$ mỗi 3 giây trên giá kê | `0` lần lỗi `D2_VEL_REVERSAL` (`fault = 0`); ghi nhận thời gian chuyển tiếp qua 0. | `t_rev_ms = ...` |

---

### PHASE 2: Hạ Sàn, Teleop & Hiệu chuẩn Odometry / LiDAR (Chưa dùng SLAM / Nav2)

> [!NOTE]
> **Giới hạn tốc độ Phase 2:** Tối đa **$0.20\text{ m/s}$** tịnh tiến, **$0.50\text{ rad/s}$** góc quay. Luôn mở sẵn một terminal để bấm `Ctrl+C` hoặc gọi `/adam/estop`.

| Mã | Trạng thái | Hạng mục kiểm tra | Cách thực hiện | Tiêu chí PASS định lượng | Ghi chú / Thông số sau hiệu chuẩn |
| :---: | :---: | :--- | :--- | :--- | :--- |
| **2.1** | - [ ] | **Bench Step 7 (Trên sàn):** Kiểm tra cực tính Gyro Z khi xe quay thật | Đặt xe xuống sàn trống, chạy: `python3 robot_service/ROS2/scripts/fw_bench.py --port /dev/ttyUSB0 --floor-step7` | Xe xoay ngược chiều kim đồng hồ (CCW ~30°), `gz_mean > +0.05 rad/s`, góc tích phân Gyro Z $\ge +15^\circ$. | `deg_z = ...` |
| **2.2** | - [ ] | Teleop qua `/cmd_vel` $\rightarrow$ `adam_spine_bridge.py` ($\le 0.20\text{ m/s}$) | Chạy `adam_spine.py` + `adam_spine_bridge.py` + `teleop_twist_keyboard` | Nhấn tiến/trái/phải xe đi đúng chiều; thả phím xe dừng hẳn trong $\le 0.30\text{ s}$. | |
| **2.3** | - [ ] | **Hiệu chuẩn Đi thẳng 3.0 m** (Kiểm tra bán kính bánh $R$) | Dán băng dính mốc `0.0 m` và `3.0 m` trên sàn hành lang. Lái xe đi thẳng 3.0 m (lặp lại 5 lần), đối chiếu `/odom` | Sai số quãng đường `/odom` so với thước đo $\le 2\%$ ($\le 6\text{ cm}$); độ lệch ngang $< 5\text{ cm}$. *(Nếu lệch: hiệu chỉnh `WHEEL_RADIUS_M`)*. | $R_{\text{eff}} = \dots\text{ m}$ |
| **2.4** | - [ ] | **Hiệu chuẩn Quay tại chỗ $360^\circ$** (Kiểm tra khoảng cách 2 bánh $B$) | Đánh dấu hướng mũi xe dưới sàn, quay đúng 1 vòng $360^\circ$ (3 lần CW, 3 lần CCW), đọc góc yaw trên `/odom` | Sai số góc theo `/odom` $\le 3^\circ$/vòng; độ lệch giữa yaw Odometry và Gyro Z $\le 3^\circ$. *(Nếu lệch: hiệu chỉnh `TRACK_WIDTH_M`)*. | $B_{\text{eff}} = \dots\text{ m}$ |
| **2.5** | - [ ] | **Kiểm tra Đi hình vuông $2 \times 2\text{ m}$** (UMBmark rút gọn) | Lái xe đi theo hình vuông $2\text{ m} \times 2\text{ m}$ theo chiều CW và CCW quay về điểm xuất phát | Sai số đóng vòng tại điểm xuất phát $\le 10\text{ cm}$. | `err_cw = ...`, `err_ccw = ...` |
| **2.6** | - [ ] | **Kiểm tra Vị trí lắp LiDAR & Box Filter trên RViz2** | Mở RViz2 (`Fixed Frame = odom`, `Decay Time = 5s` cho `/scan_filtered`), cho xe xoay tại chỗ cạnh tường phẳng | Tường trên RViz2 đứng yên, không bị xoay hoặc nhòe quá $3\text{ cm}$; mặt phẳng quét LiDAR song song mặt sàn; không dính điểm ảo từ vỏ xe. | |
| **2.7** | - [ ] | **Kiểm tra Phản xạ An toàn Cứng (LiDAR Reflex & Stale Watchdog)** | Cho xe tiến chậm $0.15\text{ m/s}$: (a) Đặt vật cản cách mũi xe $0.15\text{ m}$; (b) Thử rút cáp USB LiDAR | (a) `min_laser_dist_m < 0.25m` $\rightarrow$ phát `!` và dừng xe ngay;<br>(b) Rút cáp LiDAR quá $0.50\text{ s}$ $\rightarrow$ bật cờ `LIDAR_DOWN (0x40)` và khóa cứng xe. | |

---

### PHASE 3: Quét Bản đồ Thực tế Hành lang (Real Hallway SLAM)

> [!NOTE]
> **Giới hạn tốc độ Phase 3:** Điều khiển xe mượt ở tốc độ **$0.15 - 0.20\text{ m/s}$**, dừng lại 2–3 giây tại các giao lộ/góc hành lang để `slam_toolbox` khớp scan.

| Mã | Trạng thái | Hạng mục kiểm tra | Cách thực hiện | Tiêu chí PASS định lượng | Ghi chú / Kết quả |
| :---: | :---: | :--- | :--- | :--- | :--- |
| **3.1** | - [ ] | Khởi chạy `slam_toolbox` với Odometry thực tế | `ros2 launch adam_bringup real_slam.launch.py` | `/map` cập nhật liên tục, tường thẳng, không xảy ra nhảy pose đột ngột (`map -> odom` jump $\le 0.20\text{ m}$). | |
| **3.2** | - [ ] | Quét khép kín vòng hành lang (Loop Closure) | Lái xe đi dọc hành lang và quay trở lại điểm xuất phát ban đầu | Loop closure kích hoạt thành công; tường ở điểm đầu không bị tách làm 2 lớp (không bị bóng ma). | |
| **3.3** | - [ ] | Đối chiếu kích thước Bản đồ với Thước đo thực tế | Dùng thước dây/thước laser đo 3 khoảng cách thực tế ($\ge 10\text{ m}$) ngoài hành lang và đo tương ứng trên RViz2 | Sai số kích thước giữa bản đồ `.pgm` và thực tế $\le 1\%$ (hoặc $\le 10\text{ cm}$ trên đoạn $10\text{ m}$). | `L1 = ...`, `L2 = ...`, `L3 = ...` |
| **3.4** | - [ ] | Rà soát vùng Cửa kính, Gương hoặc Bề mặt phản xạ | Kiểm tra trên bản đồ các vị trí tia LiDAR xuyên qua kính hoặc phản xạ gương | Ghi chú đầy đủ các vùng nhiễu; bổ sung keepout mask hoặc chỉnh sửa vật cản tĩnh nếu cần. | |
| **3.5** | - [ ] | Lưu Bản đồ Thực tế & Ghi nhận mã băm `SHA256` | `ros2 run nav2_map_server map_saver_cli -f /home/tinle/DATN/robot_service/ROS2/maps/iuh_x03_real_map && sha256sum /home/tinle/DATN/robot_service/ROS2/maps/iuh_x03_real_map.pgm` | Sinh đủ cặp file `iuh_x03_real_map.yaml` và `iuh_x03_real_map.pgm`; lưu mã `sha256` để ràng buộc với file Teachpoint. | `map_sha256 = ...` |

---

### PHASE 4: Định vị AMCL, Teachpoint Thực tế & Điều hướng Nav2 (Đoạn hành lang chuẩn)

> [!NOTE]
> **Giới hạn tốc độ Phase 4:** Tối đa **$0.25\text{ m/s}$**. Tất cả điểm Teachpoint phải được dạy trực tiếp trên bản đồ thực tế (`iuh_x03_real_map.yaml`) và dán băng dính đánh dấu dưới sàn để đo sai số.

| Mã | Trạng thái | Hạng mục kiểm tra | Cách thực hiện | Tiêu chí PASS định lượng | Ghi chú / Kết quả |
| :---: | :---: | :--- | :--- | :--- | :--- |
| **4.1** | - [ ] | Hội tụ định vị AMCL từ `initial_pose` | Khởi chạy `real_navigation.launch.py`, đặt xe tại trạm `home`, kiểm tra `/amcl_pose` | AMCL hội tụ trong $\le 10\text{ s}$; phương sai vị trí `covariance[0], covariance[7] <= 0.05 m²`; tia `/scan` bám khít tường bản đồ. | |
| **4.2** | - [ ] | **Dạy điểm (Teachpoint Recording)** trên bản đồ thực tế | Lái xe đến từng điểm đỗ trước cửa phòng (`home` + $\ge 5$ phòng), xoay đúng hướng mặt, ghi pose `map -> base_footprint` (`/amcl_pose`) vào `iuh_x03_real_waypoints.yaml` kèm `source_map_sha256` | Có tối thiểu 5 điểm Teachpoint hợp lệ; khoảng cách tới tường/cửa $\ge 0.45\text{ m}$ (ngoài vùng inflation); `adam_nav_bridge.py` từ chối nạp nếu lệch `source_map_sha256`. | |
| **4.3** | - [ ] | Điều hướng Nav2 tới từng Teachpoint đơn lẻ (10 lượt/điểm) | Gửi goal tới từng Teachpoint qua RViz / MQTT (`robot/navigation/goal`), đo khoảng cách từ tâm xe tới dấu băng dính dưới sàn khi báo `SUCCEEDED` | Tỷ lệ thành công $\ge 9/10$ lượt; sai số vị trí đỗ thực tế $\le 0.15\text{ m}$, sai số góc hướng mặt $\le 10^\circ$. | |
| **4.4** | - [ ] | Chạy chuỗi Waypoint liên hoàn qua toàn bộ Teachpoint (3 vòng) | Điều phối xe đi lần lượt qua tất cả các điểm Teachpoint rồi quay về `home` (3 vòng liên tiếp) | Hoàn thành 3 vòng không cần người can thiệp; `esp_fault = 0` trong suốt quá trình chạy. | |
| **4.5** | - [ ] | Kiểm tra Tự động Lách vật cản tĩnh (Static Obstacle) | Đặt thùng carton chắn giữa hành lang trên đường tới Teachpoint | Xe tự động lập lại đường đi vòng qua thùng carton với khoảng cách an toàn tối thiểu $\ge 0.25\text{ m}$ (hoặc dừng an toàn và báo trạng thái hợp lệ nếu lối đi bị chắn kín). | |
| **4.6** | - [ ] | Kiểm tra `ESTOP` giữa hành trình $\rightarrow$ `RESET_ESTOP` $\rightarrow$ Tiếp tục | Khi xe đang chạy tới Teachpoint, kích hoạt `ESTOP` $\rightarrow$ kiểm tra xe đứng yên $\rightarrow$ gọi `RESET_ESTOP` và gửi lại goal | Xe dừng trong $\le 0.30\text{ s}$; tuyệt đối không tự vọt đi khi chưa nhận lệnh goal mới sau `RESET_ESTOP`. | |
| **4.7** | - [ ] | Kiểm tra Hủy lệnh (`Cancel`) & Đổi đích giữa chừng (`Preempt`) | Gửi `robot/navigation/cancel` (và thử gửi đích mới) khi xe đang chạy giữa hành lang | Xe dừng êm trong $\le 0.30\text{ s}$, chuyển trạng thái MQTT sang `CANCELED` chuẩn xác, không bị trôi lệnh cũ. | |

---

### PHASE 5: Nghiệm thu Chạy Thực tế Toàn Hành lang (Full Hallway Deployment)

> [!NOTE]
> **Giới hạn tốc độ Phase 5:** Bắt đầu ở **$0.25\text{ m/s}$**, chỉ nâng lên **$0.35\text{ m/s}$** sau khi mục **5.1** đã PASS hoàn toàn ở $0.25\text{ m/s}$.

| Mã | Trạng thái | Hạng mục kiểm tra | Kịch bản nghiệm thu thực tế | Tiêu chí PASS định lượng | Ghi chú / Kết quả |
| :---: | :---: | :--- | :--- | :--- | :--- |
| **5.1** | - [ ] | Chạy tuyến dài toàn bộ hành lang ($\ge 10$ lượt khứ hồi) | Giao nhiệm vụ dẫn đường từ `home` đi tới các phòng xa nhất dọc hành lang rồi về `home` ($\ge 10$ lượt) | Tỷ lệ hoàn thành $\ge 9/10$ lượt; **0 lần va chạm** hoặc quệt tường. | |
| **5.2** | - [ ] | Tương tác Người đi bộ cắt ngang / Đi ngược chiều | Người đi bộ bước cắt ngang trước mũi xe hoặc đi ngược chiều trong hành lang hẹp | Xe chủ động giảm tốc/dừng hoặc lách tránh, giữ khoảng cách tối thiểu $\ge 0.40\text{ m}$ (hoặc phanh cứng khi $<0.25\text{ m}$); **0 lần chạm người**. | |
| **5.3** | - [ ] | Kiểm tra Độ bền Pin & Nhiệt độ 30 phút liên tục | Cho xe chạy tuần tra liên tục trong 30 phút, giám sát `v_bat_mv`, `esp_fault`, `tx_dropped`, `t_seq_drops` | Không phát sinh fault firmware; vận tốc bám không suy giảm quá $10\%$; điện áp pin không sụt gây brownout. | `v_bat_start = ...`, `v_bat_end = ...` |
| **5.4** | - [ ] | Kiểm tra Đứt kết nối Mạng / Tắt Wi-Fi đột ngột (Fail-Safe) | Đang chạy tự hành, ngắt kết nối Wi-Fi giữa Laptop và Pi 5 (hoặc tắt MQTT Broker) | Xe tự động dừng hẳn trong $\le 0.50\text{ s}$ (khi mất TCP bridge) hoặc hủy goal sau `mqtt_disconnect_grace_s`; khi mạng có lại xe **không** tự ý chạy tiếp. | |
| **5.5** | - [ ] | Khởi động lại Toàn hệ thống (Cold Reboot Persistence) | Tắt nguồn hoàn toàn Pi 5 + ESP32 + Laptop, bật lại từ đầu tại trạm `home` và chạy lại tuyến Teachpoint | Hệ thống tự kết nối lại cleanly; AMCL định vị đúng tại `home`; toàn bộ tọa độ Teachpoint vẫn khớp chính xác dưới sàn. | |
| **5.6** | - [ ] | Đóng gói Hồ sơ Nghiệm thu (Logs / JSON / Rosbag) | Lưu toàn bộ file JSON từ `fw_bench.py`, bản đồ thực tế, file `waypoints.yaml` và log các lần chạy | Đầy đủ minh chứng thực nghiệm cho báo cáo Đồ án Tốt nghiệp. | |

---

## 4. Nhật ký Kiểm thử & Xác nhận (Sign-off Log)

| Giai đoạn | Ngày kiểm tra | Người thực hiện | Kết quả (`PASS` / `FAIL`) | File Log / Minh chứng đính kèm |
| :--- | :---: | :---: | :---: | :--- |
| **Phase 0: Code & Bridge Readiness** | `..../..../2026` | | | |
| **Phase 1: Bench Kê Bánh (`fw_bench.py`)** | `..../..../2026` | | | |
| **Phase 2: Hạ Sàn & Hiệu chuẩn Odom/LiDAR** | `..../..../2026` | | | |
| **Phase 3: SLAM Bản đồ Thực tế** | `..../..../2026` | | | |
| **Phase 4: Teachpoint & Nav2 Đoạn ngắn** | `..../..../2026` | | | |
| **Phase 5: Chạy Thực tế Toàn Hành lang** | `..../..../2026` | | | |
