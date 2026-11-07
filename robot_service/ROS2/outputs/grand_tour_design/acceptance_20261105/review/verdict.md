```text
CHECKPOINT: REVIEW
VERDICT: REQUEST_CHANGES
REVIEWER: Claude Code
MODEL: claude-opus-5-5
REVIEW_ID: grand-tour-review
SOURCE: source_manifest_sha256 = 1c6cd1d05e1b0792bd95e5212c6b392ee56fe4905eba979b24db2c6c0e94d405 (bên gọi cung cấp, tôi không tính lại)
EVIDENCE_MANIFEST_SHA256: 7cf49787ee1d72d5fdc69c5cfde32518508918852be2b5e41c3d1831778e7fef (bên gọi cung cấp, tôi không tính lại)
```

Lượt này là retry, không dùng tool. Verdict dựa trên những gì đã đọc ở lượt trước: diff.patch, các file nguồn đã sửa, các hàm khóa trong `test_dynamic_navigation.py`, `random_static_obstacles.geometry`, world SDF (một phần) và các log chứng cứ.

**Kết luận ngắn:** Hướng sửa đã đáp ứng phần lớn F1–F11 của ARCHITECTURE:
- Không còn retry, không còn gán cứng `contacts`/`recoveries`.
- Pose lấy từ world (Pose_V) cho cả robot và director.
- Cleanup chỉ dừng process group do runner tạo.
- D2 đi vòng qua hộp, có validator đoạn↔hộp.
- Cửa sổ 0.5 s của DetourGate đúng thiết kế.

Còn **1 lỗi chắc chắn làm FAIL oan mọi vòng (B1)**, **1 lỗ hổng về provenance khi triển khai binary (B2)**, và **thiếu test dương tính (B3)**. Chưa được khóa manifest hay chạy chính thức.

## FINDINGS

**B1 — BLOCKER (FAIL oan có tính quyết định): M5 loại dòng ở đầu mỗi chặng.**
- Vị trí: `grand_tour_metrics.py`, khối `speed_rows` (`if not command_fresh and (... or goal_distance_m>.6): continue`) và `if len(speed_rows)!=len(rows): paired_speed_data_missing`.
- Cách tái hiện:
  - Sau `goal_sent`, robot đứng yên trong lúc planner/controller chưa phát `/cmd_vel_nav`.
  - Lúc này `goal_distance` (khoảng cách hình học trước feedback đầu tiên) > 0.6 nên dòng bị loại.
  - Số dòng không khớp, sinh `paired_speed_data_missing`, M5 FAIL.
  - Việc này xảy ra ở mọi chặng và mọi vòng.
- Cùng cơ chế: nếu topic `/cmd_vel_nav` không tồn tại trong launch thì mọi dòng đang chạy đều bị loại.
- **Sửa (chỉ trong `grand_tour_metrics.py`):**
  - Không loại dòng vì thiếu lệnh. Giữ dòng với `nav_v=nav_w=None`.
  - `speed_audit` đã xử lý None: không coi là turn. Start grace 1.5 s vẫn giữ nguyên.
  - Nếu robot kẹt thật thì vẫn bị bắt là crawl, nên không mở PASS giả.
  - Chỉ loại dòng khi thiếu cặp map/odom (stamp lệch > 0.30 s), và việc loại đó vẫn tính là lỗi dữ liệu.

**B2 — HIGH (provenance): Chưa chứng minh fix DetourGate đã được triển khai vào runtime, và chưa có hash của file khóa sau build.**
- `build.log` chỉ build target `adam_detour_gate_bt_node` qua `--cmake-target`. Log không cho thấy bước install.
- Colcon cảnh báo package đã có trong `install/` của chính workspace.
- gtest biên dịch trực tiếp từ header, nên chỉ chứng minh logic, không chứng minh binary mà bt_navigator nạp.
- `protected_baseline.json` chỉ có giá trị *trước*. Không có file kiểm *sau* build/test, kể cả sau lần chạy full package (116 test).
- **Điều kiện:**
  - Ghi sha256 và mtime của `install/.../libadam_detour_gate_bt_node.so`. mtime phải mới hơn lúc sửa header.
  - Chỉ ra đường dẫn plugin mà BT XML/YAML thực sự nạp.
  - Ghi hash và mtime sau build của YAML và 2 file `.so` khóa, so với baseline.
  - Đưa tất cả vào manifest T7.

**B3 — HIGH (test chỉ có phía âm): Không có fixture nào chứng minh bộ chấm *có thể* PASS.**
- Cả 3 test metrics mới đều kỳ vọng REJECT. Vì vậy các lỗi FAIL oan như B1 không bị phát hiện.
- **Sửa trong `tests/test_grand_tour_metrics.py`:** thêm một fixture tổng hợp đầy đủ, nhất quán, và assert `overall_pass=True`. Fixture cần có:
  - pose world + map + odom + `cmd_vel_nav`, mỗi chặng có một khoảng đầu chưa có lệnh;
  - plans có phase;
  - telemetry actor đủ cho D1–D5;
  - attempts/result hợp lệ.
- Thêm các mutation đơn lẻ, mỗi cái phải FAIL:
  - thiếu một dòng map;
  - robot đứng yên quá start grace;
  - clearance hộp 0.09;
  - home 10.01;
  - actor skew 0.31.
- Fixture phải gọi `geometry()` thật để chứng minh `wall_min > 0.10` tại tâm hành lang. Lý do: tôi chưa xác nhận được link `ceiling` có collision box hay không. Nếu có, M2 sẽ = 0 ở mọi vòng.

**B4 — MEDIUM (FAIL oan): Thời điểm `actor_removed` được ghi *sau* RPC remove.**
- Vị trí: `grand_tour_director.py`, khối remove.
- Các dòng nằm giữa lúc model bị xóa thật và lúc event được ghi có `motion/state` cũ (> 0.30 s). Chúng bị đưa vào `skew`, nên `validity=False` (D3/D4/D5).
- **Sửa:**
  - Director ghi `actor_remove_requested` *trước* khi gọi `remove`.
  - `event_audit` cắt cửa sổ tại mốc sớm nhất trong hai mốc `remove_requested` và `removed`.

**M1 — MEDIUM (phải khai báo trước khi khóa, không bắt buộc sửa code):**
- **D3:** code bắt buộc robot *dừng* (≤0.05 m/s) khi người đứng. Nếu robot vượt ngay qua khe 1.195 m mà không dừng thì bị FAIL `following_headway_or_stop_unobserved`. Ghi trong manifest cách hiểu đã chốt. Tôi đề xuất: headway ≥1.0 chỉ áp dụng *nếu* robot dừng; nếu không dừng thì không được có mẫu nào có along-gap < 1.0 trong lúc người đứng.
- **M4:** `recoveries==0` chặt hơn DESIGN ("ngoài Wait"). Khai báo đây là cách chặt hóa có chủ đích, hoặc tách đếm riêng Wait.
- **D2:** route mới làm người đi sát tường Bắc (y=11.8), khác "dọc tâm" trong DESIGN. Ghi rõ là đã điều chỉnh.

**M2 — MEDIUM (bằng chứng pilot trước khi khóa, theo DESIGN §7.3):**
Lưu trong thư mục pilot:
- tần số `motion/state`, và việc topic này vẫn phát khi actor bị disable (cửa sổ `onset−1 s` phụ thuộc vào điều này);
- topic `/cmd_vel_nav` tồn tại;
- độ lệch world−map tại Home (F2);
- `pgrep -af` trước/sau cleanup (F8).

**LOW:**
- Director gọi `shutdown()` hai lần (signal handler và `finally`).
- `gz.subscribe` trong director không kiểm tra giá trị trả về.
- `wait_for_service` không spin node, nên có thể tạo khe trajectory ngắn.

Các mục LOW không chặn, sửa nếu tiện.

**Ghi chú (không chặn):**
- Logic deque 0.5 s đúng: giữ mẫu mới nhất có tuổi ≥0.5 s, giữ nguyên trạng thái khi chưa có tham chiếu, xóa khi `!cond_b` hoặc `reset` hoặc thời gian lùi.
- Trong 0.5 s đầu của hold, thời gian bị tính là đứng yên. Như vậy là bảo thủ, chấp nhận được.
- Giới hạn đã biết: nếu nearest-body đổi danh tính thì v sẽ sai.
- `event_path` có chiều đúng cho cả CCW và CW ở 4 hành lang.

## CRITERIA

| ID | Trạng thái | Chứng cứ |
|---|---|---|
| SCOPE_5+2_FILES | PASS (theo diff) | diff.patch chỉ chạm 5 file nguồn và 2 test được duyệt |
| PYTEST_25 | PASS | pytest_step1.log, 25 passed; rootdir là workspace live, gắn snapshot qua hash test |
| REGRESSION_11 | UNKNOWN | regression_green.log 11 passed; file test nằm trong outputs, không có trong snapshot nên tôi không đọc được |
| GATE_RED→GREEN | PASS có giới hạn | gate_red/green.log; `gate_rate_regression.cpp` không có trong snapshot |
| GTEST_16 / PKG_116 | PASS | colcon_test.log, colcon_package_results.log |
| GATE_DEPLOYED_RUNTIME | UNKNOWN | B2 |
| LOCKED_YAML/.so_POST | UNKNOWN | chỉ có baseline (B2) |
| S1–S8_UNCHANGED | UNKNOWN | lời khai của Codex, không có artifact so sánh trong evidence |
| M1 home ≤10 và axis <15 | PASS (logic) / NOT_RUN | code và test radial |
| M2 ≥0.10 hộp/người/tường | NOT_RUN; logic có rủi ro | B3 (ceiling) |
| M3 ≤1.15·L0 | NOT_RUN | L0 theo polyline, logic đúng |
| M4 | NOT_RUN | M1 (Wait) |
| M5 | FAIL (logic) | B1 |
| E-valid, D1–D5 | NOT_RUN; rủi ro FAIL oan | B4, M1 |
| CLEANUP_SCOPE | PASS (code) / UNKNOWN (runtime) | `stop_process` dùng killpg; thiếu pgrep log |
| MANIFEST/FREEZE/3 vòng/ledger | NOT_RUN | T7–T9 chưa thực hiện |
| A1 / A2 / B2 global | UNKNOWN (mở) | Không duyệt hợp đồng tổng |

## LIMITATIONS
- Không chạy lệnh, không tính hash. Mọi hash đều lấy từ bên gọi.
- Không đọc được `test_handover_regressions.py` và `gate_rate_regression.cpp` (nằm ngoài snapshot).
- Chưa xác nhận link `ceiling` trong SDF có collision box hay không.
- Không xác minh được remap `/cmd_vel_nav` trong launch, tần số của plugin actor, hay hành vi install của `--cmake-target`.
- Mọi nhận định runtime đều suy ra từ code. Chưa có run nào.

## RATIONALE
REQUEST_CHANGES vì B1 sẽ làm M5 FAIL ở mọi vòng dù robot chạy đúng, và B2 chưa chứng minh binary đã sửa thực sự chạy trong Nav2. Cả hai đều phải đóng trước khi khóa manifest.

Điều kiện để review lại:
1. Diff sửa B1 và B4 (trong `grand_tour_metrics.py` và `grand_tour_director.py`).
2. Fixture dương tính kèm mutation (B3), cùng log pytest mới.
3. Bằng chứng triển khai và hash sau build (B2).
4. Manifest nháp ghi các khai báo ở M1.
5. Log pilot theo M2.

Codex triển khai, Claude kiểm lại trên snapshot mới.