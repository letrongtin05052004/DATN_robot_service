PASS

# Bảng điều khiển tự test ADAM — 31/10/2026

Đã tạo bảng chọn phòng/lối vào, Đi tới phòng, Về Home ưu tiên và Hủy hành trình. UI và CLI dùng cùng backend Nav2; không phát cmd_vel. Map/world được kiểm tra trước khi gửi đích phòng. Mỗi lần hủy chờ kết quả terminal và dừng rồi mới gửi Home.

## Kiểm thử

- 4 CTest PASS, gồm 12 test cho công cụ manual (góc/đơn vị, thiếu pose, hủy trước accepted, Home đang chạy, cancel bị từ chối, callback cũ, lưu canceled/stale và nút GUI).
- Build và kiểm tra cú pháp Python/shell PASS. Đã thêm COLCON_IGNORE cho tài liệu chứa bản sao package để build không nhận nhầm package trùng.
- Thử thật 1: tới Giáo vụ thành công, yêu cầu In3D/EDM rồi Home khi đang xử lý goal; CANCELED được lưu, Home chỉ được gửi sau khi đo vị trí dừng.
- Thử thật 2: đích Nhà máy thông minh cửa Tây, chờ feedback Nav2 giảm hơn 1 m rồi yêu cầu Home. Goal cũ CANCELED, Home SUCCEEDED.
- CSV được đối chiếu phép trừ từng trục và pose Gazebo từ một subscriber độc lập; PASS. Dữ liệu canceled giữ nguyên, không đưa vào chấm điểm đến đích. Thiếu data ghi null/trống, không thay bằng 0.

| Ca | Đích | Nav2 | Lệch XY (cm) | Chấm sai số |
|---|---|---|---:|---|
| 1 | giao_vu_khoa | SUCCEEDED | 7.31 | DAT |
| 1 | ptn_in_3d_edm | CANCELED | 2081.04 | KHONG_CHAM_DIEM |
| 1 | home | SUCCEEDED | 3.77 | DAT |
| 2 | ptn_nha_may_thong_minh/west | CANCELED | 1861.40 | KHONG_CHAM_DIEM |
| 2 | home | SUCCEEDED | 5.89 | DAT |

## Sử dụng

[Hướng dẫn đầy đủ](../MANUAL_ROOM_TEST.md). Mở từ ROS2 bằng `./scripts/run_manual_room_test.sh`. Cửa sổ hiện tại đã mở và gắn với phiên Gazebo/Nav2 đang chạy. Phòng/đích chỉ chạy khi người dùng bấm nút, không tự chạy một vòng.

Nút Mở thư mục dữ liệu mở phiên hiện tại. results.csv có XYZ đặt/thực tế/sai lệch (cm), yaw đặt/thực tế/sai lệch (độ), trạng thái Nav2, chất lượng phép đo và lý do hủy. Live display khác số chốt sau khi đứng yên.

[Ảnh giao diện](panel.png).
[CSV thử 1](smoke_sessions/20261031_084937_186916/results.csv), [CSV thử 2](moving_sessions/20261031_085115_709672/results.csv).
[Kết quả thử 1](smoke_result.json), [kết quả thử 2](moving_result.json), [context](CONTEXT.md).

Dữ liệu thực tế ở đây là pose vật lý trong Gazebo, không phải kết quả trên robot thật. Không triển khai nhận lệnh giọng nói/AI, không sửa map/world/đích phòng hoặc thông số vận tốc trong tác vụ này.
