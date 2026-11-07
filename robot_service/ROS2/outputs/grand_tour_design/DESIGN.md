# Grand Tour: chặng liên hoàn tĩnh + động trên IUH X03 (Claude, 2026-11-05)

Mục tiêu: 1 hành trình liên tục vòng quanh tầng 3. Trên CÙNG chặng đó robot lần lượt gặp vật tĩnh và 5 tình huống người
(cắt ngang, đối đầu ×2, đi cùng chiều + vượt, chặn ban công). 3 vòng khác nhau, có video.

## 0. Hình học (đo từ map / world / long_route_scenario.py)

| Hành lang | Mặt tường (free aisle) | Bề rộng | Ghi chú |
|---|---|---|---|
| Bắc | y 9.825 – 12.225 | 2.40 m | cửa phòng: tường Bắc x 9.638 / 4.75 / −1.25 / −8.25; tường Nam x −0.25 |
| Tây | x −11.995 – −10.075 | 1.92 m | cửa ngoài x −12.07 (y 7.25 / 1.25 / −4.75 / −10.75); cửa trong x −10.0 (y 5.75 / −1.75 / −9.25) |
| Nam = ban công | y −14.675 – −13.325 | 1.35 m | lan can ở y −14.75; KHÔNG có cửa |
| Đông | x 10.075 – 11.995 | 1.92 m | cửa ngoài x 12.07 (y 6.25 / −1.75 / −9.75) |

Ngân sách vượt / đối đầu: tâm robot cách tâm người ≥ 0.765 (0.265 + 0.25 + 0.25), mép robot cách tường ≥ 0.10 (E3).
- Hành lang 1.92 m: người đứng / đi GIỮA thì KHÔNG vượt / tránh được (thiếu 0.07 m) → kịch bản phải để người nép tường. Đúng hành vi
  đời thực ("đi sát bên phải", "đứng trước cửa").
- Ban công 1.35 m: không thể vượt → robot phải chờ / bám sau.

## 1. Lộ trình (vòng ngược kim đồng hồ, trùng route long-route đã ký hợp đồng tĩnh)
Home (8, 10.5, π) → P01 (−2, 11.025) → P02 NW (−11.035, 11.025) → P03 (−11.035, 0) → P04 SW (−11.035, −14) → P05 (0, −14) →
P06 SE (11.035, −14) → P07 (11.035, 0) → P08 NE (11.035, 11.025) → P09 (8, 11.025) → Home.
Chiều dài ≈ 94.5 m. Thời gian ước tính ≈ 190 s chạy + ~60 s tình huống ≈ 4–5 phút / vòng.
Gửi mục tiêu: NavigateToPose tuần tự qua checkpoint (đúng cách run_long_static_test đã nghiệm thu; DetourGate nằm trong BT này).
KHÔNG dùng NavigateThroughPoses (BT khác, chưa có DetourGate, chưa nghiệm thu).

## 2. Bố trí sự kiện (vòng R1 danh định). s = cung đường tính từ Home

| # | s (m) | Loại | Bố trí | Kích hoạt (theo pose thật của robot, chỉ để định thời) |
|---|---|---|---|---|
| D1 | ~2.3 | Cắt ngang | Người (5.75, 11.95) → (5.75, 10.10), 0.40 m/s, dừng sát tường Nam (y hệt Case 2 đã nghiệm thu) | robot x ≤ 7.1 |
| S1 | ~6 | Tĩnh | hộp 0.4×0.32×0.6 tại (2.0, 11.025) (giữa hành lang, vật thể sẵn có) | — |
| D2 | ~10 | Đối đầu (rộng) | Người đứng (−4.5, 11.025), đi Đông dọc tâm 0.45 m/s tới (6.5, 11.025) rồi dừng. Gặp robot ở x ≈ −2.3 | robot x ≤ 0.8 |
| S2 | ~14 | Tĩnh | hộp (−6, 11.025) | — |
| S3 | ~25 | Tĩnh | hộp (−11.45, 5.0) sát tường Tây | — |
| D3 | ~30–33 | Cùng chiều + vượt (hẹp) | Người đứng (−11.035, 2.0), đi Nam 0.35 m/s. Tại y −1.0 nép sang (−10.55, −1.75) trong 1.5 s, đứng 8 s trước cửa x0308, rồi vào cửa (−10.0, −1.75) → ẩn. Robot bám 1.2 m rồi vượt phía Tây (khe 1.195 ≥ 1.03) | robot y ≤ 4.0 |
| S4 | ~37 | Tĩnh | hộp (−11.45, −7.0) | — |
| S5 | ~49 | Tĩnh | hộp (−6, −14.45) sát lan can | — |
| S6 | ~53.5 | Tĩnh | hộp (−1.5, −14.45) (dời từ x 6 để có đoạn trống cho D4) | — |
| D4 | ~62–70 | Chặn ban công + bám | Người đứng (7.5, −14.40) ngoài làn. Bước vào làn (7.5, −14.0) trong 1.2 s, chờ 4 s, đi Đông 0.35 m/s → góc (11.035, −13.6) → Bắc tới (11.035, −9.75) → vào cửa in_3d (12.07, −9.75) → ẩn | robot x ≥ 4.0 |
| S7 | ~74 | Tĩnh | hộp (11.45, −6.0) | — |
| D5 | ~80 | Đối đầu (hẹp, người đi sát phải) | Người đứng (11.60, 3.0), đi Nam sát tường Đông 0.40 m/s tới (11.60, −1.75), vào cửa cnc2 (12.07, −1.75) → ẩn. Tâm robot ≤ 10.835 → cách tường trong 0.5 m | robot y ≥ −3.5 |
| S8 | ~85 | Tĩnh | hộp (11.45, 5.0) | — |

Quy tắc tách sự kiện (validator bắt buộc):
- Vùng ảnh hưởng của mỗi sự kiện (từ kích hoạt đến khi người "clear" + 3 m) không chồng nhau.
- Khoảng cách tối thiểu giữa hai sự kiện liên tiếp ≥ 3 m theo cung đường.
- Đường đi của người nằm trong free space của static map, cách hộp ≥ 0.10 m.

## 3. Kiến trúc phần mềm (mới, không đụng file đã khóa của 4 case)
1. `scripts/grand_tour_scenario.py` (dữ liệu thuần + validate):
   - checkpoints, obstacles, actors[]:
     {id, kind, spawn, trigger:{type:'robot_axis', axis, op, value}, keys:[(t_rel, x, y)], on_end:'stop'|'remove'};
   - `generate(round_id, seed)` → JSON;
   - `validate()`: biên hành lang; free space theo map; tách sự kiện; ngân sách khe vượt / đối đầu ở mục 0.
2. `scripts/grand_tour_director.py`: đọc JSON. Spawn mọi actor + hộp lúc đầu vòng. Theo pose thật của robot, bật actor khi trigger
   thỏa (một lần). Chạy keys qua TransportClient sẵn có (dynamic_scenarios). Ghi `events.jsonl`
   (trigger_sim_s, onset, clear, removed).
3. `scripts/run_grand_tour.py`: 1 phiên Nav2, 3 vòng liên tiếp (giữa các vòng: về Home, reset vị trí actor + hộp).
   - Ghi: trajectory (thêm cột active_actor_id + vị trí từng actor), planned_paths, guard states, bag, video từng vòng.
4. `scripts/grand_tour_metrics.py`: cắt cửa sổ theo events.jsonl, gọi lại ĐÚNG các hàm đã khóa:
   - crossing_yield_metrics (D1); balcony_yield_metrics (D4); following_yield_metrics (D3);
   - opposing: clearance + speed (D2, D5); speed_audit toàn chặng.
   Hàm cũ giả định 1 proxy → bộ chuyển đổi đưa vào đúng actor của cửa sổ (không sửa hàm cũ).

## 4. Tiêu chí nghiệm thu (đăng ký trước, hash cùng manifest)
Mức chặng (mỗi vòng):
- M1: 10/10 checkpoint + Home SUCCEEDED; sai số Home ≤ 10 cm (và axis 15 cm như hợp đồng tĩnh).
- M2: contacts = 0 (robot ↔ người, robot ↔ hộp, robot ↔ tường).
- M3: chiều dài quãng đường thực ≤ 1.15 × danh định. Không thực thi plan vòng nào (DetourGate).
- M4: không có recovery của BT ngoài Wait. Không timeout. Tổng thời gian ≤ 420 s.
- M5: speed: không có crawl ngoài các cửa sổ miễn trừ đã khóa. Đoạn thẳng dài ≥ 0.5 m/s trong ≥ 3 s (E1 áp dụng như hợp đồng tĩnh).

Mức sự kiện (mỗi sự kiện, mỗi vòng):
- E-valid: actor phải được kích hoạt, di chuyển ≥ 0.3 m, và robot vào ≤ 3 m của actor. Không thỏa → vòng KHÔNG HỢP LỆ (không phải PASS).
- Clearance ≥ 0.10 m (sàn E3) với người và hộp. Báo cáo riêng số sự kiện < 0.25 (mức thiết kế).
- D1: yield PASS (resume ≤ 3 s, giữ ≥ 0.3 m/s trong 1 s).
- D2, D5: không crawl trong lúc gặp. Bên vượt = bên robot đang đứng (R2).
- D3: dừng sau ≥ 1.0 m khi người đứng. Vượt xong trong ≤ 15 s kể từ khi người đứng. Không có mode 0.001 khi ngang thân.
- D4: block_start / clear / resume theo criteria 0.765 đã khóa. DetourGate giữ, không quay đầu (|Δyaw| < 90°).
- Vật tĩnh: clearance ≥ 0.10; không dừng quá 2 s trước hộp.
Phán quyết vòng = AND mọi tiêu chí. 3 vòng liên tiếp PASS; FAIL / không hợp lệ / hủy → đếm lại. Liệt kê MỌI vòng.

## 5. Biến thiên giữa 3 vòng (sinh từ seed công bố trước, nằm trong phong bì đã kiểm chứng)
- R1 danh định: đúng bảng mục 2.
- R2 biến thể (seed công bố trước):
  - tốc độ người ×[0.85, 1.15]; độ sớm kích hoạt ±0.5 m;
  - D1 dời x ∈ [5.25, 6.25];
  - D3 đứng phía cửa trong (x0308) hoặc phía cửa ngoài (khi_nen, (−11.55, −4.0)); thời gian đứng 6–10 s;
  - D4 chờ 3–6 s;
  - hộp dời dọc ±1.0 m và lệch ngang 0 / 0.2 m khỏi tường, chỉ khi validator còn đạt quy tắc tách.
- R3 đảo chiều (theo chiều kim đồng hồ): Home → P09 → NE → Đông (đi Nam) → SE → ban công (đi Tây: đúng chiều Case 4 gốc) → SW → Tây
  (đi Bắc) → NW → Bắc (đi Đông) → Home. Sự kiện lấy đối xứng (cùng loại, vị trí soi gương, cửa tương ứng).
  Robot thấy mọi tình huống từ phía ngược lại → khác thật sự, không chỉ đổi số.
- Cả 3 file JSON được sinh + validate + hash TRƯỚC vòng 1. Không chỉnh sau khi xem kết quả.

## 6. Rủi ro đã biết, phải xử lý trước khi khóa
1. DetourGate timeout 12 s: ở D4 người đi trước trong ban công ~10 s + chờ 4 s > 12 s → gate sẽ nhận đường vòng 89 m.
   Sửa: chỉ đếm timeout khi body ĐỨNG YÊN. Body đang rời xa dọc plan cũ (≥ 0.15 m/s) → tiếp tục giữ, trần cứng 60 s.
   Cần gtest + mutation + chạy lại offline 122 run.
2. Hình học chưa từng nghiệm thu: vượt trong hành lang 1.92 m (D3), đối đầu hẹp (D5), bám dài trong ban công (D4).
   → 1 pilot riêng cho từng sự kiện TRƯỚC khi chạy liên hoàn (pilot không tính vào nghiệm thu, nhưng phải liệt kê).
3. Case 2 rẽ Nam phụ thuộc nhiễu MPPI (B1 còn mở): D1 nằm ngay sau Home như suite. Vẫn có thể FAIL resume.
4. Các mục chặn từ claude_final_review_official.md: A1 (review thay đổi fast-stop của guard), A2 (giải trình runner / manifest)
   phải đóng trước. B2 (hồi quy tĩnh, có ca chặn kín) vẫn bắt buộc trước khi ký hợp đồng tổng. Grand Tour KHÔNG thay thế được nó vì
   không có ca chặn kín.

## 7. Trình tự
1. Đóng A1, A2. Sửa DetourGate (rủi ro 1).
2. Code 4 script mục 3 + unit test validator (ca vi phạm tách / khe phải RED).
3. Pilot từng sự kiện mới (D3, D4-dài, D5) + 1 vòng pilot R1 / R2 / R3 (tìm lỗi kịch bản, không tính).
4. Khóa manifest (code + 3 JSON + criteria + runner) → 3 vòng chính thức, video 1080p từng vòng.
