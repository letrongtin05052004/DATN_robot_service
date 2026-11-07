# Bài thử đường dài và nhiều vật cản tĩnh

Tuyến Bắc → Tây → ban công Nam → Đông → Home, tổng khoảng cách đoạn thẳng nối 10 đích khoảng 94,73 m. Độ dài quỹ đạo thực được đo riêng; không gọi khoảng cách danh nghĩa này là số đo robot đã chạy.

8 hộp tĩnh cùng kích thước 40×32×60 cm. Hai hộp trên mỗi đoạn; các hộp ở đoạn Đông/Tây quay 90°. Giữ hộp Bắc cũ, thêm 7 model riêng, không sửa world gốc hoặc bản đồ. Hộp ban công đặt sát phía lan can, còn lối 96,5 cm; hộp Đông/Tây lệch về phía ngoài, còn lối 121,5 cm. Hộp Bắc giữa hành lang, còn 104 cm mỗi bên. Hình học đã được kiểm tra trước khi tạo.

Dùng cấu hình Nav2 mới đã kiểm chứng, không đổi tham số giữa bài đo. Mỗi goal dùng NavigateToPose và replanning. Một lần thử lại nếu action không thành công; nếu tiếp tục thất bại, dừng tuyến và thử về Home, giữ báo cáo chưa hoàn thành. Không coi retry/fallback là toàn tuyến thành công.

Mốc pose: cùng Gazebo world/model origin `adam_robot`, ghi đầy đủ XYZ/RPY sau tiếp đất. Goal trong `map` của bản đồ hình học đã cùng quy ước world. Pose Gazebo chỉ dùng đo và audit cảm biến, không hiệu chỉnh goal, không teleport, không xuất TF/odom/Twist. Sai số thực tế−mục tiêu; vị trí cm, góc độ, yaw chênh chuẩn hóa [-180°,180°]. Khoảng cách XY dùng căn tổng bình phương. So sánh thêm ước lượng `map` sau đứng yên; số này có thể thay đổi sau lúc Nav2 vừa báo goal đạt.

## Dữ liệu

- `scenario.json`, `*.sdf`, `spawn.json`: bố trí và kết quả tạo hộp.
- `run01/trajectory.jsonl`: pose vật lý, timestamp giây mô phỏng, tên chặng; khoảng 10 Hz mô phỏng.
- `run01/events.jsonl`: action, recovery, global plan summary và thời điểm đo checkpoint; `*_first_plan.json` lưu đường đầu mỗi chặng.
- `run01/controls.jsonl`: lệnh vận tốc cuối chỉ đọc để audit, không do script phát.
- `run01/checkpoint_errors.csv`: bảng mục tiêu, pose thực, sai số, sai số trong map và số recovery/attempt.
- `run01/result.json`: báo cáo máy đọc, thống kê và nhận biết từng hộp.
- `run01/rosbag`: MCAP có nén chunk zstd; scan, odom/IMU, AMCL, TF, map/costmap, path, cmd_vel, trạng thái collision monitor và controller. Pose Gazebo độc lập nằm trong JSONL, đồng bộ bằng thời gian mô phỏng.
- `run01/map`, các YAML cấu hình: snapshot phục vụ đối chiếu.

Khoảng hở tính polygon giữa footprint có padding 54×52 cm và hộp, theo mẫu pose; không thay cho đo contact vật lý liên tục. Đặc biệt không áp ngưỡng 17 cm của bài Bắc trước vào mọi lối hẹp một cách máy móc. Báo riêng khoảng hở thực đo của từng hộp và các lần dừng/recovery.

## Tái tạo bài thử trong workspace

```bash
source /opt/ros/jazzy/setup.bash
source install/setup.bash
# Chọn đúng ROS_DOMAIN_ID/GZ_PARTITION của phiên Gazebo đang chạy.
python3 scripts/spawn_long_static_scenario.py --run --output-dir docs/long_static_20261030
python3 scripts/run_long_static_test.py --run --scenario docs/long_static_20261030/scenario.json --output-dir docs/long_static_20261030/run02
```

Script không ghi đè thư mục đã có kết quả. Khi xem lại bag, dùng domain riêng cho RViz và chỉ phát các topic quan sát; ví dụ ở hai terminal cùng ROS_DOMAIN_ID=76:

```bash
ROS_DOMAIN_ID=76 ros2 bag play docs/long_static_20261030/run01/rosbag --clock --topics /scan /odom /tf /tf_static /map /amcl_pose /plan /robot_description /global_costmap/costmap /local_costmap/costmap
ROS_DOMAIN_ID=76 ros2 run rviz2 rviz2 -d install/adam_bringup/share/adam_bringup/config/adam_nav2.rviz --ros-args -p use_sim_time:=true
```

Kết quả thực tế và hạn chế chỉ được kết luận sau khi bài chạy kết thúc; không mặc định cả 10 điểm đều đạt.
