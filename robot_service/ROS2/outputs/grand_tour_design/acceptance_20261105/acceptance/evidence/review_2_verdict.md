```text
CHECKPOINT: REVIEW
VERDICT: REQUEST_CHANGES
REVIEWER: Claude Code
MODEL: claude-opus-5-5
REVIEW_ID: grand-tour-review_2
SOURCE: source_manifest_sha256 = 597758c9b5d53c220ae27f7e731b8ffcdf48af2d8fdfab9529e5437463efe346 (bên gọi cung cấp; tôi không tự tính lại)
EVIDENCE_MANIFEST_SHA256: 491968313b74f6d93aaaf9fedcc989b214681fb22f7c9de070ad38cc9ba03552 (bên gọi cung cấp; tôi không tự tính lại)
```

**Tóm tắt:** Cả 4 blocker cũ (B1–B4) đã được sửa đúng trong code. Tôi vẫn trả REQUEST_CHANGES vì hai lý do cụ thể, mỗi cái sửa nhỏ:
- **N1:** Một lỗ hổng mới do chính bản sửa B4 tạo ra, cho phép PASS dù thiếu dữ liệu.
- **N2:** Evidence manifest không khớp với các file thực có trong snapshot.

## Đối chiếu blocker cũ

**B1 — ĐÃ ĐÓNG.**
- Dòng `continue` loại mẫu khi chưa có lệnh đã bị xoá (`grand_tour_metrics.py:293-300`, diff dòng 186-189).
- Khi lệnh không fresh thì `nav_v`/`nav_w` là `None`, nên mẫu đó không được miễn trừ turn.
- Mẫu vẫn bị loại nếu thiếu cặp map/odom. Việc loại đó vẫn bị bắt qua kiểm tra `len(speed_rows)!=len(rows)` (dòng 315), nên không có PASS yếu.
- Ở khoảng đầu chặng, `goal_distance_m` lấy từ hình học map_pose (`run_grand_tour.py:166-170`), nên luôn finite.
- Fixture đặt `nav_*=None` trong 0.2 s đầu mỗi phase và vẫn PASS. Điều này chứng minh B1 không còn gây FAIL oan.

**B2 — ĐÃ ĐÓNG (theo artifact, chưa kiểm độc lập).**
- `runtime_binary_proof.json`: plugin trong install là symlink trỏ tới `.so` trong build. mtime của `.so` (…026038) mới hơn header (…550567).
- YAML và 2 file `.so` khoá có sha256 và mtime_ns sau build trùng từng byte với `protected_baseline.json`.
- `box_preservation.json` ghi hash scenario gốc và 8 hộp của R1/R2/R3.

**B3 — ĐÃ ĐÓNG.**
- `test_complete_kinematic_tour_can_pass` gọi các hàm thật: `geometry()`, `audit_grand_tour` và các metric khoá.
- Có 5 mutation đơn lẻ, mỗi cái assert đúng tiêu chí bị hỏng (M1/M2/M5). `pytest_step1.log` ghi 31 passed.
- Fixture đã được dán nhãn là dữ liệu tổng hợp. Hai chỗ chỉnh (P07 x=10.8, D3 +2 s) chỉ có trong fixture, không chạm vào sinh scenario chính thức. Chấp nhận được, vì đây không phải chứng cứ nghiệm thu.

**B4 — ĐÃ ĐÓNG về thứ tự ghi và cắt cửa sổ.**
- `actor_remove_requested` được ghi trước RPC (`grand_tour_director.py:232`).
- `event_audit` và vòng M2 cắt cửa sổ tại `min(requested, removed)`.
- Tuy vậy, bản sửa này sinh ra N1 bên dưới.

**Phần M2 bạn tự siết thêm — ĐÚNG.**
- `person_clearance` dùng nửa dài 0.27 và nửa rộng 0.265, khớp `robot_footprint(.54,.53)`.
- Độ phủ M2 nay tính trên mọi dòng trước khi actor bị remove. Mẫu actor thiếu hoặc lệch quá 0.30 s thì đặt `people_complete=False`.
- `m2_presence_red.log` cho thấy RED thật: lần lượt 2.48 và 0.104, cả hai không đạt `< .10`. GREEN nằm trong `regression_green.log` (13 passed).
- Runner chờ stream của mọi actor fresh rồi mới gửi goal đầu tiên (diff dòng 8-10). Trajectory chỉ được ghi khi `active`, nên các dòng đầu không gây FAIL oan.

## FINDINGS mới

**N1 — MEDIUM, vi phạm quy tắc "không PASS yếu khi thiếu dữ liệu": remove thất bại sẽ tắt luôn việc giám sát an toàn với người đó.**
- Vị trí: `grand_tour_director.py:231-237`; `grand_tour_metrics.py:110-111, 258-261`.
- Nguyên nhân: `actor_remove_requested` được ghi trước. Nếu `client.call('remove')` raise (`dynamic_scenarios.py:145-147`), code chỉ `warn` và không ghi event nào.
- Hậu quả: auditor vẫn cắt cửa sổ tại thời điểm request. Actor còn nằm trong cảnh và vẫn phát state, nhưng mọi clearance và `robot_contacts` sau mốc đó bị bỏ qua. Kết quả là M2/D-event có thể PASS trong khi robot tiếp xúc người.
- Cách tái hiện: dùng fixture dương tính, thêm một dòng sau `remove_requested` có D1 đặt tại vị trí robot với `robot_contacts=1`. Hiện tại auditor vẫn cho `overall_pass=True`.
- Sửa (tối thiểu, chỉ trong 2 file production đã được phép sửa):
  - Director ghi `actor_remove_failed` trong nhánh `except`.
  - Auditor coi một `remove_requested` không có `actor_removed` đi sau (hoặc có `remove_failed`) là lỗi chứng cứ: `people_complete=False` và event `valid=False`. Cách khác: chỉ cắt cửa sổ tại `remove_requested` khi tồn tại `actor_removed`. Ngoài ra nên fail nếu sau mốc removal mà actor vẫn còn state fresh với `sim_s` tăng dần.
- Kèm một regression RED→GREEN cho đúng trường hợp này.

**N2 — HIGH (provenance), chặn mọi APPROVE: evidence manifest không khớp snapshot.**
- `evidence_manifest.json` liệt kê `evidence/verdict.md` hai lần với hai size/hash khác nhau (dòng 118 và 148). Các file `evidence/report.json`, `observer_graph.json`, `gui.png` được liệt kê nhưng không có trong snapshot.
- Ngược lại, các file có thật nhưng không được liệt kê: `architecture_verdict.md`, `review_verdict.md`, `pilot_2_report.json`, `pilot_2_observer_graph.json`, `pilot_2_gui.png`.
- Yêu cầu "evidence-source hash identity must match" vì vậy không thoả được.
- Sửa: tạo lại manifest bằng cách liệt kê đúng từng path đang có trong snapshot, không có khoá trùng, rồi cung cấp hash mới.

**N3 — LOW (provenance).**
- `verification_commands.json`: bước pytest kéo dài 0.36 s (23:29:33.205→.562), trong khi `pytest_step1.log` ghi "31 passed in 23.15s". Như vậy JSON mô tả một lần chạy khác với log đang nộp. Ngoài ra `syntax.log` được tham chiếu nhưng không có trong snapshot.
- Sửa: ghi lại lệnh, timestamp và exit code của chính lần chạy đã sinh ra các log hiện tại.

**N4 — LOW, không chặn.**
- Câu "Cleanup complete, no remaining own processes" chưa có artifact `pgrep -af` trước/sau. Hiện tôi xếp mục này là UNKNOWN. Cần có artifact này trước ACCEPTANCE.
- `pilot_2.log` thực chất là bản sao nội dung `pilot_2_report.json`, không phải log chạy.

## CRITERIA

| ID | Trạng thái | Chứng cứ |
|---|---|---|
| B1 M5 giữ mẫu khi chưa có lệnh | PASS (code+test) | diff 186-189; fixture có `nav=None` 0.2 s đầu mỗi phase |
| B2 binary runtime + file khoá sau build | PASS (artifact) | runtime_binary_proof.json, protected_verified.json |
| B3 fixture dương tính + 5 mutation | PASS | pytest_step1.log (31 passed) |
| B4 cắt cửa sổ tại request/removed | PASS (logic) / FAIL (đường lỗi) | N1 |
| M2 nửa rộng .265 + phủ toàn bộ thời gian có mặt | PASS | m2_presence_red.log → regression_green.log |
| Phạm vi 5 production + 2 test | PASS (theo diff) | diff.patch chỉ chạm 5 script và 1 test được phép |
| 8 hộp giữ nguyên | PASS (artifact) | box_preservation.json |
| Hạ tầng pilot (stream actor ~19.88 Hz, `/cmd_vel_nav`, world−map 2.5e-7 m) | PASS (hạ tầng) | pilot_2_report.json, pilot_2_observer_graph.json:106 |
| Dọn process sau pilot | UNKNOWN | không có log pgrep |
| Tính toàn vẹn evidence manifest | FAIL | N2 |
| M1–M5, D1–D5 trên 3 vòng thật | NOT_RUN | dành cho ACCEPTANCE/FINAL |
| A1/A2/B2 toàn cục | UNKNOWN | không xét đóng ở đây |

## LIMITATIONS
- Tôi không chạy lệnh và không tính hash. Mọi hash đều do bên gọi cung cấp. Tôi không đọc lại toàn bộ world/DESIGN.
- `pilot_2_gui.png` có xem được. Nội dung thực thấy trong ảnh:
  - Bên trái là cửa sổ Gazebo Sim, world `iuh_x03_world` (dartsim, collision detector ode). Góc nhìn 3D trong hành lang có một actor người ở gần, một người ở xa và một hộp cam.
  - Bên phải là RViz, có costmap, nhãn HOME/ROBOT và dòng "…iz is ready".
  - Có thông báo "colcon build with stderr output". Đồng hồ hệ thống hiển thị Nov 5 23:48.
  - Ảnh chỉ chứng minh GUI đã hiển thị. Nó không chứng minh hành vi D3/D4/D5.
- Tôi không kiểm được `.so` mà bt_navigator thực sự nạp lúc runtime ngoài phần artifact khai báo.

## RATIONALE
B1–B4 và phần M2 tự siết đều đóng đúng ý thiết kế, có test RED→GREEN và fixture dương tính. Không cần kết quả 3 vòng ở checkpoint này.

Tuy nhiên, N1 mở lại đúng loại lỗi mà tiêu chí cấm: thiếu hoặc mất dữ liệu dẫn tới PASS. Còn N2 khiến danh tính chứng cứ không đối chiếu được.

**Điều kiện kiểm lại:**
1. Diff sửa N1 trong `grand_tour_director.py` và `grand_tour_metrics.py`, kèm log RED→GREEN.
2. Chạy lại toàn bộ pytest và regression, có log mới.
3. Evidence manifest liệt kê đúng file có trong snapshot (N2), và `verification_commands.json` khớp với log (N3).
4. Nếu sửa xong mà không có thay đổi nào khác thì REVIEW sẽ được APPROVE.