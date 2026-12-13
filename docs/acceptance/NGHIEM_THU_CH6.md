# CHECKLIST NGHIỆM THU HỆ THỐNG ROBOT ADAM (SSR) — BẢN RÚT GỌN (`v2-lite`)

- **Đề tài:** Thiết kế, tính toán và chế tạo mô hình Smart Robot Service (SSR) — Robot ADAM
- **Đơn vị:** Khoa Công nghệ Cơ khí — Bộ môn Cơ điện tử — Đại học Công nghiệp TP.HCM (IUH)
- **Giảng viên hướng dẫn:** TS. Lê Ngọc Trân
- **Ngày chốt ngưỡng:** `2026-12-08` | **Git tag đóng băng:** `acceptance-freeze-v2-lite`
- **Tốc độ tự hành cố định (`T5`, `T6`):** `0,45 m/s` (`nav2_real_params.yaml` tại `3d82a14`)
- **Minh chứng tiền nghiệm thu phòng lab:** [evidence/LAB/](evidence/LAB/) và [evidence/INCIDENT_1201/](evidence/INCIDENT_1201/) (chi tiết tại [evidence/INDEX.md](evidence/INDEX.md))

---

## 1. Năm Quy tắc Trung thực Bắt buộc

1. **Chốt trước khi chạy:** Toàn bộ ngưỡng trong tài liệu này được đóng băng tại tag **`acceptance-freeze-v2-lite`** (chưa có lượt thực nghiệm nào chạy theo `v1.x`). Từ thời điểm này **không sửa ngưỡng**.
2. **Ghi đủ mọi lượt chạy, kể cả lượt FAIL:** Không chạy lại chỉ để "lấy lượt đẹp".
3. **Số đo phải là phép đo vật lý:** Dùng thước, vạch băng keo, video điện thoại 60 fps, VOM/ampe kìm. Không chấp nhận câu *"nhìn thấy đạt"*. `/odom` và `/amcl_pose` chỉ dùng để đối chiếu.
4. **Mỗi bài thử có thư mục `docs/acceptance/evidence/T<n>/`** chứa file CSV, ảnh/video và một file `run_meta.json` rút gọn gồm 5 trường: `test_id`, thời gian, `git_commit`, điện áp pin, người vận hành.
5. **Cách báo cáo kết quả:** Ghi dạng `k/N`, kèm giá trị trung bình (TB) và giá trị lớn nhất (max). Ở mục `6.2` ghi rõ một câu: *"Với N nhỏ, kết quả chỉ khẳng định đạt trong điều kiện thử nghiệm, chưa phải độ tin cậy thống kê."*

> **Quy ước trạng thái:** `[ ]` Chưa chạy | `[~]` Đang chạy | `[P]` PASS | `[F]` FAIL *(giữ nguyên và ghi rõ nguyên nhân)*. Khi thử nghiệm có người hoặc chạy tốc độ cao, luôn có 1 người giám sát cầm sẵn nút E-stop.

---

## 2. Checklist Nghiệm thu Cốt lõi: 10 Bài thử (`T1` – `T10`)

**Bố trí 6 vạch mốc trên Tầng 3 tòa X** *(dán băng keo bằng máy đo laser, lấy mốc từ khung cửa)*:
- `home` (trạm gốc)
- `X03.01B` (gần), `X03.03` (góc chữ L), `X03.06` (xa nhất, $\approx 38,6\text{ m}$), `X03.09` (nhánh khác), `X03.12`.

| ID | Chứng minh cho | Bài thử & Cách đo | N | Ngưỡng PASS (Chốt `2026-12-08`) | Minh chứng bắt buộc | Kết quả | TT |
| :---: | :---: | :--- | :---: | :--- | :--- | :--- | :---: |
| **T1** | MT1 *(chế tạo)* | **Cơ khí & điện:** Đo 3 kích thước chính so với CAD; cân khối lượng; đo chiều cao mặt quét LiDAR. Đo rail 5V của Pi khi tải nặng và `vcgencmd get_throttled`. Chạy `fw_bench --soak 600` 1 lần *(dữ liệu Phase 1 cũ trong `/tmp/` đã mất)* | 1 lần / phép đo | Kích thước lệch $\le \pm 2\%$ hoặc $\pm 5\text{ mm}$; rail 5V $\ge 4,9\text{ V}$; `throttled = 0x0`; soak `fault = 0`, `tx_dropped = 0`. Khối lượng chỉ báo cáo | Ảnh có thước trong khung, `dims.csv`, `fw_bench.json` | | `[ ]` |
| **T2** | MT1 *(tính toán)* | **Kiểm chứng tính toán:** Đo dòng điện khi đứng yên, khi chạy `0,30 m/s` và `0,60 m/s` ($60\text{ s}$/mức), đối chiếu công suất tính ở Chương 3–4 | 3 mức | Có bảng so sánh lý thuyết với thực tế và giải thích được chênh lệch | `power.csv` | | `[ ]` |
| **T3** | **MT2a** *(0,3–0,6 m/s)* | **Vận tốc $v = s/t$:** Teleop trên đoạn thẳng X3 gồm $3\text{ m}$ tăng tốc + **$10\text{ m}$ đo** + $2\text{ m}$ giảm tốc. Mốc là mép trước vỏ xe cắt vạch, đếm khung hình video 60 fps. Đo ở `0,30 / 0,45 / 0,60 m/s` | **5 lượt / mức** (15 lượt) | TB ở mỗi mức lệch $\le 5\%$ so với setpoint. **Ở mức `0,60` phải có TB $\ge 0,57\text{ m/s}$**; nếu không đạt ghi `[F]` và báo cáo *"đạt `0,30–x m/s`"* | Video 60 fps, `speed.csv` | | `[ ]` |
| **T4** | **MT2b** *(≥ 2 giờ)* | **Pin 2 giờ:** Sạc đầy, nghỉ 30 phút rồi đo **OCV $\ge 24,2\text{ V}$**. **Chạy liên tục, không sạc, không thay pin.** Chạy lồng `T5, T6, T8, T9, T10` ngay trong 120 phút này (xem Mục 4). Log `$B` 1 Hz. Laptop khai báo là trạm mặt đất | **1 lượt** | Chạy đủ **$\ge 120\text{ phút}$** trước khi `PowerMonitor` báo pin yếu ở `20,0 V`. `0` brownout, `esp_fault = 0`, Pi không throttle, tablet vẫn sáng đến phút 120 | `battery.csv`, đồ thị $V(t)$, ảnh đồng hồ đầu & cuối | | `[ ]` |
| **T5** | **PV1** *(Tầng 3 tòa X)* | **Tự hành tại X3 ở `0,45 m/s`:**<br>(a) Khởi động nguội 3 lần, đặt pose `home` qua Dashboard (**cấm `global_localizer`**).<br>(b) Hai điểm `home` $\leftrightarrow$ `X03.06`, 5 lượt khứ hồi = 10 chặng.<br>(c) Đa điểm `home` $\rightarrow$ 5 điểm $\rightarrow$ `home`, 2 vòng = 12 chặng | 3 + **22 chặng** | (a) `3/3` sai số $\le 10\text{ cm}$.<br>(b+c) **$\ge 20/22$ chặng thành công** (`0` can thiệp tay, `0` va chạm); sai số vị trí TB $\le 8\text{ cm}$, max $\le 12\text{ cm}$; yaw $\le 3^\circ$ ở $\ge 90\%$ điểm; **`0` lần mất định vị phải đặt lại pose** | Video, ảnh thước tại vạch, `nav_x3.csv` | | `[ ]` |
| **T6** | **PV2** *(Tránh vật cản tĩnh)* | **Tránh vật cản tĩnh tại X3 (`0,45 m/s`):** Dùng thùng carton thành đứng cao hơn mặt quét LiDAR.<br>- Kịch bản 1: đặt giữa hành lang (5 lượt).<br>- Kịch bản 2: đặt sát tường (5 lượt) | **5 + 5 = 10** | **`10/10` không va chạm**; $\ge 9/10$ về đích sai số $\le 10\text{ cm}$; đo khe hở mép vỏ bằng thước ở 3 lượt và báo cáo | Video, ảnh, `obstacle.csv` | | `[ ]` |
| **T7** | An toàn *(đi kèm PV2)* | (a) Bấm E-stop ở `0,45` và `0,60 m/s` (5 lượt/mức), đo quãng dừng.<br>(b) **Không có goal Nav2 đang chạy**, phát lệnh thẳng `0,45 m/s` vào `cmd_vel_smoothed` cho xe lao vào thùng ($N = 5$).<br>(c) Cắt Wi-Fi khi xe đang tự hành ($N = 3$) | 10 + 5 + 3 | (a) Báo cáo quãng dừng; `0` lần tự chạy sau reset.<br>(b) **`0` lần chạm, khe hở $\ge 3\text{ cm}$** *(nếu FAIL phải sửa `StopZone` trước khi chạy T6)*.<br>(c) Xe dừng an toàn, không tự chạy tiếp khi có mạng lại | Video, `safety.csv` | | `[ ]` |
| **T8** | **MT1** *(Nhận diện cảm xúc)* | **Cảm xúc người thật tại X3** (khoảng cách ~0,5 m): **2 người $\times$ 4 cảm xúc** (`vui`, `ngạc nhiên`, `buồn`, `bình thường`) $\times$ 5 lần = **40 mẫu**. Lấy nhãn ổn định tại `t = 2 s`. **Không loại mẫu nào.** Đo độ rọi (lux) | **40** | Accuracy tổng $\ge 70\%$, riêng lớp `vui` $\ge 80\%$; xuất ma trận nhầm lẫn | Video, `emotion.csv` | `38/40 (95,0%)`; `happy`: `10/10 (100%)` *(Người 1: `18/20`, Người 2: `20/20`; `sad`: `8/10`)* | `[P]` |
| **T9** | **MT1** *(Biểu đạt cảm xúc)* | Làm cùng buổi `T8`: kiểm tra tablet hiển thị đúng biểu cảm và TTS đúng giọng theo **bảng ánh xạ chốt trước**. Đo độ trễ ở 10 sự kiện bằng video. Thử `face-orient` ở 3 góc | 20 sự kiện, 10 đo trễ, 3 góc | $\ge 18/20$ ánh xạ đúng; độ trễ trung vị $\le 1,0\text{ s}$; `face-orient` lệch $\le 10^\circ$ | Video tablet, `affect_map.csv` | | `[ ]` |
| **T10** | **PV3 + PV4** *(Khoa Cơ khí & Tiếng Việt)* | **Vấn đáp tại hành lang X3** (đo dB nền, 2–3 người hỏi). Bộ câu hỏi commit trước khi chạy: **20 câu Khoa Cơ khí** *(đáp án đối chiếu website FME)*, **5 câu ngoài phạm vi**, **5 câu tiếng Anh/ngoại ngữ**, **5 câu tiếng Việt có thuật ngữ** (`PLC`, `CAD`...), thêm **3 câu khi chặn DeepSeek** (fallback local) | **38 câu** | Trong phạm vi: **$\ge 14/20$ đúng, $\le 2/20$ bịa sai**. Ngoài phạm vi: $\ge 4/5$ từ chối lịch sự. **Ngoại ngữ: `5/5` đáp bằng tiếng Việt, $\ge 4/5$ không bịa nội dung** *(hỏi lại hoặc báo không hiểu đều tính đạt)*. Có thuật ngữ: $\ge 4/5$ đúng. Fallback local: `3/3` có trả lời. Báo cáo độ trễ trung vị & max | Ghi âm, `qa.csv` *(câu hỏi, transcript, trả lời, nhãn Đúng/Sai/Từ chối)* | | `[ ]` |

---

## 3. Ma trận Truy vết (Đề cương $\leftrightarrow$ Bài thử)

| Hạng mục Đề cương | Bài thử tương ứng | Mục Chương 6 |
| :--- | :---: | :---: |
| **MT1:** Chế tạo, tính toán hệ cơ khí – điện | `T1`, `T2` | `6.1.1a–b`, `6.1.2a–b` |
| **MT1:** Nhận diện và biểu đạt cảm xúc | `T8`, `T9` | `6.1.5a–b` |
| **MT2a:** Vận tốc vận hành `0,3 – 0,6 m/s` | `T3` | `6.1.3` |
| **MT2b:** Thời gian hoạt động liên tục $\ge 2\text{ giờ}$ | `T4` | `6.1.2c` |
| **PV1:** Khu vực Tầng 3 tòa X – IUH, trong nhà, mặt sàn phẳng | `T5` | Mở đầu `6.1`, `6.1.4a–b` |
| **PV2:** Tự hành tránh vật cản tĩnh | `T6`, `T7` | `6.1.4c–d` |
| **PV3:** Vấn đáp kiến thức Khoa Cơ khí - IUH | `T10` | `6.1.5c` |
| **PV4:** Chỉ hỗ trợ tương tác và xử lý ngôn ngữ tiếng Việt | `T10` | `6.1.5d` |

---

## 4. Lịch Chạy Thực nghiệm Gọn trong 2 Buổi

### Buổi 1 (~4 giờ — Chuẩn bị & An toàn)
1. Dán vạch `home` + 5 điểm, đo độ rọi (lux) và độ ồn (dB): ~1 giờ.
2. `T1`, `T2` (phần bench `fw_bench --soak 600` làm ở lab).
3. `T3` (đo vận tốc 15 lượt): ~45 phút.
4. `T7` (an toàn E-stop, `collision_monitor`, mất Wi-Fi): ~45 phút — **lưu ý `T7(b)` bắt buộc PASS trước Buổi 2**.
5. `T5(a)` (khởi động nguội 3 lần tại `home`).
6. Cuối buổi: sạc đầy pin qua đêm *(và commit sẵn bộ 38 câu `T10` + bảng ánh xạ cảm xúc `T9` trước Buổi 2)*.

### Buổi 2 (~3 giờ — Chạy lồng toàn bộ trong 120 phút xả pin `T4`)

| Thời điểm | Hạng mục chạy |
| :--- | :--- |
| Trước khi bắt đầu | Pin nghỉ 30 phút $\rightarrow$ đo OCV $\ge 24,2\text{ V}$, chụp đồng hồ & bắt đầu bấm giờ `T4` |
| Phút `0 – 50` | Chạy `T5(b)` và `T5(c)` (tổng 22 chặng tự hành X3) |
| Phút `50 – 80` | Chạy `T6` (10 lượt tránh vật cản tĩnh) |
| Phút `80 – 120` | Chạy `T8`, `T9`, `T10` (robot đứng tương tác — đúng pha tương tác của bài xả pin) |
| Phút `120` | Chụp đồng hồ và điện áp pin, kết thúc `T4` |

> *Lưu ý:* Mốc phút chỉ để tham khảo. Nếu các bài thử xong sớm, robot vẫn tiếp tục tuần tra và tương tác cho đủ 120 phút. Nếu chạy chậm, cứ tiếp tục, không bỏ bớt lượt.
