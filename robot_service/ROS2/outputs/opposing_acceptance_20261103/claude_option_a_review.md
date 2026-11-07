# Claude đánh giá phương án A (tăng passing_clearance 0.8 → 0.85/0.88), 2026-11-03

## Kết luận: KHÔNG khuyến nghị dạng hiện tại
1. Tính toán khoảng hở tới tường sai. Mặt tường Nam y = 9.825 (SDF wall_mid_north; map edge 9.85). Footprint có
   padding: nửa bề rộng 0.26. Người đi giữa hành lang (y 11.025) → khoảng tới tường 1.20 m.
   Khoảng hở = 1.20 − lane − 0.26: lane 0.80 → 14 cm; 0.85 → 9 cm (< sàn 10 cm của hợp đồng); 0.88 → 6 cm.
   Lane tối đa còn giữ sàn 10 cm là 0.84, với biên 0.
2. Robot đã gần như đi đúng lane: độ lệch ngang thật lúc gặp người là 0.72–0.79 m (trajectory.csv). Phanh gấp
   KHÔNG do robot lách hẹp. Guard tính closest 0.635 m trong khi khoảng cách ngang thật ~0.75 m.
3. Nguyên nhân: sai số ước lượng của guard. Ground truth từ motion_opposing_fixture: tâm track lệch về phía cảm
   biến 0.056 m khi người ở < 1.5 m; sai số vận tốc ngang p90 0.087 m/s (với own_t ~1 s → ~9 cm sai lệch own_miss).
   Rule imminent_close_body (distance < 0.80 AND own_t < 1.5 AND own_miss < 0.55) vì vậy kích hoạt nhầm ở sát ngưỡng.
4. Tăng lane thêm +4–5 cm (giới hạn vật lý của sàn 10 cm) không vượt được sai số ~0.15–0.2 m → không đảm bảo hết
   phanh. Đồng thời phạm sàn tường. Mục tiêu "lách rộng hơn 6–10 cm" là không khả thi trong hành lang này nếu giữ
   sàn 10 cm (khi người đi giữa hành lang).

## Có cần chạm C++ không
Không, với cả hai hướng. passing_clearance là param YAML, đi vào lane probe / deficit / overshoot / heading
trong predictive_critic. Rule phanh nằm ở scripts/dynamic_speed_guard.py (Python), hàm risk_limit.

## Đề xuất cho user quyết lại
- A1 (đúng chữ của phương án A): passing_clearance 0.84. +4 cm, khoảng hở tường đúng 10 cm, có thể vẫn phanh.
  Rẻ nhưng yếu.
- A2 (khuyến nghị, sửa đúng chỗ): làm rule imminent_close_body bền với nhiễu ước lượng. Ví dụ: own_miss tính
  từ vận tốc đã lọc / chiếu lên trục hành lang khi vận tốc ngang nhỏ, HOẶC yêu cầu điều kiện giữ ≥ 2 frame liên
  tiếp. Phải replay để chứng minh: motion_crossing vẫn phanh đúng lúc (không làm mất phanh thật), motion_opposing
  và Run 1 không còn phanh nhầm. Thiết kế cụ thể sẽ đưa ra sau khi user chọn A2.

## Hash / hợp đồng (áp dụng cho A1 hoặc A2)
- Bất kỳ thay đổi nào ở 9 file §2 (YAML hoặc guard) đều làm hợp đồng tĩnh mất hiệu lực. Cách làm: ra phiên bản
  v1.1 của hợp đồng, giữ nguyên bản v1.0 làm lịch sử, ghi sha mới + diff + lý do.
- Hồi quy tĩnh bắt buộc (theo §8): gate offline (L11 unit / replay, 146, colcon 94/94, idle harness)
  + 1 run chính thức thùng đơn + tổng duyệt L1.1. Với A2: kỳ vọng của replay người (risk_hit, risk_first) SẼ đổi
  → phải chốt kỳ vọng mới TRƯỚC khi chạy (crossing vẫn phải có risk / phanh).
- Dynamic: sửa runner trước (overall_pass = AND mọi tiêu chí + avoidance_pass của script; log sha 9/9 trước và
  sau), rồi 1 run chẩn đoán → 3 run lặp.
