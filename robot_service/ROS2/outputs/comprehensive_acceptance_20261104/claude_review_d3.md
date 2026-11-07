# Claude review: DetourGate + D3 + giả thuyết "plan start lệch Nam" (2026-11-04)

## Stream A, DetourGate: chấp nhận ở mức offline
9/9 gtest, offline 122 run (0 kích hoạt nhầm, 6/6 balcony, giữ 4.8–8.8 s). Còn thiếu trước khi khóa:
- Mutation: bỏ (b) / bỏ timeout / bỏ grace → gtest phải RED.
- Sim balcony.
- Hồi quy tĩnh có ca full-block (phải đổi tuyến ngay, không giữ).
- Hash .so / xml / node vào manifest.

## Stream B, D3: KHÔNG hợp lệ như phép tái hiện
trajectory.csv: x, y = ground-truth Gazebo; map_pose = pose AMCL (pose Nav2 dùng). D3: truth (7.960, 10.510) nhưng
amcl = (8.000, 10.500), vì initial pose vẫn đặt ở Home. Với Nav2, D3 giống hệt D1 → PASS là đương nhiên, không nói gì về suite.

## Giả thuyết "plan start lệch Nam 6.8 cm": BỊ BÁC
Con số 6.8 cm trộn khung tọa độ (plan theo AMCL, so với robot theo ground-truth; trong suite AMCL lệch ~3 cm so với truth).
Tính lại theo AMCL (plan_start_offset_amcl.py), 2 s đầu:

| Run | plan0_dy so với AMCL (trung bình) | Hành vi |
|---|---|---|
| Mọi run đơn lẻ (D1, D3, v1.9 run1–3) | −0.011…−0.021 | quay Bắc |
| suite round_1 | −0.032 | quay Bắc (mean_w −0.046) |
| suite round_2/3, trial_1, sim_regression_1/2 | −0.020…−0.031 | rẽ Nam (mean_w +0.20) |

Độ lệch nhỏ hơn 1 ô lưới (0.05) ở mọi run. round_1 lệch nhiều nhất mà vẫn quay Bắc. Độ lệch điểm đầu plan không phân biệt được hai nhóm
→ không phải nguyên nhân. Yaw AMCL cũng không (|sai số| ≤ 0.006 rad ở mọi run).
Biến duy nhất còn tách nhóm: x AMCL lúc xuất phát. Nhóm rẽ Nam 7.944–7.960; round_1 7.968; đơn lẻ 8.000. Robot đứng vượt Home 4–6 cm
theo hướng đi. Mới là tương quan, n nhỏ.
=> KHÔNG thiết kế sửa (neo điểm đầu plan, chỉnh critic MPPI) khi chưa tái hiện được.

## Bước tiếp (bắt buộc)
D3'. Crossing đơn lẻ, spawn VÀ initial pose AMCL cùng đặt tại (7.950, 10.485, π), đúng pose suite. 2 run. Thêm 1 run tại
     (7.968, 10.498, π) (pose round_1).
D4.  Mini-suite opposing → crossing (bối cảnh thật), 1 run.
D2.  (nợ từ trước, làm cùng D3'/D4) log mỗi chu kỳ trong 2.5 s đầu:
     - cost từng critic MPPI của mẫu được chọn (bật publish_critics_stats nếu Jazzy có, hoặc log trong critic);
     - static cruise; 10 điểm đầu plan; pose AMCL;
     - trạng thái RotationShim (đang xoay / đã xoay một lần).
Đọc kết quả:
- D3' rẽ Nam → lỗi phụ thuộc pose xuất phát, tái hiện được → D2 chỉ ra critic gây ra → sửa có gate (2 pose lệch phải cho y lúc
  2.4 s ≥ 10.55 và yield y ≥ 10.60).
- D3' quay Bắc, D4 rẽ Nam → state giữa các case nằm ngoài guard (MPPI warm-start / RotationShim / costmap) → D2 trong D4 chỉ ra.
