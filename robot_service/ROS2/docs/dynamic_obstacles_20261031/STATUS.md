# Trạng thái bàn giao

PASS: run11 hoàn tất cả ba ca ngược chiều, cắt ngang và ban công; mỗi ca có quay Home và dữ liệu đặt/thực tế. Build và CTest đạt. Source manifest đối chiếu không có thay đổi sau khi chốt kết quả.

- Gazebo/Nav2 đang chạy ở domain 74, partition adam_manual_validation_20261031. World gốc giữ nguyên; 10 vật cản tĩnh giữ nguyên.
- Robot đứng tại Home thực tế world: X=8.046391 m, Y=10.565814 m, Z=-0.000000002098 m, yaw=179.459461°. Mốc Home X=8 m, Y=10,5 m, yaw xấp xỉ180°.
- Model adam_dynamic_crossing đã kiểm tra một vòng kín, pause/resume PASS; hiện tạm dừng ở X=5,75 m, Y=11,95 m. Không gửi hành trình robot khi kiểm tra riêng vòng lặp.
- Dashboard đã mở lại, PID 66102; dữ liệu tay mới ở /home/tinle/DATN/robot_service/ROS2/outputs/manual_room_tests/20261031_125100_230992. Đã kèm bản sao manifest vật cản tĩnh và demo.
- Runtime audit: bốn server Nav2 active, một dynamic guard, TF map→base có sẵn, duy nhất collision_monitor phát cmd_vel, không có SLAM Toolbox, heartbeat guard mới. Chi tiết runtime_final_audit.json.
- Đọc HUONG_DAN.md để chạy/tạm dừng/gỡ model xanh. Kết quả run11 chỉ áp dụng các kịch bản hữu hạn đã ghi; vòng demo để thử tay chưa xác nhận mọi pha gặp nhau.

Hạn chế còn lại: tracker ưu tiên proxy trụ; ban công có lúc chờ lâu/nhận nhầm cạnh vật tĩnh, chưa tối ưu độ mượt. Chưa xác nhận nhiều vật động đồng thời, chưa chạy phần cứng hoặc lặp đủ10phòng sau thay đổi.
