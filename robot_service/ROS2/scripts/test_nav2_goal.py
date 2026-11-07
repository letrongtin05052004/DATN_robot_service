#!/usr/bin/env python3
import os
import signal
import subprocess
import time
import rclpy
from geometry_msgs.msg import PoseStamped, PoseWithCovarianceStamped
from nav2_simple_commander.robot_navigator import BasicNavigator, TaskResult


def main():
    print("=== KIỂM THỬ TỰ ĐỘNG NAV2 TRÊN ROBOT ADAM ===")
    env = os.environ.copy()
    env['DISPLAY'] = ':1'

    # 1. Khởi động sim_navigation ở chế độ headless không GUI
    print("1. Khởi động mô phỏng và Nav2 stack...")
    cmd = "source /opt/ros/jazzy/setup.bash && source /home/tinle/DATN/robot_service/ROS2/install/setup.bash && ros2 launch adam_bringup sim_navigation.launch.py headless:=true rviz:=false"
    proc = subprocess.Popen(cmd, shell=True, executable='/bin/bash', env=env, preexec_fn=os.setsid)

    time.sleep(15)

    # 2. Khởi tạo navigator
    print("2. Đang kết nối tới Nav2 và đợi các node kích hoạt...")
    rclpy.init()
    navigator = BasicNavigator()

    # Đợi amcl và bt_navigator kích hoạt
    navigator._waitForNodeToActivate('amcl')
    navigator._waitForNodeToActivate('bt_navigator')
    print("Các node Nav2 và AMCL đã active!")

    # Phát toạ độ ban đầu (0, 0) với timestamp từ simulation clock
    init_pub = navigator.create_publisher(PoseWithCovarianceStamped, '/initialpose', 10)
    time.sleep(1.0)
    msg = PoseWithCovarianceStamped()
    msg.header.frame_id = 'map'
    msg.header.stamp = navigator.get_clock().now().to_msg()
    msg.pose.pose.position.x = 0.0
    msg.pose.pose.position.y = 0.0
    msg.pose.pose.orientation.w = 1.0
    msg.pose.covariance[0] = 0.25
    msg.pose.covariance[7] = 0.25
    msg.pose.covariance[35] = 0.06
    init_pub.publish(msg)
    print("Đã phát toạ độ xuất phát (0, 0) vào /initialpose")
    time.sleep(2.0)

    # 3. Gửi mục tiêu NavigateToPose phía sau Cột trụ 1 (x=1.5, y=1.2)
    # Mục tiêu đặt tại x=1.5, y=2.0 -> Robot phải tự vẽ đường né qua cột trụ
    goal_pose = PoseStamped()
    goal_pose.header.frame_id = 'map'
    goal_pose.header.stamp = navigator.get_clock().now().to_msg()
    goal_pose.pose.position.x = 1.5
    goal_pose.pose.position.y = 2.0
    goal_pose.pose.position.z = 0.0
    goal_pose.pose.orientation.w = 1.0

    print(f"3. Gửi mục tiêu điều hướng: ({goal_pose.pose.position.x}, {goal_pose.pose.position.y}) né cột trụ 1...")
    navigator.goToPose(goal_pose)

    start_time = time.time()
    while not navigator.isTaskComplete() and (time.time() - start_time < 50):
        feedback = navigator.getFeedback()
        if feedback:
            dist = feedback.distance_remaining
            time_left = feedback.estimated_time_remaining
            print(f"   Khoảng cách còn lại: {dist:.2f} m (thời gian ước tính: {time_left.sec}s)")
        time.sleep(1.0)

    result = navigator.getResult()
    if result == TaskResult.SUCCEEDED:
        print(">>> THÀNH CÔNG RỰC RỠ: Robot ADAM đã tự hành và né cản thành công tới đích! <<<")
    elif result == TaskResult.CANCELED:
        print("Tác vụ bị huỷ.")
    elif result == TaskResult.FAILED:
        print("Tác vụ thất bại.")
    else:
        print(f"Kết quả tác vụ: {result}")

    cleanup(proc)


def cleanup(proc):
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except:
        pass
    time.sleep(2)
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except:
        pass
    print("Đã dọn dẹp tiến trình mô phỏng.")


if __name__ == '__main__':
    main()
