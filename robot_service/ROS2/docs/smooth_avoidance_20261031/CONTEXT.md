# Technical Context Brief — cập nhật V9

ADAM mô phỏng ROS2 Jazzy/Gazebo Harmonic; workspace ROS2 độc lập với ứng dụng ngoài. Mục tiêu hiện tại: né người và vật tĩnh ít khựng hơn, vẫn đo sai số độc lập bằng Gazebo và giữ |ΔX|, |ΔY| <15cm. Agent chính thực hiện theo phân công trực tiếp đã được user cho phép; không gọi model ngoài qua9Router.

Luồng điều khiển: dashboard/Backend → NavigateToPose → Smac2D (2Hz)/BT → RotationShim + MPPI liên tục (20Hz) → velocity smoother → collision monitor → bridge/Gazebo. LiDAR + TF/odom + static map → tracker/guard → giới hạn tốc độ và các topic prediction/body/tracks; MPPI critic so quỹ đạo robot và người cùng thời điểm tương lai. Ground truth KHÔNG đi vào planner/controller/guard, chỉ audit và vận hành NPC.

Các file tác động: nav2_iuh_centered.yaml, nav_to_pose_stall_watchdog.xml, mapping_navigation.launch.py; dynamic_speed_guard.py; package adam_corridor_controller (PredictionLayer + AdamPredictiveCritic, header scoring, plugin XML, CMake/deps/tests); dynamic_scenarios.py (RPC read-only scene CLI), scripts test_dynamic_navigation/test_random_crowd_navigation và bộ kiểm tra hợp đồng tương ứng. Báo cáo/dữ liệu ở thư mục này; giữ bản sao và các lượt thất bại.

Cấu hình nền V8: horizon1.6s, batch1800×2, vmax.6m/s, gia tốc.4m/s², giảm tốc−.5; smoother không scale chung v/w. Forecast soft120, observed body hardR.4, physical cost1e6/footprint giữ nguyên. V9 bổ sung chi phí hữu hạn quay song song hành lang sau khi đạt lệch bên, tránh V8 đánh lái xuống sát tường rồi dừng. Không giảm safety margins để tạo thành tích.

Ràng buộc: chỉ ROS2/**; giữ nguyên geometry/world/map/10static fixtures/Home landmark; không teleport/reset định vị; AMCL và EKF hiện tại tiếp tục; không chạy SLAM song song. Không publish cmd_vel trực tiếp. Mọi restart chỉ sở hữu launch Nav2 sau khi xác minh đứng yên, cmdline và PGID. Backend vẫn20cm/20simsec→cancel/settle→Home, clear local/global costmaps sau Home với ACK+fresh data.

Kiểm chứng: controlled opposing/crossing, static regression, random4humans, kèm sai số target-vs-GT, signed footprint clearance với người và tường/fixtures, contact counters, LiDAR/costmap hits, stop time/recoveries. Safety PASS không đồng nghĩa vượt liên tục: V8 run08 người gap18.1cm nhưng dừng1.88s và sát tường2.37cm; run09 crossing an toàn. Xem REPORT.md khi có và PROMPT_BAN_GIAO.md để biết runtime/trạng thái mới nhất.

Tài liệu đối chiếu: [MPPI Jazzy](https://docs.nav2.org/jazzy/configuration_and_development/configuration_guide/controller_plugins/mppi_controller/configuring_mppic/), [Collision Monitor Jazzy](https://docs.nav2.org/jazzy/configuration_and_development/configuration_guide/core_servers/collision_monitor/configuring_collision_monitor_node/). Cấu hình/hành vi thực tế được xác nhận từ mã đã cài và thử nghiệm tại đây.
