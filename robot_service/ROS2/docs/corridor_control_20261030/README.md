> Cập nhật: profile hiện tại đã được tinh chỉnh độ mượt khi né cản; xem [kết quả mới](../avoidance_tuning_20261030/VERIFICATION.md). Các tham số/số đo ở phần gốc dưới đây mô tả lượt kiểm chứng trước đó.

# Đi giữa hành lang và giữ hướng Home — ADAM

## Thay đổi
- Profile `nav2_iuh_centered.yaml`: SmacPlanner2D, inflation radius=1,5 m/scaling=2,5 để có cost gradient xuyên bề rộng hành lang, thay vùng gần phẳng của inflation 0,32 m. RPP thay DWB để bám đường liên tục ở tốc độ tối đa 0,25 m/s.
- Plugin `adam_corridor_controller::Controller` kế thừa RPP. Ở đoạn đường thẳng, dùng hai đường biên LiDAR song song đáng tin cậy để điều chỉnh về giữa và song song với vách. Dùng cùng thuật toán cho hai vách hoặc vách–lan can vì đều có collision/return ở cao độ laser.
- Chỉ kích hoạt khi có scan mới trong 0,35 s, hai biên đủ số điểm/span, RMS fit ≤3,5 cm, bề rộng 1,1–2,7 m, độ song song đạt, path 1,8 m tới trước thẳng và hướng gần trùng. Không áp căn giữa ở vùng goal cuối 1 m, góc cua, thiếu biên hoặc vật cản trước mặt. Khi không đạt điều kiện giữ RPP gốc.
- Lệnh căn giữa hạn chế gia tốc/góc quay, không tăng tốc quá RPP, được chiếu lại qua collision checker RPP. Collision Monitor vẫn là nguồn cmd_vel cuối, không phát Twist trực tiếp từ script.
- Đổi pose sang cùng frame với global path trước khi kiểm tra đoạn thẳng; tránh nhận nhầm các bước ngang/chéo của grid path là góc cua.
- Goal checker cuối yêu cầu xy≤0,10 m, yaw≤0,035 rad. Căn hướng Home bằng action Nav2 Spin, đích yaw Gazebo=pi (hướng spawn), dùng pose vật lý chỉ để kiểm chứng. Spin min velocity giảm từ 0,4 xuống 0,06 rad/s để tránh vượt góc rồi quay qua lại.
- Script khảo sát sau vòng quan sát 360° bắt buộc `restore_sim_home_heading.py` đạt trước khi lưu map cuối. Đầu ra orientation được ghi riêng; không chỉ coi về đúng xy là Home hoàn tất.

## Chạy bản Nav2 mới

```bash
cd /home/tinle/DATN/robot_service/ROS2
source /opt/ros/jazzy/setup.bash
colcon build --packages-up-to adam_bringup --symlink-install
source install/setup.bash
./scripts/run_centered_navigation.sh
```

Script tự yêu cầu NVIDIA PRIME khi `nvidia-smi -L` hoạt động; có thể dùng `ADAM_GPU=default ./scripts/run_centered_navigation.sh` để giữ GPU mặc định. Không sửa driver hoặc thiết lập hệ thống. Đã đối chiếu với [tài liệu Gazebo Harmonic](https://gazebosim.org/docs/harmonic/troubleshooting/); log renderer trên máy này xác nhận RTX 3050. Có thể gọi launch trực tiếp khi đã chọn GPU phù hợp.

Đóng phiên mô phỏng trước đó trước khi mở mới để tránh hai robot cùng ROS domain. Launch này có IMU/EKF và AMCL, **không SLAM**, không docking server hoặc waypoint teaching. Mặc định dùng map hình học đã đối chiếu bề rộng; map SLAM vừa thu có sai lệch còn lại nên chưa tự chọn. Có thể truyền map/params_file khi đã kiểm tra hệ tọa độ/initial pose. Launch cũ không tự đổi cấu hình; dùng centered_navigation.launch.py để bảo đảm đúng profile.

`clean_mapping.launch.py` nay dùng cùng controller centered khi quét lại, và chỉ SLAM (không AMCL). Không chạy cả hai launch cùng lúc.

## Đo kiểm
`verify_corridor_tracking.py` gửi goal Nav2 qua pipeline chuẩn, không cmd_vel. Pose Gazebo chỉ dùng định nghĩa/đo tuyến test theo số đo mô phỏng; không thay TF, không teleport. Ba đoạn đo 6 m: Bắc 2,40 m, Tây 1,92 m, ban công 1,35 m. Loại đoạn nhập tim/giảm tốc 1 m cuối; đo p95 lệch tim và góc giữa thân robot với vách.

```bash
# Sau khi source workspace, cùng ROS_DOMAIN_ID và GZ_PARTITION với phiên thử:
python3 scripts/verify_corridor_tracking.py --run --output log/corridor_tracking.json
python3 scripts/restore_sim_home_heading.py --run --output log/home_heading.json
```

Chỉ chạy heading restoration khi robot đã ở Home trong 0,20 m. Script không thực hiện tìm dock/homing tính năng giai đoạn sau. Goal stop tại các điểm khác sẽ dùng yaw của goal, không tự ép mọi goal về hướng Home.

`/corridor_centering` chứa [lateral_center_m, wall_heading_rad, width_m, angular_command_rad_s] khi căn giữa hoạt động. Không có telemetry khi fallback RPP. Các unit test kiểm tra đúng dấu sai lệch, 3 bề rộng, từ chối vật cản/một vách/góc cua/dữ liệu ngắn hoặc nhiễu.

Giữ tránh vật cản làm ưu tiên: robot có thể cần lệch tim để né vật, và không thể vừa giữ tim tuyệt đối vừa né một vật nằm ngay tim. Đoạn đi thẳng chỉ được yêu cầu song song trong phần hành lang thẳng, không trong quá trình cua/chuyển tiếp.

Nguồn đối chiếu: [Nav2 Jazzy RPP](https://api.nav2.org/nav2-jazzy/html/md_nav2_regulated_pure_pursuit_controller_README.html), [Smac cost potential](https://github.com/ros-navigation/navigation2/blob/main/nav2_smac_planner/README.md). Số đo thực nghiệm cuối được lưu trong tracking.json và VERIFICATION.md sau khi chạy đủ. Dữ liệu từng mẫu ở `tracking_measured_*_samples.json`; lượt Intel bị dừng để đổi GPU được giữ riêng ở `tracking_intel.json`, không tính là hoàn thành vòng.
