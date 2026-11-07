PASS — cải thiện độ mượt trong bài thử hộp tĩnh trên hành lang Bắc

# Chẩn đoán và kết quả 30/10/2026

LiDAR/costmap đã nhận hộp trước khi robot chạy. Baseline có các đoạn đứng xoay gần hộp. Controller giữ giữa trước đó có cửa sổ ngắn; RPP đặt ngưỡng quay tại chỗ 0,25 rad (~14,3°), góp phần tạo dừng–xoay khi đường né cong nhẹ. Không kết luận robot chỉ phát hiện cản lúc tới sát.

## Bản cuối đã áp dụng

- Controller giữ giữa: xét path phía trước 3,5 m trong hệ vách. Khi path lệch tim quá 18 cm, nhường về RPP và giữ trạng thái 2 giây mô phỏng để tránh chuyển qua lại. Đây không phải lệnh đứng chờ; reset khi cleanup/clock lùi.
- RPP: rotate_to_heading_min_angle=0,45 rad (~25,8°); lookahead_dist=0,45 m, min=0,3, max=1,0; velocity-scaled=false. Giữ goal yaw tolerance 0,035 rad.
- Global/local inflation radius=2,5 m, cost_scaling_factor=1,5; hệ số inflation của RPP khớp 1,5. Trường chi phí rộng và thoải hơn.
- Tốc độ tối đa vẫn 0,25 m/s. Footprint/padding, collision checking và Collision Monitor được giữ. Không sửa world/map/bridge/EKF hoặc hình học robot.
- Runtime đã đọc lại bằng service; verified.json từ chối chạy nếu lookahead khác 0,45 m. final_audit.json lưu readback cuối. File config install là symlink tới YAML nguồn mới.

## So sánh cùng hộp và P/Home

Hộp 40×32×60 cm, tâm world=(200;1102,5;30) cm; P=(-500;1102,5;0) cm/yaw180°; Home=(800;1050;0) cm/yaw180°. Hộp vẫn tồn tại lúc kết thúc. Native NavigateToPose tái lập kế hoạch online. Pose Gazebo chỉ dùng đo, không sửa goal/TF/odom, không teleport hoặc xuất Twist từ script.

Vùng đo cố định world x∈(−0,5;4,5) m, y∈(9,8;12,3) m, loại quay đổi hướng tại P/Home. Thời gian là giây mô phỏng. Dừng: tốc độ từ pose <0,03 m/s; đứng xoay: đồng thời tốc độ góc >0,04 rad/s.

| Lượt | Đứng xoay trước → sau (s) | Tổng dừng trước → sau (s) | Khoảng hở trước → sau (cm) |
|---|---:|---:|---:|
| Đi P | 5.981 → 0.000 | 6.727 → 0.000 | 19.46 → 21.75 |
| Về Home | 3.554 → 0.000 | 3.770 → 0.000 | 19.20 → 18.64 |

Đạt tiêu chí đặt trước: hoàn tất hai goal; thời gian dừng/đứng xoay giảm ≥50% mỗi lượt; khoảng hở theo mẫu ≥17 cm. Khoảng hở tính bằng polygon hộp và footprint có padding 54×52 cm, lấy mẫu khoảng 0,1 giây mô phỏng; không phải bảo đảm contact liên tục.

Global plan đầu tiên đã có đường vòng khi robot còn tại X=7.936 m, gần Home và cách tâm hộp gần 6 m. Xem verified_control.json và final_audit.json. Việc có đường né sẵn khác với vị trí thân robot bắt đầu lệch tim.

Khoảng cách theo X tới tâm hộp khi bắt đầu lệch tim >10 cm trong vùng tiếp cận:
- Đi P: 1.43 → 1.47 m.
- Về Home: 1.45 → 1.33 m.

Chưa xác nhận thân robot rẽ sớm hơn đáng kể. Kết quả xác nhận giảm dừng xoay, không khẳng định robot bắt đầu rẽ từ 3,5 m.

## Sai số goal và hướng Home

| Mốc, trước hiệu chỉnh | ΔX (cm) | ΔY (cm) | Lệch XY (cm) | Δyaw (°) |
|---|---:|---:|---:|---:|
| P | +9.540 | -1.625 | 9.677 | -1.508 |
| Home | -6.666 | +10.945 | 12.815 | +3.547 |

Yaw Home thô 3,55° vượt kiểm chứng vật lý 2°, dù Nav2 đạt dung sai trong map. Giữ nguyên số thô, sau đó dùng Nav2 Spin khôi phục hướng: cuối lệch vị trí 12.815 cm, yaw 0.532°. Chi tiết home_heading_restored.json. Không dùng số sau hiệu chỉnh để che số thô; chưa khẳng định độ chính xác định vị được tối ưu bằng điều chỉnh độ mượt.

## Các lượt không được chọn

- after.json: lookahead 1,1 m/quay 0,6 rad, bị kiểm tra va chạm chặn trước hộp; loại cấu hình, giữ kiểm tra va chạm.
- after_field.json: lookahead 0,8 m với trường chi phí mới; hết đứng xoay nhưng khoảng hở có lượt 14 cm, dưới mốc 17 cm.
- after_precise.json: lookahead 0,6 m, khoảng hở 18,08/16,53 cm; chưa đạt cả hai lượt.
- after_final.json: định đổi 0,45 m nhưng lệnh CLI báo Node not found; thiếu xác minh runtime trước lượt. Không dùng kết quả này chứng minh bản 0,45 m.
- verified.json: đã set/get qua service và kiểm tra guard đúng 0,45 m trước chuyển động; đây là lượt được chốt. Không ghi đè dữ liệu thất bại.

## Kiểm tra và giới hạn

13 kiểm tra C++/bringup đạt, không lỗi. Bổ sung kiểm tra path rời tim từ xa, nhiễu grid nhỏ, điểm sau lưng/ngoài horizon, hệ vách quay/lệch; kiểm tra profile min/max lookahead và hệ số inflation khớp controller/costmap. Script phân tích dùng cùng công thức/vùng đo cho baseline và trial.

Đã kiểm chứng hộp tĩnh này, một lượt đi/về cho bản được chọn. Chưa kiểm chứng vật cản động/người đi, mọi cửa hẹp hoặc chạy lại toàn vòng ban công trên profile mới. Pose định vị, costmap và phía né khác nhau giữa các lượt; một A/B không chứng minh tối ưu tuyệt đối hay bảo đảm mọi lượt đều đạt cùng khoảng hở.

Nguồn: [Nav2 RPP](https://docs.nav2.org/rolling/configuration_and_development/configuration_guide/controller_plugins/configuring_regulated_pp/), [Nav2 tuning guide](https://github.com/ros-navigation/docs.nav2.org/blob/rolling/docs/configuration_and_development/tuning_guide.md). Tham số đã đối chiếu ROS Jazzy cài tại máy; không áp dụng tham số chỉ có trên rolling.

Mở lại bằng scripts/run_centered_navigation.sh sau khi đóng launch cũ cùng ROS domain. Phiên hiện tại giữ Gazebo/AMCL/EKF, chỉ khởi động lại Nav2 khi thay plugin.
