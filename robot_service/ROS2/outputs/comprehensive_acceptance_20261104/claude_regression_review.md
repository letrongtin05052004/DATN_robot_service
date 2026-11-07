# Claude review: 3 vòng tổng hợp 4 case, hồi quy Case 1 / Case 2 (2026-11-04)

## Kết luận nghiệm thu: CHƯA ĐẠT
Case 3 (3 / 3) và Case 4 (3 / 3) PASS. Case 1 FAIL ở cả 3 vòng với hồi quy AN TOÀN (clearance 0.032 / 0.12 m; một vòng hủy
< 0.02 m). Case 2 FAIL (resume) ở cả 3 vòng. Không được báo user là "nghiệm thu toàn bộ".

## Nguyên nhân gốc về quy trình
Thay đổi critic C++ ở S2 (passingGuidanceActive / rear margin, bỏ premature clear, điều kiện path_dist || lateral_dist < 0.88)
và passing_clearance 0.80 → 0.85 được nghiệm thu cho Case 3 mà KHÔNG chạy hồi quy sim Case 1 / Case 2. Replay gate của Claude
chỉ phủ guard Python, không phủ critic C++ / YAML. Từ nay: mọi thay đổi file khóa → bộ hồi quy sim 4 case trước khi kết luận.

## Đánh giá đề xuất của Anti
1. Đưa passing_clearance về 0.80: hợp lý về hướng (Claude đã tính trước: lane 0.85 → mép robot cách tường Nam chỉ ~9 cm), nhưng
   CHƯA đủ bằng chứng là nguyên nhân duy nhất: log cả 3 vòng có "lane blocked" ở 0.80 và 0.75 nữa (passingLane đã tự thử lane
   nông hơn). Các thay đổi critic S2 có thể cũng góp phần. Đồng thời, đổi về 0.80 làm Case 3 mất hiệu lực nghiệm thu
   (3 run Case 3 chạy với 0.85) → phải chạy lại Case 3.
   → Phân tách bằng 2 run Case 1: (i) critic S2 + 0.80; (ii) critic v1.9 + 0.85. Chỉ sửa sau khi biết nguyên nhân.
2. Bật FollowingHeadway chỉ khi kịch bản là 'following': KHÔNG chấp nhận. Guard không được biết tên bài test, như vậy là làm cho
   vừa bài test.
   Thay thế có nguyên lý: quy tắc SỞ HỮU. Track đã bị YieldLatch bắt (hoặc từng có transverse > 0.16 khi ở phía trước) thuộc về
   nhánh crossing suốt vòng đời → FollowingHeadway không nhận. Va chạm với người đứng lại vẫn do costmap / imminent / MPPI lo.
   Phải qua replay gate (bag Case 2 v1.9 + bag crossing của 3 vòng tổng hợp) + Case 3 không đổi.
3. Lưu ý thêm cho Case 2: headway bật vì robot dừng ở lateral 0.48 so với người (v1.9: ~0.55–0.58). Tức là critic S2 đã đổi vị trí
   nhường đường của robot. Cần xác nhận bằng bag trước khi chỉ sửa guard.

## Thứ tự đề xuất
1. Chẩn đoán phân tách Case 1 (2 run ở trên) + phân tích bag crossing (vị trí dừng so với v1.9).
2. MỘT thay đổi mỗi lần, kèm offline gates + replay; sau đó bộ hồi quy 4 case (1 vòng) → rồi mới 3 vòng chính thức có video.
3. Nợ hồi quy tĩnh (từ v1.0) vẫn phải trả trước khi ký hợp đồng tổng.
