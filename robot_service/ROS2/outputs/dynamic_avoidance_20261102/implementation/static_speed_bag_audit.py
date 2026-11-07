"""Offline measured speed audit of existing static runner; no robot control."""
import pathlib,json,math,bisect,sys
import rosbag2_py,rclpy
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message
from tf2_ros import Buffer
from rclpy.duration import Duration
from rclpy.time import Time
from test_dynamic_navigation import speed_audit
root=pathlib.Path.cwd();out=root/'outputs/dynamic_avoidance_20261102/live';trace=json.loads((out/'static_speed_baseline_trajectory.json').read_text());controls=json.loads((out/'static_speed_baseline_control.json').read_text());base=json.loads((out/'static_speed_baseline.json').read_text());rclpy.init();tf=Buffer(cache_time=Duration(seconds=1000));r=rosbag2_py.SequentialReader();r.open(rosbag2_py.StorageOptions(uri=str(out/'static_speed_bag'),storage_id='sqlite3'),rosbag2_py.ConverterOptions('',''));types={t.name:get_message(t.type) for t in r.get_all_topics_and_types()};odom=[];cmd=[];clock=None
while r.has_next():
 topic,raw,rec=r.read_next();m=deserialize_message(raw,types[topic])
 if topic in ['/tf','/tf_static']:
  for t in m.transforms:(tf.set_transform_static if topic=='/tf_static' else tf.set_transform)(t,'bag')
 elif topic=='/clock':clock=m.clock.sec+m.clock.nanosec*1e-9
 elif topic=='/odom':odom.append((m,clock))
 elif topic=='/cmd_vel_nav' and clock is not None:cmd.append((clock,m.linear.x,m.angular.z))
ct=[x[0] for x in cmd];report={'scope':'fresh original static runner; trace-anchored intervals, not exact goal-send/result boundaries; enough for measured failure, cannot certify exact-boundary PASS','legs':{},'base_status':base['status'],'avoidance_verified':base['avoidance_verified']}
for leg,target in [('outbound_point',(-5.,11.025)),('return_home_online_replanning',(8.,10.5))]:
 phase=[x for x in trace if x['phase']==leg];lo,hi=phase[0]['sim_seconds'],phase[-1]['sim_seconds'];rows=[];errors=[];rawrows=[];prev=None
 for m,received in odom:
  t=m.header.stamp.sec+m.header.stamp.nanosec*1e-9
  if not lo<=t<=hi:continue
  raw={'sim_s':t,'clock_at_receipt':received,'frame':m.header.frame_id,'child':m.child_frame_id,'vx':m.twist.twist.linear.x,'vy':m.twist.twist.linear.y};rawrows.append(raw)
  if raw['frame']!='odom' or raw['child']!='base_footprint' or not all(math.isfinite(x) for x in [t,raw['vx'],raw['vy']]) or t<=0 or (prev is not None and t<=prev):errors.append({'raw':raw,'error':'frame_finite_order'});continue
  prev=t
  try:q=tf.lookup_transform('map','base_footprint',Time.from_msg(m.header.stamp)).transform
  except Exception as e:errors.append({'raw':raw,'error':type(e).__name__,'message':str(e)});continue
  yaw=math.atan2(2*(q.rotation.w*q.rotation.z+q.rotation.x*q.rotation.y),1-2*(q.rotation.y**2+q.rotation.z**2));i=bisect.bisect_right(ct,t)-1;c=cmd[i] if i>=0 and 0<=t-cmd[i][0]<=.15 else None
  rows.append({'sim_s':t,'speed_mps':math.hypot(raw['vx'],raw['vy']),'x':q.translation.x,'y':q.translation.y,'yaw':yaw,'goal_distance_m':math.hypot(q.translation.x-target[0],q.translation.y-target[1]),'nav_v':c[1] if c else None,'nav_w':c[2] if c else None,'cmd_receipt_sim_s':c[0] if c else None})
 path=next((p['points'] for p in controls['plans'] if p['phase']==leg and p['frame']=='map' and len(p['points'])>=2),[]);a=speed_audit(rows,path,events=());gaps=[b['sim_s']-a['sim_s'] for a,b in zip(rows,rows[1:])];coverage={'start':lo,'end':hi,'rows':len(rows),'head_gap':rows[0]['sim_s']-lo if rows else None,'tail_gap':hi-rows[-1]['sim_s'] if rows else None,'max_gap':max(gaps,default=None),'errors':len(errors)};violations=[{'row':row,'audit':s} for row,s in zip(rows,a['samples']) if any(k in s['reasons'] for k in ['crawl','overspeed','straight_slow'])]
 report['legs'][leg]={'audit':a,'coverage':coverage,'errors':errors,'raw_rows':rawrows,'rows':rows,'violation_examples':violations[:10],'violations_n':len(violations)}
report['speed_verdict']='FAIL' if any(not x['audit']['pass'] for x in report['legs'].values()) else 'NOT_CERTIFIED_EXACT_BOUNDARIES';(out/'static_speed_bag_audit.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k!='legs'},indent=2))
for k,v in report['legs'].items():print(k,v['coverage'],'failures',v['audit']['failures'],'max',v['audit']['max_speed_mps'],'straight',v['audit']['straight_longest_s'],'violations',v['violations_n'],'example',v['violation_examples'][:1])
rclpy.shutdown()
