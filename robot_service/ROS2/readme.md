# Khung ROS 2 Jazzy - Robot Adam

Tài liệu này mô tả scaffold ROS 2 Jazzy trên Ubuntu 24.04, cách tự kiểm tra cấu trúc và ranh giới an toàn trước khi có tích hợp phần cứng. Tổng quan toàn robot nằm tại [../tongquanduan.md](../tongquanduan.md).

> Trạng thái hiện tại: chỉ có package `adam_bringup` và inspect launch mở RViz2. Chưa build hoặc chạy ROS 2 native, chưa có MQTT bridge, SLAM, Nav2, localization hoặc motor driver runtime.

## 1. Kiến trúc trung tâm

```text
Laptop
├── Qwen local + DeepSeek cloud tùy chọn (model cấu hình có thể khác)
├── MQTT broker TARGET (chưa migration)
├── robot_backend
├── MQTT <-> ROS bridge FUTURE
└── ROS 2 Jazzy: SLAM / Nav2 / localization PLANNED

Pi hiện có
├── Audio -> MQTT
└── Vision -> MQTT

Tablet hiện có
└── WebSocket ws://<laptop>:8765 -> robot_backend (không dùng MQTT trực tiếp)
```

- Kiến trúc đích đặt MQTT broker trên laptop. Launcher Windows hiện trỏ broker Pi `192.168.1.175`; việc chuyển broker sang laptop chưa được thực hiện.
- Qwen/cloud nằm ngoài vòng điều khiển thời gian thực. Mất cloud không được làm phụ thuộc an toàn của navigation; trạng thái này phải được kiểm chứng khi tích hợp.
- `robot_backend`, virtualenv AI và ROS 2 dùng Python hệ thống phải tách môi trường để tránh xung đột PEP 668 và package.

### Thuật ngữ ROS 2 và ranh giới DDS/MQTT

| Khái niệm | Vai trò |
| --- | --- |
| Node | Đơn vị xử lý ROS 2; nhiều node có thể cùng một tiến trình |
| Topic | Luồng publish/subscribe, phù hợp sensor và telemetry |
| Service | Request/response ngắn; client có API đồng bộ hoặc bất đồng bộ |
| Action | Goal/feedback/result/cancel cho tác vụ dài; Nav2 dùng `nav2_msgs/action/NavigateToPose` |

ROS 2 dùng DDS brokerless cho sensor/control trong robot; MQTT qua broker chỉ mang goal/status cấp cao giữa backend và bridge, không thay DDS hay truyền `cmd_vel` thời gian thực.

## 2. Cấu trúc scaffold

```text
ROS2/
├── docs/integration.md                  # Hợp đồng MQTT/Nav2 đề xuất
├── maps/readme.md                       # Quy ước bản đồ; hiện chưa có bản đồ
├── src/adam_bringup/
│   ├── CMakeLists.txt                   # Build/test/install tối thiểu
│   ├── package.xml                      # Metadata đang chờ chủ dự án xác nhận
│   ├── config/readme.md                 # Chưa có frame hoặc thông số vật lý
│   └── launch/inspect.launch.py         # Một node RViz2, inspect-only
└── tests/check_scaffold.py              # Self-check Python stdlib
```

`package.xml` dùng maintainer `maintainer@example.invalid` và `license TODO`. Chủ dự án phải chốt maintainer/license trước release; scaffold không tự gán giấy phép.

## 3. Cài ROS 2 Jazzy trên Ubuntu 24.04

Trước tiên làm đúng hướng dẫn chính thức hiện hành, gồm locale UTF-8 và cấu hình ROS apt source hiện hành:

- [ROS 2 Jazzy Ubuntu Debian Packages](https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html)

Không chép các lệnh dựng apt key/source tự ghép từ tài liệu này vì chúng có thể lỗi thời. Sau khi hoàn tất phần cấu hình nguồn và locale theo trang chính thức, cài gói nền tảng:

```bash
sudo apt update
sudo apt install ros-jazzy-desktop ros-dev-tools
```

Mở shell mới hoặc source môi trường Jazzy trước khi dùng `rosdep` và `colcon`:

```bash
source /opt/ros/jazzy/setup.bash

if [ ! -f /etc/ros/rosdep/sources.list.d/20-default.list ]; then
  sudo rosdep init
fi
rosdep update

# Thay bằng đường dẫn workspace thực tế; đây chỉ là placeholder.
cd '/duong/dan/toi/robot_service/ROS2'
rosdep install --from-paths src --ignore-src --rosdistro jazzy -r -y

colcon build --symlink-install
python3 tests/check_scaffold.py
colcon test
colcon test-result --verbose

source install/setup.bash
ros2 launch adam_bringup inspect.launch.py
```

Không bỏ qua lỗi `rosdep init`; lỗi phải dừng quy trình để xử lý. Các lệnh trên chưa được chạy trên Windows và chưa được xác minh trên máy ROS native.

## 4. Kiểm tra trực quan và an toàn

Launch hiện tại chỉ tạo node `rviz2`; không tạo velocity publisher, driver, SLAM hay Nav2. Điều này không chứng minh robot bất động nếu một ROS graph khác đang chạy cùng domain.

Trước khi inspect:

- Ngắt hoặc cô lập cơ cấu chấp hành vật lý khi chưa có stop-gate đã kiểm chứng.
- Hoặc dùng `ROS_DOMAIN_ID` cô lập để không gặp node điều khiển bên ngoài.
- Hiểu rằng RViz không read-only: công cụ chuột như `2D Goal Pose` và `2D Pose Estimate` có thể publish pose/goal vào graph đang hoạt động.

Yêu cầu an toàn khi có chuyển động:

- Chuỗi điều khiển là `Nav2 Planner -> Controller -> velocity_smoother -> collision_monitor -> motor driver -> MCU watchdog`; không dùng planner đơn lẻ.
- LLM chỉ gửi mục tiêu cấp cao qua backend/MQTT, không publish trực tiếp `cmd_vel`.
- Cancel MQTT chỉ hủy action phần mềm, không phải emergency stop.
- Thiết kế dừng khẩn phải độc lập, ức chế drive và cần re-arm có chủ đích; không tự khởi động lại.
- Watchdog có timeout hữu hạn phải được đo theo MCU/driver, không phải dừng tức thì và không thay thế stop phần cứng.
- Không hardcode kích thước bánh, footprint, tốc độ hoặc timing như thông số đã đo khi chưa có biên bản hiệu chuẩn.
- “Hai động cơ” có thể là drive của chassis hoặc pan/tilt; không suy đoán robot là vi sai.

## 5. Cảm biến, frame và TF đề xuất

Các topic dưới đây là hợp đồng tích hợp dự kiến, không phải endpoint đang chạy.

| Dữ liệu | Kiểu đề xuất | Ghi chú |
| --- | --- | --- |
| `/scan` | `sensor_msgs/msg/LaserScan` | LiDAR 2D; driver/QoS chưa xác minh |
| `/odom` | `nav_msgs/msg/Odometry` | Chỉ dùng sau khi xác định nguồn wheel odometry |
| `/imu` | `sensor_msgs/msg/Imu` | Optional; chỉ khai báo khi có thiết bị thật |
| `/range` | `sensor_msgs/msg/Range` | Không thay thế trực tiếp `/scan`; cần adapter hoặc `range_sensor_layer` được cấu hình |
| TF cảm biến | static transform | `base_link` tới từng sensor phải lấy từ phép đo thực tế |

IMX500/CSI camera không thay thế LiDAR `/scan` cho navigation. Registry ánh xạ `destination_id` sang `{map_id, frame_id: "map", x, y, yaw}` đã đo; tên phòng không phải tọa độ.

Quy tắc ownership TF:

- `map -> odom`: SLAM Toolbox khi mapping; khi localization bản đồ đã lưu, chỉ AMCL publish cạnh này. `map_server` chỉ cung cấp OccupancyGrid, không publish TF. Không chạy hai owner cùng lúc.
- `odom -> base_link`: EKF **hoặc** wheel driver, không cả hai.
- Fixed sensor transform: một static transform owner; không dùng kích thước phỏng đoán.

## 6. Lộ trình tích hợp

1. Audit phần cứng: drive type, encoder, IMU, LiDAR, range sensor, MCU protocol và stop độc lập.
2. Đưa sensor, TF đo được và odometry vào ROS 2; đo tần số, latency, QoS.
3. Quét bản đồ thật; lưu `.yaml`, `.pgm`, pose graph nếu dùng.
4. Chạy `map_server` + AMCL và Nav2 trong simulation trước.
5. Kiểm thử phần cứng có kiểm soát với collision monitor, watchdog và stop-gate.
6. Chỉ sau đó mới bật MQTT bridge theo [docs/integration.md](docs/integration.md).

Toàn bộ lộ trình đang **NOT IMPLEMENTED** trừ scaffold và self-check.

## 7. QoS và ranh giới mạng

- `/tf`: reliable, volatile; `/tf_static`: reliable, transient local.
- Dữ liệu cảm biến: `SensorDataQoS` best-effort, volatile theo driver đã kiểm chứng.
- Nav2 Jazzy giữ mặc định `enable_stamped_cmd_vel=false`, tức `Twist`; cấu hình phải nhất quán giữa controller, smoother và driver.
- Goal/cancel MQTT dùng QoS 1, publish `retain=false`; bridge từ chối incoming retained command.
- Broker cần TLS, user auth, ACL tối thiểu. Không lưu mật khẩu trong source hoặc markdown.
- Tablet không publish ROS/MQTT motor command trực tiếp; mọi lệnh đi qua backend có authorization.

## 8. Self-check

```bash
python3 tests/check_scaffold.py
```

Self-check xác nhận `package.xml`, CMake test registration, launch AST chỉ có một node `rviz2`, và các link Markdown local. Nó bỏ qua output `build/install/log/cache`, nên vẫn dùng được sau `colcon build`; không xác nhận ROS runtime hoặc phần cứng.

## Cảnh quan Gazebo theo ảnh/video IUH X03

Bản world cảnh quan và kịch bản xe đẩy động được mô tả trong [hướng dẫn nâng cấp IUH X03](docs/gazebo_upgrade_20261030/README.md). World gốc được giữ để quay lại; bản cảnh quan hiện tại mở rộng theo số đo Bắc 2,40 m, Đông/Tây 1,92 m và có bản đồ Nav2 riêng.

## Map SLAM hành lang sạch đã quét

[Map SLAM 30/10/2026](maps/iuh_x03_clean_slam_imu_20261030.yaml) được thu bằng LiDAR, wheel velocity + IMU/EKF. Robot đã đi đủ vòng và về Home thật, sai số khoảng 10 cm. [Báo cáo](docs/slam_imu_20261030/VERIFICATION.md) ghi rõ sai lệch SLAM còn lại; chưa tự thay map Nav2 mặc định.
