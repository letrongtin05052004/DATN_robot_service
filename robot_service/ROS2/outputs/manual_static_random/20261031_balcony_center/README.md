# R09 - vật cản tĩnh giữa lối ban công

Vị trí world/map: X=2,500 m; Y=-14,000 m; tâm Z=0,325 m. Box kích thước X/Y/Z=0,400/0,160/0,650 m, yaw=0, static=true, visual và collision trùng nhau. Chọn X=2,5 để không chiếm điểm dừng Hành lang Ban Công tại X=0, Y=-14.

Mặt lan can Y=-14,675; mặt tường Y=-13,325; thông thủy 1,350 m. Box nằm giữa với Y trong [-14,080;-13,920], mỗi phía còn 0,595 m. Footprint Nav2 0,52 m ngang khi đi thẳng (gồm padding); tổng phần dư một khe 0,075 m, tương đương 0,0375 m mỗi bên nếu căn đúng giữa khe. Footprint quay sẽ chiếm bề ngang lớn hơn: các số này không bảo đảm robot đi qua thành công. Giữ kiểm tra va chạm và cấu hình hiện tại.

Giữ nguyên 8 vật cản trước đó, world, map và phiên dashboard. Không gửi goal hoặc cmd_vel. Đề xuất người dùng chọn Hành lang Ban Công (Cạnh Nam) trên dashboard, quan sát global plan và local costmap; từ Home đường ngắn phía Đông tới điểm này sẽ gặp R09. Nav2 có thể chọn đường vòng nếu khe bị đánh giá không đủ. Chưa khẳng định đã nhận R09 qua LiDAR ở vị trí Home vì đang bị khối phòng giữa che.

Dữ liệu vẫn do dashboard ghi trong outputs/manual_room_tests/20261031_085710_302881. Đã kèm balcony_center_scene.json để xác định thời điểm/bố trí. Chỉ cập nhật báo cáo kết quả né cản sau khi có lượt chạy thực tế.

Gỡ riêng R09 (khi robot dừng, cách vật cản đủ xa):

```bash
cd /home/tinle/DATN/robot_service/ROS2
source /opt/ros/jazzy/setup.bash
source install/setup.bash
export ROS_DOMAIN_ID=74 GZ_PARTITION=adam_manual_validation_20261031 FASTDDS_BUILTIN_TRANSPORTS=UDPv4
python3 scripts/random_static_obstacles.py remove --output-dir outputs/manual_static_random/20261031_balcony_center
```

Bộ sinh random mặc định vẫn yêu cầu lối tránh >=1 m; chỉ manifest R09 thủ công dành riêng cho thử khe hẹp. Việc thêm coexisting_models vào công cụ chỉ cho phép giữ các model đã ghi nhận của cảnh khác, không sửa hoặc xóa chúng. R09 có thể gỡ độc lập với 8 box cũ.
