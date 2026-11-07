PASS

# Kiểm chứng bề rộng — 30/10/2026

## Phạm vi
Theo xác nhận người dùng: Bắc 2,40 m; Đông/Tây 1,92 m; ban công giữ 1,35 m. Agent chính tiếp tục triển khai theo ủy quyền trước đó. Chỉ sửa ROS2; không gửi cmd_vel hoặc navigation goal.

## Kiểm tra hình học
World gốc giữ nguyên hash baseline. Khối phòng trung tâm giữ nguyên pose và kích thước collision; dãy ngoài dịch ra và các đoạn nối góc dài thêm theo phép biến đổi xác định, không dựng lại bố cục. Collision/visual được sửa cùng nhau trước khi trang trí. Tường giữ dày 0,15 m. Trần/đèn/lan can theo bề rộng mới.

Các kiểm tra tự động đối chiếu bề rộng, khối giữa, source checksum, tài nguyên, cửa/vách liền mạch, kết nối bốn hành lang trên raster map, vị trí map đi được/có vật cản, tuyến xe đẩy và quyền execute controller.

## Build và mô phỏng
- Ba world nâng cấp đều qua `gz sdf -k`: Valid.
- `colcon build --packages-select adam_bringup --symlink-install`: thành công.
- Ảnh thật từ camera Gazebo đã thu ở bốn góc, xem gazebo_preview.jpg.
- Launch Nav2 được kiểm tra ở partition/domain riêng, không chạy SLAM đồng thời.
- Lần thử đầu phát hiện YAML theo node lấn override wildcard map, đã rewrite yaml_filename trong navigation.launch.py.
- Lần thử tiếp theo còn 1 ô cản sau khi xe rời; profile mới bật inf_is_valid để tia +inf xóa được vùng không có vật trong tầm đo. Không nới điều kiện test.

## Giới hạn
Bản đồ mới là ground truth từ collision, không phải SLAM thu thập lại. Chưa thử tự hành toàn vòng/né xe hay định vị sau hành trình dài. Chiều dài tầng, vật liệu và vị trí homing thực chưa được đo lại. Không thay driver/phần cứng hoặc triển khai Home/teaching/AI.

## Kết quả chấp nhận cuối
- 8 unittest scene PASS; 2 CTest của adam_bringup PASS, 0 errors/failures/skipped (tests.log).
- Nav2 localization và navigation đều báo `Managed nodes are active` trong navigation_acceptance.log.
- Map server nạp đúng iuh_x03_measured.pgm: 880×840; probe so khớp toàn bộ occupancy bytes nhận qua /map với PGM được sinh, không chỉ tên đường dẫn.
- TF map→base_footprint ở spawn đo được (8,0; 10,5; yaw=pi), khớp hệ tọa độ map mới; không chạy AMCL đồng thời SLAM.
- Controller xe đẩy chạy 5 s thời gian mô phỏng, thu 51 pose samples, dịch x khoảng 0,110 m rồi dừng.
- Probe far/near/cleared: tia LiDAR 0/38/0; ô cản lethal 0/20/0. Khoảng cách median khi gần khoảng 1,169 m. Dữ liệu ở runtime_probe.json, status PASS.
- Không gửi navigation goal và không trực tiếp phát cmd_vel; chưa khẳng định tự hành toàn tầng đã được kiểm thử.

## Tái lập probe
Với sim_navigation.launch.py chạy world iuh_x03_dynamic.sdf ở domain/partition riêng, source Jazzy và workspace, dùng cùng ROS_DOMAIN_ID/GZ_PARTITION:

```bash
python3 tests/probe_iuh_runtime.py --run --expect-measured-map --output docs/gazebo_widths_20261030/runtime_probe.json
```

Probe yêu cầu robot đứng yên tại spawn mặc định; không bật script xe khác đồng thời. Các phiên thử do agent tạo được dừng sau kiểm tra; phiên Gazebo do người dùng mở không bị đóng.
