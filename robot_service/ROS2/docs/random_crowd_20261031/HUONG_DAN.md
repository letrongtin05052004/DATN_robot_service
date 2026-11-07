# Thử nhóm người di chuyển ngẫu nhiên

Trên dashboard, dòng **Nhóm người đi bộ ngẫu nhiên**:

1. Chọn **Số người** từ1đến6, mặc định4. Bấm **Tạo nhóm người** khi ADAM đứng yên và đã kết thúc/hủy hành trình. Người xuất hiện ở các nhánh hành lang, ban đầu tạm dừng.
2. Bấm **Cho nhóm đi bộ** để tất cả bắt đầu tự chọn đích/tốc độ/thời gian dừng. Đây là lựa chọn mới ở runtime; không phải vòng lặp qua các điểm cố định. Tốc độ người trong dải0,25–0,50m/s, tăng tốc từ0.
3. Gửi ADAM tới phòng bằng nút điều hướng như trước. **Tạm dừng nhóm** chỉ dừng người, họ vẫn còn là vật cản; **Về Home/Hủy hành trình** vẫn điều khiển riêng ADAM.
4. **Đổi ngẫu nhiên** gỡ/tạo lại nhóm theo số người đang chọn và seed mới, ở trạng thái tạm dừng. Chỉ dùng khi ADAM đã dừng/kết thúc hành trình. **Gỡ nhóm** xóa đúng các model adam_dynamic_crowd_01..06, giữ Home/tòa nhà/10khối tĩnh.

Người đi trong vùng hành lang hiện tại và tránh tường/10khối tĩnh của scenario, nhường nhau/ADAM bằng dừng và tìm lại đường. A* và random generator chỉ điều khiển người. ADAM vẫn lấy scan/costmap/odom/TF; không dùng tọa độ người từ Gazebo để điều hướng robot. Robot có thể chờ hoặc tự về Home sau20giây không tiến triển như trước; không bảo đảm mọi tình huống đông người đều tới đích.

Mỗi nhóm được lưu seed, điểm xuất phát, grid và cấu hình trong thư mục dữ liệu dashboard dưới crowd_<timestamp>.json, crowd_latest.json. Lựa chọn ngẫu nhiên có thể kiểm tra lại bằng seed; tương tác và thời điểm bắt đầu cũng ảnh hưởng chuyển động. Bấm **Mở thư mục dữ liệu** để xem results.csv/results.json/events.jsonl và dữ liệu sai số mục tiêu/thực tế như trước.

Phạm vi: người hình học đơn giản theo mục tiêu ngẫu nhiên và cơ chế nhường cơ bản, chưa phải mô hình hành vi đám đông/human perception tổng quát. Vùng đi được lấy từ world hiện tại và10manifest vật tĩnh có sẵn khi tạo nhóm; chưa tự cập nhật vật tĩnh người dùng chỉnh tay trong Gazebo. Nếu thay bố trí vật tĩnh, cần cập nhật vùng đi được trước khi kiểm thử người. Chưa kiểm chứng mọi seed, mật độ hoặc tốc độ người.
