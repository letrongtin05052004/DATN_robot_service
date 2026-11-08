#!/usr/bin/env python3
"""ROS 2 Bridge Node connecting to adam_spine on Raspberry Pi 5.

Receives real-time RPLiDAR 2D scan and telemetry over TCP,
performs footprint box filtering, and publishes:
  - /scan (raw sensor_msgs/msg/LaserScan)
  - /scan_filtered (filtered sensor_msgs/msg/LaserScan)
"""

import math
import select
import socket
import threading
import time

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import LaserScan


class AdamSpineBridgeNode(Node):
    def __init__(self) -> None:
        super().__init__("adam_spine_bridge")

        self.declare_parameter("spine_host", "192.168.1.121")
        self.declare_parameter("spine_port", 9090)
        self.declare_parameter("frame_id", "laser_frame")

        # Box filter parameters
        self.declare_parameter("box_filter_enabled", True)
        self.declare_parameter("box_min_x", -0.22)
        self.declare_parameter("box_max_x", 0.22)
        self.declare_parameter("box_min_y", -0.20)
        self.declare_parameter("box_max_y", 0.20)

        self.spine_host = self.get_parameter("spine_host").get_parameter_value().string_value
        self.spine_port = self.get_parameter("spine_port").get_parameter_value().integer_value
        self.frame_id = self.get_parameter("frame_id").get_parameter_value().string_value

        self.box_enabled = self.get_parameter("box_filter_enabled").get_parameter_value().bool_value
        self.min_x = self.get_parameter("box_min_x").get_parameter_value().double_value
        self.max_x = self.get_parameter("box_max_x").get_parameter_value().double_value
        self.min_y = self.get_parameter("box_min_y").get_parameter_value().double_value
        self.max_y = self.get_parameter("box_max_y").get_parameter_value().double_value

        self.scan_pub = self.create_publisher(LaserScan, "/scan", 10)
        self.filtered_scan_pub = self.create_publisher(LaserScan, "/scan_filtered", 10)

        self.running = True
        self.sock = None
        self.net_thread = threading.Thread(target=self._network_worker, daemon=True)
        self.net_thread.start()

        self.get_logger().info(
            f"AdamSpineBridgeNode started. Connecting to Pi 5 at {self.spine_host}:{self.spine_port}..."
        )

    def _network_worker(self) -> None:
        while self.running:
            try:
                self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                self.sock.settimeout(3.0)
                self.sock.connect((self.spine_host, self.spine_port))
                self.get_logger().info(f"Connected to Pi 5 adam_spine at {self.spine_host}:{self.spine_port}")

                buf = ""
                while self.running:
                    r, _, _ = select.select([self.sock], [], [], 0.5)
                    if not r:
                        continue
                    chunk = self.sock.recv(4096).decode("utf-8", errors="ignore")
                    if not chunk:
                        break
                    buf += chunk
                    while "\n" in buf:
                        line, buf = buf.split("\n", 1)
                        if line.startswith("SCAN,"):
                            self._publish_scan(line)

            except Exception as e:
                self.get_logger().warn(f"Bridge connection dropped: {e}. Retrying in 2s...")
                if self.sock:
                    try:
                        self.sock.close()
                    except Exception:
                        pass
                time.sleep(2.0)

    def _publish_scan(self, line: str) -> None:
        parts = line.strip().split(",")
        if len(parts) < 361:
            return

        try:
            ranges = [float(x) for x in parts[1:361]]
        except ValueError:
            return

        now_msg = self.get_clock().now().to_msg()

        msg = LaserScan()
        msg.header.stamp = now_msg
        msg.header.frame_id = self.frame_id

        msg.angle_min = -math.pi
        msg.angle_max = math.pi
        msg.angle_increment = (2.0 * math.pi) / 360.0
        msg.time_increment = (1.0 / 10.0) / 360.0
        msg.scan_time = 0.10
        msg.range_min = 0.12
        msg.range_max = 12.0

        # Rotate so index 0 is at -pi
        shifted_ranges = ranges[180:] + ranges[:180]
        msg.ranges = shifted_ranges

        # 1. Publish raw scan
        self.scan_pub.publish(msg)

        # 2. Footprint box filter
        filtered_ranges = list(shifted_ranges)
        if self.box_enabled:
            for i in range(360):
                r = shifted_ranges[i]
                if not math.isfinite(r) or r < 0.10 or r > 12.0:
                    continue
                angle = msg.angle_min + i * msg.angle_increment
                x = r * math.cos(angle)
                y = r * math.sin(angle)
                # If inside body bounding box, filter out
                if self.min_x <= x <= self.max_x and self.min_y <= y <= self.max_y:
                    filtered_ranges[i] = float("inf")

        filtered_msg = LaserScan()
        filtered_msg.header = msg.header
        filtered_msg.angle_min = msg.angle_min
        filtered_msg.angle_max = msg.angle_max
        filtered_msg.angle_increment = msg.angle_increment
        filtered_msg.time_increment = msg.time_increment
        filtered_msg.scan_time = msg.scan_time
        filtered_msg.range_min = msg.range_min
        filtered_msg.range_max = msg.range_max
        filtered_msg.ranges = filtered_ranges

        self.filtered_scan_pub.publish(filtered_msg)

    def destroy_node(self) -> None:
        self.running = False
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = AdamSpineBridgeNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
