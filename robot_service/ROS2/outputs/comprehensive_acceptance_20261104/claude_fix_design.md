# Claude: thiết kế sửa hồi quy Case 1 / Case 2 (2026-11-04)

## 1. Case 1: hình học lane
Dữ liệu round_1 / opposing: robot chỉ đạt lệch ngang 0.63–0.67 so với đường người, rồi gần như đứng yên ở x ≈ 5.60 trong 23.4–25.2 s
(crawl) khi người đi qua → clearance 0.03. v1.9 (lane 0.80): lệch ngang thực 0.71–0.77, clearance 0.25–0.29.
Ngân sách hành lang Bắc (người ở tâm 11.025, mặt tường Nam 9.825 → 1.20 m):
 r_người 0.25 + c_người + bề rộng robot 0.53 + c_tường = 1.20 → c_người + c_tường = 0.42.
 lane d (tâm–tâm) = 0.25 + c_người + 0.265:
   d = 0.765 → c_người 0.25, c_tường 0.17
   d = 0.80  → c_người 0.285, c_tường 0.135 (v1.9, MPPI đạt được)
   d = 0.85  → c_người 0.335, c_tường 0.085 (sâu trong inflation; MPPI không đạt được → kẹt giữa lane và tường → đứng yên)
Case 3 (người đứng ở y 10.65, phía Bắc còn 1.575 m): d = 0.80 → c_người 0.285 ≥ 0.25, c_tường 0.51. Việc tăng lên 0.85 trước đây là
để chữa clearance 0.1996, vốn do robot nhập làn sớm, và lỗi đó đã được sửa riêng bằng passingRearMargin.
QUYẾT ĐỊNH ĐỀ XUẤT:
 (1) Đưa passing_clearance về 0.80 (giá trị v1.9 đã chứng minh cho Case 1). KHÔNG sửa logic probe.
 (2) Bắt buộc chạy lại Case 3 (nghiệm thu trước đây dùng 0.85 → mất hiệu lực).
 (3) Chỉ khi Case 3 hoặc Case 1 vẫn FAIL với 0.80: lane thích ứng trong critic, d = min(passing_clearance, free_lateral − 0.265 −
     0.15), dò costmap từ đường người tới ô lethal; giữ chặn dưới 0.70 của passingLane. (Hướng C++, cần gtest.)
Chẩn đoán phân tách đi kèm (1): nếu Case 1 vẫn FAIL với critic S2 + 0.80 → các thay đổi critic S2 cũng có lỗi → so với critic v1.9.

## 2. Case 2: quy tắc sở hữu track (dynamic_speed_guard.py, FollowingHeadway)
Hiện trạng: guard S1 bật headway khi người cắt ngang dừng ở cuối (lateral 0.48 ≤ ARM_LAT 0.50, front 0.9) → stopped_behind 0.001 →
passing 0.35 → resume trễ quá 3 s. Lateral 0.48 (v1.9 là 0.55–0.58) cho thấy critic S2 đã đổi vị trí nhường đường → cần xác nhận
bằng bag.
Quy tắc:
 - Track được đánh dấu crossing_owned (cờ trên dict track, giữ suốt vòng đời) khi:
   (a) YieldLatch đã arm track đó, HOẶC
   (b) transverse > 0.16 (cùng ngưỡng A2 / CROSSING_V) liên tục ≥ 0.3 s khi người ở phía trước robot (front > 0) trong 3.5 m.
 - FollowingHeadway: không arm track crossing_owned; nếu đang active mà thành owned → disarm (exit 'crossing_owned').
 - Không dùng tên kịch bản, vị trí tuyệt đối hay y cứng.
 - Va chạm với người cắt ngang đã dừng: costmap body, imminent_close_body, MPPI lo (đúng như v1.9, đã đạt Case 2).
Rủi ro: người đi cùng chiều bị nhận nhầm owned → mất headway. Case 3: người dịch ngang 11.025 → 10.65 trong 2.857 s ≈ 0.13 m/s
< 0.16; nhiễu ngang p90 0.087 → yêu cầu "liên tục ≥ 0.3 s" lọc spike. Phải chứng minh bằng replay.

## 3. Kế hoạch xác nhận (theo thứ tự, mỗi thay đổi một lần)
A. Offline (guard ownership): unit test (crossing → owned; walker có spike ngang 1 frame → không owned; YieldLatch arm → owned;
   owned → disarm) + mutation + replay: bag Case 2 v1.9 + 3 bag crossing tổng hợp → 0 mode headway; bag Case 3 (official_following_
   acceptance_1..3 + 3 bag following tổng hợp) → quyết định headway GIỐNG HỆT S1; Case 1 → không đổi; L11 / test_v13 / 147 test.
B. YAML 0.80: không replay được (critic C++) → sim.
C. Sim, 1 vòng hồi quy 4 case với cả hai thay đổi, video bật. Theo dõi: Case 1 lệch ngang thực ≥ 0.70 và không đứng yên khi gặp
   người; Case 2 không có mode headway; Case 3 clearance ≥ 0.25.
D. Nếu C đạt: chốt manifest + criteria (hash) → 3 vòng chính thức có video. Liệt kê MỌI run; FAIL / hủy → đếm lại.
E. Hồi quy tĩnh (từ v1.0) trước khi ký hợp đồng tổng.
