# Technical Context Brief — P07
- Yêu cầu: |ΔX| < 15 cm và |ΔY| < 15 cm ở P07 (11.035,0), giữ tốc độ thẳng .50-.60 m/s, giữ hình học/map/hộp.
- P07 baseline tốc độ .6: ΔX −.57 cm; ΔY −38.86 cm. Dữ liệu /amcl_pose cùng timestamp gần điểm dừng: sai số định vị Y +29.30 cm, variance Y .2689 m². EKF odom căn theo pose đầu (audit offline) sai số Y +1.56 cm. Nhiễu AMCL mặc định alpha1..4=.2 lớn so với sai số odom/IMU mô phỏng đã đo.
- Luồng: IMU+wheel -> EKF odom/base; scan+map+odom -> AMCL map/odom; Nav2 RPP/corridor -> smoother -> collision_monitor -> Gazebo. Một publisher cho mỗi cặp TF; không SLAM.
- Sửa tối thiểu: điều chỉnh alpha mô hình chuyển động riêng cho mô phỏng EKF; dung sai XY .04 m tạo phần dự phòng cho định vị, stateful=false để kiểm tra lại XY khi xoay mục tiêu; yaw .025 rad. Không thay tọa độ P07/không cộng bù 38 cm.
- Kiểm tra: lặp 3 vòng cùng tuyến, 8 hộp, đo pose khi đứng yên. P07 mỗi vòng phải có abs(dx)<15 và abs(dy)<15. Ground truth chỉ audit; không dùng làm feedback điều khiển.
- Nguồn API Nav2 Jazzy: https://api.nav2.org/nav2-jazzy/html/differential__motion__model_8cpp_source.html . Các alpha điều khiển phương sai lấy mẫu chuyển động, AMCL không đọc covariance EKF để tự suy alpha.
- Agent chính thiết kế và triển khai theo phân công người dùng trước đó.

## Protocol cập nhật
Một vòng đủ 10 điểm để tái hiện độ trôi tích lũy; sau đó về SE và tiếp cận P07 từ hướng Nam thêm hai lần, cuối cùng khép về Home. Tổng 17 đích; 3 phép đo P07. Tham số không đổi giữa bài đo. Script kiểm tra độc lập |ΔX|<15 và |ΔY|<15 tại cả ba lượt; nếu không đạt thì báo CHANGES_REQUIRED, giữ nguyên dữ liệu thất bại và chỉ thử về Home, không chỉnh goal bằng ground truth.
