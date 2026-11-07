# Giá trị đặt và thực tế

X/Y/Z và sai lệch dùng cm; yaw dùng độ. Δ = thực tế Gazebo sau đứng yên − giá trị đặt; Δyaw chuẩn hóa ±180°. Z mốc0 ở base_footprint trên sàn. Không dùng map/odom ước lượng làm số thực tế.

| Lượt | Đích | X đặt / thực / Δ (cm) | Y đặt / thực / Δ (cm) | Yaw đặt / thực / Δ (°) | Nav2 |
|---|---|---|---|---|---|
| dynamic_run08 | pho_truong_khoa_a | -125.00 / -125.46 / -0.46 | 1102.50 / 1104.05 / +1.55 | 90.00 / 89.71 / -0.29 | SUCCEEDED |
| dynamic_run08 | home | 800.00 / 799.09 / -0.91 | 1050.00 / 1054.65 / +4.65 | 180.00 / 178.65 / -1.35 | SUCCEEDED |
| dynamic_run09 | pho_truong_khoa_a | -125.00 / -123.13 / +1.87 | 1102.50 / 1098.40 / -4.10 | 90.00 / 89.23 / -0.77 | SUCCEEDED |
| dynamic_run09 | home | 800.00 / 805.20 / +5.20 | 1050.00 / 1051.91 / +1.91 | 180.00 / 179.08 / -0.92 | SUCCEEDED |
| dynamic_run11 | pho_truong_khoa_a | -125.00 / -118.97 / +6.03 | 1102.50 / 1107.04 / +4.54 | 90.00 / 89.15 / -0.85 | SUCCEEDED |
| dynamic_run11 | home | 800.00 / 804.09 / +4.09 | 1050.00 / 1053.74 / +3.74 | 180.00 / 179.35 / -0.65 | SUCCEEDED |
| dynamic_run12 | pho_truong_khoa_a | -125.00 / -120.58 / +4.42 | 1102.50 / 1103.53 / +1.03 | 90.00 / 89.22 / -0.78 | SUCCEEDED |
| dynamic_run12 | home | 800.00 / 800.41 / +0.41 | 1050.00 / 1055.43 / +5.43 | 180.00 / 179.14 / -0.86 | SUCCEEDED |
| dynamic_run15 | pho_truong_khoa_a | -125.00 / -119.07 / +5.93 | 1102.50 / 1102.40 / -0.10 | 90.00 / 89.67 / -0.33 | SUCCEEDED |
| dynamic_run15 | home | 800.00 / 802.05 / +2.05 | 1050.00 / 1054.36 / +4.36 | 180.00 / 179.29 / -0.71 | SUCCEEDED |
| dynamic_run16 | pho_truong_khoa_a | -125.00 / -118.85 / +6.15 | 1102.50 / 1103.01 / +0.51 | 90.00 / 89.59 / -0.41 | SUCCEEDED |
| dynamic_run16 | home | 800.00 / 798.68 / -1.32 | 1050.00 / 1054.49 / +4.49 | 180.00 / 179.54 / -0.46 | SUCCEEDED |
| static_run04 | pho_truong_khoa_a | -125.00 / -122.16 / +2.84 | 1102.50 / 1097.46 / -5.04 | 90.00 / 89.74 / -0.26 | SUCCEEDED |
| static_run04 | home | 800.00 / 800.86 / +0.86 | 1050.00 / 1053.98 / +3.98 | 180.00 / 179.71 / -0.29 | SUCCEEDED |
| static_run05 | pho_truong_khoa_a | -125.00 / -118.61 / +6.39 | 1102.50 / 1102.84 / +0.34 | 90.00 / 90.09 / +0.09 | SUCCEEDED |
| static_run05 | home | 800.00 / 801.24 / +1.24 | 1050.00 / 1055.34 / +5.34 | 180.00 / 180.23 / +0.23 | SUCCEEDED |
| crowd_run01 | pho_truong_khoa_a | -125.00 / -120.44 / +4.56 | 1102.50 / 1105.92 / +3.42 | 90.00 / 90.08 / +0.08 | SUCCEEDED |
| crowd_run01 | ptn_do_luong | 1103.50 / 1104.96 / +1.46 | 625.00 / 630.20 / +5.20 | 0.00 / 359.72 / -0.28 | SUCCEEDED |
| crowd_run01 | home | 800.00 / 802.20 / +2.20 | 1050.00 / 1057.16 / +7.16 | 180.00 / 180.08 / +0.08 | SUCCEEDED |

Lưu ý: run08–09 và run11 trở đi khác phiên định vị do các ROS nodes nền mất trước run10. Run10 không có robot action; AMCL/EKF được khởi tạo lại với Home prior cấu hình, không dùng ground truth. Không coi chênh lệch giữa hai phiên là phép A/B thuần controller. Các giá trị Z rất gần0 vẫn có trong CSV gốc.
