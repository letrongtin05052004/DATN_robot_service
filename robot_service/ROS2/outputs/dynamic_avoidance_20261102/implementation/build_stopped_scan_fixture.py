import pathlib,json,math,collections,gzip,runpy,csv,bisect,sys,re
import rosbag2_py,rclpy
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message
from tf2_ros import Buffer
from rclpy.duration import Duration
from rclpy.time import Time
root=pathlib.Path.cwd();out=root/'outputs/dynamic_avoidance_20261102/implementation';bag_name=sys.argv[1] if len(sys.argv)>1 else 'stopped_body_bag';trace_rel=sys.argv[2] if len(sys.argv)>2 else 'stopped_body_capture/opposing/trajectory.csv';tag=sys.argv[3] if len(sys.argv)>3 else 'stopped_scan';guard=runpy.run_path(str(root/'scripts/dynamic_speed_guard.py'));mapdata=json.loads((out/'stopped_static_map.json').read_text());rclpy.init();buf=Buffer(cache_time=Duration(seconds=1000));r=rosbag2_py.SequentialReader();r.open(rosbag2_py.StorageOptions(uri=str(out.parent/'live'/bag_name),storage_id='sqlite3'),rosbag2_py.ConverterOptions('',''));types={x.name:get_message(x.type) for x in r.get_all_topics_and_types()};scans=[];published={};processed=set()
def stamp(m):return m.sec+m.nanosec*1e-9
def yaw(q):return math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
while r.has_next():
 topic,raw,rec=r.read_next();m=deserialize_message(raw,types[topic])
 if topic in ['/tf','/tf_static']:
  for tr in m.transforms:(buf.set_transform_static if topic=='/tf_static' else buf.set_transform)(tr,'bag')
 elif topic=='/scan':scans.append(m)
 elif topic=='/dynamic_obstacle_bodies':published[round(stamp(m.header.stamp),6)]=[(p.x,p.y) for p in m.cells]
 elif topic=='/dynamic_obstacle_tracks' and m.data:processed.add(round(m.data[0],6))
frames=[];missing=[];tracker=guard['Tracker']();fidelity=[]
rows=list(csv.DictReader((out.parent/'live'/trace_rel).open()));times=[float(v['sim_s']) for v in rows]
def truth(t,base):
 i=bisect.bisect_left(times,t)
 if i==0 or i>=len(rows):return None
 a,b=rows[i-1],rows[i];ta,tb=times[i-1],times[i]
 if not 0<tb-ta<=.20:return None
 f=(t-ta)/(tb-ta)
 def val(k):return float(a[k])+f*(float(b[k])-float(a[k]))
 wy=float(a['yaw'])+f*math.remainder(float(b['yaw'])-float(a['yaw']),2*math.pi)
 angle=yaw(base.rotation)-wy;c,d=math.cos(angle),math.sin(angle)
 dx,dy=val('proxy_x')-val('x'),val('proxy_y')-val('y')
 return {'center':[base.translation.x+c*dx-d*dy,base.translation.y+d*dx+c*dy],'speed':math.hypot(float(b['proxy_x'])-float(a['proxy_x']),float(b['proxy_y'])-float(a['proxy_y']))/(tb-ta),'velocity':[(c*(float(b['proxy_x'])-float(a['proxy_x']))-d*(float(b['proxy_y'])-float(a['proxy_y'])))/(tb-ta),(d*(float(b['proxy_x'])-float(a['proxy_x']))+c*(float(b['proxy_y'])-float(a['proxy_y'])))/(tb-ta)],'present':a.get('proxy_present')=='1' and b.get('proxy_present')=='1','world_bracket_s':tb-ta}
for m in scans:
 t=stamp(m.header.stamp);key=round(t,6)
 if key not in processed:continue
 try:
  laser=buf.lookup_transform('odom',m.header.frame_id,Time.from_msg(m.header.stamp)).transform
  base=buf.lookup_transform('odom','base_footprint',Time.from_msg(m.header.stamp)).transform
  mt=buf.lookup_transform(mapdata['frame_id'],'odom',Time.from_msg(m.header.stamp)).transform
 except Exception as e:missing.append({'t':t,'error':type(e).__name__});continue
 a=yaw(laser.rotation);origin=(laser.translation.x,laser.translation.y);points=[]
 for i,v in enumerate(m.ranges):
  if not math.isfinite(v) or not max(.15,m.range_min)<v<min(5.,m.range_max):points.append(None);continue
  angle=a+m.angle_min+i*m.angle_increment;points.append((origin[0]+v*math.cos(angle),origin[1]+v*math.sin(angle)))
 ma=yaw(mt.rotation);mc,ms=math.cos(ma),math.sin(ma);res=mapdata['resolution'];ox,oy=mapdata['origin'][:2];width,height=mapdata['width'],mapdata['height'];grid=mapdata['data']
 def near_structure(p,radius=.22):
  x=mt.translation.x+mc*p[0]-ms*p[1];y=mt.translation.y+ms*p[0]+mc*p[1]
  ix=math.floor((x-ox)/res);iy=math.floor((y-oy)/res);cells=math.ceil(radius/res)
  for j in range(max(0,iy-cells),min(height,iy+cells+1)):
   for i in range(max(0,ix-cells),min(width,ix+cells+1)):
    if grid[j*width+i]>=65 and math.hypot((i+.5)*res+ox-x,(j+.5)*res+oy-y)<radius:return True
  return False
 candidates=[p for p in guard['clusters'](points,origin) if not near_structure(p)]
 retention=[p for p in points if p is not None and not near_structure(p,.04)]
 result=tracker.update(t,candidates,retention,origin)
 for q in tracker.tracks:
  if t-q['born']>.45 and .15<math.hypot(q['vx'],q['vy'])<1.2:q['was_moving']=True
 body=[(q['x'],q['y']) for q in tracker.tracks if q.get('was_moving',False)]
 actual=published.get(key)
 if actual:
  ds=[min((math.dist(p,q) for q in body),default=math.inf) for p in actual]
  fidelity.append({'t':t,'max_error':max(ds),'actual':actual,'replayed':body})
 frames.append({'sim_s':t,'truth':truth(t,base),'origin':origin,'points':points,'candidates':candidates,'retention_points':retention,'published':actual,'baseline_tracks':[{'x':q['x'],'y':q['y'],'vx':q['vx'],'vy':q['vy'],'born':q['born'],'was_moving':q.get('was_moving',False)} for q in tracker.tracks]})
losslog=out.parent/'live'/(bag_name+'.log');losses=re.findall(r'Number of messages lost on the transport layer: (\d+)',losslog.read_text()) if losslog.exists() else []
report={'frames':len(frames),'missing_tf':missing,'published_body_frames':len(fidelity),'exact_body_frames':sum(f['max_error']<1e-6 for f in fidelity),'fidelity':fidelity,'bag_transport_loss':int(losses[-1]) if losses else None,'limits':'Intersection of captured scan/processed headers; static map snapshot after run; lost messages remain missing, not lossless replay.'}
(out/(tag+'_fixture_report.json')).write_text(json.dumps(report,indent=2))
with gzip.open(out/(tag+'_fixture.json.gz'),'wt') as f:json.dump({'frames':frames,'report':{k:v for k,v in report.items() if k!='fidelity'}},f)
print({k:v for k,v in report.items() if k not in ['fidelity','missing_tf']},'missingTF',len(missing));rclpy.shutdown()
