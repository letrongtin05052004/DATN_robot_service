# Làm mới costmap sau Home - PASS

Đã bật cho mọi Home SUCCEEDED từ dashboard và CLI dùng chung Backend, gồm Home do người dùng chọn và Home tự động sau 20 s không tiến triển. Các lệnh gửi riêng từ RViz chưa dùng lifecycle nhiệm vụ này.

## Luồng thực hiện

1. Nav2 xác nhận Home SUCCEEDED. Ghi số đo đứng yên như trước.
2. Giữ khóa nhận đích dashboard mới. Kiểm tra odom mới, vận tốc <0,01 m/s và <0,02 rad/s, không còn action đang chạy.
3. Gọi bất đồng bộ clear_entirely_local_costmap và clear_entirely_global_costmap.
4. Chờ cả hai ACK, scan sau ACK, và bản tin full local/global costmap có stamp ít nhất 1 s mô phỏng sau ACK cuối cùng. Chỉ sau đó mở lại nhận đích.
5. Nếu lỗi hoặc quá 10 s giờ thực: ghi thất bại và tiếp tục khóa đích mới. Nút Về Home thử lại reset tại chỗ; không tạo thêm goal Home trong nhánh thử lại này. Hủy/đóng vẫn được xử lý.

Không reset sau room SUCCEEDED, CANCELED, ABORTED hoặc khi robot đang chạy. Không sửa map tĩnh, AMCL, TF hoặc cảnh Gazebo. Cơ chế tự về Home 20 cm / 20 s giữ nguyên. Home row ghi trước reset; lỗi reset được ghi riêng trong events.jsonl, không đổi trạng thái Nav2 hoặc ghi trùng số đo.

## verification

- `python3 tests/check_manual_room_test.py`: 31 tests PASS.
- Build adam_bringup và 4 CTest: PASS.
- Live bằng đúng Backend của dashboard: đi tới Trưởng khoa rồi về Home. Room không kích hoạt reset; Home kích hoạt đúng một lần. UI busy/ready=false trong lúc chờ dữ liệu mới, không chấp nhận goal xen vào.
- ACK local/global tại sim=7361.302 s. Full local mới tại 7362.338 s; global mới tại 7362.616 s.
- Sau reset: local còn 103 ô lethal; global 29507 ô lethal. Riêng ROI của R02 (không chứa tường) có 6 ô lethal: vật cản thật đang nhìn thấy được ghi lại, không mất vĩnh viễn sau clear.
- Scene trước/sau giống nhau, giữ 10 vật cản; hash world, YAML map và ảnh PGM giữ nguyên. Không di chuyển/xóa model để làm phép thử này.
- Unit đã kiểm tra partial ACK, stale scan/grid, pause/clock rewind, lỗi/timeout, chỉ Home thành công mới reset, chặn Go và thử lại tại chỗ. Chưa cố ý làm hỏng dịch vụ live hoặc thử dịch chuyển vật cản ngoài tầm trong lượt live này.

## Ý nghĩa và giới hạn

ObstacleLayer vốn có clearing=true ở local và global: raytracing xóa ô khi cảm biến quan sát được vùng trống. Reset tại Home bổ sung việc dọn quan sát cũ; đây không phải phép xác nhận toàn bộ hành lang đang trống. Vật cản ngoài tầm/che khuất cần được quan sát lại khi tới gần. Observation persistence là thời gian giữ bản tin trong buffer, không phải TTL tự xóa mọi ô obstacle. Không đổi tham số đó như một giải pháp xóa ô giả.

Tham khảo chính thức: https://docs.nav2.org/jazzy/configuration_and_development/configuration_guide/core_servers/costmap_2d/costmap_plugins/obstacle/

## Bằng chứng và file

- Dữ liệu live: /home/tinle/DATN/robot_service/ROS2/docs/home_costmap_refresh_20261031/live_runs/20261031_105829_710521/results.csv, events.jsonl, trajectory.jsonl.
- live_result.json: kết quả máy đọc. scene_before/after.json: đối chiếu model.
- scripts/adam_manual_core.py: điều kiện Home và CostmapRefreshGate.
- scripts/manual_room_test.py: callback odom/scan/grid, service clear, chờ rebuild, khóa lệnh mới, UI, log.
- tests/check_manual_room_test.py: 8 ca bổ sung cho refresh và bảo toàn 23 ca cũ.
