# Dashboard điều khiển người đi bộ — PASS

Đã thêm nút **Cho người đi bộ / Tạm dừng người**, **Gỡ người** và trạng thái từ telemetry Gazebo. Nếu chưa có model, nút chính thành **Thêm người đi bộ**; tạo ở trạng thái tạm dừng. Chỉ thêm khi ADAM đứng yên, cách lộ trình đủ xa. Chạy/tạm dừng có thể dùng trong khi ADAM đang đi. Gỡ chỉ xóa đúng model `adam_dynamic_crossing`.

Mô hình người 3D đơn giản, cao khoảng1,74m, áo xanh/quần tối; có đầu, thân, hai chân và hai tay. Hoạt họa theo quãng đường, pause dừng cả vị trí và động tác. Collider bảo thủ hình trụ R=0,25m, cao1,74m bao ngoài visual; LiDAR thật của mô phỏng nhìn hình học chân, không chèn dữ liệu giả vào scan. Đây là người theo kịch bản, chưa tự quan sát/né ADAM.

Lộ trình demo vòng kín: X=5,75m; Y=11,95↔10,10m, tốc độ khoảng0,394m/s. Có thời gian đứng chờ hai đầu. World/map và10vật tĩnh giữ nguyên. Bình thường robot vẫn Nav2/RPP; nhận nguy cơ động thì SpeedLimit + MPPI/dự báo costmap như phiên trước. Detector bổ sung ghép hai cung chân nhỏ, chịu nhiễu LiDAR; không dùng pose Gazebo để điều khiển ADAM.

## Verification

- Build plugin người riêng PersonV5/libadam_dynamic_person_v5.so đạt; không thay thư viện MotionV2 đã được Gazebo cache. CTest ba package đạt; Python kiểm tra dashboard10ca, dynamic12ca, manual31ca đạt.
- `person_probe.json`: vòng kín, pause/resume PASS; vận tốc lớn nhất0,393617m/s, không nhảy vị trí khi loop. Góc chân thay đổi khoảng0,240rad, tay0,264rad. Pause không tăng elapsed. Đây là kiểm tra model khi ADAM đứng yên.
- `widgets.json`: nút Tk thực phát resume/pause/spawn; Về Home vẫn phát lệnh trong khi worker đang bận.
- `live_button_test.json`: bấm chính widget của dashboard đang mở, xác nhận nhãn đổi sau telemetry, resume/pause PASS; ảnh `dashboard.png` đã kiểm tra bố cục và nút mở dữ liệu vẫn hiện.
- `backend_controls.json`: lệnh từ giao diện qua queue của Backend → worker Gazebo chạy đúng spawn/resume/pause; không gửi hành trình ADAM; model cuối tạm dừng.
- `nav_person_run04`: người cắt ngang, ADAM từ Home tới X03.02A rồi về Home: **PASS**. Hở footprint bảo thủ nhỏ nhất **39.48cm**, physics contact **0**, scan TF xử lý **100.00%**. Có scan/costmap nhận người và giới hạn tốc độ, MPPI được chọn. Sai số đích và Home mỗi trục dưới15cm.

## Giá trị đặt và thực tế

Tọa độ **cm**, yaw **độ**; Δ=thực tế−đặt, cùng frame world/map đã đối chiếu. Đo sau robot đứng yên, giữ Z đầy đủ trong CSV gốc.

| Đích | X đặt | X thực | ΔX | Y đặt | Y thực | ΔY | Δyaw ° |
|---|---:|---:|---:|---:|---:|---:|---:|
| X03.02A | -125.00 | -121.49 | +3.51 | +1102.50 | +1102.57 | +0.07 | -1.37 |
| Home | +800.00 | +795.98 | -4.02 | +1050.00 | +1054.94 | +4.94 | -1.35 |

Bảng máy đọc: `target_actual.csv`. Dữ liệu đầy đủ: `nav_person_run04/crossing/`, `nav_person_run04/sessions/`.

## Lượt chưa đạt / giới hạn

nav_person_run02 chỉ dùng chẩn đoán: tuy đi tới phòng/Home và hở39,31cm, kiểm tra sau đó phát hiện hai tiến trình guard cùng tên; không dùng làm kết quả cuối. Đã dừng trực tiếp PID guard cũ, giữ một tiến trình70783. Dashboard hiện chặn nhận đích nếu số publisher guard khác1; có regression test cho hai publisher cùng tên.

nav_person_run03 không bắt đầu được do readiness timeout, không gửi goal. Runner cũ dùng all([]) khiến file tổng kết rỗng ghi nhầm all_pass=true; đã sửa yêu cầu đủ số ca yêu cầu và đính chính report lượt03, giữ nguyên log timeout. Lượt04 mới là kiểm chứng cuối với một guard, cấu hình không đổi trong hành trình.


`nav_person_run01` FAIL: tracker cung trụ cũ không ghép ổn định hai chân khi có nhiễu, dự báo không phát sớm. Runner phát hiện khoảng hở bảo thủ dưới2cm, hủy Nav2 và gỡ vật, rồi về Home. Contact physics vẫn0; không tính lượt này là đạt. Dữ liệu được giữ nguyên. Đã bổ sung kiểm tra regression từ scan chân thật trong mô phỏng, cùng kiểm tra loại tường và vật trụ cũ.

Lần thử hoạt họa đầu PersonV4 cũng phát hiện pose link bị physics giữ lại; chuyển sang cập nhật visual dưới các khớp cố định trong PersonV5. Phép đo pose visual và ảnh Gazebo xác nhận động tác đã cập nhật.

Chỉ có một lượt Nav2 cắt ngang đạt với người sau sửa; chưa kiểm chứng mọi pha vòng lặp, người ngược chiều, ban công hẹp hoặc nhiều người đồng thời với profile người mới. Không áp dụng số liệu ba ca proxy cũ để khẳng định profile người đã đạt tất cả. Chưa chạy phần cứng. Bộ ghép chân là heuristic cho hình học đang mô phỏng, chưa phải nhận dạng người tổng quát.

## Sử dụng

Dashboard đang mở; người đang tạm dừng sát tường Bắc. Chọn X03.02A để thử tuyến đi qua. Bấm **Cho người đi bộ** để bật vòng lặp; bấm lại **Tạm dừng người** để dừng model. Model dừng vẫn là vật cản; **Gỡ người** mới xóa nó. Sau khi gỡ, **Thêm người đi bộ** tạo lại, không tự cho chạy. Nút Về Home/Hủy hành trình và dữ liệu sai số vẫn hoạt động như trước.

Dữ liệu tay mới: `/home/tinle/DATN/robot_service/ROS2/outputs/manual_room_tests/20261031_132433_468471`. Lệnh cũ run_dynamic_obstacle_demo.sh vẫn dùng được; spawn mặc định tạo người, thêm `--shape proxy` nếu muốn mô hình trụ legacy.

File liên quan: scripts/manual_room_test.py, dynamic_dashboard.py, pedestrian_model.py, dynamic_scenarios.py, dynamic_speed_guard.py; src/adam_dynamic_obstacles/src/person.cpp và CMakeLists; src/adam_bringup/CMakeLists; tests/check_pedestrian_dashboard.py và fixture scan. Chỉ sửa ROS2, không cmd_vel trực tiếp, không sửa pose/TF/định vị robot.

Runtime cuối và kiểm tra một guard: runtime_final.json; ảnh dashboard.png và gazebo_person.png. Kết quả nguồn được đối chiếu SHA256 trong source_manifest.json.
