# Technical Context Brief - vật cản tĩnh cho kiểm tra tay

- Phiên đang chạy: ROS_DOMAIN_ID=74; GZ_PARTITION=adam_manual_validation_20261031; world iuh_x03_world; robot adam_robot. Dashboard đang ghi trong outputs/manual_room_tests/20261031_085710_302881.
- Giữ world, bản đồ iuh_x03_measured, đích phòng, cấu hình Nav2, Home và phiên dashboard hiện tại. Không gửi goal hoặc cmd_vel.
- Tạo 8 box static=true, có visual + collision, cao 0,65 m, hai box mỗi cạnh hành lang. Seed 31031; lấy giới hạn thông thủy từ collision SDF; rejection sampling tránh tường, vùng cửa, mọi đích và robot hiện tại. Lối tránh rộng nhất từng box >=1,0 m; chưa khẳng định mọi hành trình đều chạy thành công.
- Script: scripts/random_static_obstacles.py. Manifest/SDF/kết quả spawn: outputs/manual_static_random/20261031_seed31031/. Chỉ xóa model có tên đúng manifest với prefix adam_manual_random_31031_. Không tự xóa model khác.
- Guard: không có action đang chạy, robot đứng yên và pose mới, mọi box cách robot >=2 m. Kiểm tra scene trước/sau và tọa độ 8 model. Scene/info read-only được retry vì discovery của Gazebo đôi lúc chậm.
- Dữ liệu tọa độ đặt/thực tế/sai số tiếp tục do dashboard cũ ghi. Sau kiểm tra tay mới chuyển sang kịch bản vật cản động, chưa bật chuyển động vật cản.
