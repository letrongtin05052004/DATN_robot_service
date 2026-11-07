# Sửa khác biệt giữa GUI Gazebo và ảnh camera — 30/10/2026

## Bằng chứng và thay đổi
- Ảnh người dùng chụp từ ngoài tòa nhà, khác ảnh minh họa từ sensor camera trong hành lang.
- Trước sửa, `/gazebo/worlds` trong partition mặc định có **2 service providers**, tương ứng hai server PID 47430 và 54225. Việc dùng chung world/service/entity IDs có thể khiến GUI nhận dữ liệu khác phiên và hiển thị cảnh sai. Không kết luận rằng toàn bộ sai lệch do riêng góc nhìn.
- `sim.launch.py` nay tạo GZ_PARTITION riêng cho mỗi phiên khi môi trường không chỉ định partition. Tất cả tiến trình của launch (server, GUI, create, bridge) kế thừa cùng giá trị. Người dùng vẫn có thể truyền `gz_partition:=...` hoặc đặt biến môi trường có chủ đích. Giá trị được in ngay đầu log.
- Generator đưa cấu hình GUI vào SDF: camera trong hành lang ở (7.1,11.025,1.45), yaw=pi; overview giữ camera từ ngoài. Các plugin giao diện chuẩn được lấy từ cấu hình Gazebo Sim 8 đi kèm và lưu trong package, không sửa ~/.gz của người dùng. Ánh sáng/engine GUI được đặt tương ứng sensor scene.
- Không đổi width, collision, robot, map, Nav2, shader hoặc vật liệu trong đợt này.

## Kiểm tra
- Build adam_bringup PASS; world SDF Valid.
- 2 CTest PASS, trong đó scene có 10 unittest; kiểm tra pose camera, default partition khác nhau giữa 2 lần generate launch, tôn trọng partition đã chọn, cùng các regression hình học/map trước đó.
- Mở thật Gazebo GUI bằng sim.launch.py ở ROS domain thử riêng; không có GZ_PARTITION đầu vào, launch sinh partition `adam_12fd84d8aa23`. Service discovery xác nhận đúng **1 provider** trong partition này.
- `/world/iuh_x03_world/gui/info` xác nhận cấu hình MinimalScene/camera được gửi tới GUI (gui_info.txt).
- Chụp bằng dịch vụ `/gui/screenshot` của chính cửa sổ Gazebo, không dùng sensor camera. Đặt camera qua `/gui/move_to/pose` và đo `/gui/camera/pose` đạt (7.1,11.025,1.45). Ảnh cuối `gui_corridor.png` hiển thị hành lang liền mạch, phù hợp ảnh minh họa trước đó. Các ảnh từ trên được giữ trong thư mục làm bằng chứng cảnh không còn bị xé vách.
- GUI có các ký hiệu đèn màu xanh dành cho chỉnh sửa; sensor camera không vẽ ký hiệu giao diện đó.

## Mở lại

```bash
cd /home/tinle/DATN/robot_service/ROS2
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 launch adam_bringup sim.launch.py world:=iuh_x03_realistic.sdf rviz:=false
```

Đóng cửa sổ/launch cũ trước khi dùng phiên mới. Đổi `world:=iuh_x03_realistic_overview.sdf` nếu muốn xem từ trên. Đừng mở một GUI standalone ở partition mặc định rồi kỳ vọng nó tự gắn vào phiên mới được cách ly.

Nếu chạy xe đẩy từ terminal khác, cần đặt GZ_PARTITION giống dòng log của launch; hoặc chọn tên cố định cho cả hai terminal (chỉ một server cho tên đó):

```bash
ros2 launch adam_bringup sim.launch.py world:=iuh_x03_dynamic.sdf gz_partition:=adam_iuh_demo
# Terminal thứ hai đã source Jazzy + workspace:
export GZ_PARTITION=adam_iuh_demo
ros2 run adam_bringup iuh_dynamic_obstacle.py --enable
```

Tham chiếu: [GUI configuration Gazebo Sim 8](https://gazebosim.org/api/sim/8/gui_config.html). Phiên GUI thử được mở riêng để người dùng quan sát; không đóng hay gửi lệnh robot cho phiên đang dùng của họ.
