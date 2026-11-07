#!/usr/bin/env python3
# ==============================================================================
# LỆNH ĐIỀU HƯỚNG TỰ ĐỘNG ROBOT ADAM VỀ TRẠM HOMING (0.00, 0.00, 0.00) TUYỆT ĐỐI
# Kết hợp 3 giai đoạn chuẩn mực:
# 1. Quay đầu xe hướng về phía Trạm Home (đi tiến mặt trước, không đi lùi)
# 2. Nav2 tự hành đi tiến (Forward) vượt mọi vật cản về tiền trạm (x <= 1.0m)
# 3. Precision Docking: Xoay về yaw=0.0° và vi chỉnh hồi tiếp TF về (0.000, 0.000, 0.000)
# ==============================================================================

import os
import sys
import math
import time

try:
    import rclpy
except ImportError:
    setup_cmd = (
        'source /opt/ros/jazzy/setup.bash && '
        'source /home/tinle/DATN/robot_service/ROS2/install/setup.bash 2>/dev/null && '
        'export ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET && '
        f'python3 "{os.path.abspath(__file__)}"'
    )
    os.system(f'bash -c "{setup_cmd}"')
    sys.exit(0)

from geometry_msgs.msg import PoseStamped, Twist
from nav2_simple_commander.robot_navigator import BasicNavigator, TaskResult
import tf2_ros


def get_current_pose(tf_buffer):
    try:
        t = tf_buffer.lookup_transform('map', 'base_footprint', rclpy.time.Time())
        x = t.transform.translation.x
        y = t.transform.translation.y
        q = t.transform.rotation
        siny_cosp = 2.0 * (q.w * q.z + q.x * q.y)
        cosy_cosp = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
        yaw = math.atan2(siny_cosp, cosy_cosp)
        return x, y, yaw
    except Exception:
        return None


def rotate_in_place(node, cmd_pub, tf_buffer, target_yaw, tol_deg=5.0, max_time_sec=20.0):
    tol_rad = math.radians(tol_deg)
    start_t = time.time()
    while time.time() - start_t < max_time_sec:
        rclpy.spin_once(node, timeout_sec=0.03)
        pose = get_current_pose(tf_buffer)
        if not pose:
            continue
        x, y, yaw = pose
        yaw_err = math.atan2(math.sin(target_yaw - yaw), math.cos(target_yaw - yaw))
        if abs(yaw_err) < tol_rad:
            cmd_pub.publish(Twist())
            break

        twist = Twist()
        twist.linear.x = 0.0
        twist.angular.z = max(-0.5, min(0.5, 0.9 * yaw_err))
        if abs(twist.angular.z) < 0.12:
            twist.angular.z = 0.12 if yaw_err > 0 else -0.12
        cmd_pub.publish(twist)

    cmd_pub.publish(Twist())
    time.sleep(0.5)


def precision_dock(node, cmd_pub, tf_buffer):
    print("\n" + "="*60)
    print(">>> GIAI ĐOẠN 2: VI CHỈNH HỒI TIẾP VỀ TUYỆT ĐỐI (0.000, 0.000, yaw=0.0°) <<<")
    print("="*60)

    # Nắn thẳng góc yaw = 0.0
    rotate_in_place(node, cmd_pub, tf_buffer, target_yaw=0.0, tol_deg=2.5, max_time_sec=15.0)

    start_t = time.time()
    while time.time() - start_t < 30.0:
        rclpy.spin_once(node, timeout_sec=0.03)
        pose = get_current_pose(tf_buffer)
        if not pose:
            continue
        x, y, yaw = pose

        err_x = x - 0.0
        err_yaw = math.atan2(math.sin(0.0 - yaw), math.cos(0.0 - yaw))

        if abs(err_x) < 0.025 and abs(err_yaw) < 0.025:
            cmd_pub.publish(Twist())
            print(f"\n============================================================")
            print(f">>> ĐÃ CẬP BẾN TUYỆT ĐỐI TRẠM HOMING THÀNH CÔNG! <<<")
            print(f"   - Position X:   {x:+.4f} m  (sai số: {abs(x)*1000:.1f} mm)")
            print(f"   - Position Y:   {y:+.4f} m  (sai số: {abs(y)*1000:.1f} mm)")
            print(f"   - Position Z:    0.0000 m")
            print(f"   - Rotation Yaw: {math.degrees(yaw):+.2f}° (sai số: {abs(math.degrees(yaw)):.2f}°)")
            print(f"============================================================\n")
            return True

        twist = Twist()
        twist.linear.x = -max(0.03, min(0.12, 0.45 * err_x)) if err_x > 0 else max(0.03, min(0.12, -0.45 * err_x))
        heading_corr = err_yaw - 0.8 * y
        twist.angular.z = max(-0.20, min(0.20, 0.8 * heading_corr))
        cmd_pub.publish(twist)

    for _ in range(5):
        cmd_pub.publish(Twist())
        time.sleep(0.05)

    return True


def main():
    print("\n" + "="*60)
    print(">>> ĐANG GỬI LỆNH ĐIỀU HƯỚNG ADAM VỀ TRẠM HOMING (0, 0, 0)... <<<")
    print("="*60)

    rclpy.init()
    navigator = BasicNavigator()
    cmd_pub = navigator.create_publisher(Twist, '/cmd_vel', 10)
    tf_buffer = tf2_ros.Buffer()
    tf_listener = tf2_ros.TransformListener(tf_buffer, navigator)

    navigator.waitUntilNav2Active()

    pose = None
    for _ in range(20):
        rclpy.spin_once(navigator, timeout_sec=0.1)
        pose = get_current_pose(tf_buffer)
        if pose:
            break
        time.sleep(0.1)

    # Nếu đang ở hành lang (x > 1.0m) và đang quay mặt ra xa (yaw gần 0), quay đầu 180° lại
    if pose:
        x, y, yaw = pose
        if x > 1.0 and abs(yaw) < math.pi / 2:
            print(">>> Robot đang hướng ra xa, tiến hành quay đầu 180° hướng về phía Home... <<<")
            rotate_in_place(navigator, cmd_pub, tf_buffer, target_yaw=math.pi)

    # Giai đoạn 1: Nav2 chạy đi tiến về tiền trạm x=0.6m
    print(">>> BƯỚC 1: Nav2 đang dẫn đường tự hành (ĐI TIẾN) về tiền trạm Home...")
    goal_pose = PoseStamped()
    goal_pose.header.frame_id = 'map'
    goal_pose.header.stamp = navigator.get_clock().now().to_msg()
    goal_pose.pose.position.x = 0.6
    goal_pose.pose.position.y = 0.0
    goal_pose.pose.orientation.z = 1.0
    goal_pose.pose.orientation.w = 0.0
    navigator.goToPose(goal_pose)

    last_log = 0.0
    while True:
        rclpy.spin_once(navigator, timeout_sec=0.1)
        pose = get_current_pose(tf_buffer)
        now = time.time()
        if now - last_log >= 1.0:
            last_log = now
            feedback = navigator.getFeedback()
            rem = feedback.distance_remaining if feedback else 0.0
            if pose:
                x, y, yaw = pose
                print(f"   [HOMING ĐI TIẾN] x={x:5.2f}m, y={y:+5.2f}m | Còn lại: {rem:4.2f}m")

        if pose and pose[0] <= 1.0:
            cmd_pub.publish(Twist())
            break

        if navigator.isTaskComplete():
            break

    # Giai đoạn 2: Precision Docking
    precision_dock(navigator, cmd_pub, tf_buffer)

    navigator.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
