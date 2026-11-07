# HỒ SƠ BÀN GIAO KỸ THUẬT DỨT ĐIỂM: GRAND TOUR & SUITE ĐỘNG IUH X03
> **Dành cho Claude Code / Codex CLI trong phiên làm việc mới.**
> **Mục tiêu:** Không tốn token đọc lại toàn bộ mã nguồn và log lịch sử. Đọc file này là biết chính xác 100% bản chất lỗi, vị trí file, dòng code và các bước làm dứt điểm để ký nghiệm thu.
> **Thời điểm lập:** 2026-11-05 23:00 (Giờ hệ thống).

---

## 1. TRẠNG THÁI HIỆN TẠI & LÝ DO CHƯA NGHIỆM THU
Robot ADAM đã chạy thành công thực tế cả chặng liên hoàn ~94.5m trên tầng 3 IUH X03 (8 hộp tĩnh `S1–S8` + 5 tình huống người động `D1–D5`).
Tuy nhiên, **Claude từ chối ký biên bản** tại `outputs/grand_tour_design/claude_review_grand_tour.md` và `outputs/comprehensive_acceptance_20261104/claude_final_review_official.md` vì **4 nhóm lỗi cụ thể**:

1. **Lỗi quy trình (Vi phạm tính toàn vẹn Manifest):**
   - Đổi code sau giờ khóa (`locked_at: 17:22`, nhưng file bị sửa tới `19:13`).
   - Bỏ sót 6/9 thư mục chạy thử trong bảng báo cáo (chọn lọc kết quả tốt thay vì chạy 3 vòng liên tục trên 1 cấu hình đóng băng).
2. **Lỗi Frame Tọa độ (Nguyên nhân hộp tĩnh hở 7.6 – 8.5 cm < 10.0 cm):**
   - `run_grand_tour.py` (dòng 157) và `grand_tour_director.py` (dòng 115) lấy vị trí robot từ TF `map -> base_footprint` (bị drift AMCL), trong khi tọa độ hộp `S1–S8` tính theo hệ **Gazebo `world`**. Việc lệch hệ quy chiếu tạo ra sai số ảo ~2 – 4 cm, làm khoảng hở bị tính tụt xuống < 10 cm dù vật lý thực tế không chạm.
3. **Lỗi Điểm Cập Bến Home (Sai số Home 14.5 – 16.8 cm > 10.0 cm):**
   - Lộ trình đặt thêm checkpoint tiếp cận `P09_HomeApproach (8.0, 11.025)` đi vuông góc về `P10_Home (8.0, 10.5)` ở cự ly chỉ 0.525m, làm bộ điều khiển `SimpleGoalChecker` ngắt sớm khi chạm ngưỡng `xy_goal_tolerance`.
4. **Bộ chấm `grand_tour_metrics.py` chưa đồng bộ tiêu chí khóa:**
   - Đang dùng ngưỡng lỏng (`min_box_clearance >= 0.05` thay vì `0.10`, Home `<= 12.0` thay vì `<= 10.0`).
   - Chưa gọi các hàm metric đã khóa trong `scripts/test_dynamic_navigation.py` (`crossing_yield_metrics`, `following_yield_metrics`, `balcony_yield_metrics`, `speed_audit`).

---

## 2. BẢNG TRA CỨU FILE CẦN XỬ LÝ (CHỈ CẦN SỬA ĐÚNG CÁC VỊ TRÍ NÀY)

| # | File cần sửa | Vị trí / Dòng | Hành động sửa cụ thể |
|---|---|---|---|
| **1** | `scripts/run_grand_tour.py` | Dòng 155–170 (`log_pose`) | Đổi việc đọc TF `map -> base_footprint` sang nhận trực tiếp pose từ topic Gazebo `/world/iuh_x03_world/dynamic_pose/info` (giống như `run_long_static_test.py` đã làm). Thêm cờ `--no-video` (vẫn bật GUI RViz/Gazebo trên `DISPLAY=:1`, bỏ qua `ffmpeg`). |
| **2** | `scripts/grand_tour_director.py` | Dòng 113–123 (`get_robot_pose`) | Lấy pose robot từ topic Gazebo `dynamic_pose/info` thay vì TF AMCL để đồng nhất hệ quy chiếu `world` với các vật cản và actor. |
| **3** | `scripts/grand_tour_scenario.py` | Dòng 43–45, 57–59, 163–165 | **Bỏ checkpoint thừa `P09_HomeApproach`** (kết thúc vòng CCW ở `P08_NE`, vòng CW ở `P10_CW_NE` rồi dùng lệnh dock `go('home')` có refresh costmap). Tại R1/R2: đặt spawn `D2` ở `(-2.0, 11.025)` để cách đều `S1 (+2.0)` và `S2 (-6.0)` đúng $\ge 3.5\text{ m}$. |
| **4** | `scripts/grand_tour_metrics.py` | Dòng 127, 154, 217–238 | Khôi phục tiêu chí cứng: `home_err_cm <= 10.0`, `min_box_clearance >= 0.10`. Import và gọi lại các hàm đánh giá đã khóa từ `test_dynamic_navigation.py`. |
| **5** | `src/adam_corridor_controller/include/adam_corridor_controller/detour_gate_logic.hpp` | Dòng 278–286 | Tích lũy vận tốc người dọc hành lang qua cửa sổ trượt ~0.5s thay vì hiệu 2 tick liên tiếp để tránh xung đột tần số giữa BT 20 Hz và topic body 8 Hz. |

> [!CAUTION]
> **Tuyệt đối KHÔNG đụng vào các file sau (đã khóa hash theo hợp đồng):**
> - `src/adam_bringup/config/nav2_iuh_centered.yaml` (Hash SHA256: `86a2b47cd7e8fe8d4af9bb266b4341ffbc815b6b9366832b41ce866fc45f44ce`)
> - `build/adam_corridor_controller/libadam_predictive_critic.so`
> - `build/adam_corridor_controller/libadam_dynamic_prediction_layer.so`
> - Không dời 8 hộp `S1–S8` để làm đẹp số liệu.

---

## 3. CHECKLIST 4 BƯỚC ĐỂ PHIÊN CHAT MỚI THỰC HIỆN NGAY

### Bước 1: Áp dụng các chỉnh sửa trên (5 file ở mục 2)
- Không sửa file nào khác ngoài 5 file này.
- Chạy unit test kiểm tra:
  ```bash
  PYTHONPATH=/home/tinle/DATN/robot_service/ROS2/scripts pytest -v /home/tinle/DATN/robot_service/ROS2/tests/test_*.py
  ```

### Bước 2: Khóa Manifest chính thức
- Tạo lại file `outputs/grand_tour_design/GRAND_TOUR_MANIFEST.json` ghi nhận:
  - SHA256 thật và mtime thật của 5 file trên.
  - Timestamp `locked_at` lấy theo thời gian thực trước khi bấm chạy.
  - Tiêu chí chuẩn: $M_1 \le 10\text{ cm}$, $M_2 \ge 0.10\text{ m}$, $M_3 \le 1.15 \times L_0$, $M_4 \le 420\text{ s}$, $M_5 \ge 0.5\text{ m/s}$.

### Bước 3: Chạy phiên 3 vòng liên tiếp duy nhất
- Lệnh chạy (người dùng xem trực tiếp trên màn hình `:1` qua RViz + Gazebo):
  ```bash
  cd /home/tinle/DATN/robot_service/ROS2
  DISPLAY=:1 python3 scripts/run_grand_tour.py --rounds 1 2 3 --no-video
  ```
- **Quy tắc nghiệm thu:** Chạy liên tục $R_1 \to R_2 \to R_3$. Tuyệt đối không chỉnh sửa bất kỳ file nào trong lúc chạy. Nếu có vòng fail, bắt buộc reset đếm lại từ đầu.

### Bước 4: Lập bảng minh bạch toàn bộ 10 lần chạy & gửi Claude ký
- Chạy script chấm điểm `grand_tour_metrics.py` trên thư mục mới nhất.
- Báo cáo phải bao gồm bảng minh bạch tất cả các lần chạy trước (`172223`, `173021`, `174125`, `174412`, `175525`, `182812`, `184421`, `185743`, `191509` và phiên chạy mới).
- Gọi lệnh yêu cầu Claude co-sign:
  ```bash
  /home/tinle/DATN/scripts/ask_claude.sh "Đã hoàn thành 3 vòng Grand Tour liên tiếp trên cấu hình đóng băng duy nhất, đáp ứng đủ 7 điều kiện. Xin review diff và ký nghiệm thu."
  ```
