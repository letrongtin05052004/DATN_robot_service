# NHẬT KÝ KIỂM SOÁT THAY ĐỔI NGHIỆM THU (ACCEPTANCE CHANGELOG)

> Mọi thay đổi mã nguồn, tệp tham số (`params`), bản đồ (`map`) hoặc `waypoints` phát sinh **sau thời điểm đóng băng `acceptance-freeze-v1`** bắt buộc phải ghi nhận tại đây. Các hạng mục checklist chịu ảnh hưởng bởi thay đổi sẽ **mất hiệu lực** và phải chạy lại từ đầu.

| Ngày | Phiên bản / Tag | Commit | Mô tả thay đổi | Các ID bị ảnh hưởng (Phải chạy lại) | Trạng thái |
| :--- | :--- | :---: | :--- | :--- | :---: |
| `2026-12-08` | `acceptance-freeze-v1` | `7fb748b` | Đóng băng bộ tiêu chuẩn nghiệm thu Chương 6 lần 1 (`NGHIEM_THU_CH6.md`, `LAYOUT_CHUONG_6.md`, `INDEX.md`, `evidence/LAB/`, `evidence/INCIDENT_1201/`, `tech_terms_whitelist.txt`). | Khởi tạo toàn bộ | Đã đóng băng |
| `2026-12-08` | `v1.1` | `3d82a14` | Đồng bộ `nav2_real_params.yaml` (`desired_linear_vel: 0.45`, `velocity_smoother.max_velocity: [0.45, 0.0, 1.25]`); cập nhật `D6b` (bypass planner qua `cmd_vel_smoothed`), `B3` (OCV $\ge 24,2\text{ V}$, PASS trước `PowerMonitor 20,0 V`), `C2` (đặt pose `home` qua Dashboard, cấm `global_localizer`), `C3` (`home <-> X03.06`, $\approx 38,6\text{ m}$/chiều), `A1` (`t = 2 s`), `E2/E3` ($< 55\text{ dB(A)}$), và khóa thứ tự `DEV-F0 -> freeze-v2 -> E & F`. | `B2, B3, C2–C5, D1–D5, D6b, E1–E5, F1–F4` *(chưa có lượt nào chạy trước v1.1)* | PASS R2-v1.1 |
| `2026-12-08` | `v1.2` | `b76c092` | Sửa `C4` đủ 15 điểm (`home` + 14 phòng trong `floor_x3_waypoints.yaml`) $\Rightarrow N = 45$ chặng, ngưỡng Wilson $\ge 42/45$; cập nhật mô tả `B2` (từ gốc `0,45 m/s`) và dòng ưu tiên `D6b` (`0` chạm, hở $\ge 3\text{ cm}$, chặn `D1–D5`); điền hash `3d82a14` cho `v1.1`. | `B2, C4` | Đã thay thế bởi `v2-lite` |
| `2026-12-08` | `acceptance-freeze-v2-lite` | `39121dd` | **Thay thế `v1.1`/`v1.2` sang bản rút gọn (`T1–T10`, lịch chạy 2 buổi) vì tính khả thi cho Khóa luận Đại học; chưa có lượt chạy nào theo `v1.x`.** Bỏ `DEV-F0` khỏi điều kiện chặn (xác định PV4 là giới hạn phạm vi). | Toàn bộ (`T1–T10`) | Đóng băng chính thức (PASS) |
| `2026-12-08` | `acceptance-freeze-v2` *(Hủy)* | — | **Hủy** — `DEV-F0` là tùy chọn, không chặn `T10` theo bản `v2-lite`. | Không | Đã hủy |
