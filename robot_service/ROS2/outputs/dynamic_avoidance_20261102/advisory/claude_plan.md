**Phương án sửa tối thiểu (ROS2 Nav2 + Gazebo/RViz)**

Giữ nguyên stack: SmacPlanner2D, RotationShim, MPPI, LiDAR prediction critic, smoother, CollisionMonitor. Không ép min speed 0.3, không tăng watchdog.

**A. Lỗi logic đã xác nhận, sửa ngay**

1. **`corridorAxis` đảo trục.** Suy trục từ tỷ lệ velocity nhưng không có ngưỡng speed, nên noise 0.01 m/s của vật đứng yên làm axis đảo.
   Sửa: `if (hypot(vx,vy) < 0.15) axis = robotPathAxis;`, tức fallback theo hướng path robot.
2. **`oncomingCorridor` bỏ sót vật đứng yên.** Điều kiện `along < -0.12` loại vật đứng yên, nên mất passing-side penalty.
   Sửa: `oncoming = along < -0.12 || speed < 0.15;`. Vật đứng yên trong corridor vẫn chịu passing-side penalty.
3. **Commit reuse không tái kiểm tra lane.** Mỗi cycle kiểm tra lại lane đã commit. Nếu blocked thì drop commit và chọn lại bên.
   ```cpp
   if (committed_ && laneBlocked(committedSide_)) committed_ = false;
   ```
4. **Prediction layer stale.** Khi `current_=false`, layer có thể block toàn costmap.
   Sửa: nếu data stale quá 0.5s thì clear soft prediction cost, chỉ giữ obstacle layer LiDAR thật. Không để stale data tạo thành tường.
   ```cpp
   // ponytail: timeout cố định 0.5s, chuyển thành param khi tune nhiều sensor
   ```

**B. Giả thuyết runtime, cần tái hiện trước khi sửa**

- **Opposing đứng 18.249s rồi canceled.** Có thể do guard trả `limit=0` với `risk[]` rỗng, tức dừng mà không có nguyên nhân. Thêm log lý do khi `limit=0`. Nếu `risk` rỗng mà limit vẫn 0 thì đó là bug guard: phải có risk thì mới được dừng.
- **Homing fail.** User chưa tái hiện được. Bằng chứng hiện có: Home sau remove trả SUCCEEDED. Giả thuyết: costmap còn dấu vết cũ (prediction hoặc obstacle) sau khi remove. Kiểm tra trước khi sửa, chưa đổi code.
- **Soft prediction radius 0.75, cost 120** không phải tường hard. Body radius 0.4 mới là lethal. Giữ nguyên. Nếu MPPI vẫn lách quá sát thì tăng critic weight, không tăng cost thành lethal.

**C. Tốc độ**

Steady 0.3–0.6 m/s, đoạn thẳng 0.5–0.6 m/s qua MPPI `vx_max=0.6` và PathAlign/PreferForward. Ngoại lệ (phanh, start, quay, dock) được phép dưới 0.3, không clamp. Chỉ đo và báo cáo, không ép.

**D. An toàn, giữ nguyên**

CollisionMonitor stop/slowdown polygon giữ nguyên. Dừng khi vật xuất hiện đột ngột hoặc nguy hiểm vẫn do CollisionMonitor quyết định, không do critic.

**E. Kiểm thử chủ động (Gazebo)**

Chạy theo thứ tự:

1. **Né vật tĩnh:** đặt hộp giữa corridor. Kỳ vọng robot vòng tránh, không đứng quá 2s.
2. **Người đi ngược chiều:** actor đi oncoming. Kỳ vọng chọn bên, giữ commit, đổi bên nếu lane blocked.
3. **Vật đứng yên có noise 0.01:** axis không được đảo, log axis ổn định.
4. **Xuất hiện đột ngột:** spawn vật trong stop polygon. Kỳ vọng CollisionMonitor dừng.
5. **Remove rồi Home:** xóa vật, gửi Home. Kỳ vọng SUCCEEDED, costmap sạch trong 1s.
6. **Stale prediction:** tắt topic prediction. Kỳ vọng costmap không bị block toàn bộ.

Mỗi case để lại một assert trong `test_nav_scenarios.py` (launch_testing), kiểm tra result status và thời gian đứng tối đa.

**Bỏ qua:** tune MPPI weights, adaptive timeout. Thêm khi test E fail sau khi đã sửa xong phần A.