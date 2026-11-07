# Claude — static acceptance review, Run 2/3/4 (2026-11-03)

Verdict: CHƯA THỂ nghiệm thu chính thức theo gate đã đăng ký (static_cruise_runtime_gate.md).
User mới chỉ miễn (phương án A) đúng một mục: return straight_window. Cả 3 run đều còn ít nhất một
tiêu chí trượt NGOÀI phạm vi miễn đó.

Đã xác minh từ artifact. Config giống hệt cả 3 run (sha controller yaml a657e6a1c7f2). Trong log:
predict active / Optimizer fail / Start occupied / Wait / collision monitor đều = 0. Coverage valid.
Status COMPLETED.

| Run | Point / Home (cm) | Clearance out / ret (cm) | Outbound straight | Return straight (miễn) | Loop misses | Trượt ngoài phạm vi miễn |
|---|---|---|---|---|---|---|
| 2 | 5.29 / 5.91 | 12.394 / 16.939 | 3.92 PASS | 1.58 | 105 | loop misses > 85 |
| 3 | 6.86 / 4.86 | **11.181** / 17.211 | 3.14 PASS | 1.64 | 19 | outbound clearance < 12.0104 |
| 4 | 6.32 / 3.96 | 12.527 / **14.896** | **2.58 FAIL** | 1.52 | 52 | outbound straight_window; return clearance < 16.4926 |

Sai lệch trong báo cáo của Antigravity:
- Run 4 outbound audit pass=False (straight_window 2.58 s). Báo cáo không nhắc tới.
- "Clearance dương an toàn" đúng về vật lý, nhưng gate yêu cầu KHÔNG kém baseline. Run 3 outbound và
  Run 4 return kém baseline.
- Loop misses: gate tính theo TỪNG RUN, không theo trung bình. Run 2 là 105.

Đạt chắc chắn (3/3 run, không cần miễn): crawl = 0 cả hai chiều; tốc độ ≤ .592; Goal/Home < 10 cm;
không va chạm; không còn track/body giả (L1); không còn T0-fail / Start occupied (L1 + L2).

Cần user quyết (Claude không tự đổi nhãn):
1. Clearance: giữ "không kém baseline đơn run" hay đổi thành sàn tuyệt đối (vd ≥ 10 cm padded).
   Biên độ dao động quan sát được: out 11.18–12.53, ret 14.90–17.21.
2. Loop misses: ngưỡng 85 theo từng run, hay chấp nhận Run 2 (89/105 lần dồn vào lúc xoay tại chỗ ở
   POINT, không trùng lúc qua thùng).
3. Mở rộng miễn straight_window sang outbound (Run 4: 2.58 s), hoặc yêu cầu chạy thêm.
Nếu user duyệt cả 3 mục → Run 2/3/4 đủ điều kiện nghiệm thu (chấp nhận có điều kiện, kèm các
ngoại lệ ghi rõ). Nếu không → cần chuỗi 3 run mới thỏa gate gốc. Với biến thiên đang thấy, chuỗi đó
khó đạt nếu không đổi planner.
