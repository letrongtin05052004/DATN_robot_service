# Quét lại sau lỗi co map — 30/10/2026

Phiên lỗi trước được giữ tại ../slam_clean_20261030/rejected_loop_graph.*, rejected_progress.json và closure_inspect.png. Không công nhận phiên đó là map hoàn tất.

Phiên hiện tại dùng clean_mapping.launch.py, domain 71 / partition adam_calibrated_scan_20261030. Các hộp thử nghiệm đã bỏ; giữ hành lang Bắc 2,40 m, Đông/Tây 1,92 m, ban công 1,35 m. Chỉ quét hành lang.

## Điều chỉnh có thể xem xét
- Hiệu chuẩn encoder mô phỏng bằng action Nav2 Spin và NavigateToPose, so với pose vật lý Gazebo chỉ để đo kiểm. Robot thực sự cua trái và về Home trước khi đo. Kết quả nguồn ở ../slam_clean_20261030/odometry_calibration.json.
- Effective wheel separation=0,4297603085 m; radius=0,04993599074 m cho DiffDrive trong phiên clean_mapping. Hình học thật của mô hình vẫn track 0,400 m/radius 0,050 m. Mặc định launch sim thông thường vẫn giữ hệ số cũ; đây chưa phải hiệu chuẩn cho phần cứng.
- SLAM vẫn lấy wheel odometry và GPU LiDAR. Không dùng pose world làm odom/TF thay thế và không ép occupancy map thành chữ nhật.
- Loop candidate distance giảm từ 12 m xuống 1 m, search dimension từ 16 m xuống 2 m; yêu cầu matching chặt hơn và dùng HuberLoss. Chưa được coi là giải quyết triệt để trước khi kiểm chứng toàn vòng.
- Script chỉ gửi các action Nav2, không publisher cmd_vel. Mapping launch không AMCL/docking. Các goal trung gian không yêu cầu đúng yaw; cuối tuyến có Nav2 Spin.
- `--verify-physical-home`: theo dõi map→odom, dừng nếu jump >0,75 m hoặc >0,2 rad khi robot cách Home hơn 1 m. Cuối tuyến kiểm chứng pose Gazebo tại Home trong 0,15 m và sau observation spin trong 0,20 m; không chỉ dựa vào action status.
- Khi căn goal giữa hành lang, phải thấy cả hai biên occupied; không dùng mép unknown như vách.

## Bằng chứng runtime
`progress.json`: số goal hoàn thành; `pose_audit.jsonl`: pose wheel/world/map theo thời gian; `pose_latest.json`: mẫu mới nhất; `live_map.png`: map đang quét. File status complete và map lưu thành công chưa đủ để tự khẳng định hình học đạt; cần đánh giá map cuối cùng và sai lệch vật lý.

Phiên quét vẫn đang chạy. Không sử dụng thư mục này như báo cáo PASS trước khi có VERIFICATION.md cuối.
