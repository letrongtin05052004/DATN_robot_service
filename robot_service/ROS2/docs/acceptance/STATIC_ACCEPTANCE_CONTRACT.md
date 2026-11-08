# HỢP ĐỒNG NGHIỆM THU NÉ VẬT TĨNH: ĐÃ KÝ

Ngày: 2026-11-03. Soạn: Claude (reviewer) cùng Antigravity/Gemini (thực thi). Trạng thái: **SIGNED, NGHIỆM THU CÓ
NGOẠI LỆ (E1, E2, E3, E4)**. User duyệt ("chốt") toàn bộ §5. Giai đoạn Né Vật Tĩnh ĐÓNG; bàn giao sang Né Người Động.

## 1. Phạm vi
Robot ADAM (sim, LiDAR-only, FOV 200°) tránh vật tĩnh trên map iuh_x03_measured. Dải tốc độ 0.3–0.6 m/s, đoạn
thẳng 0.5–0.6. Sau xoay tại chỗ được 1.5 s để tăng tốc lại. Ngoài phạm vi: người/vật động (đã thống nhất làm sau,
riêng biệt).

## 2. Cấu hình được nghiệm thu (sha256). Sửa bất kỳ file nào = hợp đồng mất hiệu lực, phải đo lại.
| File | sha256 |
|---|---|
| scripts/dynamic_speed_guard.py (L1 + L1.1) | 023ec73de7833bb72072fb81b4e80821d7e5907614235964ee276841b96b10ea |
| build/adam_corridor_controller/libadam_predictive_critic.so (static cruise) | 0d74c4dc967c0bd46a3c5868417288d41e51c773390118122734bf5576624218 |
| build/adam_corridor_controller/libadam_dynamic_prediction_layer.so (L2) | 03e35aba6ce8bcf8ddb8f125983c0c87d02b3656211d80d179e1db3bcae1e88a |
| src/adam_bringup/config/nav2_iuh_centered.yaml | 4044a6e6ace29e3bcd9acfa15652a5b32d75e6ab78105211022e58484e4388c4 |
| src/adam_bringup/config/iuh_x03_waypoints.yaml | 2c966d4f9d0de9355fdcc8170296de7d0e3a16252c9c9540452710bc15d4721b |
| src/.../predictive_critic.cpp | 320fbbe49f1f250be01c3e7e5f6885c58ae352a791e361df49d0b659b5bc7a23 |
| src/.../prediction_layer.cpp | 0487a31d4a2d1cd6ad7f12d9d2969ad35a0a1fec4a8f3301c061644628932137 |
| include/.../predictive_gap.hpp | 61c9d6253052ed8617f56e45d420b4da1370fb45c261f39eb6f7bc3c6187fd77 |
| include/.../footprint_mask.hpp | bef6e19dcf44f524b4c5182c62bca7a1aa28bc138a3256622c4bf0297767734a |
Lưu ý: run.json của runner chỉ ghi hash guard + YAML. Hash critic/layer ở trên do Claude đo lại; mtime 12:33 / 13:10
đều trước khi run bắt đầu (14:45), không đổi trong lúc run.

## 3. Bằng chứng
### 3a. Tổng duyệt tự động L1.1: runs/rehearsal_l11_20261103_144553 + session 20261103_144554_460327. PASS.
Claude kiểm độc lập (không dùng verdict.json):
| Chặng | Status | Sai số (cm) | Recovery | Clearance nhỏ nhất (cm) | Tốc độ median | Tỷ lệ <0.3 |
|---|---|---|---|---|---|---|
| bo_mon_co_dien_tu | SUCCEEDED | 5.46 | 0 | 34.21 | .591 | .021 |
| ptn_do_luong | SUCCEEDED | 3.88 | 0 | 29.27 | .591 | .019 |
| truong_khoa | SUCCEEDED | 3.63 | 0 | 51.23 | .591 | .081 |
| home | SUCCEEDED | 8.13 | 0 | — | .571 | .158 (chặng ngắn 3.3 m) |
- contact=false ở cả 4 chặng; origin manual (không auto-home).
- Bag 476.8 s: tracks / bodies / observed_bodies khác rỗng = 0/2096, 0/2096, 0/699; speed_limit active = 0/2095;
  static_vetoed > 0 ở 273 frame; guard xử lý 2155/2166 scan.
- launch.log: predict active 0, Optimizer fail 0, Start occupied 0, Wait 0, Traceback 0, collision monitor 0.
- Vật cản có thật trong scan: 828–1298 điểm LiDAR cách bề mặt ≤ 5 cm, đủ cả 6 vật.
- Gate offline chạy lại trên đúng file guard này: L11_UNIT_PASS, L11_REPLAY_PASS (9/9), 146 OK.
- Lần chạy trước đó rehearsal_l11_20261103_144445: runner gửi quit sau 19 s, trước khi spawn hay chạy chặng nào
  (không có kết quả). Runner được sửa lúc 14:45:43, trước lần chạy chính. Đây không phải chạy lại sau FAIL.
- Thông tin thêm: Control loop missed 163 trong ~209 s sim (chưa phải tiêu chí của tổng duyệt).
### 3b. Chuỗi đo chính thức static_cruise run 2/3/4 (cùng config, speed audit chính thức)
Crawl = 0 cả hai chiều ×3, Goal/Home < 10 cm, không va chạm. Xem implementation/claude_static_acceptance_review.md.
**Chuỗi này chạy với guard L1 (sha 7f186d1b…), CHƯA có L1.1.** L1.1 chỉ chặn thêm (bảo thủ hơn), replay người
giống hệt baseline, nhưng chưa có speed audit chính thức nào chạy với đúng sha ở §2.

### 3c. Run 5: speed audit chính thức với ĐÚNG cấu hình §2 (guard L1.1). KẾT QUẢ: FAIL chiều về
Claude kiểm độc lập (live/static_cruise_run5_*):
- COMPLETED, Point 6.07 cm, Home 7.52 cm, avoidance_verified. Clearance: chiều đi 11.877 cm, chiều về 11.468 cm
  (chiều về thấp nhất trong 4 run; dưới baseline 16.49, trên sàn 10 cm).
- Chiều đi: audit PASS, straight 4.04 s.
- **Chiều về: audit FAIL, failures = ['crawl', 'straight_window']; 83 mẫu crawl (~1.6 s, sim 54.5–56.2), tối
  thiểu 0.07 m/s, tại map (-4.2, 11.4)**: khoảng 0.8 m sau POINT, cách thùng > 6 m, 0.7 s sau khi hết grace 1.5 s.
- Cơ chế (sim log): 53.41 s 1381/1800 mẫu MPPI va chạm khi lượn ra khỏi chỗ xoay; 54.42 / 55.44 s không có dòng
  'static cruise' (cổng cruise cos > 0.7 tắt vì robot đang đổi hướng theo khúc chữ S của plan chiều về); chỉ
  20/1800 mẫu giữ ≥ 0.3 m/s trong 1 s đầu → MPPI chọn đi chậm; 55.93 s cruise bật lại (cost0 170.86) và tăng tốc.
- KHÔNG do L1.1: guard idle (tracks = 0), bag bodies 0, speed limit giảm 0; predict active / Optimizer fail /
  Start occupied = 0. Loop misses 25. Traceback trong log là Gazebo bị SIGINT lúc tắt, sau khi goal đã xong.
- Tần suất cùng controller: crawl chiều về 1/4 run chính thức (Run 2/3/4 = 0, Run 5 = 83 mẫu). Khi đi qua thùng
  (x 1–3 m) luôn ~0.59 m/s.
- Báo cáo Run 5 của Antigravity không nhắc chiều về FAIL (chỉ trích tốc độ trong đoạn x 1–3 m).

### 3d. Run 6: thử thay đổi "cruise chấm tốc độ dọc theo path". FAIL, đã revert
- Chiều về: robot vẫn trôi sau khi xoay (y 10.999 → 11.649, đỉnh yaw +37.8°), không crawl.
- Chiều đi: crawl 52 mẫu, tối thiểu **0.031 m/s**, tại x 2.39–2.48 / y 10.34–10.46, ngay sau thùng, nơi path cong
  trở lại (đúng rủi ro đã ghi). Clearance 14.91 / 16.40 cm.
- Kết luận: thay đổi này không giảm drift → giả thuyết "cruise lấn át critic path gây drift" không được ủng hộ.
  Nguyên nhân drift +y CHƯA xác định: có ở noise (+29°), fix_A (+29°), mọi run cruise (+36..+47°), Run 6 (+38°);
  KHÔNG có ở native_v2 (−9°).
- Đã revert: predictive_critic.cpp = snapshot (sha 320fbbe4…), libadam_predictive_critic.so = 0d74c4dc… (bit-exact
  với §2). Cấu hình hiện tại = cấu hình §2.

## 4. Ngoại lệ đã được user duyệt (2026-11-03, "chốt")
- **E1: straight_window (cả hai chiều).** Return 1.28–1.64 s (Run 2–6); outbound Run 4 2.58 s. Nguyên nhân: hình học
  plan (Smac2D cost_travel_multiplier 4.0 + inflation; start/goal lệch tâm hành lang) cộng drift E2. Không phải
  tốc độ: robot ở ~0.59 m/s trong phase steady.
- **E2: khựng gián đoạn sau xoay tại chỗ trong hành lang trống.** Sau khi RotationShim bàn giao cho MPPI, heading
  drift +y (+36..+47°, y lệch tới 0.6 m). 3/4 run chính thức vẫn ≥ 0.38 m/s; Run 5 crawl ~1.6 s (tối thiểu
  0.07 m/s), ngoài vùng vật cản (> 6 m). Nguyên nhân chưa xác định; đã thử sửa một lần (Run 6) thất bại. → Issue P1.
- **E3: Clearance theo sàn tuyệt đối ≥ 10 cm** (thay quy tắc "không kém baseline đơn run"). Thấp nhất thực tế:
  11.18 cm (Run 3 chiều đi); các run chính thức 11.18–17.21 cm; tổng duyệt 29.27–51.23 cm.
- **E4: Loop misses Run 2 = 105 > 85.** 89/105 lần dồn vào lúc xoay tại chỗ ở POINT, không trùng lúc qua thùng.
  Các run khác: 19, 52, 25 (Run 3, 4, 5).

## 5. Quyết định của user (2026-11-03): đã đóng
1. Clearance: DUYỆT sàn tuyệt đối ≥ 10 cm (E3).
2. Loop misses Run 2: DUYỆT ngoại lệ (E4).
3. straight_window chiều đi: DUYỆT mở rộng E1.
4. Ràng buộc mã: ĐÃ XỬ LÝ bằng Run 5 (đúng sha §2).
5. Crawl sau xoay: chọn **phương án A**, ký kèm E2 + mở Issue P1.

### Issue P1 (mở, chuyển sang giai đoạn dynamic)
- Đề: drift heading +y sau bàn giao RotationShim → MPPI trong hành lang trống (E2).
- Bằng chứng: Run 1–6 (+36..+47°, Run 6 +38°); noise / fix_A (+29°, không có cruise); native_v2 −9° (không drift).
- Việc đầu tiên: đo cost từng critic (chỉ instrument, không đổi hành vi) trong 4 s sau bàn giao. So sánh với cấu
  hình native_v2. Mọi thay đổi hành vi sau đó phải theo quy trình bounded + replay + chuỗi run mới.
- Lý do ưu tiên: drift làm giảm biên an toàn khi né người động ngay sau khi xoay.

## 6. Rủi ro đã biết, chuyển sang giai đoạn dynamic
- LiDAR FOV 200° (vùng mù phía sau 160°).
- L1.1 làm body trễ vài frame với người đứng yên từ trước hoặc bước ra từ góc khuất / vùng mù. Người ở xa có
  < 3 điểm bị chặn tới khi đủ điểm. Chưa có fixture "người bước ra từ góc khuất".
- Ban công Nam 1.2 m không có vật cản trong bài test (không giữ được lối đi > 1.0 m).
- Chặng Trưởng Khoa → Home (3.5 m) không có vật cản.

## 7. Chữ ký
- **Claude (reviewer): ĐÃ KÝ, 2026-11-03.** Nghiệm thu có ngoại lệ E1–E4 theo §4, dựa trên kiểm tra độc lập §3a–§3d.
  Trước khi ký đã đối chiếu lại: cả 9 file ở §2 khớp sha256 (sau khi revert Run 6). Không xác nhận "PASS không
  ngoại lệ". E2 là vi phạm có ghi chép của yêu cầu 0.3–0.6 m/s, được user chấp nhận, theo dõi bằng Issue P1.
  Hợp đồng mất hiệu lực nếu bất kỳ file nào ở §2 thay đổi.
- **Antigravity/Gemini (implementer): ĐÃ KÝ, 2026-11-03.** Xác nhận hoàn thành nghiệm thu né vật tĩnh có ngoại lệ (E1–E4) theo đúng quyết định của User. Cam kết bảo toàn cấu hình đã khóa tại §2 và tuân thủ các gate kiểm thử bắt buộc tại §8 khi bước sang giai đoạn né người động.
- **User: ĐÃ DUYỆT ("chốt"), 2026-11-03.** Qua Antigravity; bao gồm §5 mục 1–5.

## 8. Bàn giao sang Né Người Động
- Điểm xuất phát: đúng cấu hình §2 (không build lại khi chưa có lý do; mọi thay đổi đều làm mất hiệu lực §2 cho
  phần tĩnh → phải chạy lại hồi quy tĩnh tối thiểu: 1 run chính thức thùng đơn + tổng duyệt L1.1).
- Ràng buộc mang theo: rủi ro §6 (FOV 200°, độ trễ body của L1.1, chưa có fixture người bước ra từ góc khuất),
  Issue P1.
- Gate hồi quy bắt buộc cho mọi thay đổi ở guard/critic/layer: test_l11_static_support (L11_UNIT_PASS),
  check_l11_replay (L11_REPLAY_PASS), check_dynamic_scenarios (146 OK), colcon test 94/94, check_static_cruise_idle_fixed.
