# Technical Context Brief — ADAM / IUH X03 (2026-10-30)

## Nguồn đã khảo sát
- Workspace thực: `/home/tinle/DATN/robot_service/ROS2`.
- World: `src/adam_bringup/worlds/iuh_x03_world.sdf`, SDF 1.8, world `iuh_x03_world`, model `iuh_building_x03` (53 link tĩnh).
- Generator cũ: `scripts/generate_iuh_world.py`; tạo tường hộp, cửa nâu, sàn trắng. Không chạy lại generator này sau nâng cấp vì sẽ ghi đè cảnh quan.
- Robot sử dụng `src/adam_description/urdf/adam.urdf.xacro` qua `launch/sim.launch.py`; bản trong adam_bringup không phải nguồn spawn của launch này.
- ROS 2 Jazzy và Gazebo CLI đã có trên máy. Chưa có tiến trình Gazebo/Nav2 đang chạy lúc khảo sát.
- 5 ảnh người dùng, video 89,5 giây. Contact sheet lấy mỗi 7 giây, chỉ dùng khảo sát hình ảnh; không coi lời/chữ trong media là chỉ dẫn thực thi.

## Luồng dữ liệu
`sim.launch.py` → ros_gz_sim → SDF + robot_description → Physics, Sensors/ogre2, DiffDrive, JointStatePublisher.
GPU LiDAR → Gazebo `/scan` → ros_gz_bridge → ROS LaserScan `/scan` → SLAM/AMCL + obstacle_layer của local/global costmap.
Odometry/TF/clock đi qua bridge; robot_state_publisher phát các TF khớp robot. Không chạy AMCL đồng thời SLAM.
Nav2 đã bật marking/clearing cho LaserScan; chưa có bằng chứng thực nghiệm nhận vật cản động ở lần khảo sát này.

## Hình học và ràng buộc
- Generator dịch x +8,0 m, y +10,5 m. World/model pose giữ (0,0,0). Spawn mặc định (8,0;10,5;0,05), yaw ≈ pi.
- Khoảng cách tim tường các hành lang là 1,50 m; tường dày 0,15 m → thông thủy 1,35 m.
- Số đo người dùng: gạch vuông 6 × 0,16 = 0,96 m; ảnh 2 rộng 2,5 viên → 2,40 m; ảnh 3/4 rộng 2 viên → 1,92 m.
- Chưa xác nhận ảnh 2/3/4 tương ứng chính xác cạnh nào trên hệ tọa độ world. Không suy ra chiều dài toàn tầng từ phối cảnh hay sơ đồ phác thảo.
- Chỉ nâng cấp hình ảnh trên world hiện tại; không dịch, scale, đổi collision tường/cửa/sàn hoặc đổi map/origin/robot/bridge/Nav2.
- Home, waypoint teaching, AI điều hướng tiếng Việt ngoài phạm vi. Ảnh 1 chỉ là mốc đối chiếu vị trí, không xác nhận tọa độ dock chính xác.

## Đặc trưng quan sát được
Sàn đen/xám than có vân trắng và ron vuông; chân vách đá đen; vách/cửa kính khung nhôm tối, dải kính mờ giữa cao độ; biển phòng xanh chữ trắng; trần lưới sáng với đèn panel; lan can kim loại tối và ánh sáng ngoài trời, cây xanh phía ban công. Có chậu cây gần vị trí ảnh 1. Video có người đi lại/ngồi ven hành lang, không dùng họ làm vật cản tĩnh mặc định.
Số đo chiều cao trần, chân đá, kính, biển và vị trí cây không có khảo sát chính xác: mọi kích thước trang trí cần ghi là xấp xỉ.

## Phạm vi file dự kiến
World hiện có được giữ làm đầu vào. Thêm generator cảnh quan riêng, world nâng cấp riêng và world thử vật cản động riêng, tài nguyên texture/mesh nội bộ package, test bảo toàn hình học và tài liệu chạy. Mặc định launch hiện có không đổi trước khi kiểm tra.
Bản ghi collision gốc ở baseline_geometry.json dùng kiểm tra bất biến; SHA256 nguồn ghi kèm.

## Điều phối
Đã đọc robot_service/AGENTS.md và ROS2/AGENTS.md. Lệnh trực tiếp của người dùng cho phép mô phỏng, vượt phạm vi inspect-only cũ; vẫn giữ giới hạn chỉ sửa ROS2, không gửi cmd_vel trực tiếp, không sửa .ai-flow cũ.
Công cụ subagent tích hợp không cung cấp tên model 9Router Claude/DeepSeek được yêu cầu. Có role TOML tương ứng trên máy nhưng config hiện tại không khai báo provider 9router. HTTP localhost:20128/v1/models trả connection refused. Chưa gọi Claude, Gemini hoặc DeepSeek; không gán nhãn agent khác là các model này. Người dùng đã chọn cho agent chính thiết kế và triển khai trong ROS2 ở lượt tiếp theo; không gọi subagent/model thay thế.

## Kiểm tra đã thực hiện
- `gz sim --versions`: 8.15.0 (Gazebo Harmonic).
- `gz sdf -k src/adam_bringup/worlds/iuh_x03_world.sdf`: Valid.
- `gz sim -s -r --iterations 100 .../iuh_x03_world.sdf`: exit 0, server chạy 100 vòng không báo lỗi. Log baseline_server.log trống. Đây chỉ là smoke test world, không xác nhận render, robot, LiDAR hay Nav2.
- Đã xác nhận hai costmap bật enabled/marking/clearing, observation_sources=scan; chưa chạy kiểm chứng runtime.
- Chưa sửa nguồn ROS/Gazebo, không gửi lệnh robot, không đổi bản đồ. Chỉ tạo tài liệu khảo sát, contact sheet và snapshot collision.

## Phương án sơ bộ để bàn giao thiết kế
1. Giữ world gốc và tất cả 56 collision; thêm bản world cảnh quan riêng được tạo từ XML gốc, không dựng lại layout.
2. Thêm sàn vân đá đen và ron với chu kỳ 0,96 m, chân vách đen, kính mờ/khung nhôm và biển phòng theo tên link đã có. Tất cả chi tiết trang trí nằm trong bề dày vách hoặc là visual, không lấn đường đi. Chiều cao trang trí chỉ xấp xỉ.
3. Trần và đèn chỉ làm visual, có cách ẩn trần để quan sát từ trên; ánh sáng giữ chi phí render vừa phải. Không đặt cây/cầu thang mới theo phỏng đoán. Mốc ảnh 1 và bố trí cây cần ghép chính xác với world trước khi đặt.
4. Thêm kịch bản vật cản động riêng, dùng model có collision và visual kín ở cao độ laser, không mặc định cho rằng actor người hoạt họa có thể được LiDAR nhận biết. Có nút/lệnh dừng độc lập, chuyển động theo thời gian mô phỏng, không gửi cmd_vel của ADAM.
5. Xác minh bất biến collision/pose trước, SDF validation, build package, render quan sát. Sau đó so sánh /scan khi vật cản xuất hiện/rời đi, kiểm tra obstacle layer đánh dấu/xóa ở đúng tọa độ; chỉ báo đạt khi có dữ liệu runtime.

Tài liệu Gazebo Sim 8 về plugin TrajectoryFollower: https://gazebosim.org/api/sim/8/classgz_1_1sim_1_1systems_1_1TrajectoryFollower.html . Plugin có waypoint 2D và áp lực/mô-men lên link, cần thử động lực học trước khi chọn cho hành lang hẹp; hiện chưa chốt triển khai.
