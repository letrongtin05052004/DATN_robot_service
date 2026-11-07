#!/usr/bin/env python3
import math
import time
import rclpy
from geometry_msgs.msg import Twist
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


def main():
    rclpy.init()
    node = rclpy.create_node('perfect_zero_docker')
    cmd_pub = node.create_publisher(Twist, '/cmd_vel', 10)
    tf_buffer = tf2_ros.Buffer()
    tf_listener = tf2_ros.TransformListener(tf_buffer, node)

    print("\n" + "="*70)
    print(">>> CÂN TÂM TUYỆT ĐỐI CẢ X VÀ Y VỀ (0.000, 0.000, yaw=0.00°) <<<")
    print("="*70)

    time.sleep(1.0)

    # Bước 1: Tiến nhẹ lên x=0.6m đồng thời bẻ lái đưa Y về 0.00m (tâm hành lang)
    print(">>> Bước 1: Tiến nhẹ căn tâm Y về 0.00m... <<<")
    start_t = time.time()
    while time.time() - start_t < 15.0:
        rclpy.spin_once(node, timeout_sec=0.03)
        pose = get_current_pose(tf_buffer)
        if not pose:
            continue
        x, y, yaw = pose

        # Mục tiêu tiến tới (x=0.6m, y=0.0m)
        target_yaw = math.atan2(0.0 - y, 0.6 - x)
        yaw_err = math.atan2(math.sin(target_yaw - yaw), math.cos(target_yaw - yaw))

        if x >= 0.55 and abs(y) < 0.03:
            cmd_pub.publish(Twist())
            break

        twist = Twist()
        twist.linear.x = 0.10
        twist.angular.z = max(-0.35, min(0.35, 1.2 * yaw_err))
        cmd_pub.publish(twist)

    cmd_pub.publish(Twist())
    time.sleep(0.5)

    # Bước 2: Nắn góc thẳng trục yaw = 0.00°
    print(">>> Bước 2: Nắn thẳng góc yaw = 0.00°... <<<")
    start_t = time.time()
    while time.time() - start_t < 10.0:
        rclpy.spin_once(node, timeout_sec=0.03)
        pose = get_current_pose(tf_buffer)
        if not pose:
            continue
        x, y, yaw = pose
        yaw_err = math.atan2(math.sin(0.0 - yaw), math.cos(0.0 - yaw))
        if abs(yaw_err) < math.radians(1.5):
            cmd_pub.publish(Twist())
            break
        twist = Twist()
        twist.linear.x = 0.0
        twist.angular.z = max(-0.25, min(0.25, 1.0 * yaw_err))
        cmd_pub.publish(twist)

    cmd_pub.publish(Twist())
    time.sleep(0.5)

    # Bước 3: Lùi thẳng dọc trục trung tâm Y=0 về X=0.000m
    print(">>> Bước 3: Lùi thẳng trung tâm về X=0.000m, Y=0.000m... <<<")
    start_t = time.time()
    while time.time() - start_t < 25.0:
        rclpy.spin_once(node, timeout_sec=0.03)
        pose = get_current_pose(tf_buffer)
        if not pose:
            continue
        x, y, yaw = pose

        err_x = x - 0.0
        err_yaw = math.atan2(math.sin(0.0 - yaw), math.cos(0.0 - yaw))

        if abs(err_x) < 0.02 and abs(err_yaw) < 0.02:
            cmd_pub.publish(Twist())
            break

        twist = Twist()
        twist.linear.x = -max(0.03, min(0.10, 0.4 * err_x)) if err_x > 0 else max(0.03, min(0.10, -0.4 * err_x))
        # Giữ thẳng góc và bù nhẹ theo Y
        heading_corr = err_yaw - 0.8 * y
        twist.angular.z = max(-0.15, min(0.15, 0.8 * heading_corr))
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

    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
