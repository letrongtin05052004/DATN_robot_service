# Khối chắn để người dùng thử tự về Home

Được đặt lại theo yêu cầu sau khi lượt xác minh tự động đã kết thúc. Giữ khối trong phiên Gazebo hiện tại cho người dùng điều khiển qua dashboard. Không gửi hành trình tự động trong bước bố trí này.

Khối static=true có collision: X=-1,250 m, Y=11,025 m, tâm Z=0,325 m. Kích thước X/Y/Z=0,20/2,38/0,65 m. Hành lang Bắc rộng thông thủy 2,40 m, mỗi bên chỉ còn 0,01 m, robot không đi lọt.

Trình tự thử: (1) Tới Phòng Trưởng Khoa X03.01B; (2) Sau khi hoàn thành, chọn Phòng Phó Trưởng Khoa A X03.02A; (3) Quan sát bộ đếm và việc tự hủy đích/về Home khi không tiến triển quá 20 s mô phỏng. Nếu gửi đích bị chặn ngay khi đang ở Home, sau 20 s robot sẽ nhận lại Home ngay tại vị trí xuất phát, nên ít thấy chuyển động trở về.

Giữ 8 khối random và R09 giữa ban công. Dữ liệu tại phiên dashboard kèm manual_auto_home_block_scene.json. Bố trí chỉ tồn tại ở runtime; world/map nguồn không bị sửa. Gỡ riêng khối này khi robot dừng và cách đủ xa:

```bash
cd /home/tinle/DATN/robot_service/ROS2
source /opt/ros/jazzy/setup.bash
source install/setup.bash
export ROS_DOMAIN_ID=74 GZ_PARTITION=adam_manual_validation_20261031 FASTDDS_BUILTIN_TRANSPORTS=UDPv4
python3 scripts/random_static_obstacles.py remove --output-dir outputs/manual_static_random/20261031_manual_auto_home_block
```
