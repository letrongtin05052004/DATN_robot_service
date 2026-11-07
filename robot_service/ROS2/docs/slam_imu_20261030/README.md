# Quét SLAM với wheel velocity + IMU mô phỏng

Phiên domain 72 / partition adam_imu_scan_20261030 dùng LiDAR thật trong mô phỏng để tạo /map. Thêm IMU vào base_link (gz_frame_id base_footprint), 100 Hz, angular velocity noise 0,002 rad/s. EKF robot_localization hợp nhất wheel vx/vy với yaw tương đối và yaw rate IMU, planar mode; không hợp nhất pose bánh tuyệt đối, không lấy pose Gazebo làm đầu vào.

DiffDrive tiếp tục điều khiển bánh vật lý nhưng chỉ phát /wheel/odom và /wheel/tf_unused; bridge không chuyển wheel TF sang ROS. EKF là nguồn duy nhất odom→base_footprint; SLAM là nguồn duy nhất map→odom. Defaults của sim.launch/URDF vẫn giữ wheel-only nếu không bật sim_fused_odometry. Clean mapping bật IMU/EKF riêng. Không sửa cấu trúc hay kích thước hành lang và bánh.

Lần chỉ hiệu chuẩn bánh trước đó bị chốt giám sát dừng tại goal 25 khi map→odom jump 0,778 m xa Home; xem ../slam_calibrated_20261030/progress.json. Lần lỗi đầu giữ trong ../slam_clean_20261030. Không phiên lỗi nào được công nhận là bản đồ hoàn tất.

Giữ các tham số loop closure chặt hơn và điều kiện Home thật trong 0,15 m (sau observation spin 0,20 m). Script chỉ gửi action Nav2 qua controller→smoother→collision_monitor. Gazebo pose chỉ dùng read-only validation, không đưa vào filter/SLAM. Audit độc lập `scripts/audit_sim_slam.py` ghi wheel, EKF, map và world để đo sai lệch.

Đã hoàn thành hành trình và lưu map; xem VERIFICATION.md về sai lệch SLAM còn lại và tiêu chí Home. Map chưa tự thay map Nav2 mặc định.
