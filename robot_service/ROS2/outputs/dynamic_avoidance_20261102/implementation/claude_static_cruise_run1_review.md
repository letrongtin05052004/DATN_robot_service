# Claude review — static cruise Run 1 (2026-11-03)

Verdict: FAIL theo gate đã đăng ký trước (static_cruise_runtime_gate.md). Run này KHÔNG tính vào chuỗi 3 run.
- outbound: crawl (97 mẫu ≈ 1.9 s, 28.2–30.2 s), progress abort (Start occupied → Wait ×4)
- straight_window: outbound 2.2 s, return 0.0 s (yêu cầu ≥ 3 s)
- outbound clearance 10.31 cm < baseline 12.0104 cm (đo ở 31.17 s, sau stall, lúc khởi động lại)
Điểm tích cực có thật: return crawl 0, cruise objective chạy đúng thiết kế (cost0 203 khi đứng → 0.08 khi 0.59 m/s).

## Root cause của stall outbound — sửa lại kết luận của Gemini
Chuỗi nhân quả "dynamic branch → probe 254 → optimizer fail → Start occupied" KHÔNG đúng:
- Chu kỳ active duy nhất (28.073) có whole_batch_fail_flag=0. PredictiveCritic không bao giờ set fail_flag,
  và critic không thể làm planner báo Start occupied.
- Cơ chế thật: dynamic_speed_guard publish track giả (góc thùng, v=0.16) trên /dynamic_obstacle_bodies
  (cell_width .80) → PredictionLayer (có mặt ở CẢ local lẫn global costmap) tô một đĩa LETHAL r=0.40 m
  quanh (5.99,-0.63) odom.
- Bằng chứng: raster T0 lúc 28.196 có vùng 254 liền khối kéo xuống y≈-1.05 odom. Mặt thật của thùng
  (center world (2,11.025) → odom ≈(5.92,-0.54), mặt gần nhất y≈-0.70) không thể tạo ra 254 sâu thêm 35 cm.
  Góc trước-trái footprint (6.019,-0.846) cách tâm track 0.22 m < 0.40 → fp_score=254
  → CostCritic báo cả batch va chạm → MPPI fail. Global costmap có cùng đĩa đó → Smac báo Start occupied.
- Lỗi này có từ trước, không do cruise: static_final_diagnosis, static_repeat_diagnosis (cặp leg giả từ
  góc thùng, "occupied overlaps start while clearance >.12") và native v2 đều abort ở cùng vị trí
  x≈2.1–2.2, y≈11.55.

## Kiến trúc sửa (theo thứ tự, mỗi lần 1 thay đổi)
L1 (root cause, dynamic_speed_guard.py): veto "static-support" lúc track SINH RA / được CONFIRM.
  Giữ bộ nhớ occupancy từ raw scan (khung odom, ô 5 cm, cửa sổ ≥1.0 s). Cluster ứng viên có ≥ X% điểm
  rơi vào ô đã bị chiếm liên tục ≥1.0 s TRƯỚC lần thấy đầu tiên → vật tĩnh → không thành track/body.
  Track đã có bằng chứng dịch chuyển ở mức điểm (không phải centroid) thì được giữ trạng thái khi dừng
  (hysteresis) → người dừng lại vẫn là body. Không chỉnh ngưỡng corner/leg/motion (đã bị bác trước đây).
  Nghiệm thu OFFLINE trước: static_repeat_fixture / static_box_raw_frames phải hết body giả;
  motion_opposing / motion_crossing / stopped_scan fixtures phải giữ nguyên số body thật.
L2 (bất biến, prediction_layer.cpp): không tô LETHAL của body lên các ô nằm trong footprint hiện tại
  (đã padding) của robot. Obstacle layer (scan hits) và collision_monitor vẫn bắt vật thật.
  Lớp phòng thủ chiều sâu: đảm bảo artifact perception không bao giờ gây ra T0-fail / Start occupied.
  Một mình L2 là chưa đủ (sample tiến lên vẫn đâm vào đĩa).
L3 (predictive_critic): không cần sửa cho lỗi này.

## straight_window
Nguyên nhân là hình học global plan, không phải tốc độ (đo lại từ plans thực tế, dùng chính
_path_ref/_straight_geometry của audit, mẫu nhanh ≥ .45 m/s ở phase steady/straight):
- return: chord deviation median 0.162 m (chỉ 11% < 5 cm), yaw err median 0.146 rad → 0% mẫu aligned.
  Plan đổi làn cả đoạn (y 11.46 → 10.38 → 10.67) vì start y=11.025, goal y=10.5, thêm đoạn vòng qua thùng.
- outbound: 26% aligned, chỉ đoạn x∈[-3,0] là thẳng.
Không nới ngưỡng audit. Bước tiếp theo: đo offline từ plans đã ghi xem có tồn tại đoạn plan thẳng
≥ 3 s × 0.55 + 1.5 m không. Nếu không có → criterion không thể đạt với route này → user quyết
(đổi route/goal hoặc định nghĩa lại). Nếu muốn thử phía planner (Smac2D cost_travel_multiplier /
inflation global) thì tách thành trial riêng, làm SAU L1.
