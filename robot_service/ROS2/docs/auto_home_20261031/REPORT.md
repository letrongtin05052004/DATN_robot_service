# Tự về Home khi không tiến triển - PASS

Đã triển khai và kiểm thử trên phiên Gazebo đang chạy. Áp dụng cho các lệnh từ dashboard manual_room_test và CLI dùng cùng Backend. Các goal gửi riêng từ RViz chưa dùng chính sách này.

## Hành vi

- Lưu mốc A bằng XY của EKF trên /odom khi goal RUNNING. Nếu cách A >0,20 m thì đặt mốc mới và đếm lại. Sau >=20 giây mô phỏng không vượt bán kính đó: hủy goal hiện tại, đợi kết quả terminal và đo robot đã đứng yên, rồi gửi goal Home (8;10,5; yaw180°) qua Nav2.
- Nav2 tự tìm đường về với costmap hiện tại. Không ép robot đi qua khối cản. Nếu robot vẫn di chuyển theo đường vòng, bộ đếm tiến triển được đặt lại và nhiệm vụ tiếp tục.
- Nếu chính goal Home cũng bị kẹt 20 giây: hủy, dừng và báo, không sinh vòng lặp Home. Nút Hủy/đóng dashboard thu hồi Home đang xếp hàng. Chỉ gửi goal mới sau khi goal cũ kết thúc và qua bước chờ đứng yên.
- Bỏ đếm khi thiếu odom/scan/TF mới; dùng thời gian mô phỏng, không dùng giờ ngoài đời. Đổi goal hoặc đồng hồ lùi thì đặt lại mốc. Trong vùng 0,15 m gần đích, nhường Nav2 căn góc để tránh kích hoạt sai.
- BT riêng vẫn replanning 1 Hz, chờ 1 giây rồi thử lại khi lỗi. Không xoay/lùi/clear costmap trong phục hồi chờ. Timer độc lập không bị đặt lại khi FollowPath thử lại. Progress checker nội bộ 15 giây của controller không thay đổi; mốc tự về Home độc lập là 20 giây.
- Kích hoạt theo không tiến triển, chưa phải bộ phân loại kích thước vật cản. Không phát cmd_vel và không dùng tọa độ ground truth để tính mốc A hoặc dẫn đường.

## verification

- `python3 tests/check_manual_room_test.py`: 23 tests PASS.
- Build adam_bringup: PASS; 4 CTest PASS (scaffold/scene/room registry/manual module).
- Thử bằng đúng Backend của dashboard, không mock Nav2: khối tạm 0,20 × 2,38 × 0,65 m ở hành lang Bắc; LiDAR/costmap có ô lethal 100 trong ROI mặt khối. Planner báo không có đường hợp lệ.
- Mốc A: odom X=3.135485, Y=-0.548760 m; sim=5257.925 s. Đây là odom, không trộn với tọa độ world của Home.
- Kích hoạt tại sim=5277.927 s, sau **20.002 s**; dịch chuyển so A=0.000 m.
- Goal cũ CANCELED, lý do blocked_20s_auto_home. Home mới có origin=auto_home và return_trigger_test_id=2. Sự kiện xác nhận measurement goal cũ xuất hiện trước khi xếp goal Home; không gửi hai goal đồng thời.
- Home SUCCEEDED; dữ liệu đo từ Gazebo sau đứng yên, không dùng để hiệu chỉnh điều khiển.

| Đại lượng | Đặt | Thực tế | Thực tế - đặt |
|---|---:|---:|---:|
| X (cm) | 800.00 | 800.49 | +0.49 |
| Y (cm) | 1050.00 | 1055.19 | +5.19 |
| Z (cm) | 0.00 | -0.00 | -0.00 |
| Yaw (độ) | 180.00 | 179.34 | -0.66 |

Lệch XY=5.21 cm. Đây là một lượt xác minh chức năng, chưa phải thống kê nhiều lượt hoặc bằng chứng mọi ca chặn đều đã thử. Nhánh Home bị chặn/Hủy được kiểm tra bằng unit; chưa thử chặn Home thật trong lượt live này.

Khối chắn tạm đã gỡ; giữ 8 khối random và R09 ban công. Robot đã về Home. Dashboard được mở lại và ghi phiên mới. Dữ liệu các phiên cũ giữ nguyên.

## File liên quan

- scripts/adam_manual_core.py: StallWatchdog, lý do hủy, liên kết lượt tự về Home trong CSV.
- scripts/manual_room_test.py: odom/scan/TF freshness, timer, chuyển goal, hiển thị trạng thái.
- src/adam_bringup/config/nav_to_pose_stall_watchdog.xml: BT riêng cho dashboard.
- tests/check_manual_room_test.py: ngưỡng, reset, pause, mất dữ liệu, gần đích, Hủy/Home và chống lặp.
- scripts/random_static_obstacles.py: dừng callback pose trước request chặn và khi dọn transport, sửa lỗi helper bị abort lúc kết thúc.

Dữ liệu gốc: `/home/tinle/DATN/robot_service/ROS2/docs/auto_home_20261031/live_runs/20261031_102200_835903/results.csv`, events.jsonl, trajectory.jsonl; tóm tắt máy đọc: live_result.json. Hai lượt chuẩn bị thất bại được giữ ở attempt01/02: một lỗi dọn native transport, một lỗi phép kiểm tra ô giữa box thay vì mặt box LiDAR thấy. Chưa kích hoạt nhánh tự Home trong hai lượt đó; cả hai đã gỡ khối tạm.
