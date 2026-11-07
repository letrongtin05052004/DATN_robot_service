import json,math,collections
from pathlib import Path
import rosbag2_py,rclpy
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message
from tf2_ros import Buffer
from rclpy.duration import Duration
from rclpy.time import Time
root=Path('/home/tinle/DATN/robot_service/ROS2/outputs/dynamic_avoidance_20261102');rclpy.init();buf=Buffer(cache_time=Duration(seconds=1000));reader=rosbag2_py.SequentialReader();reader.open(rosbag2_py.StorageOptions(uri=str(root/'live/person_temporal_bag'),storage_id='mcap'),rosbag2_py.ConverterOptions('',''));types={x.name:get_message(x.type)for x in reader.get_all_topics_and_types()};data=collections.defaultdict(list)
def stamp(m):return m.sec+m.nanosec*1e-9
def yaw(q):return math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
while reader.has_next():
 topic,raw,rec=reader.read_next()
 if topic=='/clock':continue
 m=deserialize_message(raw,types[topic])
 if topic in ['/tf','/tf_static']:
  for tr in m.transforms:(buf.set_transform_static if topic=='/tf_static' else buf.set_transform)(tr,'bag')
 elif topic in ['/scan','/dynamic_obstacle_tracks','/dynamic_speed_guard/state','/dynamic_obstacle_bodies']:data[topic].append(m)
tracks={round(m.data[0],4):list(m.data[1:])for m in data['/dynamic_obstacle_tracks']if len(m.data)>=6};frames=[]
for m in data['/scan']:
 t=stamp(m.header.stamp);v=tracks.get(round(t,4))
 if not v:continue
 candidates=[v[i:i+5]for i in range(0,len(v),5)if math.hypot(v[i+2],v[i+3])>=.12]
 if len(candidates)!=1:continue
 track=candidates[0];cx,cy=track[:2]
 try:tr=buf.lookup_transform('odom',m.header.frame_id,Time(seconds=t)).transform
 except Exception:continue
 a=yaw(tr.rotation);ox,oy=tr.translation.x,tr.translation.y;groups=[];part=[];last=None
 for i,ran in enumerate(list(m.ranges)+[float('inf')]):
  p=None
  if math.isfinite(ran)and max(.15,m.range_min)<ran<min(5.,m.range_max):
   q=a+m.angle_min+i*m.angle_increment;p=(ox+ran*math.cos(q),oy+ran*math.sin(q))
  if p is None or(last is not None and math.dist(p,last)>.16):
   if part and min(math.dist(p,(cx,cy))for p in part)<.35:groups.append(part)
   part=[]
  if p is not None:part.append(p)
  last=p
 points=[p for g in groups for p in g if math.dist(p,(cx,cy))<.5]
 if len(points)<3:continue
 frames.append({'sim_s':t,'origin':[ox,oy],'track':track,'points':points,'groups':groups})
def score(old,new,delta):
 old=[(x+delta[0],y+delta[1])for x,y in old]
 return math.sqrt(.5*(sum(min((x-u)**2+(y-v)**2 for u,v in old)for x,y in new)/len(new)+sum(min((x-u)**2+(y-v)**2 for u,v in new)for x,y in old)/len(old)))
comparisons=[]
for f in frames:
 old=min(frames,key=lambda q:abs(q['sim_s']-(f['sim_s']-1)))
 if abs(f['sim_s']-old['sim_s']-1)>.01:continue
 delta=[f['track'][i]-old['track'][i]for i in [0,1]];zero=score(old['points'],f['points'],[0,0]);cv=score(old['points'],f['points'],delta)
 comparisons.append({'t':f['sim_s'],'old_t':old['sim_s'],'speed':math.hypot(*f['track'][2:4]),'delta':delta,'zero_rms':zero,'cv_rms':cv,'zero_wins':zero<=cv,'counts':[len(old['points']),len(f['points'])]})
out={'counts':{k:len(v)for k,v in data.items()},'frames_count':len(frames),'comparisons':comparisons,'zero_wins':sum(r['zero_wins']for r in comparisons)};(root/'implementation/person_temporal_experiment.json').write_text(json.dumps(out,indent=2))
if comparisons:
 chosen=next((r for r in comparisons if r['zero_wins']),comparisons[len(comparisons)//2]);t=chosen['t'];small=[f for f in frames if t-1.1<=f['sim_s']<=t+.1];(root/'implementation/person_temporal_fixture.json').write_text(json.dumps({'source':'person_temporal_bag exact scan-stamp TF into odom','selection':'one confirmed moving track, nearby raw contiguous groups; not true point identity','example':chosen,'frames':small},indent=2))
print('counts',out['counts'],'frames',len(frames),'comparisons',len(comparisons),'zero_wins',out['zero_wins']);print('bad',[r for r in comparisons if r['zero_wins']][:10]);print('examples',comparisons[:2])
