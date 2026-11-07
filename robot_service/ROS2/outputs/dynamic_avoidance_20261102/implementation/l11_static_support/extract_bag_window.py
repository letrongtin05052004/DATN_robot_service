"""Extract a time window from an (unfinished) mcap bag -> fixture, map from pgm (bag has no /map)."""
import sys,math,json,gzip,runpy
import numpy as np
from PIL import Image
import rosbag2_py,rclpy
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message
from tf2_ros import Buffer
from rclpy.duration import Duration
from rclpy.time import Time
root,bag,dst,t0,t1=sys.argv[1],sys.argv[2],sys.argv[3],float(sys.argv[4]),float(sys.argv[5])
guard=runpy.run_path(root+'/scripts/dynamic_speed_guard.py')
img=np.array(Image.open(root+'/src/adam_bringup/maps/iuh_x03_measured.pgm'));H,W=img.shape;res=.05;ox,oy=-22.,-20.
grid=np.where(img<128,100,np.where(img>250,0,-1))[::-1].ravel().tolist()  # row 0 = bottom like OccupancyGrid
rclpy.init();buf=Buffer(cache_time=Duration(seconds=5000))
r=rosbag2_py.SequentialReader();r.open(rosbag2_py.StorageOptions(uri=bag,storage_id='mcap'),rosbag2_py.ConverterOptions('',''))
types={x.name:get_message(x.type) for x in r.get_all_topics_and_types()}
r.set_filter(rosbag2_py.StorageFilter(topics=['/tf','/tf_static','/scan']))
def st(s):return s.sec+s.nanosec*1e-9
def yaw(q):return math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
scans=[]
while r.has_next():
    topic,raw,_=r.read_next();m=deserialize_message(raw,types[topic])
    if topic=='/scan':
        if t0<=st(m.header.stamp)<=t1:scans.append(m)
    else:
        for tr in m.transforms:(buf.set_transform_static if topic=='/tf_static' else buf.set_transform)(tr,'bag')
frames=[];miss=0
for m in scans:
    t=st(m.header.stamp);s=Time.from_msg(m.header.stamp)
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
    frames.append({'sim_s':round(t,3),'truth':None,'origin':list(o),'robot_odom':[base.translation.x,base.translation.y,yaw(base.rotation)],
      'map_from_odom':[mt.translation.x,mt.translation.y,ma],'points':[None if p is None else list(p) for p in pts],
      'candidates':[list(p) for p in guard['clusters'](pts,o) if not near(p)],'retention_points':[list(p) for p in pts if p is not None and not near(p,.04)],'published':[]})
json.dump({'report':{'source':bag,'window':[t0,t1],'frames':len(frames),'missing_tf':miss},'frames':frames},gzip.open(dst,'wt'))
print('frames',len(frames),'missing',miss)
