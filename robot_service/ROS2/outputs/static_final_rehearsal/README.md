# Tổng duyệt né tĩnh: dashboard + 6 vật cản (Claude, 2026-11-03)

Config đang cài: static cruise + L1 (guard được symlink) + L2 (.so trong build/ ngày 03/11). Không đổi config.
Map/world: iuh_x03_measured / iuh_x03_world. Frame map ≡ Gazebo world.

## Terminal 1: sim + RViz + dashboard (DISPLAY=:1)
cd /home/tinle/DATN/robot_service/ROS2
export DISPLAY=:1 ROS_DOMAIN_ID=74
./scripts/run_manual_room_test.sh
→ Gazebo GUI + RViz + bảng Tk. Đợi bảng báo sẵn sàng (Nav2 active, có map/scan).

## Terminal 2: spawn vật cản (robot đang đứng ở Home, chưa gửi lệnh)
cd /home/tinle/DATN/robot_service/ROS2 && source /opt/ros/jazzy/setup.bash && source install/setup.bash
export ROS_DOMAIN_ID=74
export GZ_PARTITION=$(python3 scripts/manual_room_test.py --detect-session | cut -f2)
python3 outputs/static_final_rehearsal/rehearsal_obstacles.py spawn
python3 outputs/static_final_rehearsal/rehearsal_obstacles.py status    # cả 6 present=true
(Tùy chọn) ghi bằng chứng:
ros2 bag record -s mcap -o outputs/static_final_rehearsal/bag /scan /tf /tf_static /odom /plan /cmd_vel \
  /dynamic_obstacle_tracks /dynamic_obstacle_bodies /dynamic_speed_guard/state /speed_limit
Kiểm tra track/body giả lúc robot qua vật: ros2 topic echo /dynamic_speed_guard/state --field data | grep -o '"observed_bodies": \[[^]]*\]'

## Các chặng (bấm trên dashboard, đợi SUCCEEDED rồi mới bấm chặng sau)
1. Văn phòng Bộ Môn Cơ Điện Tử (X03.06)   → đi qua N3, N2, N1, W1, W2
2. PTN. Đo Lường (X03.10)                 → W2, W1, N1, N2, N3, E1 (dự kiến đi qua hành lang Bắc)
3. Phòng Trưởng Khoa (X03.01B)            → E1
4. Home                                   → không có vật (đoạn 3.5 m, kẹp giữa 2 arrival)
Không bấm gì khi robot đang chạy. Nếu thấy "Tự về Home" (kẹt 20 s) → chặng đó FAIL.

## Sau khi chạy
python3 outputs/static_final_rehearsal/audit_rehearsal.py outputs/manual_room_tests/<SESSION>
python3 outputs/static_final_rehearsal/rehearsal_obstacles.py remove

## Tiêu chí đề xuất (user duyệt)
- 4/4 chặng nav2_status=SUCCEEDED, origin=manual (không auto-home), xy_cm < 10
- contact=false; min padded clearance > 0 với mọi vật (mục tiêu ≥ 5 cm)
- observed_bodies rỗng suốt run (L1)
- speed_moving.median 0.5–0.6, max ≤ 0.6. frac_below_0.3 chỉ để tham khảo: tính từ trajectory, gồm cả lúc
  xoay/tăng tốc, KHÔNG phải speed audit chính thức có ngoại lệ phase.
Đây là tổng duyệt chức năng có quan sát trực quan, không thay thế gate đo kiểm static_speed_runner.
