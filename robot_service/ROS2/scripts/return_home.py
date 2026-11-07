#!/usr/bin/env python3
import os
import time
import yaml
import rclpy
from geometry_msgs.msg import PoseStamped
from nav2_simple_commander.robot_navigator import BasicNavigator, TaskResult


def load_home_pose():
    # Mặc định toạ độ Home của toà nhà IUH (đã căn tâm toà nhà về 0,0)
    home_x = 8.0
    home_y = 10.5
    home_yaw = 3.14159

    yaml_path = "/home/tinle/DATN/robot_service/ROS2/src/adam_bringup/config/iuh_x03_waypoints.yaml"
    if os.path.exists(yaml_path):
        try:
            with open(yaml_path, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f)
                if 'waypoints' in data and 'home' in data['waypoints']:
                    pose = data['waypoints']['home']['pose']
                    home_x, home_y, home_yaw = pose[0], pose[1], pose[2]
        except Exception:
            pass
    return home_x, home_y, home_yaw


def main():
    home_x, home_y, home_yaw = load_home_pose()
    print("==================================================")
    print(f"   LỆNH ĐIỀU HƯỚNG ROBOT ADAM VỀ HOMING ({home_x}, {home_y}) ")
    print("==================================================")
    rclpy.init()
    navigator = BasicNavigator()

    home_pose = PoseStamped()
    home_pose.header.frame_id = 'map'
    home_pose.header.stamp = navigator.get_clock().now().to_msg()
    home_pose.pose.position.x = float(home_x)
    home_pose.pose.position.y = float(home_y)
    home_pose.pose.position.z = 0.0
    # Yaw = 3.14159 -> w = 0.0, z = 1.0 (quay 180 độ)
    home_pose.pose.orientation.z = 1.0
    home_pose.pose.orientation.w = 0.0

    print(f"Đang phát lệnh điều hướng Adam quay về Home ({home_x:.1f}, {home_y:.1f})...")
    navigator.goToPose(home_pose)

    while not navigator.isTaskComplete():
        feedback = navigator.getFeedback()
        if feedback:
            dist = feedback.distance_remaining
            time_left = feedback.estimated_time_remaining
            print(f"   Đang về Home... Khoảng cách còn: {dist:.2f} m (ước tính: {time_left.sec}s)")
        time.sleep(1.0)

    result = navigator.getResult()
    if result == TaskResult.SUCCEEDED:
        print(f"\n>>> THÀNH CÔNG: Robot ADAM đã trở về trạm Home ({home_x}, {home_y}) an toàn! <<<")
    elif result == TaskResult.CANCELED:
        print("\nLệnh Homing bị huỷ.")
    elif result == TaskResult.FAILED:
        print("\nLệnh Homing thất bại.")
    else:
        print(f"\nKết quả tác vụ: {result}")

    navigator.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
