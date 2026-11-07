import json,math,collections
from pathlib import Path
import rosbag2_py,rclpy
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message
from tf2_ros import Buffer
from rclpy.duration import Duration
from rclpy.time import Time
root=Path('/home/tinle/DATN/robot_service/ROS2/outputs/dynamic_avoidance_20261102')
rclpy.init();buf=Buffer(cache_time=Duration(seconds=1000))
r=rosbag2_py.SequentialReader();r.open(rosbag2_py.StorageOptions(uri=str(root/'live/static_debug_bag'),storage_id='mcap'),rosbag2_py.ConverterOptions('',''))
types={x.name:get_message(x.type) for x in r.get_all_topics_and_types()};data=collections.defaultdict(list)
def ts(s):return s.sec+s.nanosec*1e-9
def yaw(q):return math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
while r.has_next():
 topic,raw,rec=r.read_next()
 if topic=='/clock':continue
 m=deserialize_message(raw,types[topic])
 if topic in ['/tf','/tf_static']:
  for tr in m.transforms:
   (buf.set_transform_static if topic=='/tf_static' else buf.set_transform)(tr,'bag')
 else:data[topic].append((rec,m))
def trans(frame,t,x,y):
 tr=buf.lookup_transform('map',frame,Time(seconds=t)).transform;a=yaw(tr.rotation);return (tr.translation.x+math.cos(a)*x-math.sin(a)*y,tr.translation.y+math.sin(a)*x+math.cos(a)*y)
out={'topic_counts':{k:len(v) for k,v in data.items()},'tracks':[],'global':[],'local':[],'scans':[],'guards':[]}
for rec,m in data['/dynamic_obstacle_tracks']:
 v=list(m.data);t=v[0]
 if not 1073<t<1079 or len(v)<6:continue
 for i in range(1,len(v),5):
  try:p=trans(m.layout.dim[0].label,t,v[i],v[i+1])
  except Exception as e:p=str(e)
  out['tracks'].append({'t':t,'frame':m.layout.dim[0].label,'track':v[i:i+5],'map':p})
for key,topic in [('global','/global_costmap/costmap'),('local','/local_costmap/costmap')]:
 for rec,m in data[topic]:
  t=ts(m.header.stamp)
  if not 1073<t<1080:continue
  w=m.info.width;res=m.info.resolution;ox=m.info.origin.position.x;oy=m.info.origin.position.y
  sx,sy=(1.73,11.55)
  if m.header.frame_id!='map':
   try:
    tr=buf.lookup_transform(m.header.frame_id,'map',Time(seconds=t)).transform;a=yaw(tr.rotation);sx,sy=tr.translation.x+math.cos(a)*sx-math.sin(a)*sy,tr.translation.y+math.sin(a)*sx+math.cos(a)*sy
   except Exception:continue
  ix,iy=int((sx-ox)/res),int((sy-oy)/res)
  cells=[]
  for j in range(max(0,iy-18),min(m.info.height,iy+19)):
   for i in range(max(0,ix-18),min(w,ix+19)):
    val=m.data[j*w+i]
    if val>=99:
     x,y=ox+(i+.5)*res,oy+(j+.5)*res
     if m.header.frame_id!='map':x,y=trans(m.header.frame_id,t,x,y)
     cells.append([round(x,4),round(y,4),val])
  out[key].append({'t':t,'frame':m.header.frame_id,'start_cell':m.data[iy*w+ix] if 0<=ix<w and 0<=iy<m.info.height else None,'cells':cells})
for rec,m in data['/scan']:
 t=ts(m.header.stamp)
 if not 1075.5<t<1077.5:continue
 pts=[]
 for i,v in enumerate(m.ranges):
  if not math.isfinite(v) or not m.range_min<v<m.range_max:continue
  a=m.angle_min+i*m.angle_increment
  try:x,y=trans(m.header.frame_id,t,v*math.cos(a),v*math.sin(a))
  except Exception:continue
  if 1.1<x<2.7 and 10.7<y<11.9:pts.append([round(x,4),round(y,4)])
 out['scans'].append({'t':t,'frame':m.header.frame_id,'box_area_points':pts})
for rec,m in data['/dynamic_speed_guard/state']:
 try:v=json.loads(m.data)
 except Exception:continue
 if 1073<float(v.get('sim_s',0))<1079:out['guards'].append(v)
(root/'implementation/static_repeat_extracted.json').write_text(json.dumps(out,indent=2))
print('tracks',out['tracks'])
for key in ['global','local']:
 print(key,[(v['t'],v['start_cell'],len(v['cells'])) for v in out[key]])
print('scans',[(v['t'],len(v['box_area_points'])) for v in out['scans']]);print('guards',out['guards'][-3:])
