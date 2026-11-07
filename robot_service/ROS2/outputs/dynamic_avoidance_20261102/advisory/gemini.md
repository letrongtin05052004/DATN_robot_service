### 1. Dải tốc độ trích xuất từ source

*   **Bộ điều khiển MPPI (`FollowPath`):**
    *   `vx_max: 0.6` m/s, `vx_min: -0.1` m/s (`src/adam_bringup/config/nav2_iuh_centered.yaml:106-107`).
    *   `vy_max: 0.0` m/s, `wz_max: 0.6` rad/s (`src/adam_bringup/config/nav2_iuh_centered.yaml:108-109`).
    *   `ax_max: 0.4` m/s², `ax_min: -0.5` m/s² (`src/adam_bringup/config/nav2_iuh_centered.yaml:98-99`).
    *   `az_max: 0.8` rad/s² (`src/adam_bringup/config/nav2_iuh_centered.yaml:102`).
    *   Ngưỡng vận tốc tối thiểu: `min_x_velocity_threshold: 0.001` m/s, `min_y_velocity_threshold: 0.5` m/s, `min_theta_velocity_threshold: 0.001` rad/s (`src/adam_bringup/config/nav2_iuh_centered.yaml:73-75`).
*   **Rotation Shim Controller:**
    *   Vận tốc quay góc hướng đích: `rotate_to_heading_angular_vel: 0.4` rad/s, `max_angular_accel: 0.8` rad/s² (`src/adam_bringup/config/nav2_iuh_centered.yaml:189-190`).
*   **Bộ làm mượt vận tốc (`velocity_smoother`):**
    *   Vận tốc tiến/lùi/xoay: `max_velocity: [0.6, 0.0, 0.6]`, `min_velocity: [-0.12, 0.0, -0.6]` (`src/adam_bringup/config/nav2_iuh_centered.yaml:372-379`).
    *   Gia tốc và giảm tốc: `max_accel: [0.4, 0.0, 0.8]`, `max_decel: [-0.5, 0.0, -1.0]` (`src/adam_bringup/config/nav2_iuh_centered.yaml:380-387`).
*   **Hành vi khôi phục (`behavior_server`):**
    *   `max_rotational_vel: 0.35` rad/s, `min_rotational_vel: 0.06` rad/s, `rotational_acc_lim: 0.5` rad/s² (`src/adam_bringup/config/nav2_iuh_centered.yaml:352-354`).
*   **Docking Server & Homing Script:**
    *   `docking_server`: `v_linear_min: 0.15` m/s, `v_linear_max: 0.15` m/s (`src/adam_bringup/config/nav2_iuh_centered.yaml:485-486`).
    *   Quay tại chỗ homing: `twist.angular.z` kẹp biên `[-0.5, 0.5]` rad/s, chặn dưới `0.12` rad/s (`scripts/homing.py:62-64`).
    *   Vi chỉnh cập bến homing: `twist.linear.x` kẹp biên `[0.03, 0.12]` m/s, `twist.angular.z` kẹp biên `[-0.20, 0.20]` rad/s (`scripts/homing.py:102-104`).
*   **Dynamic Speed Guard:**
    *   Giới hạn vận tốc theo khoảng cách vật cản:
        *   Cắt ngang nguy hiểm hoặc quá gần: `limit = 0.001` m/s (`scripts/dynamic_speed_guard.py:146-147`).
        *   Khoảng cách `< 1.4` m: `limit = 0.30` m/s (`scripts/dynamic_speed_guard.py:148`).
        *   Khoảng cách `< 2.6` m: `limit = 0.40` m/s (`scripts/dynamic_speed_guard.py:149`).
        *   Khoảng cách `>= 2.6` m: `limit = 0.50` m/s (`scripts/dynamic_speed_guard.py:150`).
        *   Tốc độ hồi phục trần vận tốc: tăng tối đa `0.4 * dt` m/s (`scripts/dynamic_speed_guard.py:162`).
*   **Vật cản mô phỏng (`dynamic_scenarios.py`):**
    *   `max_speed_mps: 0.45` m/s (`scripts/dynamic_scenarios.py:29`).

---

### 2. Thuật toán trích xuất từ source

*   **Định vị (Localization):**
    *   AMCL dùng mô hình chuyển động vi sai `nav2_amcl::DifferentialMotionModel`, quét tia `likelihood_field_prob` (`src/adam_bringup/config/nav2_iuh_centered.yaml:19,29`).
*   **Lập kế hoạch toàn cục (Global Planning):**
    *   `nav2_smac_planner::SmacPlanner2D` kết hợp `nav2_smoother::SimpleSmoother` (`src/adam_bringup/config/nav2_iuh_centered.yaml:307,326`).
*   **Điều khiển bám quỹ đạo (Local Controller):**
    *   `nav2_rotation_shim_controller::RotationShimController` bọc ngoài `nav2_mppi_controller::MPPIController` (`src/adam_bringup/config/nav2_iuh_centered.yaml:94,185`).
    *   Các hàm Critic MPPI: `ConstraintCritic`, `CostCritic`, `GoalCritic`, `GoalAngleCritic`, `PathAlignCritic`, `PathFollowCritic`, `PathAngleCritic`, `PreferForwardCritic`, `AdamPredictiveCritic` (`src/adam_bringup/config/nav2_iuh_centered.yaml:124-132`).
*   **Dự đoán và tránh vật cản động hành lang:**
    *   `AdamPredictiveCritic`: tính toán tránh vật cản dựa trên trục hành lang `corridorAxis`, kiểm tra người đi ngược chiều `oncomingCorridor`, chọn làn vượt `passingLane`, phạt góc lệch hướng `passingHeadingPenalty`, phạt khoảng cách dự báo `predictedGap` (`src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp:6,19,29,37,50`, `src/adam_corridor_controller/src/predictive_critic.cpp:11`).
    *   `PredictionLayer`: tạo lớp costmap dự đoán vị trí vật thể theo thời gian sống TTL 0.6s, ghi đè costmap với chi phí `mark_cost: 120` đến `200` (`src/adam_bringup/config/nav2_iuh_centered.yaml:225-228`, `src/adam_corridor_controller/src/prediction_layer.cpp:17,26`).
*   **Nhận diện & Lọc dữ liệu LiDAR (`dynamic_speed_guard.py`):**
    *   `rectangular_corner`: loại bỏ góc tường thẳng (`scripts/dynamic_speed_guard.py:11`).
    *   `leg_surfaces`: khớp hình trụ bán kính chân người R=0.067m từ chùm tia quét (`scripts/dynamic_speed_guard.py:24,37`).
    *   `clusters`: gom cụm, lọc bỏ vật thể tĩnh theo bản đồ tĩnh map (`scripts/dynamic_speed_guard.py:60,285-292`).
    *   `Tracker`: theo dõi vật thể qua hồi quy tuyến tính xác định vận tốc `vx, vy` trong cửa sổ trượt 1.0s (`scripts/dynamic_speed_guard.py:166,192-200`).
    *   `risk_limit`: đánh giá va chạm dựa trên khoảng cách gần nhất, thời gian va chạm TTC (`scripts/dynamic_speed_guard.py:121,134-138`).
*   **An toàn và Homing:**
    *   `collision_monitor`: can thiệp dừng xe bằng polygon tiếp cận `FootprintApproach`, thời gian phản ứng 1.2s (`src/adam_bringup/config/nav2_iuh_centered.yaml:433-439`).
    *   `precision_dock`: thuật toán P-control bám sai số vị trí `(err_x, err_yaw)` từ TF `map -> base_footprint` (`scripts/homing.py:71,87-88,101-104`).

---

### 3. Ca FAIL/PASS có bằng chứng log

*   **Kiểm tra tĩnh và mô phỏng ban đầu:**
    *   17 scene tests, 26 dynamic scenario tests, 10 pedestrian tests: **PASS** (`outputs/gazebo_lidar_20261102/RESULTS.md:11`).
    *   `stationary_probe.json`: **PASS**. Vật cản ở xa: 0 hit, 0 lethal cell; ở gần: 38 hits, 20 lethal cells; sau khi xóa: 0 hit, 0 lethal cell. Độ dịch chuyển xe: 0.130318m (`outputs/gazebo_lidar_20261102/RESULTS.md:13`).
    *   `check_runtime.py`: **PASS**. LiDAR 10Hz sim time, 360 mẫu; TF đủ chuỗi; `/cmd_vel` duy nhất nối tới `collision_monitor` (`outputs/gazebo_lidar_20261102/RESULTS.md:15`).
*   **Navigation Test - Ca `crossing` (Vật cản cắt ngang):**
    *   Kết quả: **PASS** (`outputs/gazebo_lidar_20261102/RESULTS.md:43`).
    *   Trạng thái đích: `SUCCEEDED`. Sai số vị trí XY: 3.369 cm. Sai số yaw: -0.114 deg (`outputs/gazebo_lidar_20261102/RESULTS.md:16,43`).
    *   Khoảng hở tối thiểu: 0.209 m (`outputs/gazebo_lidar_20261102/RESULTS.md:43`).
    *   Tiếp xúc vật lý (`contact steps`): 0 (`outputs/gazebo_lidar_20261102/RESULTS.md:43`).
    *   Về Home: `SUCCEEDED`, sai số 5.638 cm (`outputs/gazebo_lidar_20261102/RESULTS.md:43`).
*   **Navigation Test - Ca `opposing` (Vật cản đối đầu):**
    *   Kết quả: **FAIL** (`outputs/gazebo_lidar_20261102/RESULTS.md:44`).
    *   Trạng thái đích: `CANCELED`. Bị hủy bởi watchdog `blocked_20s_auto_home` (`outputs/gazebo_lidar_20261102/RESULTS.md:44,47`).
    *   Sai số vị trí XY tại thời điểm dừng: 903.379 cm (`outputs/gazebo_lidar_20261102/RESULTS.md:44,47`).
    *   Khoảng hở tối thiểu: 0.364 m; Tiếp xúc vật lý: 0 (`outputs/gazebo_lidar_20261102/RESULTS.md:44`).
    *   Về Home: `SUCCEEDED`, sai số 2.041 cm (`outputs/gazebo_lidar_20261102/RESULTS.md:44`).
    *   Hiện tượng ghi nhận thực tế: Dynamic speed guard bỏ giới hạn sau khi proxy dừng, MPPI tiếp tục phát vận tốc nhỏ nhưng robot không vượt qua được, chưa đủ bằng chứng quy kết trọng số critic gây lỗi (`outputs/gazebo_lidar_20261102/RESULTS.md:48`).
*   **Tổng kết bộ kiểm thử:**
    *   Trạng thái tổng thể: `CHANGES_REQUIRED` (`all_pass=false`) (`outputs/gazebo_lidar_20261102/RESULTS.md:46`).

---

### 4. Limitations của test harness

*   **Mô hình vật cản:** Dùng hình trụ cứng (`cylinder radius=0.22m, height=0.9m`), không mô phỏng biến dạng hoặc cử động bước chân người thực (`outputs/gazebo_lidar_20261102/RESULTS.md:56`).
*   **Đo lường sai lệch robot:** Chưa đo lường drift riêng cho từng pha kiểm tra; chưa thẩm định đầy đủ điều kiện drift `< 0.01m` (`outputs/gazebo_lidar_20261102/RESULTS.md:14,55`).
*   **Vùng kiểm tra Costmap (ROI):** Tự động bỏ qua kiểm tra ô cản nếu vùng ROI chạm tường (`abs(p['y']-11.025) > 0.4` hoặc balcony `abs(p['y']+14.) > 0.25`) (`scripts/test_dynamic_navigation.py:53-54`).
*   **Đồng bộ thời gian và nội suy:** Mẫu audit bị loại bỏ nếu khoảng lệch thời gian giữa trạng thái robot và proxy vượt ngưỡng `0 < bracket < 0.15` giây (`scripts/test_dynamic_navigation.py:109-110`). Tốc độ mô phỏng chậm hơn thời gian thực (`outputs/gazebo_lidar_20261102/RESULTS.md:22`).
*   **Độ ổn định ROS CLI:** Lệnh CLI phát hiện node thiếu ổn định, harness phải phụ thuộc subscriber rclpy chờ 15s (`outputs/gazebo_lidar_20261102/RESULTS.md:21`).
*   **Lỗi metric đo lường controller:** Biến `mppi_selection_messages` kiểm tra tên cứng `'DynamicAvoidance'`, trong khi node xuất giá trị `'FollowPath'`, dẫn đến kết quả đếm bằng 0 (`scripts/test_dynamic_navigation.py:133`, `scripts/dynamic_speed_guard.py:295`, `outputs/gazebo_lidar_20261102/RESULTS.md:48`).

---

### 5. Đề xuất Acceptance Tests

#### Test 1: Proactive Avoidance (Tránh va chạm chủ động)
*   **Điều kiện kích hoạt:** Robot đang bám plan hướng về đích; xuất hiện proxy chuyển động ngược chiều (`opposing`) tốc độ `0.45` m/s (`scripts/dynamic_scenarios.py:29`).
*   **Tiêu chí nghiệm thu (PASS):**
    1.  `AdamPredictiveCritic` và `PredictionLayer` kích hoạt trước khi khoảng cách chạm vùng nguy hiểm (`src/adam_corridor_controller/src/predictive_critic.cpp:41`, `src/adam_corridor_controller/src/prediction_layer.cpp:59`).
    2.  Robot chủ động lệch quỹ đạo sang làn trống (`passingLane`), duy trì `clearance_m >= 0.10` m trong suốt quá trình đi ngang qua (`src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp:23`, `scripts/test_dynamic_navigation.py:131`).
    3.  `robot_contact_steps == 0` tuyệt đối (`scripts/test_dynamic_navigation.py:134`).
    4.  Không bị kẹt quá 20s; tới đích đến thành công (`nav2_status == 'SUCCEEDED'`), sai số vị trí XY `<= 0.06` m (`src/adam_bringup/config/nav2_iuh_centered.yaml:91`).

#### Test 2: Remove-human -> Homing (Dọn vật cản và quay về Trạm)
*   **Điều kiện kích hoạt:** Robot dừng hoặc giảm tốc do gặp proxy chắn đường; thực hiện xóa mô hình proxy khỏi thế giới Gazebo (`scripts/dynamic_scenarios.py:229`).
*   **Tiêu chí nghiệm thu (PASS):**
    1.  Chi phí dự đoán tại `PredictionLayer` và chướng ngại vật tại `ObstacleLayer` tự xóa sạch (`lethal cells == 0`) trong vòng 1 chu kỳ cập nhật costmap sau khi hết TTL 0.6s (`src/adam_corridor_controller/src/prediction_layer.cpp:59`, `src/adam_bringup/config/nav2_iuh_centered.yaml:227`).
    2.  `dynamic_speed_guard` khôi phục giới hạn vận tốc về mức bình thường (`limit_mps == 0` hoặc release dần về 0.6 m/s) (`scripts/dynamic_speed_guard.py:163,324`).
    3.  Lệnh điều hướng Homing tự động kích hoạt thành công, robot tự quay đầu 180° và về trạm đích `(0, 0, 0)` (`scripts/homing.py:140-151`).
    4.  Độ chính xác cập bến tuyệt đối: `|err_x| < 0.025` m, `|err_y| < 0.025` m, sai số góc xoay `|err_yaw| < 0.025` rad (`scripts/homing.py:90-95`).

#### Test 3: Sudden Intrusion (Vật cản bất ngờ cắt ngang mặt)
*   **Điều kiện kích hoạt:** Robot đang di chuyển với vận tốc danh định `0.6` m/s; proxy cắt ngang quỹ đạo ở cự ly `< 0.80` m hoặc quỹ đạo cắt có `TTC < 2.2` s và vận tốc ngang `transverse > 0.16` m/s (`scripts/dynamic_speed_guard.py:142-147`).
*   **Tiêu chí nghiệm thu (PASS):**
    1.  `dynamic_speed_guard` hạ trần tốc độ xuống `0.001` m/s ngay lập tức ở chu kỳ kế tiếp với mode `imminent_intersection` hoặc `imminent_close_body` (`scripts/dynamic_speed_guard.py:146-147`).
    2.  `collision_monitor` chuyển trạng thái `approach` hoặc can thiệp dừng xe nếu khoảng cách vi phạm thời gian an toàn `time_before_collision: 1.2` s (`src/adam_bringup/config/nav2_iuh_centered.yaml:438`).
    3.  Không phát sinh tiếp xúc vật lý: `robot_contacts == 0` (`scripts/test_dynamic_navigation.py:115,134`).
    4.  Mức giảm tốc thực tế đo được từ `/odom` không vượt quá giới hạn phanh an toàn `max_decel: -0.5` m/s² (`src/adam_bringup/config/nav2_iuh_centered.yaml:385`).

#### Test 4: Speed Bounds Enforcement (Thẩm định dải tốc độ)
*   **Điều kiện kích hoạt:** Gửi mục tiêu định vị xa, đồng thời kích hoạt các mức giới hạn từ `dynamic_speed_guard` (`0.50`, `0.40`, `0.30`, `0.001` m/s) và lệnh xoay tại chỗ.
*   **Tiêu chí nghiệm thu (PASS):**
    1.  Vận tốc tuyến tính trục x trên `/cmd_vel` luôn nằm trong dải `[-0.12, 0.6]` m/s; vận tốc thực tế từ `/odom` không vượt quá `0.6` m/s (`src/adam_bringup/config/nav2_iuh_centered.yaml:373,377`).
    2.  Vận tốc góc xoay không vượt quá `[-0.6, 0.6]` rad/s (`src/adam_bringup/config/nav2_iuh_centered.yaml:375,379`).
    3.  Khi có cờ `SpeedLimit`, vận tốc tuyến tính không được vượt quá giá trị giới hạn tương ứng đang phát hành trên `/speed_limit` (`scripts/dynamic_speed_guard.py:324`).
    4.  Không có hiện tượng giật vận tốc khi nới lỏng hạn chế tốc độ: gia tốc tăng tốc độ không được vượt quá ngưỡng `+0.4 * dt` của `AdvisoryLimiter` (`scripts/dynamic_speed_guard.py:162`) và `max_accel: 0.4` m/s² của `velocity_smoother` (`src/adam_bringup/config/nav2_iuh_centered.yaml:381`).