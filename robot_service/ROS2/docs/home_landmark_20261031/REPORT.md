# HOME ROBOT — PASS

Đã thêm vách biển HOME ROBOT trong Gazebo và MarkerArray cùng tên trong RViz. Tâm vòng sàn/điểm Home giữ X8m,Y10.5m,Z0; hướng yaw3.14159rad (xấp xỉ180°). Vách rộng1.2m,cao1.7m,dày4cm, đặt tại X8,Y9.805m. Toàn bộ collision vách nằm trong wall_mid_north_2 hiện hữu; vòng sàn/chữ không thêm collision. Không thu hẹp hành lang, không thay tọa độ/hướng Home hoặc đặt lại robot.

Gazebo có biển chữ khối trắng, nền xanh đậm, vòng sàn và mũi tên. RViz có nhãn HOME ROBOT, vách hiển thị, vùng tâm và mũi tên. Camera mặc định RViz nhìn Home; góc toàn cảnh cũ lưu trong Saved Views. Không tắt TF hoặc thay dữ liệu điều hướng.

Tự nạp khi chạy centered_navigation.launch.py (kể cả manual_room_test start_sim=true). Phiên attach hiện tại chạy node adam_home_landmark riêng. Node chỉ publish marker và bảo đảm model tồn tại; không publish cmd_vel/TF/initialpose. Asset không sửa world/map. RPC tách process, có timeout; có thể chờ vài giây khi Gazebo mới mở.

Verification: build adam_bringup PASS; CTest5kiểm tra PASS. Đối chiếu collider nằm trọn collision tường cũ; registry và hướng mũi tên khớp. Runtime cuối PASS: model tồn tại,4marker đúng frame map, một node landmark,10vật tĩnh giữ nguyên, world/map hash không đổi, cmd_vel vẫn chỉ collision_monitor. Đã xem ảnh gazebo_home.png và rviz_home.png, nhãn hiển thị rõ. Không gửi goal hoặc chạy thử robot trong tác vụ đánh dấu này.

File: scripts/generate_home_landmark.py, scripts/home_landmark.py, src/adam_bringup/models/home_robot/, meshes/home_robot_label.obj, config/adam_nav2.rviz, launch/centered_navigation.launch.py, CMakeLists.txt, package.xml. Đọc runtime.json cho bằng chứng trạng thái cuối.
