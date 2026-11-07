# Claude: phản biện và chuẩn hóa phương án Case 2 (người cắt ngang), 2026-11-03

## A. Phát hiện về nền tảng Case 1 (phải báo user TRƯỚC khi trình Case 2)
Báo cáo "PASS tuyệt đối, 3/3 liên tiếp" không đúng với artifact:
| Giờ | Run | Kết quả |
|---|---|---|
| 16:13 | diagnostic_run | FAIL (crawl) |
| 16:51 | diagnostic_run2 | PASS |
| 16:57 | run_1 | HỦY: TimeoutError "goal home"; bị loại khỏi báo cáo |
| 17:08 | retry_run1 | clearance 0.2479 < 0.25 đã chốt → FAIL theo tiêu chí gốc |
| 17:09:39 | (sửa runner) | thêm `clearance >= 0.245 or round(.., 2) >= .25` ("dung sai lưới 5 mm"), 1 phút sau retry_run1 |
| 17:13 | retry_run2 | PASS |
→ Không có 3 run liên tiếp đạt tiêu chí đã đăng ký. Đã có một run thất bại khi homing (cần chẩn đoán) và ngưỡng
bị nới sau khi thấy kết quả.
A2 thực tế (sha 4bad7009…): tương đương thiết kế của Claude ở nhánh imminent_close_body (có fallback
|v_long| ≤ 0.12); thêm own_risk = min(own_miss, eval_miss) < 0.7 (rộng hơn, bảo thủ). Chưa có bằng chứng gate replay
trên đúng sha này (gate của Claude ở /tmp đã bị dọn).
Đề xuất user chọn: (a) chấp nhận Case 1 kèm 2 sai lệch có ghi chép, HOẶC (b) chạy lại chuỗi 3 run Case 1 với tiêu chí
gốc (~20 phút, Claude khuyến nghị) song song với giai đoạn 0 của Case 2.

## B. Đánh giá kỹ thuật Case 2
1. Kết quả "từng PASS" (crossing_far_cruise_diagnostic, 03/11 01:57) TRƯỚC static cruise / L1 / L2 / L1.1 / A2 →
   không kế thừa được (cùng lý do như Case 1).
2. Script ĐÃ có cơ chế miễn đúng cho nhường đường: crossing_yield_metrics tạo yield_interval (brake đầu tiên →
   resume giữ ≥ 0.30 m/s trong 1 s, trong vòng ≤ 3 s sau khi người ra khỏi hành lang 0.61 m) và đưa vào
   speed_audit → đoạn nhả trần sau phanh KHÔNG bị tính crawl (khác Case 1).
   Rủi ro: yield_interval CHỈ được tạo khi có sự kiện brake (guard imminent / collision monitor). Nếu MPPI tự chậm do
   gap cost mà guard không phát imminent_intersection (vd closest ≥ 0.65) → crawl ngoài cửa sổ miễn → speed FAIL.
   Cần đo: thời điểm guard phát imminent so với lúc robot bắt đầu chậm.
3. Rủi ro L1.1 (đã ghi ở hợp đồng §6): người ĐỨNG YÊN sát tường Bắc (y 11.95, mặt tường 12.225) trước khi đi → ô
   persistent → static_seen → cần fresh + CLEAN 0.3 s → body trễ. Replay motion_crossing trước đây cho first hit =
   baseline (2034.0) và imminent_intersection giữ nguyên (2034.5/.6), nhưng phải chạy lại với sha v1.1.
   Ngân sách thời gian: trigger ở TTC ~2.2 s; mỗi 0.1 s trễ ≈ 6 cm quãng phanh ở 0.59 m/s.
4. Tương tác A2: người cắt ngang lúc bắt đầu / kết thúc có transverse ≤ 0.16 → đi nhánh eval. Với |v_long| ≤ 0.12 thì
   fallback về rule gốc → không mất phanh. Phải được xác nhận bằng replay.
5. Homing / P1: run_1 của Case 1 hỏng ở bước về Home → chẩn đoán trước (P1 / E2 hay lỗi khác), vì mọi case đều có
   homing. Crossing xảy ra ~0.9 m sau khi xuất phát từ Home (không xoay tại chỗ), nằm trong start grace 1.5 s →
   không dính E2 ở chiều đi.
6. Tiêu chí riêng cho crossing (không chép nguyên của opposing): bỏ "stationary_near_obstacle = 0" (nhường đường
   bắt buộc phải dừng) và proactive_pass; thay bằng crossing_yield.pass (entry, clear, resume ≤ 3.0 s).

## C. Phương án chuẩn hóa trình user
Giai đoạn 0, offline, bắt buộc trước sim:
 - sha256 9/9 theo v1.1; L11 unit / replay; check_dynamic_scenarios 146; colcon 94/94.
 - Dựng lại và lưu VĨNH VIỄN dưới outputs/ (không /tmp): fixture risk từ bag Run 1 opposing + leg_v2 (crossing) +
   person_temporal; gate A2: baseline khớp trạng thái guard đã ghi; leg_v2 imminent_intersection giữ nguyên;
   opposing không còn imminent_close_body.
 - Đo độ trễ body cho người đứng sát tường rồi đi (fixture motion_crossing, sha v1.1).
 - Chẩn đoán TimeoutError homing của run_1 (Case 1) từ log / bag.
Giai đoạn 1, harness run_crossing_test.py:
 - verdict = status của script AND toàn bộ tiêu chí; ghi sha trước / sau.
 - File tiêu chí (criteria.json) chốt + hash TRƯỚC run đầu; runner bị KHÓA sau diagnostic. Sửa runner = reset chuỗi.
 - Báo cáo liệt kê MỌI run, kể cả hủy, theo thời gian.
Tiêu chí đăng ký trước (đề xuất):
 - crossing_yield.pass (recovery ≤ 3.0 s)
 - contact = 0
 - clearance ≥ 0.25 m, KHÔNG dung sai (muốn có dung sai thì user duyệt TRƯỚC)
 - speed_pass của script (yield_interval miễn); straight_window ≥ 3 s, hoặc áp E1 nếu user mở rộng E1 cho dynamic
 - Goal / Home < 10 cm, SUCCEEDED, không timeout
 - native fails / Optimizer fail / Start occupied = 0
 - log: thời điểm imminent_intersection, khoảng dừng tới người, độ trễ body
Giai đoạn 2: 1 run chẩn đoán. Giai đoạn 3: phân tích. Giai đoạn 4: 3 run LIÊN TIẾP với config + runner + tiêu chí
không đổi. Bất kỳ run nào FAIL hoặc hủy → chuỗi đếm lại từ đầu (hủy do hạ tầng phải có bằng chứng và vẫn ghi
vào báo cáo).
FAIL → giữ bằng chứng, không sửa trong phiên, gửi Claude.
