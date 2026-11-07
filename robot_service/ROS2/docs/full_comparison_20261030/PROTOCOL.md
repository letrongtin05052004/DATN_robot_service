# Technical Context Brief và protocol so sánh

- Yêu cầu: chạy lại đủ tuyến 10 điểm bằng scripts/run_long_static_test.py, lấy tọa độ thực tế và so với trước lần sửa định vị P07.
- Baseline chính: docs/speed_profile_20261030/run01, tốc độ tối đa .60 m/s, trước khi giảm alpha AMCL và dung sai dừng. Không dùng lượt .25 m/s để kết luận hiệu quả thay đổi định vị.
- Khởi động phiên Gazebo mới từ Home danh nghĩa (8,10.5,0), yaw pi; tái tạo đúng 8 hộp và 10 đích theo scenario baseline. Giữ world, map, cảm biến, tốc độ và mọi tọa độ đích. Tham số sửa được giữ nguyên xuyên suốt lượt mới.
- Cấu hình hiện tại: AMCL alpha1..4=.001; goal XY .04 m/yaw .025 rad; RPP và goal checker stateful=false. Tốc độ tối đa .60 m/s, bộ điều tiết cua/né cản giữ như cũ.
- Luồng: Nav2 -> controller -> smoother -> collision_monitor -> Gazebo. AMCL map->odom, EKF odom->base. Không SLAM, không xuất cmd_vel từ script, không dùng pose Gazebo làm feedback hoặc dịch tọa độ đích.
- Pose vật lý lấy Gazebo world/model origin sau khi robot đứng yên ở mỗi đích; mục tiêu map hình học căn cùng world. Đơn vị so sánh cm; góc độ; Δ=thực tế−mục tiêu.
- Chạy full 10 điểm, không dừng bài vì riêng một sai số vật lý quá 15 cm; sẽ đánh giá sau khi thu đủ để không mất dữ liệu các đích cuối. Nav2 vẫn có chính sách retry 1 lần/fallback Home khi action thất bại và mọi cơ chế an toàn giữ bật.
- Xuất CSV tọa độ đích/thực tế trước và sau, ΔX/Y/Z, XY, yaw; thống kê MAE từng trục, mean/RMSE/max XY, điều kiện |ΔX|<15 và |ΔY|<15, thời gian, recovery, khoảng hở vật cản.
- Giữ cả dữ liệu thô rosbag, pose, events, commands, bản sao config/map/script; phân biệt kết quả một lượt với độ tin cậy thống kê nhiều lượt.
- Agent chính chạy và phân tích theo phân công trực tiếp người dùng đã xác nhận trước đó.
