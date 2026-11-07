COMPLETED

# Báo cáo thử mô phỏng đường dài — 30/10/2026

Hoàn thành 10/10 goal Nav2. Số điểm đo có dữ liệu: 10. Đường danh nghĩa nối các đích 94.73 m; quãng đường vật lý đo theo mẫu 94.91 m.
Thời gian từ pha chạy đầu tới pha cuối 225.33 giây mô phỏng; thời gian chuyển động 189.73 s, dừng 35.60 s, trong đó đứng xoay 23.19 s. Dừng gồm cả chờ goal/quay đổi hướng tại checkpoint, không đồng nghĩa toàn bộ là ngập ngừng trước cản.
Tổng action attempt: 10; tổng recovery theo feedback: 0. Trạng thái SUCCEEDED chỉ cho biết goal đạt theo ước lượng trong map; sai số vật lý được đo độc lập bên dưới.

## Phương pháp và bố trí

Một vòng Bắc → Tây → ban công Nam → Đông → Home. 8 hộp tĩnh 40×32×60 cm, hai hộp mỗi đoạn. Hộp Bắc giữa hành lang; hộp Đông/Tây lệch phía ngoài; hộp Nam sát phía lan can để còn lối đi. Không sửa hình học hành lang/world gốc hoặc map. Dùng iuh_x03_measured.yaml và AMCL/EKF, không SLAM.
Cùng Gazebo world/model origin adam_robot trong toàn phép đo. Goal ở map hình học cùng quy ước world. Pose vật lý không đưa thành odom/TF và không dùng sửa goal; script chỉ gửi action Nav2 qua pipeline có Collision Monitor. Chờ robot đứng yên trước mỗi số đo. XYZ dùng cm; RPY dùng độ; yaw tuyệt đối hiển thị [0°,360°), Δ=thực tế−mục tiêu, yaw chênh chuẩn hóa [-180°,180°]. Z so mặt sàn 0 cm, không so độ cao spawn 5 cm.
Cấu hình không đổi giữa bài chạy; tham số thực đọc lại trong result.json, YAML và map được chụp vào thư mục dữ liệu. Một lần retry nếu action thất bại; nếu vẫn lỗi, dừng tuyến và thử về Home, không coi fallback là hoàn thành vòng.

## Sai số từng điểm

| Điểm | ΔX (cm) | ΔY (cm) | ΔZ (cm) | Lệch XY (cm) | Δyaw (°) | Lệch XY trong map (cm) | Attempt / recovery |
|---|---:|---:|---:|---:|---:|---:|---:|
| P01_North | +7.55 | -1.53 | ≈0 | 7.70 | -0.59 | 6.97 | 1 / 0 |
| P02_NW | +12.49 | -4.11 | ≈0 | 13.15 | +1.52 | 7.78 | 1 / 0 |
| P03_West | +0.60 | -7.50 | ≈0 | 7.52 | -0.09 | 6.43 | 1 / 0 |
| P04_SW | +6.68 | -8.50 | ≈0 | 10.81 | +1.74 | 3.52 | 1 / 0 |
| P05_South | -5.20 | -5.07 | ≈0 | 7.26 | -1.25 | 8.56 | 1 / 0 |
| P06_SE | -13.56 | -1.76 | ≈0 | 13.67 | +0.73 | 11.75 | 1 / 0 |
| P07_East | -0.57 | -38.86 | ≈0 | 38.86 | -1.39 | 11.55 | 1 / 0 |
| P08_NE | -5.05 | -15.62 | ≈0 | 16.41 | +2.48 | 12.22 | 1 / 0 |
| P09_HomeApproach | +12.66 | -0.92 | ≈0 | 12.70 | -0.93 | 11.04 | 1 / 0 |
| P10_Home | -2.25 | +15.59 | ≈0 | 15.75 | +2.07 | 7.24 | 1 / 0 |

Với 10 điểm: XY trung bình 14.38 cm; RMSE 16.84 cm; trung vị 12.92 cm; p95 nội suy 28.76 cm; lớn nhất 38.86 cm.
Yaw tuyệt đối trung bình 1.28°; p95 2.30°; lớn nhất 2.48°. RMSE XY=sqrt(mean(ΔX²+ΔY²)); không lấy trung bình signed để làm nhỏ sai số.
Pose map được lấy sau khi robot đứng yên và có thể thay đổi sau thời điểm goal checker vừa báo đạt. Chênh map–world gồm sai lệch định vị/chuỗi TF và timing, không tự quy hết cho controller. Dữ liệu covariance AMCL/odom và scan nằm trong rosbag để khảo sát tiếp.

## Tọa độ đích và thực tế

| Điểm | XYZ mục tiêu (cm) | XYZ thực tế (cm) | Yaw mục tiêu → thực tế (°) |
|---|---|---|---|
| P01_North | (-200.00; 1102.50; 0.00) | (-192.45; 1100.97; 0.00) | 180.00 → 179.41 |
| P02_NW | (-1103.50; 1102.50; 0.00) | (-1091.01; 1098.39; 0.00) | 180.00 → 181.52 |
| P03_West | (-1103.50; 0.00; 0.00) | (-1102.90; -7.50; 0.00) | 270.00 → 269.91 |
| P04_SW | (-1103.50; -1400.00; 0.00) | (-1096.82; -1408.50; 0.00) | 270.00 → 271.74 |
| P05_South | (0.00; -1400.00; 0.00) | (-5.20; -1405.07; 0.00) | 0.00 → 358.75 |
| P06_SE | (1103.50; -1400.00; 0.00) | (1089.94; -1401.76; 0.00) | 0.00 → 0.73 |
| P07_East | (1103.50; 0.00; 0.00) | (1102.93; -38.86; 0.00) | 90.00 → 88.61 |
| P08_NE | (1103.50; 1102.50; 0.00) | (1098.45; 1086.88; 0.00) | 90.00 → 92.48 |
| P09_HomeApproach | (800.00; 1102.50; 0.00) | (812.66; 1101.58; 0.00) | 180.00 → 179.07 |
| P10_Home | (800.00; 1050.00; 0.00) | (797.75; 1065.59; 0.00) | 180.00 → 182.07 |

## Vật cản và nhận biết

| Hộp | Đoạn | Tâm XY (cm) | Lối lớn nhất (cm) | Phát hiện LiDAR từ tâm (m) | Max tia / ô costmap | Khoảng hở footprint nhỏ nhất (cm) |
|---|---|---|---:|---:|---:|---:|
| O1: adam_small_static_test_20261030 | north | (200.0; 1102.5) | 104.0 | 6.02 | 78 / 34 | 15.13 |
| O2: adam_long_north_02 | north | (-600.0; 1102.5) | 104.0 | 9.26 | 79 / 31 | 14.29 |
| O3: adam_long_west_01 | west | (-1145.0; 500.0) | 121.5 | 6.31 | 67 / 31 | 26.08 |
| O4: adam_long_west_02 | west | (-1145.0; -700.0) | 121.5 | 12.30 | 70 / 18 | 22.79 |
| O5: adam_long_south_01 | south | (-600.0; -1445.0) | 96.5 | 5.26 | 82 / 40 | 14.40 |
| O6: adam_long_south_02 | south | (600.0; -1445.0) | 96.5 | 12.31 | 85 / 46 | 11.82 |
| O7: adam_long_east_01 | east | (1145.0; -600.0) | 121.5 | 8.19 | 65 / 36 | 28.94 |
| O8: adam_long_east_02 | east | (1145.0; 500.0) | 121.5 | 12.26 | 64 / 40 | 30.38 |

| Hộp | Thời gian trong vùng 2,5 m (s mô phỏng) | Dừng trong vùng (s) | Trong đó đứng xoay (s) |
|---|---:|---:|---:|
| O1 | 10.63 | 0.10 | 0.10 |
| O2 | 10.57 | 0.00 | 0.00 |
| O3 | 9.66 | 0.00 | 0.00 |
| O4 | 9.28 | 0.00 | 0.00 |
| O5 | 9.26 | 0.00 | 0.00 |
| O6 | 9.29 | 0.00 | 0.00 |
| O7 | 9.46 | 0.00 | 0.00 |
| O8 | 9.35 | 0.00 | 0.00 |

Khoảng hở tính polygon footprint có padding 54×52 cm và hộp, trên pose khoảng 10 Hz mô phỏng. Đây là audit hình học trên mẫu, không thay phép đo contact liên tục hoặc bảo đảm cho phần thân ngoài footprint. ROI costmap được cắt tránh hai vách cố định; match LiDAR có dung sai hình học/noise. Các khoảng phát hiện phụ thuộc FOV/che khuất; không giả định cả 8 hộp đã được biết lúc xuất phát.

## Home và kết luận dữ liệu

Home sau goal, trước hiệu chỉnh: lệch XY 15.75 cm, yaw +2.07°. So pose thực tế trước xuất phát: 15.75 cm, yaw +2.07°.
Các điểm có recovery theo feedback: không ghi nhận.
Các điểm có sai lệch yaw vật lý trên 2°: P08_NE, P10_Home.
Không đồng nhất việc hoàn thành goal với việc đã đạt độ chính xác vật lý mong muốn. Đây là một vòng mô phỏng, chưa phải thống kê độ tin cậy nhiều lần hoặc kết quả trên robot thật. Không thay cấu hình giữa bài đo để làm đẹp số liệu.

## Dữ liệu đã lưu

Rosbag ghi 302703 message; 16/17 topic đăng ký có mẫu. Topic không có mẫu: /collision_monitor_state. Không suy ra trạng thái từ việc không có mẫu. MCAP nén chunk zstd. `rosbag/metadata.yaml` là mục lục; `*.mcap` chứa dữ liệu gốc.
- `checkpoint_errors.csv`: mục tiêu/pose/sai số cm và độ ở từng điểm.
- `trajectory.jsonl`: pose vật lý và thời gian mô phỏng; `events.jsonl`: thời điểm action/measurement; `controls.jsonl`: lệnh cuối chỉ đọc.
- `result.json`, `analysis.json`: kết quả và thống kê máy đọc; `*_first_plan.json`: global plan đầu mỗi chặng.
- `map/`, các YAML: cấu hình và bản đồ đã dùng; `scenario.json` ở thư mục cha và các SDF: bố trí hộp.
- `route.png`, `checkpoint_errors.png`: hình quỹ đạo và sai số.
Xem PROTOCOL.md ở thư mục cha để tái tạo bài thử hoặc replay topic quan sát trong ROS domain riêng.

Rosbag dùng timestamp mô phỏng. Vì thế ros2 bag info có thể hiển thị mốc lịch năm 1970; ngày thực hiện bài đo là 30/10/2026, không suy ra ngày đo từ timestamp mô phỏng.

## Điểm cần ưu tiên khảo sát tiếp

Điểm sai số lớn nhất P07_East: chênh pose ước lượng map và pose vật lý khoảng 28.26 cm. Dữ liệu gợi ý sai lệch định vị/chuỗi TF đáng kể; chưa quy hết nguyên nhân cho một module. Cần đối chiếu scan, covariance, TF và các lần recovery thay vì chỉ tăng tốc hoặc nới dung sai goal.
P04 có 8 recovery theo feedback. Không tự suy ra tất cả recovery xảy ra ngay tại hộp; dữ liệu dừng quanh hộp được báo riêng theo vùng 2,5 m.
