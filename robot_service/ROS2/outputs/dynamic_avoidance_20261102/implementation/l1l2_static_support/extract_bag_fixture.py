"""Extract static_cruise_run1 bag -> replay fixture (same schema as stopped_scan_fixture)."""
import sys,math,json,gzip,runpy,pathlib,collections
import rosbag2_py,rclpy
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message
from tf2_ros import Buffer
from rclpy.duration import Duration
from rclpy.time import Time
root=pathlib.Path(sys.argv[1]);bag=pathlib.Path(sys.argv[2]);dst=pathlib.Path(sys.argv[3])
guard=runpy.run_path(str(root/'scripts/dynamic_speed_guard.py'))
rclpy.init();buf=Buffer(cache_time=Duration(seconds=5000))
r=rosbag2_py.SequentialReader();r.open(rosbag2_py.StorageOptions(uri=str(bag),storage_id=__import__('yaml').safe_load(open(bag/'metadata.yaml'))['rosbag2_bagfile_information']['storage_identifier']),rosbag2_py.ConverterOptions('',''))
types={x.name:get_message(x.type) for x in r.get_all_topics_and_types()};scans=[];bodies={};maps=[]
def st(s):return s.sec+s.nanosec*1e-9
def yaw(q):return math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
while r.has_next():
 topic,raw,_=r.read_next()
 if topic not in('/tf','/tf_static','/scan','/map','/dynamic_obstacle_bodies'):continue
 m=deserialize_message(raw,types[topic])
 if topic in('/tf','/tf_static'):
  for tr in m.transforms:(buf.set_transform_static if topic=='/tf_static' else buf.set_transform)(tr,'bag')
 elif topic=='/scan':scans.append(m)
 elif topic=='/map':maps.append(m)
 else:bodies[round(st(m.header.stamp),3)]=[[p.x,p.y] for p in m.cells]
M=maps[-1];res=M.info.resolution;ox,oy=M.info.origin.position.x,M.info.origin.position.y;W,H=M.info.width,M.info.height;grid=list(M.data)
frames=[];missing=0
for m in scans:
 t=st(m.header.stamp);stamp=Time.from_msg(m.header.stamp)
 try:
  laser=buf.lookup_transform('odom',m.header.frame_id,stamp).transform
  base=buf.lookup_transform('odom','base_footprint',stamp).transform
  mt=buf.lookup_transform(M.header.frame_id,'odom',stamp).transform
 except Exception:missing+=1;continue
 a=yaw(laser.rotation);o=(laser.translation.x,laser.translation.y);pts=[]
 for i,v in enumerate(m.ranges):
  if not math.isfinite(v) or not max(.15,m.range_min)<v<min(5.,m.range_max):pts.append(None);continue
  ang=a+m.angle_min+i*m.angle_increment;pts.append((o[0]+v*math.cos(ang),o[1]+v*math.sin(ang)))
 ma=yaw(mt.rotation);mc,ms=math.cos(ma),math.sin(ma)
 def near(p,radius=.22):
  x=mt.translation.x+mc*p[0]-ms*p[1];y=mt.translation.y+ms*p[0]+mc*p[1]
  ix=math.floor((x-ox)/res);iy=math.floor((y-oy)/res);c=math.ceil(radius/res)
  for j in range(max(0,iy-c),min(H,iy+c+1)):
   for i in range(max(0,ix-c),min(W,ix+c+1)):
    if grid[j*W+i]>=65 and math.hypot((i+.5)*res+ox-x,(j+.5)*res+oy-y)<radius:return True
  return False
 cand=[list(p) for p in guard['clusters'](pts,o) if not near(p)]
 ret=[list(p) for p in pts if p is not None and not near(p,.04)]
 frames.append({'sim_s':round(t,3),'truth':None,'origin':list(o),'robot_odom':[base.translation.x,base.translation.y,yaw(base.rotation)],
  'points':[None if p is None else list(p) for p in pts],'candidates':cand,'retention_points':ret,'published':bodies.get(round(t,3),[])})
json.dump({'report':{'source':str(bag),'frames':len(frames),'missing_tf':missing,'truth':'none: scene has ONLY the static box (+map structure); every published body is false'},'frames':frames},gzip.open(dst,'wt'))
print('frames',len(frames),'missing',missing,'published_body_frames',sum(1 for f in frames if f['published']))
