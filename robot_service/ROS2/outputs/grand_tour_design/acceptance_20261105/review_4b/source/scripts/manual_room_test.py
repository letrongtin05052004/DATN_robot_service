#!/usr/bin/env python3
"""Manual ADAM room tests in Gazebo: Nav2 actions, Home preemption and CSV audit."""
import argparse,datetime,fcntl,json,math,os,queue,shutil,sys,threading,time
from pathlib import Path
from zoneinfo import ZoneInfo
import yaml
from adam_manual_core import Coordinator,Recorder,StallWatchdog,CostmapRefreshGate,refresh_after_home,destinations


def wall_now():return datetime.datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).isoformat(timespec='milliseconds')

def detect_session():
 import rclpy
 from rcl_interfaces.srv import GetParameters
 domain=os.environ.get('ROS_DOMAIN_ID','74');parts=set()
 for proc in Path('/proc').iterdir():
  if not proc.name.isdigit():continue
  try:
   cmd=(proc/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='ignore')
   if 'ros2 launch adam_bringup ' not in cmd or not any(x in cmd for x in ['centered_navigation.launch.py','manual_room_test.launch.py']):continue
   env=dict(v.split(b'=',1) for v in (proc/'environ').read_bytes().split(b'\0') if b'=' in v)
   if env.get(b'ROS_DOMAIN_ID',b'0').decode()==domain and b'GZ_PARTITION' in env:parts.add(env[b'GZ_PARTITION'].decode())
  except (OSError,ValueError):pass
 selected=os.environ.get('GZ_PARTITION')
 if len(parts)>1 and not selected:raise RuntimeError('Có nhiều phiên Gazebo; cần chọn GZ_PARTITION của phiên cần điều khiển.')
 if selected and parts and selected not in parts:raise RuntimeError('GZ_PARTITION khác phiên Nav2 đang chạy trong ROS domain này.')
 partition=selected or (next(iter(parts)) if parts else 'adam_manual_room_test')
 rclpy.init();n=rclpy.create_node('adam_manual_session_probe');c=n.create_client(GetParameters,'/map_server/get_parameters');existing=c.wait_for_service(timeout_sec=2.0);n.destroy_node();rclpy.shutdown()
 if existing and not parts and not selected:raise RuntimeError('Đã có Nav2; hãy đặt GZ_PARTITION đúng phiên đó trước khi mở bảng điều khiển.')
 print(('attach' if existing or parts else 'start')+'\t'+partition)


class Backend:
 def __init__(self,args,ui,commands):
  import rclpy
  from rclpy.parameter import Parameter
  from rclpy.clock import Clock,ClockType
  from rclpy.qos import qos_profile_action_status_default,qos_profile_sensor_data
  from rclpy.action import ActionClient
  from rcl_interfaces.srv import GetParameters
  from nav2_msgs.action import NavigateToPose
  from action_msgs.msg import GoalStatusArray
  from action_msgs.srv import CancelGoal
  from lifecycle_msgs.srv import GetState
  from rosgraph_msgs.msg import Clock as ClockMsg
  from nav_msgs.msg import Odometry
  from nav_msgs.msg import OccupancyGrid
  from nav2_msgs.srv import ClearEntireCostmap
  from sensor_msgs.msg import LaserScan
  from std_msgs.msg import String
  from tf2_ros import Buffer,TransformListener
  from gz.transport13 import Node as GzNode
  from gz.msgs10.pose_v_pb2 import Pose_V
  self.rclpy=rclpy;self.args=args;self.ui=ui;self.commands=commands;self.done=threading.Event();self.lock=threading.Lock();self.gt=None
  self.registry=yaml.safe_load(args.registry.read_text());self.targets=destinations(self.registry);self.flow=Coordinator(self.targets['home'])
  self.node=rclpy.create_node('adam_manual_room_test',parameter_overrides=[Parameter('use_sim_time',value=True)])
  self.auto_home_enabled=self.node.declare_parameter('auto_home_enabled',True).value
  self.stall=StallWatchdog(self.node.declare_parameter('stall_radius_m',.2).value,self.node.declare_parameter('stall_timeout_s',20.).value)
  self.stall_view={'state':'IDLE'};self.odom_sample=None;self.scan_sample=None;self.auto_home_from=None;self.home_blocked=False;self.cancel_retry_at=0.
  self.costmap_refresh=None;self.costmap_refresh_needed=False;self.costmap_grids={}
  self.dynamic_guard_received=0.;self.dynamic_guard_sim=-1.
  self.clear_clients={k:self.node.create_client(ClearEntireCostmap,f'/{k}_costmap/clear_entirely_{k}_costmap') for k in ['local','global']}
  self.stall_bt=args.registry.parent/'nav_to_pose_stall_watchdog.xml'
  if self.auto_home_enabled and not self.stall_bt.is_file():raise RuntimeError('Thiếu BT giám sát kẹt: '+str(self.stall_bt))
  capture=self.node.declare_parameter('screenshot_path','').value
  if args.screenshot is None and capture:args.screenshot=Path(capture)
  self.tf=Buffer();self.listener=TransformListener(self.tf,self.node)
  self.nav=ActionClient(self.node,NavigateToPose,'/navigate_to_pose');self.statuses={};self.external_sent_at=0.;self.pending_send=None;self.measurement=None;self.last_feedback={}
  self.world_verified=False;self.world_error='';self.map_verified=False;self.map_error='';self.states={};self.requesting={};self.next_probe=0.;self.last_view=0.;self.last_trace=-1.;self.clock_received=0.;self.last_clock=0.;self.last_gt_for_settle=None;self.ext_measure=None
  self.gz=GzNode();self.pose_topic=f"/world/{self.registry['world_id']}/dynamic_pose/info"
  def pose_cb(msg):
   for p in msg.pose:
    if p.name!='adam_robot':continue
    q=p.orientation;sample={'x':p.position.x,'y':p.position.y,'z':p.position.z,'yaw':math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z)),'sim_s':msg.header.stamp.sec+msg.header.stamp.nsec*1e-9,'received':time.monotonic()}
    with self.lock:self.gt=sample
  self.gz.subscribe(Pose_V,self.pose_topic,pose_cb)
  self.node.create_subscription(ClockMsg,'/clock',lambda m:setattr(self,'clock_received',time.monotonic()),qos_profile_sensor_data)
  def odom_cb(m):
   if m.header.frame_id!='odom':return
   self.odom_sample={'x':m.pose.pose.position.x,'y':m.pose.pose.position.y,'sim_s':m.header.stamp.sec+m.header.stamp.nanosec*1e-9,'received':time.monotonic(),'linear_speed':math.hypot(m.twist.twist.linear.x,m.twist.twist.linear.y),'angular_speed':abs(m.twist.twist.angular.z)}
  def scan_cb(m):self.scan_sample={'sim_s':m.header.stamp.sec+m.header.stamp.nanosec*1e-9,'received':time.monotonic()}
  self.node.create_subscription(Odometry,'/odom',odom_cb,qos_profile_sensor_data)
  self.node.create_subscription(LaserScan,'/scan',scan_cb,qos_profile_sensor_data)
  def guard_cb(m):
   try:self.dynamic_guard_sim=float(json.loads(m.data)['sim_s']);self.dynamic_guard_received=time.monotonic()
   except (ValueError,KeyError,TypeError):pass
  self.node.create_subscription(String,'/dynamic_speed_guard/state',guard_cb,10)
  def grid_cb(m,key):self.costmap_grids[key]={'sim_s':m.header.stamp.sec+m.header.stamp.nanosec*1e-9,'received':time.monotonic()}
  for key in ['local','global']:
   self.node.create_subscription(OccupancyGrid,f'/{key}_costmap/costmap',lambda m,key=key:grid_cb(m,key),10)
  for name in ['navigate_to_pose','navigate_through_poses','follow_path']:
   self.node.create_subscription(GoalStatusArray,'/'+name+'/_action/status',lambda m,name=name:self.statuses.update({name:[s.status for s in m.status_list]}),qos_profile_action_status_default)
  self.cancel_clients={name:self.node.create_client(CancelGoal,'/'+name+'/_action/cancel_goal') for name in ['navigate_to_pose','navigate_through_poses','follow_path']}
  self.map_client=self.node.create_client(GetParameters,'/map_server/get_parameters')
  self.state_clients={name:self.node.create_client(GetState,'/'+name+'/get_state') for name in ['controller_server','planner_server','bt_navigator','collision_monitor']}
  timestamp=datetime.datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).strftime('%Y%m%d_%H%M%S_%f');self.record=Recorder(args.output_root/timestamp,{'started_wall':wall_now(),'ros_domain_id':os.environ.get('ROS_DOMAIN_ID','0'),'gz_partition':os.environ.get('GZ_PARTITION',''),'map_id':self.registry['map_id'],'frame':'Gazebo world / adam_robot model origin; map aligned with world','position_unit':'cm','yaw_unit':'degree','ground_truth_used_for_control':False})
  shutil.copyfile(args.registry,self.record.root/'waypoints.yaml')
  if self.stall_bt.is_file():shutil.copyfile(self.stall_bt,self.record.root/self.stall_bt.name)
  self.record.event('auto_home_policy',enabled=self.auto_home_enabled,radius_m=self.stall.radius,timeout_sim_s=self.stall.timeout,near_goal_m=self.stall.near_goal,pose_source='/odom',wall=wall_now())
  self.record.event('home_costmap_policy',enabled=True,costmaps=['local','global'],rebuild_sim_s=1.,wall=wall_now())
  for name in ['nav2_iuh_centered.yaml','ekf_mapping.yaml','sim_encoder_calibration.yaml']:
   source=args.registry.parent/name
   if source.exists():shutil.copyfile(source,self.record.root/name)
  from crowd_dashboard import CrowdControl
  self.pedestrian=None if getattr(args,'disable_pedestrian_control',False) else CrowdControl(self.record.root,self.gz)
  self.message='Đang kết nối Gazebo / Nav2…';self.closed_requested_at=None
  self.timer=self.node.create_timer(.10,self.tick,clock=Clock(clock_type=ClockType.STEADY_TIME))
  self.emit('session',output_dir=str(self.record.root),destinations=list(self.targets.values()))
 def emit(self,kind,**data):self.ui.put({'type':kind,**data})
 def snapshot(self):
  with self.lock:return dict(self.gt) if self.gt else None
 def active_navigation(self):return any(v in [1,2,3] for values in self.statuses.values() for v in values)
 def nav_ready(self):
  return [p.node_name for p in self.node.get_publishers_info_by_topic('/dynamic_speed_guard/state')]==['adam_dynamic_speed_guard'] and time.monotonic()-self.dynamic_guard_received<3.5 and abs(self.node.get_clock().now().nanoseconds*1e-9-self.dynamic_guard_sim)<2.5 and not self.costmap_refresh_needed and self.costmap_refresh is None and self.map_verified and self.world_verified and self.nav.server_is_ready() and time.monotonic()-self.clock_received<2.5 and self.node.get_clock().now().nanoseconds>0 and self.tf.can_transform('map','base_footprint',self.rclpy.time.Time()) and all(self.states.get(k)==3 for k in self.state_clients) and [p.node_name for p in self.node.get_publishers_info_by_topic('/cmd_vel')]==['collision_monitor'] and not any('slam_toolbox' in n for n in self.node.get_node_names())
 def data_ready(self):
  p=self.snapshot();return p is not None and time.monotonic()-p['received']<1. and abs(self.node.get_clock().now().nanoseconds*1e-9-p['sim_s'])<1.
 def probe(self):
  from rcl_interfaces.srv import GetParameters
  from lifecycle_msgs.srv import GetState
  now=time.monotonic()
  for key,(started,f) in list(self.requesting.items()):
   if now-started>3.:
    self.requesting.pop(key)
    try:(self.map_client if key=='map' else self.state_clients[key]).remove_pending_request(f)
    except Exception:pass
    if key=='map':self.map_verified=False;self.map_error='Hết hạn xác nhận map Nav2'
    else:self.states[key]=0
  if self.map_client.service_is_ready() and 'map' not in self.requesting:
   f=self.map_client.call_async(GetParameters.Request(names=['yaml_filename']));self.requesting['map']=(now,f);f.add_done_callback(self.map_reply)
  for key,c in self.state_clients.items():
   if c.service_is_ready() and key not in self.requesting:
    f=c.call_async(GetState.Request());self.requesting[key]=(now,f)
    def cb(f,key=key):
     pending=self.requesting.get(key)
     if pending is None or pending[1] is not f:return
     self.requesting.pop(key)
     try:self.states[key]=f.result().current_state.id
     except Exception:self.states[key]=0
    f.add_done_callback(cb)
  if not self.world_verified and self.data_ready() and not getattr(self,'world_probe_busy',False):
   self.world_probe_busy=True
   threading.Thread(target=self.verify_world_scene,daemon=True,name='verify_world_scene').start()
 def verify_world_scene(self):
  # Large scene RPC must not block the ROS executor (clock, TF and cancellation).
  # Native transport also avoids Python GIL contention on the response callback.
  try:
   import subprocess
   from google.protobuf.text_format import Parse
   from gz.msgs10.scene_pb2 import Scene
   result=subprocess.run(['gz','service','-s','/world/'+self.registry['world_id']+'/scene/info',
    '--reqtype','gz.msgs.Empty','--reptype','gz.msgs.Scene','--timeout','6000','--req',''],
    capture_output=True,text=True,timeout=9,start_new_session=True)
   if result.returncode or not result.stdout.strip():raise RuntimeError('World scene response unavailable')
   s=Scene();Parse(result.stdout,s)
   model=next(m for m in s.model if m.name=='iuh_building_x03');links={l.name:l for l in model.link}
   for room in self.registry['waypoints'].values():
    for e in [room]+list(room.get('alternate_entrances',{}).values()):
     if 'door_link' in e:
      l=links[e['door_link']]
      if not all(abs(getattr(l.pose.position,k)-v)<1e-5 for k,v in zip(['x','y','z'],e['door_center_world'])):raise ValueError('Cửa trong world khác registry')
      sign=next(v for v in l.visual if v.name==e['sign_visual'])
      if e['sign_texture'] not in str(sign):raise ValueError('Bảng hiệu trong world khác registry')
   self.world_verified=True;self.world_error=''
  except Exception as e:self.world_error=str(e)
  finally:self.world_probe_busy=False
 def map_reply(self,f):
  pending=self.requesting.get('map')
  if pending is None or pending[1] is not f:return
  self.requesting.pop('map')
  try:
   import hashlib
   filename=Path(f.result().values[0].string_value);config=yaml.safe_load(filename.read_text());image=Path(config['image']);image=image if image.is_absolute() else filename.parent/image
   if filename.stem!=self.registry['map_id'] or hashlib.sha256(image.read_bytes()).hexdigest()!=self.registry['source_map_sha256']:raise ValueError('Map Nav2 khác map của tọa độ phòng')
   self.map_verified=True;self.map_error=''
  except Exception as e:self.map_verified=False;self.map_error=str(e)
 def effects(self,effects):
  for kind,data in effects:
   self.record.event(kind,wall=wall_now(),test_id=self.flow.current['id'] if self.flow.current else None)
   if kind=='send':
    data.update(started_wall=wall_now(),started_sim_s=self.node.get_clock().now().nanoseconds*1e-9,recoveries=0)
    if data['target']['id']=='home' and self.auto_home_from is not None:
     data.update(origin='auto_home',return_trigger_test_id=self.auto_home_from);self.auto_home_from=None
     self.record.event('auto_home_send_queued',test_id=data['id'],trigger_test_id=data['return_trigger_test_id'],wall=wall_now())
    self.pending_send=data;self.last_target=data['target'];self.last_feedback={};self.message='Chuẩn bị đi: '+data['target']['label']
   elif kind=='watch_result':
    serial,handle=data;handle.get_result_async().add_done_callback(lambda f,serial=serial:self.result_reply(f,serial))
   elif kind=='cancel':
    if self.flow.current:self.flow.current['cancel_reason']=self.flow.intent or ''
    serial=self.flow.current['id']
    self.message='Đang hủy lệnh cũ'+(' để về Home…' if self.flow.pending_home else '…')
    try:data.cancel_goal_async().add_done_callback(lambda f,serial=serial:self.cancel_reply(f,serial))
    except Exception:self.effects(self.flow.cancel_reply(False,serial))
   elif kind=='cancel_external':self.cancel_external()
   elif kind=='measure':
    self.measurement={'outcome':data,'began_wall':time.monotonic(),'stable_sim':None,'last':None};self.message='Robot kết thúc lệnh; đang chờ đứng yên để đo…'
   elif kind=='message':self.message=data
   elif kind=='exit':self.done.set();self.emit('exit')
 def cancel_external(self):
  from action_msgs.srv import CancelGoal
  self.external_sent_at=time.monotonic();self.ext_measure={'last':None,'stable':None};self.message='Đang hủy hành trình Nav2 hiện có'+(' để về Home…' if self.flow.pending_home else '…')
  for name,c in self.cancel_clients.items():
   if c.service_is_ready():
    f=c.call_async(CancelGoal.Request())
    def reply(f,name=name):
     try:self.record.event('external_cancel_reply',action=name,accepted=len(f.result().goals_canceling),wall=wall_now())
     except Exception as e:self.record.event('external_cancel_error',action=name,error=str(e),wall=wall_now())
    f.add_done_callback(reply)
 def cancel_reply(self,f,serial):
  try:accepted=bool(f.result().goals_canceling)
  except Exception:accepted=False
  self.effects(self.flow.cancel_reply(accepted,serial))
 def send_now(self,job):
  from nav2_msgs.action import NavigateToPose
  from geometry_msgs.msg import PoseStamped
  target=job['target'];goal=NavigateToPose.Goal();goal.pose=PoseStamped();goal.pose.header.frame_id='map';goal.pose.header.stamp=self.node.get_clock().now().to_msg();goal.pose.pose.position.x=target['x'];goal.pose.pose.position.y=target['y'];goal.pose.pose.orientation.z=math.sin(target['yaw']/2);goal.pose.pose.orientation.w=math.cos(target['yaw']/2)
  if self.auto_home_enabled:goal.behavior_tree=str(self.stall_bt)
  serial=job['id'];self.pending_send=None
  def feedback(m):
   if self.flow.current and self.flow.current['id']==serial:
    self.last_feedback={'distance_remaining_m':m.feedback.distance_remaining,'recoveries':m.feedback.number_of_recoveries};job['recoveries']=max(job['recoveries'],m.feedback.number_of_recoveries)
  try:
   f=self.nav.send_goal_async(goal,feedback_callback=feedback)
   def accepted(f):
    try:h=f.result();self.effects(self.flow.accepted(serial,h if h.accepted else None))
    except Exception as e:self.effects(self.flow.result(serial,{'status':'SEND_ERROR','error':str(e)}))
   f.add_done_callback(accepted);self.message='Đang đi: '+target['label']
  except Exception as e:self.effects(self.flow.result(serial,{'status':'SEND_ERROR','error':str(e)}))
 def result_reply(self,f,serial):
  try:
   r=f.result();status={4:'SUCCEEDED',5:'CANCELED',6:'ABORTED'}.get(r.status,'UNKNOWN');out={'status':status,'error_code':r.result.error_code,'error':r.result.error_msg}
  except Exception as e:out={'status':'RESULT_ERROR','error':str(e)}
  self.effects(self.flow.result(serial,out))
 def command(self,cmd):
  kind=cmd.get('command');self.record.event('user_command',command=cmd,wall=wall_now())
  if kind=='pedestrian':
   if cmd.get('action') in ['spawn','randomize'] and (self.flow.current is not None or self.active_navigation()):
    self.record.event('pedestrian_control',action=cmd.get('action'),ok=False,error='Dừng hành trình ADAM trước khi tạo/đổi nhóm.',wall=wall_now());return
   person=getattr(self,'pedestrian',None)
   if person and not person.request(cmd.get('action'),count=cmd.get('count',4),seed=cmd.get('seed')):self.record.event('pedestrian_busy_or_invalid',wall=wall_now())
   return
  if kind in ['go','home'] and self.costmap_refresh is not None:
   self.message='Đang làm mới local/global costmap; chờ cập nhật xong trước khi gửi đích.';return
  if self.costmap_refresh_needed and kind in ['go','home']:
   if kind=='home':self.begin_costmap_refresh(None)
   else:self.message='Costmap chưa làm mới xong. Bấm Về Home để thử lại tại chỗ.'
   return
  if kind=='go':
   if getattr(self,'pedestrian',None) and self.pedestrian.snapshot()['busy']:
    self.message='Đang thao tác người đi bộ; chờ xác nhận rồi gửi đích.';return
   key=cmd.get('destination')
   if key not in self.targets:self.message='Không có đích: '+str(key);return
   if not self.nav_ready() or not self.data_ready():self.message='Chưa đủ kết nối Nav2/Gazebo để đi và đo.';return
   if self.active_navigation() and self.flow.current is None:self.message='Đang có lệnh từ nơi khác; có thể bấm Về Home để hủy và về.';return
   self.home_blocked=False;self.effects(self.flow.start(self.targets[key]))
  elif kind=='home':
   self.auto_home_from=None;self.home_blocked=False
   self.closed_requested_at=None
   if not (self.map_verified and self.world_verified) and self.active_navigation() and self.flow.current is None:self.message='Chưa xác nhận đúng map/world để hủy lệnh bên ngoài.';return
   if self.flow.current and self.flow.phase!='MEASURING':self.flow.current['cancel_reason']='home'
   if self.flow.current is None and self.active_navigation():self.effects(self.flow.external_home())
   else:self.effects(self.flow.home_request())
  elif kind in ['stop','quit']:
   self.auto_home_from=None;self.home_blocked=False;self.stall.reset()
   if kind=='quit':self.closed_requested_at=time.monotonic()
   if kind=='stop' and self.flow.current is None and self.active_navigation():
    self.flow.pending_home=False;self.flow.phase='EXTERNAL_CANCEL';self.effects([('cancel_external',None)]);return
   if self.pending_send and self.flow.current:
    self.pending_send=None;self.flow.intent='close' if kind=='quit' else 'stop';self.flow.closing=kind=='quit';self.flow.pending_home=False
    self.effects(self.flow.result(self.flow.current['id'],{'status':'CANCELED','error':'Hủy trước khi gửi Nav2'}))
   else:self.effects(self.flow.stop_request(close=kind=='quit'))
  elif kind=='status':pass
 def finish_measurement(self,actual,note):
  m=self.measurement;job=self.flow.current
  if job is None:self.measurement=None;return
  age=time.monotonic()-actual['received'] if actual else None
  row=self.record.record(job,m['outcome'],actual,{'note':note,'age':age},wall_now());self.measurement=None;self.emit('job_finished',record=row)
  job['measurement_recorded']=True
  self.message='Đã lưu: '+row['destination']+' — '+row['nav2_status']+' — '+row['accuracy_result']
  if job.get('cancel_reason')=='auto_home_blocked':self.message='Đường về Home bị chặn quá 20 giây; đã dừng và lưu dữ liệu. Cần lệnh mới.'
  if refresh_after_home(job,m['outcome']):self.begin_costmap_refresh(job['id']);return
  self.effects(self.flow.measured())
 def begin_costmap_refresh(self,job_id):
  self.costmap_refresh_needed=True
  self.costmap_refresh={'job_id':job_id,'gate':CostmapRefreshGate(time.monotonic()),'requests':{},'processed':set()}
  self.message='Đã về Home; đang chờ robot dừng và làm mới local/global costmap…'
  self.record.event('home_costmap_reset_begin',test_id=job_id,wall=wall_now())
 def finish_costmap_refresh(self,state,detail):
  m=self.costmap_refresh;self.costmap_refresh=None;self.costmap_refresh_needed=state!='READY'
  self.record.event('home_costmap_reset_complete' if state=='READY' else 'home_costmap_reset_failed',test_id=m['job_id'],acks=m['gate'].acks,detail=detail,wall=wall_now(),grids=self.costmap_grids)
  self.message='Đã về Home; local/global costmap đã cập nhật lại. Sẵn sàng.' if state=='READY' else 'Làm mới costmap chưa thành công: '+detail+'. Bấm Về Home để thử lại tại chỗ.'
  if self.flow.current and self.flow.current['id']==m['job_id']:self.effects(self.flow.measured())
  elif self.flow.closing:self.done.set();self.emit('exit')
 def refresh_costmaps_tick(self,sim,now):
  if self.costmap_refresh is None:return
  from nav2_msgs.srv import ClearEntireCostmap
  m=self.costmap_refresh;gate=m['gate'];odom=self.odom_sample
  stationary=odom and now-odom['received']<1. and abs(sim-odom['sim_s'])<.5 and odom['linear_speed']<.01 and odom['angular_speed']<.02
  if stationary and not self.active_navigation():
   for key,client in self.clear_clients.items():
    if key not in m['requests'] and client.service_is_ready():
     try:m['requests'][key]=client.call_async(ClearEntireCostmap.Request())
     except Exception as e:gate.fail(e)
  for key,future in m['requests'].items():
   if future.done() and key not in m['processed']:
    m['processed'].add(key)
    try:future.result();gate.acknowledge(key,sim);self.record.event('home_costmap_clear_ack',test_id=m['job_id'],costmap=key,sim_s=sim,wall=wall_now())
    except Exception as e:gate.fail(e)
  grids={key:v['sim_s'] for key,v in self.costmap_grids.items() if now-v['received']<2.5}
  scan=self.scan_sample['sim_s'] if self.scan_sample and now-self.scan_sample['received']<1. else None
  state,detail=gate.status(now,sim,grids,scan)
  if state in ['READY','FAILED']:self.finish_costmap_refresh(state,detail)
  else:self.message='Đã về Home; '+detail.lower()+'…'
 def watch_stall(self,sim,now):
  job=self.flow.current
  key=job['id'] if self.auto_home_enabled and job and self.flow.phase=='RUNNING' and self.flow.intent is None else None
  pose=None;distance=None
  if key is not None:
   samples=[self.odom_sample,self.scan_sample]
   if all(s and now-s['received']<1. and abs(sim-s['sim_s'])<.5 for s in samples) and now-self.clock_received<1.:
    try:
     t=self.tf.lookup_transform('map','base_footprint',self.rclpy.time.Time())
     stamp=t.header.stamp.sec+t.header.stamp.nanosec*1e-9
     if abs(sim-stamp)<.5:
      pose=(self.odom_sample['x'],self.odom_sample['y'])
      distance=math.hypot(job['target']['x']-t.transform.translation.x,job['target']['y']-t.transform.translation.y)
    except Exception:pass
  previous=self.stall_view;self.stall_view=self.stall.update(key,sim,pose,distance)
  if self.stall_view['state'] in ['ARMED','PROGRESSED'] or previous['state']!=self.stall_view['state']:
   self.record.event('stall_progress',test_id=key,sim_s=sim,wall=wall_now(),**self.stall_view)
  if self.stall_view.get('trigger'):
   self.record.event('stall_timeout',test_id=key,target_id=job['target']['id'],sim_s=sim,wall=wall_now(),**self.stall_view)
   self.cancel_retry_at=now+2.
   if job['target']['id']=='home':
    self.home_blocked=True;self.effects(self.flow.stop_request(reason='auto_home_blocked'))
   else:
    self.auto_home_from=key;self.effects(self.flow.home_request(reason='blocked_20s_auto_home'))
  # A lost/denied cancellation never permits a second goal. Retry only cancel.
  if self.flow.phase=='CANCELLING' and self.flow.intent in ['blocked_20s_auto_home','auto_home_blocked'] and not self.flow.cancel_sent and now>=self.cancel_retry_at:
   self.cancel_retry_at=now+2.;self.effects(self.flow._cancel())
 def tick(self):
  try:self._tick()
  except Exception as e:
   self.message='Lỗi: '+str(e);self.emit('error',message=self.message);self.record.event('backend_error',error=str(e),wall=wall_now())
 def _tick(self):
  now=time.monotonic()
  if getattr(self,'pedestrian',None):
   while True:
    try:self.record.event('pedestrian_control',wall=wall_now(),**self.pedestrian.events.get_nowait())
    except queue.Empty:break
  while True:
   try:self.command(self.commands.get_nowait())
   except queue.Empty:break
  if self.done.is_set():return
  if now>self.next_probe:self.probe();self.next_probe=now+2.
  gt=self.snapshot();sim=self.node.get_clock().now().nanoseconds*1e-9
  if self.flow.phase=='EXTERNAL_CANCEL':
   if not self.active_navigation() and self.data_ready() and self.ext_measure:
    m=self.ext_measure;last=m['last']
    if last and gt['sim_s']>last['sim_s']:
     dt=gt['sim_s']-last['sim_s'];v=math.hypot(gt['x']-last['x'],gt['y']-last['y'])/dt;w=abs(math.remainder(gt['yaw']-last['yaw'],2*math.pi))/dt
     if v<.01 and w<.02:
      if m['stable'] is None:m['stable']=last['sim_s']
      if gt['sim_s']-m['stable']>=.8:self.effects(self.flow.external_clear())
     else:m['stable']=None
    m['last']=gt
  if self.pending_send:
   if self.flow.intent and self.flow.current['target']['id']!='home':
    self.pending_send=None;self.effects(self.flow.result(self.flow.current['id'],{'status':'CANCELED','error':'Hủy trước khi gửi Nav2'}))
   elif self.nav_ready() and not self.active_navigation():self.send_now(self.pending_send)
   elif self.flow.current['target']['id']=='home' and self.active_navigation() and now-self.external_sent_at>3.:self.cancel_external()
  if self.measurement:
   m=self.measurement
   if self.data_ready() and gt:
    last=m['last']
    if last and gt['sim_s']>last['sim_s']:
     dt=gt['sim_s']-last['sim_s'];v=math.hypot(gt['x']-last['x'],gt['y']-last['y'])/dt;w=abs(math.remainder(gt['yaw']-last['yaw'],2*math.pi))/dt
     if v<.01 and w<.02:
      if m['stable_sim'] is None:m['stable_sim']=last['sim_s']
      if gt['sim_s']-m['stable_sim']>=.8:self.finish_measurement(gt,'SETTLED_GAZEBO')
     else:m['stable_sim']=None
    m['last']=gt
   if self.measurement and now-m['began_wall']>12.:self.finish_measurement(None,'STALE_OR_NOT_SETTLED_GAZEBO')
  if gt and self.flow.current and gt['sim_s']-self.last_trace>=.10:
   self.last_trace=gt['sim_s'];self.record.pose(test_id=self.flow.current['id'],phase=self.flow.phase,**{k:v for k,v in gt.items() if k!='received'})
  self.watch_stall(sim,now)
  self.refresh_costmaps_tick(sim,now)
  if now-self.last_view>=.2:
   self.last_view=now;ready=self.nav_ready();data=self.data_ready();target=self.flow.current['target'] if self.flow.current else getattr(self,'last_target',None)
   if ready and self.message=='Đang kết nối Gazebo / Nav2…':self.message='Sẵn sàng — chọn phòng hoặc bấm Về Home.'
   self.emit('snapshot',pedestrian=self.pedestrian.snapshot() if getattr(self,'pedestrian',None) else None,phase=self.flow.phase,message=self.message if ready or self.flow.current or self.costmap_refresh_needed else self.map_error or self.world_error or 'Đang kết nối Gazebo / Nav2…',ready=ready,data_ready=data,busy=self.flow.current is not None or self.flow.phase!='IDLE' or self.costmap_refresh is not None,external_active=self.active_navigation() and self.flow.current is None,target=target,actual=gt if data else None,feedback=self.last_feedback,output_dir=str(self.record.root),stall=self.stall_view,auto_home_enabled=self.auto_home_enabled,stall_timeout_s=self.stall.timeout,costmap_refreshing=self.costmap_refresh is not None,costmap_refresh_needed=self.costmap_refresh_needed)
  if self.closed_requested_at and now-self.closed_requested_at>20. and self.flow.current:
   self.record.event('close_unconfirmed',wall=wall_now(),phase=self.flow.phase);self.message='Không xác nhận được Nav2 kết thúc; giữ bảng điều khiển để tiếp tục hủy.';self.closed_requested_at=None;self.flow.closing=False
 def run(self):
  try:
   while not self.done.is_set() and self.rclpy.ok():self.rclpy.spin_once(self.node,timeout_sec=.05)
  finally:
   if self.flow.current and not self.flow.current.get('measurement_recorded'):
    row=self.record.record(self.flow.current,{'status':'INTERRUPTED','error':'Tiến trình ROS kết thúc trước khi xác nhận kết quả'},None,{'note':'PROCESS_INTERRUPTED'},wall_now());self.emit('job_finished',record=row)
   self.done.set();self.emit('exit')
 def close(self):
  if getattr(self,'pedestrian',None):self.pedestrian.close()
  self.gz.unsubscribe(self.pose_topic);self.record.close();self.node.destroy_node()


class Panel:
 def __init__(self,root,ui,commands,screenshot=None):
  import tkinter as tk
  from tkinter import ttk
  self.root=root;self.ui=ui;self.commands=commands;self.options={};self.output_dir=None;self.last_snapshot=None;self.closing=False
  root.title('ADAM — Tự kiểm tra tới phòng và về Home');root.geometry('1220x820');root.minsize(1020,760)
  style=ttk.Style();style.theme_use('clam');style.configure('TButton',font=('DejaVu Sans',11),padding=8);style.configure('Home.TButton',font=('DejaVu Sans',12,'bold'),foreground='#ffffff',background='#237247');style.configure('Treeview',rowheight=27,font=('DejaVu Sans',10));style.configure('Treeview.Heading',font=('DejaVu Sans',10,'bold'))
  outer=ttk.Frame(root,padding=16);outer.pack(fill='both',expand=True)
  ttk.Label(outer,text='ADAM · Kiểm tra điều hướng trong Gazebo',font=('DejaVu Sans',18,'bold')).pack(anchor='w')
  ttk.Label(outer,text='Chọn phòng, gửi đích; bấm Về Home để hủy hành trình hiện tại và quay về trạm.',font=('DejaVu Sans',10)).pack(anchor='w',pady=(5,14))
  bar=ttk.Frame(outer);bar.pack(fill='x');self.choice=tk.StringVar();self.combo=ttk.Combobox(bar,textvariable=self.choice,state='readonly',font=('DejaVu Sans',11),width=53);self.combo.pack(side='left',fill='x',expand=True,padx=(0,8))
  self.go=ttk.Button(bar,text='Đi tới phòng',command=self.go_selected,state='disabled');self.go.pack(side='left',padx=4)
  self.home=ttk.Button(bar,text='Về Home',style='Home.TButton',command=lambda:self.submit('home'));self.home.pack(side='left',padx=4)
  self.stop=ttk.Button(bar,text='Hủy hành trình',command=lambda:self.submit('stop'));self.stop.pack(side='left',padx=(4,0))
  person_bar=ttk.LabelFrame(outer,text='Nhóm người đi bộ ngẫu nhiên',padding=7);person_bar.pack(fill='x',pady=(10,0))
  self.person_state=None
  self.person_count=tk.IntVar(value=4)
  ttk.Label(person_bar,text='Số người:').pack(side='left',padx=(0,4))
  self.person_number=ttk.Spinbox(person_bar,from_=1,to=6,textvariable=self.person_count,width=3,state='readonly');self.person_number.pack(side='left',padx=(0,8))
  self.person_toggle=ttk.Button(person_bar,text='Đang kết nối…',command=self.toggle_person,state='disabled');self.person_toggle.pack(side='left')
  self.person_remove=ttk.Button(person_bar,text='Gỡ nhóm',command=lambda:self.submit('pedestrian',action='remove'),state='disabled');self.person_remove.pack(side='left',padx=7)
  self.person_random=ttk.Button(person_bar,text='Đổi ngẫu nhiên',command=lambda:self.submit('pedestrian',action='randomize',count=self.person_count.get()),state='disabled');self.person_random.pack(side='left',padx=(0,7))
  self.person_note=tk.StringVar(value='Đang đọc trạng thái Gazebo…');ttk.Label(person_bar,textvariable=self.person_note,wraplength=560).pack(side='left',padx=5)
  self.status=tk.StringVar(value='Đang kết nối Gazebo / Nav2…');ttk.Label(outer,textvariable=self.status,font=('DejaVu Sans',11,'bold'),wraplength=1150).pack(anchor='w',pady=(14,5))
  self.connection=tk.StringVar(value='');ttk.Label(outer,textvariable=self.connection).pack(anchor='w')
  self.stall_note=tk.StringVar(value='');ttk.Label(outer,textvariable=self.stall_note,wraplength=1150).pack(anchor='w',pady=(4,0))
  self.destination=tk.StringVar(value='Đích theo dõi: chưa có lệnh');ttk.Label(outer,textvariable=self.destination,font=('DejaVu Sans',11)).pack(anchor='w',pady=(9,4))
  live=ttk.LabelFrame(outer,text='Giá trị đặt và thực tế — XYZ: cm · góc yaw: độ',padding=10);live.pack(fill='x',pady=8)
  for col,text in enumerate(['Đại lượng','Đặt','Thực tế Gazebo','Sai lệch (thực tế − đặt)']):ttk.Label(live,text=text,font=('DejaVu Sans',10,'bold')).grid(row=0,column=col,padx=15,pady=3,sticky='w')
  self.cells={}
  for row,key in enumerate(['X','Y','Z','Yaw'],1):
   ttk.Label(live,text=key).grid(row=row,column=0,padx=15,pady=3,sticky='w')
   for col in [1,2,3]:
    var=tk.StringVar(value='—');self.cells[(key,col)]=var;ttk.Label(live,textvariable=var,font=('DejaVu Sans Mono',11)).grid(row=row,column=col,padx=15,pady=3,sticky='w')
  for col in range(4):live.columnconfigure(col,weight=1)
  self.live_note=tk.StringVar(value='Sai số được chốt và lưu sau khi robot đứng yên.');ttk.Label(outer,textvariable=self.live_note,wraplength=1150).pack(anchor='w',pady=(1,10))
  ttk.Label(outer,text='Lịch sử phiên này — SUCCEEDED là trạng thái Nav2; cột Kết quả đánh giá sai số đo độc lập.',font=('DejaVu Sans',10)).pack(anchor='w',pady=(0,5))
  table=ttk.Frame(outer);table.pack(fill='both',expand=True)
  self.columns=['id','room','status','actual','dx','dy','xy','yaw','quality'];self.history=ttk.Treeview(table,columns=self.columns,show='headings',height=4)
  for key,label,width in zip(self.columns,['Lượt','Đích','Nav2','X; Y thực tế (cm)','ΔX cm','ΔY cm','XY cm','Δyaw °','Kết quả'],[48,265,105,175,80,80,75,80,130]):
   self.history.heading(key,text=label);self.history.column(key,width=width,minwidth=width,stretch=key=='room')
  self.history.grid(row=0,column=0,sticky='nsew');ys=ttk.Scrollbar(table,orient='vertical',command=self.history.yview);ys.grid(row=0,column=1,sticky='ns');xs=ttk.Scrollbar(table,orient='horizontal',command=self.history.xview);xs.grid(row=1,column=0,sticky='ew');self.history.configure(yscrollcommand=ys.set,xscrollcommand=xs.set);table.rowconfigure(0,weight=1);table.columnconfigure(0,weight=1)
  bottom=ttk.Frame(outer);bottom.pack(before=table,side='bottom',fill='x',pady=(8,0));ttk.Button(bottom,text='Mở thư mục dữ liệu',command=self.open_data).pack(side='left');self.path_label=tk.StringVar(value='');ttk.Label(bottom,textvariable=self.path_label,wraplength=850).pack(side='left',padx=10)
  root.protocol('WM_DELETE_WINDOW',self.close_request);root.after(100,self.poll)
  self.capture_path=screenshot;self.captured=False
 def submit(self,command,**values):
  if command=='home':self.closing=False
  self.commands.put({'command':command,**values})
 def toggle_person(self):
  p=self.person_state or {}
  action='inspect' if p.get('present') is None or (p.get('present') and not p.get('fresh')) else 'spawn' if p.get('present') is False else 'pause' if p.get('active') else 'resume'
  self.submit('pedestrian',action=action,count=self.person_count.get())
 def go_selected(self):
  key=self.options.get(self.choice.get())
  if key:self.submit('go',destination=key)
 def close_request(self):
  if not self.closing:self.closing=True;self.submit('quit');self.status.set('Đang hủy lệnh và lưu dữ liệu trước khi đóng…')
 def open_data(self):
  if self.output_dir:
   import subprocess
   subprocess.Popen(['xdg-open',self.output_dir],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 @staticmethod
 def fmt(v):return '—' if v is None else f'{(0. if abs(v)<.005 else v):.2f}'
 def update_view(self,s):
  from adam_manual_core import error_row
  p=s.get('pedestrian') or {};self.person_state=p
  valid=p.get('fresh') and p.get('appearance')=='person'
  retry=p.get('present') is None or (p.get('present') and not p.get('fresh'))
  label='Thử kết nối nhóm' if retry else 'Tạo nhóm người' if p.get('present') is False else 'Tạm dừng nhóm' if p.get('active') else 'Cho nhóm đi bộ'
  enabled=not p.get('busy') and (retry or p.get('present') is False or valid)
  self.person_toggle.configure(text='Đang xử lý…' if p.get('busy') else label,state='normal' if enabled and not self.closing else 'disabled')
  self.person_remove.configure(state='normal' if p.get('present') and not p.get('busy') and not self.closing else 'disabled')
  self.person_random.configure(state='normal' if p.get('present') and not p.get('busy') and not self.closing and not s['busy'] and not s['external_active'] else 'disabled')
  self.person_number.configure(state='readonly' if not p.get('busy') else 'disabled')
  note=f"{p.get('active_count',0)}/{p.get('count',0)} người đang chạy · tự chọn đích/tốc độ mới trong hành lang." if p.get('active') else f"{p.get('count',0)} người tạm dừng; vẫn là vật cản." if valid else 'Chưa có nhóm. Tạo khi ADAM đứng yên.' if p.get('present') is False else 'Chờ dữ liệu Gazebo…'
  if p.get('error'):note=p['error']
  self.person_note.set(note)
  self.last_snapshot=s;self.status.set(s['message']);self.connection.set(('Nav2: sẵn sàng' if s['ready'] else 'Nav2: đang chờ')+' · '+('Gazebo: dữ liệu mới' if s['data_ready'] else 'Gazebo: chưa có / dữ liệu cũ'))
  self.connection.set(self.connection.get()+' · '+('Costmap: đang làm mới' if s.get('costmap_refreshing') else 'Costmap: cần thử lại' if s.get('costmap_refresh_needed') else 'Costmap: tự làm mới sau Home'))
  guard=s.get('stall',{});elapsed=guard.get('elapsed_s',0.);state=guard.get('state','IDLE')
  note='Tự về Home: bật — không tiến quá 20 cm từ mốc A trong 20 giây mô phỏng.' if s.get('auto_home_enabled') else 'Tự về Home: tắt.'
  if state in ['MONITORING','ARMED','PROGRESSED']:note+=f" Đang theo dõi: {elapsed:.1f}/{s.get('stall_timeout_s',20.):.0f} s."
  elif state=='NO_DATA':note+=' Tạm ngừng đếm: chờ odom / scan / TF mới.'
  elif state=='NEAR_GOAL':note+=' Gần đích: nhường Nav2 căn vị trí và góc.'
  self.stall_note.set(note)
  self.go.configure(state='normal' if s['ready'] and s['data_ready'] and not p.get('busy') and not s['busy'] and not s['external_active'] and not self.closing else 'disabled')
  target=s['target'];actual=s['actual'];self.output_dir=s['output_dir'];self.path_label.set(self.output_dir)
  self.destination.set('Đích theo dõi: '+(target['label'] if target else 'chưa có lệnh'))
  err=error_row(target,actual) if target else None
  for key,axis in [('X','x'),('Y','y'),('Z','z'),('Yaw','yaw')]:
   expected=(100*target[axis] if axis!='yaw' else math.degrees(target[axis])%360) if target else None
   physical=(100*actual[axis] if axis!='yaw' else math.degrees(actual[axis])%360) if actual else None
   delta=err['d'+axis+'_cm'] if err and axis!='yaw' else err['yaw_error_deg'] if err else None
   for col,v in [(1,expected),(2,physical),(3,delta)]:self.cells[(key,col)].set(self.fmt(v))
  if target is None:note='Chưa có lệnh — chọn phòng hoặc bấm Về Home để bắt đầu đo.'
  elif err and s['busy']:note='Đang di chuyển / xử lý lệnh — sai số hiển thị trực tiếp, chưa phải số đo chốt.'
  elif err and err['xy_cm'] is not None:note=f"Lệch XY trực tiếp: {err['xy_cm']:.2f} cm. Số đo chốt nằm ở lịch sử và results.csv."
  else:note='Chờ dữ liệu; khi thiếu pose Gazebo, sai số được để trống.'
  self.live_note.set(note)
  if s['ready'] and self.capture_path and not self.captured:
   self.captured=True;self.root.after(700,lambda:self.screenshot(self.capture_path))
  if self.closing and not s['busy']:self.closing=False
 def add_record(self,r):
  actual='—' if not r['measurement_valid'] else self.fmt(r['actual_x_cm'])+'; '+self.fmt(r['actual_y_cm'])
  quality={'DAT':'Đạt <15 cm/trục','VUOT_15_CM':'Vượt 15 cm','THIEU_DATA':'Thiếu dữ liệu','KHONG_CHAM_DIEM':'Đã hủy / lỗi'}.get(r['accuracy_result'],r['accuracy_result'])
  self.history.insert('',0,values=[r['test_id'],r['destination'],r['nav2_status'],actual,*[self.fmt(r[k]) for k in ['dx_cm','dy_cm','xy_cm','yaw_error_deg']],quality])
 def poll(self):
  try:
   while True:
    event=self.ui.get_nowait();kind=event['type']
    if kind=='session':
     self.output_dir=event['output_dir'];self.path_label.set(self.output_dir)
     self.options={v['label']:v['id'] for v in event['destinations'] if v['id']!='home'};self.combo['values']=list(self.options)
     if self.options:self.combo.current(0)
    elif kind=='snapshot':self.update_view(event)
    elif kind=='job_finished':self.add_record(event['record'])
    elif kind=='error':self.status.set(event['message'])
    elif kind=='exit':self.root.destroy();return
  except queue.Empty:pass
  self.root.after(100,self.poll)
 def screenshot(self,path):
  from PIL import ImageGrab
  self.root.update_idletasks();x,y=self.root.winfo_rootx(),self.root.winfo_rooty();ImageGrab.grab(bbox=(x,y,x+self.root.winfo_width(),y+self.root.winfo_height())).save(path)


def main():
 from rclpy.utilities import remove_ros_args
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--registry',type=Path);p.add_argument('--output-root',type=Path,default=Path.cwd()/'outputs/manual_room_tests');p.add_argument('--cli',action='store_true');p.add_argument('--json-events',action='store_true');p.add_argument('--detect-session',action='store_true');p.add_argument('--screenshot',type=Path);args=p.parse_args(remove_ros_args(sys.argv)[1:])
 if args.detect_session:
  try:detect_session()
  except Exception as e:print(str(e),file=sys.stderr);raise SystemExit(2)
  return
 if args.registry is None:
  from ament_index_python.packages import get_package_share_directory
  args.registry=Path(get_package_share_directory('adam_bringup'))/'config/iuh_x03_waypoints.yaml'
 args.output_root.mkdir(parents=True,exist_ok=True);lock=(args.output_root/('.panel_domain_'+os.environ.get('ROS_DOMAIN_ID','0')+'.lock')).open('a')
 try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 except BlockingIOError:raise SystemExit('Bảng điều khiển ADAM đã mở trong ROS domain này.')
 import rclpy
 rclpy.init(args=sys.argv);ui=queue.Queue();commands=queue.Queue();backend=Backend(args,ui,commands);worker=threading.Thread(target=backend.run,daemon=True);worker.start()
 try:
  if args.cli:
   def read_commands():
    for line in sys.stdin:
     parts=line.strip().split(maxsplit=1)
     if not parts:continue
     if parts[0] in ['go','di'] and len(parts)>1:commands.put({'command':'go','destination':parts[1]})
     elif parts[0]=='person' and len(parts)>1:commands.put({'command':'pedestrian','action':parts[1]})
     elif parts[0] in ['home','stop','quit','status']:commands.put({'command':parts[0]})
   threading.Thread(target=read_commands,daemon=True).start();last_message=None
   if not args.json_events:print('Lệnh: go <room_id> | home | stop | status | quit',flush=True)
   while not backend.done.is_set() or not ui.empty():
    try:event=ui.get(timeout=.2)
    except queue.Empty:continue
    if args.json_events:print(json.dumps(event,ensure_ascii=False),flush=True)
    elif event['type']=='job_finished':print(json.dumps(event['record'],ensure_ascii=False),flush=True)
    elif event['type']=='snapshot' and event['message']!=last_message:last_message=event['message'];print(last_message,flush=True)
  else:
   import tkinter as tk
   root=tk.Tk();Panel(root,ui,commands,args.screenshot);root.mainloop()
 except KeyboardInterrupt:
  commands.put({'command':'quit'});deadline=time.monotonic()+15
  while worker.is_alive() and not backend.done.is_set() and time.monotonic()<deadline:time.sleep(.1)
 finally:
  if not backend.done.is_set():commands.put({'command':'quit'})
  worker.join(timeout=15)
  if worker.is_alive():print('Nav2 chưa xác nhận kết thúc; giữ tiến trình để hủy an toàn.',file=sys.stderr);worker.join()
  backend.close()
  if rclpy.ok():rclpy.shutdown()
  lock.close()

if __name__=='__main__':main()
