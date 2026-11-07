# Nâng cấp cảnh quan IUH X03 — 30/10/2026

## Phạm vi và các bản world

Các bản cảnh quan hiện tại đã được mở rộng theo số đo người dùng xác nhận: **Bắc 2,40 m; Đông/Tây 1,92 m; ban công 1,35 m**. Khối phòng giữa, world origin và spawn được giữ nguyên; các dãy phòng ngoài dịch ra để tạo bề rộng thông thủy mới. World gốc `iuh_x03_world.sdf` và map cũ được giữ để quay lại. Xem [chi tiết thay đổi bề rộng và bản đồ mới](../gazebo_widths_20261030/README.md).

Launch Nav2 tự chọn map `iuh_x03_measured.yaml` cùng profile `nav2_iuh_measured.yaml` khi dùng một trong ba world cảnh quan. Profile khởi tạo AMCL tại spawn trong tọa độ world (8,0; 10,5; yaw=pi).

| File trong `src/adam_bringup/worlds` | Công dụng |
| --- | --- |
| `iuh_x03_realistic.sdf` | Sàn vân đá đen, chân đá, kính/dải mờ, khung nhôm, biển phòng tiếng Việt, trần/đèn panel, lan can |
| `iuh_x03_realistic_overview.sdf` | Cùng cảnh quan, ẩn trần để xem bố cục từ trên; vẫn giữ đèn |
| `iuh_x03_dynamic.sdf` | Cảnh quan đầy đủ và xe đẩy thử cảm biến; xe đứng yên cho đến khi bật script |

Đây là bản tái hiện phong cách từ 5 ảnh/video, **chưa phải mô hình đo đạc hoàn công**. Gạch dùng UV theo chu kỳ **0,96 m**; ảnh 2 được người dùng xác nhận ứng với hành lang Bắc **2,40 m**, ảnh 3/4 ứng với Đông/Tây **1,92 m**. Ban công giữ nguyên **1,35 m**. Chiều dài khối phòng trung tâm và hệ tọa độ gốc không đổi; chưa có số đo đầy đủ chiều dài toàn tầng.

Chiều cao chân đá 0,80 m, dải mờ khoảng 0,99–1,47 m, biển ở khoảng 2,16 m và cách bố trí đèn là **xấp xỉ**, bị ràng buộc bởi tường gốc cao 2,50 m. Không suy đoán thêm cầu thang/phòng/cây trong vùng di chuyển. Chậu cây và bảng homing trong ảnh 1 chưa đặt vì chưa đối chiếu được chính xác vị trí trên world. Không triển khai Home, waypoint teaching hoặc AI điều hướng.

Texture được tạo bằng mã có seed cố định, lưu trong package, không tải từ Fuel/Internet. PBR làm gần đúng vật liệu; chưa có phản chiếu gương của sàn như video. Kính mô phỏng dùng hình khối gốc, không mô phỏng tính truyền tia LiDAR của kính thực. Laser plane đi qua chân vách đặc để giữ đặc tính mô phỏng hiện tại.

## Build và xem

```bash
cd /home/tinle/DATN/robot_service/ROS2
source /opt/ros/jazzy/setup.bash
colcon build --packages-select adam_bringup --symlink-install
source install/setup.bash
ros2 launch adam_bringup sim.launch.py world:=iuh_x03_realistic.sdf
```

Để xem từ trên, dùng `world:=iuh_x03_realistic_overview.sdf`. Bản cũ vẫn chạy bằng `world:=iuh_x03_world.sdf`. Không mở hai mô phỏng trong cùng partition/domain. Không chạy đồng thời AMCL và SLAM Toolbox.

Tùy chọn cho các launch sẵn có, chọn **một**:

```bash
ros2 launch adam_bringup sim_slam.launch.py world:=iuh_x03_realistic.sdf
ros2 launch adam_bringup sim_navigation.launch.py world:=iuh_x03_dynamic.sdf
```

Các lệnh trên giữ cấu hình điều hướng hiện có, không khẳng định toàn bộ điều hướng đã được kiểm thử lại. Cảnh quan không tự đổi world mặc định trong launch/shortcut cũ.

## Xe đẩy thử vật cản động

Khởi động `sim.launch.py` hoặc `sim_navigation.launch.py` với `world:=iuh_x03_dynamic.sdf`. Trong terminal thứ hai đã source Jazzy và workspace:

```bash
ros2 run adam_bringup iuh_dynamic_obstacle.py --enable
```

Hoặc chạy 90 giây **thời gian mô phỏng** rồi dừng:

```bash
ros2 run adam_bringup iuh_dynamic_obstacle.py --enable --duration 90
```

- Chỉ di chuyển model cố định `adam_dynamic_cart` qua `/world/iuh_x03_world/set_pose`; không phát lệnh robot hay gửi goal Nav2.
- Tuyến `x=2..6,5 m`, `y=10,8 m`, chu kỳ 90 s, tốc độ cực đại khoảng **0,157 m/s**. Lệch y giúp tránh khối cản tĩnh `obstacle_box_1` trong nguồn gốc. Test kiểm tra tuyến không đè lên collision hộp gốc và không chạm vị trí spawn robot mặc định.
- Xe có visual kín và collision hộp 0,50 × 0,42 × 1,00 m. Đây là vật thể tĩnh được cập nhật pose theo bước tối đa khoảng 10 Hz, **không phải xe vật lý/người đi bộ có phản ứng né robot**; có thể xuyên robot nếu robot tự đi vào tuyến.
- Ctrl+C giữ xe đứng yên tại pose cuối. Pause Gazebo dừng tiến trình tuyến; tiếp tục thì đi tiếp. Reset thời gian khởi động lại chu kỳ. Mất clock quá 10 giây hoặc lỗi dịch vụ sẽ dừng script. Không tự dịch xe về đầu tuyến khi thoát để tránh dịch xuyên robot.
- Cần cùng `GZ_PARTITION` với Gazebo nếu đã tùy chỉnh. Chỉ chạy một script điều khiển xe. `--enable` là bắt buộc.

API được dùng là [Gazebo Sim 8 UserCommands](https://gazebosim.org/api/sim/8/classgz_1_1sim_1_1systems_1_1UserCommands.html). Chuyển động theo pose được chọn để xác định tuyến chặt chẽ trong hành lang hẹp; không dùng plugin Gazebo Classic.

## Tái sinh và kiểm tra

Generator cần `python3-pil` của hệ thống; chạy mô phỏng chỉ cần các tài nguyên đã sinh. Không cài thư viện AI vào Python ROS.

```bash
python3 scripts/upgrade_iuh_scene.py
python3 scripts/generate_iuh_measured_map.py
python3 tests/check_iuh_scene.py
source /opt/ros/jazzy/setup.bash
GZ_SIM_RESOURCE_PATH="$PWD/src" gz sdf -k src/adam_bringup/worlds/iuh_x03_realistic.sdf
colcon test --packages-select adam_bringup --event-handlers console_direct+
colcon test-result --test-result-base build/adam_bringup --verbose
```

Không dùng `generate_iuh_world.py` cũ để tái sinh cảnh quan. Generator mới không sửa đầu vào; SHA256 world gốc được giữ trong `baseline_geometry.json`. Khi ai đó chủ động sửa world gốc, test sẽ báo thay đổi để yêu cầu đối chiếu bản đồ/hình học, không tự cập nhật baseline. Các test hiện tại kiểm tra bề rộng mới và khối giữa bất biến; không còn yêu cầu collision dãy ngoài bằng bản 1,35 m.

`tests/probe_iuh_runtime.py` là probe opt-in, không đăng ký chạy tự động trong colcon. Nó yêu cầu robot đứng yên ở spawn mặc định, dynamic world và local costmap đang active; chỉ thay đổi pose xe. Đọc kết quả chi tiết ở `runtime_probe.json` và báo cáo `VERIFICATION.md`.

Ảnh ở thư mục này là phiên bản trước khi mở rộng; ảnh hiện tại nằm tại `../gazebo_widths_20261030/gazebo_preview.jpg`. Tóm tắt khảo sát: `CONTEXT.md`. Contact sheet: `video_contact_sheet.jpg`.

## Giao diện và nhiều phiên Gazebo

Launch mặc định hiện tách partition cho mỗi phiên và mở camera trong hành lang. Nếu điều khiển xe đẩy từ terminal khác, đặt GZ_PARTITION theo log hoặc dùng `gz_partition:=adam_iuh_demo` cho launch và `export GZ_PARTITION=adam_iuh_demo` ở terminal xe. Chỉ chạy một server cho partition được chọn. Xem [kiểm chứng giao diện](../gazebo_gui_fix_20261030/README.md).

Bản realistic/overview hiện đã bỏ các hộp thử nghiệm để quét SLAM. Các báo cáo/ảnh ở giai đoạn trước vẫn có hộp là dữ liệu lịch sử; [phiên quét sạch](../slam_clean_20261030/README.md) mô tả trạng thái mới.
