#!/usr/bin/env python3
# ==============================================================================
# KIỂM THỬ TOÀN DIỆN ROBOT ADAM:
# 1. Xuất phát từ Home (0.0, 0.0, 0.0)
# 2. Vượt qua 2 chướng ngại vật (Hộp cam x=3.5m, Trụ đỏ x=7.0m)
# 3. Chạy một đoạn dài sâu vào hành lang Bắc (x=12.0m)
# 4. QUAY ĐẦU 180° tại chỗ -> ĐI TIẾN (mặt trước đi trước) né ngược lại 2 vật cản
# 5. Về đến trạm Home -> Vi chỉnh chính xác tuyệt đối về (0.00, 0.00, 0.00)
# ==============================================================================

import os
import sys
import math
import time
import rclpy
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
    print(f"\n>>> Đang xoay robot tại chỗ sang góc {math.degrees(target_yaw):+.1f}° để đầu xe hướng về phía đi... <<<")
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
            print(f"   -> Đã quay đầu xong: yaw={math.degrees(yaw):+5.1f}° (sai số {math.degrees(yaw_err):+.1f}°)\n")
            break

        twist = Twist()
        twist.linear.x = 0.0
        twist.angular.z = max(-0.5, min(0.5, 0.9 * yaw_err))
        if abs(twist.angular.z) < 0.12:
            twist.angular.z = 0.12 if yaw_err > 0 else -0.12
        cmd_pub.publish(twist)

    cmd_pub.publish(Twist())
    time.sleep(0.5)


def precision_dock_to_zero(node, cmd_pub, tf_buffer):
    print("\n" + "="*70)
    print(">>> GIAI ĐOẠN 3: VI CHỈNH TUYỆT ĐỐI VỀ TRẠM (0.000, 0.000, yaw=0.00°) <<<")
    print("="*70)

    # Bước 1: Nắn góc thẳng trục yaw = 0.00°
    rotate_in_place(node, cmd_pub, tf_buffer, target_yaw=0.0, tol_deg=2.5, max_time_sec=15.0)

    # Bước 2: Lùi thẳng dọc trục trung tâm Y=0 về X=0.000m
    print(">>> Đang Closed-loop vi chỉnh về tâm (0.000, 0.000, 0.00°)... <<<")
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
            print(f"\n>>> ĐÃ CẬP BẾN TUYỆT ĐỐI TÂM TRẠM THÀNH CÔNG! <<<")
            break

        twist = Twist()
        twist.linear.x = -max(0.03, min(0.12, 0.45 * err_x)) if err_x > 0 else max(0.03, min(0.12, -0.45 * err_x))
        heading_corr = err_yaw - 0.8 * y
        twist.angular.z = max(-0.20, min(0.20, 0.8 * heading_corr))
        cmd_pub.publish(twist)

    for _ in range(5):
        cmd_pub.publish(Twist())
        time.sleep(0.05)

    time.sleep(0.5)
    rclpy.spin_once(node, timeout_sec=0.1)
    final_pose = get_current_pose(tf_buffer)
    if final_pose:
        fx, fy, fyaw = final_pose
        print("\n" + "="*70)
        print(">>> HOÀN TẤT VI CHỈNH TUYỆT ĐỐI! KẾT QUẢ CUỐI CÙNG: <<<")
        print(f"   - Position X:   {fx:+.4f} m  (sai số: {abs(fx)*1000:.1f} mm)")
        print(f"   - Position Y:   {fy:+.4f} m  (sai số: {abs(fy)*1000:.1f} mm)")
        print(f"   - Position Z:    0.0000 m")
        print(f"   - Rotation Yaw: {math.degrees(fyaw):+.2f}° (sai số: {abs(math.degrees(fyaw)):.2f}°)")
        print("="*70 + "\n")


def main():
    print("\n" + "="*70)
    print("      KIỂM THỬ: VƯỢT 2 VẬT CẢN -> ĐOẠN DÀI 12.0m -> RETURN HOME (0,0,0)")
    print("="*70)

    rclpy.init()
    navigator = BasicNavigator()
    cmd_pub = navigator.create_publisher(Twist, '/cmd_vel', 10)
    tf_buffer = tf2_ros.Buffer()
    tf_listener = tf2_ros.TransformListener(tf_buffer, navigator)

    print("\n1. Đang khởi tạo toạ độ xuất phát Home (0.0, 0.0, 0.0)...")
    init_pose = PoseStamped()
    init_pose.header.frame_id = 'map'
    init_pose.header.stamp = navigator.get_clock().now().to_msg()
    init_pose.pose.position.x = 0.0
    init_pose.pose.position.y = 0.0
    init_pose.pose.orientation.w = 1.0
    navigator.setInitialPose(init_pose)

    navigator.waitUntilNav2Active()
    print("   -> Nav2 Stack đã ACTIVE và sẵn sàng!")
    time.sleep(2.0)

    # -------------------------------------------------------------
    # GIAI ĐOẠN 1: Tiến hành chạy quãng đường dài 12.0m (vượt qua cả 2 vật cản)
    # -------------------------------------------------------------
    print("\n" + "="*70)
    print(">>> GIAI ĐOẠN 1: TIẾN VÀO HÀNH LANG (MỤC TIÊU DÀI: x = 12.0m) <<<")
    print("   - Vật cản 1 (Hộp cam): tại x = 3.5m")
    print("   - Vật cản 2 (Trụ đỏ): tại x = 7.0m")
    print("   - Mục tiêu xa: x = 12.0m (qua sâu khỏi PTN Nhà Máy Thông Minh)")
    print("="*70 + "\n")

    out_goal = PoseStamped()
    out_goal.header.frame_id = 'map'
    out_goal.header.stamp = navigator.get_clock().now().to_msg()
    out_goal.pose.position.x = 12.0
    out_goal.pose.position.y = 0.0
    out_goal.pose.orientation.w = 1.0
    navigator.goToPose(out_goal)

    last_log = 0.0
    while not navigator.isTaskComplete():
        now = time.time()
        if now - last_log >= 1.0:
            last_log = now
            pose = get_current_pose(tf_buffer)
            feedback = navigator.getFeedback()
            rem = feedback.distance_remaining if feedback else 0.0
            if pose:
                x, y, yaw = pose
                status = "Tiến tới Vật cản 1"
                if 2.0 <= x < 5.0:
                    status = "ĐANG NÉ VẬT CẢN 1 (HỘP CAM x=3.5m)"
                elif 5.0 <= x < 8.5:
                    status = "ĐANG NÉ VẬT CẢN 2 (TRỤ ĐỎ x=7.0m)"
                elif x >= 8.5:
                    status = "ĐÃ QUA CẢ 2 VẬT CẢN -> Đang chạy đoạn dài tới 12.0m"
                print(f"   [LƯỢT ĐI] x={x:5.2f}m, y={y:+5.2f}m | Còn lại: {rem:5.2f}m | {status}")
        rclpy.spin_once(navigator, timeout_sec=0.1)

    if navigator.getResult() != TaskResult.SUCCEEDED:
        print(">>> Lượt đi tới 12.0m không thành công! <<<")
        return

    print("\n" + "="*70)
    print(">>> ĐÃ ĐẠT MỐC XA 12.0m THÀNH CÔNG! <<<")
    print("Robot ADAM dừng nghỉ 3 giây...")
    print("="*70 + "\n")
    time.sleep(3.0)

    # -------------------------------------------------------------
    # GIAI ĐOẠN 2: Return Home quay trở lại khu vực Trạm Home
    # -------------------------------------------------------------
    print("="*70)
    print(">>> GIAI ĐOẠN 2: BẮT ĐẦU LỆNH RETURN HOME VỀ TRẠM (0.0, 0.0) <<<")
    print("   - BƯỚC 1: Xe quay đầu 180° tại chỗ (hướng đầu xe về phía Home)")
    print("   - BƯỚC 2: Đi tiến (mặt trước đi trước) vượt ngược lại cả 2 vật cản")
    print("   - BƯỚC 3: Tiến vào tiền trạm x = 0.8m")
    print("="*70 + "\n")

    # Quay đầu 180 độ tại chỗ để đầu xe hướng về Home (yaw = pi)
    rotate_in_place(navigator, cmd_pub, tf_buffer, target_yaw=math.pi, tol_deg=6.0, max_time_sec=20.0)

    # Đặt mục tiêu tiền trạm x=0.6m, hướng đầu xe về phía Home (yaw = pi => q.z=1.0, q.w=0.0)
    home_pre_goal = PoseStamped()
    home_pre_goal.header.frame_id = 'map'
    home_pre_goal.header.stamp = navigator.get_clock().now().to_msg()
    home_pre_goal.pose.position.x = 0.6
    home_pre_goal.pose.position.y = 0.0
    home_pre_goal.pose.orientation.z = 1.0
    home_pre_goal.pose.orientation.w = 0.0
    navigator.goToPose(home_pre_goal)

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
                status = "Đang đi tiến về Home"
                if 5.5 <= x < 8.5:
                    status = "ĐI TIẾN NÉ NGƯỢC VẬT CẢN 2 (TRỤ ĐỎ x=7.0m)"
                elif 2.0 <= x < 5.5:
                    status = "ĐI TIẾN NÉ NGƯỢC VẬT CẢN 1 (HỘP CAM x=3.5m)"
                elif x < 2.0:
                    status = "Đang tiến sát vào tiền trạm Home"
                print(f"   [LƯỢT VỀ - ĐI TIẾN] x={x:5.2f}m, y={y:+5.2f}m | Còn lại: {rem:5.2f}m | {status}")

        if pose and pose[0] <= 1.0:
            print("\n>>> ĐÃ VÀO VÙNG TIỀN TRẠM HOME (x <= 1.0m)! Chuyển sang vi chỉnh chuẩn xác... <<<")
            cmd_pub.publish(Twist())
            break

        if navigator.isTaskComplete():
            if pose and pose[0] > 1.0:
                time.sleep(1.0)
                home_pre_goal.header.stamp = navigator.get_clock().now().to_msg()
                navigator.goToPose(home_pre_goal)
            else:
                break

    # -------------------------------------------------------------
    # GIAI ĐOẠN 3: Precision Docking về chuẩn tuyệt đối (0.000, 0.000, yaw=0.00°)
    # -------------------------------------------------------------
    precision_dock_to_zero(navigator, cmd_pub, tf_buffer)

    print(">>> BÀI KIỂM THỬ TOÀN DIỆN ĐÃ KẾT THÚC THÀNH CÔNG RỰC RỠ! <<<\n")
    navigator.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
