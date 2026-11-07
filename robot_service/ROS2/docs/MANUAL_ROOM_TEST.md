# Tự kiểm tra ADAM đi từng phòng

Từ thư mục ROS2, chạy một lệnh:

```bash
cd /home/tinle/DATN/robot_service/ROS2
./scripts/run_manual_room_test.sh
```

Script tự chọn phiên Nav2 đang chạy trong ROS domain hiện tại khi tìm được đúng GZ_PARTITION. Nếu chưa có phiên, script mở Gazebo, RViz và bảng điều khiển. Mặc định ROS_DOMAIN_ID=74. Chờ dòng **Nav2: sẵn sàng · Gazebo: dữ liệu mới**.

1. Chọn phòng trong danh sách. Phòng Nhà máy thông minh có lựa chọn cửa Bắc và cửa Tây.
2. Bấm **Đi tới phòng**. Có thể tiếp tục theo dõi trong Gazebo/RViz.
3. Bấm **Về Home** bất kỳ lúc nào: lệnh hiện tại được hủy, chờ Nav2 kết thúc và robot đứng yên rồi gửi Home. Không cần chờ tới phòng.
4. **Hủy hành trình** hủy lệnh và giữ robot ở vị trí dừng, không tự về Home.
5. Sau khi đến đích và đứng yên, một dòng kết quả được thêm vào lịch sử và CSV. Chọn phòng khác để tiếp tục.

Khi một lệnh đang chạy, nút Đi tới phòng được khóa để tránh gửi lệnh chồng. Nút Home vẫn dùng được. Bảng dữ liệu lớn hiển thị trực tiếp trong khi chạy; số đo chốt để đánh giá là dòng lịch sử sau khi đứng yên.

## Dữ liệu của mỗi phiên

Nút **Mở thư mục dữ liệu** mở đúng thư mục đang ghi. Đường dẫn cũng hiện ngay trên bảng điều khiển:

```text
outputs/manual_room_tests/YYYYMMDD_HHMMSS_microseconds/
  results.csv
  results.json
  events.jsonl
  trajectory.jsonl
  session.json
  waypoints.yaml
  nav2_iuh_centered.yaml
  ekf_mapping.yaml
  sim_encoder_calibration.yaml
```

`results.csv` dùng UTF-8 BOM để mở được tên tiếng Việt. Mỗi lệnh hoàn tất, bị hủy hoặc lỗi đều có dòng riêng:

| Nhóm cột | Ý nghĩa |
|---|---|
| target_x/y/z_cm, target_yaw_deg | Giá trị đặt lấy từ registry đúng cửa phòng/Home |
| actual_x/y/z_cm, actual_yaw_deg | Pose vật lý đo độc lập từ Gazebo world, model origin adam_robot |
| dx/dy/dz_cm | Thực tế − giá trị đặt; cùng đơn vị cm |
| xy_cm | sqrt(dx²+dy²), luôn không âm |
| yaw_error_deg | Góc chênh ngắn nhất, có dấu, trong [-180°,180°] |
| nav2_status | SUCCEEDED / CANCELED / ABORTED… |
| measurement_valid, measurement_note | Pose mới và robot đã đứng yên hay thiếu dữ liệu |
| accuracy_result | DAT: từng trục X/Y <15 cm; VUOT_15_CM: vượt tiêu chí; KHONG_CHAM_DIEM: bị hủy/lỗi; THIEU_DATA: không chốt được pose |
| cancel_reason | home / stop / close nếu người dùng đã yêu cầu hủy |
| started_sim_s, measured_sim_s | Thời gian mô phỏng; không phải mốc lịch thực |
| started_wall, finished_wall | Thời gian thực theo Asia/Ho_Chi_Minh |

Một lệnh đang đi dở rồi bị hủy để về Home có thể có sai số lớn so với phòng ban đầu; lệnh này được giữ để truy vết, **không tính là lần đến phòng sai số lớn**. Trạng thái SUCCEEDED của Nav2 và tiêu chí sai số vật lý được hiển thị riêng. Dữ liệu Gazebo bị thiếu/cũ được để trống, không điền 0.

Đơn vị đặt trong YAML là m/rad; giao diện và CSV tự đổi sang cm/độ. Z đặt có mốc sàn 0 cm, không lấy độ cao spawn 5 cm làm mốc. Bản đồ đang dùng là iuh_x03_measured (hệ map căn world), không dùng tọa độ này trực tiếp với map SLAM khác gốc.

## Mở cùng một phiên đã chạy

Wrapper tự nhận ROS_DOMAIN_ID/GZ_PARTITION từ phiên launch ADAM hiện có nếu có một kết quả rõ ràng. Có thể chỉ định tường minh:

```bash
ROS_DOMAIN_ID=74 GZ_PARTITION=<partition_cua_phien_dang_chay> ./scripts/run_manual_room_test.sh
```

Nếu có nhiều phiên hoặc map/world không khớp, bảng điều khiển không cho gửi đích phòng. Không mở thêm SLAM cùng AMCL. Khi mở panel gắn vào phiên có sẵn, đóng panel chỉ đóng công cụ test; khi panel tự mở mô phỏng, đóng panel sẽ đóng phiên mô phỏng do nó mở.

## Terminal tùy chọn

Sau khi source /opt/ros/jazzy/setup.bash và install/setup.bash, cùng ROS_DOMAIN_ID/GZ_PARTITION:

```bash
python3 scripts/manual_room_test.py --cli
```

Lệnh: `go giao_vu_khoa`, `go ptn_nha_may_thong_minh/west`, `home`, `stop`, `status`, `quit`. Giao diện và CLI dùng cùng backend điều khiển/ghi dữ liệu. Tất cả chuyển động qua action Nav2 và pipeline collision monitor; pose Gazebo chỉ để đo, không dùng bù mục tiêu.
