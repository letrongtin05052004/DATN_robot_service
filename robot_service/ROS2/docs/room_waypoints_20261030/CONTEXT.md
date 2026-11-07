# Technical Context Brief — đích trước cửa phòng

- Yêu cầu: sửa các tọa độ nháp theo map/world đang mô phỏng, robot dừng trước đúng cửa có bảng tên tương ứng.
- Nguồn: src/adam_bringup/worlds/iuh_x03_realistic.sdf, model iuh_building_x03. 15 door links/biển cho 14 phòng; Nhà máy thông minh có cửa Bắc và cửa Tây. Tên/mã cũ giữ nguyên, không ghi DB ứng dụng.
- Lấy trục dọc hành lang theo tâm cửa; tọa độ ngang theo trung điểm hai vách đối diện đọc từ SDF. Robot dừng ở giữa hành lang, yaw hướng vào tâm cửa/biển. Không đi xuyên cửa đóng.
- Map dùng iuh_x03_measured, frame map đã căn world. Registry cũ có [x,y,yaw] và return_home.py đọc mục home; giữ tương thích schema pose này, bổ sung map/frame/đơn vị/source/hash/door/sign references và alternate_entrances cho cửa thứ hai của phòng thông minh.
- Home (8,10.5,pi) và ban công (0,-14,0) giữ nguyên. Không sửa world, map, hình học, tham số Nav2 hoặc robot.
- Luồng runtime: AMCL map->odom, EKF odom->base; Nav2 actions -> controller -> smoother -> collision monitor -> Gazebo. Không SLAM, không cmd_vel từ script.
- Thực hiện: generator đọc hình học + bảng liên kết phòng/cửa; kiểm tra tồn tại biển, map footprint trống, vị trí/yaw căn cửa; lưu YAML và dữ liệu kiểm tra.
- Verification: kiểm tra sai map/biển/geometry và footprint; gọi planner cho mọi cửa; chạy 15 cửa + Home bằng script Nav2 đang dùng, với 8 hộp tĩnh giữ nguyên. Ground truth chỉ đo sau khi đứng yên, không làm feedback hoặc bù tọa độ. Audit projection trước cửa (lateral/yaw/normal) và sai số mục tiêu.
- Agent chính thiết kế/triển khai theo phân công người dùng đã xác nhận trước đó.
