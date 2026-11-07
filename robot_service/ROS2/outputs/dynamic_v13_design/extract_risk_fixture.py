"""Bag -> risk replay fixture (production math): points/candidates/retention + beam + robot pose/vel + plan axis
+ recorded guard states + recorded /speed_limit. usage: extract_risk_fixture.py <ROS2_root> <bag_dir> <out.json.gz> [t0 t1]"""
import sys,math,json,gzip,runpy,yaml,bisect
import numpy as np
from PIL import Image
import rosbag2_py,rclpy
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message
from tf2_ros import Buffer
from rclpy.duration import Duration
from rclpy.time import Time
root,bag,dst=sys.argv[1:4];t0=float(sys.argv[4]) if len(sys.argv)>4 else -1e9;t1=float(sys.argv[5]) if len(sys.argv)>5 else 1e9
guard=runpy.run_path(root+'/scripts/dynamic_speed_guard.py')
img=np.array(Image.open(root+'/src/adam_bringup/maps/iuh_x03_measured.pgm'));H,W=img.shape;res=.05;ox,oy=-22.,-20.
grid=np.where(img<128,100,np.where(img>250,0,-1))[::-1].ravel().tolist()
sid=yaml.safe_load(open(bag+'/metadata.yaml'))['rosbag2_bagfile_information']['storage_identifier']
rclpy.init();buf=Buffer(cache_time=Duration(seconds=5000))
r=rosbag2_py.SequentialReader();r.open(rosbag2_py.StorageOptions(uri=bag,storage_id=sid),rosbag2_py.ConverterOptions('',''))
types={x.name:get_message(x.type) for x in r.get_all_topics_and_types()}
want=['/tf','/tf_static','/scan','/odom','/plan','/dynamic_speed_guard/state','/speed_limit','/cmd_vel']
r.set_filter(rosbag2_py.StorageFilter(topics=[t for t in want if t in types]))
def st(s):return s.sec+s.nanosec*1e-9
def yaw(q):return math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
scans=[];odom=[];plans=[];states=[];limits=[];cmds=[]
while r.has_next():
    topic,raw,rec=r.read_next();m=deserialize_message(raw,types[topic])
    if topic=='/scan':
        if t0<=st(m.header.stamp)<=t1:scans.append(m)
    elif topic=='/odom':odom.append((st(m.header.stamp),m.twist.twist.linear.x))
    elif topic=='/plan':plans.append((st(m.header.stamp),m))
    elif topic=='/dynamic_speed_guard/state':states.append(json.loads(m.data))
    elif topic=='/speed_limit':limits.append((rec/1e9,m.speed_limit))
    elif topic=='/cmd_vel':cmds.append((rec/1e9,getattr(m,'twist',m).linear.x))
    else:
        for tr in m.transforms:(buf.set_transform_static if topic=='/tf_static' else buf.set_transform)(tr,'bag')
odom.sort();ot=[o[0] for o in odom]
def plan_axis(m):
    if m.header.frame_id!='map' or len(m.poses)<2:return None
    first=m.poses[0].pose.position;last=first;travel=0.
    for pose in m.poses[1:]:
        p=pose.pose.position;travel+=math.hypot(p.x-last.x,p.y-last.y);last=p
        if travel>=2.:break
    dx,dy=last.x-first.x,last.y-first.y
    if math.hypot(dx,dy)<.4:return None
    if abs(dx)>1.4*abs(dy):return 0.
    if abs(dy)>1.4*abs(dx):return math.pi/2
    return None
frames=[];miss=0;axis=None;pi=0
for m in scans:
    t=st(m.header.stamp);s=Time.from_msg(m.header.stamp)
    while pi<len(plans) and plans[pi][0]<=t:
        a=plan_axis(plans[pi][1]);axis=a if a is not None else axis;pi+=1
    try:
        laser=buf.lookup_transform('odom',m.header.frame_id,s).transform;base=buf.lookup_transform('odom','base_footprint',s).transform;mt=buf.lookup_transform('map','odom',s).transform
    except Exception:miss+=1;continue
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
    k=bisect.bisect_left(ot,t);k=min(max(k,0),len(ot)-1)
    if k>0 and abs(ot[k-1]-t)<abs(ot[k]-t):k-=1
    frames.append({'sim_s':round(t,3),'origin':list(o),'robot':[base.translation.x,base.translation.y,yaw(base.rotation)],'v':odom[k][1],
      'map_tf':[mt.translation.x,mt.translation.y,ma],'plan_axis':axis,
      'beam':[a+m.angle_min,m.angle_increment,[v if math.isfinite(v) and v>=m.range_min else (0. if math.isfinite(v) else 1e9) for v in m.ranges]],
      'points':[None if p is None else list(p) for p in pts],'candidates':[list(p) for p in guard['clusters'](pts,o) if not near(p)],
      'retention_points':[list(p) for p in pts if p is not None and not near(p,.04)]})
json.dump({'report':{'source':bag,'frames':len(frames),'missing_tf':miss,'plans':len(plans)},'frames':frames,'guard_states':states,'speed_limit_wall':limits,'cmd_vel_wall':cmds},gzip.open(dst,'wt'))
print('frames',len(frames),'missing',miss,'plans',len(plans),'states',len(states))
