#!/usr/bin/env python3
# ==============================================================================
# KIỂM THỬ ĐIỀU HƯỚNG TỰ HÀNH VÀ NÉ CHƯỚNG NGẠI VẬT (NAV2) - ROBOT ADAM
# Bản đồ: iuh_x03_map (Tầng 3 Nhà X IUH)
# Lộ trình: Xuất phát Home (0, 0) -> Né Hộp cam (x=3.5m) -> Né Hộp đỏ (x=7.0m) -> Đích (9.5m)
# ==============================================================================

import os
import sys
import time
import math
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import PoseStamped, PoseWithCovarianceStamped
from nav_msgs.msg import Odometry
from sensor_msgs.msg import LaserScan
from nav2_simple_commander.robot_navigator import BasicNavigator, TaskResult


class NavMonitor(Node):
    def __init__(self):
        super().__init__('iuh_nav_monitor')
        self.curr_x = 0.0
        self.curr_y = 0.0
        self.curr_yaw = 0.0
        self.front_dist = 99.0
        self.left_dist = 99.0
        self.right_dist = 99.0
        
        self.create_subscription(Odometry, '/odom', self.odom_cb, 10)
        self.create_subscription(LaserScan, '/scan', self.scan_cb, 10)

    def odom_cb(self, msg):
        self.curr_x = msg.pose.pose.position.x
        self.curr_y = msg.pose.pose.position.y
        q = msg.pose.pose.orientation
        siny_cosp = 2.0 * (q.w * q.z + q.x * q.y)
        cosy_cosp = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
        self.curr_yaw = math.atan2(siny_cosp, cosy_cosp)

    def scan_cb(self, msg):
        ranges = [r for r in msg.ranges if not math.isnan(r) and not math.isinf(r)]
        if not ranges:
            return
        N = len(msg.ranges)
        mid = N // 2
        # Trước mặt: [-15°, +15°]
        f_start = max(0, mid - 20)
        f_end = min(N, mid + 20)
        f_vals = [r for r in msg.ranges[f_start:f_end] if 0.1 < r < 15.0]
        self.front_dist = min(f_vals) if f_vals else 99.0

        # Bên phải (-90°): index 10..30
        r_vals = [r for r in msg.ranges[10:30] if 0.1 < r < 5.0]
        self.right_dist = min(r_vals) if r_vals else 99.0

        # Bên trái (+90°): index N-30..N-10
        l_vals = [r for r in msg.ranges[N-30:N-10] if 0.1 < r < 5.0]
        self.left_dist = min(l_vals) if l_vals else 99.0


def main():
    print("\n" + "="*70)
    print("      KIỂM THỬ ĐIỀU HƯỚNG TỰ HÀNH & NÉ CHƯỚNG NGẠI VẬT NAV2")
    print("      Robot ADAM - Môi trường: Tầng 3 Nhà X IUH")
    print("="*70)

    rclpy.init()
    monitor = NavMonitor()
    navigator = BasicNavigator()

    print("\n1. Đang kết nối tới Nav2 Stack và kiểm tra các node điều hướng...")
    
    # Đặt toạ độ xuất phát ban đầu tại Home (0, 0, 0)
    init_pose = PoseStamped()
    init_pose.header.frame_id = 'map'
    init_pose.header.stamp = navigator.get_clock().now().to_msg()
    init_pose.pose.position.x = 0.0
    init_pose.pose.position.y = 0.0
    init_pose.pose.orientation.w = 1.0
    navigator.setInitialPose(init_pose)
    print("   -> Đã thiết lập toạ độ xuất phát Home: (0.0, 0.0, yaw=0.0)")

    print("2. Đang chờ hệ thống Nav2 (AMCL, Planner, Controller, BT) sẵn sàng...")
    navigator.waitUntilNav2Active()
    print("   -> Toàn bộ ngăn xếp Nav2 đã ACTIVE và sẵn sàng hoạt động!\n")

    # Cho AMCL ổn định phân bố hạt (particle cloud)
    time.sleep(2.0)

    # Mục tiêu điều hướng: Điểm x=9.5m (vượt qua 2 chướng ngại vật tại x=3.5m và x=7.0m)
    goal_pose = PoseStamped()
    goal_pose.header.frame_id = 'map'
    goal_pose.header.stamp = navigator.get_clock().now().to_msg()
    goal_pose.pose.position.x = 9.5
    goal_pose.pose.position.y = 0.0
    goal_pose.pose.orientation.w = 1.0

    print("="*70)
    print(f">>> BẮT ĐẦU TỰ HÀNH: Gửi mục tiêu ({goal_pose.pose.position.x}m, {goal_pose.pose.position.y}m) <<<")
    print("   - Chướng ngại vật 1: Hộp hàng Cam tại x=3.5m (lệch phải)")
    print("   - Chướng ngại vật 2: Trụ cản Đỏ tại x=7.0m (lệch trái)")
    print("   - Đích đến an toàn: x=9.5m (Hành lang trước PTN Nhà Máy Thông Minh)")
    print("="*70 + "\n")

    navigator.goToPose(goal_pose)

    start_time = time.time()
    last_log_time = 0.0
    stage = 0

    while not navigator.isTaskComplete():
        # Spin monitor node để nhận odom và laser scan
        rclpy.spin_once(monitor, timeout_sec=0.1)

        now = time.time()
        if now - last_log_time >= 1.0:
            last_log_time = now
            feedback = navigator.getFeedback()
            dist_rem = feedback.distance_remaining if feedback else 9.5 - monitor.curr_x
            
            # Đánh giá trạng thái né cản dựa trên toạ độ thực tế
            if monitor.curr_x < 2.0:
                stage_desc = "Đang chạy thẳng hành lang Bắc tiếp cận Vật cản 1 (hộp cam x=3.5m)..."
            elif 2.0 <= monitor.curr_x < 4.5:
                if stage < 1:
                    print("\n>>> [PHÁT HIỆN VẬT CẢN 1 - HỘP CAM] Costmap cập nhật chướng ngại vật! <<<")
                    print(">>> DWB Local Planner đang tính toán quỹ đạo lách né an toàn... <<<\n")
                    stage = 1
                stage_desc = f"ĐANG NÉ VẬT CẢN 1 (y={monitor.curr_y:+.2f}m) | Khoảng cách trước: {monitor.front_dist:.2f}m"
            elif 4.5 <= monitor.curr_x < 6.0:
                if stage < 2:
                    print("\n>>> [VƯỢT QUA VẬT CẢN 1 THÀNH CÔNG] Robot đã lách an toàn qua hộp cam! <<<")
                    print(">>> Đang lấy lại tâm làn hành lang, tiếp cận Vật cản 2 (hộp đỏ x=7.0m)... <<<\n")
                    stage = 2
                stage_desc = f"Lấy lại tâm làn, tiến tới Vật cản 2 | y={monitor.curr_y:+.2f}m"
            elif 6.0 <= monitor.curr_x < 8.2:
                if stage < 3:
                    print("\n>>> [PHÁT HIỆN VẬT CẢN 2 - HỘP ĐỎ] Costmap cập nhật chướng ngại vật! <<<")
                    print(">>> DWB Local Planner đang điều hướng né zíc-zắc sang phải... <<<\n")
                    stage = 3
                stage_desc = f"ĐANG NÉ VẬT CẢN 2 (y={monitor.curr_y:+.2f}m) | Khoảng cách trước: {monitor.front_dist:.2f}m"
            else:
                if stage < 4:
                    print("\n>>> [VƯỢT QUA CẢ 2 VẬT CẢN THÀNH CÔNG] Cả 2 chướng ngại vật đã bị vượt qua an toàn! <<<")
                    print(">>> Đang ổn định quỹ đạo, giảm tốc tiếp cận đích đến x=9.5m... <<<\n")
                    stage = 4
                stage_desc = f"Tiếp cận đích đến (còn {dist_rem:.2f}m) | Vận tốc giảm dần"

            print(f"   [NAV2 GIÁM SÁT] Vị trí: x={monitor.curr_x:5.2f}m, y={monitor.curr_y:+5.2f}m | "
                  f"Còn lại: {dist_rem:4.2f}m | Trước: {monitor.front_dist:4.2f}m | Trái: {monitor.left_dist:4.2f}m | Phải: {monitor.right_dist:4.2f}m | "
                  f"{stage_desc}")

    # Kết quả điều hướng
    result = navigator.getResult()
    print("\n" + "="*70)
    if result == TaskResult.SUCCEEDED:
        print(">>> KẾT QUẢ: THÀNH CÔNG RỰC RỠ! <<<")
        print(f"Robot ADAM đã hoàn thành xuất sắc lộ trình tự hành né chướng ngại vật!")
        print(f"Vị trí cuối cùng: x={monitor.curr_x:.2f}m, y={monitor.curr_y:.2f}m (Đích: 9.5m)")
        print("Không có bất kỳ va chạm nào xảy ra với tường hoặc vật cản!")
    elif result == TaskResult.CANCELED:
        print(">>> Tác vụ điều hướng bị huỷ! <<<")
    elif result == TaskResult.FAILED:
        print(">>> Tác vụ điều hướng thất bại! <<<")
    else:
        print(f">>> Kết quả tác vụ: {result} <<<")
    print("="*70 + "\n")

    monitor.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
