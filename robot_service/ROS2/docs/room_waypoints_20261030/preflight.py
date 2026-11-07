import json,math,sys
from pathlib import Path
import yaml,rclpy
from rclpy.parameter import Parameter
from rclpy.action import ActionClient
from nav2_msgs.action import ComputePathToPose
from geometry_msgs.msg import PoseStamped
from rcl_interfaces.srv import GetParameters
from gz.transport13 import Node as GzNode
from gz.msgs10.empty_pb2 import Empty
from gz.msgs10.scene_pb2 import Scene
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from update_iuh_room_waypoints import entrances,REGISTRY,generate
p=Path(__file__).resolve().parent;registry=yaml.safe_load(REGISTRY.read_text());assert registry==generate(registry)
gz=GzNode();ok,scene=gz.request('/world/iuh_x03_world/scene/info',Empty(),Empty,Scene,3000);assert ok
building=next(m for m in scene.model if m.name=='iuh_building_x03');live={l.name:l for l in building.link}
for key,which,e in entrances(registry):
 link=live[e['door_link']];assert all(abs(getattr(link.pose.position,k)-v)<1e-6 for k,v in zip(['x','y','z'],e['door_center_world'])),key
 visual=next(v for v in link.visual if v.name==e['sign_visual']);assert e['sign_texture'] in str(visual),key
(p/'live_doors_verified.json').write_text(json.dumps({'entrances':15,'source':'live Gazebo scene','world':'iuh_x03_world'},indent=2)+'\n')
rclpy.init();n=rclpy.create_node('room_destination_preflight',parameter_overrides=[Parameter('use_sim_time',value=True)])
def wait(f,timeout=10):
 rclpy.spin_until_future_complete(n,f,timeout_sec=timeout)
 if not f.done():raise TimeoutError('ROS response timeout')
 return f.result()
params={}
for name,keys in {'map_server':['yaml_filename'],'controller_server':['FollowPath.desired_linear_vel','general_goal_checker.xy_goal_tolerance','FollowPath.stateful'],'amcl':['alpha1','alpha2','alpha3','alpha4'],'collision_monitor':['FootprintApproach.enabled']}.items():
 c=n.create_client(GetParameters,'/'+name+'/get_parameters');assert c.wait_for_service(timeout_sec=5)
 reply=wait(c.call_async(GetParameters.Request(names=keys)))
 params[name]={k:rclpy.parameter.parameter_value_to_python(v) for k,v in zip(keys,reply.values)}
assert Path(params['map_server']['yaml_filename']).stem==registry['map_id']
assert params['controller_server']['FollowPath.desired_linear_vel']==.6
assert [x.node_name for x in n.get_publishers_info_by_topic('/cmd_vel')]==['collision_monitor']
(p/'runtime_parameters.json').write_text(json.dumps(params,indent=2)+'\n')
planner=ActionClient(n,ComputePathToPose,'/compute_path_to_pose');assert planner.wait_for_server(timeout_sec=10)
results=[]
for key,which,e in entrances(registry):
 x,y,a=e['pose'];req=ComputePathToPose.Goal();req.goal=PoseStamped();req.goal.header.frame_id='map';req.goal.header.stamp=n.get_clock().now().to_msg();req.goal.pose.position.x=x;req.goal.pose.position.y=y;req.goal.pose.orientation.z=math.sin(a/2);req.goal.pose.orientation.w=math.cos(a/2);req.planner_id='GridBased';req.use_start=False
 handle=wait(planner.send_goal_async(req));assert handle.accepted
 r=wait(handle.get_result_async(),15);assert r.status==4 and r.result.error_code==0 and r.result.path.poses,(key,which,r.result)
 results.append({'room':key,'entrance':which,'door':e['door_link'],'status':r.status,'poses':len(r.result.path.poses)})
 print(key,which,'PLAN PASS',len(r.result.path.poses),flush=True)
(p/'planner_preflight.json').write_text(json.dumps(results,indent=2)+'\n');n.destroy_node();rclpy.shutdown()
