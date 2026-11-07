# BIÊN BẢN BÀN GIAO KỸ THUẬT — ADAM / GAZEBO X03 IUH

Ngày bàn giao: **02/11/2026**, múi giờ Asia/Ho_Chi_Minh. Bên tiếp quản: **Antigravity AI**.

## 0. Kết luận tiếp nhận và độ tin cậy

**Trạng thái công việc: CHANGES_REQUIRED. Né người chưa đạt ổn định.**

Workspace ROS đúng:

```text
/home/tinle/DATN/robot_service/ROS2
```

Không dùng `/home/tinle/DATN` làm gốc cho lệnh `colcon` hoặc đường dẫn `src/...` bên dưới. Mọi đường dẫn tương đối trong biên bản tính từ workspace ROS trên.

Biên bản được đối chiếu trực tiếp với source, header gz-transport13, log và JSON lưu trong workspace. Phiên lập biên bản chỉ đọc dữ liệu và viết tài liệu; **không build lại, không chạy robot, không chạy lại kiểm thử mô phỏng**.

Những điểm phải sửa so với bản tóm tắt cũ:

- Lỗi suy luận kiểu callback `Subscribe` từng làm build thất bại, nhưng **source hiện tại đã sửa** và `build_native_rpc_fixed.log` ghi build thành công. Không coi đây là lỗi build còn nguyên.
- `adam_gz_rpc` đã có binary trong `install`, nhưng `scripts/dynamic_scenarios.py` **chưa gọi binary này**. Luồng test vẫn qua Python worker và CLI `gz service` cho scene/create/remove.
- PID cũ chỉ là dữ liệu lịch sử. Kiểm tra tiến trình ngày bàn giao không thấy Gazebo/Nav2 tương ứng; không khẳng định robot hiện đứng Home.
- 10 vật cản tĩnh được thêm vào runtime và lưu thành manifest/SDF riêng; **không được đóng gói sẵn thành 10 model trong world gốc**. Restart Gazebo không tự khôi phục chúng.
- `opposing18` từng PASS, nhưng `validation06/crossing` FAIL khoảng hở **0.047328 m**, và `validation07` lỗi scene RPC ngay khi bắt đầu. Không tuyên bố hai kịch bản đã đạt đồng thời.

## 1. Mục tiêu và ràng buộc bất biến

Mục tiêu tiếp quản:

1. Né vật cản tĩnh.
2. Chủ động đổi hướng né người được quan sát từ trước, kể cả người đang đi thẳng đối đầu.
3. Dừng an toàn khi người xuất hiện đột ngột hoặc chiếm vùng nguy hiểm, rồi tiếp tục khi lối đi an toàn.
4. Xóa người không được để lại track/costmap giả khiến Home không thực hiện được.
5. Giữ thuật toán nền và dải tốc độ đã thống nhất.

### 1.1. Home cố định

| Đại lượng | Giá trị bất biến | Ghi chú |
|---|---:|---|
| X | 8.000 m = 800.0 cm | map/world phải được đối chiếu cùng frame |
| Y | 10.500 m = 1050.0 cm | Không dời Home để làm sai số nhỏ hơn |
| Z mục tiêu audit | 0.000 m = 0.0 cm | Mốc model origin trong phép đo mô phỏng |
| yaw | 3.14159 rad, xấp xỉ 180° | Giá trị đang lưu trong registry |

Nguồn: `src/adam_bringup/config/iuh_x03_waypoints.yaml`, khóa `waypoints.home.pose`.

`sim.launch.py` spawn robot ở Z mặc định **0.05 m** để thả xuống sàn. Đây là độ cao lúc tạo model; **không thay mốc Z Home audit bằng 0.05 m**. Khi so sai số phải dùng cùng model origin/frame và chờ robot ổn định.

### 1.2. Hình học, vật cản và vách Home

- Giữ nguyên world `iuh_x03_realistic.sdf`, world ID `iuh_x03_world`, model tòa nhà `iuh_building_x03`, robot `adam_robot`.
- Giữ tỉ lệ, tọa độ, cửa/bảng hiệu, mesh, texture và map hiện tại. Không dựng hành lang phỏng đoán thay world.
- Bề rộng đã thống nhất: Bắc **2.40 m**; Đông/Tây **1.92 m**; ban công giữ nguyên. README phép thử ban công ghi thông thủy **1.350 m**; không tự đổi kích thước này.
- Giữ seed tĩnh **31031**, đủ **8 box random + 1 box giữa ban công + 1 block PTN Cơ điện tử** theo ba manifest tại mục 6.
- Giữ model/vách/nhãn **HOME ROBOT**, tên model `adam_home_robot_landmark`, asset `src/adam_bringup/models/home_robot/model.sdf` và marker RViz `/adam/home_marker`.
- Vách Home được `scripts/home_landmark.py` kiểm tra/tạo lúc chạy; `centered_navigation.launch.py` có node này. Không mặc định asset đã nằm trong world gốc.
- Map dùng mặc định: `src/adam_bringup/maps/iuh_x03_measured.yaml` và `.pgm`. Không gộp cản thử nghiệm vào map tĩnh nếu chưa được yêu cầu.

### 1.3. Thuật toán và an toàn

Chuỗi điều khiển bắt buộc:

```text
Smac2D / BT
  → RotationShim + MPPI
  → Velocity Smoother
  → Collision Monitor
  → Driver / ros_gz_bridge
  → robot trong Gazebo
```

- Không gửi `/cmd_vel` trực tiếp từ script; không bypass Collision Monitor.
- Giữ AMCL + EKF; không chạy AMCL đồng thời SLAM Toolbox. Mỗi cạnh TF chỉ có một publisher.
- Tốc độ đi thường mục tiêu **0.50–0.60 m/s**; cua/né mục tiêu **0.30–0.60 m/s**.
- Cho phép thấp hơn 0.30 m/s khi tăng/giảm tốc, căn đích, quay tại chỗ và dừng an toàn. Không ép tốc độ tối thiểu khi nguy hiểm.
- Không giảm footprint, padding hay vùng bảo vệ để tạo PASS.
- Ground truth Gazebo dùng audit độc lập. Có một lần khôi phục initial pose được người dùng cho phép, lưu trong `initial_pose_recovery.json`; không biến thành đầu vào điều hướng liên tục.
- Không mở rộng sang Home teaching/AI tiếng Việt/Flutter trong nhiệm vụ sửa né người này.

## 2. Hiện trạng hệ thống và PID

### 2.1. Dữ liệu lịch sử từ phiên 31/10/2026

| Nhóm | PID lịch sử | Launch / thông tin |
|---|---:|---|
| Gazebo server | 7786 | Gazebo Harmonic; partition `adam_manual_validation_20261031` |
| ROS inputs/localization | 140575 | `docs/avoidance_repair_20261031/restore_inputs.launch.py` |
| RViz | 140576 | PID trong `runtime.json`; không có cmdline đang sống để xác nhận lại |
| Navigation | 185306 | `adam_bringup mapping_navigation.launch.py` |

`docs/avoidance_repair_20261031/runtime.json` hiện chứa:

```json
{
  "inputs": 140575,
  "rviz": 140576,
  "navigation": 185306,
  "revision": "route_crossing_guard"
}
```

**Kiểm tra ngày bàn giao:** `ps -p 7786,140575,140576,185306 -o pid,args` không có dòng tiến trình. Tìm theo tên Gazebo, launch, AMCL, planner/controller, collision monitor và EKF cũng không thấy tiến trình tương ứng trong môi trường phiên này. Vì vậy chưa xác nhận vị trí robot, trạng thái lifecycle, map đang nạp hoặc người đang tồn tại. PID có thể được tái sử dụng; luôn kiểm tra cmdline/PGID trước thao tác.

### 2.2. Node được launch phục hồi khai báo

`restore_inputs.launch.py`:

- `ros_gz_bridge`: bridge theo `config/ros_gz_mapping_bridge.yaml`.
- `robot_state_publisher`: Xacro robot, fused odometry.
- `ekf_filter_node`: `robot_localization/ekf_node`, output `/odom`.
- `map_server`: map `iuh_x03_measured.yaml`.
- `amcl`: `nav2_iuh_centered.yaml`, override `set_initial_pose=False`.
- `lifecycle_manager_localization`: quản lý map_server/amcl.

`mapping_navigation.launch.py`:

- `adam_dynamic_speed_guard`.
- `controller_server`, `smoother_server`, `planner_server`, `behavior_server`.
- `velocity_smoother`, `collision_monitor`, `bt_navigator`.
- `lifecycle_manager_mapping`, `navigation_inputs_ready`.

Launch phục hồi chỉ dành cho Gazebo đã tồn tại. Không spawn/teleport robot, không tự cấp initial pose. Docstring nói Home prior nhưng code override initial pose=False; tin code thực tế, kiểm tra định vị trước gửi goal.

## 3. Vấn đề RPC đang xử lý dở

### 3.1. Triệu chứng và bằng chứng

Các request tới:

```text
/world/iuh_x03_world/scene/info
/world/iuh_x03_world/create
/world/iuh_x03_world/remove
/model/<controlled_name>/motion/enable
/model/<controlled_name>/motion/state
```

thỉnh thoảng timeout khi lặp kiểm thử. Python transport/callback contention là giả thuyết trong ghi chú cũ; chưa được chứng minh là nguyên nhân duy nhất. Cả CLI scene subprocess cũng có lần timeout, nên không coi chuyển C++ là bảo đảm hết lỗi.

Ví dụ `docs/avoidance_repair_20261031/validation07.log`:

```text
RuntimeError: Read-only scene query failed: Scene CLI failed: Service call timed out
```

Các lượt khác có lỗi create hoặc motion enable. Mất ACK không đồng nghĩa model chưa được tạo/người chưa đi. Không retry mutation mù; phải kiểm tra scene hoặc telemetry mới.

### 3.2. Luồng đang được dùng thật

`scripts/dynamic_scenarios.py::TransportClient` mở hai tiến trình Python:

```text
--rpc-worker     → worker() → subprocess gz service cho scene/create/remove
--motion-worker  → motion_worker() → Python gz.transport13 cho enable
```

`call()` và startup dùng `stdout.readline()` chưa có deadline phía cha. RPC bên trong có timeout nhưng tiến trình treo/không trả dòng vẫn có thể khiến cha chờ vô hạn. Đây là điểm cần kiểm tra khi tích hợp.

`scripts/manual_room_test.py::verify_world_scene()` đã chạy background thread, nhưng **vẫn dùng subprocess `gz service`**, timeout CLI 6000 ms, subprocess 9 s. Không nói toàn bộ dashboard đã dùng binary native.

### 3.3. Binary C++ đã có, tích hợp chưa xong

Source:

```text
src/adam_dynamic_obstacles/src/rpc.cpp
```

Binary dự kiến/hiện có trên đĩa:

```text
install/adam_dynamic_obstacles/lib/adam_dynamic_obstacles/adam_gz_rpc
```

`CMakeLists.txt` đã khai báo executable, liên kết `gz-sim8`, `gz-transport13`, `nlohmann_json`, install vào `lib/adam_dynamic_obstacles`.

Giao thức JSON Lines qua stdin/stdout:

```json
{"ready":true}
{"op":"scene"}
{"op":"scene_text"}
{"op":"spawn","name":"adam_dynamic_opposing_1234567890123456789","sdf":"<sdf ...>...</sdf>"}
{"op":"enable","name":"adam_dynamic_opposing_1234567890123456789","enabled":true}
{"op":"remove","name":"adam_dynamic_opposing_1234567890123456789"}
```

Mỗi request trả `{"ok":true,"result":...}` hoặc `{"ok":false,"error":"..."}`. Ví dụ tên trên chỉ minh họa whitelist; không chạy spawn với SDF giả.

Whitelist chỉ cho:

- `adam_dynamic_crossing`, `adam_dynamic_opposing`, `adam_dynamic_balcony`, tùy chọn hậu tố 19 chữ số.
- `adam_dynamic_crowd_01` đến `adam_dynamic_crowd_06`.

Không mở whitelist để xóa robot, tòa nhà, vách Home hay cản tĩnh. Binary yêu cầu biến `GZ_PARTITION` tồn tại; nên bổ sung kiểm tra giá trị rỗng nếu chỉnh validation.

Scene retry đọc tối đa 3 lần, mỗi request 5000 ms. Mutation gọi một lần, rồi reconcile scene khi mất phản hồi. Enable thử ACK 1000 ms; nếu thiếu ACK, chờ trạng thái mới tối đa 1200 ms. `motion/state` là `Double_V`; trạng thái active ở index 6, tối thiểu 10 phần tử.

Việc tiếp theo: nối binary vào `TransportClient` theo interface hiện có, giữ timeout hữu hạn, cleanup worker, xác nhận ACK/state mới và whitelist. Cân nhắc dùng `scene_text` cho xác minh cửa/bảng hiệu để bỏ CLI ở dashboard mà không giảm mức xác minh. Chọn theo bằng chứng đo lặp, không viết lại toàn bộ hệ thống RPC.

## 4. Lỗi callback Subscribe — lỗi lịch sử đã sửa

Log gốc: `docs/avoidance_repair_20261031/build_native_rpc.log`, quanh dòng 84 của source lúc đó:

```cpp
node.Subscribe(topic, [evidence](const gz::msgs::Double_V & state) {
  // ...
});
```

Thông báo:

```text
error: no matching function for call to
‘gz::transport::v13::Node::Subscribe(std::string&,
 main()::<lambda(const gz::msgs::Double_V&)>)’
```

Header đã đối chiếu tại:

```text
/opt/ros/jazzy/opt/gz_transport_vendor/include/gz/transport13/gz/transport/Node.hh
```

Overload lambda/function object thực tế:

```cpp
template<typename MessageT>
bool Subscribe(
  const std::string &_topic,
  std::function<void(const MessageT &_msg)> _callback,
  const SubscribeOptions &_opts = SubscribeOptions());
```

Compiler không suy ra `MessageT` từ capturing lambda bằng chuyển đổi sang `std::function` trong template deduction. Capturing lambda cũng không chuyển thành free-function pointer. **Không phải gz-transport13 chỉ nhận member function/function pointer.**

Source hiện tại đã chỉ rõ kiểu message, là cách sửa nhỏ nhất:

```cpp
node.Subscribe<gz::msgs::Double_V>(topic,
  [evidence](const gz::msgs::Double_V & state) {
    if (state.data_size() < 10) return;
    {
      std::lock_guard<std::mutex> lock(evidence->mutex);
      evidence->active = state.data(6) != 0.;
      evidence->stamp = Clock::now();
    }
    evidence->cv.notify_all();
  });
```

Một lựa chọn tương đương là gán lambda vào `std::function<void(const gz::msgs::Double_V &)>` trước khi gọi. Không cần thay cả cơ chế callback.

Bằng chứng sau sửa: `build_native_rpc_fixed.log` ghi:

```text
Finished <<< adam_dynamic_obstacles [8.52s]
Summary: 1 package finished [8.78s]
```

Đây là log lịch sử, chưa build lại trong phiên lập biên bản. Khi sửa tiếp nên kiểm tra giá trị bool của Subscribe; không chờ telemetry nếu đăng ký thất bại. `shared_ptr<Evidence>`, mutex, condition_variable và `Unsubscribe(topic)` hiện giúp quản lý vòng đời callback; phải bảo toàn đồng bộ khi refactor.

## 5. Thay đổi né vật cản đã có trong source

- `dynamic_speed_guard.py`: lọc góc hộp `rectangular_corner`, xét độ cong để giảm nhận nhầm vách/hộp thành chân người; cap 40 điểm/cụm cho khớp hình học; `last_center` giới hạn surface-only support 0.8 s để track giả không sống mãi; có sửa ước lượng vận tốc người.
- `manual_room_test.py`: xác minh scene bằng background thread, không chặn ROS executor/clock/cancel/clear costmap.
- `predictive_gap.hpp` và `predictive_critic.cpp`: xét người đối đầu theo trục hành lang; trục map chuyển đúng về odom, tránh lấy yaw tức thời robot làm lệch phân loại người khi bẻ lái.
- `passingLane`: thử làn cùng phía với khoảng lệch 0.80/0.75/0.70 m trước khi đổi sang phía đối diện, dựa kiểm tra khoảng trống; giữ ràng buộc collision.
- Side commitment theo track nhằm tránh đổi ý liên tục. Không đồng nghĩa mọi tình huống đã mượt.
- Config hiện thấy MPPI `time_steps: 32`, `model_dt: 0.05`, `vx_max: 0.6`, `vx_min: -0.1`; passing clearance 0.8, heading weight 12.0. Không tùy tiện đổi các giá trị chỉ vì một lần PASS/FAIL.

## 6. Danh sách file và ownership tiếp quản

Tiền tố tuyệt đối cho bảng dưới là `/home/tinle/DATN/robot_service/ROS2/`.

**Không có diff Git đủ tin cậy để khẳng định tác giả từng dòng:** Git repo cha là `robot_service`; ROS2 hiện xuất hiện dưới dạng thư mục untracked. Danh sách dưới là source/artefact xác minh có trên đĩa và được log bàn giao nhắc tới, không phải danh sách commit đã chứng minh.

| File tương đối | Nội dung / trạng thái | Việc tiếp theo |
|---|---|---|
| `src/adam_dynamic_obstacles/src/rpc.cpp` | Native JSONL RPC; callback đã chỉ rõ template | Kiểm tra build, timeout/Subscribe, tích hợp |
| `src/adam_dynamic_obstacles/CMakeLists.txt` | Khai báo executable và dependency | Giữ target/install hoạt động |
| `scripts/dynamic_scenarios.py` | Worker Python/CLI vẫn là luồng test thật | Ưu tiên nối native RPC |
| `scripts/manual_room_test.py` | Xác minh scene nền; Nav2 action; audit | Xác minh không treo khi RPC lỗi, Home sau xóa người |
| `scripts/dynamic_speed_guard.py` | Nhận diện/track người từ scan | Kiểm tra track expiry và dự báo crossing |
| `src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp` | Corridor gate, passingLane | Giữ regression khi chỉnh crossing |
| `src/adam_corridor_controller/src/predictive_critic.cpp` | MPPI critic dự báo/làn né | Debug crossing sau khi RPC ổn định |
| `src/adam_corridor_controller/src/prediction_layer.cpp` | Costmap dự báo | Đọc đối chiếu ghost/clearing, không tắt layer để tạo PASS |
| `src/adam_corridor_controller/test/test_predictive_gap.cpp` | Regression helper | Chạy cùng build/test |
| `tests/check_dynamic_scenarios.py` | Kiểm tra kịch bản/guard | Bổ sung test fail trước nếu thay behavior |
| `tests/check_random_crowd.py` | Crowd/regression | Chạy trước nghiệm thu nhiều người |
| `tests/check_manual_room_test.py` | Dashboard/Home/costmap | Kiểm tra sau thay RPC/dashboard |
| `scripts/test_dynamic_navigation.py` | Runner crossing/opposing/balcony | Giữ dữ liệu thất bại; không hạ tiêu chí |
| `scripts/test_random_crowd_navigation.py` | Runner nhiều người | Dùng sau controlled repeat |
| `scripts/crowd_scenarios.py`, `scripts/crowd_dashboard.py` | NPC grid/random + nút dashboard | Khôi phục 4 người khi kiểm thử đơn đạt |
| `src/adam_dynamic_obstacles/src/person.cpp`, `src/wander.cpp` trong cùng package | Người có collision/telemetry, WanderV6 | Tham chiếu khi kiểm tra motion state |
| `src/adam_bringup/config/nav2_iuh_centered.yaml` | Smac2D/MPPI/smoother/collision/costmap | Chụp bản trước mỗi tuning |
| `src/adam_bringup/config/ros_gz_mapping_bridge.yaml`, `config/ekf_mapping.yaml` trong cùng package | Bridge và định vị | Giữ TF đúng một publisher/cạnh |
| `src/adam_bringup/config/iuh_x03_waypoints.yaml` | Home và cửa phòng theo map hiện tại | Bất biến trong task này |
| `src/adam_bringup/worlds/iuh_x03_realistic.sdf` | Tòa nhà gốc | Bất biến |
| `src/adam_bringup/maps/iuh_x03_measured.yaml`, `src/adam_bringup/maps/iuh_x03_measured.pgm` | Map dùng điều hướng | Bất biến |
| `src/adam_bringup/models/home_robot/model.sdf`, `scripts/home_landmark.py` | Vách Home và RViz marker | Bảo toàn/khôi phục runtime |
| `scripts/run_manual_room_test.sh` | Launcher dashboard/session detection | Không chạy song song runner |
| `docs/avoidance_repair_20261031/restore_inputs.launch.py` | Khôi phục inputs quanh server đã chạy | Không dùng cho cold start |
| `docs/avoidance_repair_20261031/restart_navigation.py` | Restart riêng nhóm Nav2 | Chỉ dùng khi runtime PID/PGID đã xác minh |

Ba bộ cản tĩnh phải bảo toàn:

```text
outputs/manual_static_random/20261031_seed31031/scenario.json
outputs/manual_static_random/20261031_balcony_center/scenario.json
outputs/manual_static_random/20261031_ptn_co_dien_tu_block/scenario.json
```

Các SDF tương ứng nằm cạnh manifest. Tên model:

```text
adam_manual_random_31031_01 ... adam_manual_random_31031_08
adam_manual_random_31031_balcony_center
adam_manual_random_31031_ptn_co_dien_tu_block
```

Lưu ý tái lập: `random_static_obstacles.py spawn` hiện gọi `generate(seed)`; không tự hiểu mọi manifest thủ công. **Không gọi spawn cho thư mục balcony/block với kỳ vọng tự replay manifest.** Công cụ còn kiểm tra danh sách model được phép cùng tồn tại; Home landmark có thể cần được đối chiếu vào allowlist hợp lệ. Cần replay đúng SDF/pose từng model và xác minh scene, không ghi đè manifest gốc, không retry create mù sau timeout. Đây là việc phải hoàn tất nếu cold start trước khi so kết quả cùng 10 fixtures.

## 7. Bằng chứng kiểm thử đã lưu

| Lượt | Kết quả quan sát | Giới hạn kết luận |
|---|---|---|
| `static01` | Đi mục tiêu mean moving 0.500 m/s, max 0.600; static gap 32.97 cm; dx −1.06, dy −0.52 cm; 0 recovery | Kết quả lịch sử cấu hình lượt đó |
| `static01` về Home | Mean moving 0.527 m/s; gap 33.18 cm; dx +2.39, dy +4.58 cm, yaw −0.62°; 0 recovery | Không thay cho regression sau tuning |
| `opposing18` | `all_pass=true`; khoảng hở người 25.776 cm, dừng gần người 0 s, contacts 0; crossover speed khoảng 0.300 m/s | Một lượt, không chứng minh tính ổn định |
| `opposing18` mục tiêu | dx +1.527, dy −0.426 cm; 1 recovery | PASS an toàn không đồng nghĩa hoàn toàn không khựng |
| `opposing18` Home | dx +4.185, dy +3.424 cm; XY 5.408 cm; yaw −0.928°; 0 recovery | Số đo sau đứng yên, cùng audit frame |
| `validation01` | Crossing PASS nhưng opposing FAIL | Không đạt toàn bộ |
| `validation06` | Crossing FAIL, opposing PASS, `all_pass=false` | Crossing clearance 4.733 cm < 10 cm; contacts 0 vẫn FAIL |
| `validation07` | Scene CLI timeout ở đầu runner; không có report.json tại lúc khảo sát | Lỗi hạ tầng; không được tính thành PASS/không gặp cản |

Nguồn chi tiết:

```text
docs/avoidance_repair_20261031/static01/report.json
docs/avoidance_repair_20261031/opposing18/report.json
docs/avoidance_repair_20261031/opposing18/opposing/metrics.json
docs/avoidance_repair_20261031/opposing18/opposing/active_avoidance.json
docs/avoidance_repair_20261031/validation06/report.json
docs/avoidance_repair_20261031/validation06/crossing/metrics.json
docs/avoidance_repair_20261031/validation07.log
docs/avoidance_repair_20261031/build_native_rpc.log
docs/avoidance_repair_20261031/build_native_rpc_fixed.log
```

`native_worker_probe.json` ghi 3 scene query thành công khoảng 0.67–0.75 s, nhưng tên artefact không chứng minh binary mới đã được tích hợp. Đọc source/cmdline trước khi dùng làm bằng chứng runtime.

`STATUS.md` và `CONTEXT.md` có nhiều cập nhật trước opposing18 và validation06/07; dùng JSON/log từng lượt để xác định kết quả, không chỉ đọc dòng status cũ.

## 8. Trình tự terminal tiếp quản

Các lệnh dưới chạy trên máy Ubuntu có ROS 2 Jazzy. Không chạy test hoặc mở dashboard mới khi còn runner/action khác. Build/test tĩnh không thay thế live acceptance.

### 8.1. Khởi tạo shell, kiểm tra phiên

```bash
cd /home/tinle/DATN/robot_service/ROS2
source /opt/ros/jazzy/setup.bash
export ROS_DOMAIN_ID=74
export GZ_PARTITION=adam_manual_validation_20261031
export FASTDDS_BUILTIN_TRANSPORTS=UDPv4

command -v ros2
command -v gz
ps -eo pid,ppid,pgid,lstart,args | rg 'gz sim|gz-sim|ros2 launch|manual_room_test|test_dynamic_navigation|test_random_crowd_navigation|amcl|controller_server|collision_monitor'
```

Sau build mới source overlay. Nếu overlay đã có và chỉ kiểm tra phiên đang chạy:

```bash
source install/setup.bash
ros2 node list
ros2 lifecycle get /amcl
ros2 lifecycle get /controller_server
ros2 lifecycle get /collision_monitor
ros2 topic info /cmd_vel --verbose
ros2 topic info /scan --verbose
ros2 run tf2_ros tf2_echo map base_footprint
```

`tf2_echo` chạy liên tục; Ctrl+C sau khi kiểm tra. `/cmd_vel` phải do Collision Monitor phát trong chuỗi an toàn. Xác minh `/clock`, scan, `/odom`, map và TF trước goal.

### 8.2. Build đúng package

Terminal build mới, source underlay trước; tránh source chính overlay cũ trước build nếu không cần:

```bash
cd /home/tinle/DATN/robot_service/ROS2
source /opt/ros/jazzy/setup.bash
colcon build \
  --packages-select adam_dynamic_obstacles adam_corridor_controller adam_bringup \
  --symlink-install \
  --event-handlers console_direct+
source install/setup.bash

test -x install/adam_dynamic_obstacles/lib/adam_dynamic_obstacles/adam_gz_rpc
```

Nếu thiếu dependency nội bộ chưa build, build chuỗi phụ thuộc thay vì sửa source tùy tiện:

```bash
colcon build --packages-up-to adam_bringup adam_corridor_controller adam_dynamic_obstacles --symlink-install
source install/setup.bash
```

Kiểm thử package:

```bash
colcon test \
  --packages-select adam_dynamic_obstacles adam_corridor_controller adam_bringup \
  --event-handlers console_direct+
colcon test-result --verbose
```

Chạy từ shell đã source ROS/overlay, không dùng virtualenv AI thay Python hệ thống ROS. Build thành công không chứng minh node đang chạy đã load `.so` mới; cần restart đúng nhóm Nav2 hoặc phiên thử sau khi robot dừng.

### 8.3. Có server đang sống: phục hồi từng nhóm nếu thiếu

Chỉ dùng cách này khi đúng Gazebo partition còn chạy. Không chạy thêm AMCL/EKF/Nav2 nếu nhóm tương ứng đã tồn tại.

Terminal inputs:

```bash
cd /home/tinle/DATN/robot_service/ROS2
source /opt/ros/jazzy/setup.bash
source install/setup.bash
export ROS_DOMAIN_ID=74 GZ_PARTITION=adam_manual_validation_20261031 FASTDDS_BUILTIN_TRANSPORTS=UDPv4
ros2 launch docs/avoidance_repair_20261031/restore_inputs.launch.py
```

Terminal Navigation:

```bash
cd /home/tinle/DATN/robot_service/ROS2
source /opt/ros/jazzy/setup.bash
source install/setup.bash
export ROS_DOMAIN_ID=74 GZ_PARTITION=adam_manual_validation_20261031 FASTDDS_BUILTIN_TRANSPORTS=UDPv4
ros2 launch adam_bringup mapping_navigation.launch.py
```

Phải khôi phục/kiểm tra AMCL initial pose phù hợp robot hiện tại. Không seed Home nếu robot ở giữa hành lang. Nếu dùng quyền khôi phục một lần từ Gazebo đã được người dùng cho phép, ghi nguồn và mở segment đo mới; không teleport robot.

### 8.4. Không còn server: cold start có kiểm soát

Terminal mô phỏng/navigation, để chạy foreground:

```bash
cd /home/tinle/DATN/robot_service/ROS2
source /opt/ros/jazzy/setup.bash
source install/setup.bash
export ROS_DOMAIN_ID=74 GZ_PARTITION=adam_manual_validation_20261031 FASTDDS_BUILTIN_TRANSPORTS=UDPv4
ros2 launch adam_bringup centered_navigation.launch.py
```

Launch này mở Gazebo/world, spawn robot, inputs, localization, Nav2, Home landmark và RViz. **Không đồng thời chạy hai launch phục hồi tại 8.3.** Sau cold start phải replay/xác minh 10 cản tĩnh từ mục 6 trước khi gọi đó là cùng cảnh kiểm thử. Chưa có lệnh replay manifest tổng hợp được xác minh; đây là phần việc tiếp quản, không được bỏ qua rồi ghi `static_scene_unchanged` như bằng chứng đủ 10 cản.

### 8.5. Probe binary native chỉ đọc

Sau khi server đúng partition sẵn sàng, shell đã source overlay:

```bash
printf '%s\n' '{"op":"scene"}' | \
  timeout 25s ros2 run adam_dynamic_obstacles adam_gz_rpc
```

Mong đợi một dòng ready và một dòng `ok:true`, danh sách có `adam_robot`, `iuh_building_x03` và fixtures đã xác minh. Không dùng pose robot trong scene/info làm ground truth chuyển động: có thể là pose khởi tạo; dùng telemetry pose mới cho audit.

Sau probe, xác minh `TransportClient` thật sự gọi binary bằng source/cmdline. Probe thành công riêng không thay cho test tích hợp.

### 8.6. Test crossing + opposing

Đóng dashboard/runner cũ, bảo đảm không goal ngoài đang thực thi; giữ server và Nav2 đang chạy. Terminal test:

```bash
cd /home/tinle/DATN/robot_service/ROS2
source /opt/ros/jazzy/setup.bash
source install/setup.bash
export ROS_DOMAIN_ID=74 GZ_PARTITION=adam_manual_validation_20261031 FASTDDS_BUILTIN_TRANSPORTS=UDPv4

adam_run_dir="docs/avoidance_repair_20261031/validation_final_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$adam_run_dir"
set -o pipefail
python3 scripts/test_dynamic_navigation.py \
  --run \
  --person \
  --cases crossing opposing \
  --output-dir "$adam_run_dir" 2>&1 | tee "$adam_run_dir/runner.log"
```

`--run` thực hiện Nav2 goals thật trong mô phỏng. Không teleport robot. Runner tạo người, kích hoạt motion, quan sát scan/costmap, đi mục tiêu, cleanup model thuộc lượt và về Home. Crossing dùng điều kiện world X để kích hoạt **thời điểm kịch bản**; đó là GT điều khiển NPC, không dùng làm vị trí đầu vào planner robot.

Kiểm tra kết quả, không chỉ dựa exit code:

```bash
python3 - "$adam_run_dir/report.json" <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
assert p.is_file(), f"Thiếu báo cáo: {p}"
d = json.loads(p.read_text())
print(json.dumps(d, ensure_ascii=False, indent=2))
assert d.get('all_pass') is True, 'Kiểm thử chưa đạt'
PY
```

Runner hiện tính PASS từ clearance/perception/goal/accuracy/scan sync; **không bao quát hết tiêu chí chủ động né mượt hoặc tốc độ**. Cần xem trajectory, telemetry và plan; `active_avoidance.json` là bằng chứng bổ sung ở một số lượt cũ, không được mặc định runner luôn tạo file này.

Chạy lặp ít nhất 3 lượt vào thư mục mới để kiểm tra ổn định, tuần tự; lưu cả lượt lỗi hạ tầng và lỗi hành vi. Không dùng loop bỏ qua FAIL.

### 8.7. Khôi phục dashboard sau kiểm thử

Khi runner đã kết thúc, robot dừng, fixtures đúng, Navigation sẵn sàng:

```bash
cd /home/tinle/DATN/robot_service/ROS2
source /opt/ros/jazzy/setup.bash
source install/setup.bash
export ROS_DOMAIN_ID=74 GZ_PARTITION=adam_manual_validation_20261031 FASTDDS_BUILTIN_TRANSPORTS=UDPv4
bash scripts/run_manual_room_test.sh
```

Script tự phát hiện attach/start; đọc output để tránh mở thêm server. Khôi phục **4 người** `adam_dynamic_crowd_01..04`, mặc định tạm dừng để người dùng chủ động bật. Không khẳng định người tự có sẵn chỉ vì dashboard mở. Kiểm tra nút tạo/bật/dừng/xóa, telemetry mới và cleanup đúng tên. Dữ liệu test tay ghi vào `outputs/manual_room_tests/<timestamp>/`.

## 9. Tiêu chí nghiệm thu bắt buộc

| Nhóm | Điều kiện đạt |
|---|---|
| Hạ tầng | Scene/create/remove/enable không treo cha; timeout hữu hạn; cleanup xác minh; không retry mutation mù |
| Nhận biết | Người thực sự được `/scan` thấy; local/global costmap có phản ánh phù hợp; TF/clock mới, không lấy lượt không gặp người làm PASS |
| Opposing | Người chuyển động; robot chủ động đổi làn và đi qua khi đủ chỗ, không chỉ chờ người hết route/xóa rồi đi |
| Crossing | Khi có thời gian dự báo thì né; sát/nguy hiểm thì dừng trước vùng va chạm rồi tiếp tục khi an toàn |
| Khoảng hở người | Conservative footprint clearance **>= 0.10 m = 10 cm**; không chỉ khoảng cách tâm |
| Contacts | 0 robot contacts, cảm biến contact có dữ liệu; 0 contacts riêng lẻ chưa đủ PASS |
| Vận tốc | Cruise mục tiêu 0.50–0.60; cua/né mục tiêu 0.30–0.60 m/s; báo riêng pha khởi động/phanh/căn đích |
| Tĩnh | Không chạm vách/box/vách Home; giữ footprint/margin; so lại static regression sau tuning |
| Home | `SUCCEEDED`, đo sau đứng yên; giữ đích 8.0/10.5/0/yaw3.14159; **abs(dx), abs(dy) <= 15 cm** |
| Góc/Z | Báo Z và yaw thực tế so cùng mốc; chưa có ngưỡng yaw/Z mới do người dùng chốt, không tự bịa ngưỡng |
| Xóa người | Track dự báo cũ hết hạn, costmap cập nhật; Home thực thi được sau xóa |
| Nhiều người | Có các cuộc gặp thực sự, scan/costmap quan sát được; kiểm tra telemetry từng người, không chỉ đủ model |
| Bất biến | World/map/geometry/Home/10 fixtures/vách không bị đổi; chụp hash và scene trước/sau |

Khoảng hở 10 cm là tiêu chí kiểm thử hiện có, không phải chứng nhận an toàn robot thật. `static_scene_unchanged=true` chỉ so trước/sau lượt, không chứng minh cảnh đầu có đủ fixtures. Runner có safety abort ở clearance < 2 cm; **2 cm là ngưỡng abort, không phải mức đạt**.

## 10. Báo cáo sai số và dữ liệu cần giao lại

Mọi tọa độ so sánh dùng cùng frame và cùng model origin. Công thức:

```text
dx_cm = 100 * (actual_x_m - target_x_m)
dy_cm = 100 * (actual_y_m - target_y_m)
dz_cm = 100 * (actual_z_m - target_z_m)
xy_cm = sqrt(dx_cm^2 + dy_cm^2)
yaw_error_deg = góc(actual_yaw - target_yaw) chuẩn hóa về [-180°, 180°)
```

Không cộng sai số độ vào cm. Bảng nghiệm thu mỗi mục tiêu phải có: ID phòng, target/actual X/Y/Z (cm), dx/dy/dz/XY (cm), target/actual yaw và yaw error (độ), Nav2 status, recovery count, measurement_valid, timestamp/segment, min human/static clearance, contact, vận tốc từng pha.

Lưu tối thiểu: report.json, runner.log, scenario.json, proxy.sdf, metrics/trajectory/telemetry, cấu hình dùng thật và source hash. Không ghi đè opposing18/static01/validation thất bại. Dữ liệu đo sau reset localization không ghép thành phép thử trước–sau cùng điều kiện nếu chưa nêu khác biệt segment.

## 11. Thứ tự việc còn dang dở

1. Đọc `/home/tinle/DATN/AGENTS.md`, `robot_service/AGENTS.md`, `ROS2/AGENTS.md`; giữ phạm vi task ROS2 và thay đổi của người dùng.
2. Kiểm tra môi trường thật; xác định server/domain/partition/node/robot pose/10 fixtures. Cập nhật PID mới nếu khởi lại, không dùng PID lịch sử để kill.
3. Giữ sửa callback đã có; build lại xác minh `adam_gz_rpc`.
4. Nối native worker vào luồng test, kiểm thử JSON/error/deadline/cleanup/reconciliation. Không dừng ở việc binary build được.
5. Chạy repeat crossing/opposing. Crossing còn lỗi an toàn thật ở validation06; phân tích forecast/TTCA/braking/MPPI bằng telemetry trước tuning.
6. Chạy disappearance + Home, danger intrusion và static regression. Kiểm tra ghost prediction hết hạn mà không xóa bảo vệ raw scan.
7. Test nhiều người với cuộc gặp có bằng chứng; khôi phục dashboard + 4 người paused, Home không đổi.
8. Chốt verdict bằng dữ liệu mới. Nếu còn FAIL, giao rõ case/source revision/log; không tuyên bố hoàn tất toàn bộ.

## 12. Điều phối model và phạm vi báo cáo

Người dùng từng yêu cầu `my_AI_team`; không dùng tên model để giả định đã gọi được. Phản hồi trước từng kết luận 9Router hỏng từ tool call sai namespace; **không có bằng chứng probe endpoint trong phiên lập biên bản này**, nên không dùng kết luận đó làm trạng thái kết nối hiện tại. Nếu tiếp quản cần dùng model, kiểm tra tool/endpoint thật và ghi kết quả. Không đưa API key vào log hoặc biên bản.

Phiên này lập tài liệu, không gọi subagent/model ngoài, không sửa runtime code và không chạy robot. Biên bản này ưu tiên bằng chứng source/log nêu trên so với tóm tắt cũ khi có mâu thuẫn.
