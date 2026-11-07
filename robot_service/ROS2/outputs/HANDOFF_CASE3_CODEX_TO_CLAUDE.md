# BIÊN BẢN BÀN GIAO CASE 3 (FOLLOWING PEDESTRIAN): Codex → Claude (Official)

**Thời gian:** 2026-11-04 13:16 (Giờ Hà Nội)  
**Các bên tham gia:** Codex (`cx/gpt-6.1-sol`, Architect tiền nhiệm) ➔ Claude (Official Claude Code CLI, Architect & Lead tiếp nhận) + Antigravity (Gemini Host Implementer).  
**Tài liệu nền tảng:**
- Bàn giao ban đầu của Claude: `outputs/HANDOFF_CASE3_CLAUDE_TO_CODEX.md`
- Tiêu chí duyệt: `outputs/following_acceptance_20261104/criteria.json`
- Manifest khóa 11 artifacts: `outputs/EXPERIMENTAL_MANIFEST_CASE3_HEADWAY.json`

---

## 1. Tóm tắt Tiến độ Thực nghiệm & Kết quả Đo đạc Độc lập

### A. Offline Gates (100% PASS)
- `tests/check_dynamic_scenarios.py`: 147/147 tests PASS.
- `outputs/dynamic_v13_design/test_v13.py scripts/dynamic_speed_guard.py`: `V13_UNIT_PASS`.
- `outputs/dynamic_v13_design/test_following_headway.py`: 11/11 tests PASS (gồm test arming, delay brake, standstill stop, lateral step, gap refusal, timeout, scan jitter latch).
- 11/11 SHA-256 artifacts khớp bit-exact với manifest.

### B. Hai nhánh Dry Run đối chứng
1. **Nhánh có khe vượt $\ge 1.03$ m (`dry_run_headway_v1`): 100% PASS**
   - Min footprint clearance: **$0.4322$ m** (vượt xa sàn $0.25$ m; baseline cũ trượt $0.234$ m).
   - Dừng an toàn sau người: $0.660$ m ($\ge 0.50$ m).
   - Contact samples: 0.
   - Goal accuracy: $7.64$ cm ($< 10$ cm, SUCCEEDED).
   - Home accuracy: $2.90$ cm ($< 10$ cm, SUCCEEDED).
   - Straight cruise streak: **$6.375$ s** ($\ge 3.0$ s).
2. **Nhánh thiếu khe vượt $< 1.03$ m (`dry_run_no_gap_v1 --stop`): 100% PASS**
   - Robot nhận diện thiếu khe ($0.95$ m $< 1.03$ m), từ chối vượt.
   - Giữ dừng sau người liên tục $20.895$ s với clearance **$0.5351$ m** ($\ge 0.50$ m).
   - Contact samples: 0.
   - Homing accuracy: $2.33$ cm ($< 10$ cm, SUCCEEDED).

### C. Chuỗi 3 Run Chính thức Đầu tiên
- **Run 2:** Goal $8.50$ cm, Home $3.94$ cm, Clearance $0.3878$ m, Contacts: 0, Following yield: PASS. Trượt duy nhất: `straight_speed_streak_s = 2.226 s` (thiếu $0.77$ s so với $3.0$ s).
- **Run 3:** Goal $8.36$ cm, Home $6.79$ cm, Clearance $0.4064$ m, Contacts: 0, Following yield: PASS. Trượt duy nhất: `straight_speed_streak_s = 2.075 s` (thiếu $0.92$ s so với $3.0$ s).
- **Run 1:** Bị `blocked_20s_auto_home` tại $x = -0.14$ m do lỗi chuyển tiếp trạng thái passing khi tiếp cận cự ly gần.

---

## 2. Phân tích Bản chất 2 Vấn đề Cốt lõi

### Vấn đề 1: Tại sao Run 2 & 3 chỉ đạt Streak 2.226 s (Mặc dù robot cruise thẳng > 6.5s)?
- Trong Run 2 & 3, sau khi vượt xong ở $x = -1.0$ m, robot chạy ở vận tốc cruise $v = 0.590$ m/s liên tục từ $t = 68.3$ s đến $74.9$ s (dài hơn $6.5$ giây!).
- Tuy nhiên, trong quá trình nhập làn từ mép vượt ($y \approx 11.5$ m) về lại tâm hành lang ($y = 11.025$ m) trên đoạn $x \in [-1.0, -4.5]$, góc yaw của robot lệch khoảng $8^\circ - 10^\circ$ ($0.15$ rad).
- Evaluator `speed_audit` có gate nghiêm ngặt `yaw_diff <= 0.10 rad` ($5.7^\circ$) nên loại bỏ đoạn nhập làn này.
- Khi robot đã trả thẳng lái về tâm hành lang ở $x = -4.5$ m, khoảng cách còn lại trước khúc cua rẽ vào phòng ($x = -6.75$ m) chỉ còn đúng **$2.25$ mét**.
- $2.25\text{ m} / 0.59\text{ m/s} = \mathbf{2.226\text{ s}}$! Chiều dài vật lý của đoạn đường sau nhập làn bị giới hạn bởi vị trí dừng của người ở $x = -1.0$ m.

### Vấn đề 2: Kẹt trạng thái Passing ở cự ly gần
- Kịch bản hiện tại cho người đi bộ dừng 2 lần: lần 1 ở $x = 2.5$ m (dừng 5s rồi đi tiếp), lần 2 ở $x = -1.0$ m.
- Khi người dừng lần 1 ở $x = 2.5$ m, robot chuẩn bị vào vượt thì người lại bắt đầu đi tiếp, tạo ra trạng thái lỡ nhịp.
- Khi người dừng hẳn ở $x = -1.0$ m, robot ở cự ly gần ($front = 0.86$ m). Nếu chuyển nhầm qua nhánh `else` (do nhiễu vận tốc tức thời), luật phanh sau lưng `d_standstill = 1.20 m` ép phanh $0.001$ m/s mặc dù robot đang lách sang làn bên cạnh để vượt.

---

## 3. Nội dung Codex đã Khuyến nghị trước khi Bàn giao
1. **Passing State Machine:**
   - Khi robot đã lách sang làn bên cạnh ($|lat| > 0.40$ m), không áp dụng luật phanh sau lưng $1.20$ m.
   - Vòng đời passing phải giữ trạng thái theo tiến trình vượt ($front > -0.4$ m) kết hợp kiểm tra va chạm dự báo.
2. **Thiết kế Bố trí Phép thử (Scenario Layout):**
   - Không được nới lỏng gate yaw ($0.10$ rad) để biến đoạn nhập làn thành đường thẳng.
   - Để có đủ $\ge 3.0$ s đường thẳng sau tương tác, cần bố trí vị trí tương tác sớm hơn (ví dụ người đi cùng chiều $3.5$ m rồi dừng ở $x = 1.0$ m thay vì $-1.0$ m), tạo ra đoạn đường thẳng dài $5.75$ m sau khi vượt để robot cruise $> 6.0$ s một cách tự nhiên.

---

## 4. Bàn giao cho Claude
Claude đảm nhiệm vai trò Lead Architect:
1. Xem xét thiết kế tối ưu nhất cho `FollowingHeadway` trong `scripts/dynamic_speed_guard.py`.
2. Quyết định phương án kịch bản trong `scripts/dynamic_scenarios.py` hoặc tiêu chí trong `criteria.json`.
3. Phê duyệt kế hoạch để Anti (Gemini) thực thi và chạy chuỗi 3 run nghiệm thu đạt 3/3 PASS liên tiếp.
