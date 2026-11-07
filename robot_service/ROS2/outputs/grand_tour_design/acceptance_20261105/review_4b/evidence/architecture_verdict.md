Tôi chỉ đọc snapshot, không ghi file và không chạy lệnh. Hàm hash do tôi không tự tính được nên các giá trị SHA256 lấy nguyên từ bên gọi.

```text
CHECKPOINT: ARCHITECTURE
VERDICT: REQUEST_CHANGES
REVIEWER: Claude Code
MODEL: claude-opus-5-5
REVIEW_ID: grand-tour-architecture
SOURCE: source_manifest_sha256 = adc3ba8665a2588e830304293aec980eb003213c325f1bfb7b48ea767dc7ee8a (do bên gọi cung cấp, tôi không tính lại)
EVIDENCE_MANIFEST_SHA256: 6e62a165a85192fc4682b12509138e9f6c26cde213b31dd968bfcf6c50d6378d (do bên gọi cung cấp, tôi không tính lại)
```

**Kết luận ngắn:** Hướng đi của handover (5 file) là đúng. Nhưng làm đúng như handover ghi thì sẽ vướng 3 việc: (1) mâu thuẫn với các test không được sửa, (2) bộ chấm vẫn cho PASS khi thiếu dữ liệu, (3) một số chỗ handover mô tả sai. Codex có thể bắt đầu Bước 1 theo các task đã điều chỉnh ở dưới. Riêng quyết định ở F1 phải được người dùng ghi nhận trước Bước 2 (khóa manifest).

## FINDINGS

**F1 — CRITICAL: Bỏ P09_HomeApproach làm 2 test bị khóa FAIL.**
- `tests/test_grand_tour_scenario.py:17` yêu cầu R1 có 10 checkpoint. `:32` yêu cầu R3 có 11.
- Bỏ điểm tiếp cận thì R1 còn 9, R3 còn 10, nên 2 test này FAIL.
- Thêm `test_audit_pass` sẽ FAIL theo chủ đích (người dùng đã chấp nhận). Kết quả dự kiến: **18 PASS / 3 FAIL**, không phải 21.
- Handover còn nhắc "P10_CW_NE", nhưng điểm này không tồn tại. CW có `P02_CW_NE`, và điểm cuối trước Home là `P09_CW_North (0, 11.025)`.
- **Điều kiện:** người dùng chọn một trong hai, ghi vào manifest trước Bước 2:
  - (a) ghi trước rằng 3 test này dự kiến FAIL, kèm lý do; không dùng skip hay xfail.
  - (b) cho phép sửa test (thành file thứ 6).
- Không được giữ đủ số checkpoint bằng một điểm giả.

**F2 — HIGH: Nguyên nhân "sai số ảo 2–4 cm do map↔world" mới là giả thuyết, chưa có bằng chứng.**
- Đổi sang lấy pose từ `dynamic_pose/info` là đúng cho clearance, vì hộp và người đều nằm trong frame world.
- Nhưng làm vậy thì M1 sẽ đo sai số vật lý, gồm cả drift của AMCL. Sai số Home có thể không giảm.
- Các metric bị khóa lại tính trong frame map/plan: `path_frame_row` (`test_dynamic_navigation.py:39`) và `speed_audit` (plan có `frame=='map'`).
- **Điều kiện:** mỗi dòng log phải có cả pose world lẫn pose map (TF, kèm stamp; loại dòng nếu lệch > 0.30 s).
- Preflight phải chứng minh map trùng world: origin trong map yaml, pose spawn và initial pose, độ lệch world−map lúc ở Home.
- Báo cáo `error_world` và `error_map` song song, giống `run_long_static_test.py:211`.

**F3 — HIGH: Một số tiêu chí đang PASS dù không có dữ liệu.**
- `run_grand_tour.py:292-293` gán cứng `contacts: 0` và `recoveries: 0`.
- Retry ở `:233-263` che mất lần fail hoặc timeout đầu tiên.
- `grand_tour_metrics.py:144` chỉ lấy 1/5 số mẫu khi tính clearance.
- **Điều kiện:**
  - recoveries lấy từ `feedback.number_of_recoveries`, như `run_long_static_test.py:156`.
  - Ghi lại mọi attempt. Có retry hoặc timeout thì M4 = FAIL.
  - Không có cảm biến contact, nên M2 phải dựa trên clearance đo được với hộp, người (`circle_clearance`, radius 0.25) và tường (từ ảnh map đã chép vào thư mục run). Phần nào không đo được thì là UNKNOWN, và vòng đó không được PASS.
  - Dùng toàn bộ mẫu.

**F4 — HIGH: Thiếu telemetry của actor, nên chưa gọi được các hàm bị khóa.**
- Các hàm này cần mỗi dòng có: `sim_s, proxy_sim_s, proxy_x/y, proxy_present, speed_mps, x, y, yaw, goal_distance_m, nav_v, nav_w, angular_speed_rps, phase`, cùng `/plan` (có stamp header và phase) và các event brake/collision_monitor.
- **Điều kiện:** runner lấy robot và mọi actor từ cùng một message `Pose_V`, dùng chung một stamp, để sync hợp lệ thật chứ không phải ép.
- Tách dòng theo actor dựa vào cửa sổ trong `events.jsonl`.
- Ghi `/plan`, `/dynamic_speed_guard/state`, `/collision_monitor_state`, và `distance_remaining` từ feedback (dùng làm goal_distance).

**F5 — HIGH: Hàm bị khóa có chỗ tự cho PASS, và D4 bị gắn với hình học của Case 4.**
- `following_yield_metrics` (`:362-365`, `:382-383`) và `balcony_yield_metrics` (`:433-436`, `:453-454`): không phát hiện được start/clear/resume thì tự lấy mặc định và vẫn `pass=True`.
- Điều kiện clear của balcony gán cứng `px<=6.13 / px<7.8` (`:431`), giả định người đi về phía Tây tới x≈6.9. Điều này sai với D4 ở R1/R2 (người đi về phía Đông, từ 7.5 tới 11.035).
- **Cách điều chỉnh, chỉ trong `grand_tour_metrics.py`:**
  - Vẫn gọi nguyên hàm bị khóa và báo kết quả. PASS của chúng chỉ là điều kiện cần.
  - Tự phát hiện mốc block/follow/clear/resume dựa trên độ tiến `s` dọc plan (không phụ thuộc chiều). Phát hiện ra giá trị mặc định thì FAIL.
  - D4 ở R1/R2: ghi trước là "hàm bị khóa NOT_APPLICABLE vì sai hình học"; áp tiêu chí DESIGN (0.765, |Δyaw|<90°).
  - D3: headway ≥1.0 m khi người đứng, vượt xong ≤15 s.
  - D2/D5: không crawl, kiểm bên vượt theo một định nghĩa ghi trước.
  - Hộp: không dừng quá 2 s.
  - E-valid: actor di chuyển ≥0.3 m và robot vào trong 3 m của actor.

**F6 — MEDIUM: Đường đi của D2 xuyên qua hộp.**
- R1/R2: D2 đi theo tâm hành lang y=11.025 từ x=-2/-3 tới 6.5, xuyên qua S1 (2.0, 11.025).
- R3: D2 đi từ -2 tới -8, xuyên qua S2 (-6.0).
- DESIGN yêu cầu đường đi của người cách hộp ≥ 0.10 m; validator (`grand_tour_scenario.py:549-565`) chỉ kiểm điểm spawn.
- **Điều kiện:**
  - Validator kiểm khoảng cách từ đoạn đường đi tới polygon hộp phải ≥ radius + 0.10.
  - Sửa waypoint của D2 (hộp giữ nguyên).
  - Thêm một mutation test để chứng minh validator bắt được vi phạm.

**F7 — MEDIUM: Không dùng thẳng được "go('home')" của Backend.**
- `manual_room_test.Backend` gắn với GUI, registry và file BT XML.
- Nó refresh costmap *sau* khi về Home (`refresh_after_home`, `:280`).
- **Điều kiện:** chặng cuối gửi NavigateToPose tới `scenario['home']`. Trước đó, khi robot đứng yên, gọi `ClearEntireCostmap` cho cả local và global theo mẫu `:293-311`: phải có ack cả hai và grid mới sau ack, ghi event.
- Đo sai số Home bằng `settled()` (đứng yên 1.5 s, `run_long_static_test.py:143-150`), thay cho `sleep(0.5)`.

**F8 — HIGH: Cleanup bằng pkill quá rộng.**
- `kill_partition_procs` (`run_grand_tour.py:50-53`) gửi SIGKILL toàn máy với `-f` cho các mẫu `nav2_`, `ffmpeg`, `grand_tour_`, `gz sim`.
- `grand_tour_` khớp cả đường dẫn `outputs/grand_tour_acceptance_*`. Vì vậy mọi wrapper `bash -c ... | tee outputs/grand_tour_acceptance_*/...`, lệnh `tail -f` hay công cụ giám sát của Codex đều bị giết, kể cả trường hợp tự giết chính runner.
- Cleanup không giới hạn theo ROS_DOMAIN_ID hay GZ_PARTITION.
- **Điều kiện:**
  - Chỉ dừng các process group mà runner tự tạo.
  - Nếu vẫn quét, chỉ giết process có `/proc/<pid>/environ` khớp GZ_PARTITION/ROS_DOMAIN_ID, và loại trừ `os.getpid()` cùng các process cha.
  - Preflight lưu `pgrep -af` trước/sau cleanup cho từng mẫu, cùng chuỗi process cha của runner.

**F9 — MEDIUM: Chấm lại offline các lần chạy cũ.**
- `grand_tour_metrics.py:247` dùng `generate_scenario` mà không import, nên chạy CLI là gặp NameError.
- **Điều kiện:**
  - Chấm theo `scenario.json` có sẵn trong từng thư mục run, không sinh lại.
  - Các run cũ không có telemetry actor hay pose world, nên tiêu chí D thì UNKNOWN, không được PASS.

**F10 — MEDIUM: Tham số chấm điểm và cấu hình chạy chưa được ghi trước.**
- M3 dùng `nominal_len=94.5` gán cứng, trong khi docstring ghi 108.7. L0 phải tính theo polyline checkpoint của từng chiều, và ghi trước.
- M4 cần định nghĩa mốc đầu/cuối (gửi goal đầu tiên → đo xong Home).
- M5 = `speed_audit(plans=...)` (không crawl ngoài các cửa sổ miễn trừ) và có đoạn ≥3 s ở ≥0.5 m/s.
- Runner khởi động lại simulator ở *mỗi* vòng, lệch với "1 phiên Nav2" ở DESIGN §3. Phải khai báo rõ.
- Director tự sinh lại scenario (`grand_tour_director.py:244`). Cần đổi để director và runner cùng đọc một file JSON R1–R3 đã sinh và hash trước.

**F11 — MEDIUM: Cửa sổ vận tốc 0.5 s cho DetourGate (`detour_gate_logic.hpp:277-292`).**
- Lỗi hiện tại: BT chạy 20 Hz, body cập nhật 8 Hz, nên ở các tick lặp lại vị trí cũ thì v=0 và hold bị tính là đứng yên.
- **Thiết kế:**
  - Mỗi tick có cond_b thì đẩy `(now, s_along)` vào một deque.
  - Lấy mẫu tham chiếu là mẫu *mới nhất có tuổi ≥0.5 s*, tính v trên khoảng đó.
  - Nếu chưa có mẫu tham chiếu thì giữ trạng thái cũ (ban đầu là false).
  - Xóa deque khi `!cond_b`, khi `reset()`, hoặc khi thời gian bị lùi.
- Thiết kế này giữ đúng hành vi của các gtest hiện có dùng cập nhật thưa: tôi đã lần theo `:333-427`, các mốc 1→10→15 s và 4→10→16.5 s vẫn cho kết quả như cũ.
- **Điều kiện:**
  - gtest mới đặt trong outputs, biên dịch độc lập với header: 20 Hz kèm body 8 Hz ở 0.35 m/s, hold phải được giữ quá 12 s (code cũ phải RED); body đứng yên ở 8 Hz phải nhả sau hơn 12 s.
  - `colcon build` và `colcon test` của `test_detour_gate` phải PASS.
- Giới hạn đã biết: nếu nearest-body đổi danh tính, v sẽ bị sai.

**F12 — INFO: Các chặn cũ vẫn mở.**
- A1, A2, B2 và việc chạy lại offline 122 run (DESIGN §6.1) chưa đóng. Không có APPROVE nào cho hợp đồng tổng.
- Grand Tour không thay được B2.

## TASK CHO CODEX (theo thứ tự)

- **T0 Preflight (chưa sửa code):** log pgrep và chuỗi process cha (F8); bằng chứng map↔world (F2); hash YAML, 2 file `.so` và tham số 8 hộp; ghi quyết định F1.
- **T1 `detour_gate_logic.hpp`:** theo F11.
- **T2 `grand_tour_scenario.py`:** bỏ điểm tiếp cận (theo F1); D2 spawn (-2.0, 11.025) ở R1/R2, kèm sửa route theo F6; validator đường đi↔hộp.
- **T3 `grand_tour_director.py`:** pose từ `dynamic_pose/info`; đọc JSON được truyền vào; log vị trí actor.
- **T4 `run_grand_tour.py`:** pose world + map; telemetry theo F4; recoveries và attempt; dock Home theo F7; `settled()`; `--no-video`; cleanup an toàn.
- **T5 `grand_tour_metrics.py`:** ngưỡng `home≤10 VÀ |x|,|y|<15` cm, clearance ≥0.10 (hộp, người, tường); gọi hàm bị khóa kèm lớp chống mặc định (F5); D1–D5 và hộp; L0 theo chiều; UNKNOWN khi thiếu dữ liệu; sửa CLI.
- **T6:** test mới trong outputs, trong đó có case "telemetry giả, thiếu actor" phải bị REJECT; chạy pytest (dự kiến 18/3, đúng theo F1); build và gtest.
- **T7 Khóa manifest:** 5 file (hash + mtime), JSON R1–R3, criteria, lệnh chạy, kết quả test dự kiến, `locked_at` thật. Sau khi chạy, kiểm lại hash.
- **T8 Chạy:** R1→R2→R3 chạy liên tục. Ghi sổ mọi attempt; có FAIL hoặc hủy thì đếm lại từ đầu.
- **T9 Bảng minh bạch:** 9 run cũ (chấm lại offline, theo F9) cộng mọi attempt mới.

## CRITERIA (thời điểm kiến trúc)

| ID | Trạng thái | Chứng cứ / lý do |
|---|---|---|
| BASELINE_PYTEST_21 | UNKNOWN | Log ghi 21 passed, nhưng `rootdir` là workspace live; 3 file test trong log không có trong snapshot; không gắn được với source manifest. |
| PREFLIGHT_CLEANUP_SCOPE | FAIL | Theo F8, xác định bằng đọc code. |
| M1 Home ≤10 cm và axis <15 cm | NOT_RUN | Code hiện tại lỏng hơn ngưỡng (`:127`). |
| M2 clearance ≥0.10 (hộp, người, tường) | NOT_RUN | Code hiện tại 0.05, contacts gán cứng. |
| M3 ≤1.15×L0 | NOT_RUN | L0 chưa định nghĩa. |
| M4 không recovery, không timeout, ≤420 s | NOT_RUN | Recoveries gán cứng. |
| M5 speed_audit | NOT_RUN | |
| E-valid, D1–D5, S1–S8 | NOT_RUN | Chưa có telemetry actor. |
| DETOUR_WINDOW_0.5s và gtest | NOT_RUN | |
| FREEZE / MANIFEST / 3 vòng liên tiếp / ledger | NOT_RUN | |
| A1 / A2 / B2 | UNKNOWN (mở) | |

## LIMITATIONS
- Không đọc được: map yaml/pgm, world SDF, launch, `dynamic_scenarios.py` (chi tiết TransportClient), `adam_manual_core`, các file test yield_latch/headway, file build `.so`.
- Không chạy lệnh, không tính hash, không xem ảnh hay video.
- Các nhận định về hành vi runtime (sai số Home, drift, xung đột tần số) đều suy ra từ code, chưa được đo.

## RATIONALE
Hướng sửa đúng ở các điểm: pose world, ngưỡng cứng, cửa sổ vận tốc, bỏ chặng tiếp cận ngắn. Nhưng nếu làm đúng nguyên văn handover thì sẽ:
- (a) phá các test bị khóa mà không có quyết định của người dùng;
- (b) vẫn cho PASS khi thiếu dữ liệu (contacts/recoveries gán cứng, hàm bị khóa tự lấy mặc định, D4 sai hình học);
- (c) có nguy cơ cleanup tự giết runner;
- (d) gán nguyên nhân sai số Home khi chưa có bằng chứng.

Codex có thể bắt đầu từ T0–T6. Đợt REVIEW kế tiếp cần: diff của 5 file, log preflight, quyết định F1, kết quả pytest, build và gtest, cùng manifest đã khóa trước lúc chạy.