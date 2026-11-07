# Kiểm tra tốc độ mô phỏng ADAM — 30/10/2026

Đã áp dụng cấu hình tốc độ mới và kiểm tra một lượt đầy đủ bằng Nav2. Robot đã dừng tại Home. **PASS cho thay đổi tốc độ trong lượt thử này; độ chính xác định vị còn hạn chế.**

| Tình huống | Chính sách vận tốc tịnh tiến |
|---|---|
| Đường thẳng thông thoáng | Cho phép 0,50–0,60 m/s, đích vận tốc 0,60 m/s |
| Cua / né vật cản | Trần thích ứng 0,30–0,50 m/s theo độ cong, nhường planner tối đa 0,50 m/s |
| Tăng/giảm tốc, sát mục tiêu, cản gần, quay tại chỗ | Cho phép dưới 0,30 m/s hoặc dừng; không ép tốc độ tối thiểu |

Smoother: gia tốc 0,40 m/s², giảm tốc 0,50 m/s². Giữ nguyên kiểm tra va chạm RPP, Collision Monitor, hình học và bản đồ. Không dùng pose Gazebo để sửa định vị hay điều khiển trong lượt thử.

## Kết quả đo

- Tuyến thực tế 94.91 m qua 8 vật cản tĩnh, 10/10 mục tiêu thành công, 10 lần gửi mục tiêu, 0 recovery.
- Thời gian nhiệm vụ 225.33 s **mô phỏng**, bao gồm dừng và quay; trung bình toàn tuyến 0.421 m/s.
- Lệnh /cmd_vel cực đại 0.600 m/s. Gazebo cực đại 0.6008 m/s; chênh khoảng 0,0008 m/s so với lệnh do mô phỏng/đo sai phân.
- Trung vị tốc độ khi đang di chuyển 0.501 m/s; p95 0.601 m/s. Có 16.80 s đang di chuyển dưới 0,30 m/s, gồm tiếp cận mục tiêu, tăng/giảm tốc và điều tiết của Nav2. Không suy diễn tất cả thời gian này là né cản.
- Khoảng hở nhỏ nhất từ footprint có padding tới vật cản 11.82 cm. Không có giao nhau trong các mẫu pose khoảng 10 Hz; không thay thế phép đo tiếp xúc liên tục.
- Sai số vị trí XY trung bình 14.38 cm; RMSE 16.84 cm; lớn nhất 38.86 cm tại P07.
- Home: XY 15.75 cm; Δyaw +2.07°. Đây là kết quả thô, không chỉnh hướng sau phép đo.
- P07: mục tiêu (11,035; 0) m; Gazebo (11,0293; −0,3886) m; ước lượng map (10,9944; −0,1081) m. Cần kiểm tra định vị/TF/thời điểm đo để kết luận nguyên nhân, chưa đủ bằng chứng quy lỗi riêng AMCL hoặc controller.

Lượt cũ 0,25 m/s mất 460.39 s mô phỏng; lượt mới 225.33 s. Đây là hai lượt đơn, trạng thái khởi đầu và định vị có khác nhau; chưa đủ để kết luận thống kê rằng tăng tốc cải thiện sai số. Khoảng hở nhỏ nhất giảm từ khoảng 12,74 cm xuống 11.82 cm, cần lưu ý khi đánh giá tiếp.

## Verification

- Build adam_corridor_controller + adam_bringup thành công.
- 13 kiểm thử controller, bao gồm tốc độ/cua/an toàn, và 2 CTest bringup đều PASS.
- Đọc lại tham số runtime: desired_linear_vel=0.60, max_velocity[0]=0.60, collision detection bật; /cmd_vel chỉ do collision_monitor phát.
- Không chạy SLAM đồng thời AMCL. Dữ liệu dùng bản đồ hình học iuh_x03_measured, không khẳng định đã sửa map SLAM cũ.

## Dữ liệu

- [Tham số runtime](runtime_parameters.json), [context và thay đổi](CONTEXT.md).
- [Báo cáo đầy đủ](run01/REPORT.md), [sai số mục tiêu/thực tế](run01/checkpoint_errors.csv), [chỉ số tốc độ](run01/speed_metrics.json).
- [Đồ thị tốc độ](run01/speed_trace.png), [tuyến thực tế](run01/route.png).
- Pose Gazebo: run01/trajectory.jsonl; lệnh sau collision monitor: run01/controls.jsonl; dữ liệu ROS: run01/rosbag/.

Cách mở lại: từ ROS2, `scripts/run_centered_navigation.sh`. Phiên hiện tại: ROS_DOMAIN_ID=74, GZ_PARTITION=adam_speed_20261030. Gazebo/RViz đang mở, 8 vật cản giữ trong cảnh để xem.
