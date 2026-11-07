# Technical Context Brief — đi giữa hành lang / hướng Home

- Workspace: `/home/tinle/DATN/robot_service/ROS2`, ROS 2 Jazzy + Gazebo Harmonic. Chỉ sửa trong ROS2. Người dùng đã cho agent chính thiết kế và triển khai sau khi 9Router không kết nối được.
- Hình học: giữ world đã đối chiếu; Bắc 2,40 m, Đông/Tây 1,92 m, ban công Nam 1,35 m. Home trong world=(8;10,5;pi).
- Luồng dữ liệu: odometry bánh xe + IMU → robot_localization EKF → odom/base_footprint. Chỉ một nguồn map/odom: SLAM Toolbox hoặc AMCL. Nav2 Smac planner → controller kế thừa RPP → velocity smoother → collision monitor → Gazebo DiffDrive. Script chỉ gửi action Nav2.
- Vấn đề: inflation cũ quá hẹp, cấu hình DWB cho phép đường đi lệch tim và thay đổi hướng. Quy trình khảo sát chỉ kiểm tra XY sau vòng quan sát 360°, nên góc Home cuối khác ban đầu.
- Triển khai: `src/adam_corridor_controller` fit hai biên LiDAR đáng tin trên đoạn thẳng; giữ fallback RPP và kiểm tra va chạm. `nav2_iuh_centered.yaml` bật inflation có gradient xuyên hành lang, Smac và dung sai góc goal chặt. `restore_sim_home_heading.py` kiểm chứng Home vật lý, hiệu chỉnh qua Nav2 Spin; khảo sát từ chối lưu cuối nếu chưa đạt.
- Khởi động: `centered_navigation.launch.py` dùng AMCL/map server + EKF + profile mới, không SLAM. `clean_mapping.launch.py` dùng SLAM và cùng bộ server Nav2, không AMCL. `start_navigation_when_ready.py` chờ clock/TF trước khi kích hoạt lifecycle. Script `run_centered_navigation.sh` hỗ trợ NVIDIA PRIME và tùy chọn giữ GPU mặc định.
- Kiểm chứng: unit/structure tests; đo pose Gazebo trên ba đoạn thẳng 6 m; chạy vòng Nav2 và kiểm tra Home XY/yaw cuối. Lượt lỗi trên map SLAM giữ ở `tracking.json`; lượt đo trên bản đồ hình học dùng `tracking_measured.json`. Không ghi đè map SLAM đã lưu.
- Ràng buộc: tránh va chạm luôn ưu tiên hơn căn tim; góc cua, thiếu biên hoặc biên không tin cậy dùng RPP. Kết quả trên bản đồ hình học không chứng minh bản đồ SLAM còn biến dạng đã hợp lệ.
