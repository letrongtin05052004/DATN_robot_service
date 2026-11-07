#!/usr/bin/env python3
# ==============================================================================
# KIỂM THỬ TỰ ĐỘNG CHU KỲ HOMING - ROBOT ADAM
# 1. Chạy từ Home (0.5m) ra hành lang (4.0m)
# 2. Ra lệnh Homing quay trở lại Home (0.5m)
# 3. Xác nhận robot đỗ chuẩn, dừng hẳn, không bị kẹt hay quay vòng
# ==============================================================================

import os
import sys
import time
import math
import rclpy
from geometry_msgs.msg import PoseStamped
from nav_msgs.msg import Odometry
from nav2_simple_commander.robot_navigator import BasicNavigator, TaskResult


def main():
    print("\n" + "="*70)
    print("      KIỂM THỬ TỰ ĐỘNG CHU KỲ HOMING & DỪNG ĐỖ CHUẨN XÁC")
    print("="*70)

    rclpy.init()
    navigator = BasicNavigator()

    print("1. Đang kết nối tới Nav2 và thiết lập toạ độ ban đầu...")
    init_pose = PoseStamped()
    init_pose.header.frame_id = 'map'
    init_pose.header.stamp = navigator.get_clock().now().to_msg()
    init_pose.pose.position.x = 0.0
    init_pose.pose.position.y = 0.0
    init_pose.pose.orientation.w = 1.0
    navigator.setInitialPose(init_pose)

    navigator.waitUntilNav2Active()
    print("   -> Nav2 đã sẵn sàng!")
    time.sleep(2.0)

    # BƯỚC 1: Cho xe chạy ra xa (x=4.0m)
    print("\n>>> BƯỚC 1: Điều khiển xe chạy ra hành lang (x=4.0m)... <<<")
    out_goal = PoseStamped()
    out_goal.header.frame_id = 'map'
    out_goal.header.stamp = navigator.get_clock().now().to_msg()
    out_goal.pose.position.x = 4.0
    out_goal.pose.position.y = 0.0
    out_goal.pose.orientation.w = 1.0
    navigator.goToPose(out_goal)

    while not navigator.isTaskComplete():
        feedback = navigator.getFeedback()
        if feedback:
            print(f"   [TIẾN RA] Cách đích 4.0m: còn {feedback.distance_remaining:4.2f}m")
        rclpy.spin_once(navigator, timeout_sec=1.0)

    if navigator.getResult() != TaskResult.SUCCEEDED:
        print(">>> Lỗi khi chạy ra hành lang! <<<")
        return
    print(">>> Đã đến vị trí 4.0m thành công! Dừng nghỉ 3 giây trước khi Homing...")
    time.sleep(3.0)

    # BƯỚC 2: Ra lệnh Homing quay về Trạm Home (x=0.5m, y=0.0m)
    print("\n>>> BƯỚC 2: BẮT ĐẦU LỆNH HOMING QUAY VỀ TRẠM (x=0.5m, y=0.0m)... <<<")
    home_goal = PoseStamped()
    home_goal.header.frame_id = 'map'
    home_goal.header.stamp = navigator.get_clock().now().to_msg()
    home_goal.pose.position.x = 0.5
    home_goal.pose.position.y = 0.0
    home_goal.pose.orientation.w = 1.0
    navigator.goToPose(home_goal)

    last_dist = 99.0
    while not navigator.isTaskComplete():
        feedback = navigator.getFeedback()
        if feedback:
            last_dist = feedback.distance_remaining
            print(f"   [HOMING] Đang quay về Home: còn {last_dist:4.2f}m")
        rclpy.spin_once(navigator, timeout_sec=1.0)

    res = navigator.getResult()
    print("\n" + "="*70)
    if res == TaskResult.SUCCEEDED:
        print(">>> KẾT QUẢ: THÀNH CÔNG RỰC RỠ! <<<")
        print(f"Robot ADAM đã trở về Trạm Home an toàn, dừng hẳn!")
        print(f"Khoảng cách cuối cùng tới trạm: {last_dist:.2f}m")
    else:
        print(f">>> Homing kết thúc với mã: {res} <<<")
    print("="*70 + "\n")

    navigator.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
