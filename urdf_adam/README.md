# Robot Adam - URDF & Gazebo Simulation Model (Tích hợp RPLidar A1M8)

Mô hình URDF chuẩn hoá cho robot hình người / dịch vụ **Robot Adam**, được xuất và tối ưu trực tiếp từ file CAD lắp ráp gốc trong Autodesk Inventor:
- `Assembly ROBOT HOÀN CHỈNH.iam` (Dàn áo + bộ khung đế hoàn chỉnh + Cảm biến Lidar A1M8)
- `stepfile_hchinh.stp` (Bộ khung đế dưới, 2 cụm truyền động bánh xe, 2 bánh xe tự do)
- `Lidar_A1M8.ipt` (Cảm biến RPLidar A1M8 gắn tại khe hở eo trước)

---

## 1. Thông số kỹ thuật & Động học Robot (Kinematics & Specs)

| Thông số | Giá trị | Ghi chú |
| :--- | :--- | :--- |
| **Kiểu truyền động** | Differential Drive (2 bánh chủ động + 2 bánh tự do) | 2 Caster trước & sau cân bằng |
| **Đường kính bánh xe ($D$)** | **100 mm** ($R = 50\text{ mm} = 0.050\text{ m}$) | Nhôm nguyên khối + lốp cao su |
| **Bề rộng bánh xe** | **30 mm** ($0.030\text{ m}$) | |
| **Khoảng cách 2 bánh (Track Width $L$)** | **400 mm** ($0.400\text{ m}$) | Mỗi bánh cách tâm 200 mm |
| **Khoảng cách bánh tự do (Caster Base)** | **400 mm** | Trước $+200\text{ mm}$, Sau $-200\text{ mm}$ |
| **Động cơ** | Planet 24V 60W, 320 RPM | Hộp số hành tinh PG45 |
| **Encoder** | 13 xung/vòng (PPR) | Gắn đuôi trục động cơ |
| **Truyền động đai - puly** | Puly GT2 40 răng (40T) $\to$ 40 răng (40T) | **Tỷ số truyền 1:1** |
| **Tốc độ quay tối đa bánh xe** | **320 RPM** $\approx 33.51\text{ rad/s}$ | Bằng tốc độ ra hộp số |
| **Vận tốc dài danh định ($v_{\max}$)** | **$1.675\text{ m/s}$** ($\approx 6.03\text{ km/h}$) | $v = \omega \cdot R = 33.51 \times 0.05$ |
| **Vận tốc góc tối đa ($\omega_{\max}$)** | **$8.38\text{ rad/s}$** ($\approx 480^\circ/\text{s}$) | $\omega = \frac{2 \cdot v_{\max}}{L} = \frac{2 \times 1.675}{0.4}$ |
| **Momen xoắn danh định mỗi bánh** | **$1.79\text{ N}\cdot\text{m}$** | $P / \omega = 60\text{W} / 33.51\text{ rad/s}$ |
| **Momen xoắn đỉnh (Peak/Stall)** | **$3.58\text{ N}\cdot\text{m}$** | Đủ leo dốc và gia tốc nhanh |
| **Cảm biến Lidar** | **SLAMTEC RPLidar A1M8** | Quét 2D $360^\circ$, tầm xa 0.15 - 12.0m |
| **Vị trí lắp Lidar** | **$X = +0.125\text{ m}, Y = 0.0\text{ m}, Z = 0.195\text{ m}$** | Đặt tại khe eo trước, tia quét cao $245\text{ mm}$ |
| **Chiều cao tổng thể robot** | **$1260\text{ mm}$** ($1.26\text{ m}$) | Từ mặt đất lên đỉnh màn hình |
| **Đường kính chân đế (Skirt Base)** | **$505\text{ mm}$** ($0.505\text{ m}$) | |
| **Khối lượng toàn bộ robot** | **$25.2\text{ kg}$** | Trọng tâm thấp ($Z \approx 0.25\text{ m}$) |

---

## 2. Cấu trúc cây liên kết URDF (Kinematic Tree)

```text
base_footprint (Mặt đất z=0)
  └── [fixed joint: 0 0 0.050m]
      └── base_link (Tâm trục bánh xe, bao gồm Khung đế + Dàn áo)
            ├── [continuous joint: left_wheel_joint]   -> left_wheel_link (y = +0.200m)
            ├── [continuous joint: right_wheel_joint]  -> right_wheel_link (y = -0.200m)
            ├── [fixed joint: front_caster_joint]      -> front_caster_link (x = +0.200m, z = -0.038m)
            ├── [fixed joint: rear_caster_joint]       -> rear_caster_link (x = -0.200m, z = -0.038m)
            └── [fixed joint: lidar_joint]             -> laser_link (x = +0.125m, z = +0.195m)
                  └── [fixed joint: laser_frame_joint] -> laser_frame (Tâm quét quang học laser)
```

### Các file 3D Mesh (.stl) đã xuất và căn chỉnh:
- `robot_casing.stl`: Toàn bộ dàn áo Robot Adam (đầu, màn hình, thân, váy che chân đế có khe hở cho Lidar).
- `chassis.stl`: Toàn bộ khung cơ khí bên trong (2 tấm đế tròn, 4 trụ nhôm 2020, 2 động cơ Planet, gá motor, đai và puly GT2, gối đỡ KP000, 2 cụm bánh caster).
- `lidar.stl` (520 KB): Mesh 3D chi tiết của cảm biến RPLidar A1M8.
- `left_wheel.stl`: Bánh xe nhôm bên trái.
- `right_wheel.stl`: Bánh xe nhôm bên phải.

---

## 3. Cấu hình Cảm biến Lidar trong Gazebo

Cảm biến RPLidar A1M8 được tích hợp plugin `libgazebo_ros_ray_sensor.so`:
- **Topic xuất dữ liệu:** `/scan` (`sensor_msgs/msg/LaserScan`)
- **Frame ID:** `laser_frame`
- **Tần số quét:** 10 Hz
- **Số mẫu quét:** 360 mẫu ($1^\circ$/mẫu)
- **Góc quét:** $-\pi$ đến $+\pi$ ($360^\circ$)
- **Khoảng cách đo:** 0.15 m đến 12.0 m
- **Độ nhiễu:** Gaussian noise ($\sigma = 0.01\text{ m}$)

---

## 4. Hướng dẫn sử dụng trên Ubuntu (ROS 2 & Gazebo)

### 4.1. Cài đặt và build package:
Copy thư mục `adam_description` vào thư mục `src` của workspace ROS 2 (`~/ros2_ws/src`):
```bash
cd ~/ros2_ws
colcon build --packages-select adam_description
source install/setup.bash
```

### 4.2. Mở kiểm tra hình dáng và Lidar trên RViz2:
```bash
ros2 launch adam_description display.launch.py
```

### 4.3. Khởi chạy mô phỏng trong Gazebo:
```bash
ros2 launch adam_description gazebo.launch.py
```

### 4.4. Xem dữ liệu Laser Scan từ Gazebo:
Trong một terminal khác, kiểm tra dữ liệu bắn ra từ Lidar:
```bash
ros2 topic echo /scan
```
Trên RViz2, bạn chỉ cần bấm **Add** -> chọn **By topic** -> `/scan` -> **LaserScan** để thấy các tia laser quét vật cản xung quanh xe theo thời gian thực!

### 4.5. Lái robot chạy thử:
```bash
ros2 run teleop_twist_keyboard teleop_twist_keyboard
```
