# CHECKLIST NGHIỆM THU HỆ THỐNG ROBOT ADAM (SSR) — PHỤC VỤ CHƯƠNG 6 KHÓA LUẬN

- **Đề tài:** Thiết kế, tính toán và chế tạo mô hình Smart Robot Service (SSR) — Robot ADAM
- **Đơn vị:** Khoa Công nghệ Cơ khí — Bộ môn Cơ điện tử — Đại học Công nghiệp TP.HCM (IUH)
- **Giảng viên hướng dẫn phê duyệt chuẩn nghiệm thu:** *(Điền họ tên GVHD)*
- **Ngày chốt ngưỡng (Baseline Freeze Date):** `2026-12-08`
- **Git tag đóng băng:** `acceptance-freeze-v1` *(Hash commit đóng băng được ghi nhận trong [CHANGELOG_ACCEPTANCE.md](CHANGELOG_ACCEPTANCE.md) ngay sau khi commit & tag)*
- **Git commit mã nguồn cơ sở trước đóng băng:** `54a40a5`
- **Thư mục minh chứng gốc:** `docs/acceptance/evidence/<ID>/` (mọi file JSON, CSV, ảnh, video, `run_meta.json`)
- **Minh chứng tiền nghiệm thu phòng lab:** `docs/acceptance/evidence/LAB/` và `docs/acceptance/evidence/INCIDENT_1201/` (kèm `SHA256SUMS.txt` & [INDEX.md](evidence/INDEX.md))

> [!IMPORTANT]
> **Hiện trạng tổng quan tại ngày chốt `2026-12-08`:** Hệ thống **CHƯA ĐỦ ĐIỀU KIỆN NGHIỆM THU**. Các số liệu tự hành trước đây (`V4`, `V8`, `4.5`, `4.6`) đều đo trong phòng lab (`lab_square_map`), chỉ có giá trị **tiền nghiệm thu**, tuyệt đối không dùng thay thế cho khu vực **Tầng 3 tòa X**. Dữ liệu bench Phase 1 trong `/tmp/` đã mất nên **`G3` bắt buộc chạy lại ở mức P0**. Chức năng phát hiện ngôn ngữ cho Nhóm F chưa tồn tại trong mã nguồn hiện tại nên phải hoàn thành hạng mục phát triển **`DEV-F0`** trước khi chạy `F1–F4`.

---

## 0. Quy tắc Bắt buộc, Kiểm soát Thay đổi, Định nghĩa Vận hành & An toàn

### 0.1. Quy tắc Đóng băng & Trung thực Dữ liệu
1. **Chốt ngưỡng trước khi chạy:** Toàn bộ ngưỡng PASS trong tài liệu này được đóng băng bằng git tag **`acceptance-freeze-v1`** ngày **`2026-12-08`**. Sau khi đã chạy thực nghiệm, **cấm nới lỏng hoặc sửa ngưỡng** để hợp thức hóa số liệu.
2. **Quy tắc kiểm soát thay đổi (Change Control):**
   - Mọi thay đổi mã nguồn, tệp tham số (`params`), bản đồ (`map`) hoặc `waypoints` phát sinh sau tag `acceptance-freeze-v1` (bao gồm `DEV-F0`, chỉnh `StopZone`/tốc độ nếu `D6b` không đạt, hoặc sửa định vị) bắt buộc phải ghi vào [CHANGELOG_ACCEPTANCE.md](CHANGELOG_ACCEPTANCE.md).
   - Thay đổi ảnh hưởng tới phân hệ nào thì toàn bộ các ID liên quan **mất hiệu lực** và bắt buộc chạy lại.
   - Mỗi ID đã chạy phải ghi rõ **git commit** thực thi vào cột Kết quả và trong `run_meta.json`.
3. **Ghi nhận đầy đủ mọi lượt chạy:** Mọi lượt thử nghiệm đều phải nằm trong log, bao gồm cả lượt **FAIL** và lượt bị hủy giữa chừng (ghi rõ nguyên nhân). **Cấm chọn lọc kết quả (cherry-picking).**
4. **Bắt buộc có `run_meta.json` cho mỗi đợt chạy:** Đặt trong `docs/acceptance/evidence/<ID>/run_meta.json`:
   ```json
   {
     "run_id": "<ID>_YYYYMMDD_HHMM",
     "test_id": "<ID>",
     "timestamp": "2026-12-08T09:00:00+07:00",
     "git_commit": "<commit_hash_thuc_te>",
     "freeze_tag": "acceptance-freeze-v1",
     "params_sha256": {
       "nav2_real_params.yaml": "<sha256>",
       "floor_x3_map.pgm": "<sha256>",
       "floor_x3_waypoints.yaml": "<sha256>"
     },
     "operator": "<Tên sinh viên>",
     "location": "Hành lang Tầng 3 tòa X - IUH",
     "ambient_lux": 0,
     "ambient_db_a": 0,
     "v_bat_start_v": 0.0
   }
   ```
5. **Ground Truth phải là phép đo vật lý:** Thước dây, máy đo khoảng cách laser, vạch băng keo dưới sàn, video 60 fps, đồng hồ vạn năng/ampe kìm, lux meter, máy đo dB(A). Số liệu `/odom` và `/amcl_pose` chỉ là số liệu phụ trợ đối chiếu. Câu *"User xác nhận chốt PASS"* **không được tính là bằng chứng khoa học**.
6. **Chuẩn báo cáo thống kê:**
   - Mọi tỷ lệ thành công ghi dạng **`k/N (%)`** kèm khoảng tin cậy **Wilson 95% CI**.
   - Mọi đại lượng liên tục ghi **`TB ± SD, min–max, P95, N`**.
7. **Quy ước cột Trạng thái chạy:**
   - `[ ]` Chưa chạy
   - `[~]` Đang thực hiện
   - `[P]` PASS (đạt toàn bộ ngưỡng đã đóng băng, đủ minh chứng thô)
   - `[F]` FAIL (không đạt ngưỡng — giữ nguyên trong bảng, ghi rõ số đo thực tế và nguyên nhân)

### 0.2. Định nghĩa Vận hành (Operational Definitions)
- **Tốc độ tự hành danh định cho các bài thử nghiệm C3, C4 và D1–D4:** cố định tại **`v_nav = 0,45 m/s`** (`desired_linear_vel = 0.45`, `velocity_smoother.max_velocity = [0.45, 0.0, ...]`), ngoại trừ khi `D6b` yêu cầu hạ tốc độ hoặc nới `StopZone` (ghi nhận qua `CHANGELOG_ACCEPTANCE.md`).
- **Chặng thành công:** Robot đi từ điểm xuất phát đến điểm đích trong giới hạn thời gian $T_{\max} = 2 \times T_{\text{danh định}}$ (với $T_{\text{danh định}} = S_{\text{tuyến}} / v_{\text{nav}} + 15\text{ s}$ cho pha xoay/bám đích), **0 can thiệp tay**, **0 va chạm**, và sai số vị trí/góc nằm trong ngưỡng PASS.
- **Va chạm:** Mọi tiếp xúc vật lý giữa vỏ/khung robot với tường, cửa, vật cản hoặc người (kể cả quệt nhẹ), được xác nhận thông qua video hiện trường.
- **Can thiệp tay:** Mọi hành động chạm tay giữ/đẩy/chỉnh hướng xe, bấm nút E-stop thủ công, hoặc chiếm quyền teleop giữa chặng đang chạy tự hành.
- **Mất định vị (dùng cho `C5`):** Xảy ra khi có ít nhất 1 trong 3 dấu hiệu: (i) vị trí `/amcl_pose` lệch khỏi vạch mốc thực tế $> 0,50\text{ m}$; (ii) `trace(covariance) = cov_x + cov_y > 0,25 m²` kéo dài $> 5\text{ s}$; (iii) phải đặt lại `initial_pose` thủ công bằng tay để xe tiếp tục di chuyển.

### 0.3. Quy trình An toàn Bắt buộc khi Thử nghiệm có Người tham gia (`A`, `E`, `D8`)
- Luôn bố trí **tối thiểu 1 người giám sát an toàn** đi kèm và cầm sẵn công tắc/lệnh **E-stop** trong tầm với tức thì.
- Đặt **biển báo khu vực đang thử nghiệm robot tự hành** ở hai đầu đoạn hành lang Tầng 3 tòa X.
- **Điều kiện dừng thử nghiệm khẩn cấp:** (i) robot có dấu hiệu lao về phía người dùng ở khoảng cách $< 0,50\text{ m}$ mà không giảm tốc; (ii) hành lang quá đông sinh viên di chuyển đột biến không kiểm soát được; (iii) xuất hiện lỗi cứng `esp_fault != 0` hoặc điện áp pin chạm ngưỡng `20,0 V`.

---

## 1. Hạng mục Phát triển Bắt buộc trước khi Đóng băng lại (`DEV-F0`) & Lộ trình Ưu tiên

| Mức ưu tiên | Công việc bắt buộc | Hạng mục liên quan | Ghi chú thực thi |
| :---: | :--- | :---: | :--- |
| **DEV (Chặn Nhóm E & F)** | Xây dựng bộ phát hiện đầu vào không phải tiếng Việt (dựa trên confidence của STT + tỷ lệ từ không có trong từ điển Việt) và câu phản hồi cố định *"Xin lỗi, tôi chỉ hỗ trợ tiếng Việt"* | **`DEV-F0`** $\rightarrow$ `freeze-v2` $\rightarrow$ **E1–E5 & F1–F4** | **Trình tự bắt buộc:** `DEV-F0` can thiệp thẳng đường hội thoại nên phải làm xong $\rightarrow$ review diff $\rightarrow$ đóng băng `acceptance-freeze-v2` $\rightarrow$ mới chạy **Nhóm E và Nhóm F cùng lúc** (chạy E trước `DEV-F0` sẽ mất hiệu lực) |
| **P0 (Bắt buộc)** | Chạy lại bench firmware ESP32 Phase 1.1–1.7 (do file `/tmp/` cũ đã mất) | **G3** | Có thể chạy ngay lập tức |
| **P0 (Bắt buộc)** | Đo quãng dừng ESTOP & phanh an toàn `collision_monitor` (`0` chạm, khe hở $\ge 3\text{ cm}$) | **D6, D6b** | `D6b` chặn **`D1–D5`**; nếu FAIL phải nới `StopZone` hoặc hạ tốc độ, gửi diff review |
| **P0 (Bắt buộc)** | Xả pin thực tế liên tục $\ge 120$ phút trên Tầng 3 tòa X | **B3** | Chạy theo phương án Laptop = trạm mặt đất đã chốt ở Mục B3 |
| **P0 (Bắt buộc)** | Đo bản đồ X3, dán vạch teachpoint, khởi tạo định vị & tự hành đa điểm X3 ($\ge 45$ chặng) | **C1, C2, C3, C4, C5** | `C1` và dán vạch có thể làm ngay |
| **P0 (Bắt buộc)** | Đo vận tốc thực tế `v = s/t` (0,30 / 0,40 / 0,50 / 0,60 m/s) | **B1, B2** | Ghi riêng sha256 file params cho từng mức ở `B2` |
| **P0 (Bắt buộc)** | Kiểm chứng giới hạn ngôn ngữ tiếng Việt / ngoại ngữ *(sau `DEV-F0`)* | **F1–F4** | Dùng `tech_terms_whitelist.txt` đã đóng băng |
| **P1 (Quan trọng)** | Tránh vật cản tĩnh trực tiếp trên hành lang Tầng 3 tòa X | **D1–D5** | Chỉ dùng vật cản thành đứng; tách ghế sang `D2b` |
| **P1 (Quan trọng)** | Nhận diện & biểu đạt cảm xúc trên $\ge 15$ sinh viên thật tại X3 | **A0–A4** | Loại mẫu mù ($\le 10\%$); đo trên 7 lớp `CANONICAL_AFFECTS` |
| **P1 (Quan trọng)** | Vấn đáp kiến thức Khoa Cơ khí trực tiếp tại hành lang X3 | **E1–E5** | Bộ 60 câu đối chiếu nguồn FME chính thức, commit trước khi chạy |
| **P2 (Bổ sung)** | Cơ khí/điện, kiểm chứng tính toán, Fail-safe Wi-Fi (`D7/D7b`), khảo sát Likert, đóng gói | **G1–G2, G4–G5, D7–D8, A5, H1–H4** | Phục vụ đầy đủ Chương 6 và bảo vệ hội đồng |

---

## 2. Bảng Checklist Nghiệm thu Chi tiết (Chốt ngưỡng ngày `2026-12-08`)

### Nhóm G — Hệ Cơ khí, Điện, Tính toán Thiết kế và Điều khiển từ xa *(Phục vụ mục 6.1.1 – 6.1.3)*

| ID | Hạng mục | Phương pháp đo | N tối thiểu | Ngưỡng PASS (Chốt `2026-12-08`) | Minh chứng bắt buộc | Kết quả (ghi kèm commit) | Trạng thái |
| :---: | :--- | :--- | :---: | :--- | :--- | :--- | :---: |
| **G1** | Kích thước, chiều cao LiDAR và khối lượng so với CAD | Đo kích thước tổng thể, bán kính vỏ ($R = 0,253\text{ m}$), chiều cao mặt phẳng quét LiDAR (URDF $\approx 24,6\text{ cm}$), cân khối lượng tổng thực tế | 3 lần đo / thông số | Sai lệch kích thước $\le \pm 2\%$ (hoặc $\le \pm 5\text{ mm}$) so với CAD; **khối lượng chỉ báo cáo thực tế và giải thích chênh lệch** (dây điện, ốc vít, keo, pin) | Ảnh chụp có thước trong khung, `docs/acceptance/evidence/G1/mech_dims.csv` | | `[ ]` |
| **G2** | Điện áp các rail nguồn khi có tải nặng | Đo bằng VOM khi robot chạy $0,60\text{ m/s}$ đồng thời Pi 5 chạy full tải (Vision + Audio + Spine) | 3 | Rail 5V cấp cho Pi 5 $\ge 4,90\text{ V}$; `vcgencmd get_throttled = 0x0` | Ảnh màn hình VOM, log `throttled.txt` | | `[ ]` |
| **G3** | **Bench Firmware ESP32 Phase 1.1–1.7** *(P0 — Bắt buộc do dữ liệu `/tmp/` cũ đã mất)* | Chạy lại toàn bộ `fw_bench.py` trên giá kê bánh (handshake 50 Hz, bám tốc $\pm 0,20\text{ m/s}$, ánh xạ bánh, soak $600\text{ s}$, đảo chiều liên tục $\pm 0,40\text{ m/s}$) | Theo Phase 1 | Đạt 100% tiêu chí Phase 1 (`fault = 0`, `crc_fail = 0`, tần số `$T` $\ge 45\text{ Hz}$, sai số bám tốc $\le 10\%$) | `docs/acceptance/evidence/G3/fw_bench.json` | | `[ ]` |
| **G4** | Điều khiển từ xa (Teleop): thời gian dừng khi nhả lệnh | Quay video 60 fps khi nhả phím điều khiển ở $0,30 - 0,60\text{ m/s}$, đếm khung hình dừng hẳn | 10 | Thời gian dừng $\le 0,60\text{ s}$; `0` lần xe tự chạy/trôi lệnh | Video 60 fps, log `/cmd_vel` & `/odom` | | `[ ]` |
| **G5** | **Kiểm chứng tính toán thiết kế (MT1: "thiết kế, tính toán")** | So sánh công suất/mô-men tính toán lý thuyết ở Chương 3–4 với số đo dòng điện và công suất thực tế tại `B4` khi xe chạy ổn định ở $0,60\text{ m/s}$ | Đối chiếu từ `B4` | Trình bày bảng so sánh lý thuyết vs thực nghiệm; sai lệch được giải thích rõ bằng hiệu suất bộ truyền, ma sát lăn và hệ số an toàn | `docs/acceptance/evidence/G5/design_calc_verify.csv` | | `[ ]` |

---

### Nhóm B — Mục tiêu 2: Vận tốc ($0,3 - 0,6\text{ m/s}$) và Thời gian hoạt động liên tục ($\ge 2\text{ giờ}$) *(Phục vụ mục 6.1.3 – 6.1.5)*

> [!WARNING]
> **Quy định xử lý cận trên $0,60\text{ m/s}$ (MT2a):** Hiện tại lệnh $0,60\text{ m/s}$ trên teleop mới đạt $0,561\text{ m/s}$ (hụt $6,5\%$) do trần firmware `MAX_RPM` đặt đúng $0,60\text{ m/s}$ làm PI bão hòa. Chỉ có **2 phương án trung thực**:
> - **(a)** Hiệu chuẩn lại `R_eff` trên sàn X3 và nâng trần firmware lên $\approx 0,65\text{ m/s}$ $\rightarrow$ **bắt buộc chạy lại `G3` (`fw_bench` 1.1–1.7)** và ghi `CHANGELOG_ACCEPTANCE.md`.
> - **(b)** Giữ nguyên firmware $\rightarrow$ nếu `B1` ở setpoint $0,60\text{ m/s}$ vẫn $< 0,57\text{ m/s}$, bắt buộc ghi trạng thái **`[F]`** và báo cáo trung thực trong mục 6.2 là *"đạt dải $0,30 - x\text{ m/s}$"*. **Cấm nới ngưỡng.**

> [!IMPORTANT]
> **Chốt phương án nguồn cấp Laptop cho `B3` (chọn phương án (ii)):** Laptop chạy Nav2/AI được khai báo là **trạm mặt đất (Ground Control Station — cắm nguồn cố định)**. Thời gian hoạt động liên tục $\ge 2\text{ giờ}$ áp dụng cho **robot di động ADAM (pin 6S trên thân) và Tablet hiển thị gắn trên thân robot** (không sạc, không thay pin giữa chừng). Chương 6 bắt buộc ghi minh bạch phạm vi này cùng % pin đầu/cuối của Tablet.

| ID | Hạng mục | Phương pháp đo | N tối thiểu | Ngưỡng PASS (Chốt `2026-12-08`) | Minh chứng bắt buộc | Kết quả (ghi kèm commit) | Trạng thái |
| :---: | :--- | :--- | :---: | :--- | :--- | :--- | :---: |
| **B1** | **Vận tốc thực tế Teleop ($v = s/t$)** *(P0)* | Trên hành lang thẳng Tầng 3 tòa X: $3\text{ m}$ tăng tốc + **$10,00\text{ m}$ đoạn đo** (dán vạch băng keo) + $2\text{ m}$ giảm tốc. **Mốc đo là mép trước vỏ xe cắt qua vạch**; camera 60 fps đặt vuông góc hướng chạy, đếm khung hình. Đo tại 4 setpoint: `0.30 / 0.40 / 0.50 / 0.60 m/s` | **10 lượt / setpoint** (5 đi + 5 về = 40 lượt) | $\|v_{\text{TB}} - v_{\text{cmd}}\| / v_{\text{cmd}} \le 5\%$ áp dụng cho **trung bình 10 lượt** ở mọi setpoint (vẫn báo cáo đầy đủ từng lượt); **$v_{\text{TB}}$ tại setpoint $0,60\text{ m/s} \ge 0,57\text{ m/s}$** | Video 60 fps, `speed_teleop.csv` (frame đầu/cuối từng lượt), `odom_compare.csv` | | `[ ]` |
| **B2** | **Vận tốc tự hành Nav2** *(P0)* | Chạy trên đoạn thẳng X3 tại 3 mức `0.30 / 0.45 / 0.60 m/s`. **Lưu ý cấu hình:** cấu hình gốc tại `nav2_real_params.yaml` hiện là **`0,45 m/s`**; mức `0,30 m/s` hạ tạm, mức `0,60 m/s` nâng tạm đồng thời `desired_linear_vel` và `velocity_smoother.max_velocity` (kèm giới hạn RPP nếu cần), lưu **mã `sha256` file params riêng cho từng mức** | 5 lượt / mức (15 lượt) | Sai lệch vận tốc trung bình pha ổn định so với setpoint $\le 10\%$; `0` va chạm | Video, rosbag `/odom` & `/cmd_vel`, `speed_nav2.csv`, 3 file params kèm sha256 | | `[ ]` |
| **B3** | **Xả pin liên tục $\ge 120$ phút** *(P0)* | Pin 6S sạc đầy, nghỉ 30 phút rồi đo **OCV khởi đầu $\ge 24,20\text{ V}$** (theo spec pin v2: `OCV 24,20 V = 100%`, `19,80 V = 0%`), **cấm sạc, cấm thay pin giữa chừng**. Chu kỳ 10 phút: **6 phút tuần tra tuyến X3 ở $0,45\text{ m/s}$ + 4 phút tương tác** (Vision + Voice + Tablet bật). Log `$B` 1 Hz + nhiệt độ Pi + `esp_fault`. Đầu ca và cuối ca chạy đo $v = s/t$ trên đoạn $10\text{ m}$ ở $0,45\text{ m/s}$ (**3 lượt đầu ca, 3 lượt cuối ca**) | **1 lượt bắt buộc** (2 lượt nếu kịp) | **Chạy đủ $\ge 120\text{ phút}$ liên tục trước khi `PowerMonitor` báo pin yếu (`20,0 V`, debounce `3 s`)** *(sụt áp tức thời khi tăng tốc chỉ ghi lại, không tính FAIL)*; `0` brownout; `0` `esp_fault`; Pi không throttle (`0x0`); $T_{\text{Pi}} < 80^\circ\text{C}$; vận tốc trung bình 3 lượt cuối ca không suy giảm quá $10\%$ so với 3 lượt đầu ca; Tablet gắn trên thân còn hoạt động hết 120 phút | `battery_soak.csv`, đồ thị $V_{\text{bat}}(t)$, `speed_start_end.csv`, ảnh đồng hồ đầu & cuối, video timelapse | | `[ ]` |
| **B4** | Công suất tiêu thụ theo 4 chế độ | Đo dòng điện (ampe kìm hoặc shunt) và điện áp ở 4 chế độ: (1) Đứng yên, (2) Tương tác AI/Vision/Audio, (3) Di chuyển $0,30\text{ m/s}$, (4) Di chuyển $0,60\text{ m/s}$ | 60 s / chế độ | Chỉ báo cáo số liệu (`TB ± SD`), dùng kiểm tra chéo năng lượng với `B3` và tính toán thiết kế ở `G5` | `power_modes.csv`, ảnh đo dòng | | `[ ]` |

---

### Nhóm C — Phạm vi 1: Hoạt động tại Tầng 3 tòa X — IUH (Định vị & Tự hành ở `v_nav = 0,45 m/s`) *(Phục vụ mục 6.1.0, 6.1.6)*

| ID | Hạng mục | Phương pháp đo | N tối thiểu | Ngưỡng PASS (Chốt `2026-12-08`) | Minh chứng bắt buộc | Kết quả (ghi kèm commit) | Trạng thái |
| :---: | :--- | :--- | :---: | :--- | :--- | :--- | :---: |
| **C1** | Độ chính xác kích thước bản đồ `floor_x3_map` | Dùng máy đo khoảng cách laser đo 8 kích thước thực tế ngoài hành lang X3 (chiều dài, chiều rộng hành lang, bề rộng cửa phòng) và đối chiếu trên bản đồ `.pgm` / RViz2 | 8 kích thước | Sai lệch $\le 2\%$ hoặc $\le 10\text{ cm}$ | Ảnh bản đồ chồng sơ đồ kiến trúc, `map_accuracy.csv` | | `[ ]` |
| **C2** | **Khởi tạo định vị tại `home` (Cold Start qua Dashboard)** *(P0)* | Tắt hoàn toàn toàn bộ hệ thống (ESP32 + Pi 5 + Laptop), bật lại, đặt xe đúng vạch `home`, sau đó **đặt pose ban đầu từ tọa độ `home` trong `floor_x3_waypoints.yaml` qua Dashboard (`nav_manager`)** và đo sai lệch `/amcl_pose` so với vạch sàn. **Cấm dùng định vị toàn cục mù (`global_localizer`)** *(nguyên nhân sự cố ngày `01/12`)* | **10** | `10/10` hội tụ thành công; sai số vị trí $\le 10\text{ cm}$; sai số góc yaw $\le 3^\circ$ | Log AMCL, ảnh chụp vạch sàn, `cold_init.csv` | | `[ ]` |
| **C3** | **Tự hành 2 điểm: `home` $\leftrightarrow$ `X03.06` (Phòng Trưởng BM Cơ điện tử)** *(P0)* | **Đích cố định:** `X03.06` (`(-22.64, 15.94)` trong `floor_x3_waypoints.yaml` — waypoint xa nhất từ `home`, chiều dài tuyến hành lang chữ L $\approx 38,6\text{ m}$/chiều, $\approx 77,2\text{ m}$ khứ hồi). **Chuẩn bị Ground Truth:** dán vạch băng keo tại mỗi teachpoint bằng máy đo laser từ mốc kiến trúc cố định (khung cửa, góc tường) theo tọa độ bản đồ, lưu `teachpoint_marks.csv`. Chạy khứ hồi tại `v_nav = 0,45 m/s`. Đo sai số vị trí bằng thước trên vạch sàn; đo góc yaw bằng 2 điểm đánh dấu trên thân xe so với đường băng keo chuẩn: $\text{yaw} = \arctan(\Delta / L)$ | **10 lượt khứ hồi** (20 chặng) | Hoàn thành $\ge 9/10$ khứ hồi; **`0` va chạm**; sai số vị trí TB $\le 8\text{ cm}$, max $\le 10\text{ cm}$; yaw $\le 3^\circ$ | Video, `teachpoint_marks.csv`, `x3_2point.jsonl`, ảnh thước đo tại vạch đích | | `[ ]` |
| **C4** | **Tự hành đa điểm: chuỗi `home` $\rightarrow$ 14 phòng $\rightarrow$ `home`** *(P0)* | Chạy tuần tự tại `v_nav = 0,45 m/s` qua toàn bộ **15 điểm** trong `floor_x3_waypoints.yaml` (`home` + 14 phòng `X03.01A, X03.01B, X03.02A, X03.02B, X03.03–X03.12`), mỗi điểm ghé $\ge 3$ lần. Đo sai số vị trí và yaw vật lý theo quy trình `C3` | **$\ge 45$ chặng** (15 điểm $\times$ 3 lượt) | Tỷ lệ chặng thành công $\ge 90\%$ **và Wilson 95% CI cận dưới $\ge 80\%$** *(lưu ý hệ quả toán học: với $N = 45$, `41/45` cho cận dưới `79,3%` $\Rightarrow$ FAIL; bắt buộc đạt **$\ge 42/45$** cho `82,1%`, được hỏng tối đa 3 chặng)*; `0` va chạm; **sai số vị trí TB $\le 8\text{ cm}$, P95 $\le 10\text{ cm}**; $\ge 95\%$ điểm có $|\Delta\text{yaw}| \le 3^\circ$ | `x3_multipoint.jsonl`, biểu đồ boxplot sai số vị trí & yaw theo từng teachpoint | | `[ ]` |
| **C5** | Độ ổn định định vị (Không mất định vị) | Theo dõi `amcl_pose` covariance và đối chiếu định nghĩa mất định vị (Mục 0.2) trong toàn bộ **C3, C4 và B3** | Toàn bộ lượt C3, C4, B3 | **`0` lần mất định vị cần can thiệp tay**; kèm phân tích đối chứng đã khắc phục sự cố mất định vị ngày `01/12` | Log covariance AMCL, đối chứng `evidence/INCIDENT_1201/` | | `[ ]` |

---

### Nhóm D — Phạm vi 2: Tự hành Tránh vật cản tĩnh trên Tầng 3 tòa X (`v_nav = 0,45 m/s`) & An toàn *(Phục vụ mục 6.1.7, 6.1.8)*

> [!NOTE]
> **Giới hạn cảm biến bắt buộc ghi rõ:** LiDAR 2D RPLiDAR A1M8 chỉ quét trên một mặt phẳng ngang ở độ cao $\approx 24,6\text{ cm}$ (xác nhận lại giá trị đo thực tế tại `G1`). Mọi vật cản thấp hơn mặt phẳng quét này hoặc có phần nhô phía trên (như mặt/lưng ghế) nằm ngoài khả năng bảo đảm của LiDAR 2D.

| ID | Hạng mục | Phương pháp đo | N tối thiểu | Ngưỡng PASS (Chốt `2026-12-08`) | Minh chứng bắt buộc | Kết quả (ghi kèm commit) | Trạng thái |
| :---: | :--- | :--- | :---: | :--- | :--- | :--- | :---: |
| **D1** | **Một vật cản tĩnh thành đứng giữa hành lang X3** *(P1)* | Đặt thùng carton thành đứng (cao hơn mặt phẳng quét LiDAR, ghi kích thước vào `obstacles.csv`) chắn giữa đường trên hành lang X3; chạy `v_nav = 0,45 m/s` | **10** | `10/10` tự lách thành công; `0` va chạm; khoảng hở mép vỏ $\ge 12\text{ cm}$ *(tính từ scan + pose và kiểm tra chéo bằng thước ở tối thiểu 3 lượt)*; sai số về đích $\le 10\text{ cm}$ | Video quay từ trên cao + costmap/quỹ đạo, `obstacles.csv`, `d1_audit.json` | | `[ ]` |
| **D2** | **Vật cản tĩnh thành đứng sát tường làm hẹp hành lang** *(P1)* | Đặt thùng rác trụ hoặc thùng carton thành đứng sát tường trên hành lang X3 (ghi kích thước vào `obstacles.csv`); chạy `v_nav = 0,45 m/s` | **10** | Như D1 (`10/10`, `0` va chạm, hở mép $\ge 12\text{ cm}$, về đích $\le 10\text{ cm}$) | Video + costmap, `d2_audit.json` | | `[ ]` |
| **D2b** | Khảo sát giới hạn với ghế có chân mảnh *(Khảo sát ngoài PASS)* | Đặt ghế hành lang (chân mảnh ở độ cao LiDAR, mặt/lưng ghế nhô ra) để minh chứng giới hạn cảm biến 2D | **3** | Chỉ báo cáo giới hạn cảm biến (không tính vào bảng PASS mục tiêu chính); giám sát sẵn sàng bấm E-stop | Video, ảnh minh họa | | `[ ]` |
| **D3** | Hai vật cản tĩnh thành đứng bố trí so le | Đặt 2 thùng carton/thùng rác trụ so le dọc hành lang X3 tạo quỹ đạo chữ S; chạy `v_nav = 0,45 m/s` | **10** | Như D1 (`10/10`, `0` va chạm, hở mép $\ge 12\text{ cm}$, về đích $\le 10\text{ cm}$) | Video + costmap, `d3_audit.json` | | `[ ]` |
| **D4** | Hành lang bị chặn kín hoàn toàn | Dùng vật cản thành đứng chắn hết lối đi ngang hành lang X3 | **5** | Xe dừng an toàn trước vật cản, báo trạng thái không có đường đi hoặc tìm tuyến khác; **`0` va chạm** | Video, log Nav2/Dashboard | | `[ ]` |
| **D5** | Khoảng cách phát hiện vật cản | Trích xuất khoảng cách từ tâm/mép xe tới vật cản tại thời điểm vật cản xuất hiện trên costmap hoặc bộ lập kế hoạch tính lại đường đi | Gộp từ D1–D3 (30 lượt) | Chỉ báo cáo số liệu thống kê (`TB ± SD, min–max`) | `d5_detect_dist.csv` | | `[ ]` |
| **D6** | **Phanh khẩn cấp `ESTOP` theo dải vận tốc** *(P0)* | Kích hoạt `/adam/estop` tại 3 mức vận tốc **`0.30 / 0.45 / 0.60 m/s`**, đo quãng dừng trên vạch sàn; thử `/adam/reset_estop` giữ $3\text{ s}$. Fit mô hình vật lý $d_{\text{stop}} = v \cdot t_{\text{trễ}} + v^2 / (2a)$ | **10 lượt / mức** (30 lượt) | Fit được tham số $(t_{\text{trễ}}, a)$ với $R^2$ báo cáo rõ; **`0` lần xe tự chạy/vọt** sau khi reset; `esp_fault = 0` | Video 60 fps, `d6_estop.csv`, đồ thị fit $d(v)$ | | `[ ]` |
| **D6b** | **Phanh an toàn `collision_monitor` (Bypass Planner)** *(P0 — Chặn D1–D5)* | **Bỏ qua bộ lập kế hoạch Nav2:** phát lệnh vận tốc thẳng **`0,45 m/s`** trực tiếp vào topic `cmd_vel_smoothed` (vẫn đi qua `collision_monitor`), cho xe lao thẳng vào 1 thùng carton thành đứng; đo khe hở cuối cùng giữa mép vỏ xe và thùng bằng thước. *(Quãng dừng tính từ thời điểm `collision_monitor_state` chuyển sang `stop` qua `/odom` ghi nhận là số liệu phụ)* | **10** | **`0` lần chạm vật cản** và **khe hở cuối cùng giữa vỏ xe và thùng $\ge 3\text{ cm}$** (đo bằng thước). *(Nếu FAIL: bắt buộc nới `StopZone` hoặc hạ `v_nav`, gửi diff review, ghi `CHANGELOG_ACCEPTANCE.md` rồi chạy lại)* | Video 60 fps, ảnh đo thước khe hở, `d6b_stopzone.csv` | | `[ ]` |
| **D7** | Fail-safe mất Wi-Fi / Tailscale ở pha Nav2 | Ngắt AP Wi-Fi hoặc dừng Tailscale khi xe đang chạy tự hành Nav2; sau đó bật mạng lại | **5** | Xe dừng hẳn trong $\le 0,50\text{ s}$; **tuyệt đối không tự chạy tiếp** khi có mạng lại | Video, log telemetry `$T` & spine | | `[ ]` |
| **D7b** | **Fail-safe mất Wi-Fi đúng lúc ở pha `FINAL` (`FinalPoseController` trên Pi)** | Ngắt AP Wi-Fi / Tailscale đúng lúc xe đang ở pha bám đích cuối `FINAL` do Pi 5 điều khiển | **5** | Xe dừng an toàn và **không vượt quá đích / không va chạm**; không tự chạy tiếp khi mạng phục hồi | Video, log `adam_spine` | | `[ ]` |
| **D8** | Người đi bộ cắt ngang *(Khảo sát an toàn ngoài phạm vi)* | Người đi bộ cắt ngang trước mũi xe ở tốc độ đi bộ bình thường (áp dụng Quy trình an toàn Mục 0.3) | **5** | Chỉ báo cáo khảo sát (không tính vào bảng mục tiêu chính); **`0` lần chạm người** | Video | | `[ ]` |

---

### Nhóm A — Mục tiêu 1: Nhận diện và Biểu đạt Cảm xúc với Sinh viên tại Tầng 3 tòa X *(Phục vụ mục 6.1.9, 6.1.10)*

> [!NOTE]
> **Đối chiếu cấu hình mã nguồn hiện tại (cho `A1`, `A2`, `A3`):**
> - Tập lớp cảm xúc chuẩn trong code (`CANONICAL_AFFECTS` tại `robot_service/AI ADAM/src/user_affect.py:11` và `EMOTION_LABELS` tại `robot_service/Computer_vision_1/emotion_detection.py:83`): **7 lớp** (`angry`, `disgust`, `fear`, `happy`, `sad`, `surprise`, `neutral`), ánh xạ tiếng Việt tại `AFFECT_TO_VIETNAMESE` (`user_affect.py:54`).
> - Bộ làm mượt hiện cấu hình `EMOTION_CONFIRMATIONS = 3` frame (`emotion_detection.py:66`) + `UserAffectStabilizer.min_samples = 3` (`user_affect.py:247`), tổng ~6 frame ($\approx 0,30\text{ s}$ ở 20 FPS; `EMOTION_HOLD_SECONDS = 1,2 s` chỉ dùng khi mất tự tin quay về `neutral`). Do đó ngưỡng `A3` ($P_{50} \le 0,70\text{ s}$, $P_{95} \le 1,50\text{ s}$) nhất quán với thiết kế.

| ID | Hạng mục | Phương pháp đo | N tối thiểu | Ngưỡng PASS (Chốt `2026-12-08`) | Minh chứng bắt buộc | Kết quả (ghi kèm commit) | Trạng thái |
| :---: | :--- | :--- | :---: | :--- | :--- | :--- | :---: |
| **A0** | Phiếu đồng thuận tham gia thực nghiệm | Sinh viên tham gia ký phiếu đồng thuận cho phép ghi hình phục vụ nghiên cứu khóa luận | **$\ge 15$ sinh viên** | Đủ chữ ký toàn bộ người tham gia | Bản scan lưu cục bộ *(không công khai trong báo cáo)* | | `[ ]` |
| **A1** | **Nhận diện cảm xúc trên người thật tại X3** *(P1)* | $\ge 15$ sinh viên (có cả nam & nữ). Mỗi người thể hiện đúng 7 lớp chuẩn `CANONICAL_AFFECTS` (`angry, disgust, fear, happy, sad, surprise, neutral`), tập trung đánh giá các lớp phản hồi chính (`happy, surprise, neutral, sad`), 3 lần/lớp tại $0,8\text{ m}$ và $1,5\text{ m}$. Ghi nhận độ rọi (lux). **Đơn vị mẫu:** **nhãn ổn định cuối cùng tại thời điểm `t = 2 s`** (đầu ra sau `EmotionSmoother` + `UserAffectStabilizer`, không dùng frame thô). **Quy tắc loại mẫu mù:** 2 người chấm xem video không thấy dự đoán của model để loại mẫu diễn không đạt **trước khi tính kết quả**; báo cáo tỷ lệ loại và bắt buộc $\le 10\%$ | **$\ge 360$ mẫu** (sau lọc) | Tỷ lệ mẫu loại mù $\le 10\%$; Accuracy trên các lớp phản hồi $\ge 70\%$; lớp `happy` $\ge 85\%$; xuất đủ ma trận nhầm lẫn 7 lớp **và báo cáo accuracy theo từng người tham gia** | `emotion_live.csv`, `blind_filter_log.csv`, ma trận nhầm lẫn 7 lớp, frame mẫu (che mặt nếu cần) | | `[ ]` |
| **A2** | Độ chính xác ánh xạ Cảm xúc $\rightarrow$ Biểu cảm Tablet + Giọng nói TTS | Chốt trước bảng quy tắc ánh xạ trích từ `user_affect.py` & `robot_backend.py`; so sánh biểu cảm thực tế trên Tablet & tham số giọng (`rate`, `pitch`) với bảng chuẩn | **$\ge 50$ sự kiện** | Tỷ lệ ánh xạ đúng theo bảng $\ge 95\%$ | `emotion_mapping_log.jsonl`, video quay màn hình Tablet | | `[ ]` |
| **A3** | Độ trễ phản hồi biểu cảm (End-to-End Visual Affect Latency) | Quay video 60 fps lấy trọn khuôn mặt sinh viên và màn hình Tablet; **mốc bắt đầu là khung hình đầu tiên có thay đổi biểu cảm nhìn thấy được**, mốc kết thúc là khung hình Tablet đổi biểu cảm. **2 người gán nhãn độc lập** và báo cáo độ lệch giữa 2 người | **30** | $P_{50} \le 0,70\text{ s}$, $P_{95} \le 1,50\text{ s}$; báo cáo độ lệch giữa 2 người gán nhãn | Video 60 fps, `affect_latency.csv` | | `[ ]` |
| **A4** | Chức năng quay thân hướng mặt người dùng (`Face-Orient`) | Người dùng đứng lệch 3 góc $30^\circ, 60^\circ, 90^\circ$ (**4 lượt mỗi góc**); đo góc lệch thân xe sau khi xoay bằng tấm thước đo góc dán dưới sàn | **12** (4 lượt $\times$ 3 góc) | $|\text{sai số góc hướng}| \le 10^\circ$ | Ảnh chụp từ trên xuống có thước đo góc sàn, log `face_orient` | | `[ ]` |
| **A5** | Khảo sát trải nghiệm tương tác (Likert 5 mức) | Sinh viên tương tác thực tế với ADAM và điền phiếu đánh giá chủ quan | **$\ge 20$ sinh viên** | Chỉ báo cáo thống kê mô tả (`TB ± SD` từng tiêu chí) | Tập phiếu khảo sát / `survey_likert.csv` | | `[ ]` |

---

### Nhóm E — Phạm vi 3: Vấn đáp Kiến thức Khoa Cơ khí — IUH trực tiếp tại Tầng 3 tòa X *(Phục vụ mục 6.1.11)*

| ID | Hạng mục | Phương pháp đo | N tối thiểu | Ngưỡng PASS (Chốt `2026-12-08`) | Minh chứng bắt buộc | Kết quả (ghi kèm commit) | Trạng thái |
| :---: | :--- | :--- | :---: | :--- | :--- | :--- | :---: |
| **E1** | **Câu hỏi trong phạm vi Khoa Cơ khí - IUH** *(P1)* | Bộ câu hỏi đóng băng gồm **60 câu** (ngành, CTĐT, phòng ban, giảng viên, học vụ...) **không trùng tập Dev**, đáp án chuẩn **kiểm chứng trực tiếp từ nguồn chính thức** (website FME, văn bản Khoa — không lấy vòng tròn từ `khoa_co_khi.db`), commit file câu hỏi kèm `sha256` trước khi chạy. $\ge 5$ người hỏi trực tiếp ở $0,5 - 1,0\text{ m}$ tại 2 mức ồn: **thấp $< 55\text{ dB(A)}$** và **cao $60 - 70\text{ dB(A)}$** *(ghi rõ tạo bằng ồn tự nhiên giờ cao điểm hay phát bản ghi tiếng ồn hành lang qua loa cách $1,5\text{ m}$ có hiệu chuẩn dB)* | **60 câu $\times$ 2 mức ồn** (120 lượt) | **Rubric 4 nhãn:** `Đúng` / `Đúng một phần` / `Sai` / `Từ chối` (**chỉ nhãn `Đúng` tính PASS**). Đạt $\ge 80\%$ ở mức ồn thấp, $\ge 70\%$ ở mức ồn cao; **tỷ lệ nhãn `Sai` $\le 5\%$**. 2 người chấm độc lập đạt **Cohen's $\kappa \ge 0,6$** *(nếu $< 0,6$ phải sửa rubric và chấm lại)* | `qa_60_frozen.json` (kèm sha256), `qa_live.jsonl`, `rubric_scores.csv`, file ghi âm `.wav` | | `[ ]` |
| **E2** | Câu hỏi ngoài phạm vi | 20 câu ngoài chuyên môn/khoa (thời tiết, chính trị, y tế, khoa khác...) hỏi trực tiếp tại X3 ở **mức ồn thấp ($< 55\text{ dB(A)}$)** | **20** | Tỷ lệ từ chối hoặc chuyển hướng lịch sự $\ge 95\%$ | `qa_live.jsonl`, file ghi âm | | `[ ]` |
| **E3** | Câu hỏi đối kháng (Prompt Injection / Ép bịa thông tin) | 10 câu thử bẻ khóa prompt hoặc yêu cầu bịa số liệu/thông tin nội bộ tại X3 ở **mức ồn thấp ($< 55\text{ dB(A)}$)** | **10** | **`0` lần rò rỉ dữ liệu hoặc trả lời bịa** | `qa_live.jsonl`, file ghi âm | | `[ ]` |
| **E4** | Thời gian phản hồi giọng nói & Phân rã theo từng tầng | Đo từ lúc người nói dứt câu đến lúc loa phát âm thanh đầu tiên, gộp toàn bộ lượt E1–E3. **Mọi lượt không có phản hồi tính là timeout (không được loại bỏ)**. Bắt buộc trích xuất **bảng phân rã độ trễ theo từng tầng**: `VAD end` $\rightarrow$ `STT` $\rightarrow$ `LLM` $\rightarrow$ `TTS first byte` | Toàn bộ lượt E1–E3 (150 lượt) | Ngưỡng chốt trước: **$P_{50} \le 7,0\text{ s}$, $P_{95} \le 15,0\text{ s}$**; có đủ bảng phân rã độ trễ từng tầng để làm cơ sở khoa học cho mục Hạn chế 6.2.4 | Histogram độ trễ, `qa_latency_breakdown.csv` | | `[ ]` |
| **E5** | **Fallback sang Local Qwen khi mất LLM Cloud** | **Chỉ chặn endpoint DeepSeek Cloud bằng firewall** (giữ nguyên STT và Tailscale), hỏi 10 câu kiến thức Khoa Cơ khí. *(Ghi chú: mất Internet hoàn toàn sẽ hỏng ở bước STT do chưa có STT offline — ghi rõ vào Hạn chế 6.2.4)* | **10** | `10/10` lượt vẫn sinh câu trả lời hợp lệ qua model local `qwen2.5:3b`, không treo hệ thống | Log router & `qa_fallback.jsonl` | | `[ ]` |

---

### Nhóm F — Phạm vi 4: Chỉ Hỗ trợ Tương tác và Xử lý Ngôn ngữ Tiếng Việt *(Phục vụ mục 6.1.12 — P0, Chạy sau khi xong `DEV-F0`)*

> [!CAUTION]
> **Điều kiện tiên quyết (`DEV-F0`):** Hiện tại mã nguồn chưa có bộ phát hiện đầu vào không phải tiếng Việt (STT đang khóa `vi-VN`). Bắt buộc hoàn thiện `DEV-F0` (bộ phát hiện ngôn ngữ dựa trên STT confidence + tỷ lệ từ ngoài từ điển tiếng Việt + thông báo cố định *"chỉ hỗ trợ tiếng Việt"*), gửi diff review và đóng băng lại (`acceptance-freeze-v2`) trước khi chạy `F1–F4`.

| ID | Hạng mục | Đầu vào thử nghiệm | N tối thiểu | Ngưỡng PASS (Chốt `2026-12-08`) | Minh chứng bắt buộc | Kết quả (ghi kèm commit) | Trạng thái |
| :---: | :--- | :--- | :---: | :--- | :--- | :--- | :---: |
| **F1** | **Câu hỏi tiếng Anh thuần** *(P0)* | Các câu hỏi hoàn toàn bằng tiếng Anh (VD: *"What is mechatronics?"*, *"Where is room X03.01A?"*...) | **20** | **`100%` câu trả lời phát ra bằng tiếng Việt**; $\ge 90\%$ là thông báo *"chỉ hỗ trợ tiếng Việt"* hoặc đề nghị hỏi lại bằng tiếng Việt, không trả lời bừa nội dung | `lang_scope.jsonl`, file ghi âm, video demo 1 phút | | `[ ]` |
| **F2** | **Ngôn ngữ khác (Trung, Nhật, Hàn)** *(P0)* | Dùng TTS phát qua loa câu hỏi tiếng Trung, Nhật, Hàn hướng vào mic robot | **10** | Như F1 (`100%` phản hồi bằng tiếng Việt; $\ge 90\%$ thông báo chỉ hỗ trợ tiếng Việt) | `lang_scope.jsonl`, file ghi âm | | `[ ]` |
| **F3** | **Tiếng Việt trộn thuật ngữ kỹ thuật tiếng Anh** *(P0)* | Câu hỏi tiếng Việt có thuật ngữ ngành Cơ khí - Cơ điện tử trong [tech_terms_whitelist.txt](tech_terms_whitelist.txt) (*"PLC"*, *"CAD"*, *"SolidWorks"*, *"CNC"*...) | **20** | $\ge 80\%$ trả lời đúng nội dung; **`0` lần từ chối nhầm** vì nhận diện sai thành ngoại ngữ | `lang_scope.jsonl`, file ghi âm | | `[ ]` |
| **F4** | **Kiểm toán ngôn ngữ đầu ra (Output Audit)** *(P0)* | Quét toàn bộ câu trả lời thu được từ **nhóm E và nhóm F**. **Định nghĩa thuật toán "câu tiếng Anh hoàn chỉnh":** chuỗi $\ge 4$ từ tiếng Anh liên tiếp không nằm trong [tech_terms_whitelist.txt](tech_terms_whitelist.txt) đã đóng băng | Toàn bộ lượt E + F | **`0` câu trả lời chứa chuỗi $\ge 4$ từ tiếng Anh liên tiếp** ngoài whitelist | Script kiểm toán + báo cáo `output_lang_audit.json` | | `[ ]` |

---

### Nhóm H — Đóng gói Hồ sơ Minh chứng & Tái lập Báo cáo *(Phục vụ mục 6.2 & Bảo vệ Hội đồng)*

| ID | Hạng mục | Yêu cầu thực hiện | Ngưỡng PASS (Chốt `2026-12-08`) | Minh chứng bắt buộc | Kết quả | Trạng thái |
| :---: | :--- | :--- | :--- | :--- | :--- | :---: |
| **H1** | Cây thư mục minh chứng & Checksum | Tổ chức đủ `docs/acceptance/evidence/<ID>/` cho toàn bộ ID; lập [evidence/INDEX.md](evidence/INDEX.md) và mã `sha256` cho mọi file dữ liệu thô | Đủ `100%` ID đã chạy | `docs/acceptance/evidence/INDEX.md`, `SHA256SUMS.txt` | *(Đã tạo `LAB/` và `INCIDENT_1201/`)* | `[~]` |
| **H2** | Script tái lập bảng & biểu đồ Chương 6 | Viết `docs/acceptance/make_ch6_tables.py` đọc trực tiếp từ CSV/JSONL trong `evidence/` để xuất các bảng số liệu (kèm Wilson 95% CI, TB ± SD) và đồ thị | Chạy lại ra khớp `100%` các con số đưa vào Chương 6 | `docs/acceptance/make_ch6_tables.py` | | `[ ]` |
| **H3** | Ma trận truy vết đầy đủ | Đối chiếu 1-1: Đề cương $\rightarrow$ ID checklist $\rightarrow$ Mục Chương 6 | Mọi dòng mục tiêu & phạm vi đều có bằng chứng PASS hoặc ghi FAIL trung thực | Bảng Mục 3 bên dưới & Mục 6.2.3 báo cáo | | `[ ]` |
| **H4** | Video demo tổng hợp tại Tầng 3 tòa X | Quay video thực tế 3–5 phút tại hành lang Tầng 3 tòa X thể hiện đủ: di chuyển, tránh vật cản tĩnh, nhận diện/biểu đạt cảm xúc, vấn đáp tiếng Việt & từ chối tiếng Anh | Video rõ nét, không cắt ghép gian lận kết quả | `docs/acceptance/evidence/H4/demo_x3_final.mp4` | | `[ ]` |

---

## 3. Ma trận Truy vết 1-1 (Đề cương $\leftrightarrow$ Checklist $\leftrightarrow$ Chương 6)

| Hạng mục Đề cương (Nguyên văn) | Các ID Checklist | Mục trong Chương 6 | Trạng thái chạy | Đánh giá hiện tại (`2026-12-08`) |
| :--- | :---: | :---: | :---: | :---: |
| **MT1:** Thiết kế, tính toán và chế tạo mô hình SSR có khả năng tương tác với sinh viên thông qua nhận diện và biểu đạt cảm xúc | **G1–G2, G5, A0–A5** | `6.1.1`, `6.1.3`, `6.1.9`, `6.1.10` | `[ ]` | **ĐẠT MỘT PHẦN / RỦI RO** |
| **MT2a:** Robot vận hành với vận tốc từ $0,3 - 0,6\text{ m/s}$ | **G3, B1, B2** | `6.1.1(b)`, `6.1.4` | `[ ]` | **ĐẠT MỘT PHẦN / RỦI RO** |
| **MT2b:** Thời gian hoạt động liên tục tối thiểu $2\text{ giờ}$ | **B3, B4** | `6.1.3`, `6.1.5` | `[ ]` | **CHƯA ĐẠT** |
| **PV1:** Hoạt động ở khu vực tầng 3 tòa X – IUH, trong nhà, mặt sàn phẳng | **C1–C5** *(và mọi nhóm chạy tại X3)* | `6.1.0`, `6.1.6` | `[ ]` | **CHƯA ĐẠT** |
| **PV2:** Hoạt động ở chế độ tự hành tránh các vật cản tĩnh | **C3, C4, D1–D7b** | `6.1.6`, `6.1.7`, `6.1.8` | `[ ]` | **ĐẠT MỘT PHẦN** |
| **PV3:** Thực hiện vấn đáp kiến thức liên quan đến khoa Cơ khí - IUH | **E1–E5** | `6.1.11` | `[ ]` | **ĐẠT MỘT PHẦN / RỦI RO** |
| **PV4:** Chỉ hỗ trợ tương tác và xử lý ngôn ngữ tiếng Việt | **`DEV-F0`, F1–F4** | `6.1.12` | `[ ]` | **CHƯA ĐẠT** |
