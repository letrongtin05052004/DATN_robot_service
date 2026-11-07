"""Read-only short raw-scan probe for offline shape classification debugging."""
import json,math,time
from pathlib import Path
import rclpy
from rclpy.parameter import Parameter
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan
from tf2_ros import Buffer,TransformListener
rclpy.init();n=rclpy.create_node('adam_readonly_shape_probe',parameter_overrides=[Parameter('use_sim_time',value=True)]);tf=Buffer();listener=TransformListener(tf,n);pending=[];rows=[]
n.create_subscription(LaserScan,'/scan',lambda m:pending.append(m),qos_profile_sensor_data)
end=time.monotonic()+55
while time.monotonic()<end:
 rclpy.spin_once(n,timeout_sec=.02)
 while pending:
  m=pending[0];stamp=rclpy.time.Time.from_msg(m.header.stamp)
  if not tf.can_transform('map',m.header.frame_id,stamp):
   if len(pending)>4:pending.pop(0);continue
   break
  pending.pop(0);p=tf.lookup_transform('map',m.header.frame_id,stamp).transform;q=p.rotation;yaw=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
  rows.append({'stamp_s':m.header.stamp.sec+m.header.stamp.nanosec*1e-9,'origin':[p.translation.x,p.translation.y,yaw],'angle_min':m.angle_min,'angle_increment':m.angle_increment,'ranges':[v if math.isfinite(v) and .15<v<5 else None for v in m.ranges]})
Path(__file__).with_name('static_scan_probe.json').write_text(json.dumps(rows));print('scans',len(rows));n.destroy_node();rclpy.shutdown()
