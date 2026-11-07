# Claude tiếp nhận Case 3: review và thiết kế, 2026-11-04

## 1. Hiệu chỉnh hồ sơ bàn giao (đối chiếu artifact)
| Mục | Bàn giao ghi | Thực tế |
|---|---|---|
| dry_run_headway_v1 | 100% PASS | overall_pass = False, speed_failures = ['straight_window'] |
| dry_run_no_gap_v1 | PASS; guard "nhận diện khe 0.95 < 1.03, từ chối vượt" | overall_pass = False, goal CANCELED. Guard KHÔNG từ chối: max_gap_m 12.28–12.47, vào headway_passing 248 lần |
| Chuỗi chính thức | — | 0 / 4: run_1 kẹt (auto-home), run_2 / 3 trượt straight_window, latched_1 kẹt (auto-home) |
| Baseline v1.9 | — | Chẩn đoán 1: clearance −0.005 m (CHẠM người); chẩn đoán 2: 0.234 m → v1.9 không an toàn cho following |
Guard sửa lúc 13:01:46 (sau run_3, trước latched_1) → chuỗi reset, xử lý đúng. Manifest được khóa lại 13:03 (11 / 11 khớp).

## 2. Lỗi trong FollowingHeadway (sha 5c386bd6)
B1 (an toàn, nghiêm trọng) LỖI KHUNG TỌA ĐỘ: tracker ở khung odom; corridor_bounds = (9.9, 12.1) là y khung MAP, dùng mặc định
   (process_scan không truyền). Người ở map y 11.025 ↔ odom y ≈ −0.525 → max_gap ≈ 12.4 m → kiểm tra khe ≥ 1.03 luôn đúng. Kiểm
   tra khe hiện KHÔNG có tác dụng. Thêm nữa, bounds cứng chỉ đúng cho hành lang Bắc. test_following_headway.py dùng tọa độ kiểu map
   nên không bắt được lỗi.
B2 CHATTER passing ↔ stopped_behind (run_1, 60–78 s, front 1.1–1.2 m): stationary_since reset ngay khi một frame nhiễu tốc độ
   ≥ 0.08; latch passing chỉ giữ khi speed < 0.15 → rơi xuống nhánh follow với s_dist < 1.20 → 0.001. Trần nhảy 0.101 ↔ 0.001 → kẹt
   → blocked_20s_auto_home.
B3 PHANH KHI ĐANG NGANG HÀNG (latched_1, 38.0 s): stopped_behind với front = 0.16 m. Luật "dừng sau lưng" áp cả khi robot đã lệch
   ngang sang làn vượt.
B4 front / lat tính theo heading của robot (robot đổi hướng khi chuyển làn) thay vì trục hành lang → ranh giới arm / exit dao động.

## 3. Thiết kế sửa (MỘT thay đổi trong FollowingHeadway, không đụng file C++)
- Khung: front / lat theo trục hành lang (corridor_yaw đang có trong process_scan); không có trục → hành vi follow bảo thủ, cấm passing.
- Khe vượt: tính từ static map (structure) tại vị trí người, chuyển odom → map bằng map_tf đã có: dò từng 0.05 m vuông góc trục
  hành lang hai phía tới ô occupied ≥ 65 (tối đa 1.6 m); gap = khoảng trống − r_người (0.25). Truyền vào dưới dạng hàm
  free_gap(px, py) để unit test được. Bỏ corridor_bounds cứng.
- Passing hysteresis:
  * VÀO: người đứng yên ≥ 0.5 s (speed < 0.08, cho phép 1 frame nhiễu / 0.3 s) VÀ gap ≥ 1.03 VÀ front_corr ≤ 2.0.
  * GIỮ cho tới khi: front_corr < −0.4 (đã vượt qua) HOẶC người đi lại thật (speed ≥ 0.25 liên tục ≥ 0.5 s) HOẶC timeout 15 s
    (→ về follow / stop, có ghi exit).
  * Khi |lat_corr(robot − người)| ≥ 0.40 (robot đã sang làn vượt): KHÔNG áp luật dừng sau lưng; chỉ giữ trần passing 0.35, và
    YieldLatch / imminent / costmap vẫn hoạt động.
- Ghi exits (reason, t, front, lat) như YieldLatch để audit.

## 4. Test bắt buộc
- Unit test tọa độ ODOM với map_tf ≠ identity (yaw π, offset (8, 10.5)) → bắt lỗi khung; gap thật 0.95 → từ chối; 1.20 → cho phép;
  chuỗi nhiễu tốc độ 1 frame không làm rời passing; robot lệch ngang 0.5 m ở front 0.16 → không 0.001.
- Mutation: bỏ chuyển khung / bỏ hysteresis / bỏ điều kiện lệch ngang → unit RED.
- Replay gate (outputs/dynamic_v13_design/check_v13_replay.py + fixture Case 3 trích từ bag official_following_run_1 /
  latched_1 / dry_run_no_gap): Case 1 / 2 không đổi; run_1 / latched_1 không còn chatter / 0.001 khi ngang hàng; no_gap: guard
  không vào headway_passing.
- check_dynamic_scenarios, test_v13, L11 unit / replay.

## 5. Kịch bản / straight_window: user phải quyết
Waypoint đã được user duyệt (criteria.json) đặt lần dừng thứ hai ở x = −1.0. Sau khi vượt và nhập làn lại, chỉ còn ~2.25 m thẳng
trước khúc rẽ vào phòng (x ≈ −6.75) → ≥ 3 s ở 0.59 m/s là BẤT KHẢ THI về hình học. Đây là lỗi thiết kế bài test, không phải lỗi robot.
Không nới gate yaw 0.10.
 (a) [Khuyến nghị] Dời điểm dừng 2 tới x = +1.0 (đoạn thẳng sau vượt ~5.75 m). Đổi geometry đã duyệt → user duyệt lại, chốt + hash
     TRƯỚC chuỗi mới.
 (b) Mở rộng ngoại lệ E1 (straight_window do hình học) cho Case 3.
Giữ lần dừng 1 (x = 2.5, dừng rồi đi tiếp) làm bài kiểm tra "lỡ nhịp".

## 6. Nền tảng còn tồn
Changelog v1.6–v1.9 đã có appendix (đã xử lý). Hồi quy tĩnh từ v1.0 VẪN CHƯA chạy (v1.5 / v1.6 sửa C++ critic). Phải chạy trước khi
ký hợp đồng có FollowingHeadway.
