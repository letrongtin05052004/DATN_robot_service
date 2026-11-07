# Case 3 v2: FollowingHeadway sửa lỗi + kịch bản dừng 2 tại x = +1.0 (Claude, 2026-11-04)

Gốc: scripts/dynamic_speed_guard.py sha 5c386bd6… (manifest Case 3), scripts/dynamic_scenarios.py sha a9813a6a…
Candidate: candidate/dynamic_speed_guard.py (82a218ae…), candidate/dynamic_scenarios.py (cecdfec8…)
Diff: dynamic_speed_guard.diff, dynamic_scenarios.diff (đã patch --dry-run sạch)

## Sửa gì
1. B1 khung tọa độ: bỏ corridor_bounds (map-y so với odom-y → khe luôn ~12 m). Thêm corridor_free_gaps(): dò static map vuông
   góc trục hành lang tại vị trí người; process_scan truyền static_occupied() (odom → map qua map_tf; ô unknown / ngoài map =
   occupied).
2. B4 khung: front / lat theo trục hành lang, định chiều theo hướng đi của robot (plan_axis không có dấu). Không có trục → cấm
   vượt.
3. Phạm vi bật: chỉ khi |lat| ≤ 0.50 (dưới bề rộng tiếp xúc 0.515), không ngược chiều (along ≥ −0.10), không cắt ngang
   (transverse ≤ 0.16). Case 1 / Case 2 vì vậy không còn bị headway can thiệp (replay v1.9: trần giống hệt từng frame).
4. B2 hysteresis: đứng yên ≥ 0.5 s, nhiễu < 0.3 s không reset; giữ passing tới khi đã vượt (front < −0.4) / người đi lại thật
   (≥ 0.25 m/s trong 0.5 s) / timeout 15 s.
5. B3: |lat robot − người| ≥ 0.60 → trạng thái 'beside', trần 0.35, KHÔNG áp luật dừng sau lưng.
6. exits[] (t, reason, front, lat): gone / behind / resumed / passing_timeout.
7. Kịch bản following (không dừng): điểm dừng 2 từ x = −1.0 → +1.0 (t 22.286 → 35.0). Biến thể --stop giữ nguyên.

## Bằng chứng đã chạy (Claude)
- test_following_v2.py: FOLLOWING_V2_UNIT_PASS. Tọa độ ODOM thật, map_tf yaw π + offset (8, 10.5).
- Mutation (7/7 RED): M1 bỏ định chiều trục, M2 bỏ dung sai nhiễu, M3 bỏ nhánh beside, M4 bỏ lọc ngược chiều, M5 bỏ ngưỡng khe
  (unit); M6 bỏ lọc cắt ngang, M7 ARM_LAT 0.65 (replay).
- check_following_v2_replay.py: FOLLOWING_V2_REPLAY_PASS
  * no_gap (khe thật 0.95): passing base 311 → cand 0.
  * headway_v1: vẫn passing (188).
  * run_1 / latched_1 / run_2: chatter ≤ 1, không có 0.001 khi ngang hàng.
  * v1.9 Case 1 / Case 2 (regression_v19_case1, acceptance_v19_run1 / 3): chuỗi v1.9 tái hiện đúng mode đã ghi (fidelity);
    candidate có trần giống hệt v1.9 MỌI frame, 0 mode headway.
- check_dynamic_scenarios 147 OK (với cả 2 candidate); test_v13, L11 unit / replay PASS; test_following_headway.py cũ (11) PASS.
Giới hạn: replay là vòng hở (quỹ đạo robot như đã ghi), nên chỉ chứng minh QUYẾT ĐỊNH của guard, không chứng minh robot vượt
xong. Phải xác nhận bằng sim.

## Lệnh cho Antigravity (từ ROS2/), F=outputs/following_v2_design
cp scripts/dynamic_speed_guard.py $F/candidate/applied_before_guard.py; cp scripts/dynamic_scenarios.py $F/candidate/applied_before_scenarios.py
patch -p1 < $F/dynamic_speed_guard.diff && patch -p1 < $F/dynamic_scenarios.diff
python3 -I $F/test_following_v2.py scripts/dynamic_speed_guard.py                       # FOLLOWING_V2_UNIT_PASS
python3 -I $F/check_following_v2_replay.py $F/candidate/applied_before_guard.py scripts/dynamic_speed_guard.py $F/fixtures $PWD   # FOLLOWING_V2_REPLAY_PASS
python3 -I outputs/dynamic_v13_design/test_v13.py scripts/dynamic_speed_guard.py         # V13_UNIT_PASS
python3 -I tests/check_dynamic_scenarios.py                                             # 147 OK
(L11) python3 -I outputs/dynamic_avoidance_20261102/implementation/l11_static_support/test_l11_static_support.py scripts/dynamic_speed_guard.py
Sau đó:
1. criteria.json: cập nhật geometry.nominal_passing_waypoints theo kịch bản mới (user đã duyệt 2026-11-04), giữ nguyên mọi
   ngưỡng. Ghi hash criteria + runner + 11 artifact mới vào manifest. KHÓA trước run chẩn đoán.
2. 1 run chẩn đoán following (có khe) + 1 run no_gap (--stop). Ghi lại exits của FollowingHeadway trong log.
3. Nếu đạt: 3 run liên tiếp, config / runner / tiêu chí không đổi. FAIL / hủy → đếm lại; liệt kê mọi run.
4. Trước khi ký hợp đồng mới (v1.10): hồi quy tĩnh (§8) vẫn còn nợ kể từ v1.0.
