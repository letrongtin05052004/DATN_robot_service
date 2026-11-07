# Claude review: Case 1 opposing, Diagnostic Run 1 (2026-11-03)

Verdict: **FAIL**. CHƯA đủ điều kiện sang bước 3 (3 run lặp).

## Kiểm chứng độc lập
- Script test tự chấm: `avoidance_pass = False`, `CASE_RESULT opposing FAIL`, speed failures = ['crawl'].
- run_opposing_test.py tính overall_pass KHÔNG gồm speed_pass (dòng `overall_pass = clearance and contact and
  stationary and goal and home and proactive`). Vì vậy verdict.json / summary_report.json ghi `overall_pass=true`
  và `all_pass=true` dù speed_pass=false. Đây là lỗi runner: verdict phải gồm toàn bộ tiêu chí đã chốt và phải
  tôn trọng avoidance_pass / status của chính script.
- Các số khác khớp báo cáo: clearance 0.2528 m (biên chỉ 2.8 mm trên ngưỡng 0.25), contact 0, stationary 0,
  proactive 0.714 m, straight 13.16 s, Goal 8.09 cm, Home 5.24 cm, coverage PASS, sync 0, Optimizer fail 0,
  Start occupied 0. predict active 7, passing commit 1 (đúng kỳ vọng khi có người).
- Hash: hiện tại khớp 9/9 (Claude kiểm lại). runner.log KHÔNG ghi lại kết quả kiểm hash trước/sau → claim
  "MATCH trước và sau" không có bằng chứng trong artifact.

## Crawl: 17 mẫu, 15.46–16.27 s, tối thiểu 0.041 m/s, phase conflict/steady
- 15.1–15.3 s: guard `imminent_close_body` (khoảng cách tâm 0.64 m, TTC ~0.6 s) → trần 0.001 (phase brake, được
  miễn).
- 15.4–16.3 s: AdvisoryLimiter nhả trần 0.4 m/s² (0.04 → 0.35) → robot < 0.3 m/s khoảng 0.8 s SAU brake. Audit chỉ
  miễn ±0.15 s quanh sự kiện brake; phase conflict chỉ miễn kiểm tra straight, KHÔNG miễn crawl.
- Đính chính: phản biện trước của Claude (B3) nói "phase conflict/brake được miễn". Thực tế trong code, conflict
  không miễn crawl và brake chỉ miễn trong cửa sổ sự kiện.

## L1.1 với người thật: đạt
Người được kích hoạt lúc 8.893 s, cách robot 4.82 m. Body / track đầu tiên lúc 9.5 s (cách 4.56 m), tức sau
~0.6 s; tracker đã cần sẵn tuổi xác nhận 0.45 s. Không thấy trễ đáng kể do L1.1. Không có body giả ngoài người
(vetoed 0 trong suốt encounter).

## Hai hướng tiếp (user quyết)
1. Hành vi: phân tích từ bag vì sao `imminent_close_body` kích hoạt (own_miss < 0.55 / distance < 0.8) trong khi
   robot đã né ngang 0.71 m. Chỉ chẩn đoán, chưa sửa. Lần far PASS (trước L1.1) không bị crawl; cần so hình học
   encounter.
2. Tiêu chí: có coi đoạn nhả trần sau một imminent brake hợp lệ (vd brake + ≤ 1.0 s ramp) là thuộc phase brake hay
   không. Đây là thay đổi tiêu chí → user phải duyệt, và nên quyết độc lập với kết quả của run này (tránh chỉnh
   tiêu chí cho vừa kết quả).
Runner phải sửa trước bất kỳ run nào tiếp theo: overall_pass = AND của mọi tiêu chí + avoidance_pass của script;
log sha256 9/9 trước và sau vào runner.log / verdict.json.
