import sys,time,math,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from dynamic_scenarios import TransportClient,scenario,model_sdf,check_spawn_clear
import rclpy
from sensor_msgs.msg import LaserScan
from rclpy.qos import qos_profile_sensor_data
from rclpy.parameter import Parameter
rpc=TransportClient();data=scenario('crossing',person=True);check_spawn_clear(data)
rows=[];rclpy.init();node=rclpy.create_node('pedestrian_scan_capture',parameter_overrides=[Parameter('use_sim_time',value=True)])
def cb(m):
 points=[]
 for i,v in enumerate(m.ranges):
  a=m.angle_min+i*m.angle_increment
  points.append([v*math.cos(a),v*math.sin(a)] if math.isfinite(v) and .15<v<5 else None)
 rows.append({'sim_s':m.header.stamp.sec+m.header.stamp.nanosec*1e-9,'points':points})
node.create_subscription(LaserScan,'/scan',cb,qos_profile_sensor_data)
try:
 rpc.call('spawn',name=data['name'],sdf=model_sdf(data));start=time.monotonic()
 while time.monotonic()-start<2:rclpy.spin_once(node,timeout_sec=.05)
 rpc.call('enable',name=data['name'],enabled=True);start=node.get_clock().now().nanoseconds*1e-9
 end=time.monotonic()+25
 while time.monotonic()<end and node.get_clock().now().nanoseconds*1e-9-start<8:rclpy.spin_once(node,timeout_sec=.05)
 Path(__file__).with_name('person_scans.json').write_text(json.dumps(rows)+'\n');print('Captured',len(rows),'scan frames')
finally:rpc.call('remove',name=data['name']);rpc.close();node.destroy_node();rclpy.shutdown()
