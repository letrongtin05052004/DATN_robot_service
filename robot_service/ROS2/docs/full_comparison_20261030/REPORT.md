# Chạy lại toàn tuyến: so sánh trước/sau sửa P07

Đã chạy lại 10 đích cùng script run_long_static_test.py, 8 vật cản tĩnh và tốc độ tối đa 0,60 m/s. Baseline là lượt 0,60 m/s trước sửa P07, không phải lượt tốc độ 0,25 m/s. Hai lượt khởi động Gazebo mới từ Home danh nghĩa; map, toàn bộ scenario và tọa độ đích được đối chiếu giống nhau.

Δ=pose thực tế Gazebo−mục tiêu; XYZ cm, yaw độ. Mục tiêu map hình học căn cùng world, pose là model origin adam_robot sau khi robot đứng yên. Pose Gazebo chỉ audit, không điều khiển/teleport/dịch goal.

## Sai số từng điểm

| Điểm | ΔX trước | ΔY trước | ΔX sau | ΔY sau | XY trước | XY sau | Giảm XY | Sau: từng trục <15 cm |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| P01_North | +7.55 | -1.53 | +4.27 | -0.04 | 7.70 | 4.27 | +3.43 | PASS |
| P02_NW | +12.49 | -4.11 | +3.41 | -3.06 | 13.15 | 4.59 | +8.56 | PASS |
| P03_West | +0.60 | -7.50 | +0.00 | +8.42 | 7.52 | 8.42 | -0.90 | PASS |
| P04_SW | +6.68 | -8.50 | +1.37 | +6.29 | 10.81 | 6.44 | +4.37 | PASS |
| P05_South | -5.20 | -5.07 | +2.77 | -1.77 | 7.26 | 3.29 | +3.98 | PASS |
| P06_SE | -13.56 | -1.76 | -2.54 | -1.59 | 13.67 | 3.00 | +10.67 | PASS |
| P07_East | -0.57 | -38.86 | -0.60 | -7.52 | 38.86 | 7.55 | +31.31 | PASS |
| P08_NE | -5.05 | -15.62 | -1.97 | -7.41 | 16.41 | 7.67 | +8.74 | PASS |
| P09_HomeApproach | +12.66 | -0.92 | +7.89 | -1.18 | 12.70 | 7.97 | +4.72 | PASS |
| P10_Home | -2.25 | +15.59 | +2.99 | +5.46 | 15.75 | 6.22 | +9.53 | PASS |

Các cột vị trí/sai số ở bảng trên đều là cm. Giảm XY dương = sai số nhỏ đi; âm = sai số tăng. Tiêu chí 15 cm áp dụng riêng X và Y, không thay bằng bán kính XY.

## Tọa độ mục tiêu và thực tế

| Điểm | Mục tiêu XYZ (cm) | Thực tế trước XYZ (cm) | Thực tế sau XYZ (cm) |
|---|---|---|---|
| P01_North | (-200.00; 1102.50; 0.00) | (-192.45; 1100.97; 0.00) | (-195.73; 1102.46; 0.00) |
| P02_NW | (-1103.50; 1102.50; 0.00) | (-1091.01; 1098.39; 0.00) | (-1100.09; 1099.44; 0.00) |
| P03_West | (-1103.50; 0.00; 0.00) | (-1102.90; -7.50; 0.00) | (-1103.50; 8.42; 0.00) |
| P04_SW | (-1103.50; -1400.00; 0.00) | (-1096.82; -1408.50; 0.00) | (-1102.13; -1393.71; 0.00) |
| P05_South | (0.00; -1400.00; 0.00) | (-5.20; -1405.07; 0.00) | (2.77; -1401.77; 0.00) |
| P06_SE | (1103.50; -1400.00; 0.00) | (1089.94; -1401.76; 0.00) | (1100.96; -1401.59; 0.00) |
| P07_East | (1103.50; 0.00; 0.00) | (1102.93; -38.86; 0.00) | (1102.90; -7.52; 0.00) |
| P08_NE | (1103.50; 1102.50; 0.00) | (1098.45; 1086.88; 0.00) | (1101.53; 1095.09; 0.00) |
| P09_HomeApproach | (800.00; 1102.50; 0.00) | (812.66; 1101.58; 0.00) | (807.89; 1101.32; 0.00) |
| P10_Home | (800.00; 1050.00; 0.00) | (797.75; 1065.59; 0.00) | (802.99; 1055.46; 0.00) |

## Thống kê

| Chỉ số | Trước | Sau |
|---|---:|---:|
| MAE X (cm) | 6.66 | 2.78 |
| MAE Y (cm) | 9.95 | 4.28 |
| XY trung bình (cm) | 14.38 | 5.94 |
| RMSE XY (cm) | 16.84 | 6.24 |
| XY lớn nhất (cm) | 38.86 | 8.42 |
| Max abs(ΔX) (cm) | 13.56 | 7.89 |
| Max abs(ΔY) (cm) | 38.86 | 8.42 |
| Yaw tuyệt đối trung bình (°) | 1.28 | 0.60 |
| Yaw tuyệt đối lớn nhất (°) | 2.48 | 1.12 |
| Số điểm đạt từng trục <15 cm | 7 | 10 |
| Thời gian nhiệm vụ (s mô phỏng) | 225.33 | 242.61 |
| Quãng đường thực tế (m) | 94.91 | 95.30 |
| Recovery | 0 | 0 |

Sai số XY trung bình giảm 58.69% trong cặp lượt này. Điểm XY cải thiện: P01_North, P02_NW, P04_SW, P05_South, P06_SE, P07_East, P08_NE, P09_HomeApproach, P10_Home. Điểm XY tăng: P03_West.

## Cấu hình và giới hạn kết luận

Thay đổi giữa hai lượt: alpha1..4 AMCL .2→.001 (profile mô phỏng wheel/IMU), dung sai dừng XY .10→.04 m, yaw .035→.025 rad, goal checker và RPP stateful=false. Các tham số còn lại được đối chiếu trong config_changes.json. Không đổi tham số giữa bài chạy. Khởi động lại định vị giúp có điều kiện đầu tương đương; vẫn có ngẫu nhiên của particle filter, cảm biến và lập kế hoạch. Một cặp lượt đo chưa chứng minh độ tin cậy thống kê hoặc độ chính xác trên robot thật.

## Dữ liệu

[CSV tọa độ và sai số trước/sau](coordinate_comparison.csv), [thống kê JSON](comparison_summary.json), [đồ thị](before_after_errors.png).
[CSV lượt mới](run01/checkpoint_errors.csv), [kết quả thô lượt mới](run01/result.json), [protocol](PROTOCOL.md), [tham số runtime](runtime_parameters.json).
Pose độc lập: run01/trajectory.jsonl; scan/odom/IMU/AMCL/TF/costmap/commands: run01/rosbag; events: run01/events.jsonl; bản sao cấu hình/map/script đi kèm. Baseline giữ nguyên tại docs/speed_profile_20261030/run01/.
