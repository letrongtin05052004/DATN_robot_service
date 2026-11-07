COMPLETED — đã né hộp tĩnh ở cả hai lượt và về Home

# Kiểm chứng ngày 30/10/2026

Tạo hộp tĩnh có visual và collision, tên adam_small_static_test_20261030. Kích thước XYZ=(40;32;60) cm, tâm world=(200;1102,5;30) cm, đáy ở mặt sàn. Hành lang Bắc rộng 240 cm, khoảng trống mỗi bên hộp 104 cm. World service trả data:true khi tạo; model vẫn tồn tại lúc kết thúc ở (2;11,025;0,3) m. Hộp được giữ lại trong phiên Gazebo; SDF riêng ở obstacle.sdf, không ghi đè world gốc hoặc map.

## Mục tiêu và số đo sau khi đứng yên

P=(-500;1102,5;0) cm, yaw=180°. Home=(800;1050;0) cm, yaw=180°. Đo độc lập từ Gazebo world/model origin, cùng frame trong toàn bài. Không dùng pose Gazebo điều chỉnh goal, không teleport, không phát TF/odom/Twist. Goal Nav2 cố định trong map hình học đã cùng quy ước world.

| Pose vật lý | X (cm) | Y (cm) | Z (cm) | Yaw [0°,360°) |
|---|---:|---:|---:|---:|
| Xuất phát | 802.854 | 1061.697 | -0.000000210 | 180.642 |
| Tới P | -489.237 | 1102.017 | -0.000000210 | 179.099 |
| Về Home | 795.110 | 1060.894 | -0.000000210 | 181.768 |

| Sai số so mốc | ΔX (cm) | ΔY (cm) | ΔZ (cm) | Khoảng cách XY (cm) | Δyaw (°) |
|---|---:|---:|---:|---:|---:|
| P mục tiêu | +10.763 | -0.483 | ≈0 | 10.774 | -0.901 |
| Home mục tiêu | -4.890 | +10.894 | ≈0 | 11.942 | +1.768 |
| Pose xuất phát thực tế | -7.744 | -0.802 | ≈0 | 7.785 | +1.126 |

Δ=thực tế−mốc; khoảng cách XY=sqrt(ΔX²+ΔY²); góc chuẩn hóa về [-180°,180°]. Z vật lý khoảng −2,1×10⁻⁷ cm, xem ≈0; không so với độ cao spawn 5 cm. Roll/pitch đầy đủ lưu trong result.json. Sai số Nav2 trong map và sai số vật lý không đồng nhất khi định vị có sai lệch; không căn chỉnh ground truth trước khi chốt số đo.

## Chứng cứ nhận biết và né hộp

Trước khi phát goal: LiDAR có tối đa 5 tia trúng vùng hộp, tổng 115 lần khớp tia; global costmap có 6 ô lethal trong ROI quanh hộp (ROI không chứa hai vách hành lang). Script chỉ cho di chuyển khi cả LiDAR và global costmap nhận biết hộp.

Cả hai goal NavigateToPose thành công, dùng replanning online. Đường robot thực tế lệch xuống phía Y nhỏ hơn để đi vòng hộp, sau đó trở lại hành lang và hoàn thành goal.

| Lượt | Khoảng hở nhỏ nhất theo mẫu | Y trung bình khi ngang hộp | Số mẫu ngang hộp |
|---|---:|---:|---:|
| Đi P | 19.460 cm | 1038.531 cm | 21 |
| Về Home | 19.201 cm | 1039.663 cm | 21 |

Khoảng hở là khoảng cách polygon giữa hộp 40×32 cm và footprint robot 54×52 cm có padding, quay theo yaw vật lý. Dữ liệu lấy xấp xỉ mỗi 0,1 giây mô phỏng; đây là audit hình học trên mẫu, không phải phép đo contact liên tục hay bảo đảm cho phần thân ngoài footprint. Không ghi nhận hai polygon giao nhau trong các mẫu của cả hai lượt. Kiểm tra hiện diện model cuối xác nhận hộp không bị xóa trước khi hoàn tất.

## Kiểm tra và dữ liệu

- Python syntax đạt cho test_small_static_obstacle.py và obstacle_audit.py. Kiểm tra polygon rời nhau, giao nhau và footprint quay đạt.
- Không đổi profile Nav2, không tắt kiểm tra va chạm. Planner/controller → velocity smoother → collision monitor → Gazebo DiffDrive; nguồn cmd_vel được kiểm tra là collision_monitor.
- Không chạy SLAM, không sửa map; live costmap nhận vật cản từ LiDAR. ROS_DOMAIN_ID=74, GZ_PARTITION=adam_centered_nvidia_20261030.
- result.json: mốc xuất phát, pose đích, sai số, audit cảm biến/costmap và khoảng hở. result_trajectory.json: pose vật lý theo thời gian. session.log: action và số đo; spawn_result.txt: kết quả tạo hộp.
- avoidance_plot.png: tuyến thực tế và vùng né phóng to.
