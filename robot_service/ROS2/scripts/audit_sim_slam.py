#!/usr/bin/env python3
"""Read-only simulation audit: compare fused/wheel odom with Gazebo and save map previews.

Never publishes pose, TF, velocities or goals. No Gazebo pose enters SLAM/EKF.
"""
import argparse
import json
import math
from pathlib import Path
import time


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--directory',type=Path,required=True)
    args=p.parse_args();args.directory.mkdir(parents=True,exist_ok=True)
    import rclpy
    from tf2_ros import Buffer,TransformListener
    from nav_msgs.msg import Odometry,OccupancyGrid
    from rclpy.qos import QoSProfile,DurabilityPolicy
    from gz.transport13 import Node
    from gz.msgs10.pose_v_pb2 import Pose_V
    from PIL import Image
    rclpy.init();n=rclpy.create_node('sim_slam_validation');buffer=Buffer();listener=TransformListener(buffer,n);gz=Node();s={}
    def cb(msg):
        for p in msg.pose:
            if p.name=='adam_robot':s['world']=[p.position.x,p.position.y,2*math.atan2(p.orientation.z,p.orientation.w)]
    topic='/world/iuh_x03_world/dynamic_pose/info';gz.subscribe(Pose_V,topic,cb)
    for topic_name,key in [('/odom','odom'),('/wheel/odom','raw_wheel')]:
        n.create_subscription(Odometry,topic_name,lambda m,key=key:s.update({key:[m.pose.pose.position.x,m.pose.pose.position.y,2*math.atan2(m.pose.pose.orientation.z,m.pose.pose.orientation.w)]}),10)
    n.create_subscription(OccupancyGrid,'/map',lambda m:s.update(grid=m),QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL))
    started=last=last_image=time.monotonic()
    try:
        with (args.directory/'pose_audit.jsonl').open('a') as out:
            while time.monotonic()-started<2400:
                rclpy.spin_once(n,timeout_sec=.1);now=time.monotonic()
                if now-last<1 or 'world' not in s or 'odom' not in s:continue
                last=now;record={'world':s['world'],'odom':s['odom']};w=s['world']
                expected=[8-w[0],10.5-w[1]]
                for key in ['odom','raw_wheel']:
                    if key in s:
                        record[key]=s[key];record[key+'_position_error']=math.dist(s[key][:2],expected)
                        record[key+'_yaw_error']=math.remainder(s[key][2]-(w[2]-math.pi),2*math.pi)
                try:
                    t=buffer.lookup_transform('map','base_footprint',rclpy.time.Time()).transform
                    record['map']=[t.translation.x,t.translation.y,2*math.atan2(t.rotation.z,t.rotation.w)]
                except Exception:pass
                out.write(json.dumps(record)+'\n');out.flush();(args.directory/'pose_latest.json').write_text(json.dumps(record,indent=2))
                if now-last_image>10 and 'grid' in s:
                    last_image=now;m=s['grid'];Image.frombytes('L',(m.info.width,m.info.height),bytes(205 if v<0 else 0 if v>=65 else 254 for v in m.data)).transpose(Image.Transpose.FLIP_TOP_BOTTOM).save(args.directory/'live_map.png')
                try:
                    if json.loads((args.directory/'progress.json').read_text()).get('phase') in ['complete','failed']:break
                except Exception:pass
    finally:
        gz.unsubscribe(topic);n.destroy_node();rclpy.shutdown()


if __name__=='__main__':main()
