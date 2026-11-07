import json,math,time
from pathlib import Path
import rclpy
from rclpy.parameter import Parameter
from sensor_msgs.msg import LaserScan
from std_msgs.msg import String
from rclpy.qos import qos_profile_sensor_data
from tf2_ros import Buffer,TransformListener
rclpy.init();n=rclpy.create_node('adam_static_scan_capture',parameter_overrides=[Parameter('use_sim_time',value=True)])
tf=Buffer();listener=TransformListener(tf,n);pending=[];frames=[];states=[]
out=Path('outputs/dynamic_avoidance_20261102/live/static_scan_capture.json')
def scan(m):pending.append(m)
def process():
 for m in pending[:]:
  try:l=tf.lookup_transform('odom',m.header.frame_id,rclpy.time.Time.from_msg(m.header.stamp)).transform
  except Exception:
   if n.get_clock().now().nanoseconds*1e-9-(m.header.stamp.sec+m.header.stamp.nanosec*1e-9)>.5:pending.remove(m)
   continue
  q=l.rotation;a=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z));points=[]
  for i,v in enumerate(m.ranges):
   if not math.isfinite(v) or not max(.15,m.range_min)<v<min(5.,m.range_max):points.append(None);continue
   angle=a+m.angle_min+i*m.angle_increment;points.append([l.translation.x+v*math.cos(angle),l.translation.y+v*math.sin(angle)])
  frames.append({'sim_s':m.header.stamp.sec+m.header.stamp.nanosec*1e-9,'origin':[l.translation.x,l.translation.y],'points':points});pending.remove(m)
n.create_subscription(LaserScan,'/scan',scan,qos_profile_sensor_data)
n.create_subscription(String,'/dynamic_speed_guard/state',lambda m:states.append(json.loads(m.data)),10)
n.create_timer(.02,process)
try:
 end=time.monotonic()+240
 while time.monotonic()<end:rclpy.spin_once(n,timeout_sec=.1)
finally:
 out.write_text(json.dumps({'source':'static_final_repeat timestamped odom scan points','frames':frames,'guard_states':states}));n.destroy_node();rclpy.shutdown();print('Captured',len(frames),'frames')
