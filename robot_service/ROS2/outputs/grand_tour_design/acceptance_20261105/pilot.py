import sys,os,time,json,subprocess,datetime,hashlib,threading
from pathlib import Path
r=Path('/home/tinle/DATN/robot_service/ROS2');sys.path.insert(0,str(r/'scripts'))
from run_grand_tour import get_ros_env,stop_process,wait_for_nav_ready
from grand_tour_scenario import generate_scenario
w=r/'outputs/grand_tour_design/acceptance_20261105';p=w/(sys.argv[1] if len(sys.argv)>1 else 'pilot');p.mkdir(exist_ok=False)
env=get_ros_env(83,'adam_gt_pilot_'+datetime.datetime.now().strftime('%H%M%S'));os.environ.update(env)
(p/'environment.json').write_text(json.dumps({k:env[k] for k in ['ROS_DOMAIN_ID','GZ_PARTITION','DISPLAY']}))
(p/'scenario.json').write_text(json.dumps(generate_scenario(1),indent=2))
la=di=None;files=[]
try:
 log=(p/'launch.log').open('w');files.append(log)
 la=subprocess.Popen(['ros2','launch','adam_bringup','centered_navigation.launch.py','headless:=false','rviz:=true','spawn_x:=8.0','spawn_y:=10.5','spawn_yaw:=3.141592653589793'],env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
 if not wait_for_nav_ready(p/'launch.log',la):raise RuntimeError('Pilot Nav2 startup failed')
 log=(p/'director.log').open('w');files.append(log)
 di=subprocess.Popen([sys.executable,'-u',str(r/'scripts/grand_tour_director.py'),'--scenario',str(p/'scenario.json'),'--events',str(p/'events.jsonl')],env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
 end=time.monotonic()+45
 while time.monotonic()<end:
  if di.poll() is not None:raise RuntimeError('Pilot director failed')
  if (p/'events.jsonl').exists() and 'director_initialized' in (p/'events.jsonl').read_text():break
  time.sleep(.2)
 else:raise RuntimeError('Pilot director readiness timeout')
 import rclpy
 from rclpy.parameter import Parameter
 from tf2_ros import Buffer,TransformListener
 from gz.transport13 import Node as GzNode
 from gz.msgs10.pose_v_pb2 import Pose_V
 from gz.msgs10.double_v_pb2 import Double_V
 from PIL import ImageGrab
 import math
 rclpy.init();node=rclpy.create_node('grand_tour_pilot_observer',parameter_overrides=[Parameter('use_sim_time',value=True)])
 tf=Buffer();li=TransformListener(tf,node);gz=GzNode();lock=threading.Lock();records={};pose={}
 def world(msg):
  for x in msg.pose:
   if x.name=='adam_robot':
    with lock:pose.update(x=x.position.x,y=x.position.y,sim_s=msg.header.stamp.sec+msg.header.stamp.nsec*1e-9)
 gz.subscribe(Pose_V,'/world/iuh_x03_world/dynamic_pose/info',world)
 for actor in generate_scenario(1)['actors']:
  def cb(msg,ident=actor['id']):
   v=list(msg.data)
   if len(v)>=10:
    with lock:records.setdefault(ident,[]).append({'sim_s':v[0],'active':v[6],'x':v[2],'y':v[3]})
  gz.subscribe(Double_V,'/model/'+actor['name']+'/motion/state',cb)
 end=time.monotonic()+12
 samples=[]
 while time.monotonic()<end:
  rclpy.spin_once(node,timeout_sec=.05)
  try:
   tr=tf.lookup_transform('map','base_footprint',rclpy.time.Time()).transform
   with lock:wr=dict(pose)
   if wr:samples.append({'world':wr,'map':[tr.translation.x,tr.translation.y],'offset_m':math.hypot(wr['x']-tr.translation.x,wr['y']-tr.translation.y)})
  except Exception:pass
 ImageGrab.grab(xdisplay=':1').save(p/'gui.png')
 (p/'gui_timestamp.txt').write_text(datetime.datetime.now().astimezone().isoformat())
 (p/'observer_graph.json').write_text(json.dumps({'nodes':node.get_node_names(),'topics':node.get_topic_names_and_types()},indent=2))
 for name,cmd in [('nodes',['ros2','node','list','--no-daemon','--spin-time','3']),('topics',['ros2','topic','list','--no-daemon','--spin-time','3']),('amcl_simtime',['ros2','param','get','/amcl','use_sim_time'])]:
  res=subprocess.run(cmd,env=env,text=True,capture_output=True,timeout=20);(p/(name+'.log')).write_text(res.stdout+res.stderr)
 report={'purpose':'infrastructure pilot only; robot not commanded; not an acceptance round','actor_streams':{},'world_map_samples':samples[:1]+samples[-1:],'gui_file':'gui.png'}
 for ident,rows in records.items():
  duration=rows[-1]['sim_s']-rows[0]['sim_s'];report['actor_streams'][ident]={'samples':len(rows),'measured_hz':(len(rows)-1)/duration if duration else None,'all_disabled':all(x['active']==0 for x in rows),'duration_sim_s':duration}
 (p/'report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2),flush=True)
 node.destroy_node();rclpy.shutdown()
finally:
 stop_process(di,timeout_s=30);stop_process(la)
 for f in files:f.close()
 subprocess.run(['ps','-eo','pid,ppid,pgid,comm'],stdout=(p/'processes_after.log').open('w'))
