#!/usr/bin/env python3
import os
import signal
import subprocess
import time
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, DurabilityPolicy, ReliabilityPolicy
from geometry_msgs.msg import Twist
from nav_msgs.msg import OccupancyGrid


class SLAMDriver(Node):
    def __init__(self):
        super().__init__('slam_driver')
        self.cmd_pub = self.create_publisher(Twist, '/cmd_vel', 10)

        # QoS Transient Local bắt buộc cho topic /map
        map_qos = QoSProfile(
            depth=1,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
            reliability=ReliabilityPolicy.RELIABLE
        )
        self.map_sub = self.create_subscription(OccupancyGrid, '/map', self.map_cb, map_qos)
        self.has_map = False
        self.map_width = 0
        self.map_height = 0

    def map_cb(self, msg):
        self.has_map = True
        self.map_width = msg.info.width
        self.map_height = msg.info.height

    def drive(self, linear, angular, duration):
        twist = Twist()
        twist.linear.x = float(linear)
        twist.angular.z = float(angular)
        start = time.time()
        while time.time() - start < duration and rclpy.ok():
            self.cmd_pub.publish(twist)
            rclpy.spin_once(self, timeout_sec=0.05)
        twist.linear.x = 0.0
        twist.angular.z = 0.0
        self.cmd_pub.publish(twist)
        time.sleep(0.3)


def main():
    print("=== BẮT ĐẦU QUY TRÌNH QUÉT BẢN ĐỒ SLAM TỰ ĐỘNG CHO ADAM ===")
    env = os.environ.copy()
    env['DISPLAY'] = ':1'

    # 1. Khởi động mô phỏng headless
    print("1. Khởi động Gazebo Harmonic + Adam Robot...")
    sim_cmd = "source /opt/ros/jazzy/setup.bash && source /home/tinle/DATN/robot_service/ROS2/install/setup.bash && ros2 launch adam_bringup sim.launch.py headless:=true rviz:=false"
    sim_proc = subprocess.Popen(sim_cmd, shell=True, executable='/bin/bash', env=env, preexec_fn=os.setsid)

    time.sleep(10)

    # 2. Khởi động SLAM Toolbox
    print("2. Khởi động SLAM Toolbox...")
    slam_cmd = "source /opt/ros/jazzy/setup.bash && source /home/tinle/DATN/robot_service/ROS2/install/setup.bash && ros2 launch adam_bringup slam.launch.py"
    slam_proc = subprocess.Popen(slam_cmd, shell=True, executable='/bin/bash', env=env, preexec_fn=os.setsid)

    time.sleep(6)

    # 3. Điều khiển xe tuần tra quét toàn bộ phòng
    print("3. Bắt đầu hành trình tuần tra quét 360 độ và các góc phòng...")
    rclpy.init()
    driver = SLAMDriver()

    # Chờ nhận bản đồ đầu tiên
    start_wait = time.time()
    while not driver.has_map and time.time() - start_wait < 15:
        rclpy.spin_once(driver, timeout_sec=0.5)

    print(f"Bản đồ ban đầu: {driver.map_width}x{driver.map_height}")

    waypoints = [
        # Xoay tròn 360 độ tại gốc toạ độ
        (0.0, 0.6, 11.0),
        # Tiến về phía Đông (+X)
        (0.25, 0.0, 4.0),
        # Xoay quét phía Đông
        (0.0, 0.5, 3.2),
        # Tiến lên Đông-Bắc (+Y)
        (0.22, 0.0, 4.5),
        # Xoay quét góc tường Đông-Bắc và Cột trụ 1
        (0.0, 0.6, 7.0),
        # Quay sang Tây (-X)
        (0.0, 0.5, 3.2),
        # Tiến men tường Bắc sang Tây-Bắc
        (0.22, 0.0, 6.0),
        # Xoay quét Hộp cản số 1 và góc Tây-Bắc
        (0.0, -0.6, 7.0),
        # Quay sang Nam (-Y)
        (0.0, -0.5, 3.2),
        # Tiến men tường Tây sang Tây-Nam
        (0.22, 0.0, 6.0),
        # Xoay quét Cột trụ 2 và góc Tây-Nam
        (0.0, 0.6, 7.0),
        # Quay sang Đông (+X)
        (0.0, 0.5, 3.2),
        # Tiến men tường Nam sang Đông-Nam
        (0.22, 0.0, 6.0),
        # Xoay quét Hộp cản số 2 và góc Đông-Nam
        (0.0, 0.6, 7.0),
        # Hướng về trung tâm (0,0)
        (0.0, 0.5, 3.2),
        (0.22, 0.0, 4.0),
        # Xoay tròn 360 độ chốt Loop Closure
        (0.0, 0.5, 13.0)
    ]

    for i, (lin, ang, dur) in enumerate(waypoints):
        print(f"   -> Chặng {i+1}/{len(waypoints)}: v={lin}m/s, w={ang}rad/s, t={dur}s (Map: {driver.map_width}x{driver.map_height})")
        driver.drive(lin, ang, dur)

    time.sleep(3)
    print(f"Quét hoàn tất! Kích thước bản đồ cuối: {driver.map_width}x{driver.map_height}")

    # 4. Lưu bản đồ bằng map_saver_cli
    print("4. Lưu bản đồ vào thư mục maps/adam_map...")
    maps_dir = "/home/tinle/DATN/robot_service/ROS2/maps"
    os.makedirs(maps_dir, exist_ok=True)
    map_target = os.path.join(maps_dir, "adam_map")

    # Map saver call
    save_cmd = f"source /opt/ros/jazzy/setup.bash && ros2 run nav2_map_server map_saver_cli -f {map_target} --ros-args -p use_sim_time:=true"
    save_res = subprocess.run(save_cmd, shell=True, executable='/bin/bash', capture_output=True, text=True, timeout=20)
    print("Map saver output:\n" + save_res.stdout)
    if save_res.stderr:
        print("Map saver stderr:\n" + save_res.stderr)

    driver.destroy_node()
    rclpy.shutdown()

    try:
        os.killpg(os.getpgid(slam_proc.pid), signal.SIGTERM)
        os.killpg(os.getpgid(sim_proc.pid), signal.SIGTERM)
    except:
        pass

    time.sleep(2)
    try:
        os.killpg(os.getpgid(slam_proc.pid), signal.SIGKILL)
        os.killpg(os.getpgid(sim_proc.pid), signal.SIGKILL)
    except:
        pass

    print("=== QUY TRÌNH QUÉT VÀ LƯU BẢN ĐỒ HOÀN TẤT ===")


if __name__ == '__main__':
    main()
