# Vật cản động ADAM - báo cáo kiểm thử

## Cấu hình được kiểm tra

- Gazebo Harmonic, ROS2 Jazzy; map/world hiện tại giữ nguyên. 10 khối tĩnh được đối chiếu trước/sau mỗi run; không xóa để làm bài thử dễ hơn. Không chạy SLAM cùng AMCL.
- Model người dạng trụ có visual + collision (R=0,22 m, cao thân 0,90 m); plugin Gazebo cập nhật vị trí liên tục theo simTime. Đây là proxy có kịch bản, không phải người có hành vi tự tránh robot. Không chỉ dùng animation không có collision.
- LiDAR → ghép TF đúng stamp (hàng đợi tối đa0,35s) → cụm bề mặt cong / fit bán kính proxy / đối chiếu map tĩnh → xác nhận vận tốc trong odom. Không có vị trí Gazebo trong guard hoặc controller. Ground truth chỉ dùng đo sai số, khoảng hở và chọn thời điểm phát kịch bản crossing.
- Khi quỹ đạo vật có thể quét qua vị trí robot: giới hạn sớm qua Nav2 SpeedLimit (0,001 m/s tương đương gần dừng; 0 có nghĩa không giới hạn). Khi cắt ngang: có thể giới hạn0,08m/s; tiếp cận khác0,30m/s. Giữ tốc độ đường trống tối đa0,60m/s. Tốc độ thấp khi nhường là chủ ý.
- RPP/căn giữa hành lang vẫn dùng bình thường và khi tới gần đích; MPPI được chọn tạm khi có vật chuyển động trước mặt. Forecast trong costmap riêng, horizon2,5s, TTL0,6s. Sau khi vật dừng, giữ thêm8cm đệm quanh thân còn được scan quan sát; không dùng bộ hẹn giờ cố định để quên vật vẫn còn đó. Không xóa dữ liệu raw obstacle_layer hoặc sửa scan để tạo đường trống.
- AMCL bật likelihood_field_prob + beamskip, 120 beams; không bù bằng ground truth. Nav2 vẫn giữ footprint/collision checking, velocity smoother, collision monitor. Nếu đường gần đích dài đột ngột gấp2, BT nhường tối đa8s trước khi đi vòng; bộ giám sát không tiến triển0,20m/20s tựHome giữ nguyên.
- Home hoàn thành → đứng yên → reset local/global costmap → scan/full grids mới trước khi nhận đích mới, như phiên trước.

## So sánh trước và sau chỉnh vùng đệm

run10 dùng cấu hình trước: halo theo thời gian6s; run11 dùng cấu hình cuối: halo còn hiệu lực khi bề mặt thân vẫn được scan quan sát. Hai ca hành lang Bắc được lặp lại để kiểm tra; ca ban công là ca cần cải thiện. Trạng thái của run10 được giữ nguyên, không gộp nó vào tỷ lệ đạt của cấu hình cuối.

PASS yêu cầu: đích Nav2 SUCCEEDED, |ΔX| và |ΔY| <15cm, hở footprint tới vật động ≥10cm, contact vật lý0, có scan/costmap nhận vật, xử lý ≥80%scan; Home sau đó SUCCEEDED và sai số từng trục <15cm. Không coi SUCCEEDED riêng lẻ là đủ.

| Lượt / ca | Kết quả | Hở nhỏ nhất (cm) | Scan xử lý | ΔX (cm) | ΔY (cm) | Δyaw (°) | Contact bước |
|---|---|---:|---:|---:|---:|---:|---:|
| run10/opposing | PASS | 16.46 | 100.0% | +5.66 | -0.34 | -0.63 | 0 |
| run10/crossing | PASS | 41.95 | 100.0% | +3.96 | -0.13 | -0.78 | 0 |
| run10/balcony | FAIL | 6.15 | 100.0% | +7.56 | +3.50 | +0.68 | 0 |
| run11/opposing | PASS | 19.81 | 100.0% | +7.55 | -0.11 | -0.67 | 0 |
| run11/crossing | PASS | 42.90 | 100.0% | +3.17 | -0.34 | +0.05 | 0 |
| run11/balcony | PASS | 12.03 | 100.0% | +6.15 | +4.09 | +0.67 | 0 |

Khoảng hở tính giữa footprint bảo thủ0,54×0,52m và hình trụR0,22m. XY/yaw robot được nội suy về stamp của proxy trước khi đo; CSV ghi khoảng thời gian nội suy. ContactSensorData đọc từ collision sau từng bước physics và đếm tích lũy, nên không bỏ qua contact ngắn giữa hai mẫu20Hz. Số contact này chỉ kiểm tra với proxy, không phải cảm biến contact trên mọi phần của robot/tường.

## Tọa độ đặt và thực tế

XYZ tính bằng cm, yaw độ, Δ=thực tế−đặt; góc chênh ngắn nhất. Mọi goal Z đặt0; Z thực đo giữ nguyên trong results.csv, không suy ra từ Nav2 2D.

| Lượt / đích | X đặt | X thực | ΔX | Y đặt | Y thực | ΔY | Yaw đặt (°) | Yaw thực (°) | Δyaw (°) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| run10/opposing / Đích | -125.00 | -119.34 | +5.66 | 1102.50 | 1102.16 | -0.34 | 90.00 | 89.37 | -0.63 |
| run10/opposing / Home | 800.00 | 799.11 | -0.89 | 1050.00 | 1054.65 | +4.65 | 180.00 | 178.64 | -1.36 |
| run10/crossing / Đích | -125.00 | -121.04 | +3.96 | 1102.50 | 1102.37 | -0.13 | 90.00 | 89.22 | -0.78 |
| run10/crossing / Home | 800.00 | 798.02 | -1.98 | 1050.00 | 1054.73 | +4.73 | 180.00 | 179.50 | -0.50 |
| run10/balcony / Đích | 690.00 | 697.56 | +7.56 | -1400.00 | -1396.50 | +3.50 | 180.00 | 180.68 | +0.68 |
| run10/balcony / Home | 800.00 | 805.68 | +5.68 | 1050.00 | 1056.57 | +6.57 | 180.00 | 179.58 | -0.42 |
| run11/opposing / Đích | -125.00 | -117.45 | +7.55 | 1102.50 | 1102.39 | -0.11 | 90.00 | 89.33 | -0.67 |
| run11/opposing / Home | 800.00 | 798.96 | -1.04 | 1050.00 | 1054.82 | +4.82 | 180.00 | 179.80 | -0.20 |
| run11/crossing / Đích | -125.00 | -121.83 | +3.17 | 1102.50 | 1102.16 | -0.34 | 90.00 | 90.05 | +0.05 |
| run11/crossing / Home | 800.00 | 798.21 | -1.79 | 1050.00 | 1054.76 | +4.76 | 180.00 | 179.46 | -0.54 |
| run11/balcony / Đích | 690.00 | 696.15 | +6.15 | -1400.00 | -1395.91 | +4.09 | 180.00 | 180.67 | +0.67 |
| run11/balcony / Home | 800.00 | 804.64 | +4.64 | 1050.00 | 1056.58 | +6.58 | 180.00 | 179.46 | -0.54 |

## Bài thử

1. Ngược chiều: proxy từ(3,20;11,025) tới(7,00;11,025), khoảng0,30m/s. Robot từ Home tới X03.02A; nhường rồi đi tiếp.
2. Đi ngang: x=5,75m, y=11,95→10,10 trong4,7s, khoảng0,394m/s; phát khi robot tới X≤7,10m. Đi tới X03.02A rồi Home.
3. Ban công: robot tới(10,20;−14,00), đích(6,90;−14,00). Proxy x=8,00, từy−14,40 giữ2s, chuyển tới−14,00 trong1,2s, giữ3s rồi về−14,40 trong1,2s. Hành lang rộng1,35m. Các điểm setup này là đích test tạm của runner, không sửa registry phòng.

Mỗi run/case chứa scenario.json, proxy.sdf, trajectory.csv, planned_paths.json, speed_guard_states.json, collision_monitor_states.json, metrics.json và result.json. Các session/results.csv, events.jsonl, trajectory.jsonl giữ toàn bộ goal/setup/Home, gồm cả canceled/failed.

## Các lượt thất bại được giữ lại

- run01: RPP phản ứng muộn, footprint chồng lên proxy. Contact sensor lúc này chưa sẵn sàng, không kết luận từ contact0.
- run02: crossing hở32,9cm nhưng ΔX đích17,67cm; chưa đạt chuẩn15cm, dù status bản thử cũ ghi PASS cho riêng tránh cản.
- run03/04: ngược chiều chưa tránh kịp; ban công từng chọn đường vòng và timeout.
- run05: Gazebo giữ cache tên plugin cũ; không chạy được kịch bản, là lỗi hạ tầng.
- run06: khoảng hở đạt nhưng căn góc cuối chưa hoàn tất, kích hoạt tựHome.
- run07: lặp lại phát hiện contact thật. Đã dừng và gỡ proxy; không dùng làm kết quả đạt. SIGINT cũ gây ROS shutdown trước khi cleanup, runner hiện dùng cancel action trước shutdown.
- run08: nhường an toàn nhưng không tiếp tục kịp, tựHome sau20s.
- run09: một số ca bỏ nhiều scan vì TF đến trễ, cụm mặt tường bị nhận nhầm; ban công hoàn thành không contact nhưng chỉ hở5,9cm. Các lỗi này dẫn tới hàng đợi TF, lọc map, xác nhận track qua mất1frame và halo sau dừng. Run09 đổi cấu hình trong lúc phát triển nên không trộn vào thống kê cấu hình cuối.

## Kiểm tra và giới hạn

- Build adam_bringup/adam_dynamic_obstacles/adam_corridor_controller và CTest trong final_build.log/final_tests.log. Unit kiểm tra quỹ đạo, giới hạn tốc độ, pause/loop không teleport, mất track ngắn, loại tường, góc/đơn vị/Home cancel; test layer kiểm tra forecast hết hạn không xóa ô quan sát độc lập.
- Prototype tracker ưu tiên proxy trụ/bề mặt cong; chưa phải bộ nhận dạng hay dự đoán mọi người/xe/hình dạng động. Vật khác vẫn được raw LiDAR/costmap/collision monitor quan sát, nhưng chưa được kiểm chứng cùng cơ chế dự báo này.
- Chỉ báo cáo những tốc độ/lộ trình trên, không bảo đảm mọi pha giao cắt hoặc vật lao vào robot đang đứng. Chưa chạy phần cứng, chưa kiểm thử nhiều người đồng thời, chưa lặp full10phòng sau thay đổi này.
- Giữ toàn bộ failure; không tắt va chạm, không teleport hoặc đặt lại định vị robot để đạt đích. Kiểm tra frame và pose nguồn vẫn giữ như dashboard trước.

Tham khảo API chính thức: [Gazebo Model.SetWorldPoseCmd](https://gazebosim.org/api/sim/8/classgz_1_1sim_1_1Model.html), [Nav2 MPPI](https://docs.nav2.org/jazzy/configuration_and_development/configuration_guide/controller_plugins/mppi_controller/configuring_mppic/), [Collision Monitor](https://docs.nav2.org/jazzy/configuration_and_development/configuration_guide/core_servers/collision_monitor/configuring_collision_monitor_node/).

## Đánh giá hiệu quả

Ba ca cuối đạt tiêu chí chức năng đã nêu. Ca ban công còn chậm: khoảng44,5giây mô phỏng cho đoạn mục tiêu3,3m, tổng15,05giây có vận tốc<0,03m/s khi gần vật và còn xa đích, cùng5lần phục hồi. Guard đôi lúc còn nhận track giả từ cạnh vật tĩnh không có trong map; phản ứng bảo thủ có thể kéo dài chờ. Chưa coi đây là cấu hình tối ưu độ mượt/tốc độ. Hai ca Bắc được thử ở cảrun10/run11 đều đạt tránh cản và sai số; ca ban công mới có một lượt đạt với halo cuối.

## File triển khai

- scripts/dynamic_speed_guard.py: đồng bộ scan/TF, track trong odom, loại cấu trúc map, SpeedLimit/ControllerSelector, forecast và halo quan sát.
- src/adam_corridor_controller/src/prediction_layer.cpp + costmap_plugins.xml: lớp dự báo riêng, hết hạn khi mất dữ liệu, không xóa raw observations.
- src/adam_dynamic_obstacles/: plugin Gazebo, lịch chuyển động, telemetry và counter contact physics.
- scripts/dynamic_scenarios.py, dynamic_obstacle_demo.py, run_dynamic_obstacle_demo.sh: thêm/dừng/chạy/gỡ đúng proxy, giữ world hiện tại.
- scripts/test_dynamic_navigation.py: runner Nav2 + dữ liệu độc lập, chặn tiếp diễn khi xuất hiện contact hoặc hở<2cm.
- src/adam_bringup/config/nav2_iuh_centered.yaml, nav_to_pose_stall_watchdog.xml và launch/mapping_navigation.launch.py: MPPI bổ sung, forecast, guard cùng vòng đời Nav2. AMCL/SLAM, driver hoặc URDF không bị thay thế.
- scripts/manual_room_test.py: bổ sung kiểm tra guard có dữ liệu mới trước khi cho gửi đích. Quy trình Home/CSV/costmap reset giữ nguyên.

Bản source đã kiểm tra và SHA256 nằm trong source_snapshot/ và source_manifest.json. Dữ liệu gốc giữ nguyên dưới run10/, run11/ và các run thất bại trước. Xem HUONG_DAN.md để bật/tạm dừng/gỡ model demo. Các service chỉ điều khiển model vật cản; mọi chuyển động ADAM vẫn qua Nav2.

## Trạng thái bàn giao cuối

Runtime audit PASS; dashboard đã mở lại, robot tại Home, 10 vật cản tĩnh giữ nguyên và model xanh tạm dừng. Xem STATUS.md, runtime_final_audit.json và demo_probe.json.
