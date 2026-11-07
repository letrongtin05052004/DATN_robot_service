# Claude: nguyên nhân gốc Case 1 / Case 2 sau trial_1 + thiết kế sửa (2026-11-04)

Công cụ (giữ trong outputs/case12_rootcause/): opposing_side_audit.py (22 run Case 1), crossing_audit.py (19 run Case 2).

## 0. Kết luận chung
Cả hai hồi quy cùng đến từ các thay đổi critic C++ ở S2 (vốn làm cho Case 3), không phải từ guard Python hay passing_clearance.
S2 làm hỏng hành vi với người ĐI NGƯỢC CHIỀU và người CẮT NGANG. Đính chính chẩn đoán trước: cú xoay ở Case 2 KHÔNG do
RotationShim (nav_v khác 0, có lúc âm, tức MPPI), và hình học nhả của YieldLatch không phải nguyên nhân chính.

## 1. Case 1: commit trễ + chọn bên theo plan toàn cục đang lật
Bằng chứng:
- Bản cũ (static_cruise_before.cpp) chỉ dò làn ở 1 vị trí: cách robot 1 m phía trước. S2 thêm mẫu thứ hai `shift_val=0.0`, dò
  làn NGAY TẠI vị trí người. Costmap local 6×6 m (±3 m). Khi người còn cách robot > ~2.7 m, mẫu này rơi ra ngoài costmap:
  `!inside → blocked` (log: "lane blocked ... inside=0 cost=255") → cả hai bên đều bị chặn → KHÔNG commit được.
- Vị trí người khi commit: v1.x là body x 4.53–4.60 (≈ 4.5 m trước robot), trong cả 8/8 run. S2 là 3.89–3.93 (≈ 2.7 m), trong
  4/4 run. Trong lúc chờ, robot bám plan "centered" dạt dần vào tâm hành lang, cũng là đường đi của người: lat_dist khi commit
  còn 0.31–0.44 (v1.x ≈ 0.5).
- Bên chọn: bản cũ luôn lấy bên robot đang đứng (`side = sign(robot lateral)`). S2 ưu tiên `path_lateral` của plan toàn cục.
  Plan toàn cục lật bên 1–7 lần mỗi run ở MỌI run (cả run PASS): người đi đúng tâm, hai bên đối xứng. Ở trial_1, lúc commit
  plan đang vòng Bắc → selected=-1 (Bắc), dù robot đang ở phía Nam (lat 0.31). Ở round_3, làn Nam bị chặn → passingLane
  lật sang Bắc. Hệ quả: robot phải băng ngang trước mặt người (dịch ngang 1.25 m thay vì 0.3–0.5 m), lệch ngang đạt muộn, bị
  hãm 0.24–0.34 m/s, footprint xoay 26° → clearance 0.13.
- Run v1.x: né Nam 21/21, commit selected=+1 8/8. Ở round_1/2 (S2, 0.85) robot vẫn né Nam nhưng commit trễ cộng làn 0.85 nên
  clearance chỉ còn 0.03 / 0.12.

## 2. Case 2: commit "giả" cho người cắt ngang, trục khóa vuông góc hành lang, không bao giờ nhả
Bằng chứng (trial_1):
- Trục tham chiếu path_tx/ty là dây cung qua 30 điểm đầu của plan (~1.5 m). Khi người cắt ngang đi qua đường robot, plan
  vòng lên Bắc (107.4 s: (6.6,10.4) → (6.79,10.85) → (6.15,11.55)), nên dây cung quay ~90° về hướng Bắc. Trục của người
  cắt ngang (Bắc) lúc này lại "aligned" với dây cung → lọt qua cổng chặn crossing (corridor_axis) → "ADAM passing commit:
  body=(2.17,-0.20) axis=(0,-1)", trục bị khóa (frozen) vuông góc với hành lang.
- Điều kiện nhả commit chỉ có (a) người cùng chiều đi xa > 1.2 m và (b) robot đã vượt qua người. Người dừng ở (5.75, 10.10),
  phía trước robot 0.88 m, nên không điều kiện nào thỏa. passingGuidanceActive (committed: front ≥ −rear_margin,
  |offset| ≤ 1.1, offset ở đây = 0.88) bật suốt thời gian người đứng.
- passingHeadingPenalty kéo hướng robot về trục khóa (Bắc). Khi latch nhả lúc 109.7 s, MPPI xoay robot từ yaw 3.01 về 1.50
  (đúng hướng Bắc) với nav_v −0.06…0.15, rồi xoay ngược lại. Mất khoảng 5 s, trễ hạn 111.12 s.
- v1.9 cũng có đúng commit này (axis (0,-1)), nhưng "premature clear" đã xóa nó, và S2 lại bỏ cơ chế này. So sánh trên 19 run:

  | Nhóm | Góc xoay sau khi nhả | Thời gian lên ≥ 0.3 m/s |
  |---|---|---|
  | v1.x | ≤ 0.37 rad | ≤ 1.6 s (các run latch giữ lâu) |
  | S2 (4 run) | 0.73–1.52 rad | 2.6–5.0 s |

- Vị trí dừng nhường đường y 10.44 (v1.x: 10.65–10.71) khiến cần vòng xa hơn khi người dừng ở 10.10. Đây là yếu tố phụ, chỉ
  theo dõi, không sửa trước.

## 3. Thiết kế sửa (chỉ critic C++; guard / YAML / kịch bản giữ nguyên, passing_clearance 0.80)
Nguyên tắc: trục và bên vượt phải lấy từ tham chiếu ỔN ĐỊNH (hành lang và vị trí vật lý của robot), không lấy từ plan cục bộ
vốn lật bên hoặc vòng gấp.

R1. Trục hành lang ổn định (predictive_gap.hpp, hàm thuần `routeAxis`)
- Dây cung từ robot tới điểm plan ở cung 3.0 m (thay cho 30 điểm, ~1.5 m), snap về hướng chính của map (|thành phần| > 2×
  thành phần còn lại, nếu không thì trả về 0, như corridorAxis).
- Một vòng né 0.9 m trong 3 m vẫn cho trục Tây. Góc cua thật cho trục 0 (không có guidance), giống hành vi mơ hồ hiện tại.
- Dùng cho corridor_axis, cổng crossing, và R3.

R2. Bên vượt = bên robot đang đứng (hàm thuần `passingSide(robot_lat, path_lat)`)
- |robot_lat| ≥ 0.15 → sign(robot_lat).
- Ngược lại, nếu |path_lat| > 0.10 → sign(path_lat).
- Ngược lại → sign(robot_lat).
- Hệ quả Case 3: người dừng ở 10.65, robot ở 11.025 → lat 0.375 Bắc, trùng plan → không đổi. Case 1 → luôn Nam (khớp 21/21
  run v1.x).

R3. Bất biến trục commit: nếu |cos(trục khóa, routeAxis)| < 0.7, hoặc routeAxis = 0 → clear commit (log
"ADAM commit axis invalid").
- Commit trục vuông góc ở Case 2 bị xóa ngay → không còn heading penalty kéo về Bắc. Đây là cơ chế có nguyên lý thay cho
  "premature clear" mà S2 đã bỏ.
- Case 3 (trục dọc hành lang) không bị ảnh hưởng.

R4. Mẫu dò tại vị trí người (`shift_val=0`): ô NGOÀI costmap → bỏ qua (chưa có bằng chứng), KHÔNG tính là chặn.
- Ô trong costmap mà cost ≥ 254 → chặn như cũ.
- Mẫu cách robot 1 m giữ nguyên `!inside → blocked`.
- Commit được xác nhận lại mỗi chu kỳ qua reuseCommit, nên khi người vào trong costmap mà làn bị chặn, critic tự hạ làn hoặc bỏ
  ưu tiên. Không mất an toàn.
- Gom lambda probe thành hàm thuần `laneProbeBlocked(samples, lookup)` để viết gtest.

Không làm: đổi planner / RotationShim / tham số MPPI, đổi guard YieldLatch (thời gian latch giữ của trial_1, +4.9 s, tương
đương v1.9 PASS, +4.3–4.5 s).

## 4. Gate xác nhận (đăng ký trước, mỗi bước một lần)
A. gtest (test_predictive_gap.cpp), sau đó mutation (bỏ từng R → phải RED):
   - routeAxis: thẳng → Tây; vòng né 0.9 m / 3 m → Tây; vòng Bắc 0.5 m ngay đầu plan rồi Tây (plan 109.2 s thật) → Tây;
     góc L → 0.
   - passingSide: (lat −0.31, path +0.70) → bên robot; (0.05, −0.7) → path; (0.05, 0.05) → robot.
   - R3: trục (0,1) với route (1,0) → invalid; (1,0.1) → valid.
   - R4: mẫu body ngoài map → không chặn; mẫu body trong map cost 254 → chặn; mẫu robot ngoài map → chặn.
   - Toàn bộ test cũ (test_predictive_gap, test_corridor, test_prediction_layer) PASS; colcon build sạch.
B. Kiểm tra offline trên log thật: áp passingSide lên lat_dist / path_dist của MỌI dòng commit Case 1 đã ghi (13 run) → 100%
   ra bên Nam. Áp routeAxis lên planned_paths Case 2 trial_1 + round_1–3 → không có thời điểm nào trục khác Tây khi robot ở
   hành lang Bắc.
C. Sim: 1 vòng hồi quy đủ 4 case, video bật. Chỉ số quan sát:
   - Case 1:
     - commit đầu tiên khi người cách robot ≥ 3.5 m, selected = bên robot;
     - né Nam;
     - clearance ≥ 0.25;
     - không có đoạn v < 0.3 trong lúc gặp người.
   - Case 2:
     - không có commit trục vuông góc (hoặc có log "commit axis invalid");
     - góc xoay sau khi nhả ≤ 0.5 rad;
     - lên ≥ 0.3 m/s trong ≤ 1.6 s sau khi nhả;
     - yield PASS.
   - Case 3: clearance ≥ 0.25, vượt được ở điểm dừng 2 (S2 làm cho case này: rủi ro hồi quy cao nhất).
   - Case 4: PASS.
D. Đạt C → khóa manifest (hash critic, .so, hpp, criteria, runner) → 3 vòng chính thức có video. FAIL / hủy → đếm lại.
   Liệt kê MỌI run.
E. Nợ hồi quy tĩnh (từ v1.0) trước khi ký hợp đồng tổng. R1 đổi trục cho cả static cruise, nên phải chạy.
