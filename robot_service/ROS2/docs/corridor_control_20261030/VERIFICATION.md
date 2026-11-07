PASS — kiểm chứng điều khiển trên bản đồ hình học, mô phỏng Gazebo

# Kết quả ngày 30/10/2026

Đã chạy vòng qua Bắc → Tây → ban công Nam → Đông → Home với profile centered. Cả 12 action NavigateToPose trả SUCCEEDED. Map dùng để kiểm chứng là `iuh_x03_measured.yaml`, không phải bản đồ SLAM còn biến dạng. ROS_DOMAIN_ID=74; GZ_PARTITION=adam_centered_nvidia_20261030. Gazebo/RViz dùng NVIDIA PRIME, log renderer xác nhận RTX 3050.

## Độ lệch vật lý

Đo pose Gazebo chỉ để kiểm chứng và quy đổi goal kiểm thử; không xuất pose này thành TF/odom, không teleport, không gửi Twist từ script. Ba chặng chính dài 6 m, lấy mẫu phần giữa sau khi loại đoạn nhập tim và 1 m cuối. Ngưỡng đã đặt trước: p95 lệch tim ≤12 cm và lệch hướng ≤3°. Đo Đông là kiểm tra bổ sung chỉ đọc trên phần giữa đường trở về, từ y=-5,689 đến 6,999 m.

| Đoạn | Số mẫu | p95 lệch tim | p95 lệch hướng |
|---|---:|---:|---:|
| Bắc, hai vách (chặng 6 m) | 138 | 3.02 cm | 0.673° |
| Tây, hai vách (chặng 6 m) | 138 | 3.84 cm | 0.832° |
| Nam, vách–lan can (chặng 6 m) | 139 | 5.70 cm | 2.059° |
| Đông, hai vách (đo bổ sung 12.69 m) | 484 | 0.28 cm | 0.060° |

Đây là sai lệch trong phần đo, không bảo đảm tim tuyệt đối trong lúc cua, nhập tuyến, tiếp cận goal hoặc né vật cản. Biểu đồ: `tracking_metrics.png`. Dữ liệu thô: `tracking_measured_*_samples.json`, `east_audit.json`.

## Home và trạng thái dừng

- Home ban đầu world=(8;10,5;pi). Pose cuối=(7.990157;10.605506;-3.117785).
- Lệch vị trí 10.60 cm; lệch góc 1.364° so với hướng ban đầu. Đạt dung sai hiện đặt 20 cm / 2°. Chi tiết `home_heading_final.json`.
- Robot không dịch chuyển trong cửa sổ kiểm tra 3 giây sau khi dừng (`home_idle.json`). Không nhận mẫu cmd_vel trong cửa sổ này; không suy ra một lệnh Twist bằng 0 từ việc không có mẫu.
- Kiểm tra graph: nguồn `/cmd_vel` duy nhất là collision_monitor; AMCL và EKF hiện diện, SLAM Toolbox không chạy trong domain này (`pipeline.json`).

## Kiểm tra mã nguồn và cách mở

`colcon test --packages-select adam_corridor_controller adam_bringup` và `colcon test-result --verbose`: 9 tests, 0 lỗi, 0 thất bại. Python syntax của các script acceptance/Home/readiness và Bash syntax của `run_centered_navigation.sh` đạt.

Sau khi đóng phiên trước cùng ROS domain:

```bash
cd /home/tinle/DATN/robot_service/ROS2
./scripts/run_centered_navigation.sh
```

Script hỗ trợ `ADAM_GPU=default` khi muốn giữ GPU mặc định. Không thay đổi driver hoặc cấu hình hệ thống. Pipeline chuyển động luôn qua Nav2 → velocity smoother → collision monitor → Gazebo DiffDrive. Controller căn theo LiDAR chỉ khi hai biên và đoạn path đạt điều kiện; trường hợp khác dùng RPP gốc, vẫn kiểm tra va chạm.

## Những phần chưa được xác nhận

- Chưa xác nhận bản đồ SLAM cũ hết biến dạng; không ghi đè các map SLAM. Lượt trên map SLAM giữ ở `tracking.json`: Tây lệch hướng p95 3,97° và không tìm được đường ban công, verdict CHANGES_REQUIRED. Lượt Intel bị dừng để đổi GPU giữ riêng ở `tracking_intel.json`.
- Chưa chạy lại toàn bộ phiên quét SLAM với hook hướng Home mới. Hook đã thêm vào script khảo sát và kiểm tra cú pháp; helper Home đã kiểm tra trên mô phỏng.
- Lần kiểm chứng này là môi trường tĩnh đã bỏ các hộp vật cản. Không xác nhận bài tránh người/vật cản động bằng kết quả này.
- Smac có cảnh báo lúc configure về tối ưu kiểm tra footprint/inflation; inflation thực tế vẫn đặt 1,5 m, không tắt collision checking. Có cảnh báo TF thoáng qua lúc khởi động; readiness helper sau đó kích hoạt đủ server, cả vòng thực tế hoàn thành.
