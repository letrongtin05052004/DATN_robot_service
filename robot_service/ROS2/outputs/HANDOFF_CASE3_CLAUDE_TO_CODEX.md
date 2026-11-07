# BIÊN BẢN BÀN GIAO CASE 3 (NGƯỜI ĐI CÙNG CHIỀU): Claude → Codex (cx/gpt-6.1-sol), 2026-11-04

Người thực thi: Codex (reviewer / architect) + Antigravity/Gemini (implementer). Chi tiết phản biện:
outputs/dynamic_case3_following_plan_review.md.

## 0. Quyết định của user
"Lựa chọn A" = phương án (ii) trong phản biện của Claude:
- Người đang đi (~0.35 m/s): robot BÁM ĐUÔI, không vượt.
- Người dừng: robot giảm tốc, rồi CHỦ ĐỘNG VƯỢT nếu đủ chỗ (dùng passingCorridor / passing commit hiện có).
- "Đủ chỗ ≥ 1.0 m" phải định nghĩa số học trước khi chạy. Đề xuất: khe trống giữa mép người và tường ≥ 0.53 (bề rộng robot)
  + 2 × 0.25 (clearance) ≈ 1.03 m. Hành lang Bắc: tường 9.825 / 12.225, người r ≈ 0.25.
  Nếu không đủ: dừng sau người, clearance ≥ 0.50 m, chờ.

## 1. Trạng thái khóa hiện tại (hợp đồng v1.9, khớp 9/9 lúc bàn giao)
06ea844f… scripts/dynamic_speed_guard.py · 4e49f48e… libadam_predictive_critic.so · 03e35aba… libadam_dynamic_prediction_layer.so ·
cec64f58… nav2_iuh_centered.yaml · 2c966d4f… iuh_x03_waypoints.yaml · 9b7474ea… predictive_critic.cpp · 0487a31d… prediction_layer.cpp ·
61c9d625… predictive_gap.hpp · bef6e19d… footprint_mask.hpp

## 2. Ràng buộc kỹ thuật cốt tử

### 2.1 Rủi ro L1.1 bóng che (fresh_ok), ưu tiên cao nhất
- Kịch bản: người đứng yên ở x = 6.0 trước khi robot rời Home (x = 8.0) → StaticSupport đánh dấu static_seen
  (các ô bị chiếm ≥ 1 s).
- Khi người đi CÙNG CHIỀU ra xa robot, vùng phía trước họ nằm trong bóng che của chính họ nhìn từ LiDAR → chưa từng được
  quan sát là trống → _was_free = False → fresh_ok có thể KHÔNG BAO GIỜ True.
- Hệ quả có thể xảy ra: StaticSupport.blocks() = True suốt → không body (L2), không forecast, không track publish, không vào
  risk_limit; onset v1.3 (risk_inputs) cũng cần fresh_ok → không cứu. Robot chỉ còn obstacle layer + MPPI.
- Ngoài ra: người dừng ở pha 2 → nếu track chưa từng was_moving thì L1 có thể xếp lại là vật tĩnh.
- Bắt buộc ĐO trong run chẩn đoán: thời điểm track xuất hiện / fresh_ok / blocks / was_moving / body published so với lúc
  người bắt đầu đi (dùng outputs/dynamic_v13_design/trace_crossing.py làm khuôn, đổi vùng lọc tọa độ).
- KHÔNG sửa L1.1 trước khi có số đo. Nếu cần sửa: một thay đổi bounded (vd chấp nhận dịch chuyển dọc trục đã quan sát làm
  bằng chứng) + replay đầy đủ (5 fixture tĩnh + rehearsal_leg2 phải giữ 0 body / risk).

### 2.2 Quy trình: đo trước, sửa sau
1. Run chẩn đoán baseline trên v1.9, KHÔNG đổi file khóa nào. Đo:
   - mốc L1.1 ở mục 2.1;
   - trần /speed_limit theo thời gian (guard hiện hạ 0.50 / 0.45 / 0.35 theo khoảng cách 2.6 / 1.4 m với người cùng làn);
   - khoảng cách tâm và clearance khi bám và khi dừng;
   - có passing commit / vượt khi người dừng hay không ("ADAM passing commit", "lane blocked" trong log);
   - cruise on / off ("ADAM terms … cruise=").
2. Chỉ khi số đo cho thấy thiếu mới thiết kế MỘT thay đổi bounded. Bắt buộc: diff + unit test + mutation test + replay gate
   (outputs/dynamic_v13_design/check_v13_replay.py: 3 crossing + 5 Case 1 opposing + person_temporal, fidelity theo đúng guard
   đã ghi bag) + L11 unit / replay + check_dynamic_scenarios (147 test).
3. Không đổi vx_max (0.59, file khóa, nền tiêu chí tĩnh). Giới hạn tốc độ khi bám → /speed_limit động của guard.
4. Không sửa C++ critic (cruise / passing) nếu số đo không chứng minh cần.

### 2.3 Việc nền tảng phải làm (chặn trước khi đổi file khóa cho Case 3)
- Changelog v1.6–v1.9 trong STATIC_ACCEPTANCE_CONTRACT_v1.9.json đang TRỐNG (file = None, reason = None) → bổ sung file, sha
  cũ / mới, diff, lý do, người duyệt.
- Hồi quy tĩnh chưa chạy lại kể từ v1.0, dù đã 9 thay đổi (gồm v1.5 sửa C++ predictive_critic.cpp). Theo §8: gate offline
  (L11_UNIT_PASS, L11_REPLAY_PASS, check_dynamic_scenarios, colcon test, check_static_cruise_idle_fixed) + 1 run chính thức thùng
  đơn (run_static_cruise_experiment.sh) + tổng duyệt L1.1 (run_static_rehearsal_l11.py). Cập nhật evidence của hợp đồng.
- Các ngoại lệ E1–E4 và Issue P1 (drift heading sau xoay) vẫn mở.

## 3. Hạ tầng test (không thuộc file khóa)
- test_dynamic_navigation.py hiện chỉ có --cases crossing / opposing / balcony → thêm 'following' (quỹ đạo proxy 4 pha) trong
  dynamic_scenarios.
- Pha 4 (người rẽ thoát) cần lối thoát CÓ THẬT trên tuyến Home → pho_truong_khoa_b: ứng viên cửa Bắc x = −1.25 (rộng 1.5 m)
  hoặc x = 4.75. Xác nhận link cửa trong iuh_x03_realistic.sdf đi qua được trước.
- Ghi ground truth CẢ chiều về (Case 1 run_1 từng hỏng homing "Start occupied" ×19 mà không có trajectory chiều về).

### 3.1 Mốc cửa sổ following (định nghĩa bằng ground truth, CHỐT trong criteria.json + hash TRƯỚC run chẩn đoán)
| Mốc | Định nghĩa đề xuất |
|---|---|
| follow_start | lần đầu người ở PHÍA TRƯỚC robot, cùng làn (\|lateral\| ≤ 0.6 m), cách tâm ≤ 2.5 m, đang đi cùng chiều (v_dọc_người > 0.15) |
| stop_start | tốc độ người < 0.05 m/s (pha 2) |
| overtake_or_hold | sau stop_start: robot có passing commit và vượt (quyết định A) HOẶC dừng chờ nếu khe < 1.03 m |
| follow_resume | người đi lại (> 0.15 m/s) khi robot vẫn phía sau |
| exit_clear | người ra khỏi hành lang (\|lateral\| > 0.61 so với path) |
| recovery | v_robot ≥ 0.50 giữ ≥ 1 s trong ≤ 3.0 s sau exit_clear |
Miễn crawl CHỈ trong [follow_start, exit_clear] khi (người đang dừng) HOẶC (v_robot ≥ v_người_dọc − 0.05). Ngoài cửa sổ: tiêu
chí cũ. Không nới sau khi thấy kết quả.

### 3.2 Tiêu chí đề xuất (chốt trước)
clearance ≥ 0.25 m mọi lúc · khi dừng sau người: clearance ≥ 0.50 m · tâm ≥ 0.8 m khi bám người đang đi · contact = 0 · recovery ≤ 3.0 s ·
Goal / Home < 10 cm, SUCCEEDED, không timeout · ack timeout = 0 · Optimizer fail = 0 · Start occupied = 0 · hash 9/9 trước / sau.

## 4. Kỷ luật quy trình rút ra từ Case 1 / 2 (bắt buộc)
- verdict = status / avoidance_pass của script AND mọi tiêu chí; runner + criteria khóa hash sau run chẩn đoán; sửa → đếm lại.
- Không dung sai sau khi thấy kết quả (Case 1: 0.245 thêm sau retry_run1).
- Báo cáo liệt kê MỌI run theo thời gian, kể cả hủy. 3 run LIÊN TIẾP, FAIL / hủy → đếm lại.
- Replay phải chứng minh fidelity (baseline tái hiện mode guard đã ghi trong bag) trước khi dùng làm bằng chứng.
- Công cụ / fixture để trong outputs/ (không /tmp). Có sẵn: outputs/dynamic_v13_design/{extract_risk_fixture, check_v13_replay,
  trace_crossing, onset_variants, why_imminent, latch_exit, test_v13}.py.
- "Jitter" hay "hạ tầng" chỉ được kết luận khi có bằng chứng (loop misses, khoảng trống topic). Case 2: ack timeout là cấu hình
  BT 20 ms, không phải CPU.
