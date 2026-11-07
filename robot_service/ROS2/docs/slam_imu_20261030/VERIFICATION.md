PASS_WITH_RESIDUAL_SLAM_ERROR

# Kết quả quét map sạch và sửa lỗi co map — 30/10/2026

## Kết quả thực nghiệm
- Robot đi đủ vòng Bắc → Tây → ban công → Đông, cua trái qua góc Bắc–Đông rồi trở lại vùng xuất phát. 52/52 goal đạt.
- Goal map cuối còn lệch Home vật lý 1,028 m; chốt kiểm tra đã từ chối lưu. Dùng action Nav2 có kiểm chứng pose vật lý để đi nốt về Home, không teleport hoặc phát Twist trực tiếp. Home correction log: home_return.json / home_return.log.
- Sau khi Home vật lý đạt, Nav2 Spin hoàn thành một vòng quan sát. Sai số so với (8,10.5) sau quay: **0.0998 m**. Không coi đủ goal hoặc map pose là bằng chứng duy nhất đã về Home.
- SaveMap result=0, SerializePoseGraph result=0. Bản đồ: **501×535**, **0,05 m/cell**. Đây là occupancy grid tạo bởi SLAM Toolbox từ LiDAR, không phải bản raster của world và không nắn chỉnh ảnh.
- Đã lưu YAML, PGM, PNG và pose graph/data dưới maps/iuh_x03_clean_slam_imu_20261030.*. Chỉ bản YAML/PGM/PNG được copy vào package maps để sử dụng; pose graph/data gốc giữ ở workspace maps. Chưa thay map mặc định Nav2 của các world cảnh quan.

## Sai lệch còn lại — không báo map hoàn hảo
- Độ nghiêng lớn nhất của các đoạn vách dài phát hiện bằng Hough: **1.21°**. Không còn co mạnh thành tứ giác như lần lỗi, nhưng vẫn có shear nhỏ và vết quét chồng gần vùng nối.
- Bề rộng map theo các lát cắt giữa hành lang Đông/Tây: khoảng **1,85–1,90 m**, so với collision 1,92 m.
- Bắc: khoảng **2,10–2,35 m** ở ba lát cắt, so với collision 2,40 m. Ban công khoảng **1,30–1,40 m**, so với 1,35 m. Có sai lệch do raster 5 cm và scan matching; không tự sửa pixel để ép khớp số đo.
- Bản map đã được lưu để xem xét/chạy thử, **chưa thay thế map Nav2 mặc định**, chưa chạy lại tự hành dùng bản map này. Muốn độ chính xác tốt hơn cần tiếp tục tinh chỉnh scan matching/quan sát khu vực hành lang ít đặc trưng, kiểm thử trên dữ liệu ghi lại.

## Chẩn đoán và thay đổi
- Lần đầu wheel odometry lệch Gazebo khoảng 3,53 m/11,6°, kèm loop correction mạnh. Pose graph và ảnh lỗi giữ tại ../slam_clean_20261030; không công nhận là map đạt.
- Lần chỉ hiệu chuẩn encoder bị chốt dừng ở góc Tây–Nam vì map→odom jump 0,778 m khi còn xa Home. Được giữ tại ../slam_calibrated_20261030.
- Bổ sung IMU mô phỏng 100 Hz với nhiễu gyro và EKF robot_localization. EKF chỉ dùng wheel planar velocity và IMU relative yaw/yaw rate; không dùng pose tuyệt đối bánh. World pose chỉ đo kiểm, không đưa vào SLAM/EKF hoặc TF.
- Audit phiên IMU: sai lệch EKF lớn nhất ghi nhận khoảng **0.0480 m**, yaw lớn nhất **1.20°**; wheel raw cuối vòng vẫn lệch khoảng **2.97 m**. Xem pose_audit.jsonl / quality.json.
- Trong mode mapping, bridge chỉ chuyển /wheel/odom và /imu/data, không chuyển wheel TF. EKF độc quyền odom→base_footprint; SLAM độc quyền map→odom. Không AMCL/docking.
- Effective encoder calibration là tùy chọn của clean_mapping; kích thước vật lý bánh/hành lang không đổi, default simulation khác vẫn wheel-only trừ khi bật sim_fused_odometry.
- Sửa căn goal để yêu cầu hai biên occupied, không dùng mép unknown. Không tái sử dụng tim hành lang xa khi chặng cuối có cùng hướng với chặng trước; lỗi này từng tạo goal Home sai đã được hủy trước khi tiếp tục.

## Kiểm tra kỹ thuật
- Build adam_description và adam_bringup thành công.
- Xacro mở rộng thành URDF/SDF có đúng 1 DiffDrive, 1 IMU plugin, sensor IMU và LiDAR. Mapping DiffDrive không phát ROS odom TF.
- Các regression test xác nhận geometry/source, map sạch, route/căn goal, độc quyền TF, giữ hình học bánh khi đổi hệ số encoder, các cấu hình GUI trước đó.
- Không dùng scripts iuh_slam_patrol.py/build_map.py cũ vì phát cmd_vel trực tiếp. run_iuh_mapping.sh hiện chỉ gọi pipeline action và dừng tiến trình do nó tạo.

## Dữ liệu Home trong map SLAM

Home pose sau quay trong map frame: x=-0.6434, y=0.2551, yaw=2.8366. Hướng này là hướng cuối của phiên khảo sát, không tự coi là hướng dock/spawn mặc định. Tọa độ map này khác world Gazebo; không dùng initial pose (8,10.5,pi) trực tiếp với map SLAM.

## Tái lập

```bash
cd /home/tinle/DATN/robot_service/ROS2
bash scripts/run_iuh_mapping.sh
```

Script tạo tên map mới theo thời gian, không ghi đè bản map vừa thu. Ảnh map PNG gốc chỉ đổi định dạng từ PGM. Audit và hình ảnh lỗi được giữ để so sánh, không xóa bằng chứng lần thử không đạt.

Sau khi lưu, gọi /slam_toolbox/pause_new_measurements trả status=true: tạm dừng scan mới để giữ map quan sát ổn định. Gazebo/RViz vẫn mở, robot đứng yên, không goal điều hướng còn hoạt động.
