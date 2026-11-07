# Thay đổi bounded: static cruise chấm "tốc độ dọc theo path" thay vì vx thô (Claude, 2026-11-03)

## Chẩn đoán (dữ liệu Run 1–5, native_v2, noise, fix_A)
- Global plan khi robot ra khỏi POINT là đường THẲNG y ≈ 11.0 ở mọi lần replan; điểm đầu plan chỉ bám theo robot.
- Robot tự trôi lên y 11.5–11.6, đỉnh yaw +36..+47° ở 5/5 run có cruise. Không có cruise: native_v2 −8.8°;
  noise +29.4°; fix_A +29.3° (fix_A xoay CW mà vẫn lệch +y → có lực kéo +y không phụ thuộc chiều xoay).
- Chord ngắn hơn làm độ lệch LỚN hơn (88° với L = 0.3 m) → robot thật sự lệch khỏi plan, không phải chord đo sai.
- 77% mẫu va chạm ở 53.41 s là dải inscribed của tường Bắc (y ≈ 11.95) khi robot đã quay đầu về phía tường: là
  HẬU QUẢ, không phải nguyên nhân. Lúc 53.0 s phía trước robot không có ô cản nào.
- Đỉnh |yaw − chord30|: Run 2 47.4°, 3 47.5°, 4 52.1° (min v 0.38), 5 60.4° (crawl). Tất cả cos < 0.7 → Run 5
  chỉ là đuôi của cùng một phân phối.
- RotationShim đã bàn giao chặt (disengage 0.15 rad, 0.4 rad/s, heading ≈ −3° lúc 52.68 s).
- Cơ chế khả dĩ (CHƯA chứng minh bằng phân rã cost từng critic): cruise 200·deficit(vx) không phụ thuộc hướng.
  Softmax (temperature 0.2) chọn mẫu theo vx; wz không tương quan với cost → hướng lái giữ theo quán tính / lực
  kéo; các critic path (10 / 4 / 1.5) bị lấn át cho tới khi chạm dải tường.

## Bác bỏ
- Nới cổng cos 0.7 hoặc rút ngắn chord: chỉ che triệu chứng, và đẩy tốc độ trong lúc robot đang hướng 47° vào tường.
  Dữ liệu cho thấy chord ngắn còn tệ hơn.
- Đổi weight 200 / target .55: là sweep, vi phạm quy tắc đã chốt.

## Thay đổi (chỉ trong nhánh idle static cruise của predictive_critic.cpp)
- Tốc độ đưa vào cruiseCost = vx · cos(yaw_traj(b,i) − tiếp tuyến plan tại quãng đường đã đi của mẫu đó).
- Helper cruiseCost, target .55, weight 200, cửa sổ 1 s, cổng cruiseActive giữ nguyên. Nhánh dynamic không đổi.
- Thêm guard: yaws non-finite → bỏ cả chu kỳ. Path suy biến (mọi đoạn có độ dài 0) → bỏ cả chu kỳ.
- Hệ quả: đi thẳng theo path 0; lệch 45° 17.16; lệch 90° 200; đi ngược 800; bám cung r = 1 m: 0; giữ hướng
  trên cung: 1.02 (gần như không kéo cắt góc về phía vật cản).

## Kiểm chứng đã làm (bản sao /tmp)
- check_static_cruise_idle_fixed.py: PASS (yaw = 0, path thẳng → cost trùng thiết kế cũ).
- check_cruise_progress.py: CRUISE_PROGRESS_PASS. Mutation (source cũ, vx thô) → FAIL.
- colcon build sạch; 94/94 test.

## Lệnh cho Antigravity (từ ROS2/), C=outputs/dynamic_avoidance_20261102/implementation/cruise_progress
cp src/adam_corridor_controller/src/predictive_critic.cpp $C/before_predictive_critic.cpp
patch -p1 < $C/cruise_progress.diff
python3 outputs/dynamic_avoidance_20261102/implementation/check_static_cruise_idle_fixed.py   # PASS
python3 $C/check_cruise_progress.py $PWD                                                        # CRUISE_PROGRESS_PASS
colcon build --packages-select adam_corridor_controller && colcon test --packages-select adam_corridor_controller  # 94/94
Ghi sha256 mới của build/adam_corridor_controller/libadam_predictive_critic.so.

## Tiêu chí sim chốt TRƯỚC (Run 6, chẩn đoán, cùng kịch bản thùng đơn)
- Chiều về, 4 s sau xoay tại POINT: đỉnh |yaw − path| < 30° VÀ (y_max − y0) < 0.25 m VÀ không crawl.
- Mọi tiêu chí cũ: Goal/Home < 10 cm, clearance ≥ 10 cm (sàn), bodies 0, speed limit 0, predict active 0,
  Optimizer fail 0, Start occupied 0, chiều đi audit PASS.
- Nếu FAIL: revert đúng file từ snapshot, KHÔNG chỉnh thêm, báo lại kèm bag.
- Nếu PASS: chuỗi 3 run chính thức + 1 tổng duyệt L1.1 với sha mới, rồi cập nhật hợp đồng §2/§3.
## Rủi ro
- Cơ chế "softmax lấn át" là giả thuyết. Run 6 là phép thử bác bỏ: nếu drift vẫn > 30° thì giả thuyết sai.
- Lực kéo +y gốc (~29° khi không có cruise) chưa xác định. Thay đổi này chỉ gỡ phần khuếch đại do cruise.
- Ở chỗ path cong mạnh (vòng qua thùng), tốc độ dọc path thấp hơn vx một chút → robot có thể chậm hơn chút khi
  qua thùng. Theo dõi tốc độ trong đoạn x 1–3 m.
