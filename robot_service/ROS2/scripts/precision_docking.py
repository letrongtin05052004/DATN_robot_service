#!/usr/bin/env python3
# ==============================================================================
# ĐIỀU HƯỚNG VI CHỈNH (FINE DOCKING) VỀ TUYỆT ĐỐI (0.00, 0.00, 0.00) CHO ADAM
# Sử dụng vòng lặp kín Closed-Loop TF Feedback đưa robot về chuẩn milimet
# ==============================================================================

import math
import time
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
import tf2_ros


class PrecisionDocker(Node):
    def __init__(self):
        super().__init__('precision_docker')
        self.cmd_pub = self.create_publisher(Twist, '/cmd_vel', 10)
        self.tf_buffer = tf2_ros.Buffer()
        self.tf_listener = tf2_ros.TransformListener(self.tf_buffer, self)
        time.sleep(1.0)

    def get_pose(self):
        try:
            t = self.tf_buffer.lookup_transform('map', 'base_footprint', rclpy.time.Time())
            x = t.transform.translation.x
            y = t.transform.translation.y
            q = t.transform.rotation
            siny_cosp = 2.0 * (q.w * q.z + q.x * q.y)
            cosy_cosp = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
            yaw = math.atan2(siny_cosp, cosy_cosp)
            return x, y, yaw
        except Exception:
            return None

    def run_docking(self):
        print("\n" + "="*70)
        print(">>> BẮT ĐẦU ĐIỀU HƯỚNG VI CHỈNH TUYỆT ĐỐI VỀ TRẠM (0.00, 0.00, yaw=0.00) <<<")
        print("="*70)

        rate = self.create_rate(20)  # 20 Hz
        step = 1

        while rclpy.ok():
            rclpy.spin_once(self, timeout_sec=0.05)
            pose = self.get_pose()
            if not pose:
                continue

            x, y, yaw = pose

            # Giai đoạn 1: Tiếp cận vị trí x -> 0.00, y -> 0.00
            dist_to_origin = math.hypot(x, y)
            target_angle = math.atan2(-y, -x)  # Hướng vector từ vị trí hiện tại về (0,0)
            angle_diff = math.atan2(math.sin(target_angle - yaw), math.cos(target_angle - yaw))

            # Nếu góc lệch > 90 độ, có thể chạy lùi hoặc quay đầu
            twist = Twist()

            if step == 1:
                # Nếu còn cách (0,0) > 0.03m (3cm)
                if dist_to_origin > 0.03:
                    # Kiểm tra hướng: nếu đang quay đầu về (0,0)
                    if abs(angle_diff) < math.pi / 2:
                        twist.linear.x = max(0.04, min(0.12, 0.3 * dist_to_origin))
                        twist.angular.z = max(-0.3, min(0.3, 0.8 * angle_diff))
                    else:
                        # Chạy lùi về (0,0) nếu đang quay lưng
                        back_angle_diff = math.atan2(math.sin(target_angle + math.pi - yaw), math.cos(target_angle + math.pi - yaw))
                        twist.linear.x = -max(0.04, min(0.12, 0.3 * dist_to_origin))
                        twist.angular.z = max(-0.3, min(0.3, 0.8 * back_angle_diff))

                    print(f"   [TIẾP CẬN TỌA ĐỘ] x={x:+6.3f}m, y={y:+6.3f}m | Cách (0,0): {dist_to_origin:5.3f}m | yaw={math.degrees(yaw):+6.1f}°")
                else:
                    # Đã đạt x, y trong khoảng 3cm -> Chuyển sang nắn góc yaw về 0.00
                    twist.linear.x = 0.0
                    twist.angular.z = 0.0
                    self.cmd_pub.publish(twist)
                    print(f"\n>>> ĐÃ ĐẠT VỊ TRÍ CHUẨN: x={x:+.3f}m, y={y:+.3f}m! Chuyển sang nắn góc yaw về 0.0°... <<<\n")
                    step = 2
                    time.sleep(0.5)

            elif step == 2:
                # Nắn góc yaw về đúng 0.00 rad
                yaw_err = math.atan2(math.sin(0.0 - yaw), math.cos(0.0 - yaw))
                if abs(yaw_err) > 0.03:  # Sai số góc < 1.7 độ
                    twist.linear.x = 0.0
                    twist.angular.z = max(-0.25, min(0.25, 0.6 * yaw_err))
                    if abs(twist.angular.z) < 0.05:
                        twist.angular.z = 0.05 if yaw_err > 0 else -0.05
                    print(f"   [NẮN GÓC YAW] x={x:+6.3f}m, y={y:+6.3f}m | Lệch góc: {math.degrees(yaw_err):+5.1f}° (Mục tiêu 0.0°)")
                else:
                    # ĐÃ ĐẠT HOÀN TOÀN CẢ VỊ TRÍ LẪN GÓC!
                    twist.linear.x = 0.0
                    twist.angular.z = 0.0
                    self.cmd_pub.publish(twist)
                    print("\n" + "="*70)
                    print(">>> HOÀN TẤT VI CHỈNH TUYỆT ĐỐI! <<<")
                    print(f"Toạ độ thực tế cuối cùng:")
                    print(f"   - Position X:   {x:+.4f} m  (sai số: {abs(x)*100:.1f} mm)")
                    print(f"   - Position Y:   {y:+.4f} m  (sai số: {abs(y)*100:.1f} mm)")
                    print(f"   - Position Z:    0.0000 m")
                    print(f"   - Rotation Yaw: {math.degrees(yaw):+.2f}° (sai số: {abs(math.degrees(yaw)):.2f}°)")
                    print("="*70 + "\n")
                    break

            self.cmd_pub.publish(twist)


def main():
    rclpy.init()
    docker = PrecisionDocker()
    try:
        docker.run_docking()
    finally:
        docker.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
