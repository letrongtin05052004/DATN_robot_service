# BÁO CÁO BÀN GIAO ROS2 — NÉ VẬT CẢN TĨNH

Ngày chốt: 03/11/2026, múi giờ Việt Nam. Workspace: `/home/tinle/DATN/robot_service/ROS2`.

## 1. Kết luận nghiệm thu

**CHƯA PASS.** Đã có lượt né thùng hai chiều và về Home thành công, nhưng chưa giữ đầy đủ tốc độ bắt buộc và chưa có ba lượt đi–về liên tiếp đạt toàn bộ tiêu chí. Không bàn giao như bản sửa hoàn tất. Phạm vi đợt này ưu tiên né tĩnh; né người động chưa được nghiệm thu toàn cục.

Yêu cầu giữ nguyên: LiDAR-only; SmacPlanner2D → RotationShim/MPPI → CV tracking → velocity smoother → Collision Monitor. Tốc độ chạy/né 0,3–0,6m/s, đi thẳng 0,5–0,6m/s. User duyệt tăng tốc lại tối đa1,5s sau xoay tại chỗ thực sự. Không dùng grace để che dừng/chạy chậm ngoài điều kiện này.

## 2. Các phần đã hoàn thành

| Phần việc | Kết quả | Giới hạn |
|---|---|---|
| Collector tốc độ né tĩnh | Đo theo stamped odom, TF đúng thời điểm, lệnh trước mẫu, giới hạn thời gian gửi goal→nhận kết quả | Mới là hạ tầng đo, không sửa hành vi |
| Kiểm tính hợp lệ dữ liệu | Frame, finite, timestamp, thứ tự mẫu, thiếu TF và phủ thời gian; lưu lỗi/raw checkpoint trước kết quả | Không tuyên bố bag không mất gói chỉ vì không có warning |
| Ngoại lệ sau xoay | Opt-in tối đa1,5s, cần angular velocity thực cùng chiều lệnh xoay | Default audit cũ vẫn0; không miễn recovery/crawl |
| Sửa kế hoạch tham chiếu | Chọn latest observed global plan cùng lượt/map; cả receipt/header không vượt odom stamp; lưu chỉ số plan đã ghép | Chưa chứng minh controller đã nhận plan đúng thời điểm đó; không đổi ngưỡng hình học |
| Chẩn đoán native MPPI | Tối đa1Hz kiểm toàn batch1.800; native collision semantics, tốc độ đầu/cuối horizon, cost trước/sau CostCritic | Không có final optimizer weights hay toàn bộ cost từng critic |
| Replay nhận dạng LiDAR |1.955 frame tái lập được payload CV/body của bag đã phân tích | Chứng minh ca false positive cụ thể, không giải quyết mọi trường hợp người/thùng |

Kiểm chứng:146 Python tests PASS; runner helper và AST integration checks PASS; chẩn đoán C++ build PASS và phản biện độc lập PASS. Tất cả đều là bằng chứng cho đúng phạm vi kiểm tra, không phải PASS nghiệm thu robot.

## 3. Lượt đo cấu hình gốc + chẩn đoán native v2

- Hai goal thành công; điểm đích sai số7,3349cm, Home4,7091cm.
- Né qua thùng cả hai chiều, có đoạn gần0,59m/s.
- Độ hở nhỏ nhất footprint đã cộng padding với thùng:12,0104cm chiều đi;16,4926cm chiều về.
- Phủ tốc độ hợp lệ:2.114/1.834 mẫu; khoảng cách mẫu lớn nhất0,03/0,04s; không thiếu TF trong bộ đo.
- Audit FAIL: chiều đi crawl + straight_window2,18s; chiều về straight_window0s. Đây là kết quả bộ đo cũ giữ plan đầu; chưa sửa lại thành PASS sau khi đổi bộ đo.
- Startup có một progress abort rồi phục hồi. Không quan sát native `COSTDIAG FAIL_HEADER` trong lượt này.

Bằng chứng nguyên nhân: lúc83,187s, robot0,258m/s,1.800/1.800 quỹ đạo không va chạm tại điểm kiểm,1.185 quỹ đạo có tốc độ cuối cửa sổ≥0,3. Lúc84,193s robot0,192m/s, quỹ đạo nhanh còn có post-Cost minimum thấp hơn quỹ đạo chậm. Khi đứng gần0, các batch vẫn collision-free. Vì vậy không được kết luận tăng tốc bằng cách giảm phạt va chạm sẽ giải quyết lỗi. Cost trước/sau CostCritic chưa phải kết quả chọn lệnh cuối MPPI.

## 4. Các thử nghiệm bị loại

| Thử nghiệm | Kết quả | Xử lý |
|---|---|---|
| `rotate_to_heading_once:false` | Outbound timeout180 giây, không tới đích | Khôi phục đúng snapshot `true` |
| Phát body sớm, giữ theo lifetime tracker<0,4s | Replay9 early-cell samples/1.955 frames; global291,856 có body nhưng293,020 vẫn trống | Không đưa vào product; không nới bán kính/thời gian |
| `regenerate_noises:true` | Goal/Home thành công nhưng vẫn crawl, clearance chiều về giảm, cảnh báo chu kỳ tăng | Khôi phục đúng snapshot `false` |

Chi tiết noise trial: outbound1.332 mẫu, Home2.074 mẫu, coverage hợp lệ, maxgap0,03s. Crawl chiều đi62 mẫu; chiều về114 mẫu. Ví dụ gần thùng: chiều đi min0,120829m/s; chiều về min0,040822m/s. Pha sau xoay hết grace ở87,50s nhưng còn crawl sau mốc đó. Home clearance16,4926→12,2649cm; cảnh báo chu kỳ85→126. Đây là FAIL tiêu chí giữ candidate, dù startup progress abort giảm1→0.

## 5. Phần sửa còn dở — static cruise0,55m/s

Claude duyệt một bounded trial tận dụng helper cruise có sẵn. Ý định: khi không có track, cộng ưu tiên hữu hạn cho các quỹ đạo tiến gần0,55m/s; giữ gate goal>1,4m và hướng/path cosine>0,7. Không ép vx tối thiểu, không bỏ collision scoring. Không được gọi empty tracks là đường chắc chắn trống.

Hiện mới có:
- `predictive_gap.hpp`: thêm optional target mặc định0,40 để giữ hành vi dynamic cũ.
- `test_predictive_gap.cpp`: thêm kiểm thử target0,55, signed reverse, input guard và cửa sổ thời gian.
-75 standalone C++ tests PASS; so sánh default bitwise PASS cho2.001 giá trị tốc độ,5 horizons,5 dt và nonfinite speeds.

**Chưa có:** nhánh idle0,55 trong `predictive_critic.cpp`; file này vẫn đúng snapshot trước candidate. `check_static_cruise_idle.py` còn RED đúng vì hành vi chưa được nối. Chưa build toàn gói với candidate hoàn chỉnh, chưa phản biện và chưa có runtime trial.75 unit tests không đủ thay các bước này.

Gemini đã có tác vụ thành công ở các patch một dòng; các yêu cầu idle code cuối bị timeout/gián đoạn, không có response cuối để nhận công. Helper optional target sửa cục bộ; không ghi nhận Gemini là tác giả phần đó. User yêu cầu bàn giao nên dừng triển khai tiếp.

## 6. Trạng thái mã và runtime

| File/thành phần | Trạng thái |
|---|---|
| `src/adam_bringup/config/nav2_iuh_centered.yaml` | `rotate_to_heading_once:true`, `regenerate_noises:false`, vx_max0,59 |
| `scripts/dynamic_speed_guard.py` | Không đưa các ứng viên static body/leg filter vào |
| `scripts/test_dynamic_navigation.py` | Restart opt-in và latest-plan mode đã lưu; legacy default giữ nguyên |
| `tests/check_dynamic_scenarios.py` | Bộ kiểm restart/latest-plan đã lưu,146 PASS |
| `src/adam_corridor_controller/src/predictive_critic.cpp` | Có native diagnostics; chưa nối static cruise |
| `src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp` | Có thay đổi optional target còn thuộc candidate dở |
| `src/adam_corridor_controller/test/test_predictive_gap.cpp` | Có test candidate dở;75 standalone PASS |
| Gazebo/RViz | Đã dừng các phiên thuộc tác vụ; kiểm tra process theo partition: không còn |
| Robot/thùng/bag | Robot đã về Home trước dừng; thùng riêng đã remove ACK; bag đã đóng |
| Git | Chưa commit; phải giữ các thay đổi khác của workspace |

## 7. Việc người tiếp nhận phải làm

1. Đọc `HANDOFF_STATIC_20261103.md`, ledger `progress.md`, principal decision và gate static cruise.
2. Hoàn thiện hoặc loại rõ candidate dở. Snapshot3 file nằm trong `static_cruise_before.cpp`, `static_cruise_before.hpp`, `static_cruise_before_test.cpp`. Nếu rollback chỉ rollback phần candidate, không mất diagnostics/audit đã duyệt.
3. Nếu hoàn thiện: chạy actual idle check, unit/default comparison, build package và phản biện độc lập; kiểm nonempty stale/future tracks không vào static branch, shape/finite input, default dynamic không đổi.
4. Chạy một paired static trial bằng `environment_static_cruise.sh` đã chuẩn bị, domain82. Xác nhận full runtime params/library trước goal; dùng collector latest-plan đã duyệt, rawbag và đo clearance.
5. Chỉ giữ candidate khi toàn bộ gate PASS. Nếu FAIL khôi phục candidate; không tự sweep weight/target/noise. Muốn nghiệm thu cuối phải có3 paired runs liên tiếp với cùng cấu hình và đủ dữ liệu hợp lệ.
6. Sau né tĩnh mới nghiệm thu lại đầy đủ người đối đầu, cắt ngang, đứng chắn, đột ngột vào vùng nguy hiểm và rời vùng rồi về Home. Hiện chưa đủ bằng chứng PASS các ca đó.

## 8. Bằng chứng bàn giao

Tất cả đường dẫn dưới tương đối với workspace ROS2:
- `outputs/dynamic_avoidance_20261102/implementation/progress.md`
- `outputs/dynamic_avoidance_20261102/implementation/HANDOFF_STATIC_20261103.md`
- `outputs/dynamic_avoidance_20261102/implementation/static_native_v2_analysis.md`
- `outputs/dynamic_avoidance_20261102/implementation/static_noise_trial_analysis.md`
- `outputs/dynamic_avoidance_20261102/implementation/latest_plan_review.md`
- `outputs/dynamic_avoidance_20261102/implementation/static_native_source_review.md`
- `outputs/dynamic_avoidance_20261102/implementation/claude_static_cruise_decision.md`
- `outputs/dynamic_avoidance_20261102/implementation/static_cruise_runtime_gate.md`
- `outputs/dynamic_avoidance_20261102/live/static_native_v2*`: báo cáo, speed, trajectory, control, parameter dump và bag.
- `outputs/dynamic_avoidance_20261102/live/static_noise*`: cùng nhóm bằng chứng cho trial bị loại.

Tuyên bố bàn giao: chức năng đến đích và về Home đã quan sát thành công trong các lượt nêu trên; sửa lỗi tốc độ/né tĩnh chưa hoàn tất; né người động chưa nghiệm thu. Không có chứng nhận chạy robot thực tế từ kết quả này.
