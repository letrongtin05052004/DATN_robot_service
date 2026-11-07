PASS

# P07: kiểm soát sai số từng trục — 30/10/2026

Tiêu chí người dùng: **|ΔX| < 15 cm và |ΔY| < 15 cm**, không thay bằng ngưỡng khoảng cách XY. Δ=thực tế−mục tiêu. Đích cố định (1103,50; 0,00; 0,00) cm, yaw 90°. Pose thực tế là model origin adam_robot trong Gazebo world, mục tiêu map hình học căn cùng world. Đo sau khi đứng yên.

Trước sửa: ΔX=-0.57 cm, ΔY=-38.86 cm. Sau sửa:

| Lượt | X mục tiêu (cm) | Y mục tiêu (cm) | X thực tế (cm) | Y thực tế (cm) | ΔX (cm) | ΔY (cm) | Kết quả |
|---|---:|---:|---:|---:|---:|---:|---|
| 1 | 1103.50 | 0.00 | 1103.73 | -0.74 | +0.23 | -0.74 | PASS |
| 2 | 1103.50 | 0.00 | 1103.31 | 0.45 | -0.19 | +0.45 | PASS |
| 3 | 1103.50 | 0.00 | 1102.10 | 3.78 | -1.40 | +3.78 | PASS |

## Thay đổi và bằng chứng

Baseline đối chiếu /amcl_pose theo timestamp scan với pose vật lý nội suy: tại P07 sai lệch định vị Y khoảng +29,30 cm, covariance Y .2689 m². Odometry EKF căn theo mẫu đầu để audit lệch Y khoảng +1,56 cm ở mẫu gần P07; sai số XY lớn nhất trên toàn lượt cũ khoảng 3,99 cm. Xem baseline_diagnosis.json; đây là phân tích offline, không đưa Gazebo vào điều khiển.
Giảm alpha1..4 AMCL từ .2 xuống .001 riêng cho cấu hình mô phỏng wheel/IMU đã đo. Dung sai dừng XY .10 → .04 m, yaw .035 → .025 rad; goal checker và RPP stateful=false để kiểm tra lại XY khi xoay đích. Giữ nguyên tốc độ đường thẳng tối đa .60 m/s, world/map/8 hộp và mọi tọa độ mục tiêu. Không cộng bù theo lỗi cũ, không teleport, không reset pose theo Gazebo trong quá trình chạy.
Công thức nhiễu lấy mẫu chuyển động được đối chiếu [Nav2 Jazzy](https://api.nav2.org/nav2-jazzy/html/differential__motion__model_8cpp_source.html). Việc RPP kiểm tra lại XY đối chiếu [mã RPP Jazzy](https://api.nav2.org/nav2-jazzy/html/regulated__pure__pursuit__controller_8cpp_source.html). Không áp dụng các alpha này cho phần cứng khi chưa đo nhiễu riêng.

## Kiểm tra

Trạng thái bài đo: COMPLETED; hoàn thành 17/17 đích. Tuyến 179.44 m, 468.54 giây mô phỏng. Một vòng đủ Bắc→Tây→Nam→Đông→Home, sau đó hai lần SE→P07, cuối cùng về Home. Tham số giữ nguyên toàn bài. Ground truth chỉ ghi/audit/đánh giá, không tạo feedback dẫn đường. Script tự báo CHANGES_REQUIRED nếu bất kỳ phép đo P07 nào vượt giới hạn; không suy từ SUCCEEDED của Nav2 sang PASS vật lý.
Tổng recovery 0; lệnh vận tốc cực đại đã đo 0.60 m/s; sai số XY trung bình trên 17 đích 4.01 cm.
Build/CTest adam_bringup PASS; syntax script thử PASS; runtime_parameters.json xác nhận giá trị thực. Giới hạn áp dụng kết quả đã đo của ba lần trong mô phỏng này, chưa chứng minh mọi điều kiện hoặc robot thật.

Robot đã dừng tại Home: ΔX=-1.58 cm; ΔY=+7.12 cm; Δyaw=-0.09°. Không hiệu chỉnh sau phép đo.

## Dữ liệu

[So sánh P07 CSV](p07_comparison.csv), [kết quả tiêu chí JSON](accuracy_result.json), [đồ thị sai số](p07_accuracy.png).
[Mọi đích và tọa độ thực tế CSV](run01/checkpoint_errors.csv), [kết quả gốc](run01/result.json), [context](CONTEXT.md), [tham số runtime](runtime_parameters.json).
Dữ liệu gốc: run01/rosbag (scan/TF/odom/AMCL/IMU/costmap/cmd_vel), run01/trajectory.jsonl (pose Gazebo/time), run01/events.jsonl, run01/controls.jsonl. Baseline cũ giữ tại docs/speed_profile_20261030/run01/.
