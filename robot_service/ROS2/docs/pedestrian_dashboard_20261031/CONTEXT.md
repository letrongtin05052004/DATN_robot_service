# Technical Context Brief

Dashboard Tkinter ở scripts/manual_room_test.py; Backend chạy ROS worker, lệnh đi phòng/Home qua Nav2, phép đo lấy Gazebo. Gz RPC được tách process để không chặn callback. Dynamic proxy plugin MotionV2/lib_v3 chạy quỹ đạo theo simTime, có contact counter; run11 chỉ xác nhận hình trụ. Guard lấy scan/TF/odom, không lấy ground truth.

Thay đổi: thêm điều khiển người đi bộ bất đồng bộ vào dashboard; mô hình người hình học cao1,7m, hoạt họa chân/tay đồng bộ quãng đường, đóng băng khi pause, cùng collider bảo thủ; plugin v4 mới để tránh cache thư viện Gazebo. Giữ proxy legacy cho tái lập run11. Kiểm tra LiDAR ở độ cao chân, bổ sung ghép hai chân vào tracking nếu cần; phép đo clearance dùng bán kính kịch bản. Chạy thử vật/người và Nav2, giữ dữ liệu thất bại.

Ràng buộc: chỉROS2; giữ world/map/10vật tĩnh; không cmd_vel trực tiếp; không AMCL+SLAM; không thay robot pose/TF. Không gọi Claude/DeepSeek vì đã có chỉ định cho agent chính thực hiện khi9Router không dùng được. Mô hình người đi theo kịch bản, chưa là social navigation hay người tự né.
