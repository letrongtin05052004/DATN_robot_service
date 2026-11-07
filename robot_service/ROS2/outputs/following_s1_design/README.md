# S1: hysteresis "beside" cho FollowingHeadway (Claude, 2026-11-04)

Gốc: scripts/dynamic_speed_guard.py = v2 (82a218ae…). Candidate: candidate/dynamic_speed_guard.py (1263d5fa…).
Diff: s1_dynamic_speed_guard.diff (49 dòng, patch --dry-run sạch). Kịch bản giữ nguyên bản user đã duyệt (cecdfec8…).

## Thay đổi
Chỉ coi "beside" (bỏ luật dừng sau lưng, trần 0.35) khi robot THỰC SỰ ở làn vượt: |lat| ≥ 0.80 để vào, < 0.70 để ra, hoặc robot
đã ngang thân người (front ≤ 0.30). Còn lại áp luật bám / giữ khoảng cách 1.2 m.

## Bằng chứng
- test_following_s1.py: FOLLOWING_S1_UNIT_PASS (gồm toàn bộ test v2 + 4 ca S1: chuỗi lat 0.53–0.66 như run thật, hysteresis
  0.82 / 0.75 / 0.68, ngang thân ở front 0.25, lat 0.62 sau lưng → 0.001). Trên v2: FAIL đúng ca chập chờn.
- check_following_s1_replay.py: FOLLOWING_S1_REPLAY_PASS
  * diagnostic_v2_headway_1: fidelity v2 = True; beside sai 60 → 0; số lần đổi trạng thái 27–44 s: 19 → 0.
  * B3 (0.001 khi front ≤ 0.30 hoặc |lat| ≥ 0.80): guard v1 cũ bị bắt (latched_1 38.0 s), candidate 0 trên mọi bag.
    Chỉ số này thay chỉ số |lat| ≥ 0.60 của gate v2 (định nghĩa v2 mà S1 đã thay thế). Ở lat 0.60–0.80 clearance ngang < 0.25 m
    nên dừng sau lưng là ĐÚNG (đã kiểm tra: mọi frame 0.001 mới đều có front ≥ 1.0).
  * no_gap: passing 0; headway_v1: vẫn passing; Case 1 / 2 v1.9: trần giống hệt mọi frame, 0 mode headway.
- Mutation: M1 bỏ hysteresis (0.70 / 0.70) → replay RED; M2 ngưỡng cũ 0.60 → unit + replay RED; M3 bỏ luật ngang thân → unit RED.
- test_following_v2, test_v13, test_following_headway (11), L11 unit / replay, check_dynamic_scenarios 147: PASS.
Giới hạn: replay vòng hở. Chứng minh guard giữ khoảng 1.2 m thay vì 0.35, KHÔNG chứng minh MPPI lái vượt thành công theo plan
vòng. Rủi ro còn lại: critic không dẫn hướng vượt (trục 0 với người đi cùng chiều; cổng path_dist ≥ 0.65 với người đứng yên) →
nếu run chẩn đoán vẫn kẹt sau khi đứng ở 1.2 m, chuyển sang S2 (critic C++).

## Lệnh cho Antigravity (từ ROS2/), S=outputs/following_s1_design, F=outputs/following_v2_design
cp scripts/dynamic_speed_guard.py $S/candidate/applied_before_guard.py
patch -p1 < $S/s1_dynamic_speed_guard.diff
python3 -I $S/test_following_s1.py scripts/dynamic_speed_guard.py                       # FOLLOWING_S1_UNIT_PASS
python3 -I $S/check_following_s1_replay.py $S/candidate/applied_before_guard.py scripts/dynamic_speed_guard.py $F/fixtures $PWD $F/candidate/before_dynamic_speed_guard.py   # FOLLOWING_S1_REPLAY_PASS
python3 -I outputs/dynamic_v13_design/test_v13.py scripts/dynamic_speed_guard.py; python3 -I tests/check_dynamic_scenarios.py   # V13 + 147 OK
Sau đó: cập nhật manifest (sha guard mới), 1 run chẩn đoán với kịch bản đã duyệt. Theo dõi trong log: exits của FollowingHeadway,
khoảng cách dừng khi người dừng 2 (kỳ vọng ~1.2 m), có "ADAM passing commit" ở điểm dừng 2 hay không, COSTDIAG coll.
Nếu kẹt lại → gửi bag cho Claude, KHÔNG chỉnh tham số trong phiên.
