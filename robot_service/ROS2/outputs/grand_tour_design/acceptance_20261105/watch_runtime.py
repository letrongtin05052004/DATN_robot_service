import sys,os,time,json,datetime,subprocess
from pathlib import Path
r=Path('/home/tinle/DATN/robot_service/ROS2');sys.path.insert(0,str(r/'scripts'))
from run_grand_tour import get_ros_env
from PIL import ImageGrab
out=sorted(r.glob('outputs/grand_tour_acceptance_*'))[-1]
partition='adam_gt_'+out.name.removeprefix('grand_tour_acceptance_')
env=get_ros_env(83,partition);os.environ.update(env)
p=out/'observations';p.mkdir(exist_ok=True)
(p/'environment.json').write_text(json.dumps({k:env[k] for k in ['ROS_DOMAIN_ID','GZ_PARTITION','DISPLAY']}))
start=time.monotonic();last=-100.;graph_done=False;node=None
try:
 while time.monotonic()-start<3600:
  if (out/'tour_summary.json').exists():break
  log=out/'launch.log'
  if log.exists() and 'Navigation active after simulation clock/TF readiness' in log.read_text(errors='replace'):
   if time.monotonic()-last>=40:
    stamp=datetime.datetime.now().astimezone().isoformat()
    name=datetime.datetime.now().strftime('gui_%H%M%S')
    ImageGrab.grab(xdisplay=':1').save(p/(name+'.png'));(p/(name+'.txt')).write_text(stamp)
    last=time.monotonic()
   if not graph_done and time.monotonic()-start>15:
    import rclpy
    from rclpy.parameter import Parameter
    rclpy.init();node=rclpy.create_node('grand_tour_readonly_observer',parameter_overrides=[Parameter('use_sim_time',value=True)])
    until=time.monotonic()+4
    while time.monotonic()<until:rclpy.spin_once(node,timeout_sec=.1)
    (p/'ros_graph.json').write_text(json.dumps({'nodes':node.get_node_names(),'topics':node.get_topic_names_and_types(),'observed_at':datetime.datetime.now().astimezone().isoformat()},indent=2))
    graph_done=True
   for proc in Path('/proc').iterdir():
    if not proc.name.isdigit():continue
    try:
     cmd=(proc/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace')
     if '/bt_navigator' not in cmd:continue
     pe=dict(x.split(b'=',1) for x in (proc/'environ').read_bytes().split(b'\0') if b'=' in x)
     if pe.get(b'GZ_PARTITION',b'').decode()!=partition:continue
     lines=[l for l in (proc/'maps').read_text().splitlines() if 'adam_detour_gate_bt_node.so' in l]
     if lines:(p/'runtime_loaded_plugin.json').write_text(json.dumps({'pid':int(proc.name),'observed_at':datetime.datetime.now().astimezone().isoformat(),'maps':lines},indent=2))
    except (OSError,ValueError):pass
  time.sleep(2)
finally:
 if node:
  node.destroy_node();rclpy.shutdown()
print(str(out),flush=True)
