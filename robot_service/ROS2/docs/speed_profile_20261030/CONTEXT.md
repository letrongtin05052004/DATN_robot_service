# Technical Context Brief
- Phạm vi: ROS2, mô phỏng Gazebo Harmonic, bản đồ hình học iuh_x03_measured; giữ hình học và mốc Home.
- Luồng: Nav2 Smac -> CorridorController/RPP -> velocity_smoother -> collision_monitor -> Gazebo DiffDrive. AMCL map->odom; EKF odom->base, không chạy SLAM đồng thời.
- Hai giới hạn cũ 0.25 m/s: desired_linear_vel/smoother YAML và min(command, .25) trong controller.
- Thay đổi: trần đường thẳng .60; cua/né .30-.50 theo độ cong, không nâng lệnh thấp hơn từ RPP hoặc cơ chế an toàn. Giữ quay tại chỗ/dừng/tiếp cận mục tiêu dưới .30 khi cần.
- Kiểm tra: build controller/bringup, unit test chính sách tốc độ; khởi động mô phỏng riêng, chạy Nav2 với vật cản và đọc tốc độ/pose thực tế nếu runtime khả dụng.
- Agent chính triển khai theo phân công người dùng đã xác nhận trước đó. Không gọi Claude/DeepSeek/9Router trong lần này.

## Implementation
- Thêm speed.hpp: trần .60 trên đường thẳng; khi độ cong |omega/v| > .15 1/m, trần min(.50,max(.30,sqrt(.18/|curvature|))). Đây là heuristic điều tiết, không phải bảo đảm gia tốc ngang.
- Khi nhường đường cho planner để né, trần .50 m/s. Giảm đồng thời omega theo v để giữ bán kính cua của RPP. Không nâng bất kỳ lệnh chậm nào từ RPP; giữ approach/collision và quay tại chỗ.
- Lookahead theo vận tốc 1.2 s, giới hạn .45-.75 m; radius bắt đầu giảm tốc 1.5 m. Smoother trần .60, gia tốc .4 m/s², giảm tốc .5 m/s² như cũ.
- Sửa script spawn dùng trực tiếp gz.transport request có timeout: CLI `gz service` từng treo CPU trong bước đọc scene, chưa tạo model/chưa chạy Nav2 ở lần setup đó. Lưu setup_attempt.log; lượt kiểm tra chuyển động run01 bắt đầu sau khi spawn đủ 8 model.
- Build hai package thành công; 13 test controller và 2 CTest bringup đều PASS (bringup chạy thêm 17 kiểm tra cảnh quan bên trong).
