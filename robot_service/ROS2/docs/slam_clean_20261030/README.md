# Quét SLAM bản đồ 2D sạch — IUH X03

## World sạch
`iuh_x03_realistic.sdf` và bản overview không còn `obstacle_box_1`, `obstacle_box_2` hay xe đẩy. Generator cũng loại bỏ các khối đó khi tái sinh. World gốc cũ được giữ nguyên để đối chiếu. World `iuh_x03_dynamic.sdf` vẫn là kịch bản xe đẩy opt-in riêng, không dùng để quét map sạch.

Bản đồ hình học `iuh_x03_measured.*` được tái sinh không có hộp. Bản SLAM mới được lưu tên riêng trong maps/, không đổi tên bản đồ hình học thành bản quét.

## Quét thực tế đang thực hiện
Phiên mô phỏng ROS domain 69, SLAM Toolbox mapping từ /scan, Nav2 mapping_navigation.launch.py chỉ chạy các server cần cho quét, không AMCL/map_server/docking. Goal được căn giữa vùng trống đã quan sát trong map, thay vì cố định bề ngang khi SLAM đang hiệu chỉnh. Các goal NavigateToPose đi qua controller, velocity_smoother, collision_monitor, bridge tới DiffDrive mô phỏng. Script không tạo publisher cmd_vel; kiểm tra Collision Monitor là publisher cuối trước khi gửi goal. Đây là mô phỏng; không xác nhận watchdog/phanh hoặc khả năng vận hành phần cứng.

Robot đi vòng bốn hành lang theo các điểm chia cách tối đa 2 m, ưu tiên vùng đã được LiDAR mở rộng dần. Bề rộng: Bắc 2,40 m; Đông/Tây 1,92 m; ban công 1,35 m. Tọa độ SLAM/odom bắt đầu tại robot (0,0,0), tương ứng Gazebo world (8,10.5,pi): x_map=8-x_world, y_map=10.5-y_world. Không áp bản đồ hoặc initial pose theo world trực tiếp lên map SLAM này.

`progress.json` ghi chặng đã hoàn thành, pose odom, số scan và kích thước map. Chỉ trạng thái complete cùng các file lưu thành công mới được coi là hoàn tất; failed không được báo thành công. Có timeout, hủy goal khi lỗi/ngắt. Script không ghi đè map đã có.

## Chạy lại

Đóng phiên quét trước và dùng terminal mới:

```bash
cd /home/tinle/DATN/robot_service/ROS2
bash scripts/run_iuh_mapping.sh
```

Script mặc định ROS_DOMAIN_ID=70 nếu chưa chọn domain; tạo tên map theo thời gian; chỉ dừng launch do chính nó tạo khi hoàn thành/ngắt, không killall/pkill các phiên khác. Không dùng iuh_slam_patrol.py cũ vì nó phát cmd_vel trực tiếp và dùng kích thước cũ.

Nếu muốn xem quá trình và chủ động chạy riêng:

```bash
source /opt/ros/jazzy/setup.bash
source install/setup.bash
export ROS_DOMAIN_ID=70
ros2 launch adam_bringup clean_mapping.launch.py
# Terminal thứ hai, source và export domain giống trên:
python3 scripts/scan_iuh_clean_map.py --run --output maps/ten_map_moi --state log/tien_do_map.json
```

Clean mapping launch dùng cùng các thành phần của phiên đang quét: sim_slam với world sạch và mapping_navigation không AMCL/docking. Không gửi lệnh trực tiếp tới cmd_vel và không chạy AMCL đồng thời SLAM.

## Kiểm tra
- World sạch và bề rộng/nguồn gốc có regression tests.
- Tuyến survey và khoảng cách goal có test; script/shell/launch được kiểm tra cú pháp.
- Cấu hình mapping giữ cùng xy_goal_tolerance=0,25 m cho goal checker và DWB để tránh quay tại chỗ ngoài ngưỡng đến đích. Không nới obstacle/collision checks.
- Trạng thái và đánh giá bản đồ sau quét sẽ được ghi ở VERIFICATION.md khi có dữ liệu cuối.

Khi cần tiếp tục chính phiên SLAM còn đang chạy sau khi hủy goal, dùng `--resume` với cùng --state và --output. Không dùng resume sau khi SLAM đã khởi tạo lại. Tùy chọn `--recover-backup` gọi Nav2 BackUp 0,25 m trong mô phỏng trước khi tiếp tục, không phát Twist trực tiếp. Script chờ đủ lifecycle active trước khi chạy. Clean mapping launch mặc định dùng FastDDS UDPv4 để tránh mất dữ liệu TF khi nối lại các node trên máy này; có thể giữ transport đã chỉ định qua biến môi trường.

## Lần quét lỗi và điều kiện hoàn tất mới

Lần đầu chỉ đạt 48/52 goal; map bị biến dạng khi loop closure, được giữ dưới `rejected_loop_graph.*`, `rejected_progress.json`, `closure_inspect.png`. Không có bản map cuối được công nhận từ lần đó. Audit wheel/world cho sai số khoảng 3,53 m và 0,202 rad sau vòng. Đây là bằng chứng sai số odom và biến đổi loop, không chứng minh mọi lỗi đều do một nguyên nhân.

Robot đã được đưa về Home thật bằng các action Nav2 theo odom local, pose Gazebo được dùng để kiểm chứng. Calibration ngắn ghi ở odometry_calibration.json: effective encoder wheel separation khoảng 0,42976 m và radius khoảng 0,049936 m; chỉ đổi tham số mô phỏng khi launch clean_mapping, không đổi hình học wheel track 0,4 m/radius 0,05 m hay phần cứng. Chưa coi hệ số này đã được xác nhận trên toàn vòng cho đến khi đo lần quét mới.

Lần quét mới ở `../slam_calibrated_20261030` dùng profile loop closure thận trọng `slam_iuh_calibrated.yaml`, vẫn dùng wheel odometry và LaserScan. Không dùng pose Gazebo thay odom hoặc sinh occupancy từ world rồi gọi là SLAM. Gazebo pose chỉ kiểm tra Home và phát hiện hiệu chỉnh lớn khi còn xa Home. `--verify-physical-home` từ chối lưu map nếu chưa quay về Home thật (≤0,15 m; sau quay quan sát ≤0,20 m). Không chạy lại phần mềm docking/Home feature: đây là tiêu chí kết thúc khảo sát mô phỏng.

Phiên chỉ hiệu chuẩn encoder cũng bị dừng do map jump. Phiên tiếp theo bật IMU mô phỏng và robot_localization EKF: xem [audit phiên IMU](../slam_imu_20261030/README.md). Odometry hiện tại của clean_mapping dùng wheel velocity + relative IMU yaw; pose world chỉ kiểm chứng, không làm đầu vào.
