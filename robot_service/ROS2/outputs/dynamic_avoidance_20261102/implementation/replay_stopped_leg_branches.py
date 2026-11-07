import pathlib,json,math,inspect,collections
import rosbag2_py,rclpy
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message
from tf2_ros import Buffer
from rclpy.duration import Duration
from rclpy.time import Time
root=pathlib.Path.cwd();out=root/'outputs/dynamic_avoidance_20261102';src=(root/'scripts/dynamic_speed_guard.py').read_text();lines=src.splitlines()
class TraceList(list):
 def __init__(self):super().__init__();self.events=[]
 def append(self,value):
  frame=inspect.currentframe().f_back;line=frame.f_lineno;statement=lines[line-1]
  kind='pair' if 'groups.append(((a[0]' in statement else 'single_leg' if 'groups.append(a)' in statement else 'arc_or_proxy'
  legs=[frame.f_locals['a'],frame.f_locals['b']] if kind=='pair' else [frame.f_locals['a']] if kind=='single_leg' else []
  self.events.append({'center':value,'kind':kind,'legs':legs,'line':line,'statement':statement.strip()});super().append(value)
namespace={'__name__':'offline_guard','TraceList':TraceList};assert src.count('groups=[];legs=[];')==1;exec(compile(src.replace('groups=[];legs=[];','groups=TraceList();legs=[];',1),'offline_guard.py','exec'),namespace)
rclpy.init();buf=Buffer(cache_time=Duration(seconds=1000));r=rosbag2_py.SequentialReader();r.open(rosbag2_py.StorageOptions(uri=str(out/'live/stopped_body_bag'),storage_id='sqlite3'),rosbag2_py.ConverterOptions('',''));types={x.name:get_message(x.type) for x in r.get_all_topics_and_types()};data=collections.defaultdict(list)
def stamp(m):return m.sec+m.nanosec*1e-9
while r.has_next():
 topic,raw,rec=r.read_next();m=deserialize_message(raw,types[topic])
 if topic in ['/tf','/tf_static']:
  for tr in m.transforms:(buf.set_transform_static if topic=='/tf_static' else buf.set_transform)(tr,'bag')
 elif topic in ['/scan','/dynamic_obstacle_bodies','/dynamic_obstacle_tracks']:data[topic].append(m)
bodies={round(stamp(m.header.stamp),6):[(p.x,p.y) for p in m.cells] for m in data['/dynamic_obstacle_bodies']};frames=[];missing=[]
for m in data['/scan']:
 t=stamp(m.header.stamp);observed=bodies.get(round(t,6))
 if not observed:continue
 try:tr=buf.lookup_transform('odom',m.header.frame_id,Time.from_msg(m.header.stamp)).transform
 except Exception as e:missing.append({'sim_s':t,'error':type(e).__name__});continue
 q=tr.rotation;yaw=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z));origin=(tr.translation.x,tr.translation.y);points=[]
 for i,v in enumerate(m.ranges):
  if not math.isfinite(v) or not max(.15,m.range_min)<v<min(5.,m.range_max):points.append(None);continue
  a=yaw+m.angle_min+i*m.angle_increment;points.append((origin[0]+v*math.cos(a),origin[1]+v*math.sin(a)))
 groups=namespace['clusters'](points,origin);matches=[]
 for center in observed:
  if not groups.events:continue
  e=min(groups.events,key=lambda e:math.dist(center,e['center']));d=math.dist(center,e['center']);matches.append({'published':center,'distance':d,'raw_match':d<1e-5,**e})
 frames.append({'sim_s':t,'origin':origin,'matches':matches,'groups_count':len(groups)})
report={'topics':{k:len(v) for k,v in data.items()},'missing_tf':missing,'frames':frames,'kind_counts':dict(collections.Counter(e['kind'] for f in frames for e in f['matches'] if e['raw_match']))}
(out/'implementation/stopped_leg_branches.json').write_text(json.dumps(report,indent=2));print('counts',report['topics'],'missingTF',len(missing),'kinds',report['kind_counts'])
print('nearpass',json.dumps([f for f in frames if 414<f['sim_s']<418],indent=2)[:5000]);rclpy.shutdown()
