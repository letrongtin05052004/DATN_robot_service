import json,math,time,subprocess,sys
from pathlib import Path
import rclpy
from rclpy.action import ActionClient
from rclpy.parameter import Parameter
from rclpy.qos import QoSProfile,DurabilityPolicy,ReliabilityPolicy
from action_msgs.msg import GoalStatusArray
from nav2_msgs.action import NavigateToPose
from nav_msgs.msg import OccupancyGrid,Odometry
from geometry_msgs.msg import Twist
sys.path.insert(0,str(Path.cwd()/'scripts'))
from test_balcony_home_route import HOME
rclpy.init();n=rclpy.create_node('bounded_bt_acceptance',parameter_overrides=[Parameter('use_sim_time',value=True)])
a=ActionClient(n,NavigateToPose,'/navigate_to_pose');q=QoSProfile(depth=100,durability=DurabilityPolicy.TRANSIENT_LOCAL,reliability=ReliabilityPolicy.RELIABLE)
report={'cases':[],'events':[],'commands':[],'occupancy':None,'wait_odom':[]};states={};odom=None;active=None;created=False;case=None
out=Path('outputs/dynamic_avoidance_20261102/live/bt_blocker_movement.json')
def now():return n.get_clock().now().nanoseconds*1e-9
def status(m,topic):
 for s in m.status_list:
  key=bytes(s.goal_info.goal_id.uuid).hex();k=(topic,key)
  if states.get(k)!=s.status:report['events'].append({'sim_s':now(),'wall':time.monotonic(),'case':case,'topic':topic,'uuid':key,'status':s.status})
  states[k]=s.status
def command(m,topic):
 waits=[key for (t,key),s in states.items() if t=='wait' and s==2]
 if waits:report['commands'].append({'sim_s':now(),'case':case,'topic':topic,'waits':waits,'v':[m.linear.x,m.linear.y,m.linear.z,m.angular.x,m.angular.y,m.angular.z]})
def onmap(m):
 ix=int((2.-m.info.origin.position.x)/m.info.resolution);iy=int((11.025-m.info.origin.position.y)/m.info.resolution)
 if 0<=ix<m.info.width and 0<=iy<m.info.height:report['occupancy']={'sim_s':now(),'cell':m.data[iy*m.info.width+ix]}
def onodom(m):
 global odom
 odom=(now(),m.twist.twist.linear.x,m.twist.twist.angular.z)
 if any(t=='wait' and status==2 for (t,key),status in states.items()):
  report['wait_odom'].append({'sim_s':now(),'case':case,'vx':odom[1],'w':odom[2],'x':m.pose.pose.position.x,'y':m.pose.pose.position.y})
  if abs(odom[1])>.03 or abs(odom[2])>.03:raise RuntimeError('robot moving during observed Wait')
for t in ['wait','follow_path','navigate_to_pose']:n.create_subscription(GoalStatusArray,'/'+t+'/_action/status',lambda m,t=t:status(m,t),q)
for t in ['cmd_vel_nav','cmd_vel_smoothed','cmd_vel']:n.create_subscription(Twist,'/'+t,lambda m,t=t:command(m,t),100)
n.create_subscription(OccupancyGrid,'/global_costmap/costmap',onmap,q);n.create_subscription(Odometry,'/odom',onodom,50)
def spin_until(pred,wall,sim=None):
 end=time.monotonic()+wall;start=now()
 while not pred():
  if time.monotonic()>end or sim is not None and now()-start>sim:raise TimeoutError('bounded observer timeout')
  rclpy.spin_once(n,timeout_sec=.02)
def wait(f,wall=10):spin_until(f.done,wall);return f.result()
def goal(x,y,yaw):
 global active
 g=NavigateToPose.Goal();g.pose.header.frame_id='map';g.pose.header.stamp=n.get_clock().now().to_msg();g.pose.pose.position.x=float(x);g.pose.pose.position.y=float(y);g.pose.pose.orientation.z=math.sin(yaw/2);g.pose.pose.orientation.w=math.cos(yaw/2)
 active=wait(a.send_goal_async(g));assert active.accepted,'goal rejected';return active.get_result_async()
def result(f):
 global active
 r=f.result();active=None;return {'status':r.status,'error_code':r.result.error_code,'error_msg':r.result.error_msg}
def box(op):
 p=subprocess.run([sys.executable,'outputs/dynamic_avoidance_20261102/live/owned_static_box.py',op],text=True,capture_output=True,timeout=20)
 if p.returncode:raise RuntimeError(p.stderr or p.stdout)
 return json.loads(p.stdout)
try:
 assert a.wait_for_server(timeout_sec=5)
 spin_until(lambda:odom is not None and now()>0,10)
 assert abs(odom[1])<.03 and abs(odom[2])<.03,'robot not settled'
 assert not any(s in [1,2,3] for s in states.values()),'preexisting active action'
 report['spawn']=box('spawn');created=True
 spin_until(lambda:report['occupancy'] is not None and report['occupancy']['cell']>=99,20)
 for label in ['persistent','cancel']:
  case=label;seen={key for (t,key) in states if t=='wait'};f=goal(2,11.025,math.pi);start=now()
  if label=='persistent':spin_until(f.done,120,60)
  else:
   spin_until(lambda:any(t=='wait' and key not in seen and s==2 for (t,key),s in states.items()),30,15)
   report['cancel_sim_s']=now();ack=wait(active.cancel_goal_async(),5);report['cancel_ack_count']=len(ack.goals_canceling);assert ack.goals_canceling
   spin_until(f.done,10)
  r=result(f);r.update(case=label,elapsed_sim=now()-start);report['cases'].append(r);print(r,flush=True)
  assert r['status']==(6 if label=='persistent' else 5),r
  # Allow terminal child-status delivery; no new action started in this interval.
  stamp=now();spin_until(lambda:now()-stamp>=1.,10)
  assert not any(t in ['wait','follow_path'] and s in [1,2,3] for (t,key),s in states.items()),'child remains active'
 report['remove']=box('remove');created=False;case='home';f=goal(HOME['x'],HOME['y'],HOME['yaw']);spin_until(f.done,60);r=result(f);r['case']='home';report['cases'].append(r);assert r['status']==4,r
 report['wait_count']=len({e['uuid'] for e in report['events'] if e['topic']=='wait' and e['case']=='persistent' and e['status']==2})
 assert report['wait_count']==60,report['wait_count']
 report['nonzero_wait_commands']=[c for c in report['commands'] if max(map(abs,c['v']))>1e-6]
 assert not report['nonzero_wait_commands'],'nonzero command during observed Wait'
 report['command_counts']={t:sum(c['topic']==t for c in report['commands']) for t in ['cmd_vel_nav','cmd_vel_smoothed','cmd_vel']}
 assert report['wait_odom'],'missing measured odom during Wait'
 report['max_wait_vx']=max(abs(o['vx']) for o in report['wait_odom']);report['max_wait_w']=max(abs(o['w']) for o in report['wait_odom'])
 report['verdict']='BT_AND_MEASURED_STOP_PASS; COMMAND_FRESHNESS_INSUFFICIENT' if not all(report['command_counts'].values()) else 'PASS'
except Exception as e:report['error']=str(e);report['verdict']='FAIL';print(type(e).__name__,str(e),flush=True)
finally:
 if active is not None:
  try:wait(active.cancel_goal_async(),5);spin_until(lambda:not any(t=='navigate_to_pose' and s in [1,2,3] for (t,key),s in states.items()),10)
  except Exception as e:report['cancel_cleanup_error']=str(e)
 if created:
  try:report['remove']=box('remove')
  except Exception as e:report['remove_error']=str(e)
 out.write_text(json.dumps(report,indent=2));print(report['verdict'],flush=True);n.destroy_node();rclpy.shutdown()
