# CHỈ MỤC HỒ SƠ MINH CHỨNG NGHIỆM THU — ROBOT ADAM (SSR)

- **Ngày khởi tạo & đóng băng lần 1:** `2026-12-08` (`acceptance-freeze-v1`)
- **Commit mã nguồn cơ sở:** `54a40a5`
- **Quy ước lưu trữ:** Mỗi hạng mục trong [NGHIEM_THU_CH6.md](../NGHIEM_THU_CH6.md) lưu toàn bộ dữ liệu thô (`CSV`, `JSON`, `JSONL`, ảnh, video) cùng `run_meta.json` vào thư mục `docs/acceptance/evidence/<ID>/`.

> [!WARNING]
> **Ghi nhận trung thực về dữ liệu bị mất:** Các file minh chứng bench Firmware Phase 1 cũ (`/tmp/bench_phase1_600s.json`, `/tmp/bench_step5.json`, `/tmp/phase1_7_reversal.json` được nhắc trong `checklist_real.md`) **đã bị mất dữ liệu** do nằm trong `/tmp/`. Do đó hạng mục **`G3`** đã được nâng lên mức **bắt buộc (P0)** để chạy lại và lưu đầy đủ vào `docs/acceptance/evidence/G3/`.

---

## 1. Minh chứng Tiền nghiệm thu Phòng Lab (`LAB/` — đã sao chép vào repo)

Chi tiết checksum nằm tại [LAB/SHA256SUMS.txt](LAB/SHA256SUMS.txt).

| File trong repo | Nội dung | Phục vụ | Nguồn gốc (Đường dẫn gốc & Ngày sao chép) |
| :--- | :--- | :--- | :--- |
| `LAB/v3_10turns_task3247.json` | 10 vòng xoay $360^\circ$ tại chỗ với `Pivot Center Hold` (Lab) | Tiền nghiệm thu 6.1.1(c) | `~/.gemini/antigravity/brain/39bfa85f-c6bd-4afc-b491-19eb87b4ef46/scratch/v3_10turns_task3247.json` (sao chép `2026-12-08`) |
| `LAB/v4_pass_task3679.json`, `LAB/v4_pass_repeat_task3690.json`, `LAB/v4_final_task3666.json`, `LAB/v4_pass_task3578.json`, `LAB/v4_pi_local_task3444_mech_log.json` | Đi thẳng $2,0\text{ m}$ & UMBmark $2,0 \times 1,5\text{ m}$ (Lab) | Tiền nghiệm thu 6.1.1(c), 6.1.6.1 | `~/.gemini/antigravity/brain/39bfa85f-c6bd-4afc-b491-19eb87b4ef46/scratch/v4_*.json` (sao chép `2026-12-08`) |
| `LAB/v5_scan_audit_task3303.json` | Kiểm định đồng bộ `/scan` và `/odom` (`SCAN2 t_mid`) & tay đòn LiDAR (Lab) | Tiền nghiệm thu 6.1.1(c) | `~/.gemini/antigravity/brain/39bfa85f-c6bd-4afc-b491-19eb87b4ef46/scratch/v5_scan_audit_task3303.json` (sao chép `2026-12-08`) |
| `LAB/v8_3laps_pass_task3760.json`, `LAB/v8_live_nav2_log.jsonl` | Tự hành 3 vòng liên tiếp `home -> diem_1 -> diem_2 -> home` (Lab) | Tiền nghiệm thu 6.1.6.1 | `~/.gemini/antigravity/brain/39bfa85f-c6bd-4afc-b491-19eb87b4ef46/scratch/v8_*` (sao chép `2026-12-08`) |
| `LAB/p45_obstacle_audit.json` | Tự hành tránh vật cản tĩnh 11/11 lượt trong phòng lab | Tiền nghiệm thu 6.1.7 | `~/.gemini/antigravity/brain/39bfa85f-c6bd-4afc-b491-19eb87b4ef46/scratch/p45_obstacle_audit.json` (sao chép `2026-12-08`) |
| `LAB/p46_estop_audit.json` | Thử nghiệm phanh khẩn cấp `ESTOP` & `RESET_ESTOP` trong phòng lab | Tiền nghiệm thu 6.1.8 | `~/.gemini/antigravity/brain/39bfa85f-c6bd-4afc-b491-19eb87b4ef46/scratch/p46_estop_audit.json` (sao chép `2026-12-08`) |
| `LAB/floor_x3_map_clean.png`, `LAB/floor_x3_overlay_check.png`, `LAB/floor_x3_teachpoints_check.png` | Ảnh bản đồ sạch và bố trí 12 teachpoint Tầng 3 tòa X | Cơ sở quy hoạch 6.1.0, 6.1.6.2 | `~/.gemini/antigravity/brain/39bfa85f-c6bd-4afc-b491-19eb87b4ef46/scratch/floor_x3_*.png` (sao chép `2026-12-08`) |

## 2. Minh chứng Sự cố Định vị X3 ngày `01/12` (`INCIDENT_1201/`)

Chi tiết checksum nằm tại [INCIDENT_1201/SHA256SUMS.txt](INCIDENT_1201/SHA256SUMS.txt).

| File trong repo | Nội dung | Phục vụ | Nguồn gốc (Đường dẫn gốc & Ngày sao chép) |
| :--- | :--- | :--- | :--- |
| `INCIDENT_1201/current_slam_x3.png` | Ảnh trạng thái quét SLAM X3 ban đầu (nhiễu hành lang dài) | Phân tích sự cố 6.1.6.5 | `~/.gemini/antigravity/brain/39bfa85f-c6bd-4afc-b491-19eb87b4ef46/scratch/current_slam_x3.png` (sao chép `2026-12-08`) |
| `INCIDENT_1201/floor_x3_attempt2.png` | Ảnh bản đồ X3 lần quét thử nghiệm 2 | Phân tích sự cố 6.1.6.5 | `~/.gemini/antigravity/brain/39bfa85f-c6bd-4afc-b491-19eb87b4ef46/scratch/floor_x3_attempt2.png` (sao chép `2026-12-08`) |
| `INCIDENT_1201/floor_x3_raw.png` | Ảnh bản đồ X3 thô trước khi xử lý nhiễu cửa kính & keepout | Phân tích sự cố 6.1.6.5 | `~/.gemini/antigravity/brain/39bfa85f-c6bd-4afc-b491-19eb87b4ef46/scratch/floor_x3_raw.png` (sao chép `2026-12-08`) |

## 3. Minh chứng Nghiệm thu Chính thức tại Tầng 3 tòa X (`T1/` – `T10/`, bản `v2-lite`)

| Thư mục | Bài thử | Trạng thái |
| :--- | :--- | :---: |
| `T1/` | Cơ khí, điện & `fw_bench --soak 600` *(chạy lại do mất `/tmp/`)* | `[ ]` Chưa chạy |
| `T2/` | Kiểm chứng tính toán (dòng điện ở 3 mức) | `[ ]` Chưa chạy |
| `T3/` | Vận tốc $v = s/t$ (`0,30 / 0,45 / 0,60 m/s`, 15 lượt) | `[ ]` Chưa chạy |
| `T4/` | Xả pin liên tục $\ge 120$ phút (lồng `T5, T6, T8, T9, T10`) | `[ ]` Chưa chạy |
| `T5/` | Tự hành tại X3 (`0,45 m/s`: 3 cold start + 22 chặng) | `[ ]` Chưa chạy |
| `T6/` | Tránh vật cản tĩnh tại X3 (10 lượt thùng carton) | `[ ]` Chưa chạy |
| `T7/` | An toàn: E-stop, `collision_monitor` bypass planner, mất Wi-Fi | `[ ]` Chưa chạy |
| `T8/` | Nhận diện cảm xúc người thật tại X3 (5 SV $\times$ 4 lớp $\times$ 3 = 60 mẫu) | `[ ]` Chưa chạy |
| `T9/` | Biểu đạt cảm xúc (20 sự kiện, 10 đo trễ, 3 góc `face-orient`) | `[ ]` Chưa chạy |
| `T10/` | Vấn đáp Khoa Cơ khí & Tiếng Việt tại X3 (38 câu) | `[ ]` Chưa chạy |
