# Nhóm người đi bộ ngẫu nhiên — triển khai và kiểm thử

Đã thay điều khiển một người theo vòng cố định bằng nhóm1–6người (mặc định4) trên dashboard. Các người có áo màu khác nhau. Nút Tạo nhóm/Cho nhóm đi bộ/Tạm dừng nhóm/Gỡ nhóm và Đổi ngẫu nhiên. Tạo/đổi nhóm chỉ khi ADAM đã dừng và kết thúc/hủy hành trình; nhóm mới luôn tạm dừng. Giữ điều khiển phòng/Home và ghi sai số.

Mỗi người dùng PRNG seed riêng, tự chọn đích mới **ở runtime**, A* trên grid vùng hành lang đo từ world và10fixture hiện tại, làm gọn đường bằng kiểm tra đoạn nhìn thẳng. Tốc độ đích ngẫu nhiên0,25–0,50m/s, tăng tốc0,45m/s², giảm khi cua; dừng0,5–3giây ở đích. Khi chặn lâu4–8giây, tự chọn/tìm lại đường. Không có danh sách điểm tuần hoàn định trước. Người chỉ đi trong phần hành lang có đường thông, tránh tường/vật tĩnh, nhường người khác và ADAM. Các vật tĩnh đang chặn nhánh được giữ nguyên, không xóa để làm phép thử dễ hơn.

Plugin **WanderV6/libadam_dynamic_wander_v6.so** là thư viện riêng, giữ PersonV5/MotionV2 để tái lập thử cũ. Gait theo quãng đường, pause đóng băng vị trí và động tác; colliderR0,25m,cao1,74m. Seed và grid lưu crowd_latest.json/crowd_<timestamp>.json. Dữ liệu world NPC dùng cho **hành vi người và audit**; guard/MPPI của ADAM vẫn chỉ nhận LiDAR/TF/odom/costmap. Không publish cmd_vel trực tiếp, không bù định vị hoặc teleport ADAM.

## Kiểm tra nhóm

`crowd_probe.json`:4người, seed3103101, **66.33giây mô phỏng**, mỗi người di chuyển 8.19–19.41m, đã có nhiều lần chọn lại đích. Pause/resume qua cùng worker của dashboard đạt, không tăng elapsed hoặc đổi pose khi dừng. Contact robot0.

`geometric_clearance.json`: kiểm tra độc lập thân tròn người với collision tường/10fixture và nội suy các cặp người về cùng sim stamp. Hở tường/vật tĩnh nhỏ nhất **22.14cm**, hở giữa hai người nhỏ nhất **44.54cm** trong đoạn probe. Không chỉ dựa contact physics0 vì collision giữa hai model static có thể không được physics phát contact.

## Lượt điều hướng cuối

`nav_run02`: Home setup → X03.02A → PTN Đo lường → Home,4người ngẫu nhiên cùng hoạt động. **PASS**, đủ3đích yêu cầu, Nav2 SUCCEEDED và |ΔX|,|ΔY|<15cm ở mỗi đích. Hở footprint bảo thủ ADAM0,54×0,52m với thân ngườiR0,25 nhỏ nhất **72.84cm**, robot contact với người0. Tất cả mô hình cố định gồm HOME ROBOT giữ nguyên trước/sau lượt.

Đã có gặp người ngược chiều trong hành lang Đông: ADAM nhường, người đổi đường và robot tiếp tục tới phòng. Đây là nhiều người chạy đồng thời trên map; lượt này chưa kiểm chứng nhiều người đồng loạt cắt sát quanh robot.

Tọa độ và sai lệch **cm**, yaw **độ**, Δ=thực tế−đặt, số chốt từ Gazebo sau khi đứng yên. Mọi Z đặt0, Z thực khoảng−2,10×10⁻⁷cm (sai số số học mô phỏng); CSV gốc giữ nguyên số đầy đủ.

| Đích | X đặt | X thực | ΔX | Y đặt | Y thực | ΔY | Δyaw ° | Recovery |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Phòng Phó Trưởng Khoa A (X03.02A) | -125.00 | -121.03 | +3.97 | +1102.50 | +1102.29 | -0.21 | -0.05 | 1 |
| PTN. Đo Lường (X03.10) | +1103.50 | +1103.40 | -0.10 | +625.00 | +628.16 | +3.16 | -0.23 | 16 |
| Trạm xuất phát Homing | +800.00 | +805.13 | +5.13 | +1050.00 | +1056.13 | +6.13 | +0.22 | 0 |

Dữ liệu đối chiếu `target_actual.csv`; toàn bộ session: `docs/random_crowd_20261031/nav_run02/sessions/20261031_135733_750276`. Mỗi người có thư mục trajectory.csv, planned_paths.json, speed_guard_states.json và metrics.json. Đo khoảng hở dùng robot pose nội suy về stamp người; không lấy khoảng cách từ marker odom làm sai số.

## Lượt chưa đạt và sửa

`nav_run01` FAIL: robot dừng tạiX≈−3,02m, dù người gần nhất còn vài mét; guard dự báo đường người có thể quét qua robot trong20giây đã ra gần-dừng quá sớm. Sau20giây không tiến triển, dashboard hủy goal và tựHome. Runner cũ chờ kết thúcHome50giây thực quá ngắn khi mô phỏng chậm, đã hủyHome; Audit.save cũng lỗi khi mẫu trướcgoal có goal_distance=None. Raw CSV/events/log lỗi giữ nguyên; worker idle được kết thúc sau khi xác nhận robot đứng yên.

Đã sửa: vật đang tới từ xa chỉ giảm xuống0,30m/s; gần-dừng0,001m/s khi khoảng cách<2,5m và thời gian tiếp cận<8giây. Các cơ chế scan/costmap/collisionmonitor vẫn bật. Cập nhật test cho vật xa và gần. Runner chờ tựHome tối đa300giây thực, xử lý mẫu chưa cógoal, luôn kết thúc/ghi lỗi khi metrics lỗi. Lượt02 tự đi vềHome setup bằng Nav2 rồi chạy cấu hình giữ nguyên trong toàn lượt, không reset robot pose.

## Verification và giới hạn

Build adam_dynamic_obstacles/adam_bringup PASS; CTest ba package PASS. Unit C++ kiểm tra grid/path/không cắt tường/chặn người/replay và đích thay đổi. Python random crowd7casePASS, dynamic13casePASS, dashboard10casePASS, manual31casePASS. `widget_test.json` kiểm tra widget số người, pause/resume/randomize và nútHome độc lập; kiểm tra nút thật phiên đang mở ghi riêng live_button_test.json. Nguồn ghi SHA256 trong source_manifest.json.

Còn hạn chế: PTN Đo lường cần16recovery và chờ; chưa tối ưu độ mượt. Đây là hành vi chọn mục tiêu ngẫu nhiên/nhường cơ bản, chưa là social navigation đã hiệu chỉnh theo người thật. Đã chạy chuyển động/điều hướng với4người, chưa xác nhận mọi seed,6người di chuyển, nhiều người cắt ngang đồng thời hoặc tốc độ người nhanh hơn0,50m/s. Grid dùng world/10manifest hiện tại; chưa tự cập nhật vật tĩnh người dùng di chuyển tay trong Gazebo. Chưa chạy phần cứng.

Hướng dẫn vận hành: HUONG_DAN.md. Sau kiểm thử robot tạiHome, nhóm tạm dừng để người dùng tự bật; không mở thêm Gazebo/Nav2 trùng domain74/partition adam_manual_validation_20261031.

## Trạng thái bàn giao cuối

Runtime cuối PASS trong runtime_final.json:4người đang tạm dừng,1guard mới,Nav2 active,10vật tĩnh và HOME ROBOT giữ nguyên,world/map hash giữ nguyên. Đã bấm chính widget của dashboard để chạy rồi tạm dừng cả4người; events của phiên mới và live_button_test.json đều xác nhận PASS. Ảnh dashboard.png đã xem và bố cục đầy đủ. Dữ liệu tay mới: `/home/tinle/DATN/robot_service/ROS2/outputs/manual_room_tests/20261031_140402_042060`.
