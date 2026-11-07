COMPLETED

# Báo cáo thử mô phỏng đường dài — 30/10/2026

Hoàn thành 10/10 goal Nav2. Số điểm đo có dữ liệu: 10. Đường danh nghĩa nối các đích 94.73 m; quãng đường vật lý đo theo mẫu 95.04 m.
Thời gian từ pha chạy đầu tới pha cuối 460.39 giây mô phỏng; thời gian chuyển động 407.14 s, dừng 53.25 s, trong đó đứng xoay 35.99 s. Dừng gồm cả chờ goal/quay đổi hướng tại checkpoint, không đồng nghĩa toàn bộ là ngập ngừng trước cản.
Tổng action attempt: 11; tổng recovery theo feedback: 8. Trạng thái SUCCEEDED chỉ cho biết goal đạt theo ước lượng trong map; sai số vật lý được đo độc lập bên dưới.

## Phương pháp và bố trí

Một vòng Bắc → Tây → ban công Nam → Đông → Home. 8 hộp tĩnh 40×32×60 cm, hai hộp mỗi đoạn. Hộp Bắc giữa hành lang; hộp Đông/Tây lệch phía ngoài; hộp Nam sát phía lan can để còn lối đi. Không sửa hình học hành lang/world gốc hoặc map. Dùng iuh_x03_measured.yaml và AMCL/EKF, không SLAM.
Cùng Gazebo world/model origin adam_robot trong toàn phép đo. Goal ở map hình học cùng quy ước world. Pose vật lý không đưa thành odom/TF và không dùng sửa goal; script chỉ gửi action Nav2 qua pipeline có Collision Monitor. Chờ robot đứng yên trước mỗi số đo. XYZ dùng cm; RPY dùng độ; yaw tuyệt đối hiển thị [0°,360°), Δ=thực tế−mục tiêu, yaw chênh chuẩn hóa [-180°,180°]. Z so mặt sàn 0 cm, không so độ cao spawn 5 cm.
Cấu hình không đổi giữa bài chạy; tham số thực đọc lại trong result.json, YAML và map được chụp vào thư mục dữ liệu. Một lần retry nếu action thất bại; nếu vẫn lỗi, dừng tuyến và thử về Home, không coi fallback là hoàn thành vòng.

## Sai số từng điểm

| Điểm | ΔX (cm) | ΔY (cm) | ΔZ (cm) | Lệch XY (cm) | Δyaw (°) | Lệch XY trong map (cm) | Attempt / recovery |
|---|---:|---:|---:|---:|---:|---:|---:|
| P01_North | +10.23 | -1.39 | ≈0 | 10.33 | -0.70 | 7.80 | 1 / 0 |
| P02_NW | +14.38 | -5.95 | ≈0 | 15.57 | +0.01 | 8.62 | 2 / 0 |
| P03_West | +0.57 | +14.23 | ≈0 | 14.24 | -0.50 | 9.69 | 1 / 0 |
| P04_SW | +1.85 | -13.50 | ≈0 | 13.63 | +5.70 | 14.05 | 1 / 8 |
| P05_South | +39.64 | -4.33 | ≈0 | 39.87 | -1.42 | 8.48 | 1 / 0 |
| P06_SE | -14.60 | -2.21 | ≈0 | 14.77 | +2.05 | 13.18 | 1 / 0 |
| P07_East | -1.18 | -7.04 | ≈0 | 7.14 | +0.28 | 13.32 | 1 / 0 |
| P08_NE | -6.81 | -15.04 | ≈0 | 16.51 | +2.27 | 13.03 | 1 / 0 |
| P09_HomeApproach | +11.39 | -0.91 | ≈0 | 11.43 | -1.84 | 11.83 | 1 / 0 |
| P10_Home | +2.67 | +14.02 | ≈0 | 14.27 | +1.44 | 8.43 | 1 / 0 |

Với 10 điểm: XY trung bình 15.77 cm; RMSE 17.90 cm; trung vị 14.26 cm; p95 nội suy 29.36 cm; lớn nhất 39.87 cm.
Yaw tuyệt đối trung bình 1.62°; p95 4.16°; lớn nhất 5.70°. RMSE XY=sqrt(mean(ΔX²+ΔY²)); không lấy trung bình signed để làm nhỏ sai số.
Pose map được lấy sau khi robot đứng yên và có thể thay đổi sau thời điểm goal checker vừa báo đạt. Chênh map–world gồm sai lệch định vị/chuỗi TF và timing, không tự quy hết cho controller. Dữ liệu covariance AMCL/odom và scan nằm trong rosbag để khảo sát tiếp.

## Tọa độ đích và thực tế

| Điểm | XYZ mục tiêu (cm) | XYZ thực tế (cm) | Yaw mục tiêu → thực tế (°) |
|---|---|---|---|
| P01_North | (-200.00; 1102.50; 0.00) | (-189.77; 1101.11; 0.00) | 180.00 → 179.30 |
| P02_NW | (-1103.50; 1102.50; 0.00) | (-1089.12; 1096.55; 0.00) | 180.00 → 180.01 |
| P03_West | (-1103.50; 0.00; 0.00) | (-1102.93; 14.23; 0.00) | 270.00 → 269.50 |
| P04_SW | (-1103.50; -1400.00; 0.00) | (-1101.65; -1413.50; 0.00) | 270.00 → 275.70 |
| P05_South | (0.00; -1400.00; 0.00) | (39.64; -1404.33; 0.00) | 0.00 → 358.58 |
| P06_SE | (1103.50; -1400.00; 0.00) | (1088.90; -1402.21; 0.00) | 0.00 → 2.05 |
| P07_East | (1103.50; 0.00; 0.00) | (1102.32; -7.04; 0.00) | 90.00 → 90.28 |
| P08_NE | (1103.50; 1102.50; 0.00) | (1096.69; 1087.46; 0.00) | 90.00 → 92.27 |
| P09_HomeApproach | (800.00; 1102.50; 0.00) | (811.39; 1101.59; 0.00) | 180.00 → 178.16 |
| P10_Home | (800.00; 1050.00; 0.00) | (802.67; 1064.02; 0.00) | 180.00 → 181.44 |

## Vật cản và nhận biết

| Hộp | Đoạn | Tâm XY (cm) | Lối lớn nhất (cm) | Phát hiện LiDAR từ tâm (m) | Max tia / ô costmap | Khoảng hở footprint nhỏ nhất (cm) |
|---|---|---|---:|---:|---:|---:|
| O1: adam_small_static_test_20261030 | north | (200.0; 1102.5) | 104.0 | 5.95 | 76 / 31 | 17.22 |
| O2: adam_long_north_02 | north | (-600.0; 1102.5) | 104.0 | 9.23 | 70 / 24 | 22.91 |
| O3: adam_long_west_01 | west | (-1145.0; 500.0) | 121.5 | 6.28 | 67 / 41 | 26.73 |
| O4: adam_long_west_02 | west | (-1145.0; -700.0) | 121.5 | 12.32 | 68 / 30 | 24.93 |
| O5: adam_long_south_01 | south | (-600.0; -1445.0) | 96.5 | 5.26 | 83 / 39 | 12.74 |
| O6: adam_long_south_02 | south | (600.0; -1445.0) | 96.5 | 12.31 | 83 / 21 | 13.03 |
| O7: adam_long_east_01 | east | (1145.0; -600.0) | 121.5 | 8.18 | 63 / 32 | 31.81 |
| O8: adam_long_east_02 | east | (1145.0; 500.0) | 121.5 | 12.30 | 62 / 38 | 32.37 |

| Hộp | Thời gian trong vùng 2,5 m (s mô phỏng) | Dừng trong vùng (s) | Trong đó đứng xoay (s) |
|---|---:|---:|---:|
| O1 | 21.42 | 0.00 | 0.00 |
| O2 | 23.33 | 1.46 | 0.63 |
| O3 | 19.85 | 0.00 | 0.00 |
| O4 | 19.81 | 0.00 | 0.00 |
| O5 | 19.89 | 0.00 | 0.00 |
| O6 | 19.68 | 0.00 | 0.00 |
| O7 | 19.77 | 0.00 | 0.00 |
| O8 | 19.87 | 0.00 | 0.00 |

Khoảng hở tính polygon footprint có padding 54×52 cm và hộp, trên pose khoảng 10 Hz mô phỏng. Đây là audit hình học trên mẫu, không thay phép đo contact liên tục hoặc bảo đảm cho phần thân ngoài footprint. ROI costmap được cắt tránh hai vách cố định; match LiDAR có dung sai hình học/noise. Các khoảng phát hiện phụ thuộc FOV/che khuất; không giả định cả 8 hộp đã được biết lúc xuất phát.

## Home và kết luận dữ liệu

Home sau goal, trước hiệu chỉnh: lệch XY 14.27 cm, yaw +1.44°. So pose thực tế trước xuất phát: 9.83 cm, yaw +1.97°.
Các điểm có recovery theo feedback: P04_SW.
Các điểm có sai lệch yaw vật lý trên 2°: P04_SW, P06_SE, P08_NE.
Không đồng nhất việc hoàn thành goal với việc đã đạt độ chính xác vật lý mong muốn. Đây là một vòng mô phỏng, chưa phải thống kê độ tin cậy nhiều lần hoặc kết quả trên robot thật. Không thay cấu hình giữa bài đo để làm đẹp số liệu.

## Dữ liệu đã lưu

Rosbag ghi 625719 message; 16/17 topic đăng ký có mẫu. Topic không có mẫu: /collision_monitor_state. Không suy ra trạng thái từ việc không có mẫu. MCAP nén chunk zstd. `rosbag/metadata.yaml` là mục lục; `*.mcap` chứa dữ liệu gốc.
- `checkpoint_errors.csv`: mục tiêu/pose/sai số cm và độ ở từng điểm.
- `trajectory.jsonl`: pose vật lý và thời gian mô phỏng; `events.jsonl`: thời điểm action/measurement; `controls.jsonl`: lệnh cuối chỉ đọc.
- `result.json`, `analysis.json`: kết quả và thống kê máy đọc; `*_first_plan.json`: global plan đầu mỗi chặng.
- `map/`, các YAML: cấu hình và bản đồ đã dùng; `scenario.json` ở thư mục cha và các SDF: bố trí hộp.
- `route.png`, `checkpoint_errors.png`: hình quỹ đạo và sai số.
Xem PROTOCOL.md ở thư mục cha để tái tạo bài thử hoặc replay topic quan sát trong ROS domain riêng.

Rosbag dùng timestamp mô phỏng. Vì thế ros2 bag info có thể hiển thị mốc lịch năm 1970; ngày thực hiện bài đo là 30/10/2026, không suy ra ngày đo từ timestamp mô phỏng.

## Điểm cần ưu tiên khảo sát tiếp

Điểm sai số lớn nhất P05_South: chênh pose ước lượng map và pose vật lý khoảng 48.35 cm. Dữ liệu gợi ý sai lệch định vị/chuỗi TF đáng kể; chưa quy hết nguyên nhân cho một module. Cần đối chiếu scan, covariance, TF và các lần recovery thay vì chỉ tăng tốc hoặc nới dung sai goal.
P04 có 8 recovery theo feedback. Không tự suy ra tất cả recovery xảy ra ngay tại hộp; dữ liệu dừng quanh hộp được báo riêng theo vùng 2,5 m.
