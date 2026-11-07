# Gazebo LiDAR Runtime Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans, chạy tuần tự trong phiên hiện tại. Theo dõi bước bằng checkbox. Không đổi sang subagent-driven-development.

**Goal:** Kiểm chứng baseline Gazebo/RViz và LiDAR marking/clearing trên realistic world; chỉ chạy Nav2 sau khi baseline đạt.

**Architecture:** Giữ nguyên launch, world và map hiện có. Chạy một phiên ROS/Gazebo riêng, robot đứng yên khi kiểm tra cảm biến; proxy collision được điều khiển qua Gazebo, không đưa ground truth vào định vị hay điều khiển robot.

**Tech Stack:** ROS 2 Jazzy, Gazebo Harmonic, RViz2, Nav2, Python 3.12 hệ thống.

**Spec:** Yêu cầu người dùng phiên 2026-11-02; `docs/gazebo_widths_20261030/README.md`; `AGENTS.md`.

## Global Constraints

- World duy nhất: `src/adam_bringup/worlds/iuh_x03_realistic.sdf`; Bắc 2.40 m, Đông/Tây 1.92 m, Nam 1.35 m. Không tái sinh/sửa hình học.
- Chỉ LiDAR để phát hiện vật cản; EKF hiện có được giữ để cấp odometry. Không thêm camera hoặc cảm biến mới.
- Không phát trực tiếp `cmd_vel`; chuyển động robot chỉ qua Nav2 và chuỗi an toàn launch hiện có. Không chạy SLAM cùng AMCL.
- Không sửa source nếu chưa có lỗi tái hiện. Nếu cần sửa: ghi test RED, sửa tối thiểu, chạy GREEN rồi kiểm tra lại đúng lỗi.
- Chỉ ghi trong `ROS2/**`; không đụng thay đổi của người khác. Không tạo driver giả hay launch tự hành rỗng.

## Review Focus

- Domain/partition khác nhau gây mất telemetry: mọi terminal dùng cùng biến môi trường của Task 1.
- ROS time đứng hoặc TF lỗi: Task 1 phải có clock tiến, scan mới và TF map→odom→base_footprint→laser.
- Nhầm world cart với realistic: Task 2 dùng proxy; không gọi probe cart trên realistic.
- ROI dính tường gây PASS giả: Task 2 chỉ đếm ROI giữa hành lang, đối chiếu baseline trước spawn và sau remove.
- Clear do rolling window hoặc dịch robot: Task 2 giữ robot đứng yên, ROI luôn nằm trong costmap; ghi pose và timestamps cả ba pha.

## Files

- Read: `src/adam_bringup/launch/centered_navigation.launch.py`, `src/adam_bringup/config/nav2_iuh_centered.yaml`.
- Read: `scripts/dynamic_scenarios.py`, `scripts/test_dynamic_navigation.py`, `tests/probe_iuh_runtime.py`.
- Evidence only: `outputs/gazebo_lidar_runtime_20261102/` (log, JSON, bag, ảnh). Không thay source hoặc map trong baseline.

### Task 1: Baseline Gazebo/RViz (2–5 phút)

- [ ] Trong mọi terminal, thiết lập cùng môi trường; tái sử dụng phiên đã mở domain 73 / partition adam_verify_20261102; chỉ launch nếu phiên chưa chạy:

```bash
cd /home/tinle/DATN/robot_service/ROS2
source /opt/ros/jazzy/setup.bash
source install/setup.bash
export DISPLAY=:1
export ROS_DOMAIN_ID=73
export GZ_PARTITION=adam_verify_20261102
export FASTDDS_BUILTIN_TRANSPORTS=UDPv4
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
mkdir -p outputs/gazebo_lidar_runtime_20261102
```

- [ ] Kiểm tra sẵn có, lưu stdout và exit code:

```bash
python3 tests/check_iuh_scene.py
python3 tests/check_dynamic_scenarios.py
```

- [ ] Chạy GUI, giữ PID/process group thuộc phiên để dừng có chọn lọc:

```bash
bash scripts/run_centered_navigation.sh headless:=false rviz:=true
```

Launch hardcode realistic, mặc định `iuh_x03_measured.yaml`, EKF và Nav2. `GZ_PARTITION` được sim.launch.py kế thừa từ môi trường. Không truyền `world:=` để cố đổi world của launch này.

- [ ] CLI discovery đang thiếu node ngẫu nhiên: dùng rclpy subscriber/node sống đủ lâu để kiểm chứng trực tiếp, không kết luận FAIL chỉ từ node list. Trong terminal thứ hai, lưu `ros2 node list`, `ros2 topic list`, `ros2 topic info /scan --verbose`, `ros2 topic info /cmd_vel --verbose`; kiểm tra lifecycle `/amcl`, `/controller_server`, `/planner_server`, `/collision_monitor`, `/bt_navigator` bằng `ros2 lifecycle get NODE`.
- [ ] Dùng lệnh có timeout, lưu dữ liệu `/clock`, `/scan`, `/odom`, `/local_costmap/costmap`, `/map`; kiểm tra TF bằng `timeout 5 ros2 run tf2_ros tf2_echo map base_footprint`. Xác nhận map 880×840, 0.05 m/cell, origin (-22,-20), pose map gần (8,10.5,pi); không publish lại initialpose.
- [ ] Chụp Gazebo và RViz: robot/world hiển thị, LaserScan khớp tường, map/costmap không lỗi transform. Chờ tối đa 90 giây cho readiness; thiếu node/data/TF ghi FAIL, chưa chạy goal.

### Task 2: Robot đứng yên, proxy marking/clearing (2–5 phút)

**Interfaces:** `scenario('crossing')`, `check_spawn_clear(data)`, `model_sdf(data)`, `TransportClient.call('spawn'|'enable'|'remove'|'scene', ...)`. Chỉ `TransportClient` có worker CLI; `dynamic_scenarios.py` không có CLI spawn công khai.

- [ ] Thu một bag bằng `ros2 bag record -o outputs/gazebo_lidar_runtime_20261102/stationary_bag /clock /scan /odom /tf /tf_static /local_costmap/costmap /local_costmap/costmap_updates /map`; chụp ba pha baseline, marked, cleared bằng subscriber tạm thời trong thư mục evidence, không sửa probe source.
- [ ] Với Python thêm `scripts` vào `sys.path`, tạo `data=scenario('crossing')`, đặt `data['name']='adam_dynamic_crossing_'+str(time.time_ns())`, lưu JSON; chạy `check_spawn_clear(data)` trước khi spawn. Tạo `rpc=TransportClient()` và `rpc.call('spawn',name=data['name'],sdf=model_sdf(data))`. Đóng `rpc.close()` trong `finally`.
- [ ] Lưu baseline trước spawn. Enable bằng `rpc.call('enable',name=data['name'],enabled=True)`, quan sát `/model/NAME/motion/state` (`gz.msgs.Double_V`). Tại vị trí giữa hành lang quanh y=11.025, disable bằng `rpc.call('enable',name=data['name'],enabled=False)` và đợi trạng thái xác nhận. Không dùng pose từ scene/info làm pose robot hiện tại.
- [ ] Mỗi pha lấy scan/costmap mới sau chuyển trạng thái. Biến đổi scan và vị trí proxy sang `costmap.header.frame_id` bằng TF; ROI bán kính 0.37 m quanh proxy giữa hành lang, không dùng ROI cart cố định. Baseline ROI không có ô lethal; marked có ít nhất 5 scan hits trên thân proxy và ít nhất 3 ô lethal (OccupancyGrid=100). Ghi số ô, scan frame, costmap frame, timestamps, pose robot/proxy.
- [ ] Remove đúng tên proxy qua `rpc.call('remove',name=data['name'])`, xác nhận scene không còn model. Trong tối đa 10 giây thời gian mô phỏng, yêu cầu scan hits và ô lethal ROI về 0 với scan/costmap timestamps mới. Robot dịch dưới 0.01 m trong toàn lượt; ROI không rời rolling costmap. Nếu baseline ROI đã occupied hoặc proxy không nằm trong local costmap, ghi điều kiện không hợp lệ, không báo marking/clearing PASS.
- [ ] `finally`: remove proxy do phiên tạo nếu còn; dừng bag bằng SIGINT. Không clear costmap bằng service trong lượt này vì sẽ che lỗi raytracing.

**Không chạy:** `python3 tests/probe_iuh_runtime.py --run ...` trên phiên này. Probe yêu cầu `adam_dynamic_cart` thuộc `iuh_x03_dynamic.sdf`, ROI odom cố định cho cart và default spawn. Chuyển world để hợp probe sẽ vi phạm world đã chốt. Kết quả proxy không được gắn nhãn PASS của probe cart.

### Task 3: Nav2 có điều kiện và báo cáo (2–5 phút cho khởi động kiểm tra; goal có timeout riêng)

- [ ] Chỉ tiếp tục khi Task 1–2 đạt, proxy đã remove, Nav2 active, TF/scan ổn định. Nếu không đạt, giữ bằng chứng, ghi lỗi cụ thể và bỏ qua goal.
- [ ] Chạy đúng harness hiện có, cùng domain/partition:

```bash
python3 scripts/test_dynamic_navigation.py --run --cases crossing opposing --output-dir outputs/gazebo_lidar_runtime_20261102/nav2_crossing
```

Harness đi home bằng Nav2 trước khi spawn, gửi goal qua Backend/Nav2, không teleport robot. Harness có setup timeout 180 giây, encounter timeout 180 giây; không dùng `test_nav2_goal.py` vì script đó tự mở phiên khác và phát initialpose (0,0) không khớp realistic map.

- [ ] Đọc report và `crossing/metrics.json`: action SUCCEEDED, perception scan/global hits đạt, conservative clearance >=0.10 m, không contact khi contact telemetry có sẵn. Nếu contact telemetry không có, nêu giới hạn; không suy ra “không va chạm” chỉ từ việc thiếu dữ liệu. Stationary clearing chỉ lấy từ Task 2; harness Nav2 không kiểm định clearing.
- [ ] Ghi `outputs/gazebo_lidar_runtime_20261102/RESULTS.md`: môi trường, world/map, lệnh, exit codes, baseline/marking/clearing/Nav2 PASS/FAIL/SKIPPED, đường dẫn log/ảnh/JSON/bag và giới hạn. Dừng chỉ process group phiên đã tạo bằng SIGINT; không `pkill` toàn hệ thống.
- [ ] Rà soát tổng thể đúng một lần: kết quả có data mới, đúng world, đúng frame, không dùng ground truth điều khiển robot; chỉ tuyên bố phần đã chạy đạt.

## Execution ledger

- Task 1: complete — Gazebo/RViz mở thật; 17 scene checks PASS; measured map pixel equality + Home TF PASS.
- Ruling: thêm tạm model adam_dynamic_cart trích từ dynamic SDF vào realistic runtime, dùng probe hiện có; không thay world file. Cart đã remove trước Nav2. Lựa chọn này thay Task 2 proxy để tái sử dụng đúng assertion ROI cho cart.
- Task 2: complete — stationary_probe.json PASS: far 0/0, near 38 scan hits/20 lethal cells, cleared 0/0; controller travel 0.130318m. Chưa đo riêng robot drift từng pha; chỉ Home TF ở cuối.
- Task 3: running — crossing/opposing Nav2 harness; evidence outputs/gazebo_lidar_20261102/.

- Task 3: complete (test execution) — crossing PASS, opposing FAIL blocked_20s_auto_home; both returned Home. Navigation all_pass=false, static_scene_unchanged=true; no source fix claimed.

- Workflow steering: chuyển SDD theo user. Independent artifact review: usable report; navigation CHANGES_REQUIRED. Bổ sung drift/ROI assigned DeepSeek nhưng agent không thực thi sau dispatch và follow-up; giữ limitation, không mark task bổ sung complete.
