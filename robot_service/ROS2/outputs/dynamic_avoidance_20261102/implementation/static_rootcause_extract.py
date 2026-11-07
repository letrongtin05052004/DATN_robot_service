import json,math,bisect,pathlib
import rosbag2_py
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message
p=pathlib.Path('outputs/dynamic_avoidance_20261102'); r=rosbag2_py.SequentialReader();r.open(rosbag2_py.StorageOptions(uri=str(p/'live/static_speed_bag'),storage_id='sqlite3'),rosbag2_py.ConverterOptions('',''));types={x.name:get_message(x.type) for x in r.get_all_topics_and_types()}; clock=None; streams={k:[] for k in ['/cmd_vel_nav','/cmd_vel','/plan']}
while r.has_next():
 topic,raw,_=r.read_next()
 if topic not in streams and topic!='/clock':continue
 m=deserialize_message(raw,types[topic])
 if topic=='/clock':clock=m.clock.sec+m.clock.nanosec/1e9
 elif clock is not None:
  if topic=='/plan':streams[topic].append((clock,[(x.pose.position.x,x.pose.position.y) for x in m.poses]))
  else:streams[topic].append((clock,m.linear.x,m.angular.z))
a=json.loads((p/'live/static_speed_bag_audit.json').read_text()); rows=sum([v['rows'] for v in a['legs'].values()],[])
def near(topic,t):
 s=streams[topic];i=bisect.bisect_right([x[0] for x in s],t)-1
 return s[i] if i>=0 else None
result=[]
for t in [328.7,330,332,334,336,338,340,342,343.5,344,345,346.28,347,350,353,355,356,357,358,359,360,365,374,376,378,380,381.36,383,388,390,392,393.16,393.24,394,395,396,398,400]:
 row=min(rows,key=lambda x:abs(x['sim_s']-t));nav=near('/cmd_vel_nav',t);final=near('/cmd_vel',t);plan=near('/plan',t); info={**row,'nav_bag':nav,'final_bag':final}
 if plan:
  pts=plan[1]; i=min(range(len(pts)),key=lambda i:math.dist(pts[i],(row['x'],row['y'])));j=i
  while j<len(pts)-1 and math.dist(pts[i],pts[j])<1.5:j+=1
  dx=pts[j][0]-row['x'];dy=pts[j][1]-row['y'];angle=math.atan2(dy,dx);info.update(plan_age=t-plan[0],plan_near=pts[i],plan_sample=pts[j],plan_heading_err=math.atan2(math.sin(angle-row['yaw']),math.cos(angle-row['yaw'])))
 result.append(info)
summary=[]
for lo,hi in [(330,343.5),(344,347),(355,359),(381,383),(390,393.2),(393.2,394.5)]:
 q=[x for x in rows if lo<=x['sim_s']<=hi];z={ 'interval':[lo,hi],'odom_min':min(x['speed_mps'] for x in q),'odom_max':max(x['speed_mps'] for x in q),'displacement':math.dist((q[0]['x'],q[0]['y']),(q[-1]['x'],q[-1]['y']))}
 for topic in ['/cmd_vel_nav','/cmd_vel']:
  c=[x for x in streams[topic] if lo<=x[0]<=hi];z[topic]={'n':len(c),'min_v':min(x[1] for x in c),'max_v':max(x[1] for x in c),'mean_v':sum(x[1] for x in c)/len(c),'mean_abs_w':sum(abs(x[2]) for x in c)/len(c)}
 summary.append(z)
(p/'implementation/static_rootcause_samples.json').write_text(json.dumps({'summary':summary,'samples':result},indent=2)); print(json.dumps(summary,indent=2));
for x in result: print('t',x['sim_s'],'pose',*[round(x[k],3) for k in ['x','y','yaw']], 'speed',round(x['speed_mps'],3),'nav',str(x['nav_bag']),'final',str(x['final_bag']),'heading_err',round(x.get('plan_heading_err',0),3))
