"""Pure state/data logic for the ADAM simulation manual test panel."""
import copy,csv,hashlib,json,math,os
from pathlib import Path


def angle_delta(actual,target):return math.degrees(math.remainder(actual-target,2*math.pi))


def error_row(target,actual):
 if actual is None:return {**{f'actual_{k}_cm':None for k in ['x','y','z']},'actual_yaw_deg':None,
  **{f'd{k}_cm':None for k in ['x','y','z']},'xy_cm':None,'yaw_error_deg':None,'axis_15_pass':None}
 if not all(math.isfinite(actual[k]) for k in ['x','y','z','yaw']):raise ValueError('Pose không hữu hạn')
 d={k:100*(actual[k]-target[k]) for k in ['x','y','z']}
 return {**{f'actual_{k}_cm':100*actual[k] for k in ['x','y','z']},'actual_yaw_deg':math.degrees(actual['yaw'])%360,
  **{f'd{k}_cm':d[k] for k in d},'xy_cm':math.hypot(d['x'],d['y']),
  'yaw_error_deg':angle_delta(actual['yaw'],target['yaw']),'axis_15_pass':all(abs(d[k])<15 for k in ['x','y'])}


def destinations(registry):
 if registry.get('frame_id')!='map' or registry.get('map_id')!='iuh_x03_measured':raise ValueError('Registry không thuộc map mô phỏng đang dùng')
 if registry.get('units')!={'position':'m','yaw':'rad'}:raise ValueError('Sai đơn vị registry')
 result={}
 for key,entry in registry['waypoints'].items():
  options=[('primary',entry)]+list(entry.get('alternate_entrances',{}).items())
  for entrance,e in options:
   pose=e['pose']
   if len(pose)!=3 or not all(isinstance(v,(int,float)) and math.isfinite(v) for v in pose):raise ValueError('Pose không hợp lệ: '+key)
   ident=key if entrance=='primary' else key+'/'+entrance
   label=entry['name']+(' — cửa Tây' if entrance=='west' else '')
   if key=='ptn_nha_may_thong_minh' and entrance=='primary':label+=' — cửa Bắc'
   result[ident]={'id':ident,'label':label,'frame_id':'map','x':float(pose[0]),'y':float(pose[1]),'z':0.,'yaw':float(pose[2]),'door_link':e.get('door_link')}
 if 'home' not in result:raise ValueError('Registry thiếu Home')
 return result


def refresh_after_home(job,outcome):
 return job['target']['id']=='home' and outcome['status']=='SUCCEEDED'


class CostmapRefreshGate:
 """Clear ACKs alone never authorize motion: require rebuilt grids and scan."""
 def __init__(self,started_wall,timeout=10.,rebuild_seconds=1.):
  self.started_wall=started_wall;self.timeout=timeout;self.rebuild_seconds=rebuild_seconds
  self.acks={};self.error=None
 @property
 def cleared_sim_s(self):return max(self.acks.values()) if len(self.acks)==2 else None
 def acknowledge(self,key,sim):
  if key not in ['local','global'] or not math.isfinite(sim):raise ValueError('ACK costmap không hợp lệ')
  self.acks.setdefault(key,sim)
 def fail(self,error):self.error=str(error)
 def status(self,wall,sim,grids,scan):
  if self.error:return 'FAILED',self.error
  if wall-self.started_wall>=self.timeout:return 'FAILED','Hết thời gian chờ dịch vụ / costmap / scan mới'
  mark=self.cleared_sim_s
  if mark is None:return 'CLEARING','Chờ xác nhận local/global costmap'
  if sim<mark:return 'FAILED','Đồng hồ mô phỏng đã lùi; cần thử lại'
  if scan is None or scan<=mark:return 'REBUILDING','Chờ scan sau reset'
  if not all(grids.get(k,-math.inf)>=mark+self.rebuild_seconds for k in ['local','global']):return 'REBUILDING','Chờ local/global costmap cập nhật lại'
  return 'READY','Local/global costmap đã cập nhật lại từ cảm biến'


class StallWatchdog:
 """Continuous odom progress, independent of Nav2's retries. No transport/control.

 A is reset only by displacement > radius, not accumulated path length or yaw.
 Untrusted/missing samples and near-goal alignment start a fresh window.
 """
 def __init__(self,radius=.2,timeout=20.,near_goal=.15):
  if not all(math.isfinite(v) and v>0 for v in [radius,timeout,near_goal]):raise ValueError('Ngưỡng giám sát không hợp lệ')
  self.radius=radius;self.timeout=timeout;self.near_goal=near_goal;self.reset()
 def reset(self):self.key=None;self.anchor=None;self.last_sim=None;self.fired=False
 def update(self,key,sim,pose,distance):
  if key is None:self.reset();return {'state':'IDLE'}
  if key!=self.key:self.reset();self.key=key
  if self.fired:return {'state':'TRIGGERED','trigger':False}
  valid=pose is not None and distance is not None and all(math.isfinite(v) for v in [sim,*pose,distance])
  if not valid:
   self.anchor=None;self.last_sim=None;return {'state':'NO_DATA'}
  if self.last_sim is not None and sim<self.last_sim:self.anchor=None
  self.last_sim=sim
  if distance<=self.near_goal:
   self.anchor=None;return {'state':'NEAR_GOAL'}
  state='MONITORING'
  if self.anchor is None:self.anchor=(*pose,sim);state='ARMED'
  displacement=math.hypot(pose[0]-self.anchor[0],pose[1]-self.anchor[1])
  if displacement>self.radius:
   self.anchor=(*pose,sim);displacement=0.;state='PROGRESSED'
  elapsed=max(0.,sim-self.anchor[2]);trigger=elapsed>=self.timeout
  if trigger:self.fired=True;state='TRIGGERED'
  return {'state':state,'elapsed_s':elapsed,'displacement_m':displacement,
   'anchor_odom_m':list(self.anchor[:2]),'anchor_sim_s':self.anchor[2],'trigger':trigger}


class Coordinator:
 """Async action state machine; effects are executed only by the ROS thread."""
 def __init__(self,home):
  self.home=home;self.current=None;self.phase='IDLE';self.serial=0;self.handle=None
  self.pending_home=False;self.intent=None;self.cancel_sent=False;self.closing=False
 def start(self,target):
  if self.current is not None or self.phase!='IDLE':return [('message','Đang có hành trình; dùng Về Home hoặc Hủy.')]
  self.serial+=1;self.current={'id':self.serial,'target':copy.deepcopy(target)};self.phase='SENDING';self.handle=None;self.cancel_sent=False;self.intent=None
  return [('send',self.current)]
 def home_request(self,reason='home'):
  self.closing=False
  if self.current is None:
   if self.phase=='EXTERNAL_CANCEL':self.pending_home=True;return [('cancel_external',None)]
   return self.start(self.home)
  if self.current['target']['id']=='home' and self.intent is None:return [('message','Robot đang về Home.')]
  self.pending_home=True;self.intent=reason;return self._cancel()
 def stop_request(self,close=False,reason=None):
  self.pending_home=False;self.intent=reason or ('close' if close else 'stop');self.closing=close
  if self.current is None:return [('exit',None)] if close else [('message','Không có hành trình của bảng điều khiển.')]
  return self._cancel()
 def _cancel(self):
  if self.phase=='MEASURING':return []
  if self.handle is not None and not self.cancel_sent:
   self.cancel_sent=True;self.phase='CANCELLING';return [('cancel',self.handle)]
  return []
 def accepted(self,serial,handle):
  if not self.current or self.current['id']!=serial:return []
  if handle is None:
   self.phase='MEASURING';return [('measure',{'status':'REJECTED','error':'Nav2 từ chối đích'})]
  self.handle=handle;self.phase='RUNNING';effects=[('watch_result',(serial,handle))]
  if self.intent:effects+=self._cancel()
  return effects
 def cancel_reply(self,accepted,serial=None):
  if serial is not None and (not self.current or self.current['id']!=serial):return []
  # Denied/failed cancellation never authorizes sending the next goal.
  if not accepted:self.cancel_sent=False
  return [('message','Đang chờ Nav2 kết thúc lệnh cũ.' if accepted else 'Nav2 chưa xác nhận hủy; có thể bấm Home/Hủy để thử lại.')]
 def result(self,serial,outcome):
  if not self.current or serial!=self.current['id']:return []
  if self.phase=='MEASURING':return []
  self.phase='MEASURING';return [('measure',outcome)]
 def measured(self):
  self.current=None;self.handle=None;self.phase='IDLE';self.cancel_sent=False
  if self.closing:return [('exit',None)]
  if self.pending_home:
   self.pending_home=False;return self.start(self.home)
  self.intent=None;return []
 def external_home(self):
  self.pending_home=True;self.phase='EXTERNAL_CANCEL';return [('cancel_external',None)]
 def external_clear(self):
  if self.phase!='EXTERNAL_CANCEL':return []
  self.phase='IDLE'
  if self.pending_home:self.pending_home=False;return self.start(self.home)
  return []


class Recorder:
 FIELDS=['test_id','destination_id','destination','nav2_status','measurement_valid','measurement_note','accuracy_result',
  'target_x_cm','target_y_cm','target_z_cm','target_yaw_deg','actual_x_cm','actual_y_cm','actual_z_cm','actual_yaw_deg',
  'dx_cm','dy_cm','dz_cm','xy_cm','yaw_error_deg','axis_15_pass','started_wall','finished_wall','started_sim_s','measured_sim_s',
  'gazebo_age_wall_s','recoveries','error_code','error_msg','cancel_reason','origin','return_trigger_test_id']
 def __init__(self,directory,metadata):
  self.root=Path(directory);self.root.mkdir(parents=True,exist_ok=False)
  (self.root/'session.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+'\n')
  self.csv=(self.root/'results.csv').open('w',newline='',encoding='utf-8-sig');self.writer=csv.DictWriter(self.csv,fieldnames=self.FIELDS);self.writer.writeheader();self.csv.flush()
  self.events=(self.root/'events.jsonl').open('w',encoding='utf-8');self.trace=(self.root/'trajectory.jsonl').open('w',encoding='utf-8');self.results=[]
 def event(self,kind,**values):self.events.write(json.dumps({'kind':kind,**values},ensure_ascii=False)+'\n');self.events.flush()
 def pose(self,**value):self.trace.write(json.dumps(value,ensure_ascii=False)+'\n');self.trace.flush()
 def record(self,job,outcome,actual,measurement,wall):
  t=job['target'];valid=actual is not None
  row={'test_id':job['id'],'destination_id':t['id'],'destination':t['label'],'nav2_status':outcome['status'],
   'measurement_valid':valid,'measurement_note':measurement['note'],
   **{f'target_{k}_cm':100*t[k] for k in ['x','y','z']},'target_yaw_deg':math.degrees(t['yaw'])%360,
   **error_row(t,actual),'started_wall':job.get('started_wall'),'finished_wall':wall,'started_sim_s':job.get('started_sim_s'),
   'measured_sim_s':actual.get('sim_s') if actual else None,'gazebo_age_wall_s':measurement.get('age'),
   'recoveries':job.get('recoveries',0),'error_code':outcome.get('error_code'),'error_msg':outcome.get('error',''),'cancel_reason':job.get('cancel_reason',''),
   'origin':job.get('origin','manual'),'return_trigger_test_id':job.get('return_trigger_test_id')}
  row['accuracy_result']='THIEU_DATA' if not valid else ('DAT' if row['axis_15_pass'] else 'VUOT_15_CM') if outcome['status']=='SUCCEEDED' else 'KHONG_CHAM_DIEM'
  self.writer.writerow(row);self.csv.flush();os.fsync(self.csv.fileno());self.results.append(row)
  temporary=self.root/'results.tmp';temporary.write_text(json.dumps(self.results,ensure_ascii=False,indent=2)+'\n');temporary.replace(self.root/'results.json');self.event('measurement',record=row)
  return row
 def close(self):
  for f in [self.csv,self.events,self.trace]:f.close()
