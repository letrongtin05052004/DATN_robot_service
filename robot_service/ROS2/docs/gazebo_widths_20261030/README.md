# Bề rộng IUH X03 đã hiệu chỉnh

Người dùng xác nhận: ảnh 2 tương ứng hành lang Bắc; ảnh 3/4 tương ứng hai hành lang Đông/Tây. Ban công phía dưới sơ đồ giữ nguyên.

| Đoạn | Bề rộng thông thủy | Tọa độ tim vách mới | Tim hành lang |
|---|---:|---|---|
| Bắc | **2,40 m** | y=9,75 và y=12,30 | y=11,025 |
| Tây | **1,92 m** | x=-12,07 và x=-10,00 | x=-11,035 |
| Đông | **1,92 m** | x=10,00 và x=12,07 | x=11,035 |
| Nam / ban công | **1,35 m** | y=-14,75 và y=-13,25 | y=-14,00 |

Tường vẫn dày 0,15 m. Bề rộng được tính **giữa hai mặt trong vách**, không phải khoảng cách tim vách. Khối phòng giữa giữ nguyên; dãy phòng Bắc dịch +1,05 m, dãy Đông/Tây dịch ra ngoài mỗi bên 0,57 m. Các đoạn tường dài nối góc được kéo dài để tiếp tục khép kín; cửa và vách được sửa đồng thời ở collision và visual. Trần, đèn, lan can cũng theo hình học mới; gạch vẫn 0,96 m.

World origin và spawn (8,0; 10,5; yaw=pi) không đổi. Spawn nay lệch so với tim hành lang Bắc mới nhưng vẫn nằm trong vùng đi được. Chưa xác định lại tọa độ dock thực từ ảnh 1; không triển khai Home/waypoint teaching.

## Mở Gazebo

Đóng phiên cũ bằng Ctrl+C rồi chạy:

```bash
cd /home/tinle/DATN/robot_service/ROS2
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 launch adam_bringup sim.launch.py world:=iuh_x03_realistic.sdf rviz:=false
```

Bản ẩn trần: `world:=iuh_x03_realistic_overview.sdf`. Bản xe đẩy: `world:=iuh_x03_dynamic.sdf`. Tên world không đổi để các lệnh người dùng đã biết mở đúng bản mới. File gốc `iuh_x03_world.sdf` vẫn là bản cũ 1,35 m để đối chiếu/quay lại.

## Bản đồ và Nav2

Map mới: `src/adam_bringup/maps/iuh_x03_measured.yaml` (+ PGM/PNG). Sinh trực tiếp từ collision mới ở cao độ laser và vùng hành lang; **đây là map tĩnh từ mô phỏng, không phải bản SLAM đã quét**. Độ phân giải 0,05 m/cell, 880×840, origin [-22,-20,0] trong hệ tọa độ Gazebo. Raster hóa bảo thủ có thể làm biên trông dày hơn tối đa khoảng một ô; bề rộng collision vẫn đúng số đo.

Profile `nav2_iuh_measured.yaml` kế thừa tham số Nav2 hiện có, trỏ map_server tới map mới, bật `inf_is_valid` cho obstacle layer local/global để các tia không gặp vật trong tầm đo cũng xóa được ô cản, và đổi initial pose AMCL về (8,10.5,pi) để map frame khớp world frame. Odom vẫn bắt đầu tại (0,0,0) như trước; AMCL cung cấp map→odom. Không sử dụng lại map cũ với hình học mới.

```bash
ros2 launch adam_bringup sim_navigation.launch.py world:=iuh_x03_realistic.sdf
```

Launch trên tự chọn map/profile mới cho cả ba world cảnh quan; `map:=` và `params_file:=` vẫn cho phép ghi đè có chủ đích. World gốc tiếp tục dùng cấu hình cũ. `navigation.launch.py` rewrite trực tiếp `yaml_filename` để tránh giá trị cố định theo node trong YAML lấn giá trị map truyền qua launch.

Nếu muốn quét lại bằng SLAM, dùng riêng `sim_slam.launch.py world:=iuh_x03_realistic.sdf`; không chạy cùng AMCL. Chưa chạy lại hành trình quét SLAM hay tự hành toàn tầng trong đợt này.

## Tái sinh

```bash
python3 scripts/upgrade_iuh_scene.py
python3 scripts/generate_iuh_measured_map.py
source /opt/ros/jazzy/setup.bash
colcon build --packages-select adam_bringup --symlink-install
colcon test --packages-select adam_bringup --event-handlers console_direct+
```

Generator map cần numpy/Pillow/PyYAML hệ thống. Tài nguyên đã sinh sẵn nên mở Gazebo không cần chạy lại generator. Không sửa generator/bản đồ cũ hoặc cập nhật baseline gốc để che thay đổi.

Ảnh thực tế từ Gazebo: [bốn góc hành lang](gazebo_preview.jpg). Kết quả chạy thử: [VERIFICATION.md](VERIFICATION.md).

Ý nghĩa `inf_is_valid` được đối chiếu với [tài liệu Obstacle Layer của Nav2 Jazzy](https://docs.nav2.org/jazzy/configuration_and_development/configuration_guide/core_servers/costmap_2d/costmap_plugins/obstacle/). Chỉ profile mô phỏng mới bật tùy chọn này; cấu hình robot cũ được giữ nguyên.

## Giao diện và nhiều phiên Gazebo

Launch mặc định hiện tách partition cho mỗi phiên và mở camera trong hành lang. Nếu điều khiển xe đẩy từ terminal khác, đặt GZ_PARTITION theo log hoặc dùng `gz_partition:=adam_iuh_demo` cho launch và `export GZ_PARTITION=adam_iuh_demo` ở terminal xe. Chỉ chạy một server cho partition được chọn. Xem [kiểm chứng giao diện](../gazebo_gui_fix_20261030/README.md).

## World sạch để quét SLAM

Các hộp thử nghiệm đã được bỏ khỏi bản realistic và overview theo yêu cầu mới. Map hình học cũng tái sinh không có hộp. World dynamic chỉ dùng thử xe đẩy riêng. Xem [quy trình quét SLAM sạch](../slam_clean_20261030/README.md).
