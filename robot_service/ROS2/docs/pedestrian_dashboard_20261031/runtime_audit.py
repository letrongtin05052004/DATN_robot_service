import sys,time,json,pathlib,hashlib
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from dynamic_scenarios import TransportClient
from gz.transport13 import Node
from gz.msgs10.double_v_pb2 import Double_V
import rclpy
from std_msgs.msg import String
rpc=TransportClient()
try:scene=rpc.call('scene')
finally:rpc.close()
rclpy.init();n=rclpy.create_node('pedestrian_handoff_audit');gz=Node();state={}
gz.subscribe(Double_V,'/model/adam_dynamic_crossing/motion/state',lambda m:state.update(person=list(m.data)))
n.create_subscription(String,'/dynamic_speed_guard/state',lambda m:state.update(guard=json.loads(m.data),guard_received=time.monotonic()),10)
end=time.monotonic()+6
while time.monotonic()<end:rclpy.spin_once(n,timeout_sec=.1)
nodes=n.get_node_names();pubs=[p.node_name for p in n.get_publishers_info_by_topic('/cmd_vel')]
old=json.loads((ROOT/'docs/dynamic_obstacles_20261031/source_manifest.json').read_text());unchanged={r['path']:hashlib.sha256(pathlib.Path(r['path']).read_bytes()).hexdigest()==r['sha256'] for r in old if '/maps/' in r['path'] or r['path'].endswith('iuh_x03_realistic.sdf')}
static=[m for m in scene if m['name'].startswith('adam_manual_random_31031')];dynamic=[m for m in scene if m['name'].startswith('adam_dynamic_')]
checks={'ten_static_preserved':len(static)==10,'single_human':len(dynamic)==1 and dynamic[0]['appearance']=='person','person_paused':len(state.get('person',[]))==10 and state['person'][6]==0,'person_no_contact':len(state.get('person',[]))==10 and state['person'][8:10]==[1.,0.],'guard_single':nodes.count('adam_dynamic_speed_guard')==1,'guard_fresh':time.monotonic()-state.get('guard_received',0)<3.5,'sole_cmd_vel':pubs==['collision_monitor'],'no_slam':not any('slam_toolbox' in v for v in nodes),'world_map_unchanged':bool(unchanged) and all(unchanged.values())}
state.update(status='PASS' if all(checks.values()) else 'FAIL',checks=checks,static_models=static,dynamic_models=dynamic,world_map_hash_check=unchanged)
(ROOT/'docs/pedestrian_dashboard_20261031/runtime_final.json').write_text(json.dumps(state,indent=2)+'\n');print(json.dumps({'status':state['status'],'checks':checks,'person_state':state.get('person')},indent=2))
gz.unsubscribe('/model/adam_dynamic_crossing/motion/state');n.destroy_node();rclpy.shutdown()
