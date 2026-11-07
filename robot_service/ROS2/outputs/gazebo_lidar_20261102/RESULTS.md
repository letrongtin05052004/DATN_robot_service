# Kiểm thử Gazebo/LiDAR ADAM — 2026-11-02

## Phạm vi

World `iuh_x03_realistic.sdf`, map `iuh_x03_measured.yaml`, launch `centered_navigation.launch.py`. Chỉ LiDAR để nhận vật cản; giữ EKF/IMU odometry hiện có. Không đổi source, hình học, map hoặc thêm camera.

Môi trường: ROS 2 Jazzy, Gazebo Harmonic, DISPLAY=:1, ROS_DOMAIN_ID=73, GZ_PARTITION=adam_verify_20261102, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST.

## Bằng chứng đã đạt

- 17 scene tests, 26 dynamic scenario tests, 10 pedestrian tests: PASS. Log tương ứng `static_checks.log`, `dynamic_checks.log`, `pedestrian_checks.log`.
- Thêm tạm cart trích từ dynamic world vào realistic runtime, chạy `tests/probe_iuh_runtime.py --run --expect-measured-map`, rồi remove cart trước Nav2. Không đổi file world hoặc chuyển world.
- `stationary_probe.json`: PASS. Far: 0 scan hits, 0 lethal cells; near: 38 hits, 20 lethal cells; cleared: 0 hits, 0 lethal cells. Xe chuyển động 0.130318m trong lượt kiểm tra controller.
- Map được đối chiếu pixel, 880x840, resolution 0.05m, origin (-22,-20); Home TF (8,10.5,pi). Probe không đo riêng robot drift cho từng pha.
- `check_runtime.py`: PASS. LiDAR 10Hz theo simulation time, 360 mẫu, laser_frame; TF map→odom→base_footprint→laser_frame có đủ; /cmd_vel chỉ có collision_monitor; AMCL có mặt, SLAM không chạy; không có topic Image/CameraInfo/PointCloud2.
- Crossing outbound: SUCCEEDED, sai số XY 3.369cm, yaw -0.114deg; clearance nhỏ nhất 0.208858m; contact telemetry có mặt, robot_contact_steps=0. Chưa coi toàn harness PASS trước khi hoàn tất Home/opposing.

## Hạn chế và log

- `launch.log` có lỗi shader RViz indexed image ở khởi động, cảnh báo EGL và Smac inflation optimization; Gazebo, map/costmap và Nav2 vẫn hoạt động trong bằng chứng đã đo. Chưa sửa hoặc khẳng định đã khắc phục các cảnh báo.
- CLI ROS discovery thiếu node không ổn định; dùng subscriber rclpy sống 15s và harness sống lâu để kiểm tra runtime.
- Tốc độ simulation thấp hơn thời gian thực; 10Hz cảm biến là theo simulation clock.
- `baseline.sha256` khóa world và map; kiểm tra lại sau test.

## Lệnh chính

```bash
source /opt/ros/jazzy/setup.bash
source install/setup.bash
export ROS_DOMAIN_ID=73 GZ_PARTITION=adam_verify_20261102 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
ros2 launch adam_bringup centered_navigation.launch.py headless:=false rviz:=true
python3 outputs/gazebo_lidar_20261102/check_runtime.py
python3 scripts/test_dynamic_navigation.py --run --cases crossing opposing --output-dir outputs/gazebo_lidar_20261102/navigation
sha256sum -c outputs/gazebo_lidar_20261102/baseline.sha256
```

Navigation harness đã kết thúc; xem kết quả cuối bên dưới.

## Kết quả navigation cuối

| Kịch bản | Kết quả | Goal | Sai số XY tới đích | Khoảng hở nhỏ nhất | Contact steps | Về Home |
|---|---|---|---:|---:|---:|---|
| crossing | PASS | SUCCEEDED | 3.369 cm | 0.209 m | 0 | SUCCEEDED, 5.638 cm |
| opposing | FAIL | CANCELED | 903.379 cm | 0.364 m | 0 | SUCCEEDED, 2.041 cm |

Tổng harness: CHANGES_REQUIRED (`all_pass=false`). Static scene unchanged=true.
Opposing bị hủy bởi watchdog `blocked_20s_auto_home`; sai số goal ở hàng FAIL là vị trí lúc bị hủy, không phải độ chính xác tới đích. Robot đã về Home; proxy đã dọn.
Guard sau khi proxy dừng đã bỏ giới hạn; MPPI vẫn xuất vận tốc nhỏ. Chưa đủ bằng chứng xác định trọng số gây kẹt; không chỉnh an toàn hoặc tăng watchdog để che lỗi. `mppi_selection_messages=0` là metric cũ đếm tên controller, không chứng minh MPPI không hoạt động.
Không có thay đổi source/world/map. Chỉ bổ sung plan, checker read-only và bằng chứng. Gazebo/RViz giữ mở để quan sát; không còn goal tự động.

## Review độc lập và giới hạn cuối

Reviewer gpt6: báo cáo phản ánh bằng chứng; navigation CHANGES_REQUIRED. Không claim đã sửa opposing.

- Probe marking/clearing PASS theo assertion hiện có; chưa đo drift robot xuyên suốt từng pha hoặc xác minh ROI trong mọi rolling costmap. Không coi đây là chứng minh đầy đủ điều kiện drift <0.01m trong plan.
- Navigation dùng collision proxy cylinder radius=0.22m, height=0.9m, không phải actor người có chuyển động chân. Không suy kết quả sang robot thật hoặc mọi loại vật cản.
- Theo yêu cầu SDD mới, đã giao DeepSeek task bổ sung tại stationary-task.md. Hai lượt dispatch/follow-up đều chỉ trả yêu cầu task dù spec đã có; không có thực thi/tool evidence. Task này chưa chạy; không thay thế bằng kết quả giả.
- Không chỉnh controller, watchdog, collision thresholds hoặc hình học để che ca FAIL.
- Ảnh phần mềm có liên quan: software_test.png và opposing_live.png.
