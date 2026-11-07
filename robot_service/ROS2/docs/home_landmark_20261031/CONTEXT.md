# Technical Context Brief

Home lấy từ iuh_x03_waypoints.yaml: map(8,10.5,0), yaw3.14159. Bề rộng Bắc2.4m; tường trong gần Home là wall_mid_north_2, collision x[.5,10], y[9.675,9.825], z[0,2.5]. Vách HOME ROBOT đặt chìm trong thể tích tường đó; biển/chữ ở trên tầm LiDAR, vòng sàn không collision. Không sửa world/map hoặc registry.

Triển khai: asset OBJ chữ khối + model SDF riêng; node home_landmark.py publish MarkerArray transient_local trên /adam/home_marker và bảo đảm model có trong Gazebo qua worker RPC tách process. Tự chạy trong centered_navigation.launch.py; thêm MarkerArray display vào RViz. Phiên đang chạy chỉ thêm node/asset và mở lại RViz, không restart Gazebo/Nav2 hoặc di chuyển robot. Giữ10vật tĩnh + người đang tạm dừng.

Kiểm tra: collider vách nằm trong collision tường cũ; marker đúng frame map và điểm/hướng Home; scene model tồn tại, resource được Gazebo nạp, quan sát nhãn trong Gazebo/RViz; world/map/registry hash không đổi; không cmd_vel hoặc TF mới.
