# Claude review công thức v1.3 nhánh crossing (2026-11-03)

## Kết luận: KHÔNG áp công thức nới cửa sổ (2.5 / 2.6 / 0.85). Đã chứng minh bằng replay là không có tác dụng.
Công cụ (lưu vĩnh viễn): extract_risk_fixture.py, trace_crossing.py, onset_variants.py, fixtures/crossing_acceptance_run{1,2}.
Replay khớp guard thật: imminent đầu tiên ở 22.0 s đúng như /dynamic_speed_guard/state trong bag.

| Run | Hiện tại | Nới cửa sổ (Gemini) | Bỏ chặn L1.1 | Vận tốc cửa sổ ngắn 0.4 s cho track fresh (khả thi) |
|---|---|---|---|---|
| acceptance_run1 | 17.9 | 17.9 | 17.9 | 17.7 |
| acceptance_run2 | 22.0 | 22.0 | 21.8 | 21.7 |

Lý do (trace_crossing, run2): người đứng sát tường (track đã có từ trước, static_seen), bắt đầu đi ~21.3 s với tốc độ thật
0.394 m/s. Vận tốc của tracker (OLS 1 s + EMA 0.5) bị kéo bởi lịch sử đứng yên: transverse 0.06 (21.5) → 0.16 (21.8) →
0.21 (21.9). Track còn bị L1.1 chặn tới 22.0 (cửa sổ CLEAN của static_seen, dù fresh_ok từ 21.5). Không có frame nào
21.0–21.9 thỏa điều kiện risk → nới distance / t / closest không đổi được thời điểm phanh. Lúc phanh, closest = 0.403 ≪ 0.65.

## Rủi ro nếu vẫn nới cửa sổ
- Không có lợi, nhưng làm rộng vùng phanh 0.001 → tăng khả năng phanh nhầm khi vận tốc ngang bị nhiễu nhảy > 0.16 (p90 nhiễu
  ngang 0.087 m/s, có đuôi) ở người đối đầu tầm gần (Case 1). Case 3 (đi cùng chiều) gần như không bị ảnh hưởng (transverse nhỏ).
- check_dynamic_scenarios có test cho risk_limit theo ngưỡng cũ → phải xem lại.

## Latch (giữ phanh)
Nên có (an toàn), nhưng KHÔNG cải thiện clearance của sự cố này (robot đã đứng yên khi nhả). risk_limit hiện không có trạng thái
và không có ID track → latch phải nằm ở process_scan, gắn với track dict. Bắt buộc có điều kiện thoát: người ra khỏi hành lang
đường robot (|lateral| > 0.61) HOẶC ở sau robot (front < −0.4) HOẶC tốc độ < 0.12 (giao lại cho rule thường) HOẶC timeout 3 s,
để tránh chờ vô hạn khi người dừng giữa đường.

## Hướng có tác dụng (cần prototype + replay đầy đủ trước khi giao code)
1. Ước lượng vận tốc cửa sổ ngắn (0.4 s, ≥ 3 mẫu, ≥ 0.2 s) chỉ cho track có fresh evidence (đi vào vùng đã quan sát trống) và chỉ
   dùng khi lớn hơn ước lượng 1 s. Khả thi: phanh sớm hơn 0.2–0.3 s.
2. (Tùy chọn) bỏ chặn L1.1 sớm khi fresh_ok + có dịch chuyển (phần lợi trùng với mục 1).
Gate bắt buộc: replay Case 1 opposing (bag diagnostic_run2 / retry_run*: KHÔNG có imminent mới), crossing (onset sớm hơn), leg_v2,
person_temporal, 5 static fixture (0 body / risk), L11 unit / replay, check_dynamic_scenarios, unit test riêng.
3. Chưa đo: độ trễ speed_limit → cmd_vel dưới tải (run2 có 40 loop misses, giảm tốc sau phanh chậm hơn rõ rệt).
