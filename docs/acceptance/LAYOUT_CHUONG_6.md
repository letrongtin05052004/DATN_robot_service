# LAYOUT CHƯƠNG 6: KẾT QUẢ THỰC NGHIỆM VÀ HƯỚNG PHÁT TRIỂN

- **Đề tài:** Thiết kế, tính toán và chế tạo mô hình Smart Robot Service (SSR) — Robot ADAM
- **Đơn vị:** Khoa Công nghệ Cơ khí — Bộ môn Cơ điện tử — Đại học Công nghiệp TP.HCM (IUH)
- **Giảng viên hướng dẫn:** *(Điền họ tên GVHD)*
- **Tham chiếu bố cục:** Kế thừa cấu trúc mạch lạc của mẫu khóa luận `CDT12` (Khoa Công nghệ Cơ khí — IUH) và mở rộng theo chuẩn thực nghiệm định lượng, thống kê và ma trận truy vết mục tiêu đề tài.
- **Liên kết Checklist nghiệm thu:** [NGHIEM_THU_CH6.md](NGHIEM_THU_CH6.md) | **Nhật ký thay đổi:** [CHANGELOG_ACCEPTANCE.md](CHANGELOG_ACCEPTANCE.md)

---

## Nguyên tắc Trình bày Bắt buộc cho Toàn bộ Chương 6

1. **Cấu trúc 5 bước cho mỗi tiểu mục thực nghiệm:**
   > **Mục đích** $\rightarrow$ **Điều kiện & dụng cụ đo** $\rightarrow$ **Quy trình thử nghiệm** $\rightarrow$ **Kết quả (Bảng + Biểu đồ + Ảnh hiện trường)** $\rightarrow$ **Nhận xét & phân tích nguyên nhân sai số**.
2. **Quy chuẩn thống kê:**
   - Mọi tỷ lệ thành công ghi dạng **`k/N (%)`** kèm khoảng tin cậy **Wilson 95% CI**.
   - Mọi đại lượng liên tục ghi **`TB ± SD, min–max, P95, N`**.
3. **Tính trung thực khoa học:**
   - Số liệu đo trong phòng lab (`lab_square_map`) **chỉ được trình bày là giai đoạn tiền nghiệm thu**, không dùng thay thế cho số liệu trên **Tầng 3 tòa X**.
   - Trình bày thẳng thắn mọi hạn chế và sự cố thực tế (kể cả sự cố mất định vị AMCL ngày `01/12` cùng giải pháp khắc phục và số liệu kiểm chứng sau khắc phục).
   - Mọi nhận định về nguyên nhân hạn chế trong mục `6.2.4` chỉ được viết khẳng định **sau khi đã có số liệu thực nghiệm** (các điểm chưa đo xong phải đánh dấu chờ số liệu).
   - Không đưa các hạng mục ngoài phạm vi (người đi bộ cắt ngang `D8`, ghế chân mảnh `D2b`) hoặc mục tiêu nội bộ chưa đạt (độ trễ thoại $\le 3,5\text{ s}$) vào bảng kết luận mục tiêu chính; chỉ trình bày riêng ở phần khảo sát bổ sung / hạn chế / hướng phát triển.

---

## CHƯƠNG 6. KẾT QUẢ THỰC NGHIỆM VÀ HƯỚNG PHÁT TRIỂN

### 6.1. Kết quả thực nghiệm

#### 6.1.0. Điều kiện và phương pháp thực nghiệm *(Nâng cấp so với mẫu CDT12)*
- **Khu vực thử nghiệm (Tầng 3 tòa X — IUH):**
  - Hình sơ đồ mặt bằng tầng 3 tòa X: chồng bản đồ `floor_x3_map.pgm` lên sơ đồ kiến trúc, đánh dấu rõ trạm `home`, 14 điểm `teachpoint` phòng học/PTN (`X03.01A` $\rightarrow$ `X03.12`), các vị trí đặt vật cản tĩnh và đoạn đường thẳng $15\text{ m}$ đo vận tốc ($3\text{ m}$ tăng tốc + $10\text{ m}$ đo + $2\text{ m}$ giảm tốc).
  - Ảnh chụp thực tế hành lang tầng 3 tòa X: góc toàn cảnh, khu vực cửa kính phản xạ LiDAR, bề mặt sàn gạch phẳng.
- **Bảng điều kiện môi trường đo đạc:** Độ rọi ánh sáng (lux) tại 5 vị trí dọc hành lang, độ ồn nền $\text{dB(A)}$ ở giờ thấp điểm ($< 55\text{ dB(A)}$) và giờ cao điểm ($60 - 70\text{ dB(A)}$), đặc tính mặt sàn.
- **Bảng dụng cụ đo kiểm chuẩn:** Thước dây, máy đo khoảng cách laser, camera quay 60 fps (bấm giờ khung hình), máy đo độ rọi (lux meter), máy/ứng dụng đo độ ồn $\text{dB(A)}$, đồng hồ vạn năng VOM / ampe kìm.
- **Bảng cấu hình phần mềm & phần cứng chốt nghiệm thu:** git tag `acceptance-freeze-v1`, commit hash, mã `sha256` các file cấu hình (`nav2_real_params.yaml`, `floor_x3_map.pgm`, `floor_x3_waypoints.yaml`), phiên bản firmware ESP32 và phiên bản các mô hình AI/CV.
- **Quy tắc thống kê & an toàn:** Nêu rõ toàn bộ ngưỡng PASS đã được đóng băng trước khi thực nghiệm (`2026-12-08`); mọi lượt chạy (kể cả FAIL) đều được ghi log đầy đủ; áp dụng quy trình an toàn có người giám sát cầm E-stop và biển báo.

#### 6.1.1. Đánh giá hệ cơ khí, điện và kiểm chứng tính toán thiết kế *(Ánh xạ: G1, G2, G3, G5)*
- **(a) Kết cấu khung và vỏ mô hình (`G1`):** Ảnh chụp hoàn thiện 4 góc của robot ADAM; bảng so sánh kích thước bao, bán kính thân ($R = 0,253\text{ m}$), chiều cao mặt phẳng quét LiDAR thực tế so với thiết kế CAD (sai lệch kích thước $\le \pm 2\%$ hoặc $\pm 5\text{ mm}$); báo cáo khối lượng thực tế và giải thích chênh lệch so với CAD (dây điện, ốc vít, keo, pin).
- **(b) Hệ truyền động và điều khiển tốc độ bánh xe (`G3`):** Bảng tổng hợp kết quả bench Phase 1.1–1.7 chạy lại trên `fw_bench.py` (bám vận tốc, soak $600\text{ s}$, đảo chiều liên tục $\pm 0,40\text{ m/s}$, `p95_dt`, `fault = 0`); đồ thị đáp ứng bước RPM của bộ điều khiển PI trên ESP32.
- **(c) Hệ thống lái vi sai (Differential Drive):** Kết quả hiệu chuẩn tham số động học thực tế $R_{\text{eff}} = 0,0507\text{ m}$, $B_{\text{eff}} = 0,399\text{ m}$ (đi thẳng $2\text{ m}$, xoay $360^\circ$, quỹ đạo khép kín UMBmark); đồ thị quỹ đạo thực tế vs lý tưởng.
- **(d) Hệ thống điện và nguồn cấp (`G2`):** Sơ đồ phân phối nguồn (pin 6S $\rightarrow$ các mạch hạ áp cho động cơ, ESP32, Pi 5, LiDAR, mạch âm thanh); bảng điện áp các rail khi có tải nặng (đảm bảo rail 5V Pi 5 $\ge 4,90\text{ V}$, `throttled = 0x0`); ảnh chụp thực tế tủ điện / bo mạch bên trong robot.
- **(e) Kiểm chứng tính toán thiết kế (`G5`):** Bảng so sánh công suất và mô-men tính toán lý thuyết ở Chương 3–4 với số đo dòng điện và công suất thực tế tại `B4` khi xe chạy ổn định ở $0,60\text{ m/s}$, kèm phân tích sai lệch do hiệu suất bộ truyền và ma sát lăn.

#### 6.1.2. Điều khiển từ xa (Teleop) và giao diện giám sát *(Ánh xạ: G4)*
- Ảnh chụp song song giữa giao diện giám sát (`cdt14_dashboard` / RViz2) và trạng thái thực tế của robot trên sàn.
- Bảng đo độ trễ truyền lệnh và thời gian dừng hẳn khi nhả lệnh điều khiển ở các mức tốc độ $0,30 - 0,60\text{ m/s}$ (đo từ video 60 fps, $N = 10$).

#### 6.1.3. Thông số cơ bản: tải và năng lượng tiêu thụ *(Ánh xạ: B4)*
- Bảng dòng điện và công suất tiêu thụ thực tế theo 4 chế độ vận hành: (1) Đứng yên (Idle), (2) Tương tác Vision + Audio + Tablet, (3) Di chuyển $0,30\text{ m/s}$, (4) Di chuyển $0,60\text{ m/s}$ (mỗi chế độ đo $60\text{ s}$).
- Phân tích tỷ trọng tiêu thụ năng lượng giữa hệ truyền động và khối tính toán/tương tác, dùng làm cơ sở đối chiếu với `B3` và `G5`.

#### 6.1.4. Thực nghiệm vận tốc thực tế — Mục tiêu 2a ($0,3 - 0,6\text{ m/s}$) *(Ánh xạ: B1, B2)*
- Sơ đồ bố trí đoạn đường đo trên hành lang tầng 3 tòa X ($3\text{ m}$ tăng tốc + $10,00\text{ m}$ đo + $2\text{ m}$ giảm tốc; camera 60 fps đặt vuông góc, mốc mép trước vỏ xe).
- Bảng kết quả đo vận tốc thực tế $v = s/t$ tại 4 mức đặt (`0.30 / 0.40 / 0.50 / 0.60 m/s`, $N = 10$ lượt/mức) cho chế độ Teleop và 3 mức (`0.30 / 0.45 / 0.60 m/s`, $N = 5$ lượt/mức, kèm cấu hình `velocity_smoother` & `desired_linear_vel` riêng) cho chế độ tự hành Nav2.
- Đồ thị tuyến tính giữa $v_{\text{cmd}}$ và $v_{\text{meas}}$ kèm đường chuẩn lý tưởng $y = x$ và thanh sai số (%).
- Đồ thị đặc tính vận tốc $v(t)$ theo thời gian trích từ `/odom` của một lượt chạy điển hình.

#### 6.1.5. Thực nghiệm thời gian hoạt động liên tục — Mục tiêu 2b ($\ge 2\text{ giờ}$) *(Ánh xạ: B3)*
- Mô tả kịch bản xả pin hỗn hợp thực tế theo chu kỳ 10 phút (6 phút tuần tra hành lang X3 ở $0,45\text{ m/s}$ + 4 phút tương tác đầy đủ Vision/Voice/Tablet), không sạc, không thay pin giữa chừng.
- Khai báo minh bạch phạm vi nguồn cấp: thời gian $\ge 2\text{ giờ}$ áp dụng cho **robot di động ADAM (pin 6S, OCV khởi đầu $\ge 24,20\text{ V}$ sau nghỉ 30 phút, chạy đủ 120 phút trước khi `PowerMonitor` báo pin yếu `20,0 V` debounce `3 s`) + Tablet gắn trên thân**; Laptop được khai báo là **trạm mặt đất (Ground Control Station)**.
- Đồ thị đường cong điện áp pin $V_{\text{bat}}(t)$ trong suốt $\ge 120\text{ phút}$ có đánh dấu rõ các pha di chuyển và pha tương tác.
- Bảng tổng hợp: điện áp đầu/cuối, % pin Tablet đầu/cuối, tổng số `esp_fault`, nhiệt độ SoC Raspberry Pi 5 (TB/max, trạng thái throttle), đối chiếu vận tốc $v = s/t$ 3 lượt đầu ca vs 3 lượt cuối ca trên đoạn $10\text{ m}$ ở $0,45\text{ m/s}$.

#### 6.1.6. Định vị và tự hành tại Tầng 3 tòa X — Phạm vi 1 & 2 *(Ánh xạ: C1–C5)*
- **6.1.6.1. Giai đoạn tiền nghiệm thu trong phòng thí nghiệm (Lab):** Tóm tắt gọn trong 1 bảng các kết quả `V4`, `V8`, `4.3` trên `lab_square_map` (làm cơ sở trước khi hạ sàn X3).
- **6.1.6.2. Đánh giá chất lượng bản đồ hành lang Tầng 3 tòa X (`C1`):** Bảng đối chiếu 8 kích thước đo bằng máy laser thực tế với kích thước đo trên bản đồ `floor_x3_map.pgm`.
- **6.1.6.3. Đánh giá khởi tạo định vị (`C2`):** Kết quả `10/10` lần khởi động nguội (cold start) đặt pose từ tọa độ `home` qua Dashboard (`nav_manager`, không dùng `global_localizer` mù) kèm sai số vị trí và yaw đo bằng thước trên vạch sàn.
- **6.1.6.4. Tự hành 2 điểm (`C3`: `home` $\leftrightarrow$ `X03.06`, $\approx 38,6\text{ m}$/chiều) và tự hành đa điểm (`C4`) tại `v_nav = 0,45 m/s`:**
  - Trình bày cách dán vạch Ground Truth từ mốc kiến trúc cố định (`teachpoint_marks.csv`) và công thức đo góc yaw vật lý $\text{yaw} = \arctan(\Delta / L)$.
  - Ảnh chụp thực tế robot tại các điểm dừng trên hành lang X3 đặt song song giao diện RViz2 / Dashboard.
  - Bảng thống kê sai số điểm dừng (vị trí & góc yaw đo vật lý) theo từng `teachpoint` (`home` và 14 phòng `X03.01A`–`X03.12`).
  - Biểu đồ Boxplot phân bố sai số vị trí (cm) và sai số góc yaw ($^\circ$) qua $\ge 45$ chặng (kèm tỷ lệ đạt & Wilson 95% CI).
- **6.1.6.5. Phân tích sự cố mất định vị AMCL ngày `01/12` và hiệu quả giải pháp (`C5`):** Trình bày trung thực nguyên nhân (hành lang dài, cửa kính, khởi tạo pose — minh chứng tại `evidence/INCIDENT_1201/`), giải pháp khắc phục (anchor init, tinh chỉnh AMCL/keepout) và minh chứng `0` lần mất định vị trong toàn bộ lượt chạy `C3`, `C4`, `B3`.

#### 6.1.7. Thực nghiệm tự hành tránh vật cản tĩnh — Phạm vi 2 *(Ánh xạ: D1–D5, D2b)*
- **Tiền nghiệm thu phòng lab:** Tóm tắt ngắn gọn kết quả `p45` (`11/11` lượt lách vật cản tĩnh trong phòng lab, ghi rõ chỉ là tiền nghiệm thu).
- **Thực nghiệm chính thức tại Tầng 3 tòa X (`v_nav = 0,45 m/s`):**
  - Ảnh chụp các loại vật cản tĩnh thành đứng sử dụng trên hành lang X3 (`obstacles.csv`: thùng carton giữa hành lang, thùng rác trụ sát tường, 2 vật cản so le, chặn kín lối đi).
  - Chuỗi ảnh hiện trường đặt song song hình ảnh `local_costmap` và quỹ đạo lập lại (re-planning) của robot.
  - Bảng tổng hợp 4 kịch bản (`D1–D4`): tỷ lệ vượt qua (`k/N`, Wilson 95% CI), khoảng cách phát hiện vật cản (`D5`), khoảng hở mép vỏ tối thiểu ($\ge 12\text{ cm}$), sai số về đích sau khi lách ($\le 10\text{ cm}$), số lần va chạm (`0`).
- **Phân tích giới hạn của LiDAR 2D:** Khảo sát minh họa với vật cản thấp hơn mặt phẳng quét ($\approx 24,6\text{ cm}$) và ghế chân mảnh (`D2b` — khảo sát ngoài bảng PASS).

#### 6.1.8. Thực nghiệm an toàn và cơ chế Fail-Safe *(Ánh xạ: D6, D6b, D7, D7b, D8)*
- **Phanh khẩn cấp `ESTOP` theo dải vận tốc (`D6`) và đối chiếu hình học `StopZone` (`D6b`):**
  - Bảng và đồ thị quãng dừng $d_{\text{stop}}(v)$ tại `0.30 / 0.45 / 0.60 m/s` kèm mô hình fit $d = v \cdot t_{\text{trễ}} + v^2/(2a)$.
  - Thử nghiệm phanh an toàn `collision_monitor` (`D6b`, bypass planner qua `cmd_vel_smoothed` ở `0,45 m/s`) chứng minh `0` va chạm và khe hở cuối cùng $\ge 3\text{ cm}$ so với hình học `StopZone` (`14,7 cm`).
- **Fail-safe mất kết nối Wi-Fi / Tailscale:** Trình bày cả 2 trường hợp — pha tự hành Nav2 (`D7`, dừng $\le 0,50\text{ s}$) và pha bám đích cuối `FINAL` trên Pi 5 (`D7b`, dừng an toàn, không vượt đích).
- **Khảo sát an toàn bổ sung (ngoài phạm vi đề tài):** Trình bày riêng kết quả `D8` (người đi bộ cắt ngang — vật cản động) với ghi chú rõ đây là khảo sát an toàn bổ sung, không tính vào mục tiêu chính.

#### 6.1.9. Thực nghiệm nhận diện cảm xúc — Mục tiêu 1 *(Ánh xạ: A0, A1)*
- Tóm tắt số liệu đánh giá offline làm cơ sở: kết quả mô hình FER2013 TFLite (`65,14%` / `66,30%` Adaptive TTA) và benchmark hiệu năng thời gian thực trên Raspberry Pi 5 (`20,2–22,0 FPS`, độ trễ Active $P_{50} = 45,9 - 47,1\text{ ms}$, nhiệt độ $\le 76^\circ\text{C}$, `0%` throttle).
- Kết quả thực nghiệm trên người thật tại Tầng 3 tòa X (`A1`, $\ge 15$ sinh viên, $\ge 360$ mẫu sau lọc mù $\le 10\%$, đánh giá trên đầu ra sau smoother trong cửa sổ $2\text{ s}$):
  - Ma trận nhầm lẫn (Confusion Matrix) 7 lớp chuẩn `CANONICAL_AFFECTS` và bảng độ chính xác các lớp phản hồi (`happy`, `surprise`, `neutral`, `sad`).
  - Bảng/biểu đồ accuracy theo từng người tham gia, theo khoảng cách ($0,8\text{ m}$ vs $1,5\text{ m}$) và theo độ rọi (lux).
  - Phân tích hệ quả và cơ chế làm mượt (`EmotionSmoother` + `UserAffectStabilizer`) giảm tác động khi nhận diện nhầm.
  - Ảnh minh họa nhận diện thực tế (đã có phiếu đồng thuận `A0`, che mặt nếu người tham gia yêu cầu).

#### 6.1.10. Thực nghiệm biểu đạt cảm xúc và tương tác — Mục tiêu 1 *(Ánh xạ: A2, A3, A4, A5)*
- Bảng ánh xạ quy tắc từ cảm xúc người dùng + ngữ cảnh hội thoại $\rightarrow$ biểu cảm khuôn mặt Tablet (`AdamEmotion`) + giọng điệu TTS (`rate`, `pitch`).
- Lưới ảnh chụp thực tế các biểu cảm đặc trưng hiển thị trên màn hình Tablet.
- Bảng kết quả đo định lượng: tỷ lệ ánh xạ đúng quy tắc (`A2`, $\ge 95\%$), độ trễ phản hồi biểu cảm end-to-end đo từ video 60 fps bởi 2 người gán nhãn độc lập (`A3`, $P_{50} \le 0,70\text{ s}$, $P_{95} \le 1,50\text{ s}$), và độ chính xác quay thân hướng mặt `Face-Orient` (`A4`, $N = 12$, 4 lượt/góc $30^\circ/60^\circ/90^\circ$, sai số $\le 10^\circ$).
- Tóm tắt kết quả khảo sát trải nghiệm sinh viên theo thang Likert 5 mức (`A5`, $\ge 20$ sinh viên).

#### 6.1.11. Thực nghiệm vấn đáp kiến thức Khoa Cơ khí - IUH — Phạm vi 3 *(Ánh xạ: E1–E5)*
- Sơ đồ tổng thể pipeline vấn đáp giọng nói tiếng Việt (INMP441 $\rightarrow$ Hybrid Silero/Motion VAD $\rightarrow$ STT $\rightarrow$ Scope Guard + Hybrid RAG `khoa_co_khi.db` $\rightarrow$ Local Qwen / Cloud DeepSeek $\rightarrow$ Output Guard $\rightarrow$ TTS $\rightarrow$ Loa).
- Bảng tổng hợp benchmark offline: Dev D (`75,67%`), Holdout v3 (`69,67%`), Zero Data Leakage (`0,00%`), Fallback Local (`100%`).
- Bảng kết quả thực nghiệm vấn đáp trực tiếp ngoài hành lang Tầng 3 tòa X (`E1–E3`, `E5` mất LLM cloud) trên bộ 60 câu đối chiếu nguồn chính thức FME, phân tách theo 2 mức ồn ($< 55\text{ dB(A)}$ và $60 - 70\text{ dB(A)}$), theo rubric 4 nhãn kèm tỷ lệ `Sai` ($\le 5\%$) và hệ số đồng thuận **Cohen's $\kappa \ge 0,6$**.
- Biểu đồ Histogram phân bố thời gian phản hồi thoại và **bảng phân rã độ trễ theo từng tầng** (`VAD end -> STT -> LLM -> TTS first byte`, `E4`).
- Bảng phân loại nguyên nhân lỗi: lỗi nhận dạng tiếng nói (STT), lỗi truy xuất tri thức (RAG), và lỗi sinh câu trả lời (LLM).

#### 6.1.12. Thực nghiệm giới hạn ngôn ngữ tiếng Việt — Phạm vi 4 *(Ánh xạ: `DEV-F0`, F1–F4)*
- Bảng tổng hợp hành vi hệ thống trên 4 nhóm đầu vào: (1) Tiếng Việt thuần, (2) Tiếng Việt trộn thuật ngữ kỹ thuật tiếng Anh (theo [tech_terms_whitelist.txt](tech_terms_whitelist.txt)), (3) Tiếng Anh thuần (`F1`), (4) Ngôn ngữ khác Trung/Nhật/Hàn (`F2`).
- Kết quả kiểm toán ngôn ngữ đầu ra (`F4`): chứng minh `100%` phản hồi bằng tiếng Việt, `0` chuỗi $\ge 4$ từ tiếng Anh liên tiếp ngoài whitelist và `0` lần từ chối nhầm câu tiếng Việt có thuật ngữ kỹ thuật (`F3`).

---

### 6.2. Kết luận

#### 6.2.1. Đánh giá kết quả thử nghiệm hoạt động của hệ thống *(Kế thừa & nâng cấp từ CDT12)*
- Bảng tổng hợp gồm các cột:
  `Mục tiêu / Phạm vi | Hạng mục thử nghiệm | Số lần thử (N) | Số lần đạt (k) | Tỷ lệ % (Wilson 95% CI) | Đánh giá (Đạt / Chưa đạt)`

#### 6.2.2. Đánh giá kết quả điều khiển và xử lý của hệ thống *(Kế thừa & nâng cấp từ CDT12)*
- Bảng tổng hợp gồm các cột:
  `Phân hệ / Mục tiêu | Kết quả định lượng (TB ± SD / P50 / P95) | Nguyên nhân sai số / lỗi | Đánh giá`

#### 6.2.3. Ma trận truy vết Mục tiêu & Phạm vi đề cương *(Mục nâng cấp trọng tâm)*
- Bảng ánh xạ 1-1: `Nội dung Đề cương (MT1, MT2a, MT2b, PV1–PV4) | Các ID Checklist (NGHIEM_THU_CH6.md) | Tiểu mục Chương 6 | Trạng thái nghiệm thu cuối cùng`.

#### 6.2.4. Hạn chế của đề tài *(Trình bày trung thực dựa trên dữ liệu đo được)*
1. Thời gian phản hồi thoại thực tế còn lớn hơn mục tiêu trải nghiệm lý tưởng $3,5\text{ s}$ *(nguyên nhân phân rã từng tầng: chờ số liệu thực nghiệm `E4` xác nhận)*.
2. Khi mất kết nối Internet hoàn toàn, chức năng nhận dạng tiếng nói (STT) không hoạt động do hệ thống chưa triển khai mô hình STT offline trên robot.
3. Độ chính xác đánh giá tự động trên tập Holdout v3 mới đạt $69,67\%$, vẫn còn sai sót với các câu hỏi phức tạp hoặc suy luận nhiều bước.
4. Mô hình nhận diện cảm xúc FER2013 còn hạn chế ở một số lớp cảm xúc dễ nhầm lẫn (như `fear`, `sad`) *(ảnh hưởng của độ rọi / khoảng cách thực tế tại hành lang X3: chờ số liệu thực nghiệm `A1` xác nhận)*.
5. Kiến trúc hệ thống hiện tại còn phụ thuộc Laptop làm trạm mặt đất xử lý trung tâm và kết nối mạng Wi-Fi / Tailscale.
6. Cảm biến LiDAR 2D chỉ quét trên một mặt phẳng ngang nên không phát hiện được các vật cản thấp dưới mặt phẳng quét hoặc phần nhô phía trên (như mặt/lưng ghế).

---

### 6.3. Hướng phát triển đề tài

#### 6.3.1. Hệ thống cơ khí
- Bổ sung cản va chạm vật lý (bumper switch) quanh chu vi chân đế làm lớp bảo vệ cứng cuối cùng.
- Thiết kế trạm sạc tự động (auto-docking station) và cơ cấu thay pin nhanh (hot-swap) để mở rộng ca vận hành cả ngày.
- Cải tiến hệ thống treo / bánh caster giảm chấn giúp robot hoạt động êm hơn trên các khe gạch hoặc bề mặt sàn chưa phẳng hoàn toàn.
- Tối ưu hóa vật liệu và kết cấu vỏ nhằm giảm khối lượng bản thân và hạ thấp trọng tâm.

#### 6.3.2. Hệ thống điều khiển và điện tử
- Tích hợp toàn bộ khối xử lý AI và điều hướng lên máy tính nhúng hiệu năng cao (như NVIDIA Jetson Orin) đặt trực tiếp trên thân robot, loại bỏ hoàn toàn sự phụ thuộc vào Laptop trạm mặt đất và Wi-Fi.
- Bổ sung camera độ sâu (RGB-D) hoặc cảm biến ToF hướng xuống để phát hiện vật cản thấp, chân ghế có mặt nhô và bậc thang.
- Phát triển thuật toán tránh vật cản động và tương tác xã hội (social navigation) với người đi bộ đông đúc.
- Mở rộng khả năng điều hướng đa tầng (tích hợp giao tiếp gọi thang máy hoặc nhận diện nút bấm).

#### 6.3.3. Hệ thống AI và tương tác người – máy
- Nâng cấp sang mảng micro (microphone array) tích hợp khử tiếng vọng phần cứng (AEC) và tạo búp sóng (beamforming) giúp nhận lệnh chính xác trong hành lang ồn ào.
- Chuyển đổi sang kiến trúc STT streaming chạy cục bộ (on-device) kết hợp phát âm thanh đệm (filler) để hoạt động khi mất Internet và kéo độ trễ phản hồi xuống dưới $3,5\text{ s}$.
- Thu thập tập dữ liệu và fine-tune mô hình FER trên khuôn mặt sinh viên Việt Nam dưới điều kiện ánh sáng thực tế tại trường.
- Mở rộng khả năng vấn đáp song ngữ (Việt – Anh) phục vụ sinh viên quốc tế và khách tham quan Khoa Công nghệ Cơ khí.
