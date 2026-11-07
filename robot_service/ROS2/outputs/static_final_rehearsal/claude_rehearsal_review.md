# Claude review: tổng duyệt 4 chặng (session 20261103_134329_284156), 2026-11-03

## Kết quả điều hướng: PASS theo tiêu chí đề xuất (audit_rehearsal.py, đã chạy lại độc lập)
| Chặng | Status | Sai số (cm) | Recovery | Clearance nhỏ nhất (cm) | Tốc độ median | Tỷ lệ <0.3 | Quãng đường (m) |
|---|---|---|---|---|---|---|---|
| bo_mon_co_dien_tu | SUCCEEDED | 3.05 | 0 | 32.87 (W1) | .591 | .022 | 39.94 |
| ptn_do_luong | SUCCEEDED | 2.55 | 0 | 29.54 (W1) | .591 | .019 | 46.59 (đi hành lang Bắc, y max 11.30) |
| truong_khoa | SUCCEEDED | 3.42 | 0 | 36.77 (E1) | .591 | .080 | 9.81 |
| home | SUCCEEDED | 6.17 | 0 | — | .555 | .220 (chặng 3.3 m, chủ yếu là tăng/giảm tốc) | 3.32 |
contact=false ở cả 4 chặng. origin=manual (không có auto-home).

## Tiêu chí L1 "observed_bodies rỗng": FAIL
Bag rehearsal_bag_20261103_134427 (đọc trong lúc vẫn đang ghi, theo thứ tự file): 469 message track/body
khác rỗng, 160 frame diag khác rỗng, speed limit 0.35 kích hoạt 0.5 s (855.6–856.1) rồi nhả dần tới 856.6.
- Ep1 845.3–856.0 (chặng 2): N1 cylinder. Robot vừa rẽ từ góc Tây vào hành lang Bắc (map -10.55, 10.1).
- Ep2 893.3–929.3 (cuối chặng 2 → đầu chặng 3): E1 cylinder, robot đang ở arrival PTN Đo Lường. Kéo dài 36 s.
Replay /tmp/l1r/rehearsal_leg2.json.gz (830–935 s, map lấy từ pgm, TF từ bag) bằng guard đang chạy tái hiện
đúng 2 lần promote (845.3, 893.3).
Nguyên nhân gốc: vật mới được nhìn thấy đúng lúc track sinh ra → các ô có < PERSIST lịch sử → f = 0 bị coi là
"sạch" → promote ở tuổi 0.5 s với vận tốc ảo từ dao động tâm. f ≥ .5 chỉ đạt sau ~0.9–1.0 s, khi đó
was_moving đã khóa (hysteresis không kiểm tra lại). Đây chính là rủi ro "~1 s đầu" đã ghi trước khi chạy;
replay fixture cũ không bắt được vì ở đó thùng đã được nhìn thấy lâu trước khi track sinh ra.
Ảnh hưởng: không va chạm, tốc độ median không đổi. Ep2 trùng đoạn đầu chặng 3 (tỷ lệ <0.3 của chặng 3 = .08,
cao hơn các chặng khác).

## Hướng sửa đề xuất L1.1 (chưa làm; cần replay rồi user duyệt)
(a) Hạ cấp track: hạ was_moving nếu suốt đời track chưa từng có dịch chuyển thật (độ dịch bền vững
    < 0.20 m, so median 3 quan sát đầu với 3 quan sát cuối) VÀ f ≥ 0.9 trong ≥ 1 s. Người thật đi rồi dừng
    có độ dịch tính bằng mét → vẫn giữ body.
(b) Tùy chọn: chặn promote khi ô còn "non" (lịch sử < PERSIST) và chưa có dịch chuyển thật. Đổi lại, người
    thật bị trễ ~0.3 s.
Gate: rehearsal_leg2 về 0 + 5 fixture tĩnh về 0 + 3 fixture người giữ nguyên baseline.

## Đường ngắn nhất BM CĐT → PTN Đo Lường
Dựng lại costmap từ map + 6 vật cản (inflation r 2.5, scale 3.0, inscribed .26) và tính bằng công thức
Node2D::getTraversalCost của Smac2D: step·(1 + mult·cost/252).
Cost ở tâm hành lang: ban công 78, Bắc 15, Tây/Đông 31.
| mult | Tổng cost Nam / Bắc | Chiều dài Nam / Bắc (m) | Chọn |
|---|---|---|---|
| 4.0 (hiện tại) | 82.9 / 71.7 | 44.91 / 48.80 | Bắc |
| 2.0 | 63.9 / 60.1 | | Bắc |
| 1.0 | 54.3 / 54.1 | | Bắc |
| 0 | 43.8 / 46.4 | | Nam |
→ Robot KHÔNG đi đường ngắn nhất về hình học (đường Nam ngắn hơn ~3 m), mà đi đường có cost nhỏ nhất.
Lựa chọn này không sát ngưỡng: chỉ khi bỏ hẳn cost (mult = 0) mới đổi sang đường Nam.
Con số của Gemini (cost tâm ~91, tổng ~69 vs ~49.5) không tái lập được chính xác; kết luận định tính vẫn đúng.
