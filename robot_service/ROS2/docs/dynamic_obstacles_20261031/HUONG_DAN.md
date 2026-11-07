> Bản hiện tại đã chuyển sang nhóm người ngẫu nhiên. Dùng nút điều khiển nhóm trên dashboard; xem [hướng dẫn mới](../random_crowd_20261031/HUONG_DAN.md). Nội dung bên dưới dành cho bài thử một người theo tuyến cũ.

# Điều khiển người đi bộ trên dashboard

Bản hiện tại đã có người 3D đơn giản và nút điều khiển trực tiếp. Dashboard đang mở trong domain74 / partition adam_manual_validation_20261031; không mở thêm phiên Gazebo/Nav2 trùng domain.

1. Bấm **Cho người đi bộ**: người áo xanh chạy theo vòng lặp ngang hành lang Bắc, X=5,75m, Y=11,95↔10,10m, khoảng0,394m/s.
2. Nút đổi thành **Tạm dừng người** khi có xác nhận mới từ Gazebo. Bấm để dừng vị trí và hoạt họa; người vẫn còn là vật cản.
3. **Gỡ người** chỉ xóa model người. Khi không có model, nút chính là **Thêm người đi bộ**; tạo lại ở trạng thái tạm dừng, yêu cầu ADAM đứng yên và xa lộ trình.
4. Chọn **Phó trưởng khoa A – X03.02A** để thử tuyến đi ngang vị trí người. Về Home/Hủy hành trình và ghi dữ liệu sai số tiếp tục như trước.

Mô hình người đi theo kịch bản, chưa tự tránh ADAM. Lượt Nav2 người cắt ngang đã đạt; chưa xác nhận mọi pha vòng lặp. Dữ liệu/ảnh/hạn chế: ../pedestrian_dashboard_20261031/REPORT.md.

Lệnh CLI vẫn hỗ trợ (không cần dùng nếu đã có dashboard):

```bash
/home/tinle/DATN/robot_service/ROS2/scripts/run_dynamic_obstacle_demo.sh resume --run
/home/tinle/DATN/robot_service/ROS2/scripts/run_dynamic_obstacle_demo.sh pause --run
/home/tinle/DATN/robot_service/ROS2/scripts/run_dynamic_obstacle_demo.sh remove --run
/home/tinle/DATN/robot_service/ROS2/scripts/run_dynamic_obstacle_demo.sh spawn --case crossing --loop --paused --run
```

Spawn mặc định tạo người; thêm --shape proxy để tái lập vật trụ legacy. REPORT.md ở thư mục dynamic_obstacles là báo cáo lịch sử ba ca của profile trụ; không gộp kết quả đó vào kiểm chứng profile người. Bộ test tự động test_dynamic_navigation.py thêm --person để thử profile người; đóng dashboard trước, gỡ demo, xuất dữ liệu sang thư mục mới và không mở Nav2/Gazebo trùng phiên.
