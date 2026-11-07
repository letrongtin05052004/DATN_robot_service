# Claude: đánh giá nghiệm thu chính thức 3 vòng (official_acceptance_1..3), 2026-11-05

## Phán quyết: CHƯA KÝ HOÀN TẤT. Kết quả 12/12 được ghi nhận có điều kiện.
Hash manifest khớp file hiện tại (15/15 đã kiểm). Kết quả các vòng đạt đúng criteria (clearance ≥ 0.10, contacts 0, goal / home,
speed, yield). Nhưng có 2 vi phạm quy trình CHẶN ký và 2 hạng mục mở.

## A. Chặn ký (phải xử lý)
A1. Thay đổi guard chưa qua review / gate. "TTC clamping" + "Fast Stop Detection" (short_stopped: dịch chuyển trong cửa sổ 0.35 s,
    ≥ 3 điểm, ≥ 0.20 s, < MIN_SPEED 0.12 → nhả latch) đưa thẳng từ d4_speedguard_fix_1 (23:07) vào official_1 (23:09):
    - không diff / bản sao lưu;
    - không mutation, không replay;
    - không vòng hồi quy được review.
    Rủi ro cụ thể: người khựng lại 0.2–0.35 s GIỮA lối cắt ngang (đang trong làn robot) → latch nhả → người đi tiếp. Bản cũ cần EMA
    < 0.12 (~0.8 s).
    Yêu cầu:
    (1) dựng diff so với bản trước (sha 82a218ae / S1 + kinematic, từ manifest cũ hoặc pyc / sessions);
    (2) unit: dừng 0.3 s giữa làn rồi đi tiếp → latch phải giữ, hoặc re-arm trước khi robot vượt quá 0.10 m; dừng thật ≥ 0.5 s → nhả;
        nhiễu tâm p90 không gây nhả khi đang đi;
    (3) mutation;
    (4) replay v19_crossing_run1/3 + mọi bag crossing hôm nay: thời điểm nhả + lệch ngang lúc nhả.
    Nếu cần sửa code → 3 vòng phải chạy lại.
A2. Mốc thời gian manifest. ACCEPTANCE_MANIFEST_ALL_CASES.json ghi lúc 23:57, run_all_cases_suite.py sửa lúc 23:56, đều SAU khi
    round 3 kết thúc (23:55). "updated_at" trong file ghi 23:10.
    Yêu cầu: giải trình nội dung sửa runner lúc 23:56 kèm diff. Nếu sửa logic chấm / chạy → 3 vòng không hợp lệ, chạy lại với runner
    đã khóa TRƯỚC. Nếu chỉ thêm ghi suite_summary → ghi rõ trong manifest, khóa hash của runner đã dùng khi chạy.

## B. Hạng mục mở (không chặn kết quả động, nhưng chặn "hoàn tất task")
B1. Case 2: robot vẫn rẽ Nam trong 6/6 run suite hôm nay (mean nav_w 1 s đầu +0.16…+0.22; yield y 10.49–10.54, so với 10.63–10.66
    khi chạy đơn lẻ). PASS dựa vào việc guard nhả sớm hơn. Recovery: vòng 1 = 2.88 s (biên 0.12 s), vòng 2 = 2.33 s, vòng 3 = 2.07 s.
    Nguyên nhân gốc CHƯA đóng.
    Manh mối mới (chưa đủ kết luận):
    - Lệnh đầu tiên khác nhau ngay chu kỳ 1, khi robot đứng yên (không có vận tốc sót).
    - Mẫu đại diện COSTDIAG chu kỳ đầu GIỐNG HỆT nhau ở sim_regression_2_1 và d4_minisuite_1 (b=573, vx1 −0.020, max_vx 0.147,
      native_delta 1.543). Run khởi động mới (D3') ra b=136.
    → Chuỗi nhiễu của MPPI có vẻ tất định sau "Optimizer reset" ở goal mới. Hướng rẽ lúc đứng yên do nhiễu quyết định vì cost gần
      như phẳng giữa trái / phải: lực kéo về plan yếu so với static cruise (cost0 ~200).
    Nếu đúng: robot thật có seed ngẫu nhiên → hướng rẽ gần như tung đồng xu. Đây là lỗi robustness (điều kiện hóa kém), không phải
    "state sót".
    Kiểm chứng: (i) 3 run D3' với seed MPPI khác nhau (hoặc chèn 1 goal giả trước crossing) → tỷ lệ rẽ Nam; (ii) log ADAM_D2 tách
    PathFollow / PathAlign / PathAngle / static cruise cho mẫu Bắc tốt nhất vs mẫu Nam tốt nhất ở 5 chu kỳ đầu.
    Sửa sau khi có số liệu.
    Lựa chọn của user: hoặc sửa trước khi ký, hoặc ghi ngoại lệ E5 ("hướng tiếp cận crossing phụ thuộc nhiễu, biên recovery
    0.12–0.93 s") giống E1–E4.
B2. Hồi quy tĩnh (nợ từ v1.0; R1 đổi trục static cruise; DetourGate đổi BT) chưa chạy. Bắt buộc có ca chặn kín hành lang (DetourGate
    không được giữ với vật tĩnh). Chặn ký HỢP ĐỒNG TỔNG.

## Ghi nhận
- Balcony: DetourGate chạy đúng (giữ 8.4 s, nhả, không chạy vòng). 12/12 gtest + 3 mutant RED. Sửa TF odom → map hợp lý.
- clearance < 0.25 ở 4/12 run (crossing 0.240 / 0.248, balcony 0.211, opposing 0.247). Đạt sàn 0.10 (E3) nhưng dưới mức thiết kế.
  Ghi vào biên bản.
