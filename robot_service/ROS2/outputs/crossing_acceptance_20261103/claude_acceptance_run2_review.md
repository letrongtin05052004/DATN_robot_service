# Claude review: Case 2 acceptance_run2, clearance 0.0928 m (2026-11-03)

Verdict: FAIL, sự cố an toàn (< sàn tuyệt đối 10 cm). Chuỗi nghiệm thu reset.
Danh sách run đầy đủ: diagnostic_run (FAIL, BT timeout), diagnostic_run2 (PASS 0.2597), run_1 (PASS 0.3056, runner
cũ), run_2 (hủy: readiness timeout), [runner khóa 20:52] acceptance_run1 (PASS 0.2778), acceptance_run2 (FAIL 0.0928).

## Giả thuyết "trôi xe khi guard nhả phanh" KHÔNG đúng
Trong khoảng close_steer 23.0–23.4 s (trần 0.04 → 0.20), robot chỉ dịch từ x 6.371 → 6.376 (≈ 1.2 cm). Robot đã đứng
yên từ 22.9 s. Nhả phanh chập chờn có thật nhưng không gây ra clearance thấp.

## Nguyên nhân thật: robot dừng gần đường đi của người hơn ~0.22–0.25 m
| Run | Body đầu tiên (sau khi người đi) | Imminent đầu tiên, robot x | v lúc +0.9 s / +1.2 s | Robot x khi người đi qua | dx tới đường người | Clearance |
|---|---|---|---|---|---|---|
| diagnostic_run | +0.56 s | 6.757 | 0.38 / 0.08 | 6.577 | 0.827 | 0.2678 |
| diagnostic_run2 | +0.56 s | 6.766 | 0.31 / 0.06 | 6.630 | 0.880 | 0.2597 |
| acceptance_run1 | +0.54 s | 6.707 | 0.35 / 0.06 | 6.605 | 0.855 | 0.2778 |
| acceptance_run2 | **+0.70 s** | **6.656** | **0.51 / 0.29** | **6.383** | **0.633** | **0.0928** |
- Phanh muộn hơn ~0.14 s VÀ giảm tốc sau đó chậm hơn rõ rệt.
- Control loop missed: acceptance_run2 = 40, acceptance_run1 = 4 → tải tính toán cao hơn nhiều trong run FAIL.
- Thiết kế ngân sách phanh quá sát: ở các run PASS, clearance chỉ hơn ngưỡng 1–3 cm. Chỉ cần thêm ~0.15 s trễ phát
  hiện + phản hồi là clearance sụp xuống. Đây là lỗi thiết kế biên an toàn, không phải lỗi đo.

## Đánh giá đề xuất của Gemini
- Nâng closest 0.65 → 0.85: KHÔNG giải quyết. Lần imminent đầu tiên đã có closest = 0.403 (≪ 0.65). Thời điểm phanh
  bị giới hạn bởi độ trễ phát hiện người, không phải bởi ngưỡng closest.
- Latch / hysteresis giữ phanh khi người còn trong hành lang: nên làm (vệ sinh an toàn, tránh nhả ga khi hình học
  khác), nhưng KHÔNG sửa được lỗi này.

## Bước tiếp (chẩn đoán trước, chưa sửa)
1. Độ trễ phát hiện theo từng phiên bản guard (pre-L1 / L1 / L1.1 / A2) bằng replay trên bag acceptance_run1 /
   acceptance_run2. Người đứng sát tường trước khi đi là đúng rủi ro L1.1 đã ghi (§6). Lần crossing PASS cũ (trước L1.1)
   có clearance 0.35.
2. Độ trễ chuỗi speed_limit → controller → cmd_vel dưới tải (40 loop misses): đo từ bag (/speed_limit, /cmd_vel,
   /odom).
3. Sau đó mới thiết kế MỘT thay đổi bounded, mục tiêu biên ≥ 10 cm trên ngưỡng 0.25 ở trường hợp xấu nhất.
   Ứng viên: (a) phanh crossing sớm hơn (mở cửa sổ distance / TTC của imminent_intersection; không ảnh hưởng opposing
   vì cần transverse > 0.16 và > 0.5·speed); (b) rút ngắn độ trễ L1.1 cho track có chuyển động ngang vào vùng trống
   (đã có fresh evidence); (c) kèm latch như mục trên. Mọi thay đổi → v1.3 + replay (Case 1 opposing, crossing, static)
   + hồi quy tĩnh.
