PASS

# Cập nhật đích đứng trước cửa phòng IUH X03

Nguồn là cửa và mặt bảng hiệu của iuh_x03_realistic.sdf đang chạy; map iuh_x03_measured đã căn world. Điểm dừng ở tim hành lang, trùng trục tâm cửa; robot quay mặt về phòng. Tâm robot cách mặt cửa 1,20 m tại Bắc, 0,96 m tại Đông/Tây; không đặt đích trong phòng có cửa đóng.

Registry giữ 14 phòng, Home và ban công. Nhà máy thông minh có thêm alternate_entrances.west; cả hai cửa có biển X03.07. Cấu trúc pose [x,y,yaw] tương thích consumer cũ; metadata ghi frame/map/đơn vị và hash nguồn.

## Các tọa độ mới

| Phòng / cửa | X (cm) | Y (cm) | Yaw (°) |
|---|---:|---:|---:|
| Văn phòng Giáo vụ Khoa (X03.01A) | 963.80 | 1102.50 | 90 |
| Phòng Trưởng Khoa (X03.01B) | 475.00 | 1102.50 | 90 |
| Phòng Phó Trưởng Khoa A (X03.02A) | -125.00 | 1102.50 | 90 |
| Phòng Phó Trưởng Khoa B (X03.02B) | -825.00 | 1102.50 | 90 |
| PTN. Nhà Máy Thông Minh (X03.07) | -25.00 | 1102.50 | 270 |
| PTN. Nhà Máy Thông Minh (X03.07) — cửa Tây | -1103.50 | 575.00 | 0 |
| PTH. CAD/CAM/CAE (X03.08) | -1103.50 | -175.00 | 0 |
| PTH. CNC 1 (X03.09) | -1103.50 | -925.00 | 0 |
| PTN. Cơ Điện Tử (X03.03) | -1103.50 | 725.00 | 180 |
| PTN. Tự Động Hóa (X03.04) | -1103.50 | 125.00 | 180 |
| P. Khí Nén Thủy Lực 1 (X03.05) | -1103.50 | -475.00 | 180 |
| Văn phòng Bộ Môn Cơ Điện Tử (X03.06) | -1103.50 | -1075.00 | 180 |
| PTN. Đo Lường (X03.10) | 1103.50 | 625.00 | 0 |
| PTN. CNC 2 (X03.11) | 1103.50 | -175.00 | 0 |
| PTN. In 3D & EDM (X03.12) | 1103.50 | -975.00 | 0 |

## Kiểm tra

Build/CTest: PASS (3 CTest, trong đó 5 kiểm tra mới về cửa/biển/map/nguồn). Preflight đối chiếu 15 cửa + bảng hiệu với Gazebo live và planner: PASS. Bài chạy COMPLETED, 16/16 đích Nav2 (15 cửa + Home).
Audit đứng trước đúng cửa: 15/15. Max |ΔX| 10.20 cm, max |ΔY| 8.93 cm; max |Δyaw| 1.23°. Các độ lệch đều đo sau khi đứng yên từ pose Gazebo; không dùng để sửa goal hoặc điều khiển.
Kiểm tra hướng: tia chiếu phía trước robot phải cắt đúng đoạn cửa có bảng hiệu được gán; |Δyaw|<5°, từng trục X/Y <15 cm. Đồng thời robot phải còn ở phía hành lang cách mặt cửa >42 cm. Không đồng nhất action SUCCEEDED với audit vật lý PASS.
Đây là liên kết tên phòng/cửa/ảnh biển trong scene và navigation; chưa triển khai OCR hay AI nhận diện bảng hiệu, không xác minh mã phòng ngoài đời. Home và ban công được giữ nguyên; world, map và cấu hình Nav2 không đổi.

| Phòng / cửa | ΔX (cm) | ΔY (cm) | Δyaw (°) | Tia hướng vào đúng cửa | Đạt |
|---|---:|---:|---:|---|---|
| Văn phòng Giáo vụ Khoa (X03.01A) | -4.08 | -1.34 | +0.22 | True | True |
| Phòng Trưởng Khoa (X03.01B) | +8.81 | -0.83 | -0.44 | True | True |
| PTN. Nhà Máy Thông Minh (X03.07) | +7.80 | +1.15 | +0.70 | True | True |
| Phòng Phó Trưởng Khoa A (X03.02A) | +8.99 | -0.50 | -0.83 | True | True |
| Phòng Phó Trưởng Khoa B (X03.02B) | +10.20 | +0.79 | -0.96 | True | True |
| PTN. Cơ Điện Tử (X03.03) | +2.07 | +7.26 | -1.15 | True | True |
| PTN. Nhà Máy Thông Minh (X03.07) — cửa Tây | -0.59 | +8.93 | +0.27 | True | True |
| PTN. Tự Động Hóa (X03.04) | -0.62 | +7.09 | -0.62 | True | True |
| PTH. CAD/CAM/CAE (X03.08) | +0.67 | +7.71 | +0.45 | True | True |
| P. Khí Nén Thủy Lực 1 (X03.05) | +0.17 | +8.01 | -1.23 | True | True |
| PTH. CNC 1 (X03.09) | -1.10 | +7.16 | +0.62 | True | True |
| Văn phòng Bộ Môn Cơ Điện Tử (X03.06) | -0.95 | +6.80 | -0.20 | True | True |
| PTN. In 3D & EDM (X03.12) | +0.03 | -5.16 | -1.10 | True | True |
| PTN. CNC 2 (X03.11) | -1.02 | -3.39 | -0.65 | True | True |
| PTN. Đo Lường (X03.10) | -1.41 | -3.49 | -0.07 | True | True |

Đã về Home: XY 6.17 cm, Δyaw -0.53°. Không chỉnh pose sau đo.

## Tệp

[Registry hiện tại](../../src/adam_bringup/config/iuh_x03_waypoints.yaml), [generator](../../scripts/update_iuh_room_waypoints.py), [kiểm tra](../../tests/check_room_waypoints.py).
[CSV sai số tại cửa](door_arrival_errors.csv), [audit JSON](door_audit.json), [sơ đồ](room_arrivals.png), [kết quả thô](run01/result.json), [CSV toàn bộ đích](run01/checkpoint_errors.csv).
Dữ liệu gốc: run01/trajectory.jsonl (pose Gazebo/time), run01/rosbag (scan/odom/IMU/AMCL/TF/costmap/commands), run01/events.jsonl. Kết quả một lượt mô phỏng, không phải bảo đảm mọi điều kiện hoặc robot thật.
