# BÁO CÁO KẾT QUẢ THỬ NGHIỆM ĐIỀU HƯỚNG VÀ NÉ VẬT CẢN ĐỘNG (ADAM ROBOT)
**Thời điểm tạo:** 2026-10-31 17:51:30 (GMT+7)  
**Phiên bản hệ thống:** Nav2 Jazzy / Gazebo Harmonic / EKF + AMCL Localization  
**Cấu hình thuật toán điều khiển:** MPPI Controller + RotationShimController + Dynamic Speed Guard (V9 baseline)

---

## 1. Tóm tắt mục tiêu và tiêu chuẩn nghiệm thu
Dự án hoàn thành toàn bộ chuỗi nhiệm vụ điều khiển và né vật cản động (người đi bộ) cho robot ADAM trong môi trường mô phỏng tầng X03 Đại học Công nghiệp TP.HCM (IUH):
1. **Tuân thủ chuỗi điều khiển an toàn (Motion Chain):**
   $$\text{Planner} \longrightarrow \text{Controller (MPPI/RotationShim)} \longrightarrow \text{Velocity Smoother} \longrightarrow \text{Collision Monitor} \longrightarrow \text{Driver/Bridge} \longrightarrow \text{cmd\_vel}$$
   - Tuyệt đối không publish trực tiếp vào `/cmd_vel` từ script hay bypass collision monitor.
   - Dữ liệu Ground Truth từ Gazebo chỉ dùng cho mục đích đo đạc (audit độc lập sau khi robot đứng yên), không đưa vào vòng lặp điều khiển, định vị hay planner.
2. **Tiêu chuẩn né tránh vật cản động:**
   - Không va chạm vật lý (`robot_contacts = 0`).
   - Khoảng cách an toàn tối thiểu giữa footprint robot và người: $\text{clearance} \ge 10\text{ cm}$.
   - Xác nhận có hành động né chủ động (active lateral avoidance) khi đối đầu người đi bộ.
3. **Tiêu chuẩn độ chính xác đích đến và Homing:**
   - Sai lệch vị trí tại mọi điểm đến: $|\Delta X| \le 15\text{ cm}$, $|\Delta Y| \le 15\text{ cm}$.
   - Sai lệch góc hướng (yaw error): $|\Delta \text{yaw}| \le 5.0^\circ$.
4. **Bảo toàn hiện trạng bản đồ và vật cản tĩnh:**
   - Giữ nguyên vẹn 10 vật cản tĩnh ngẫu nhiên đã định vị (seed 31031, balcony center, PTN Cơ điện tử).
   - SHA256 bản đồ `iuh_x03_measured.pgm`: `ccee864b455c8a8f37ca0c6e4d29550e99b553855936edd44021af48970d73f5` (100% khớp).
   - SHA256 world `iuh_x03_world.sdf`: `17806d9120dd1b7f27e183e86581f15beed6419a73cfa072f33ff4490d63ea09` (100% khớp).

---

## 2. Kết quả kiểm thử vật cản động có kiểm soát (Controlled Dynamic Encounters)

### 2.1. Kịch bản đối đầu ngược chiều (`opposing`) — `dynamic_run15`
- **Tình huống:** Robot xuất phát từ Home $[8.0, 10.5]$, đi về phía Tây hành lang hướng tới `pho_truong_khoa_a` $[-1.25, 11.025]$. Mô hình người đi bộ (`adam_dynamic_opposing`) di chuyển ngược chiều từ $x=3.2$ tới $x=7.0$ dọc trục $y=11.025$.
- **Kết quả nghiệm thu:** **`PASS`** (`all_pass=true`)
- **Đặc tính né chủ động:**
  - `passed_while_person_moving`: `true`
  - Điểm giao cắt (Crossover): Robot tại $[5.998, 11.833]$, tốc độ $0.251\text{ m/s}$; Người tại $[6.022, 11.025]$.
  - Độ lệch bên (Lateral separation): $0.808\text{ m}$.
  - Thời gian dừng gần người: **$0.0\text{ s}$** (Robot chủ động bẻ lái sang mạn phải hành lang và vượt qua người liên tục mà không hề bị đứng khựng).
  - Khoảng cách an toàn tối thiểu với người: **$28.09\text{ cm} \ge 10\text{ cm}$**.
  - Khoảng cách với vách tĩnh/vật cản khi bẻ lái: **$8.69\text{ cm}$**.
  - Số va chạm vật lý: **0**.
- **Độ chính xác vị trí:**
  - Đích đến `pho_truong_khoa_a`: $\Delta X = +5.93\text{ cm}$, $\Delta Y = -0.10\text{ cm}$, $\Delta \text{yaw} = -0.33^\circ$ (ĐẠT).
  - Trạm xuất phát `home`: $\Delta X = +2.05\text{ cm}$, $\Delta Y = +4.36\text{ cm}$, $\Delta \text{yaw} = -0.71^\circ$ (ĐẠT).

### 2.2. Kịch bản cắt ngang (`crossing`) — `dynamic_run16`
- **Tình huống:** Robot di chuyển trên hành lang, người đi bộ cắt ngang hành lang từ $y=11.95$ sang $y=10.10$ tại $x=5.75$.
- **Kết quả nghiệm thu:** **`PASS`** (`all_pass=true`)
- **Đặc tính né tránh:**
  - Robot giảm tốc và dừng lịch thiệp ngắn ($1.02\text{ s}$) nhường đường cho người cắt ngang qua hành lang an toàn, sau đó tăng tốc mượt mà ($0.601\text{ m/s}$) tiếp tục hành trình.
  - Khoảng cách an toàn tối thiểu với người: **$33.04\text{ cm} \ge 10\text{ cm}$**.
  - Khoảng cách với vách tĩnh: **$23.56\text{ cm}$**.
  - Số va chạm vật lý: **0**.
- **Độ chính xác vị trí:**
  - Đích đến `pho_truong_khoa_a`: $\Delta X = +6.15\text{ cm}$, $\Delta Y = +0.51\text{ cm}$, $\Delta \text{yaw} = -0.41^\circ$ (ĐẠT).
  - Trạm xuất phát `home`: $\Delta X = -1.32\text{ cm}$, $\Delta Y = +4.49\text{ cm}$, $\Delta \text{yaw} = -0.46^\circ$ (ĐẠT).

---

## 3. Kết quả kiểm thử hồi quy tĩnh (Static Baseline Regression) — `static_run05`
Kiểm tra hiệu năng khi chỉ có 10 vật cản tĩnh trên hành trình `home` $\rightarrow$ `pho_truong_khoa_a` $\rightarrow$ `home`:
- **Đích `pho_truong_khoa_a`:** Thời gian di chuyển $22.01\text{ sim s}$, vận tốc trung bình $0.543\text{ m/s}$, vận tốc cực đại $0.602\text{ m/s}$, **0 recovery**, khoảng hở tĩnh tối thiểu $34.26\text{ cm}$, $\Delta X = +6.39\text{ cm}$, $\Delta Y = +0.34\text{ cm}$, $\Delta \text{yaw} = +0.09^\circ$.
- **Đích `home`:** Thời gian di chuyển $28.25\text{ sim s}$, vận tốc trung bình $0.542\text{ m/s}$, vận tốc cực đại $0.602\text{ m/s}$, **0 recovery**, khoảng hở tĩnh tối thiểu $19.92\text{ cm}$, $\Delta X = +1.24\text{ cm}$, $\Delta Y = +5.34\text{ cm}$, $\Delta \text{yaw} = +0.23^\circ$.
- **Kết luận:** Hệ thống di chuyển mượt mà, tốc độ ổn định $\approx 0.54\text{ m/s}$, sai số dưới $6.4\text{ cm}$, không có hiện tượng giật cục hay mắc kẹt tại vật cản tĩnh.

---

## 4. Kết quả kiểm thử đám đông ngẫu nhiên (Crowd Navigation) — `crowd_run01`
- **Môi trường:** 4 mô hình người đi bộ (`adam_dynamic_crowd_01..04`) hoạt động trực tuyến với giải thuật A*/LOS wander độc lập, tự động tránh vách tường, robot và lẫn nhau.
- **Tuyến đường đa điểm:** `home` $\rightarrow$ `pho_truong_khoa_a` $\rightarrow$ `ptn_do_luong` $\rightarrow$ `home`.
- **Kết quả tổng thể:** **`PASS`** (`all_pass=true`)
  - Khoảng cách an toàn tối thiểu với người bất kỳ trong toàn bộ đợt chạy: **$44.60\text{ cm} \ge 10\text{ cm}$**.
  - Tổng số va chạm với người đi bộ: **0**.
  - Cả 4 người đi bộ di chuyển tổng quãng đường $> 28\text{ m}$ mỗi người trong suốt phiên kiểm thử.
- **Độ chính xác chi tiết:**
  - `pho_truong_khoa_a`: $\Delta X = +4.56\text{ cm}$, $\Delta Y = +3.42\text{ cm}$, $\Delta \text{yaw} = +0.08^\circ$ (ĐẠT).
  - `ptn_do_luong`: $\Delta X = +1.46\text{ cm}$, $\Delta Y = +5.20\text{ cm}$, $\Delta \text{yaw} = -0.28^\circ$ (ĐẠT).
  - `home`: $\Delta X = +2.20\text{ cm}$, $\Delta Y = +7.16\text{ cm}$, $\Delta \text{yaw} = +0.08^\circ$ (ĐẠT).

---

## 5. Bảng tổng hợp thực đo sai số (Target vs Actual)
Dữ liệu trích xuất từ [TARGET_ACTUAL.md](TARGET_ACTUAL.md) cho tất cả các lượt chạy trong phiên hiện tại:

| Lượt kiểm thử | Điểm đến | $X$ đặt / thực / $\Delta$ (cm) | $Y$ đặt / thực / $\Delta$ (cm) | Yaw đặt / thực / $\Delta$ (°) | Nav2 Status | Đánh giá |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **dynamic_run15** | `pho_truong_khoa_a` | -125.00 / -119.07 / +5.93 | 1102.50 / 1102.40 / -0.10 | 90.00 / 89.67 / -0.33 | SUCCEEDED | **ĐẠT** |
| **dynamic_run15** | `home` | 800.00 / 802.05 / +2.05 | 1050.00 / 1054.36 / +4.36 | 180.00 / 179.29 / -0.71 | SUCCEEDED | **ĐẠT** |
| **dynamic_run16** | `pho_truong_khoa_a` | -125.00 / -118.85 / +6.15 | 1102.50 / 1103.01 / +0.51 | 90.00 / 89.59 / -0.41 | SUCCEEDED | **ĐẠT** |
| **dynamic_run16** | `home` | 800.00 / 798.68 / -1.32 | 1050.00 / 1054.49 / +4.49 | 180.00 / 179.54 / -0.46 | SUCCEEDED | **ĐẠT** |
| **static_run05** | `pho_truong_khoa_a` | -125.00 / -118.61 / +6.39 | 1102.50 / 1102.84 / +0.34 | 90.00 / 90.09 / +0.09 | SUCCEEDED | **ĐẠT** |
| **static_run05** | `home` | 800.00 / 801.24 / +1.24 | 1050.00 / 1055.34 / +5.34 | 180.00 / 180.23 / +0.23 | SUCCEEDED | **ĐẠT** |
| **crowd_run01** | `pho_truong_khoa_a` | -125.00 / -120.44 / +4.56 | 1102.50 / 1105.92 / +3.42 | 90.00 / 90.08 / +0.08 | SUCCEEDED | **ĐẠT** |
| **crowd_run01** | `ptn_do_luong` | 1103.50 / 1104.96 / +1.46 | 625.00 / 630.20 / +5.20 | 0.00 / 359.72 / -0.28 | SUCCEEDED | **ĐẠT** |
| **crowd_run01** | `home` | 800.00 / 802.20 / +2.20 | 1050.00 / 1057.16 / +7.16 | 180.00 / 180.08 / +0.08 | SUCCEEDED | **ĐẠT** |

*Tất cả 9/9 điểm đến thực nghiệm đều có $|\Delta X|, |\Delta Y| \le 7.16\text{ cm} \ll 15\text{ cm}$ và $|\Delta \text{yaw}| \le 0.71^\circ \ll 5^\circ$.*

---

## 6. Trạng thái hệ thống bàn giao cho người dùng
1. **Các tiến trình trực quan đang mở trên `DISPLAY=:1`:**
   - **RViz2:** Đang hiển thị trực quan bản đồ, costmap, đường đi dự báo và vị trí robot.
   - **Gazebo Harmonic GUI:** Mô phỏng 3D thời gian thực.
   - **Bảng điều khiển thử nghiệm thủ công (`ADAM — Tự kiểm tra tới phòng và về Home`):** Đang mở sẵn trên `DISPLAY=:1`, cho phép người dùng bấm gửi robot tới bất kỳ phòng nào, gọi về Home, hoặc bật/tắt nhóm người đi bộ.
2. **Trạng thái mô hình đám đông:**
   - Cả 4 mô hình người (`adam_dynamic_crowd_01..04`) đang ở trạng thái **tạm dừng (paused)** trong Gazebo. Người dùng có thể nhấn nút "Cho nhóm đi bộ" trên giao diện hoặc kích hoạt qua script bất cứ khi nào muốn kiểm tra thêm.
3. **Mã nguồn và cấu hình:**
   - Giữ nguyên bản gốc V9 đã kiểm chứng của `dynamic_speed_guard.py` (`eba0cdec77f7...`).
   - Tuyệt đối không thay đổi mã nguồn ngoài thư mục `ROS2/**`.
