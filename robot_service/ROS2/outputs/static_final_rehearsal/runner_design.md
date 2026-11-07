# Runner tự động cho tổng duyệt tĩnh L1.1 (Claude, 2026-11-03)

Khuyến nghị: KHÔNG sửa manual_room_test.py, KHÔNG viết lại Recorder. Điều phối dashboard backend có sẵn ở chế độ
`--cli --json-events` (cùng Backend / Recorder / StallWatchdog / BT watchdog / đo ground-truth đã settle → cùng
schema results.csv + trajectory.jsonl mà audit_rehearsal.py đọc). Phần hình ảnh: Gazebo GUI + RViz trên
DISPLAY=:1. Không hiện bảng Tk (đó là cái giá của việc không sửa code sản phẩm).

## Điều kiện tiên quyết
L1.1 đã được áp và gate offline đã PASS (L11_UNIT_PASS, L11_REPLAY_PASS, 146 OK). Ghi sha256 của
scripts/dynamic_speed_guard.py và build/adam_corridor_controller/libadam_*.so.

## run_static_rehearsal_l11.py: các bước (mỗi bước có timeout; lỗi → teardown + lưu bằng chứng)
0. Preflight: ROS_DOMAIN_ID riêng (vd 83), GZ_PARTITION riêng (adam_static_l11_<ts>); không có tiến trình
   gz/launch/manual_room_test nào khác trong domain; DISPLAY=:1 hợp lệ (xdpyinfo); ghi hash vào run.json.
1. Popen(start_new_session=True): `ros2 launch adam_bringup centered_navigation.launch.py` (rviz:=true
   headless:=false), stdout+stderr → launch.log (dùng để đếm predict active / Optimizer fail / Start occupied).
2. Popen: `python3 scripts/manual_room_test.py --cli --json-events --output-root outputs/static_final_rehearsal/runs`
   stdin=PIPE, stdout=PIPE. Một thread đọc JSON từng dòng: 'session' → output_dir; 'snapshot' → ready,
   data_ready, busy, external_active, phase, message; 'job_finished' → record.
3. Chờ snapshot ready && data_ready && !busy && !external_active (≤ 240 s).
4. rehearsal_obstacles.py spawn → status phải 6/6 present (dùng cùng env GZ_PARTITION/DOMAIN).
5. `ros2 bag record -s mcap` (/scan /tf /tf_static /odom /plan /cmd_vel /dynamic_obstacle_tracks
   /dynamic_obstacle_bodies /dynamic_speed_guard/state /speed_limit) → chờ 2 s.
6. Lần lượt các lệnh: `go bo_mon_co_dien_tu`, `go ptn_do_luong`, `go truong_khoa`, `home`:
   chờ idle (ready, !busy) → ghi lệnh vào stdin → chờ job_finished của đúng destination (≤ 300 s).
   Nếu message báo bị từ chối (chưa sẵn sàng) thì thử lại sau 2 s, tối đa 5 lần.
   Nếu nav2_status != SUCCEEDED hoặc origin != manual → dừng chuỗi (FAIL), sang teardown.
   Ghi lại sim_s bắt đầu/kết thúc của từng chặng.
7. Teardown (luôn chạy, trong finally): SIGINT bag → chờ metadata.yaml; rehearsal_obstacles.py remove;
   'quit' → CLI (tự hủy goal an toàn, chờ exit ≤ 20 s); SIGINT process group của launch → chờ; xác nhận
   không còn `gz sim` nào mang GZ_PARTITION này.
8. Audit → verdict.json:
   - audit_rehearsal.py <session>: 4/4 SUCCEEDED, xy_cm < 10, contact=false, clearance nhỏ nhất > 0
     (mục tiêu ≥ 5 cm), median tốc độ 0.5–0.6, max ≤ 0.6, recoveries
   - bag: tracks nonempty = 0, bodies nonempty = 0, observed_bodies nonempty = 0, speed_limit active = 0,
     static_vetoed > 0 (bằng chứng L1/L1.1 đã chạy)
   - launch.log: 'predict active' = 0, 'Optimizer fail' = 0, 'Start occupied' = 0
   - PASS chỉ khi tất cả các mục trên đạt. Không đổi tiêu chí sau khi đã chạy.

## Hợp đồng tĩnh (chỉ ghi khi verdict PASS)
outputs/STATIC_ACCEPTANCE_CONTRACT.md + .json: sha256 các file hành vi (guard, critic.so, layer.so,
nav2_iuh_centered.yaml), danh sách run làm bằng chứng (static_cruise_run2/3/4 + tổng duyệt L1.1),
tiêu chí đã đạt, các ngoại lệ ĐÃ ĐƯỢC USER DUYỆT (return straight_window; clearance/loop-miss/outbound
straight_window của chuỗi run 2–4 vẫn đang chờ user quyết), các rủi ro đã biết (FOV 200°, người bước ra từ
góc khuất chưa có fixture). Sửa bất kỳ file nào trong hợp đồng = hợp đồng mất hiệu lực, phải đo lại.
