**Phương án hiệu chỉnh (Nav2 + Gazebo)**

Giữ stack: SmacPlanner2D, RotationShim, MPPI, LiDAR prediction critic, smoother, CollisionMonitor (approach, `time_before_collision` 1.2s). Không thêm dependency.

**A. Logic defect đã xác nhận, sửa**

1. `corridorAxis` suy trục từ velocity không có ngưỡng speed. Noise của vật đứng yên làm đảo trục. Sửa: dưới ngưỡng speed thì fallback theo trục path robot.
2. `oncomingCorridor` loại vật đứng yên, nên mất passing-side penalty. Sửa: vật dưới ngưỡng speed trong corridor vẫn được tính.
3. Commit reuse không tái kiểm tra lane. Sửa: mỗi cycle kiểm tra lane đã commit, nếu blocked thì drop commit và chọn lại bên.

**B. Giữ nguyên, không phải lỗi**

- `speed_limit=0` nghĩa là no limit. Trường hợp `risk=[]` với `limit=0` là đúng.
- Giữ body reconstruction `was_moving` cho người đã dừng nhưng vẫn còn quan sát được. Không xóa body để dễ né.
- Forecast soft TTL giữ 0.6s.
- Giữ freshness của sensor thật.
- Home hiện tại là registry (8, 10.5, π).

**C. Nguyên nhân runtime chưa chứng minh, chỉ log và tái hiện**

- **Opposing đứng 18.249s rồi canceled:** log MPPI best cost, critic breakdown, costmap footprint cost và CollisionMonitor action theo timeline. Chưa sửa.
- **Advisory stale block costmap:** là giả thuyết. Tái hiện bằng cách ngắt topic advisory, giữ nguyên LiDAR.
- **Home fail:** chưa tái hiện được. Ghi costmap snapshot trước và sau khi remove.

**D. Nghiệm thu tốc độ**

- Steady: 0.3–0.6 m/s.
- Đoạn thẳng: 0.5–0.6 m/s.
- Ngoại lệ hợp lệ, phải ghi rõ trong log: start/accel, phanh theo CollisionMonitor approach, RotationShim quay tại chỗ, goal approach/dock, slowdown khi đi qua người ở khoảng cách hẹp.
- Ngoài các ngoại lệ trên, mọi đoạn dưới 0.3 m/s đều tính là fail.

**E. Kiểm thử (unittest/gtest + Gazebo harness hiện có)**

1. **Vật tĩnh giữa corridor:** robot detour, không đứng quá 2s, tốc độ đạt chuẩn D.
2. **Person oncoming, rồi dừng giữa đường:** chứng minh robot lệch ngang chủ động trước khi person tự rời đường. Đo lateral offset của robot theo thời gian so với thời điểm person bắt đầu dịch chuyển. Offset phải bắt đầu tăng trước thời điểm đó và trong lúc person vẫn đứng trên path.
3. **Vật đứng yên có velocity noise:** axis không đảo.
4. **Lane đã commit bị chặn:** robot đổi bên.
5. **Sudden intrusion:** spawn vật ngoài quãng hãm vật lý (v²/2a cộng latency) để CollisionMonitor approach đủ thời gian dừng. Kỳ vọng dừng không va chạm. Không spawn chồng lên vùng stop.
6. **Remove vật rồi gửi Home (8, 10.5, π):** SUCCEEDED, costmap sạch.
7. **Ngắt advisory:** ghi hành vi thực tế. Chỉ sửa nếu tái hiện được block.

Mỗi case để lại một assert về result status, thời gian đứng tối đa và speed profile.

**Bỏ qua:** tune MPPI weights. Chỉ làm khi E fail sau khi sửa xong phần A.