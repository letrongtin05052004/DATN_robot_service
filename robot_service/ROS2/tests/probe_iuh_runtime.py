#!/usr/bin/env python3
"""Opt-in integration probe: default stationary spawn, dynamic world, active local costmap.

Run in an isolated ROS_DOMAIN_ID / GZ_PARTITION. Moves only adam_dynamic_cart.
No navigation goals or robot velocity commands. Restores the cart to its start.
"""
import argparse
import json
import math
from pathlib import Path
import subprocess
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--expect-measured-map', action='store_true',
                        help='Also require the widened static map and AMCL map->base TF')
    args = parser.parse_args()
    if not args.run:
        parser.error('Use --run to opt into moving the test cart')
    import rclpy
    import importlib.util
    from rclpy.qos import qos_profile_sensor_data, QoSProfile, DurabilityPolicy, ReliabilityPolicy
    from sensor_msgs.msg import LaserScan
    from nav_msgs.msg import OccupancyGrid
    from gz.transport13 import Node
    from gz.msgs10.pose_v_pb2 import Pose_V

    rclpy.init()
    ros = rclpy.create_node('iuh_scene_runtime_probe')
    gz = Node()
    latest = {}
    poses = []
    ros.create_subscription(LaserScan, '/scan', lambda msg: latest.update(scan=msg), qos_profile_sensor_data)
    qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL,
                     reliability=ReliabilityPolicy.RELIABLE)
    ros.create_subscription(OccupancyGrid, '/local_costmap/costmap',
                            lambda msg: latest.update(costmap=msg), qos)
    if args.expect_measured_map:
        from tf2_ros import Buffer, TransformListener
        tf_buffer = Buffer()
        tf_listener = TransformListener(tf_buffer, ros)
        ros.create_subscription(OccupancyGrid, '/map', lambda msg: latest.update(map=msg), qos)

    def pose_cb(msg):
        for p in msg.pose:
            if p.name == 'adam_dynamic_cart':
                poses.append((p.position.x, p.position.y))

    gz.subscribe(Pose_V, '/model/adam_dynamic_cart/pose', pose_cb)
    script = Path(__file__).resolve().parents[1]/'scripts/iuh_dynamic_obstacle.py'
    spec = importlib.util.spec_from_file_location('cart', script)
    cart = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cart)

    def spin(seconds):
        end = time.monotonic()+seconds
        while time.monotonic() < end:
            rclpy.spin_once(ros, timeout_sec=.05)

    def place(x):
        cart.set_cart_pose(x)

    def snapshot():
        assert 'scan' in latest and 'costmap' in latest, 'Missing scan or active local costmap'
        scan, cm = latest['scan'], latest['costmap']
        # Default world spawn (8,10.5,pi) corresponds to odom (0,0,0).
        # Laser origin in odom = (.125,0), near cart center in odom = (1.5,-.3).
        hits = []
        for i, distance in enumerate(scan.ranges):
            if not math.isfinite(distance):
                continue
            angle = scan.angle_min+i*scan.angle_increment
            x, y = .125+distance*math.cos(angle), distance*math.sin(angle)
            if 1.20 <= x <= 1.80 and -.56 <= y <= -.04:
                hits.append(distance)
        occupied = []
        for iy in range(cm.info.height):
            y = cm.info.origin.position.y+(iy+.5)*cm.info.resolution
            for ix in range(cm.info.width):
                x = cm.info.origin.position.x+(ix+.5)*cm.info.resolution
                if 1.20 <= x <= 1.80 and -.56 <= y <= -.04:
                    occupied.append(cm.data[iy*cm.info.width+ix])
        return {'scan_stamp': scan.header.stamp.sec+scan.header.stamp.nanosec*1e-9,
                'costmap_stamp': cm.header.stamp.sec+cm.header.stamp.nanosec*1e-9,
                'scan_frame': scan.header.frame_id, 'costmap_frame': cm.header.frame_id,
                'scan_hits_in_near_cart_box': len(hits),
                'median_hit_range': sorted(hits)[len(hits)//2] if hits else None,
                'lethal_cells_in_near_cart_box': occupied.count(100)}

    result = {}
    try:
        # Validate the shipped simulation-clock controller as well as direct test placement.
        proc = subprocess.Popen(['python3', str(script), '--enable', '--duration', '5'],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        end = time.monotonic()+30
        while proc.poll() is None and time.monotonic() < end:
            spin(.1)
        if proc.poll() is None:
            proc.terminate()
        output, _ = proc.communicate(timeout=5)
        assert proc.returncode == 0, output
        assert len(poses) >= 2, 'No cart pose telemetry'
        travel = max(x for x, _ in poses)-min(x for x, _ in poses)
        assert travel > .05, f'Cart did not move: {travel}'
        result['controller'] = {'exit_code': proc.returncode, 'pose_samples': len(poses),
                                'x_travel': travel, 'output': output.strip()}
        for phase, x in [('far', 2), ('near', 6.5), ('cleared', 2)]:
            place(x)
            spin(5)
            result[phase] = snapshot()
            print(phase, result[phase], flush=True)
        assert result['near']['scan_hits_in_near_cart_box'] >= 5
        assert result['near']['lethal_cells_in_near_cart_box'] >= 3
        assert result['far']['scan_hits_in_near_cart_box'] == 0
        assert result['cleared']['scan_hits_in_near_cart_box'] == 0
        assert result['cleared']['lethal_cells_in_near_cart_box'] == 0
        if args.expect_measured_map:
            from PIL import Image
            import hashlib
            msg = latest['map']
            assert (msg.info.width, msg.info.height) == (880, 840)
            assert msg.header.frame_id == 'map'
            assert abs(msg.info.resolution-.05) < 1e-6
            assert (msg.info.origin.position.x, msg.info.origin.position.y) == (-22., -20.)
            source = Path(__file__).resolve().parents[1]/'src/adam_bringup/maps/iuh_x03_measured.pgm'
            image = Image.open(source).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            expected = bytes(100 if v == 0 else 0 if v == 254 else 255 for v in image.getdata())
            actual = bytes(v % 256 for v in msg.data)
            assert actual == expected, 'Published map differs from widened collision map'
            transform = tf_buffer.lookup_transform('map', 'base_footprint', rclpy.time.Time())
            t = transform.transform.translation
            q = transform.transform.rotation
            yaw = math.atan2(2*(q.w*q.z+q.x*q.y), 1-2*(q.y*q.y+q.z*q.z))
            assert math.hypot(t.x-8, t.y-10.5) < .3, f'Incorrect map pose: {t}'
            assert abs(math.remainder(yaw-math.pi, 2*math.pi)) < .2
            result['map'] = {'width': msg.info.width, 'height': msg.info.height,
                             'origin': [-22., -20.], 'resolution': msg.info.resolution,
                             'occupancy_sha256': hashlib.sha256(actual).hexdigest(),
                             'robot_pose_in_map': [t.x, t.y, yaw]}
        result['status'] = 'PASS'
    except Exception as exc:
        result.update(status='CHANGES_REQUIRED', error=str(exc))
        raise
    finally:
        place(2)
        args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False)+'\n')
        ros.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
