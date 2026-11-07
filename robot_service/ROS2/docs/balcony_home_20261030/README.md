# Thử điểm ban công và đường ngắn về Home

Yêu cầu: tới một điểm trên ban công, đo sai số dừng, lập đường ngắn về Home, chạy về rồi đo lại. Giữ yêu cầu trước đó là đi giữa hành lang và dùng pipeline Nav2 an toàn.

- Điểm B trong world/map hình học: x=5 m, y=-14 m, z=0 m, yaw=0°.
- Home mục tiêu: x=8 m, y=10,5 m, z=0 m, yaw=180°.
- Đo pose vật lý từ Gazebo `adam_robot`, cùng một model origin và world trong toàn bộ bài thử. Lưu đủ XYZ/roll/pitch/yaw thực tế trước xuất phát; không dùng độ cao spawn 5 cm làm mốc tiếp đất.
- Goal gửi bằng tọa độ map hình học cố định. Pose Gazebo chỉ phục vụ đo, không dùng hiệu chỉnh mục tiêu, không phát TF/odom, không teleport và không xuất Twist.
- Tới B bằng NavigateToPose; chờ robot đứng yên rồi đo. Ghi sai số có dấu XYZ bằng cm, góc bằng độ và chuẩn hóa chênh góc về [-180°,180°]. Khoảng cách XY tính bằng căn bậc hai tổng bình phương, không cộng đại số.
- Dijkstra so hai nhánh trên mạng tim hành lang chữ nhật. Từ B mục tiêu: Đông 34,62 m; Tây 60,62 m. Đây là tối ưu độ dài trên mạng tim hành lang, không tuyên bố nghiệm tối ưu toàn cục trong không gian liên tục tự do.
- Nav2 ComputePathThroughPoses/Smac tạo hai đường hợp lệ qua nhánh Đông và Tây; so độ dài polyline thực tế trả về. FollowPath chạy đường ngắn hơn trong hai ứng viên, qua controller → velocity smoother → collision monitor → Gazebo DiffDrive. Không chạy theo lệnh vận tốc từ script.
- Sau khi kết thúc, chờ robot đứng yên và đo ngay sai số so Home mục tiêu; đồng thời đo độ lặp lại so pose thực tế trước xuất phát. Không căn chỉnh bằng ground truth trước khi báo sai số.
- Bản đồ dùng: iuh_x03_measured.yaml. Không chạy lại SLAM và không ghi đè bản đồ.

Dữ liệu `result.json`, `result_trajectory.json`; log `session.log`. Báo cáo kết quả chỉ được ghi khi robot thực sự hoàn thành bài thử.

```bash
source /opt/ros/jazzy/setup.bash
source install/setup.bash
# Cùng ROS_DOMAIN_ID/GZ_PARTITION với phiên mô phỏng đang mở:
python3 scripts/test_balcony_home_route.py --run --output docs/balcony_home_20261030/result.json
```
