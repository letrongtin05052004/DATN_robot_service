# Claude review: Case 2, Diagnostic Run 2 (v1.2), 2026-11-03

Verdict: PASS (chẩn đoán). DUYỆT bắt đầu chuỗi 3 run liên tiếp, với điều kiện C1–C3 hoàn tất TRƯỚC run chính thức đầu tiên.

## Kiểm chứng độc lập
- verdict: script PASS, avoidance_pass, crossing_yield pass (entry 11.595 / clear 14.678 / resume 16.747,
  recovery 2.069 s; yield_interval brake 11.3 → 16.747), clearance 0.2597, contact 0, speed_pass (failures [],
  straight 18.6 s), Goal 6.48 cm, Home 4.31 cm, hash 9/9.
- launch.log: ack timeout 0, Running wait 0, Optimizer fail 0, Start occupied 0. Loop misses 19.
  → Thay đổi v1.2 (server_timeout 200 ms) có hiệu lực như dự kiến.
- criteria.json / run_crossing_test.py: hash không đổi so với claude_pre_run2_hashes.txt (46bb151b… / 6c53147c…).
- Ground truth chặng Home có trong sessions/*/trajectory.jsonl (284 mẫu RUNNING, y 10.514–11.093): không áp sát tường.

## Điều kiện trước run chính thức đầu tiên
C1. Bỏ dung sai clearance 0.245 (run_crossing_test.py dòng 252 và criteria.json → ngưỡng 0.25 đúng nghĩa), hoặc user
    duyệt dung sai một cách tường minh. Sau đó ghi hash mới của runner + criteria và KHÓA cho cả chuỗi.
C2. Runner báo cáo audit chặng Home từ sessions/*/trajectory.jsonl: y_min / y_max (khoảng cách tới tường) và số dòng
    "Start occupied" của toàn run.
C3. Báo cáo cuối liệt kê MỌI run theo thời gian. Run nào FAIL hoặc hủy thì chuỗi đếm lại từ đầu.

## Rủi ro ghi nhận
- Biên clearance hẹp: 0.2597 (chỉ 9.7 mm trên ngưỡng); Run 1 là 0.2678. Một run trong chuỗi có thể rơi xuống < 0.25.
  Nếu vậy: FAIL, không cứu bằng dung sai.
- Hợp đồng v1.2 vẫn thiếu hồi quy tĩnh (§8) cho cả thay đổi v1.1 và v1.2: gate offline + 1 run chính thức thùng đơn
  + tổng duyệt L1.1. Có thể chạy sau chuỗi Case 2, nhưng PHẢI xong trước khi đóng v1.2 / báo cáo nghiệm thu tổng.
