# Technical Context Brief — kiểm tra tay theo phòng

- Người dùng muốn tự chọn từng phòng, có thể hủy hành trình để về Home bất kỳ lúc nào, lưu tọa độ đặt/thực tế/sai số.
- Nguồn đích: iuh_x03_waypoints.yaml schema2, 14 phòng/15 cửa + Home/ban công, frame map gắn iuh_x03_measured và world iuh_x03_realistic. Giữ pose nguồn, không bù bằng ground truth.
- Giao diện: bảng Tkinter tiếng Việt, danh sách phòng/lối vào, Đi tới phòng, Về Home, Hủy, vị trí đặt/Gazebo/sai số và lịch sử. CLI dùng chung backend để kiểm thử và thao tác qua terminal khi cần.
- Luồng duy nhất: NavigateToPose -> Nav2 controller -> velocity_smoother -> collision_monitor -> Gazebo; không phát cmd_vel. AMCL map/odom, EKF odom/base; không chạy SLAM đồng thời.
- Home ưu tiên: nếu đang gửi/chạy goal, chờ handle, gửi cancel, chờ kết quả terminal và robot dừng rồi mới gửi Home. Không gửi hai goal đồng thời. Hủy/thất bại vẫn lưu, tách khỏi thống kê đến đích thành công.
- Pose thực tế chỉ đo từ Gazebo adam_robot, world frame đã căn map. Chốt sau thời gian đứng yên; dữ liệu thiếu/stale được ghi invalid với giá trị trống, không ghi sai số 0. XYZ cm, yaw độ, Δ=thực tế−đặt, góc chênh ngắn nhất.
- Mỗi phiên outputs/manual_room_tests/<timestamp>/ gồm CSV, JSONL sự kiện/quỹ đạo, bản sao registry/config và thông tin môi trường. UI không chặn khi Nav2 chạy/đang hủy.
- Xác minh: unit tests cho đích/đơn vị/góc, hủy trước khi goal accepted, Home khi đang chạy, giữ dữ liệu canceled/invalid; build CTest; thử thật một phòng và Home giữa hành trình bằng cùng backend, đối chiếu CSV với pose độc lập; kiểm tra giao diện.
- Hiện không có Gazebo/Nav2 chạy; mở phiên mô phỏng khi kiểm thử. Agent chính thiết kế/triển khai theo phân công đã được người dùng xác nhận. Không triển khai AI giọng nói/Flutter/backend ứng dụng.
