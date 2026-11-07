# Technical Context Brief - làm mới costmap sau khi về Home

- Phạm vi dashboard/CLI manual_room_test trong ROS2, domain 74 / partition adam_manual_validation_20261031. Agent chính triển khai theo phân công đã xác nhận. Không sửa world, map tĩnh, robot, AMCL, TF hoặc vật cản.
- Hiện local/global obstacle_layer đã có clearing=true, raytrace_max_range=12 m, obstacle_max_range=10 m. LiDAR xóa ô khi quan sát được vùng trống; vật cản ngoài tầm/che khuất có thể lưu ô cũ. Global costmap cũng ảnh hưởng planner nên cần làm mới cả hai ở ranh giới nhiệm vụ.
- Sau Home SUCCEEDED: ghi số đo, chờ robot đứng yên/không còn action, gọi hai ClearEntireCostmap bất đồng bộ. Chặn lệnh dashboard mới đến khi có ACK cả hai + scan và costmap mới sau làm mới. Không clear trong khi đang lái và không clear khi room/canceled/failed.
- Nếu lỗi/timeout: thông báo, giữ khóa nhận đích mới; bấm Về Home để thử lại làm mới tại chỗ. Hủy/đóng vẫn được xử lý. Không dùng reset để kết luận hành lang xa đã trống; obstacle cảm biến còn thấy sẽ được ghi lại. Không xóa vật cản khỏi Gazebo hoặc map tĩnh.
- File: scripts/adam_manual_core.py (gate thuần + điều kiện Home), scripts/manual_room_test.py (service/fresh grid/scan/gating UI), tests/check_manual_room_test.py. Bộ đếm tự Home 20 s giữ nguyên.
- Xác minh: unit cho partial ACK, stale grid/scan, timeout/error, Home-only và chặn goal; build/CTest; live bằng cùng Backend, xác nhận Home xong -> clear -> full grids mới + obstacle thấy được tái xuất hiện; scene 10 vật cản và hash nguồn giữ nguyên. Mở lại dashboard sau kiểm thử.
