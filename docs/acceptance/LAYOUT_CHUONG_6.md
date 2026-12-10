# LAYOUT CHƯƠNG 6: KẾT QUẢ THỰC NGHIỆM VÀ HƯỚNG PHÁT TRIỂN

- **Đề tài:** NGHIÊN CỨU, THIẾT KẾ VÀ CHẾ TẠO ROBOT DỊCH VỤ THÔNG MINH (SMART SERVICE ROBOT)
- **Đơn vị:** Khoa Công nghệ Cơ khí — Bộ môn Cơ điện tử — Đại học Công nghiệp TP.HCM (IUH)
- **GVHD:** TS. Lê Ngọc Trân
- **Liên kết Checklist nghiệm thu:** [NGHIEM_THU_CH6.md](NGHIEM_THU_CH6.md) *(bản `acceptance-freeze-v2-lite`, 10 bài thử `T1–T10`)*

---

## CHƯƠNG 6. KẾT QUẢ THỰC NGHIỆM VÀ HƯỚNG PHÁT TRIỂN

### 6.1. Kết quả thực nghiệm

- **Mở đầu — Khu vực thử nghiệm Tầng 3 tòa X (PV1):**
  - Sơ đồ mặt bằng Tầng 3 tòa X (chồng bản đồ `floor_x3_map.pgm` lên sơ đồ kiến trúc, đánh dấu 6 vạch mốc: `home`, `X03.01B`, `X03.03`, `X03.06`, `X03.09`, `X03.12`, vị trí đặt vật cản và đoạn đo vận tốc $10\text{ m}$).
  - Ảnh chụp thực tế hành lang Tầng 3 tòa X + 1 bảng ngắn dụng cụ đo & điều kiện đo (lux, dB nền, `git_commit`).

#### 6.1.1. Đánh giá hệ cơ khí của robot *(MT1 — chế tạo)*
- **a. Đánh giá vỏ robot (`T1`):** Ảnh chụp 4 góc; bảng so sánh 3 kích thước chính so với CAD (ngưỡng $\le \pm 2\%$ hoặc $\pm 5\text{ mm}$), chiều cao mặt quét LiDAR và khối lượng thực tế.
- **b. Đánh giá hệ truyền động cơ khí (`T1` + tiền nghiệm thu Lab):** Kết quả bench `fw_bench --soak 600` (`fault = 0`, `tx_dropped = 0`), đồ thị đáp ứng tốc độ PI; kèm bảng tóm tắt kết quả hiệu chuẩn/lab (`R_eff`, `B_eff`, `V4`, `V8`) ghi rõ là *giai đoạn tiền nghiệm thu*.

#### 6.1.2. Đánh giá hệ thống điện của robot *(MT1 — tính toán & MT2b — pin ≥ 2 giờ)*
- **a. Tín hiệu và nguồn cấp (`T1`):** Sơ đồ phân phối nguồn, điện áp rail 5V Pi khi tải nặng (ngưỡng $\ge 4,9\text{ V}$, `throttled = 0x0`), ảnh tủ điện/bo mạch.
- **b. Công suất tiêu thụ và kiểm chứng tính toán (`T2`):** Bảng so sánh dòng điện & công suất đo thực tế ở 3 mức (đứng yên, `0,30 m/s`, `0,60 m/s`) với tính toán Chương 3–4 và giải thích chênh lệch.
- **c. Thời gian hoạt động liên tục $\ge 2\text{ giờ}$ (`T4`):** Đồ thị điện áp pin $V_{\text{bat}}(t)$ trong 120 phút (OCV đầu $\ge 24,2\text{ V}$ $\rightarrow$ trước ngưỡng `PowerMonitor 20,0 V`), có đánh dấu pha tự hành và pha tương tác; khai báo Laptop là trạm mặt đất và ghi nhận thời gian hoạt động của Tablet trên thân robot.

#### 6.1.3. Đánh giá kết quả vận tốc robot đạt được *(MT2a — 0,3–0,6 m/s)*
- Bảng đo vận tốc thực tế $v = s/t$ qua video 60 fps trên đoạn $10\text{ m}$ hành lang X3 ở 3 setpoint `0,30 / 0,45 / 0,60 m/s` (5 lượt/mức, `T3`).
- Đồ thị $v_{\text{cmd}}$ so với $v_{\text{đo}}$ kèm sai số % *(nếu mức `0,60` chưa đạt $\ge 0,57\text{ m/s}$ thì báo cáo trung thực "đạt `0,30–x m/s`")*.

#### 6.1.4. Đánh giá kết quả điều khiển tự hành *(tại Tầng 3 tòa X — PV1 & PV2)*
- **a. Tự hành 2 điểm (`T5a`, `T5b`):** Kết quả khởi động nguội 3 lần đặt pose `home` qua Dashboard (cấm `global_localizer`) và 5 lượt khứ hồi `home` $\leftrightarrow$ `X03.06` (`~38,6 m`/chiều, 10 chặng ở `0,45 m/s`); ảnh thực tế song song Dashboard; bảng sai số vị trí & yaw đo bằng thước.
- **b. Tự hành đa điểm (`T5c`):** Kết quả 2 vòng `home` $\rightarrow$ 5 điểm (`X03.01B`, `X03.03`, `X03.06`, `X03.09`, `X03.12`) $\rightarrow$ `home` (12 chặng ở `0,45 m/s`), bảng sai số theo từng điểm. Kèm **1 đoạn ngắn về sự cố ngày `01/12`** (nguyên nhân dùng định vị toàn cục mù `global_localizer` trên hành lang dài có cửa kính, cách khắc phục đặt pose `home` qua Dashboard; số lần mất định vị trong `T5`: *chờ số đo thực tế*).
- **c. Xử lý tránh vật cản tĩnh (`T6`):** Chuỗi ảnh thực tế lách thùng carton (giữa hành lang & sát tường, `5 + 5 = 10` lượt) đặt song song `local_costmap` và quỹ đạo; bảng tỷ lệ thành công (đối chiếu ngưỡng `10/10` không chạm), khe hở mép vỏ đo bằng thước và sai số về đích (*chờ số đo thực tế*). Ghi chú giới hạn của LiDAR 2D với vật cản thấp hơn mặt phẳng quét.
- **d. An toàn: E-stop, phanh chống va chạm, mất Wi-Fi (`T7`):** Quãng dừng E-stop ở `0,45` & `0,60 m/s`, thử nghiệm phanh `collision_monitor` bypass planner (đối chiếu ngưỡng `0` chạm, khe hở $\ge 3\text{ cm}$), và fail-safe mất Wi-Fi (*chờ số đo thực tế*).

#### 6.1.5. Đánh giá khả năng tương tác và giao tiếp về các kiến thức liên quan đến Khoa Công nghệ Cơ khí – IUH *(MT1, PV3 & PV4 — đã chốt layout Word)*
- **a. Kiểm nghiệm nhận diện và biểu đạt cảm xúc (`T8`, `T9`):**
  - *Bảng 6.1. Kết quả kiểm nghiệm nhận diện và biểu đạt cảm xúc* (3 cột: `Nội dung kiểm nghiệm | Cách thực hiện | Kết quả`): nhận diện cảm xúc (2 người $\times$ 4 trạng thái $\times$ 5 lần = `40` mẫu, `t = 2 s`, không loại mẫu), đồng bộ biểu cảm Tablet & TTS (`20` sự kiện), độ trễ cập nhật biểu cảm (`10` sự kiện, video 60 fps), quay hướng mặt `Face-Orient` (`30°, 60°, 90°`).
  - Ảnh chụp thực tế sinh viên tương tác + biểu cảm trên màn hình Tablet.
- **b. Kiểm nghiệm vấn đáp kiến thức Khoa Công nghệ Cơ khí – IUH (`T10`):**
  - *Bảng 6.2. Kết quả kiểm nghiệm vấn đáp theo nhóm câu hỏi* (4 cột: `Nhóm câu hỏi | Số câu | Tiêu chí đạt | Kết quả`, tổng `38` câu: 20 câu Khoa Cơ khí, 5 câu thuật ngữ kỹ thuật, 5 câu ngoài phạm vi, 5 câu tiếng Anh/ngoại ngữ, 3 câu dự phòng cục bộ `Qwen2.5:3b`).
  - *Bảng 6.3. Một số ví dụ hỏi – đáp thực tế của robot ADAM* (4 ví dụ tiêu biểu) + đoạn kết luận ngắn + ảnh chụp thực tế.

---

### 6.2. Kết luận

#### 6.2.1. Đánh giá kết quả thử nghiệm hoạt động của hệ thống *(Theo mẫu CDT12)*
- Bảng gồm 4 cột: `Mục tiêu / Phạm vi | Số lần thử (N) | Số lần đạt (k) | Đánh giá`, tổng hợp 10 dòng `T1–T10`.
- Kèm câu kết chuẩn: *"Với N nhỏ, kết quả chỉ khẳng định đạt trong điều kiện thử nghiệm, chưa phải độ tin cậy thống kê."*

#### 6.2.2. Đánh giá kết quả điều khiển và hạn chế của hệ thống *(Theo mẫu CDT12)*
- Bảng gồm 3 cột: `Mục tiêu / Phân hệ | Kết quả đạt được (%, TB, max) và nguyên nhân lỗi | Đánh giá`.
- **Đoạn Hạn chế (viết dựa trên số liệu thực tế):** Độ trễ hội thoại, phụ thuộc Laptop trạm mặt đất và Wi-Fi, giới hạn mặt phẳng quét của LiDAR 2D, và mất Internet hoàn toàn thì STT không hoạt động.

---

### 6.3. Hướng phát triển đề tài

- **6.3.1. Hệ thống cơ khí:** Cản va chạm vật lý (bumper switch), trạm sạc tự động (docking), cơ cấu pin thay nhanh.
- **6.3.2. Hệ thống điều khiển và AI:** Thay Laptop bằng máy tính nhúng trên robot, camera độ sâu (RGB-D/ToF) cho vật cản thấp, tránh vật cản động, mảng micro (mic array), STT offline giảm độ trễ và phát hiện ngôn ngữ chuyên biệt.
