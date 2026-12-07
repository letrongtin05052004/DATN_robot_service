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

## 3. Minh chứng Nghiệm thu Chính thức tại Tầng 3 tòa X (`<ID>/`)

| Thư mục | Hạng mục | Trạng thái |
| :--- | :--- | :---: |
| `G1/` – `G5/` | Cơ khí, điện, **G3 bench firmware (P0 — chạy lại do mất `/tmp/`)**, teleop, kiểm chứng tính toán | `[ ]` Chưa chạy |
| `B1/` – `B4/` | Vận tốc $0,3 - 0,6\text{ m/s}$ (P0), Xả pin $\ge 120$ phút (P0), Công suất | `[ ]` Chưa chạy |
| `C1/` – `C5/` | Bản đồ X3, Cold start (P0), Tự hành 2 điểm & đa điểm X3 $\ge 39$ chặng (P0), Định vị | `[ ]` Chưa chạy |
| `D1/` – `D8/` | Tránh vật cản tĩnh thành đứng X3 (P1), `D2b` ghế, **`D6`/`D6b` ESTOP & StopZone (P0)**, `D7`/`D7b` mất Wi-Fi, `D8` người cắt ngang | `[ ]` Chưa chạy |
| `A0/` – `A5/` | Phiếu đồng thuận, Cảm xúc người thật X3 (P1), Biểu đạt, Face-orient ($N=12$), Likert | `[ ]` Chưa chạy |
| `E1/` – `E5/` | Vấn đáp Khoa Cơ khí X3 (P1, nguồn FME), Ngoài phạm vi, Đối kháng, Phân rã độ trễ, Fallback mất LLM cloud | `[ ]` Chưa chạy |
| `F1/` – `F4/` | Chỉ hỗ trợ tiếng Việt (P0 — chạy sau `DEV-F0`): Anh, Trung/Nhật/Hàn, Trộn thuật ngữ, Audit | `[ ]` Chưa chạy |
| `H4/` | Video demo tổng hợp 3–5 phút tại Tầng 3 tòa X | `[ ]` Chưa chạy |
