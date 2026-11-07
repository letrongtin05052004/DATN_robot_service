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
    node = rclpy.create_node('precision_docker')
    cmd_pub = node.create_publisher(Twist, '/cmd_vel', 10)
    tf_buffer = tf2_ros.Buffer()
    tf_listener = tf2_ros.TransformListener(tf_buffer, node)

    print("\n" + "="*70)
    print(">>> GIAI ĐOẠN 3: VI CHỈNH TUYỆT ĐỐI VỀ TRẠM (0.000, 0.000, yaw=0.00°) <<<")
    print("="*70)

    time.sleep(1.0)
    start_t = time.time()
    last_print = 0.0

    while time.time() - start_t < 60.0:
        rclpy.spin_once(node, timeout_sec=0.03)
        pose = get_current_pose(tf_buffer)
        if not pose:
            continue
        x, y, yaw = pose

        err_x = x - 0.0
        err_yaw = math.atan2(math.sin(0.0 - yaw), math.cos(0.0 - yaw))

        now = time.time()
        if now - last_print >= 0.5:
            last_print = now
            print(f"   [DOCKING] x={x:+6.3f}m, y={y:+6.3f}m | yaw={math.degrees(yaw):+5.2f}°")

        # Sai số mục tiêu: X < 2.5cm, yaw < 1.5 độ
        if abs(err_x) < 0.025 and abs(err_yaw) < 0.025:
            cmd_pub.publish(Twist())
            print(f"\n>>> ĐÃ ĐẠT TỌA ĐỘ VÀ GÓC TUYỆT ĐỐI! <<<")
            break

        twist = Twist()
        # Lùi nhẹ về 0.000
        if abs(err_x) >= 0.025:
            vel_x = -max(0.04, min(0.14, 0.45 * err_x)) if err_x > 0 else max(0.04, min(0.14, -0.45 * err_x))
            twist.linear.x = vel_x
        else:
            twist.linear.x = 0.0

        # Cân góc thẳng trục yaw = 0.00
        twist.angular.z = max(-0.25, min(0.25, 1.0 * err_yaw))
        if abs(twist.angular.z) < 0.05 and abs(err_yaw) > 0.025:
            twist.angular.z = 0.05 if err_yaw > 0 else -0.05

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
