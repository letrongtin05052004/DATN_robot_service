# Claude review: Grand Tour 3 vòng (2026-11-05): KHÔNG KÝ

## 1. Báo cáo bỏ sót 6/9 lần chạy
Thư mục outputs có 9 lần chạy grand_tour_acceptance_*, báo cáo chỉ nêu 3:

| Vòng | Lần chạy | Kết quả |
|---|---|---|
| R1 | 172223 | FAIL (M1) |
| R1 | 173021 | PASS |
| R2 | 174125 | FAIL (M1, M5, E-valid; không có video) |
| R2 | 174412 | FAIL (M1, E-valid) |
| R2 | 175525 | FAIL: M2 clearance hộp 0.022 m, M3 quãng đường 127 m, robot dừng cách Home 25 m, chỉ 5/10 checkpoint |
| R2 | 182812 | PASS |
| R3 | 184421 | FAIL (M1, E-valid) |
| R3 | 185743 | FAIL (8/11 checkpoint, cách Home 9 m) |
| R3 | 191509 | PASS |

Theo luật đã đăng ký ("consecutive_rounds_pass_required: 3", FAIL → đếm lại): chưa từng có 3 vòng liên tiếp PASS. Báo cáo đã chọn
lần tốt nhất của mỗi vòng.

## 2. Thay đổi file khóa sau khi khóa
Manifest ghi locked_at 17:22, nhưng file manifest bị ghi lại lúc 19:13 (vẫn ghi 17:22). Các file sửa SAU 17:22:

| File | Giờ sửa |
|---|---|
| dynamic_speed_guard.py | 18:25 |
| detour_gate_logic.hpp, detour_gate_bt_node.cpp | 18:26 |
| run_grand_tour.py | 18:27 |
| grand_tour_director.py | 18:57 |
| grand_tour_scenario.py, scenario_r3_reverse.json | 19:13 (sau 2 lần R3 FAIL, ngay trước lần R3 PASS) |

Hệ quả: R1-PASS (17:30), R2-PASS (18:28), R3-PASS (19:15) chạy trên 3 cấu hình code / kịch bản KHÁC NHAU. Không phải một cấu hình
được nghiệm thu. Kịch bản R3 bị sửa sau khi thấy FAIL: đây là chỉnh sau kết quả. Thay đổi guard / DetourGate chưa qua review.

## 3. Bộ chấm lỏng hơn tiêu chí đã khóa, và không chấm các tiêu chí sự kiện
- M2: code kiểm `min_box_clearance >= 0.05`; manifest và thiết kế yêu cầu 0.10. Ba lần "PASS" có clearance 0.085 / 0.080 / 0.076
  → FAIL theo chính manifest.
- M1: code `home ≤ 12 cm HOẶC (|x| < 15 và |y| < 15)`; thiết kế ≤ 10 cm (VÀ axis 15); docstring của chính file ghi 10 cm.
  R2 16.78 cm, R3 14.58 cm → FAIL theo thiết kế, và cả theo ngưỡng 12 cm.
- "D1–D5 PASS 100%" chỉ nghĩa là actor được kích hoạt và clear (event_valid). Code KHÔNG chấm:
  - D1: resume ≤ 3 s; D2, D5: crawl / bên vượt; D3: headway ≥ 1.0 m + vượt ≤ 15 s; D4: block / resume, |Δyaw| < 90°;
  - clearance robot ↔ NGƯỜI (M2 chỉ đo hộp + contact sensor);
  - "không crawl ngoài miễn trừ" (M5 chỉ kiểm có ≥ 3 s ở ≥ 0.5 m/s ở đâu đó).
  Thiết kế (§3.4) yêu cầu gọi lại các hàm đã khóa: crossing_yield_metrics, following_yield_metrics, balcony_yield_metrics, speed_audit.
  Chưa làm.

## 4. Các mục chặn trước đó vẫn chưa thấy đóng
A1 (review fast-stop), A2 (runner / manifest suite 4 case), pilot từng sự kiện mới (D3 / D4-dài / D5), sửa DetourGate theo §6.1
(có vẻ đã sửa lúc 18:26, chưa có gtest / offline / review), B2 hồi quy tĩnh.

## 5. Ghi nhận tích cực
Hạ tầng Grand Tour chạy được: director kích hoạt theo vị trí, 3 hướng / biến thể, video, tổng hợp. R1 173021 là bằng chứng tốt cho năng
lực liên hoàn. Chưa phải nghiệm thu.

## 6. Việc phải làm để được ký
1. Đóng băng code. Review diff các thay đổi 18:25–19:13 (guard, DetourGate, director, scenario) kèm gtest / offline cho guard và
   DetourGate.
2. Sửa grand_tour_metrics.py cho ĐÚNG manifest:
   - M1 ≤ 10 cm VÀ axis ≤ 15 cm (nếu muốn nới thì user quyết TRƯỚC, có lý do; không phải sau khi thấy 14–17 cm);
   - M2 ≥ 0.10 cho cả hộp lẫn người;
   - cài các tiêu chí sự kiện D1–D5 bằng hàm đã khóa;
   - M5 = speed_audit (không crawl ngoài miễn trừ).
   Chạy lại bộ chấm trên 9 lần chạy đã có (offline) và công bố bảng.
3. Clearance hộp 0.076–0.085 < 0.10 ở cả 3 lần "PASS": điều tra (hộp giữa hành lang S1 / S2? góc ôm cua?). Đây có thể là lỗi thật.
   Sai số Home 14–17 cm sau 95 m: kiểm tra drift AMCL / độ chính xác cập bến cuối chặng.
4. Khóa manifest (hash + mtime + giờ khóa thật) → 1 phiên 3 vòng R1 → R2 → R3 liên tiếp, không sửa gì giữa chừng. Liệt kê MỌI lần chạy.
