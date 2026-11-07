### 1. Lệnh thực thi

Mở Terminal 1 (chạy simulation + Nav2 + RViz, không chạy panel tích hợp):

```bash
export DISPLAY=:1
export ROS_DOMAIN_ID=76
export GZ_PARTITION=adam_avoidance_20261102
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST_ONLY
source /opt/ros/jazzy/setup.bash
source install/setup.bash

ros2 launch adam_bringup centered_navigation.launch.py headless:=false rviz:=true
```

Mở Terminal 2 (attach manual test panel vào session đang chạy, tránh nhân bản node/Gazebo):

```bash
export DISPLAY=:1
export ROS_DOMAIN_ID=76
export GZ_PARTITION=adam_avoidance_20261102
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST_ONLY
source /opt/ros/jazzy/setup.bash
source install/setup.bash

ros2 launch adam_bringup manual_room_test.launch.py start_sim:=false
```

---

### 2. Sử dụng Dynamic Obstacle Harness (`--person opposing`)

Kịch bản `opposing`: di chuyển từ `(3.2, 11.025)` đến `(12.667, 11.025)` với vận tốc tối đa $0.45\text{ m/s}$. Flag `--person` nạp model người (`libadam_dynamic_person_v5.so`, bán kính $0.25\text{ m}$, cao $1.74\text{ m}$).

Lệnh kích hoạt harness cho ca đối đầu người đi bộ:

```bash
python3 scripts/test_dynamic_navigation.py --run --person --cases opposing --output-dir outputs/dynamic_tests
```

---

### 3. Thông số Timeouts mặc định

*   **Readiness Nav2 / Audit:** $45\text{ s}$
*   **Thiết lập Home:** $180\text{ s}$ (sau kịch bản: $240\text{ s}$)
*   **Chờ proxy telemetry (Gazebo topic):** $8\text{ s}$
*   **Xác nhận kích hoạt pedestrian (`active`):** $3\text{ s}$
*   **Encounter timeout (thực hiện tránh và tới đích):** $180\text{ s}$
*   **Dừng khẩn cấp / Hồi phục idle:** $30\text{ s}$ – $35\text{ s}$
*   **Worker join / shutdown:** $20\text{ s}$

---

### 4. Bẫy kịch bản: Biến dị cảnh, An toàn RPC & Ghép nối GUI

*   **Ghost Gazebo Process:** Khởi chạy `manual_room_test.launch.py` với `start_sim:=true` sinh Ruby launcher giữ process ngầm. Bắt buộc đặt `start_sim:=false` ở panel để handler `stop_owned_gazebo` không kill nhầm simulation độc lập.
*   **Race Condition RPC Mutation:** Không gọi service tạo/xóa (`/world/.../create`, `/world/.../remove`) liên tục không đồng bộ. Python transport GIL contention gây timeout giả dù entity đã tạo xong. Worker cô lập subprocess gọi C++ native CLI, timeout $8000\text{ ms}$; phải kiểm tra lại danh sách model qua `scene/info` trước khi re-spawn.
*   **Tên Entity Model Tồn Dư:** Long-lived Gazebo server giữ endpoint service cũ nếu trùng tên model. Harness xử lý bằng suffix timestamp nano-giây: `data['name'] += '_' + str(time.time_ns())`.
*   **Điều kiện Spawn Robot Tĩnh:** Hàm `check_spawn_clear` từ chối sinh proxy nếu robot đang di chuyển (khoảng cách lệch $>0.01\text{ m}$ trong $0.7\text{ s}$ gần nhất) hoặc vị trí spawn cách robot $<1.5\text{ m}$. ADAM phải dừng ổn định trước khi spawn obstacle.
*   **GUI / RViz Sync:** Khởi chạy RViz trong `centered_navigation.launch.py` sử dụng profile `adam_nav2.rviz`. Tránh chạy thêm RViz instance thứ hai từ panel gây nghẽn render X11 và GPU memory trên DISPLAY `:1`. Costmap/scan sync yêu cầu tỷ lệ xử lý TF `scan_tf_processing_fraction >= 0.8`.