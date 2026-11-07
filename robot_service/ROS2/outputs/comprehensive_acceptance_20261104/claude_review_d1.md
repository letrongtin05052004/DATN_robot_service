# Claude review: D1 (crossing đơn lẻ) + đề xuất reset guard (2026-11-04)

## D1: ghi nhận
d1_crossing_single_1:
- PASS: yield pose (6.81, 10.66), recovery 1.81 s.
- Khẳng định: build hiện tại cho hành vi crossing đúng khi chạy đơn lẻ.
- KHÔNG khẳng định: "code tối ưu 100%". n = 1, và điều kiện khởi đầu khác suite.

## Đề xuất reset dynamic_speed_guard: KHÔNG duyệt như nguyên nhân / cách sửa
1. Bằng chứng loại trừ. Bag sim_regression_2_1, crossing, 96.5–100.0 s (đúng đoạn robot rẽ Nam):
   - /dynamic_obstacle_tracks và /dynamic_obstacle_bodies đều RỖNG.
   - Critic log "predict idle tracks=0".
   - Tốc độ lên 0.58 m/s (không bị giới hạn).
   Guard chỉ giới hạn tốc độ và cấp track. Nó không tạo ra nav_w +0.2 khi không có track nào. Trạng thái sót của guard không giải thích
   được cú rẽ. (bodies_window.py)
2. Nguy hiểm: reset tracker / latch / headway khi có goal mới làm MẤT track người đang ở ngay trước robot đúng lúc đổi goal (đời thực:
   dashboard gửi goal mới bất kỳ lúc nào). Track phải sống xuyên goal. Reset khi tua thời gian (t < last_scan) là đúng; reset theo goal
   là sai.

## Yếu tố phân biệt thật: vị trí xuất phát (crossing_audit, 22 run)
| Nhóm | Vị trí xuất phát | mean nav_w 1 s đầu | y lúc 2.4 s |
|---|---|---|---|
| 16 run xuất phát đúng (8.000, 10.500) (D1 + mọi run đơn lẻ) | đúng Home | −0.04…−0.12 (quay Bắc) | 10.58–10.64 |
| suite round_2/3, trial_1, sim_regression_1/2 | x 7.934–7.963 (lệch 4–7 cm; robot tự về Home với sai số goal 3.7–4.7 cm) | +0.20…+0.22 (rẽ Nam) | 10.40–10.44 |
| suite round_1 | x 7.980 (lệch 2 cm) | −0.046 | 10.59 |

Dấu của yaw (±π) không liên quan (round_3, trial_1 có yaw +3.139 vẫn rẽ Nam).
=> Đây là lỗi robustness THẬT: robot thật không bao giờ đứng đúng Home tới mm. Lệch vài cm làm đổi hướng tiếp cận 0.2 m. Không được
   "sửa" bằng cách đặt lại pose trong suite.

## Chẩn đoán tiếp (bắt buộc trước khi sửa)
D3. Crossing đơn lẻ, spawn robot tại (7.96, 10.51, π), giống suite. Kỳ vọng tái hiện rẽ Nam. Thêm 1 run tại (8.04, 10.49, π) để
    xem ngưỡng / chiều.
D2 (vẫn còn nợ). Log các term của mẫu được chọn lúc t 0–2.5 s: native (từng critic MPPI nếu bật được: PathAlign / PathFollow /
    PathAngle / Goal / Cost), static cruise, cruise_cost; plan 10 điểm đầu; route axis R1; trạng thái RotationShim.
Nghi vấn cần D2 xác nhận / loại trừ:
- Điểm đầu plan nằm lệch phía Nam so với robot (sim_regression_2: plan bắt đầu (7.95, 10.45) khi robot ở 10.51), cộng với
  PathFollow / PathAlign kéo robot về điểm đầu plan.
- R1 / static cruise dùng dây cung plan từ robot (đổi khi robot lệch khỏi gốc plan).
- RotationShim rotate_to_heading_once với góc lệch nhỏ ở đầu goal.
Sửa: chỉ sau khi D3 tái hiện và D2 chỉ ra term gây ra. Gate: D3 ở cả hai offset phải cho y lúc 2.4 s ≥ 10.55 và yield y ≥ 10.60.

## DetourGate (Case 4): duyệt triển khai
Theo claude_review_sim_regression_2.md: hai điều kiện (a) + (b), thoát khi một trong hai hết đúng trong 1 s hoặc sau 12 s. Gate: gtest +
offline 122 run + sim balcony + hồi quy tĩnh có ca full-block.
Thêm 1 gtest: body người biến mất giữa chừng → nhả trong ≤ 1 s.

## Thứ tự
D3 + D2 (song song với code DetourGate) → sửa Case 2 theo bằng chứng → hồi quy 4 case + tĩnh → khóa manifest → 3 vòng chính thức.
