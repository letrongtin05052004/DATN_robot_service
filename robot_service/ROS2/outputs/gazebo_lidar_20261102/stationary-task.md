# Task: xác minh robot đứng yên khi test marking/clearing

Làm ngay trong `/home/tinle/DATN/robot_service/ROS2`. Không hỏi lại task.

## Ownership

Chỉ tạo file trong `outputs/gazebo_lidar_20261102/stationary_verified/`.
Không sửa production, world, map hoặc bất kỳ file ngoài ownership.
Không spawn agent khác. Có người khác làm cùng workspace; không revert file.

## Môi trường

```bash
source /opt/ros/jazzy/setup.bash
source install/setup.bash
export ROS_DOMAIN_ID=73 GZ_PARTITION=adam_verify_20261102 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
```

Gazebo/RViz centered_navigation đang chạy world realistic, robot đã về Home.
Không gửi goal, cmd_vel, initialpose, không teleport robot, không clear costmap.

## Thực hiện

1. Viết script observer/probe runnable trong ownership.
2. Observer Gazebo `/world/iuh_x03_world/dynamic_pose/info` ghi pose robot `adam_robot` theo sim timestamp; observer ROS `/local_costmap/costmap` ghi timestamps, origin, dimensions và frame.
3. Bắt đầu observer trước probe; đợi dữ liệu hợp lệ. Lấy XML model `adam_dynamic_cart` từ `src/adam_bringup/worlds/iuh_x03_dynamic.sdf`, spawn tạm riêng model vào phiên realistic bằng `/world/iuh_x03_world/create`.
4. Chạy `python3 tests/probe_iuh_runtime.py --run --expect-measured-map --output outputs/gazebo_lidar_20261102/stationary_verified/probe.json`. Giữ observer chạy xuyên suốt cả ba pha.
5. Trong finally, remove đúng cart đã tạo, đóng observer. Không sửa file SDF.
6. Assert max planar robot drift < 0.01 m; ghi cả yaw drift. Assert ROI odom x=[1.20,1.80], y=[-0.56,-0.04] nằm trọn trong mọi local costmap trong thời gian probe. Assert samples pose và costmap phủ timestamps far/near/cleared trong probe.json; dữ liệu đủ mới quanh từng pha (<=0.3 sim seconds).
7. Giữ nguyên assertion marking/clearing trong probe. Ghi report.md và JSON kết quả; nếu fail, ghi CHANGES_REQUIRED với bằng chứng. Không đổi ngưỡng để tạo PASS.

## Bàn giao

Trả DONE hoặc BLOCKED; đường dẫn script, report, JSON; lệnh và exit code. Không chỉ xác nhận đã nhận quy trình.
