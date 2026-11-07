# Claude review — Run 2 (static cruise + L1 + L2), 2026-11-03

Verdict: CHƯA PASS theo gate (static_cruise_runtime_gate.md). Run 2 KHÔNG tính là run #1/3.
Hai tiêu chí còn trượt:
1. return straight_window 1.58 s < 3 s
2. loop misses 105 > ngưỡng 85 (Run 1 là 70)

## Xác minh độc lập từ artifact
- Goal 5.29 cm, Home 5.91 cm. Clearance 12.394 / 16.939 cm (≥ baseline 12.0104 / 16.4926). Status COMPLETED.
- Sim log: predict active 0, Optimizer fail 0, Start occupied 0, Wait 0.
- Bag: /dynamic_obstacle_tracks 705 msg, 0 msg có track. /dynamic_obstacle_bodies 705 msg, 0 msg có body.
  speed limit>0: 0 frame. static_vetoed>0 ở 36 frame diag (sim 19.1–62.0) → L1 thực sự chạy và chặn.
- Guard còn sống suốt run (received 825 / processed 814 / expired 11). Traceback trong log xảy ra lúc
  SHUTDOWN (RCLError "publisher's context is invalid"), không phải crash giữa run. Mới xuất hiện ở Run 2
  (Run 1 không có): lỗi thứ tự shutdown, vô hại, nên ghi nhận.
- Speed audit: outbound pass, failures=[], straight 3.92 s. Return chỉ còn ['straight_window'], 1.58 s.
  Coverage valid, max gap .03 s.

## Loop misses
Phân bố theo sim_s: 89/105 nằm trong 40–50 s (cuối outbound + in-place turn ở POINT; Run 1 cũng dồn vào
45–55 s). Không trùng thời điểm đi qua thùng. L2 chỉ tốn chi phí khi có body (Run 2 có 0 body). L1 chạy ở
process Python riêng. → Không có bằng chứng do L1/L2 gây ra; khả năng cao là biến động tải sim. Nhưng gate
ghi 85 → vẫn là tiêu chí trượt cho đến khi user quyết định hoặc các run sau ≤ 85.

## Return straight_window: do hình học plan, không do robot
Robot chạy 0.59 m/s suốt phase steady. Plan uốn hai bướu:
- y 11.0 → 11.57 (x≈-3.5) → 11.15 (x≈-1) → 11.62 (x≈2, vòng qua thùng) → 11.0
- chord dev median 0.15–0.24 m trên gần hết quãng; chỉ đoạn x∈[5, 6.5] là thẳng (đúng chỗ có cửa sổ 1.58 s)
Cơ chế khả dĩ: SmacPlanner2D cost_travel_multiplier=4.0 (default Nav2 là 2.0) cộng global inflation
radius 2.5 / scale 3.0 kéo path về đường tâm hành lang. Start/goal (y 11.025 / 10.5) lệch tâm → path uốn.
Outbound vẫn đạt 3.92 s, nên tiêu chí không phải bất khả thi trên map này.

## Lựa chọn (user quyết, Claude không tự đổi nhãn)
A. User duyệt ngoại lệ có ghi chép cho return straight_window (bằng chứng: plan không có đoạn thẳng
   ≥ 3 s × .55 + 1.5 m ngoài x∈[5, 6.5]; robot không crawl, không vượt tốc). Vẫn cần 3 run liên tiếp với
   config không đổi cho các tiêu chí còn lại, kể cả loop misses.
B. Một trial planner đơn biến: cost_travel_multiplier 4.0 → 2.0 (CHỈ global planner). Đo lại offline
   bằng replan trên costmap đã ghi trước khi chạy sim nếu làm được. Rủi ro: path sát thùng/tường hơn
   → clearance có thể giảm dưới baseline. Nếu chọn B: đổi config → reset chuỗi 3 run.
Khuyến nghị: A nếu mục tiêu là nghiệm thu né tĩnh đúng hạn. Thử B chỉ khi user coi straight_window
chiều về là bắt buộc.
