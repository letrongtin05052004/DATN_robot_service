import sys,time,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from dynamic_scenarios import TransportClient,scenario,model_sdf
from crowd_scenarios import fresh_robot
import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan
from tf2_ros import Buffer,TransformListener
from gz.transport13 import Node
from gz.msgs10.double_v_pb2 import Double_V
assert fresh_robot();c=TransportClient();d=scenario('opposing',person=True);d['name']+='_'+str(time.time_ns());c.call('spawn',name=d['name'],sdf=model_sdf(d));g=Node();person=[];g.subscribe(Double_V,'/model/'+d['name']+'/motion/state',lambda m:person.append(list(m.data)))
rclpy.init();n=rclpy.create_node('person_perception_probe');tf=Buffer();listener=TransformListener(tf,n);pending=[];rows=[]
n.create_subscription(LaserScan,'/scan',lambda m:pending.append(m),qos_profile_sensor_data)
start=time.monotonic();enabled=False
try:
 while time.monotonic()-start<22:
  rclpy.spin_once(n,timeout_sec=.02)
  if not enabled and time.monotonic()-start>3:
   c.call('enable',name=d['name'],enabled=True);enabled=True
  while pending:
   m=pending.pop(0);stamp=rclpy.time.Time.from_msg(m.header.stamp)
   if not tf.can_transform('map',m.header.frame_id,stamp):continue
   t=tf.lookup_transform('map',m.header.frame_id,stamp).transform;q=t.rotation;a=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
   rows.append({'stamp':m.header.stamp.sec+m.header.stamp.nanosec/1e9,'origin':[t.translation.x,t.translation.y,a],'angle_min':m.angle_min,'angle_increment':m.angle_increment,'ranges':[v if math.isfinite(v) and .15<v<5 else None for v in m.ranges]})
finally:
 Path(__file__).with_name('person_scan_probe.json').write_text(json.dumps({'scenario':d,'scans':rows,'person_telemetry':person}));c.call('remove',name=d['name']);c.close();n.destroy_node();rclpy.shutdown()
print('scans',len(rows),'telemetry',len(person))
