"""Read-only final simulation evidence, includes cumulative NPC contact counters."""
import sys,time,json,pathlib,hashlib,rclpy
ROOT=pathlib.Path(__file__).resolve().parents[2];DOC=pathlib.Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT/'scripts'))
from dynamic_scenarios import TransportClient
from crowd_scenarios import NAMES
from gz.transport13 import Node
from gz.msgs10.double_v_pb2 import Double_V
from std_msgs.msg import String
from lifecycle_msgs.srv import GetState
rpc=TransportClient()
try:scene=rpc.call('scene')
finally:rpc.close()
rclpy.init();n=rclpy.create_node('random_crowd_final_audit');gz=Node();rows={};state={}
for name in NAMES:gz.subscribe(Double_V,f'/model/{name}/motion/state',lambda m,name=name:rows.update({name:list(m.data)}))
n.create_subscription(String,'/dynamic_speed_guard/state',lambda m:state.update(guard=json.loads(m.data),guard_received=time.monotonic()),10)
clients={s:n.create_client(GetState,'/'+s+'/get_state') for s in ['controller_server','planner_server','bt_navigator','collision_monitor']};futures={};end=time.monotonic()+7
while time.monotonic()<end:
 rclpy.spin_once(n,timeout_sec=.1)
 for s,c in clients.items():
  if s not in futures and c.service_is_ready():futures[s]=c.call_async(GetState.Request())
state['lifecycle']={s:f.result().current_state.label if f.done() and f.result() else 'missing' for s,f in futures.items()}
state['people']=rows;state['model_ids']={m['name']:m['id'] for m in scene if m['name'] in NAMES};state['static_models']=[m for m in scene if m['name'].startswith('adam_manual_random_31031')];state['home_landmark']=any(m['name']=='adam_home_robot_landmark' for m in scene)
state['cmd_vel_publishers']=[p.node_name for p in n.get_publishers_info_by_topic('/cmd_vel')];state['guard_publishers']=[p.node_name for p in n.get_publishers_info_by_topic('/dynamic_speed_guard/state')];state['nodes']=n.get_node_names()
old=json.loads((ROOT/'docs/dynamic_obstacles_20261031/source_manifest.json').read_text());state['world_map_unchanged']=all(hashlib.sha256(pathlib.Path(r['path']).read_bytes()).hexdigest()==r['sha256'] for r in old if '/maps/' in r['path'] or r['path'].endswith('iuh_x03_realistic.sdf'))
checks={'four_people':len(rows)==4,'paused':len(rows)==4 and all(v[6]==0 for v in rows.values()),'no_robot_contact':len(rows)==4 and all(v[8]==1 and v[9]==0 for v in rows.values()),'no_people_wall_contact_counter':all(v[15]==0 and v[16]==0 for v in rows.values()),'one_guard':state['guard_publishers']==['adam_dynamic_speed_guard'],'guard_fresh':time.monotonic()-state.get('guard_received',0)<3.5,'sole_cmd_vel':state['cmd_vel_publishers']==['collision_monitor'],'nav_active':len(state['lifecycle'])==4 and all(v=='active' for v in state['lifecycle'].values()),'no_slam':not any('slam_toolbox' in v for v in state['nodes']),'ten_static':len(state['static_models'])==10,'home_landmark':state['home_landmark'],'world_map_unchanged':state['world_map_unchanged']}
state['checks']=checks;state['status']='PASS' if all(checks.values()) else 'FAIL';(DOC/'runtime_final.json').write_text(json.dumps(state,indent=2)+'\n');print(json.dumps({'status':state['status'],'checks':checks},indent=2))
for name in NAMES:gz.unsubscribe(f'/model/{name}/motion/state')
n.destroy_node();rclpy.shutdown()
