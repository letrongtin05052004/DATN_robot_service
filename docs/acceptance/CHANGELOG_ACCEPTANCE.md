# NHẬT KÝ KIỂM SOÁT THAY ĐỔI NGHIỆM THU (ACCEPTANCE CHANGELOG)

> Mọi thay đổi mã nguồn, tệp tham số (`params`), bản đồ (`map`) hoặc `waypoints` phát sinh **sau thời điểm đóng băng `acceptance-freeze-v1`** bắt buộc phải ghi nhận tại đây. Các hạng mục checklist chịu ảnh hưởng bởi thay đổi sẽ **mất hiệu lực** và phải chạy lại từ đầu.

| Ngày | Phiên bản / Tag | Commit | Mô tả thay đổi | Các ID bị ảnh hưởng (Phải chạy lại) | Trạng thái |
| :--- | :--- | :---: | :--- | :--- | :---: |
| `2026-12-08` | `acceptance-freeze-v1` | *(Ghi hash ngay khi tạo tag)* | Đóng băng bộ tiêu chuẩn nghiệm thu Chương 6 lần 1 (`NGHIEM_THU_CH6.md`, `LAYOUT_CHUONG_6.md`, `INDEX.md`, `evidence/LAB/`, `evidence/INCIDENT_1201/`, `tech_terms_whitelist.txt`). | Khởi tạo toàn bộ | Đã đóng băng |
| *(Dự kiến)* | `acceptance-freeze-v2` | *(TBD)* | Hoàn thành hạng mục phát triển `DEV-F0` (bộ phát hiện đầu vào không phải tiếng Việt + thông báo cố định) và/hoặc tinh chỉnh `StopZone`/tốc độ nếu `D6b` không đạt. | `F1–F4` (và `D6b/C3/C4/D1–D4` nếu sửa Nav2/StopZone) | Chưa thực hiện |
