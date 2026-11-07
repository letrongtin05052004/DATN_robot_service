# Thiết kế sửa né vật cản động và phục hồi Home — Gazebo/RViz

Trạng thái: đề xuất, CHƯA triển khai; cần người dùng duyệt hành vi và ngoại lệ tốc độ.
Ngày: 2026-11-02, Asia/Ho_Chi_Minh.

## Yêu cầu

- Giữ thuật toán nền đang chạy; robot né được vật tĩnh và chủ động vòng tránh người thấy sớm khi tồn tại đường an toàn.
- Người đi thẳng/ngược chiều hoặc dừng giữa đường không mặc định khiến robot chỉ đứng chờ.
- Người xuất hiện bất ngờ, xâm nhập khoảng hở nguy hiểm hoặc chặn mọi lối khả thi: phanh/dừng; khi hết nguy hiểm, tự tiếp tục mục tiêu còn hiệu lực.
- Xóa người rồi gửi Home phải hoạt động, không cần khởi động lại Nav2; không tạo hai goal chạy đồng thời.
- Người dùng chốt tốc độ tiến 0,3–0,6 m/s; đường thẳng ưu tiên 0,5–0,6 m/s.
- Đề xuất ngoại lệ bắt buộc: khởi hành, giảm tốc/phanh, dừng an toàn, quay tại chỗ và căn đích được dưới 0,3 m/s, kể cả 0. Không thể vừa dừng an toàn vừa giữ tối thiểu 0,3 m/s mọi thời điểm. Cần người dùng xác nhận cách diễn giải này.

## Bằng chứng đã đối chiếu

- `outputs/gazebo_lidar_20261102/navigation/report.json`: crossing PASS, opposing FAIL/CANCELED; opposing đứng gần người 18,249 giây mô phỏng, tốc độ lớn nhất chỉ 0,158432 m/s. Cả hai lượt Home sau đó đều SUCCEEDED. Lỗi Home người dùng mô tả CHƯA tái hiện trong phiên này.
- `.../opposing/speed_guard_states.json`: mẫu cuối `limit_mps=0`, `risk=[]`, `moving_tracks=0`, vẫn quan sát body. **SpeedLimit=0 nghĩa bỏ giới hạn; không phải lệnh dừng.**
- `outputs/gazebo_lidar_20261102/launch.log`: khi người gần như đứng yên, passing commit đổi trục nhiều lần; MPPI tiến/quay nhỏ và có `Failed to make progress`.
- `predictive_gap.hpp::corridorAxis` không có ngưỡng độ lớn vận tốc; nhiễu vận tốc nhỏ vẫn sinh trục. `oncomingCorridor` loại người đã dừng bởi điều kiện `along < -0.12`.
- `predictive_critic.cpp`: commit đang tồn tại được dùng lại mà không kiểm tra lại lane đó có bị chặn hay không.
- `prediction_layer.cpp`: forecast quá TTL khiến `current_=false`. Đây là rủi ro cần test, chưa được chứng minh là nguyên nhân của opposing/Home trong log trên.
- `scripts/homing.py` cũ gửi trực tiếp `/cmd_vel` và dùng Home (0,0); panel hiện dùng registry Home (8,10.5,pi). Không dùng script cũ cho nghiệm thu này.

## Phương án và lựa chọn

1. **Đề xuất chính của Claude Code, GPT hiệu chỉnh theo source:** sửa quyết định né và vòng đời dự đoán ngay trong stack hiện hữu. Ít thay đổi, giữ khả năng so sánh trước/sau.
2. Chỉ chỉnh trọng số/tăng horizon MPPI: chưa sửa được lỗi trục nhiễu và commit thiếu kiểm tra; chỉ xét sau khi regression chứng minh logic đúng mà vẫn không tìm được quỹ đạo.
3. Thay planner/controller hoặc thêm bộ điều khiển né riêng: vượt yêu cầu giữ thuật toán, tăng nguy cơ tranh quyền điều khiển; không chọn.

Không thu nhỏ footprint/body, không giảm ngưỡng an toàn, không biến forecast mềm thành vật cản lethal, không tăng timeout watchdog để làm ca lỗi trông đạt.

## Hành vi dự kiến

- Giữ SmacPlanner2D, RotationShim/MPPI, critic dự đoán, LiDAR obstacle/prediction layer, AMCL/EKF và chuỗi Controller → Velocity Smoother → Collision Monitor → driver mô phỏng.
- Khi vận tốc người chưa đủ tin cậy hoặc người dừng: không suy hướng né từ nhiễu. Dùng hướng đường đi và/hoặc trục đã xác nhận, có điều kiện giữ và hết hạn rõ ràng; không giữ commit qua thay goal hay rewind clock.
- Tách nhận diện người đang chuyển động với người đã dừng nhưng vẫn đang quan sát. **Giữ body envelope**; không xóa cờ lịch sử chỉ để bỏ người khỏi costmap. Vật đứng yên vẫn được planner/MPPI tránh.
- Chọn phía có đường thực sự đi được, giữ phía ổn định trong cùng encounter. Trước khi dùng lại commit, kiểm tra lối đó; nếu bị chặn, đánh giá lối khác. Nếu không có lối hợp lệ thì dừng, không cưỡng ép vượt.
- Phạt quỹ đạo xung đột theo vị trí dự đoán và thời gian; khuyến khích tiến theo đường vòng khả thi. Không đặt `vx_min=0.3` toàn cục và không nâng lệnh vận tốc sau kiểm tra va chạm.
- Dừng/phanh dựa nguy cơ thực và khoảng cách hãm, giữ guard cùng Collision Monitor độc lập. Không thể bảo đảm tránh va chạm nếu vật được spawn chồng robot hoặc xuất hiện bên trong khoảng cách hãm vật lý.
- Dữ liệu dự đoán rỗng/mất track phải xóa phần dự đoán cũ theo TTL hiện hữu. Cảm biến/TF thật mất mới vẫn phải fail-safe. Thay đổi ý nghĩa `current_` chỉ sau test chứng minh đúng phân biệt này; không tự đặt `current_=true` vô điều kiện.
- Home chỉ gửi qua action Nav2, tọa độ từ registry. Kiểm tra cancel/result, readiness và refresh; chỉ sửa nhánh đã tái hiện lỗi, không tự reset/clear costmap để ép robot chạy.

### Hợp đồng bắt buộc trước khi sửa critic

Task đầu tiên phải chốt bằng regression các quy tắc sau, rồi Claude review trước khi DeepSeek sửa production: vận tốc người đủ tin cậy khi speed >= 0,15 m/s và confirmation_age >= 0,45 s (theo các mức xác nhận hiện hữu); dưới ngưỡng không được suy trục mới từ vector vận tốc. Trong cùng encounter, ưu tiên trục đã xác nhận, rồi hướng đường tham chiếu trước khi bắt đầu né khi chưa có trục; không lấy yaw tức thời đang quay né làm hướng corridor. Nếu cả hai nguồn không hợp lệ thì không áp passing-side preference, vẫn giữ collision scoring. Người đứng phía sau không được kéo robot quay lại.

Commit giữ theo track/encounter, không reset theo mỗi lần replan định kỳ. Hết hiệu lực khi track hết hạn, clock rewind, goal kết thúc/thay mới hoặc đã vượt hết body envelope; callback `setPlan` lặp lại của cùng goal không đồng nghĩa goal mới. Trước reuse phải chạy lại `side_blocked` hiện có: lane ngoài costmap hoặc có ô lethal trong tập mẫu footprint được xem là không khả dụng. Đây chỉ là kiểm tra preference; CostCritic vẫn kiểm tra footprint/quỹ đạo đầy đủ. Nếu không có dữ liệu xác định goal/encounter ở critic, task đầu phải chỉ ra cách nhận biết tương đương từ interface Nav2 bằng test, không ngầm bỏ điều kiện reset. Các quy tắc này là lựa chọn kỹ thuật đề xuất của lead, chưa phải kết quả đã kiểm chứng.

## Phạm vi file ứng viên và phân công

- Claude Code: phương án chính, review thuật toán và an toàn; báo cáo tại `outputs/dynamic_avoidance_20261102/advisory/`.
- DeepSeek: lần lượt code + regression test trong `src/adam_corridor_controller/{include,src,test}`, `scripts/dynamic_speed_guard.py`, các test/harness động tương ứng. Mỗi task bắt đầu bằng test fail chứng minh lỗi.
- Gemini: kiểm tra profile, log và khả năng đo của harness; đối chiếu scenario và người có chuyển động chân.
- GPT lead: chốt ownership từng task trước khi sửa, review độc lập, chạy kiểm thử cuối và tổng hợp PASS/CHANGES_REQUIRED.
- `scripts/manual_room_test.py` và test của nó chỉ sửa nếu tái hiện đúng lỗi Home. YAML chỉ chỉnh khi số đo và ca thử chỉ ra cần thiết. Không mở rộng ngoài `ROS2/**`.
- Không có hai coding agent ghi đồng thời. Giữ nguyên mọi thay đổi hiện có của người dùng.

## Nghiệm thu

| Ca | Điều kiện đạt |
|---|---|
| Đường trống/tĩnh | Đến đích, né hộp cả hai phía khi có lối; không xuyên tường, không contact. |
| Người đi ngược chiều/đi thẳng | Bắt đầu đổi quỹ đạo khi người còn phía trước và ngoài vùng cần dừng; đi qua người, đến đích. Người không cần tự nhường để ca được PASS. |
| Người đi rồi dừng | Trục/phía né không đảo do nhiễu vận tốc; body vẫn hiện trong costmap; vượt qua nếu đủ khoảng hở. |
| Phía đã chọn bị chặn | Commit được kiểm tra lại; chuyển lối nếu an toàn, dừng nếu không còn lối. |
| Cắt ngang thấy sớm | Chủ động chọn quỹ đạo tránh xung đột khi khả thi; chờ người đi qua không đủ để chứng minh chủ động né. |
| Xâm nhập bất ngờ/nguy hiểm | Có nguy cơ theo quỹ đạo và khoảng cách hãm đã đo; phanh/dừng, không contact trong các ca khả thi vật lý. |
| Xóa người và Home | Track/body/forecast hết hạn đúng; mục tiêu còn hiệu lực tiếp tục; gửi Home mới được nhận và SUCCEEDED, không trùng goal. |
| Mất forecast/mất scan/rewind | Forecast cũ không còn; cảm biến thật mất vẫn dừng an toàn; không giữ commit/cap sai qua rewind. |
| Tốc độ | Đo từ `/odom` và kiểm tra lệnh trước/sau smoother/monitor: steady tiến 0,3–0,6; thẳng đủ trống 0,5–0,6; báo riêng mọi đoạn ngoại lệ và lý do. Không bỏ mẫu chậm chỉ để đạt. |

Mỗi ca lưu quỹ đạo robot/người đồng bộ simulation time, planned path, track/guard/commit, state Collision Monitor, contact telemetry, khoảng hở footprint và action results. Khoảng hở ít nhất 0,10 m theo phép đo bảo thủ hiện có; contact=0. Ngưỡng này là tiêu chí hiện hữu, không đại diện chứng nhận an toàn robot thật.

Ca chủ động cần đo chuyển làn trước khi người rời hành lang xung đột; bổ sung assertion về tiến độ vòng tránh, không chỉ `goal SUCCEEDED`. Tốc độ thực đo trước đây có mẫu 0,601375 m/s: chưa đạt yêu cầu trần 0,6 tuyệt đối; cần đo lại và xử lý giới hạn/độ không chắc chắn đo một cách công khai, không tự nới ngưỡng PASS.

Assertion chủ động đề xuất cho scene có đường tham chiếu ban đầu xung đột body người và có lane trống: lưu đường tham chiếu ngay trước encounter; sau xác nhận track, trong 3 s mô phỏng robot phải lệch ngang ít nhất 0,20 m so với đường đó khi người vẫn ở phía trước và chưa rời hành lang xung đột. Với scene đối đầu/người đứng tại khoảng cách khởi đầu của harness, trong 30 s phải đi vượt body người (chiếu lên hướng đường tham chiếu, gồm chiều dài footprint và khoảng hở 0,10 m), không chỉ xoay tại chỗ. Cảnh đi cùng chiều dùng người chậm hơn robot và deadline riêng xác định trước khi chạy; không suy PASS từ scene người tự đi khỏi đường. Những ngưỡng này là acceptance đề xuất cho fixture, không phải timeout mới của controller/watchdog.

Phân loại tốc độ phải được khai báo trước khi chạy, độc lập với giá trị `/odom` đo được: ngoại lệ chỉ gồm 1,5 s tăng tốc đầu mỗi pha chạy tiến, sự kiện phanh/dừng có risk hoặc CollisionMonitor action, RotationShim/recovery đang quay được xác nhận, và goal approach ở distance_remaining <= 0,60 m. Không tự coi né người hẹp hoặc MPPI chọn tốc độ thấp là ngoại lệ. Steady là các mẫu ngoài các pha trên; mọi mẫu steady dưới 0,3 m/s đều FAIL. Thẳng là đoạn đường tham chiếu phía trước 1,5 m có độ lệch khỏi dây cung <= 0,05 m, heading error <= 0,10 rad, không có xung đột dự đoán trong 2,5 s; cần ít nhất một đoạn liên tục 3 s để đo mức 0,5–0,6 m/s. Thiếu mẫu/thiếu state xác nhận là INCONCLUSIVE, không PASS. Báo toàn bộ thời gian/mẫu mỗi pha và tất cả vi phạm trần 0,6 m/s, kể cả trong pha ngoại lệ.

## Kiểm thử và giới hạn hiện tại

- Đã chạy lại: `python3 tests/check_dynamic_scenarios.py` (26), `python3 tests/check_pedestrian_dashboard.py` (10), `python3 tests/check_manual_room_test.py` (31): 67/67 PASS.
- Đã chạy executable C++ có sẵn: `test_predictive_gap` (7), `test_corridor` (13), `test_prediction_layer` (1): 21/21 PASS; đây là binary đã có, chưa build lại source trong phiên.
- Sau sửa phải build mới: `colcon build --packages-up-to adam_bringup`; test bằng `colcon test --packages-select adam_corridor_controller adam_dynamic_obstacles` và `colcon test-result --verbose`, cộng các check Python liên quan.
- Gazebo phải dùng `ROS_DOMAIN_ID` và `GZ_PARTITION` riêng, world realistic/map measured hiện hữu; không đụng phiên của người dùng. Chạy lại harness động hiện có và mở rộng các ca trong bảng; cả cylinder proxy và pedestrian chân thực, không suy kết quả cylinder sang người.
- Phiên này chưa chạy lại navigation Gazebo/RViz, chưa sửa production, chưa khẳng định đã xử lý lỗi.
