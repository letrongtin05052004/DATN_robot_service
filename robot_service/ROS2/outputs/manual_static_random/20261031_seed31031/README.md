# Vật cản tĩnh cho dashboard - seed 31031

Đã thêm 8 model vào phiên Gazebo hiện tại, 2 model mỗi cạnh. Tất cả static=true, có visual và collision, cao 0,65 m. World và map nguồn giữ nguyên. Chưa gửi hành trình tự động; người dùng chọn đích qua dashboard như trước.

| ID | Cạnh | X (m) | Y (m) | Dài X × rộng Y × cao (m) | Khe rộng hơn (m) |
|---|---|---:|---:|---|---:|
| R01 | Bắc | -6.191 | 10.668 | 0.409 × 0.362 × 0.650 | 1.376 |
| R02 | Bắc | 1.403 | 11.366 | 0.376 × 0.357 × 0.650 | 1.363 |
| R03 | Tây | -11.426 | 3.452 | 0.331 × 0.501 × 0.650 | 1.186 |
| R04 | Tây | -10.720 | -7.452 | 0.342 × 0.393 × 0.650 | 1.104 |
| R05 | Ban công Nam | -4.259 | -14.455 | 0.395 × 0.216 × 0.650 | 1.022 |
| R06 | Ban công Nam | 5.927 | -13.548 | 0.374 × 0.191 × 0.650 | 1.032 |
| R07 | Đông | 10.696 | 2.627 | 0.290 × 0.372 × 0.650 | 1.154 |
| R08 | Đông | 11.393 | -4.382 | 0.354 × 0.426 × 0.650 | 1.141 |

Khe rộng hơn đo từ mép box tới mặt vách phía còn lại; chưa trừ footprint hoặc biên an toàn. Kiểm tra hình học không thay cho kết quả chạy Nav2. Các box không nằm trong cửa hoặc vùng dừng ở đích/Home. Bố trí dùng seed ngẫu nhiên có điều kiện; scenario.json lưu tọa độ chính xác để tái tạo.

## verification

- Spawn và tọa độ 8/8 model đã kiểm tra qua scene/info. Không restart mô phỏng.
- Robot đứng gần Home: world XY=(8,011335; 10,555627) m khi tạo cảnh.
- Quan sát tại Home: 104 bản tin scan, 6 costmap; R02 có tối đa 6 tia khớp và 12 ô lethal trong vùng box. Không khẳng định các khối bị che/ngoài tầm đã nhận biết. Riêng ô lethal gần R06 chưa đủ chứng minh đã thấy box vì sát vách có thể lẫn ô tường.
- Planner, controller, collision_monitor, AMCL đều active; không khởi động SLAM đồng thời.
- Không gửi goal hoặc cmd_vel. Chưa có kết quả né cản/chốt sai số cho bộ vật cản này; cần các lượt kiểm tra tay tiếp theo.
- perception_check.json chứa số đo và bằng chứng static=true/collision/visual của 8 SDF đã gửi thành công. scene/info xác minh đủ 8 tên/tọa độ nhưng không điền is_static ngay cả với tòa nhà. Dịch vụ export SDF runtime không phản hồi thành công; không dùng nó làm bằng chứng. spawn_result.json chứa trạng thái tạo.

## Dữ liệu dashboard

Tiếp tục ghi tọa độ đặt/thực tế/sai số tại ../../manual_room_tests/20261031_085710_302881/results.csv và trajectory.jsonl. Manifest của cảnh này cũng đã sao chép vào thư mục phiên dashboard: random_static_scene_seed31031.json. Phân biệt lượt trước/sau theo thời gian.

## Gỡ riêng bộ vật cản này khi kết thúc kiểm tra

Đưa robot về Home và chờ dừng, sau đó:

```bash
cd /home/tinle/DATN/robot_service/ROS2
source /opt/ros/jazzy/setup.bash
source install/setup.bash
export ROS_DOMAIN_ID=74 GZ_PARTITION=adam_manual_validation_20261031 FASTDDS_BUILTIN_TRANSPORTS=UDPv4
python3 scripts/random_static_obstacles.py remove --output-dir outputs/manual_static_random/20261031_seed31031
```

Script chỉ xóa đúng các tên model trong manifest này. Các model được thêm vào runtime, không tự xuất hiện lại sau khi restart Gazebo. Giữ nguyên bộ này trong lúc người dùng kiểm tra tay; chưa chạy kịch bản vật cản động.
