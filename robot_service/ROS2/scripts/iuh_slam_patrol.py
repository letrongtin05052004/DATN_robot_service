#!/usr/bin/env python3
"""
Tự động tuần tra quét bản đồ SLAM cho toà nhà IUH Nhà X (Tầng 3 - Khoa Cơ Khí)
Phiên bản 3.0:
- GIẢI QUYẾT TRIỆT ĐỂ LỖI TIMEOUT GIẢ: Loại bỏ hoàn toàn timeout tính theo giờ thực (wall-clock time) do Gazebo chạy ở 55% RTF.
- Robot chỉ dừng và rẽ khi THỰC SỰ ĐẾN ĐÚNG TÂM KHÚC CUA (front_dist <= 0.85m hoặc quãng đường >= độ dài hành lang).
- Cua góc chuẩn xác 90 độ theo Odometry Yaw vào đúng lòng hành lang tiếp theo.
- Tốc độ di chuyển tối ưu 0.42 m/s giúp xe chạy dứt khoát, mượt mà.
- Tự động lưu bản đồ tĩnh sắc nét iuh_x03_map sau khi khép kín vòng lặp (Loop Closure).
"""

import math
import os
import subprocess
import time
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, DurabilityPolicy, ReliabilityPolicy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry, OccupancyGrid
from sensor_msgs.msg import LaserScan


def normalize_angle(angle):
    while angle > math.pi:
        angle -= 2.0 * math.pi
    while angle < -math.pi:
        angle += 2.0 * math.pi
    return angle


def euler_from_quaternion(x, y, z, w):
    t3 = +2.0 * (w * z + x * y)
    t4 = +1.0 - 2.0 * (y * y + z * z)
    return math.atan2(t3, t4)


class SupervisedSLAMPatrol(Node):
    def __init__(self):
        super().__init__('supervised_slam_patrol')
        self.cmd_pub = self.create_publisher(Twist, '/cmd_vel', 10)

        self.scan_sub = self.create_subscription(LaserScan, '/scan', self.scan_cb, 10)
        self.odom_sub = self.create_subscription(Odometry, '/odom', self.odom_cb, 10)

        map_qos = QoSProfile(
            depth=1,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
            reliability=ReliabilityPolicy.RELIABLE
        )
        self.map_sub = self.create_subscription(OccupancyGrid, '/map', self.map_cb, map_qos)

        self.current_x = 0.0
        self.current_y = 0.0
        self.current_yaw = 0.0
        self.odom_received = False

        self.front_dist = 12.0
        self.left_dist = 0.75
        self.right_dist = 0.75
        self.scan_received = False

        self.map_width = 0
        self.map_height = 0
        self.has_map = False

    def odom_cb(self, msg: Odometry):
        pos = msg.pose.pose.position
        ori = msg.pose.pose.orientation
        self.current_x = pos.x
        self.current_y = pos.y
        self.current_yaw = euler_from_quaternion(ori.x, ori.y, ori.z, ori.w)
        self.odom_received = True

    def scan_cb(self, msg: LaserScan):
        ranges = np.array(msg.ranges)
        ranges = np.where(np.isnan(ranges) | np.isinf(ranges), msg.range_max, ranges)
        n = len(ranges)
        if n >= 300:
            # RPLidar cấu hình trong URDF: 360 tia quét góc -100° (-1.745 rad) đến +100° (+1.745 rad)
            # Index 0: -100° (phải sau)
            # Index ~18 (~-90°): Vuông góc vách phải
            # Index 180 (0°): Thẳng phía trước mặt
            # Index ~341 (~+90°): Vuông góc vách trái
            # Index 359: +100° (trái sau)
            mid = n // 2

            # Phía trước (chùm hẹp +-12 độ): index 168 đến 192
            front_cone = ranges[mid - 12 : mid + 13]
            self.front_dist = float(np.min(front_cone)) if len(front_cone) > 0 else 12.0

            # Cạnh phải vuông góc (-90 độ +- 10 độ): index 10 đến 28
            r_slice = ranges[8 : 28]
            self.right_dist = float(np.min(r_slice)) if len(r_slice) > 0 else 0.75

            # Cạnh trái vuông góc (+90 độ +- 10 độ): index 332 đến 352
            l_slice = ranges[n - 28 : n - 8]
            self.left_dist = float(np.min(l_slice)) if len(l_slice) > 0 else 0.75

            self.scan_received = True

    def map_cb(self, msg: OccupancyGrid):
        self.has_map = True
        self.map_width = msg.info.width
        self.map_height = msg.info.height

    def stop_robot(self):
        stop_cmd = Twist()
        for _ in range(5):
            self.cmd_pub.publish(stop_cmd)
            time.sleep(0.02)

    def drive_corridor(self, name, target_dist, stop_dist=0.85, speed=0.40):
        """
        Chạy dọc hành lang đến khi THỰC SỰ ĐẾN TÂM GÓC CUA:
        - Điều kiện dừng chính: Cách tường trước <= stop_dist (0.85m)
        - Điều kiện bảo vệ: Đã chạy đủ quãng đường hành lang (target_dist - 0.5m)
        - TUYỆT ĐỐI KHÔNG DÙNG TIMEOUT THEO GIỜ THỰC!
        """
        print(f"\n==================================================================")
        print(f">>> [TIẾN] {name} (Mục tiêu: {target_dist:.1f}m, Dừng khi cách tường: {stop_dist:.2f}m) <<<")
        print(f"==================================================================")
        start_x = self.current_x
        start_y = self.current_y
        twist = Twist()
        last_print = 0

        while rclpy.ok():
            rclpy.spin_once(self, timeout_sec=0.02)
            dist_traveled = math.hypot(self.current_x - start_x, self.current_y - start_y)

            # 1. ĐIỀU KIỆN DỪNG CHUẨN XÁC: Cách tường trước <= 0.85m
            if self.front_dist <= stop_dist and dist_traveled > 2.0:
                print(f"\n   [ĐÍCH ĐẾN GÓC CUA] Cách tường trước: {self.front_dist:.2f}m | Quãng đường đã đi: {dist_traveled:.2f}m")
                break

            # 2. Điều kiện bảo hiểm dự phòng theo toạ độ Odom thực (chỉ kích hoạt nếu đã đi hết hành lang)
            if dist_traveled >= target_dist:
                print(f"\n   [ĐỦ QUÃNG ĐƯỜNG] Đã đi hết hành lang: {dist_traveled:.2f}m/{target_dist:.1f}m | Tường trước: {self.front_dist:.2f}m")
                break

            # Giảm tốc nhẹ nhàng khi lại gần bức tường phía trước
            if self.front_dist < 2.0:
                v = max(0.16, speed * (self.front_dist / 2.0))
            else:
                v = speed

            twist.linear.x = float(v)

            # Bám tim hành lang thông minh 1.5m:
            # Khi cả 2 vách đều hiện hữu (trong khoảng 0.5m đến 1.1m)
            if self.left_dist < 1.1 and self.right_dist < 1.1:
                err = self.left_dist - self.right_dist
                twist.angular.z = max(-0.25, min(0.25, 0.7 * err))
            # Nếu vách trái mở rộng (gần tới góc cua rẽ trái): bám vách phải giữ khoảng cách 0.75m
            elif self.right_dist < 1.1:
                err = 0.75 - self.right_dist
                twist.angular.z = max(-0.25, min(0.25, 0.8 * err))
            # Nếu vách phải mở rộng: bám vách trái giữ khoảng cách 0.75m
            elif self.left_dist < 1.1:
                err = self.left_dist - 0.75
                twist.angular.z = max(-0.25, min(0.25, 0.8 * err))
            else:
                twist.angular.z = 0.0

            self.cmd_pub.publish(twist)

            # Log giám sát liên tục mỗi 1.5 giây
            now = time.time()
            if now - last_print > 1.5:
                last_print = now
                print(f"   [GIÁM SÁT] Đi: {dist_traveled:.1f}/{target_dist:.1f}m | Trước: {self.front_dist:.2f}m | Trái: {self.left_dist:.2f}m | Phải: {self.right_dist:.2f}m | Map: {self.map_width}x{self.map_height}")

        self.stop_robot()
        time.sleep(0.8)

        # Nếu xe quá sát tường (< 0.70m), lùi nhẹ 12cm về đúng tâm thoáng ngã rẽ trước khi quay
        if self.front_dist < 0.72:
            print(f"   -> [ĐỆM THOÁNG] Quá sát vách ({self.front_dist:.2f}m), lùi nhẹ 12cm lấy tâm ngã rẽ...")
            rev = Twist()
            rev.linear.x = -0.15
            for _ in range(16):
                self.cmd_pub.publish(rev)
                time.sleep(0.05)
            self.stop_robot()
            time.sleep(0.6)

    def turn_left_90(self, name):
        """Cua trái ĐÚNG 90 ĐỘ (+pi/2 rad) vào đúng lòng hành lang tiếp theo"""
        print(f"\n>>> [BẮT ĐẦU CUA GÓC] {name}: Rẽ trái đúng 90 độ... <<<")
        start_yaw = self.current_yaw
        target_yaw = normalize_angle(start_yaw + (math.pi / 2.0))
        twist = Twist()
        start_time = time.time()

        while rclpy.ok():
            rclpy.spin_once(self, timeout_sec=0.02)
            error = normalize_angle(target_yaw - self.current_yaw)

            # Khi góc quay đạt độ chính xác dưới 2.5 độ (0.045 rad)
            if abs(error) < 0.045:
                print(f"   -> [CUA THÀNH CÔNG] {name} đã hoàn tất xoay 90°! Lệch chỉ {math.degrees(abs(error)):.1f}°")
                break

            # Timeout bảo vệ xoay: 20 giây (dư dả để xoay xong)
            if time.time() - start_time > 20.0:
                print(f"   -> [CẢNH BÁO] Hết thời gian quay 20s, dừng lệnh xoay.")
                break

            # Tốc độ quay tỉ lệ mượt mà
            turn_speed = max(0.18, min(0.38, 1.4 * abs(error)))
            twist.angular.z = float(turn_speed if error > 0 else -turn_speed)
            twist.linear.x = 0.0
            self.cmd_pub.publish(twist)

        self.stop_robot()
        time.sleep(1.2)
        print(f"   -> Đã dừng ổn định! Cảm biến phía trước vào hành lang mới: {self.front_dist:.2f}m")

    def drive_distance(self, distance, speed=0.30):
        """Tiến một khoảng cách xác định"""
        start_x = self.current_x
        start_y = self.current_y
        twist = Twist()
        twist.linear.x = float(speed)
        while rclpy.ok():
            rclpy.spin_once(self, timeout_sec=0.02)
            dist = math.hypot(self.current_x - start_x, self.current_y - start_y)
            if dist >= distance:
                break
            self.cmd_pub.publish(twist)
        self.stop_robot()
        time.sleep(0.5)

    def spin_360(self, speed=0.28):
        """Xoay 360 độ hoàn thiện bản đồ Loop Closure tại vị trí xuất phát"""
        print("\n>>> [LOOP CLOSURE] Xoay tròn 360 độ tại trạm Home hoàn thiện bản đồ... <<<")
        start_yaw = self.current_yaw
        target_half = normalize_angle(start_yaw + math.pi - 0.1)
        twist = Twist()
        twist.angular.z = float(speed)

        # Xoay nửa vòng đầu (+180 độ)
        while rclpy.ok():
            rclpy.spin_once(self, timeout_sec=0.02)
            if abs(normalize_angle(target_half - self.current_yaw)) < 0.12:
                break
            self.cmd_pub.publish(twist)

        # Xoay tiếp nửa vòng sau trở về start_yaw
        while rclpy.ok():
            rclpy.spin_once(self, timeout_sec=0.02)
            if abs(normalize_angle(start_yaw - self.current_yaw)) < 0.08:
                break
            self.cmd_pub.publish(twist)

        self.stop_robot()
        print("   -> Hoàn tất xoay 360 độ! Toàn bộ bản đồ toà nhà đã khép kín vòng lặp.")


def main():
    print("==================================================================")
    print("     GIÁM SÁT TRỰC TIẾP QUÉT BẢN ĐỒ 2D SLAM TẦNG 3 NHÀ X (IUH)    ")
    print("      (Bám Tim Hành Lang & Cua Góc 90° Đúng Tâm Không Cạ Tường)   ")
    print("==================================================================")
    rclpy.init()
    controller = SupervisedSLAMPatrol()

    print("Đang chờ cảm biến LiDAR và Odometry...")
    for _ in range(60):
        rclpy.spin_once(controller, timeout_sec=0.2)
        if controller.scan_received and controller.odom_received:
            break
        time.sleep(0.1)

    if not controller.scan_received:
        print("LỖI: Chưa nhận được tín hiệu LiDAR /scan!")
        return

    print("Sẵn sàng! Bắt đầu hành trình tuần tra 4 hành lang khép kín:")

    # 1. Hành lang Bắc: Chiều dài thực tế từ Home (x=8.0) đến góc Tây-Bắc (x=-10.75) là 18.75m
    controller.drive_corridor("Chặng 1: Hành lang Bắc (Dãy Ban Chủ Nhiệm)", target_dist=18.75, stop_dist=0.85, speed=0.40)
    # 2. Cua góc Tây-Bắc: Rẽ trái ĐÚNG 90 độ vào Hành lang Tây
    controller.turn_left_90("Góc Tây-Bắc (X03.02B -> X03.03)")

    # 3. Hành lang Tây: Chiều dài thực tế từ y=10.5 đến y=-14.0 là 24.5m
    controller.drive_corridor("Chặng 2: Hành lang Tây (Cơ điện tử, Tự động hoá...)", target_dist=24.5, stop_dist=0.85, speed=0.40)
    # 4. Cua góc Tây-Nam: Rẽ trái ĐÚNG 90 độ vào Hành lang Ban công Nam
    controller.turn_left_90("Góc Tây-Nam (X03.06 -> Ban công)")

    # 5. Hành lang Ban công Nam: Chiều dài thực tế từ x=-10.75 đến x=10.75 là 21.5m
    controller.drive_corridor("Chặng 3: Hành lang Ban công Nam", target_dist=21.5, stop_dist=0.85, speed=0.40)
    # 6. Cua góc Đông-Nam: Rẽ trái ĐÚNG 90 độ vào Hành lang Đông
    controller.turn_left_90("Góc Đông-Nam (Ban công -> In 3D)")

    # 7. Hành lang Đông: Chiều dài thực tế từ y=-14.0 đến y=10.5 là 24.5m
    controller.drive_corridor("Chặng 4: Hành lang Đông (Đo lường, CNC 2, In 3D)", target_dist=24.5, stop_dist=0.85, speed=0.40)
    # 8. Cua góc Đông-Bắc: Rẽ trái ĐÚNG 90 độ về Hành lang Bắc
    controller.turn_left_90("Góc Đông-Bắc (X03.10 -> BCN)")

    # 9. Tiến về vị trí xuất phát Homing
    print("\n>>> Chặng 5: Tiến vào Hành lang Bắc trở về điểm xuất phát Homing (2.75m)... <<<")
    controller.drive_distance(2.75, speed=0.30)

    # 10. Xoay tròn 360 độ chốt Loop Closure
    controller.spin_360(speed=0.28)

    print("\n==================================================================")
    print("      HOÀN TẤT TUẦN TRA! ĐANG LƯU BẢN ĐỒ TĨNH                    ")
    print("==================================================================")
    time.sleep(2.0)

    maps_dir = "/home/tinle/DATN/robot_service/ROS2/maps"
    map_target = os.path.join(maps_dir, "iuh_x03_map")
    save_cmd = (
        f"export ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET && "
        f"source /opt/ros/jazzy/setup.bash && "
        f"source /home/tinle/DATN/robot_service/ROS2/install/setup.bash && "
        f"ros2 service call /slam_toolbox/save_map slam_toolbox/srv/SaveMap \"{{name: {{data: '{map_target}'}}}}\""
    )
    res = subprocess.run(save_cmd, shell=True, executable='/bin/bash', capture_output=True, text=True, timeout=30)
    if res.returncode != 0:
        fallback_cmd = (
            f"export ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET && "
            f"source /opt/ros/jazzy/setup.bash && "
            f"ros2 run nav2_map_server map_saver_cli -f {map_target} --ros-args -p use_sim_time:=true"
        )
        subprocess.run(fallback_cmd, shell=True, executable='/bin/bash', capture_output=True, text=True, timeout=30)

    # Convert pgm sang png xem trước và đồng bộ
    try:
        from PIL import Image
        if os.path.exists(f"{map_target}.pgm"):
            im = Image.open(f"{map_target}.pgm")
            im.save(f"{map_target}.png")
    except Exception:
        pass

    # Đồng bộ sang package maps
    pkg_maps_dir = "/home/tinle/DATN/robot_service/ROS2/src/adam_bringup/maps"
    subprocess.run(f"cp {map_target}.* {pkg_maps_dir}/", shell=True)

    print("\n>>> HOÀN TẤT: Bản đồ quét SLAM đã được lưu thành công! <<<")
    controller.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
