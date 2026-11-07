PASS

> Báo cáo lịch sử của bản cảnh quan trước khi đổi bề rộng. Bản hiện tại đã mở rộng collision theo số đo người dùng; xem ../gazebo_widths_20261030/README.md và VERIFICATION.md trong thư mục đó.

# Kiểm chứng cuối — nâng cấp cảnh quan IUH X03, 30/10/2026

Agent chính thiết kế/triển khai theo lựa chọn trực tiếp của người dùng. Không gọi hoặc giả danh Claude/DeepSeek/Gemini. Mọi thay đổi nằm trong ROS2; không sửa .ai-flow cũ.

## Thay đổi
- Thêm `scripts/upgrade_iuh_scene.py`, 3 world dẫn xuất và mesh/texture nội bộ tại `src/adam_bringup/meshes/iuh_scene`.
- Thêm `scripts/iuh_dynamic_obstacle.py`, cài dưới lib/adam_bringup; chỉ model xe đẩy được cập nhật pose theo clock Gazebo.
- Sửa `sim.launch.py` thêm dirname(pkg_adam_bringup) vào GZ_SIM_RESOURCE_PATH để URI hoạt động với isolated install.
- CMakeLists đăng ký regression test và cài script; package.xml khai báo gz_transport_vendor/gz_msgs_vendor.
- Thêm kiểm tra collision/nguồn/tài nguyên/tuyến, probe runtime opt-in, camera capture; tài liệu liên kết trong readme.md.
- World gốc, map/origin, robot, bridge và tham số Nav2/SLAM không sửa. Không gửi lệnh cmd_vel hoặc navigation goal.

## Bằng chứng
- Jazzy / Gazebo Sim 8.15.0.
- Cả 3 world mới: `GZ_SIM_RESOURCE_PATH="$PWD/src" gz sdf -k ...`: Valid.
- World gốc giữ nguyên SHA256 trong baseline_geometry.json. Tất cả 56 collision cùng model/link pose được đối chiếu, giữ nguyên. Dynamic world chỉ thêm đúng 1 collision xe.
- Build `colcon build --packages-select adam_bringup --symlink-install`: thành công.
- Test nguồn, tọa độ/collision, tài nguyên/name, tuyến không đè collision gốc, quyền thực thi controller: PASS.
- `colcon test --packages-select adam_bringup`: 2 CTest (scaffold và scene), không lỗi. Scene chứa 5 unittest.
- Script cài đặt được kiểm tra qua `ros2 run adam_bringup iuh_dynamic_obstacle.py`: mặc định không bật chuyển động. `--enable --duration 1` chạy/dừng thành công.
- Sim headless đã spawn ADAM và bridge /scan; camera Gazebo render được 4 góc, lưu gazebo_preview.jpg và các ảnh PNG. Camera QA không có collision và đã được xóa sau chụp.
- Chạy riêng controller_server với cấu hình Nav2 hiện có, lifecycle configure + activate thành công. Không chạy AMCL/SLAM và không giao goal; local costmap dùng odom/TF/LaserScan thật từ mô phỏng.
- Probe kiểm tra controller theo simulation clock trong 5 s, thu pose telemetry rồi đặt xe ở xa/gần/xa để xác nhận /scan và costmap marking/clearing. Dữ liệu chi tiết: runtime_probe.json.

| Trạng thái | Tia LiDAR trong vùng xe gần | Ô cản lethal |
|---|---:|---:|
| Xe ở xa | 0 | 0 |
| Xe tiến gần | 38 | 21 |
| Xe rời vùng | 0 | 0 |

Khi gần, khoảng cách median tia trúng xe khoảng 1,165 m. Số ô phụ thuộc chu kỳ quét và lần publish costmap; điều kiện đạt là phát hiện khi có xe và xóa được sau khi xe rời đi.

## Giới hạn thực nghiệm
- Chưa kiểm thử đầy đủ robot tự chạy tránh xe, global costmap, AMCL, SLAM tạo lại bản đồ hoặc khép vòng. Việc bất biến collision giúp giảm rủi ro nhưng không thay thế các thử nghiệm đó.
- Chưa thay bề rộng 1,35 m của world gốc bằng số đo 1,92/2,40 m; chưa xác nhận ánh xạ ảnh ↔ các cạnh, chiều dài cạnh và tọa độ homing trong ảnh 1.
- Chiều cao/cách chia kính, biển và đèn chỉ xấp xỉ theo ảnh. Phản chiếu sàn và môi trường ngoài ban công chưa tương đương cảnh thật; chưa thêm cây/cầu thang không rõ vị trí.
- Xe là collision tĩnh được cập nhật pose, không có phản ứng né/chạm robot, không đại diện động lực học người đi bộ.
- Có cảnh báo gz_frame_id SDF của robot có sẵn và EGL/DRI trên máy; render, LiDAR và costmap vẫn hoạt động trong lần kiểm chứng. Log cuối final_sim.log không có lỗi resolve URI. Không sửa driver GPU hoặc URDF ngoài phạm vi.
- Lần thử đầu gặp lỗi resource path, request đồng bộ Python Gazebo bị timeout khi có callback nhận dữ liệu, và quyền execute trong symlink install. Đã sửa đường dẫn package, dùng CLI request tiến trình riêng có timeout, cấp quyền execute và chạy lại kiểm tra cuối thành công.

## Tái lập thử cảm biến

Dùng terminal cùng môi trường, chọn partition/domain chưa được dùng:

```bash
cd /home/tinle/DATN/robot_service/ROS2
source /opt/ros/jazzy/setup.bash
source install/setup.bash
export GZ_PARTITION=adam_scene_verify
export ROS_DOMAIN_ID=65
ros2 launch adam_bringup sim.launch.py world:=iuh_x03_dynamic.sdf headless:=true rviz:=false
```

Terminal khác source và export giống trên:

```bash
ros2 run nav2_controller controller_server --ros-args --params-file src/adam_bringup/config/nav2_params.yaml -p use_sim_time:=true
```

Terminal thứ ba cùng môi trường:

```bash
ros2 lifecycle set /controller_server configure
ros2 lifecycle set /controller_server activate
python3 tests/probe_iuh_runtime.py --run --output docs/gazebo_upgrade_20261030/runtime_probe.json
python3 tests/capture_iuh_scene.py --output-dir docs/gazebo_upgrade_20261030
```

Probe chỉ dành cho spawn mặc định đứng yên. Không chạy script xe khác cùng lúc. Dừng các tiến trình thử sau khi xong.
