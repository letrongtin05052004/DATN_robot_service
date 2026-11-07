# Technical Context Brief

ROS2 Jazzy/Gazebo Harmonic domain74,partition adam_manual_validation_20261031. PersonV5 cũ có finite route/crossing loop; user yêu cầu nhiều người random online. Main agent tự thiết kế/triển khai theo override đã có; không gọi model ngoài.

Phương án: plugin WanderV6 riêng, mỗi người chọn mục tiêu mới runtime bằng PRNG seed riêng và A* trên grid đo từ world/10staticmanifests. Đường được kiểm tra clearance thânR.25m, không vào phòng/ra ban công. Local yield/reroute giữa người và ADAM; ground truth chỉ dùng hành vi NPC/đánh giá, không đưa vào điều hướng robot. Gait giữ cách animate visual V5. Telemetry first10giữ tương thích, nối thêm target/speed/goalcount/block/contact.

Dashboard thêm số người1..6(default4),bật/tạm dừng cả nhóm,gỡ nhóm; tạo/đổi nhóm khi robot đứng yên. RPC táchprocess, whitelist tên adam_dynamic_crowd_01..06; báo lỗi và rollback nhóm nếu tạo nửa chừng. Lưu seed/grid/config để lặp lại. Robot vẫnBackend→Nav2→smoother→collisionmonitor, AMCL độc quyềnmap→odom; giữHome/váchHome/world/map/10static.

Verification: kiểm tra grid/LOS/A*/random goal, spawn khoảng cách, pause không teleport, nhiều người phát telemetry/motion/goal thay đổi, perception+costmap, testNav2 vàHome có tọa độ thực/đặt. Không bảo đảm social navigation/hành vi người thật; báo thất bại và phạm vi đãchạy.
