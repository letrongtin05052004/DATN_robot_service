COMPLETED_WITH_REPLAN

# Đo điểm ban công và quay về Home — 30/10/2026

Robot đã hoàn tất goal B và goal Home, đứng yên trước khi chốt mỗi số đo. Cùng hệ tọa độ world, cùng model origin adam_robot. Tọa độ map của bản đồ hình học cùng quy ước world; pose Gazebo chỉ dùng kiểm chứng, không dùng chỉnh đích/TF/odom.

## Mốc và kết quả

B mục tiêu=(500; -1400; 0) cm, yaw=0°. Home mục tiêu=(800;1050;0) cm, yaw=180°. Mốc xuất phát thực tế được lưu đủ XYZ/roll/pitch/yaw sau tiếp đất. Không dùng Z spawn=5 cm làm sai số về Home.

| Pose đo | X (cm) | Y (cm) | Z (cm) | Yaw chuẩn hóa [0°,360°) |
|---|---:|---:|---:|---:|
| Xuất phát thực tế | 799.016 | 1060.551 | -0.000000210 | 181.364 |
| Tới B | 476.104 | -1402.867 | -0.000000210 | 1.047 |
| Về Home | 802.854 | 1061.697 | -0.000000210 | 180.642 |

| Sai số so với mốc | ΔX (cm) | ΔY (cm) | ΔZ (cm) | Khoảng cách XY (cm) | Δyaw (°) |
|---|---:|---:|---:|---:|---:|
| Điểm B | -23.896 | -2.867 | -0.000000210 | 24.068 | +1.047 |
| Home mục tiêu | +2.854 | +11.697 | -0.000000210 | 12.040 | +0.642 |
| Home so pose xuất phát thực tế | +3.838 | +1.146 | +0.000000000 | 4.005 | -0.722 |

Khoảng cách XY = sqrt(ΔX²+ΔY²); góc chênh = remainder(yaw_thực − yaw_mốc, 360°). Z khoảng −2,1×10⁻⁷ cm là sai số số học vật lý, có thể xem ≈0. Roll/pitch đều gần 0; dữ liệu đầy đủ ở `final_result.json`.

Sai số tuyệt đối tại B là 24,068 cm; goal Nav2 thành công không đồng nghĩa sai số vật lý bằng dung sai goal trong map. Đầu đường planner tại B khoảng (495;−1400) cm, trong khi pose Gazebo là (476,104;−1402,867) cm; đây là chỉ dấu khác biệt giữa ước lượng map và pose vật lý, không phải phép đo chính xác toàn bộ sai số định vị vì đầu path đã rời rạc hóa theo lưới. Không giảm/che sai số bằng hiệu chỉnh ground truth.

## Hoạch định đường

- Dijkstra trên mạng tim hành lang: nhánh Đông 34,620 m, Tây 60,620 m; chọn Đông. Đây là tối ưu trên mạng tim hành lang, không khẳng định tối ưu toàn cục trong không gian liên tục.
- Hai đường tránh tường do Nav2 Smac lập từ vị trí dừng tại B: Đông 34.578 m, Tây 60.557 m. Chọn đường ngắn hơn trong hai ứng viên, qua Đông.
- Đầu lượt về thực thi bằng FollowPath. Khi người dùng chủ động đặt vật cản lớn ở hành lang Đông, collision checker dừng robot và action bị hủy với PATIENCE_EXCEEDED (104). Người dùng sau đó xác nhận đã xóa vật cản. Sự kiện này được ghi nhận là phản ứng trước vật cản, không tự kết luận lỗi Nav2.
- Sau khi vật cản được xóa: Dijkstra tính lại phần còn lại trên nhánh Đông; Nav2 lập đường mới dài 15.244 m. Tiếp tục bằng NavigateToPose với tái lập kế hoạch online, hoàn tất Home.
- Chưa kiểm chứng chuyển sang nhánh Tây khi vật cản vẫn hiện diện: vật cản đã được người dùng xóa trước lúc tái lập kế hoạch.

Độ dài path là đường planner dự kiến; không đồng nhất với quãng đường vật lý robot thực chạy hoặc sai số dừng. Toàn bộ tuyến thực tế và đường ứng viên hiển thị trong `route_plot.png`.

## Dữ liệu và kiểm tra

- `result.json` + `result_trajectory.json`: giữ nguyên lượt đi B và lượt về đầu bị chặn; không ghi đè.
- `final_result.json` + `final_result_trajectory.json`: kết quả cuối, sai số Home tuyệt đối và sai số lặp lại so pose xuất phát thực tế; kèm các lần lập path online.
- `session.log`, `resume.log`: tiến trình action và số đo. Có một lần thiếu tiến độ khi quay ở B; NavigateToPose tự phục hồi trước khi tới B.
- Kiểm tra cú pháp Python đạt cho hai script. Kiểm tra Dijkstra ra tuyến Đông 34,62 m, tuyến đảo ngược tương ứng, và chuẩn hóa chênh yaw qua ±180° đạt.
- Không đổi hình học/world, không chạy SLAM, không sửa profile Nav2 trong bài đo, không phát cmd_vel trực tiếp. Pipeline controller → velocity smoother → collision monitor → Gazebo DiffDrive được giữ.
