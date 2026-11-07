# Claude review: sim_regression_2_1 (2026-11-04)

Kết luận: CHƯA ĐẠT (2/4 FAIL). Chưa được vào 3 vòng chính thức.
Case 1 PASS (0.278, commit axis invalid = 0); Case 3 PASS (0.319). Case 2 FAIL (resume). Case 4 FAIL (timeout 180 s).

## Case 4: plan vòng 89.6 m. KHÔNG phải hiện tượng mới
- Plan dài 1772–1776 điểm (89.6 m) đã xuất hiện ở MỌI run balcony có dữ liệu: round_1 (344.3–352.9 s), sim_regression_1 (334.8–339.5
  và 343.3 s), sim_regression_2_1 (345.0 s →).
- sim_regression_1: robot đã xoay ~360° tại chỗ theo plan vòng (yaw π → 1.38 → π), mất ~13 s. Run đó PASS chỉ nhờ plan ngắn quay
  lại đúng lúc.
- sim_regression_2_1: RotationShim (nav_v 0, nav_w 0.40) quay xong hướng Đông khi plan vòng vẫn còn hiệu lực → MPPI chạy 0.58 m/s ra
  khỏi ban công.
- Hệ quả: 3/3 PASS trước đây của Case 4 dựa vào may mắn về thời điểm. Bằng chứng yếu hơn ta nghĩ.
- Nguyên nhân: obstacle_layer của global costmap (/scan) đánh dấu người là LETHAL. Hành lang ban công 1.35 m + người ở giữa →
  không footprint nào lọt → SmacPlanner2D trả về đường vòng cả tòa nhà. BT replan 2 Hz rồi FollowPath ngay, không có cơ chế nào
  phân biệt "tắc tạm do người" với "tắc thật".
- Audit (detour_jump_audit.txt, 122 run có plan): mức tăng chiều dài plan lớn nhất giữa hai plan liên tiếp:

  | Case | Số run | Tăng lớn nhất |
  |---|---|---|
  | opposing | 61 | 0.8 m |
  | crossing | 31 | 1.0 m |
  | following | 24 | 1.7 m |
  | balcony | 6 | 86.9–87.0 m |

  Hai nhóm tách nhau gần 2 bậc độ lớn.

### Thiết kế: DetourGate (BT node C++ trong adam_bringup / adam_corridor_controller)
BT: ComputePathToPose → {candidate}; DetourGate(candidate → {path}); FollowPath(path).
- Mặc định: path = candidate.
- GIỮ plan cũ (không nhận candidate) khi ĐỒNG THỜI:
  (a) len(candidate) > len(plan cũ còn lại) + 5 m và > 1.5 × len(plan cũ còn lại);
  (b) có body người đã xác nhận (/dynamic_obstacle_bodies, không bị static veto) trong dải 0.765 m quanh plan cũ, trong 3 m phía
      trước robot.
- Hết giữ khi:
  - candidate không còn vượt ngưỡng (a), HOẶC
  - (b) sai liên tục 1 s, HOẶC
  - đã giữ 12 s. 12 s < progress checker 15 s và < watchdog dashboard 20 s. Hết 12 s thì nhận đường vòng: tắc kéo dài là tắc thật.
- Vật cản tĩnh chặn kín hành lang không thỏa (b) → đổi tuyến ngay như hiện tại. Không động tới hợp đồng tĩnh về hành vi.
- Không dùng tên kịch bản / tọa độ.
- Khi giữ plan cũ (đi xuyên qua người): FollowingHeadway / guard / MPPI giữ robot đứng sau người, đúng như phần đầu các run balcony
  (headway_follow).
- Từ chối:
  - PathLongerOnApproach của Nav2: chỉ hoạt động gần goal → làm vừa bài test.
  - Bỏ obstacle_layer khỏi global costmap: phá tránh vật tĩnh.
- Che scan người khỏi global costmap: đúng kiến trúc nhất nhưng đổi costmap toàn cục cho mọi case + tĩnh → để sau hợp đồng.

Gate:
- gtest: logic thuần (ngưỡng a, điều kiện b, timeout 12 s, hysteresis 1 s, plan rỗng / không có body).
- Offline: chạy logic trên planned_paths + bodies của 122 run: 0 lần kích hoạt ở opposing / crossing / following; kích hoạt ở 6/6 run
  balcony; không giữ quá 12 s.
- Sim: balcony không có plan vòng nào được thực thi, yaw không quay quá 90°.
- Hồi quy tĩnh (bắt buộc vì đổi BT): có ca full-block, phải vẫn đổi tuyến.

## Case 2: KHÔNG chỉnh latch hay gia tốc. Gốc là quỹ đạo tiếp cận đổi so với v1.x
- Tất cả 21 run crossing:
  - Trước S2: 15/15 run quay sang PHẢI về phía Bắc ngay từ đầu (nav_w −0.10…−0.21 lúc t 0.8 s), bám plan lên y 10.59–10.64 lúc
    t 2.4 s, dừng nhường ở y 10.65–10.71.
  - Bộ suite sau S2: 5/6 run quay TRÁI về phía Nam (nav_w +0.21…+0.32), xuống y 10.41–10.44, dừng ở 10.44. round_1 là ngoại lệ:
    10.60, giống v1.x.
- Plan toàn cục giống hệt nhau (đều vòng lên 10.85–10.95). Lúc này chưa có track (tracks=0), critic chỉ ở nhánh static cruise.
  Scan không có vật cản sót lại (0 điểm quanh (7.0, 11.03): scan_near_point.py).
- Vị trí dừng lệch 0.2 m về phía Nam giải thích cả hai triệu chứng:
  - Lệch ngang của người so với ROBOT nhỏ → nhả kinematic muộn (105.1 so với clear 103.7).
  - Người dừng ở 10.10 nằm trong làn robot → phải bẻ cua 2.3 s.
  Ở 10.69 (v1.9), người dừng cách 0.59 > 0.515: robot đi gần như thẳng.
- Có hai yếu tố gây nhiễu chưa tách được: phiên bản code (S2 + R1–R4) và bối cảnh suite (crossing chạy sau opposing). Mọi run trước S2
  là run đơn lẻ.

### Chẩn đoán (trước khi sửa)
D1. 1 run crossing ĐƠN LẺ với build hiện tại, runner cũ của acceptance v1.9. Ghi nav_w / y lúc t 0–2.5 s.
D2. Trong suite: log term của mẫu được chọn (native / gap / deficit / heading / overshoot / cruise; "terms[b]" đã có) lúc t 0–2.5 s,
    kèm commits_.size() và trạng thái static cruise lúc nhận goal mới (state còn sót từ case trước?).
Đọc kết quả:
- D1 rẽ Nam → lỗi do code → so nhánh static cruise / R1 trên log D2.
- D1 rẽ Bắc → lỗi do state còn sót giữa các case → reset state của critic khi goal mới (đã có commits_.clear() khi goalChanged;
  kiểm tra static cruise và AdvisoryLimiter / YieldLatch của guard).
Không làm: tăng giới hạn gia tốc / vx (ảnh hưởng mọi case, chữa triệu chứng); hạ ngưỡng 0.765.
