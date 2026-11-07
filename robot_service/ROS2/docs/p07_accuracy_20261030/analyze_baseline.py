import json,math,argparse
from pathlib import Path
import numpy as np
import rosbag2_py
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message
parser=argparse.ArgumentParser()
parser.add_argument('--run-dir',type=Path,default=Path('docs/speed_profile_20261030/run01'))
parser.add_argument('--output',type=Path,default=Path('docs/p07_accuracy_20261030/baseline_diagnosis.json'))
args=parser.parse_args();root=args.run_dir
r=json.loads((root/'result.json').read_text())
gt=[json.loads(s) for s in (root/'trajectory.jsonl').read_text().splitlines()]
t=np.array([p['sim_seconds'] for p in gt]);gx=np.array([p['x'] for p in gt]);gy=np.array([p['y'] for p in gt]);ga=np.unwrap([p['yaw'] for p in gt])
def truth(ts):return np.array([np.interp(ts,t,gx),np.interp(ts,t,gy),np.interp(ts,t,ga)])
def yaw(q):return math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
reader=rosbag2_py.SequentialReader();reader.open(rosbag2_py.StorageOptions(uri=str(root/'rosbag'),storage_id='mcap'),rosbag2_py.ConverterOptions('',''));types={x.name:x.type for x in reader.get_all_topics_and_types()};reader.set_filter(rosbag2_py.StorageFilter(topics=['/odom','/wheel/odom','/amcl_pose']))
records={k:[] for k in ['/odom','/wheel/odom','/amcl_pose']}
while reader.has_next():
 topic,raw,stamp=reader.read_next();m=deserialize_message(raw,get_message(types[topic]));ts=m.header.stamp.sec+m.header.stamp.nanosec*1e-9;p=m.pose.pose
 if ts<t[0] or ts>t[-1]:continue
 records[topic].append((ts,p.position.x,p.position.y,yaw(p.orientation),list(m.pose.covariance)))
summary={}
for name,rows in records.items():
 vals=np.array([q[:4] for q in rows]);ts=vals[:,0];poses=vals[:,1:];tr=np.array([truth(s) for s in ts]);est=poses.copy()
 if name!='/amcl_pose':
  origin=truth(ts[0]);angle=origin[2]-poses[0,2];c,s=math.cos(angle),math.sin(angle);delta=poses[:,:2]-poses[0,:2]
  est[:,:2]=delta@np.array([[c,s],[-s,c]])+origin[:2];est[:,2]=poses[:,2]+angle
 err=(est[:,:2]-tr[:,:2])*100
 out={'max_xy_cm':float(np.linalg.norm(err,axis=1).max()),'end_delta_cm':err[-1].tolist(),'checkpoints':{}}
 for q in r['checkpoints']:
  phase=q['target']['name'];phasegt=[x for x in gt if x['phase']==phase];at=phasegt[-1]['sim_seconds'];i=int(np.argmin(abs(ts-at)));out['checkpoints'][phase]={'sample_sim_s':float(ts[i]),'delta_world_cm':err[i].tolist(),'yaw_error_deg':math.degrees(math.remainder(est[i,2]-tr[i,2],2*math.pi)),'cov_xy_m2':[rows[i][4][0],rows[i][4][7]]}
 summary[name]=out
print(json.dumps(summary,indent=2));args.output.write_text(json.dumps(summary,indent=2)+'\n')
