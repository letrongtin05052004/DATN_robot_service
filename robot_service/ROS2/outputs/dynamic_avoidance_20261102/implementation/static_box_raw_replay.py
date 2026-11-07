import pathlib,json,math,collections,inspect,hashlib,gzip
import rosbag2_py,rclpy
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message
from tf2_ros import Buffer
from rclpy.duration import Duration
from rclpy.time import Time
root=pathlib.Path.cwd();out=root/'outputs/dynamic_avoidance_20261102/implementation';bag=out.parent/'live/static_fix_A_bag'
src=(root/'scripts/dynamic_speed_guard.py').read_text();src_hash=hashlib.sha256(src.encode()).hexdigest()
class TraceLegList(list):
 def __init__(self):super().__init__();self.sources=[]
 def append(self,value):
  f=inspect.currentframe().f_back;loc=f.f_locals
  self.sources.append({'center':value,'source':'three_point_leg','part':loc.get('part',[])[:]});super().append(value)
 def extend(self,values):
  f=inspect.currentframe().f_back;loc=f.f_locals
  for value in values:self.sources.append({'center':value,'source':'robust_leg_surface','part':loc.get('part',[])[:],'fit':next((e for e in reversed(ns['LEG_FIT_TRACE']) if math.dist(e['center'],value)<1e-9),None)})
  super().extend(values)
class TraceList(list):
 def __init__(self):super().__init__();self.events=[]
 def append(self,value):
  f=inspect.currentframe().f_back;loc=f.f_locals;statement=instrumented.splitlines()[f.f_lineno-1]
  kind='pair' if 'groups.append(((a[0]' in statement else 'single_leg' if 'groups.append(a)' in statement else loc.get('accepted_kind','unknown')
  legs=[loc['a'],loc['b']] if kind=='pair' else [loc['a']] if kind=='single_leg' else []
  self.events.append({'center':value,'kind':kind,'legs':legs,'part':loc.get('part',[])[:] if not legs else [],'line':f.f_lineno,'leg_sources':[s for leg in legs for s in loc['legs'].sources if math.dist(leg,s['center'])<1e-9]})
  super().append(value)
instrumented=src.replace('groups=[];legs=[];','groups=TraceList();legs=TraceLegList();',1).replace('accepted=None;concave=False','accepted=None;accepted_kind=None;concave=False',1).replace('if not concave:accepted=(x,y)','if not concave:accepted=(x,y);accepted_kind="body_arc"',1).replace('if max(abs(math.dist(p,center)-radius) for p in part)<.025:accepted=center','if max(abs(math.dist(p,center)-radius) for p in part)<.025:accepted=center;accepted_kind="proxy_fallback"',1)
instrumented=instrumented.replace('found.append(center);used=set(indices);', 'found.append(center);LEG_FIT_TRACE.append(dict(center=center,inliers=[remaining[k] for k in indices]));used=set(indices);',1)
ns={'LEG_FIT_TRACE':[],'__name__':'offline_guard','TraceList':TraceList,'TraceLegList':TraceLegList};exec(compile(instrumented,'offline_guard.py','exec'),ns)
rclpy.init();buf=Buffer(cache_time=Duration(seconds=2000));r=rosbag2_py.SequentialReader();r.open(rosbag2_py.StorageOptions(uri=str(bag),storage_id='sqlite3'),rosbag2_py.ConverterOptions('',''))
types={x.name:get_message(x.type) for x in r.get_all_topics_and_types()};scans=[];bodies={};tracks={};maps=[];counts=collections.Counter()
def stamp(m):return m.sec+m.nanosec*1e-9
def yaw(q):return math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
while r.has_next():
 topic,raw,rec=r.read_next()
 if topic not in ['/tf','/tf_static','/scan','/dynamic_obstacle_bodies','/dynamic_obstacle_tracks','/map']:continue
 counts[topic]+=1;m=deserialize_message(raw,types[topic])
 if topic in ['/tf','/tf_static']:
  for tr in m.transforms:(buf.set_transform_static if topic=='/tf_static' else buf.set_transform)(tr,'bag')
 elif topic=='/scan':scans.append(m)
 elif topic=='/map':maps.append(m)
 elif topic=='/dynamic_obstacle_bodies':bodies[round(stamp(m.header.stamp),6)]=[(p.x,p.y) for p in m.cells]
 elif m.data:tracks[round(m.data[0],6)]=list(m.data)
print('read',dict(counts),flush=True)
if maps:
 m=maps[-1];mapdata={'frame_id':m.header.frame_id,'resolution':m.info.resolution,'width':m.info.width,'height':m.info.height,'origin':[m.info.origin.position.x,m.info.origin.position.y],'data':list(m.data)};map_source='bag /map (last snapshot; checksums checked)';map_hashes=sorted(set(hashlib.sha256(bytes((v%256 for v in m.data))).hexdigest() for m in maps))
else:mapdata=json.loads((out/'stopped_static_map.json').read_text());map_source='fallback stopped_static_map.json';map_hashes=[]
tracker=ns['Tracker']();frames=[];missing=[];seen=set();latches=[];fidelity=[];all_kinds=collections.Counter()
for si,m in enumerate(scans):
 t=stamp(m.header.stamp);key=round(t,6)
 if key not in tracks:continue
 if key in seen:continue
 seen.add(key)
 try:
  laser=buf.lookup_transform('odom',m.header.frame_id,Time.from_msg(m.header.stamp)).transform
  base=buf.lookup_transform('odom','base_footprint',Time.from_msg(m.header.stamp)).transform
  mt=buf.lookup_transform(mapdata['frame_id'],'odom',Time.from_msg(m.header.stamp)).transform
 except Exception as e:missing.append({'t':t,'error':str(e)});continue
 a=yaw(laser.rotation);origin=(laser.translation.x,laser.translation.y);points=[]
 for i,v in enumerate(m.ranges):
  if not math.isfinite(v) or not max(.15,m.range_min)<v<min(5.,m.range_max):points.append(None);continue
  angle=a+m.angle_min+i*m.angle_increment;points.append((origin[0]+v*math.cos(angle),origin[1]+v*math.sin(angle)))
 ma=yaw(mt.rotation);mc,ms=math.cos(ma),math.sin(ma);res=mapdata['resolution'];ox,oy=mapdata['origin'][:2];width,height=mapdata['width'],mapdata['height'];grid=mapdata['data']
 def world(p):return [mt.translation.x+mc*p[0]-ms*p[1],mt.translation.y+ms*p[0]+mc*p[1]]
 def near_structure(p,radius=.22):
  x,y=world(p);ix=math.floor((x-ox)/res);iy=math.floor((y-oy)/res);cells=math.ceil(radius/res)
  for j in range(max(0,iy-cells),min(height,iy+cells+1)):
   for i in range(max(0,ix-cells),min(width,ix+cells+1)):
    if grid[j*width+i]>=65 and math.hypot((i+.5)*res+ox-x,(j+.5)*res+oy-y)<radius:return True
  return False
 ns['LEG_FIT_TRACE']=[];raw=ns['clusters'](points,origin);events=[]
 for e in raw.events:
  e['world']=world(e['center']);e['structure_rejected']=near_structure(e['center'])
  for ls in e.get('leg_sources',[]):
   ls['world']=world(ls['center']);ls['part_world']=[world(p) for p in ls['part']]
   if ls.get('fit'):ls['fit']['inliers_world']=[world(p) for p in ls['fit']['inliers']]
  events.append(e)
 candidates=[p for p in raw if not near_structure(p)];retention=[p for p in points if p is not None and not near_structure(p,.04)]
 previous={q['born']:{k:(list(v) if k=='points' else v) for k,v in q.items()} for q in tracker.tracks}
 tracker.update(t,candidates,retention,origin);snapshot=[]
 for q in tracker.tracks:
  latched=not q.get('was_moving',False) and t-q['born']>.45 and .15<math.hypot(q['vx'],q['vy'])<1.2
  if t-q['born']>.45 and .15<math.hypot(q['vx'],q['vy'])<1.2:q['was_moving']=True
  last=q['points'][-1];match=next((e for e in events if not e['structure_rejected'] and math.dist(e['center'],last[1:])<1e-9),None)
  sq={k:v for k,v in q.items() if k!='points'};sq.update(world=world((q['x'],q['y'])),speed=math.hypot(q['vx'],q['vy']),history=list(q['points']),match=match,latched_now=latched,matched_this_scan=last[0]==t)
  snapshot.append(sq)
  if latched:latches.append({'sim_s':t,'track':sq,'previous':previous.get(q['born'])})
 expected=[(q['x'],q['y']) for q in tracker.tracks if q.get('was_moving',False)][:40];actual=bodies.get(key)
 # Exact cardinality + one-to-one matching. No nearest-neighbor-only claim.
 remaining=list(expected);err=0.;ok=actual is not None and len(actual)==len(expected)
 if ok:
  for p in actual:
   j=min(range(len(remaining)),key=lambda j:math.dist(p,remaining[j]));d=math.dist(p,remaining.pop(j));err=max(err,d)
  ok=err<1e-6
 tr_actual=tracks[key];tr_expected=[t]
 for q in tracker.tracks:
  if q.get('was_moving',False):tr_expected.extend([q['x'],q['y'],q['vx'],q['vy'],t-q['born']])
 tr_expected=tr_expected[:121];tr_ok=len(tr_actual)==len(tr_expected) and all(abs(a-b)<1e-6 for a,b in zip(tr_actual,tr_expected))
 fidelity.append({'sim_s':t,'body_exact':ok,'body_actual_count':len(actual) if actual is not None else None,'body_replay_count':len(expected),'body_max_error':err if len(actual or [])==len(expected) else None,'tracks_exact':tr_ok,'actual':actual if not ok else None,'replayed':expected if not ok else None})
 nearbox=[e for e in events if math.dist(e['world'],(2.,11.025))<.8]
 all_kinds.update(e['kind'] for e in nearbox if not e['structure_rejected'])
 frames.append({'sim_s':t,'origin':origin,'robot_odom':[base.translation.x,base.translation.y],'events_near_box':nearbox,'tracks':snapshot,'published':actual,'track_payload':tr_actual})
 if len(frames)%500==0:print('replayed',len(frames),flush=True)
report={'source_sha256':src_hash,'bag':str(bag),'topic_counts':dict(counts),'processed_headers':len(tracks),'scan_processed_intersection':len(seen),'replayed_frames':len(frames),'processed_headers_without_scan':sorted(set(tracks)-seen),'missing_tf':missing,'map_source':map_source,'map_data_hashes':map_hashes,'body_exact_frames':sum(f['body_exact'] for f in fidelity),'tracks_exact_frames':sum(f['tracks_exact'] for f in fidelity),'body_nonempty_frames':sum(f['body_actual_count'] not in [0,None] for f in fidelity),'near_box_branch_counts':dict(all_kinds),'latches':latches,'fidelity_failures':[f for f in fidelity if not f['body_exact'] or not f['tracks_exact']]}
(out/'static_box_raw_report.json').write_text(json.dumps(report,indent=2))
with gzip.open(out/'static_box_raw_frames.json.gz','wt') as f:json.dump(frames,f)
print(json.dumps({k:v for k,v in report.items() if k not in ['latches','fidelity_failures','processed_headers_without_scan','missing_tf']},indent=2));print('latches',len(latches),'fidelity failures',len(report['fidelity_failures']),'missing',len(missing),flush=True)
assert not report['fidelity_failures'], 'replay differs from recorded output'
rclpy.shutdown()
