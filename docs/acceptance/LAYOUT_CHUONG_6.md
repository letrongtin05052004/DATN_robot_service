# LAYOUT CHƯƠNG 6: KẾT QUẢ THỰC NGHIỆM VÀ HƯỚNG PHÁT TRIỂN (BẢN GỌN)

- **Đề tài:** Thiết kế, tính toán và chế tạo mô hình Smart Robot Service (SSR) — Robot ADAM
- **Đơn vị:** Khoa Công nghệ Cơ khí — Bộ môn Cơ điện tử — Đại học Công nghiệp TP.HCM (IUH)
- **Tham chiếu bố cục:** Bám gọn gàng theo mẫu khóa luận điểm cao `CDT12` (IUH) và ánh xạ trực tiếp tới 10 bài thử `T1–T10` trong [NGHIEM_THU_CH6.md](NGHIEM_THU_CH6.md).

---

## CHƯƠNG 6. KẾT QUẢ THỰC NGHIỆM VÀ HƯỚNG PHÁT TRIỂN

### 6.1. Kết quả thực nghiệm

- **Phần mở đầu (Khu vực & điều kiện thử nghiệm):**
  - Sơ đồ mặt bằng Tầng 3 tòa X (chồng bản đồ `floor_x3_map.pgm` lên sơ đồ kiến trúc, đánh dấu `home`, 5 điểm teachpoint `X03.01B / X03.03 / X03.06 / X03.09 / X03.12`, vị trí đặt vật cản và đoạn đo tốc độ $10\text{ m}$).
  - Ảnh chụp thực tế hành lang Tầng 3 tòa X.
  - 1 bảng tóm tắt dụng cụ đo (thước, laser, camera 60 fps, VOM/ampe kìm, lux, dB) và điều kiện đo (lux, dB nền, `git_commit`).

#### 6.1.1. Đánh giá hệ cơ khí và điện *(Nguồn: `T1`, `T2` + tiền nghiệm thu Lab)*
- **(a) Vỏ và khung mô hình:** Ảnh chụp 4 góc; bảng so sánh 3 kích thước chính so với CAD ($\le \pm 2\%$ hoặc $\pm 5\text{ mm}$), chiều cao mặt quét LiDAR và khối lượng thực tế.
- **(b) Hệ truyền động:** Kết quả `fw_bench --soak 600` (`fault = 0`, `tx_dropped = 0`), đồ thị đáp ứng tốc độ PI.
- **(c) Hệ thống lái vi sai:** Thông số hiệu chuẩn `R_eff`, `B_eff` và 1 bảng tóm tắt kết quả phòng lab (`V4`, `V8` — ghi rõ là *giai đoạn tiền nghiệm thu*).
- **(d) Hệ thống điện và nguồn cấp:** Sơ đồ nguồn, điện áp rail 5V Pi khi tải nặng ($\ge 4,9\text{ V}$, `throttled = 0x0`), ảnh tủ điện/bo mạch.
- **(e) Kiểm chứng tính toán thiết kế (`T2`):** Bảng so sánh dòng điện & công suất đo ở 3 mức (đứng yên, `0,30 m/s`, `0,60 m/s`) với tính toán Chương 3–4 và giải thích chênh lệch.

#### 6.1.2. Thực nghiệm vận tốc và thời gian hoạt động *(Nguồn: `T3`, `T4` — Mục tiêu 2)*
- **Vận tốc thực tế (`T3`):** Bảng đo $v = s/t$ qua video 60 fps tại 3 mức `0,30 / 0,45 / 0,60 m/s` (5 lượt/mức); đồ thị $v_{\text{cmd}}$ so với $v_{\text{đo}}$.
- **Thời gian hoạt động liên tục (`T4`):** Đồ thị điện áp pin $V_{\text{bat}}(t)$ trong 120 phút (OCV đầu $\ge 24,2\text{ V}$ $\rightarrow$ trước ngưỡng `PowerMonitor 20,0 V`), có đánh dấu pha tự hành và pha tương tác; ghi rõ Laptop là trạm mặt đất và Tablet hoạt động suốt 120 phút.

#### 6.1.3. Thực nghiệm tự hành tại Tầng 3 tòa X *(Nguồn: `T5` — Phạm vi 1)*
- Kết quả khởi động nguội 3 lần đặt pose `home` qua Dashboard (`T5a`).
- Kết quả tự hành 2 điểm (`home` $\leftrightarrow$ `X03.06`, 10 chặng) và đa điểm (5 phòng, 12 chặng) ở `0,45 m/s`: ảnh thực tế đặt song song giao diện Dashboard/RViz2; bảng sai số vị trí & yaw đo bằng thước tại từng điểm.
- **Một đoạn ngắn phân tích sự cố ngày `01/12`:** Nguyên nhân (định vị toàn cục mù `global_localizer` trên hành lang dài có cửa kính — minh chứng tại `evidence/INCIDENT_1201/`) và hiệu quả khắc phục (đặt pose `home` qua Dashboard; số lần mất định vị trong `T5`: *chờ số đo thực tế*).

#### 6.1.4. Thực nghiệm tránh vật cản tĩnh và an toàn *(Nguồn: `T6`, `T7` — Phạm vi 2)*
- Chuỗi ảnh thực tế lách thùng carton (giữa hành lang & sát tường) đặt song song `local_costmap` và quỹ đạo; bảng tỷ lệ thành công (đối chiếu ngưỡng: `10/10` không chạm), khe hở mép vỏ đo bằng thước và sai số về đích (`T6`: *chờ số đo thực tế*).
- Kết quả an toàn (`T7`): quãng dừng E-stop ở `0,45` & `0,60 m/s`, phanh `collision_monitor` (đối chiếu ngưỡng: `0` chạm, khe hở $\ge 3\text{ cm}$), và fail-safe mất Wi-Fi (*chờ số đo thực tế*).
- Ghi chú giới hạn vật lý của LiDAR 2D (không phát hiện vật cản thấp hơn mặt phẳng quét).

#### 6.1.5. Thực nghiệm nhận diện và biểu đạt cảm xúc *(Nguồn: `T8`, `T9` — Mục tiêu 1)*
- Nhắc 1 dòng số liệu offline `FER2013` (`65,14%`) và tốc độ xử lý trên Pi 5 làm cơ sở.
- Kết quả nhận diện trên 5 sinh viên thật tại X3 (`T8`, 60 mẫu tại `t = 2 s`): ma trận nhầm lẫn 4 lớp (`vui`, `ngạc nhiên`, `buồn`, `bình thường`) và accuracy tổng/từng lớp.
- Kết quả biểu đạt (`T9`): bảng ánh xạ cảm xúc $\rightarrow$ biểu cảm Tablet + giọng TTS, lưới ảnh biểu cảm thực tế trên Tablet, độ trễ phản hồi và sai số quay hướng mặt `face-orient`.

#### 6.1.6. Thực nghiệm vấn đáp tiếng Việt về Khoa Cơ khí *(Nguồn: `T10` — Phạm vi 3 & 4)*
- Sơ đồ pipeline vấn đáp giọng nói tiếng Việt.
- Bảng kết quả 4 nhóm câu hỏi (20 câu Khoa Cơ khí, 5 câu ngoài phạm vi, 5 câu tiếng Anh/ngoại ngữ, 5 câu tiếng Việt có thuật ngữ kỹ thuật) + 3 câu fallback local khi chặn DeepSeek.
- Thống kê độ trễ phản hồi (trung vị và max) và nhận xét lỗi chính.

---

### 6.2. Kết luận

#### 6.2.1. Đánh giá kết quả thử nghiệm hoạt động của hệ thống *(Theo mẫu CDT12)*
- Bảng gồm 4 cột: `Mục tiêu / Phạm vi | Số lần thử (N) | Số lần đạt (k) | Đánh giá`, trình bày gọn 10 dòng tương ứng `T1` – `T10`.
- Bổ sung đúng 1 câu kết chuẩn khoa học: *"Với N nhỏ, kết quả chỉ khẳng định đạt trong điều kiện thử nghiệm, chưa phải độ tin cậy thống kê."*

#### 6.2.2. Đánh giá kết quả điều khiển và hạn chế của hệ thống *(Theo mẫu CDT12)*
- Bảng gồm 3 cột: `Mục tiêu / Phân hệ | Kết quả đạt được (%, TB, max) và nguyên nhân lỗi | Đánh giá`.
- **Đoạn Hạn chế (viết dựa trên số liệu thực tế):** Độ trễ hội thoại còn lớn, hệ thống phụ thuộc Laptop trạm mặt đất và Wi-Fi, giới hạn góc quét mặt phẳng của LiDAR 2D, và mất Internet hoàn toàn thì STT không hoạt động.

---

### 6.3. Hướng phát triển đề tài

- **6.3.1. Hệ thống cơ khí:** Bổ sung cản va chạm vật lý (bumper switch), trạm sạc tự động (docking) và cơ cấu pin thay nhanh.
- **6.3.2. Hệ thống điều khiển và AI:** Thay Laptop bằng máy tính nhúng đặt trực tiếp trên robot, bổ sung camera độ sâu (RGB-D/ToF) cho vật cản thấp, phát triển tránh vật cản động, nâng cấp mảng micro (mic array), triển khai STT offline giảm độ trễ và bổ sung bộ phát hiện ngôn ngữ chuyên biệt.
