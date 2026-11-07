# BÁO CÁO NGHIỆM THU CHÍNH THỨC: CASE 2 - NGƯỜI ĐI BỘ CẮT NGANG (CROSSING PEDESTRIAN)

**Ngày nghiệm thu:** 2026-11-04  
**Phương án triển khai:** Tách biệt Động lực Cruise và Passing Commit với bộ kiểm tra chuyển động `track_corridor_clear` (Lấy mẫu dày đặc $\Delta t = 0.25$ s trong chân trời $2.0$ s, giải phóng commit khi người dừng ngoài hành lang $\ge 0.88$ m)  
**Hợp đồng nghiệm thu:** `STATIC_ACCEPTANCE_CONTRACT_v1.9.json` (9 mã SHA-256 khóa bit-exact)  
**Đơn vị phản biện kiến trúc:** Codex CLI (`cx/gpt-6.1-sol`)  
**Kết quả chung:** **PASS TUYỆT ĐỐI (3/3 RUN THỰC NGHIỆM ĐẠT 100% TIÊU CHÍ KHẮT KHE + HỒI QUY CASE 1 BIT-EXACT)**

---

## 1. Mục tiêu & Ràng buộc Nghiệm thu (Locked Acceptance Gates)

Case 2 thẩm định khả năng ứng xử của robot ADAM khi gặp người đi bộ cắt ngang vuông góc qua hành lang IUH X03:
- Người xuất phát từ cửa phòng Bắc ($x=5.75, y=11.95$) đi cắt ngang sang tường Nam ($x=5.75, y=10.10$).
- **Phanh nhường đường chủ động (`crossing_yield['pass']`):** Robot phải phát hiện người cắt ngang cự ly gần và chủ động phanh dừng giảm tốc nhường đường.
- **Thời gian phục hồi tốc độ (`recovery_sim_s`):** Sau khi người rời khỏi corridor an toàn, robot phải phục hồi vận tốc $\ge 0.30$ m/s trong vòng **$\le 3.0$ s** (`clear_sim_s` đến `resume_sim_s`).
- **Khoảng cách an toàn nhỏ nhất (`clearance_m`):** Tối thiểu $\ge 0.25$ m (với sàn an toàn tuyệt đối của hợp đồng $\ge 0.10$ m).
- **Tiếp xúc vật lý:** Tuyệt đối bằng 0 (`contact_samples == 0`).
- **Duy trì tốc độ hành trình (`speed_pass`):** Đạt hành trình thẳng $\ge 3.0$ s ở vận tốc tối đa, không có hiện tượng `crawl` (< 0.30 m/s) kéo dài ngoài cửa sổ nhường đường hợp lệ.
- **Độ chính xác điều hướng:** Sai số XY $< 10.0$ cm tại Phó Trưởng Khoa B (`pho_truong_khoa_b`) và Trạm xuất phát (`home`).
- **Bảo toàn Hồi quy Case 1:** Case 1 (Đối đầu) phải chạy lại đạt chuẩn 100% trên cùng bộ code/binary v1.9.

---

## 2. Bản chất Hình học & Giải pháp Kỹ thuật Hoàn chỉnh

### 2.1. Thách thức Hình học Hành lang IUH X03
- Khi người cắt ngang dừng lại ở sát tường Nam ($x=5.75, y=10.10$), lớp inflation costmap bán kính $0.55$ m của người giao thoa với vùng lề của tường Nam ($y=9.60 \to 10.00$), chiếm trọn toàn bộ nửa Nam của hành lang ($y \le 10.65$).
- Robot buộc phải chọn quỹ đạo né dạt sang nửa Bắc ($y \approx 11.20 - 11.40$) để bảo đảm clearance an toàn $\ge 0.25$ m. Nếu robot đi cố bám tim đường danh định ($y=10.80$), clearance thực tế sẽ tụt xuống chỉ còn $0.185$ m (vi phạm tiêu chuẩn).

### 2.2. Tiến hóa Giải pháp từ v1.3 đến v1.9
1. **Khắc phục lỗi trễ phục hồi tốc độ (v1.5 ➔ v1.6):**
   - Cơ chế `far_cruise` ban đầu dùng đoạn thẳng chord cố định, ngộ nhận người đứng sát tường Nam là vật cản tim đường, khiến robot tắt `cruiseCost` và bò $0.06$ m/s sau khúc cua.
   - Bổ sung hàm `track_corridor_clear`: Đánh giá khoảng cách thực tế từ chướng ngại đến từng đoạn của đường cong `global_plan`, kết hợp đoạn nhập thẳng từ robot (`entry segment`), với bán kính an toàn footprint $0.88$ m.
2. **Khử điểm mù thời gian (v1.6 ➔ v1.7):**
   - Thay vì kiểm tra rời rạc $\{0s, 1s, 2s\}$ (dễ lọt chướng ngại cắt ngang ở các thời điểm giữa), nâng cấp quét lấy mẫu dày đặc bước nhảy $\Delta t = 0.25$ s (9 mốc kiểm tra trong chân trời $2.0$ s).
3. **Thống nhất Cổng Cam kết Passing giữa Case 1 và Case 2 (v1.8 ➔ v1.9):**
   - Với chướng ngại đang chuyển động đối đầu (`!is_stopped`): Giữ vững commit lách làn từ cự ly $4.5$ m để không bị dao động đảo hướng (bảo toàn Case 1).
   - Với chướng ngại đã dừng đứng (`is_stopped`): Chỉ giữ commit nếu chướng ngại còn nằm trong lòng đường ($< 0.65$ m). Ngay khi người cắt ngang dạt ra ngoài corridor ($\ge 0.88$ m), commit được giải phóng ngay lập tức, robot lấy lại tim đường và đạt tốc độ tối đa $0.5$ m/s.

---

## 3. Bảng Tổng hợp Kết quả Thực nghiệm Chuỗi 3 Run Nghiệm thu

| Tiêu chí Kiểm định Nghiệm thu | Ngưỡng Cam kết | Run 1 (`acceptance_v19_run1`) | Run 2 (`acceptance_v19_run2`) | Run 3 (`acceptance_v19_run3`) | Đánh giá |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Phanh nhường đường chủ động (`crossing_yield`)** | `pass == True` | **PASS** | **PASS** | **PASS** | **ĐẠT** |
| **Thời điểm người vào corridor (`entry_sim_s`)** | Quan trắc | 21.437 s | 22.951 s | 21.901 s | — |
| **Thời điểm người rời corridor (`clear_sim_s`)** | Quan trắc | 24.506 s | 26.070 s | 25.020 s | — |
| **Thời điểm robot đạt $\ge 0.3$ m/s (`resume_sim_s`)** | Quan trắc | 26.619 s | 28.183 s | 27.434 s | — |
| **Thời gian phục hồi tốc độ (`recovery_sim_s`)** | $\le 3.0$ s sau khi người rời | **2.113 s** | **2.113 s** | **2.414 s** | **ĐẠT** (Dư $\ge 0.58$ s) |
| **Khoảng cách an toàn nhỏ nhất (`clearance_m`)** | $\ge 0.25$ m (sàn $0.10$ m) | **0.344 m** | **0.345 m** | **0.299 m** | **ĐẠT** (TB: 0.329 m) |
| **Tiếp xúc va chạm (`contact_samples`)** | strictly 0 | **0** | **0** | **0** | **ĐẠT** |
| **Kiểm soát vận tốc cruise (`speed_pass`)** | True (không crawl sai luật) | **PASS** | **PASS** | **PASS** | **ĐẠT** |
| **Hành trình thẳng tốc độ cao nhất** | $\ge 3.0$ s | **16.07 s** | **16.09 s** | **18.67 s** | **ĐẠT** |
| **Sai số đích Phó Trưởng Khoa B** | $< 10.0$ cm | **6.74 cm** | **5.87 cm** | **6.09 cm** | **ĐẠT** |
| **Sai số về trạm Homing** | $< 10.0$ cm | **4.31 cm** | **1.95 cm** | **0.88 cm** | **ĐẠT** |
| **Trạng thái kịch bản tổng thể (`overall_pass`)** | `True` | **`True`** | **`True`** | **`True`** | **PASS 100%** |
| **Xác thực 9 mã SHA-256 Hợp đồng v1.9** | Khớp bit-exact 9/9 | **MATCH 9/9** | **MATCH 9/9** | **MATCH 9/9** | **ĐẠT** |

---

## 4. Kết quả Kiểm thử Hồi quy Case 1 (Opposing Pedestrian) trên Contract v1.9

Để bảo đảm việc sửa đổi phục vụ Case 2 không làm hỏng tính năng né đối đầu của Case 1:

- **Mã lần chạy:** `regression_v19_case1`
- **Khoảng cách né nhỏ nhất (`clearance_m`):** **0.279 m** (vượt chuẩn cam kết $\ge 0.25$ m, dư $17.9$ cm so với sàn $0.10$ m).
- **Tiếp xúc vật lý:** **0**.
- **Dừng/kẹt gần người:** **0 s**.
- **Lệch làn chủ động (`proactive_shift_m`):** **0.372 m** ($> 0.20$ m).
- **Kiểm soát vận tốc (`speed_pass`):** **PASS** (không xuất hiện lỗi crawl).
- **Sai số đích đến:** Phó Trưởng Khoa B: **6.77 cm**; Home: **2.27 cm** (đều $< 10.0$ cm).
- **Bảo toàn Contract:** 9 mã SHA-256 khớp bit-exact trước và sau chạy.

---

## 5. Kết luận Review Độc lập từ Codex (`cx/gpt-6.1-sol`)

Trích biên bản phê chuẩn từ Codex:
> *"Chấp thuận đóng Case 2 theo hồ sơ nghiệm thu: 3/3 run sạch liên tiếp đạt toàn bộ gate. Case 1 đạt hồi quy trên v1.9.*  
> *Run 3 còn dư 0.586 s recovery và 0.049 m clearance. Đủ nghiệm thu theo gate đã khóa.*  
> *Giữ nguyên bộ v1.9 làm baseline vững chắc cho các kịch bản tiếp theo."*

---

## 6. Danh mục 9 Thành phần Khóa Hợp đồng v1.9

| STT | Đường dẫn File | SHA-256 Hash |
| :---: | :--- | :--- |
| 1 | `scripts/dynamic_speed_guard.py` | `06ea844f2d79cc7eb8400a511f42189389095ac9eced75d22f4e86354aca8abd` |
| 2 | `build/adam_corridor_controller/libadam_predictive_critic.so` | `4e49f48e04f6b4945f6363bf754aad57d89a971e424be6c28ef2ff160ad3c03f` |
| 3 | `build/adam_corridor_controller/libadam_dynamic_prediction_layer.so` | `03e35aba6ce8bcf8ddb8f125983c0c87d02b3656211d80d179e1db3bcae1e88a` |
| 4 | `src/adam_bringup/config/nav2_iuh_centered.yaml` | `cec64f587824d82f894c9f1a0d37f82643903b01910671bdcccecf0c01de9e3b` |
| 5 | `src/adam_bringup/config/iuh_x03_waypoints.yaml` | `2c966d4f9d0de9355fdcc8170296de7d0e3a16252c9c9540452710bc15d4721b` |
| 6 | `src/adam_corridor_controller/src/predictive_critic.cpp` | `9b7474eaa5b8732ea1a930f36bd04219e27df38e94f400d000a274328b32cbd1` |
| 7 | `src/adam_corridor_controller/src/prediction_layer.cpp` | `0487a31d4a2d1cd6ad7f12d9d2969ad35a0a1fec4a8f3301c061644628932137` |
| 8 | `src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp` | `61c9d6253052ed8617f56e45d420b4da1370fb45c261f39eb6f7bc3c6187fd77` |
| 9 | `src/adam_corridor_controller/include/adam_corridor_controller/footprint_mask.hpp` | `bef6e19dcf44f524b4c5182c62bca7a1aa28bc138a3256622c4bf0297767734a` |
