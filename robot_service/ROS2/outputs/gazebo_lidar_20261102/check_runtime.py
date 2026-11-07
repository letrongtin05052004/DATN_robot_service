#!/usr/bin/env python3
"""Read-only runtime checks; source Jazzy/workspace and select test domain first."""
import json
import math
from pathlib import Path
import time

import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan
from tf2_ros import Buffer, TransformListener

rclpy.init()
node = rclpy.create_node('adam_runtime_readonly_check')
buffer = Buffer()
listener = TransformListener(buffer, node)
scans = []
node.create_subscription(LaserScan, '/scan', scans.append, qos_profile_sensor_data)
end = time.monotonic() + 15
try:
    while time.monotonic() < end:
        rclpy.spin_once(node, timeout_sec=.1)
    assert len(scans) >= 10, f'Too few scans: {len(scans)}'
    elapsed = ((scans[-1].header.stamp.sec - scans[0].header.stamp.sec)
               + (scans[-1].header.stamp.nanosec - scans[0].header.stamp.nanosec) * 1e-9)
    assert elapsed > 0, 'Scan timestamps did not advance'
    assert all(s.header.frame_id == 'laser_frame' for s in scans)
    assert all(len(s.ranges) == 360 for s in scans)
    assert any(math.isfinite(v) for v in scans[-1].ranges)
    transforms = {}
    for parent, child in [('map', 'odom'), ('odom', 'base_footprint'),
                          ('base_footprint', 'laser_frame')]:
        transform = buffer.lookup_transform(parent, child, rclpy.time.Time()).transform
        transforms[parent + '/' + child] = [transform.translation.x,
                                            transform.translation.y, transform.translation.z]
    publishers = [p.node_name for p in node.get_publishers_info_by_topic('/cmd_vel')]
    assert publishers == ['collision_monitor'], publishers
    nodes = node.get_node_names()
    assert 'amcl' in nodes and not any('slam_toolbox' in n for n in nodes), nodes
    camera_topics = [name for name, types in node.get_topic_names_and_types()
                     if any(t in ['sensor_msgs/msg/Image', 'sensor_msgs/msg/PointCloud2',
                                  'sensor_msgs/msg/CameraInfo'] for t in types)]
    assert not camera_topics, camera_topics
    result = dict(status='PASS', scan_messages=len(scans), scan_sim_seconds=elapsed,
                  scan_hz=(len(scans)-1)/elapsed, scan_frame=scans[-1].header.frame_id,
                  samples=360, cmd_vel_publishers=publishers, transforms=transforms,
                  camera_topics=camera_topics)
    Path(__file__).with_suffix('.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))
finally:
    node.destroy_node()
    rclpy.shutdown()
