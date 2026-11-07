import sys,time,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from dynamic_dashboard import PedestrianControl
from gz.transport13 import Node
from gz.msgs10.pose_v_pb2 import Pose_V
from gz.msgs10.double_v_pb2 import Double_V
DOC=Path(__file__).resolve().parent
gz=Node();poses=[];rows=[]
def pose(m):
 for p in m.pose:
  if p.name in ['human_left_leg','human_right_leg','human_left_sleeve','human_right_sleeve']:
   q=p.orientation;pitch=math.asin(max(-1.,min(1.,2*(q.w*q.y-q.z*q.x))))
   poses.append({'name':p.name,'sim_s':m.header.stamp.sec+m.header.stamp.nsec*1e-9,'pitch':pitch})
gz.subscribe(Pose_V,'/world/iuh_x03_world/pose/info',pose)
gz.subscribe(Double_V,'/model/adam_dynamic_crossing/motion/state',lambda m:rows.append(list(m.data)))
c=PedestrianControl(ROOT/'outputs/pedestrian_demo',gz)
def wait(p,seconds=12):
 end=time.monotonic()+seconds
 while time.monotonic()<end:
  if p():return
  time.sleep(.025)
 raise TimeoutError(str(c.snapshot()))
def action(a):
 assert c.request(a),c.snapshot();wait(lambda:not c.snapshot()['busy']);assert not c.snapshot()['error'],c.snapshot()
try:
 wait(lambda:not c.snapshot()['busy']);action('spawn');action('resume')
 wait(lambda:rows and rows[-1][1]>=5.,25);action('pause');start=list(rows[-1]);wait(lambda:rows[-1][0]>start[0]+1.5)
 held=list(rows[-1]);assert held[1]==start[1] and held[2:6]==start[2:6]
 action('resume');wait(lambda:rows[-1][1]>=17.45,65);action('pause')
 speeds=[math.dist(a[2:4],b[2:4])/(b[0]-a[0]) for a,b in zip(rows,rows[1:]) if b[0]>a[0]]
 limbs={n:max(p['pitch'] for p in poses if p['name']==n)-min(p['pitch'] for p in poses if p['name']==n) for n in set(p['name'] for p in poses)}
 result={'status':'PASS','pause_elapsed_delta_s':held[1]-start[1],'max_speed_mps':max(speeds),'contact_steps':max(r[9] for r in rows),'contact_available':all(r[8]==1 for r in rows),'limb_pitch_ranges_rad':limbs,'final':c.snapshot(),'note':'Same asynchronous controller used by dashboard; no robot goal sent.'}
 assert result['contact_available'] and result['contact_steps']==0 and result['max_speed_mps']<.451
 (DOC/'person_probe_partial.json').write_text(json.dumps(result,indent=2)+'\n')
 assert len(limbs)>=4 and min(limbs.values())>.15,limbs
 (DOC/'person_probe.json').write_text(json.dumps(result,indent=2)+'\n');(DOC/'person_telemetry.json').write_text(json.dumps(rows)+'\n');(DOC/'limb_poses.json').write_text(json.dumps(poses)+'\n')
 print(json.dumps(result,indent=2))
finally:c.close();gz.unsubscribe('/world/iuh_x03_world/pose/info');gz.unsubscribe('/model/adam_dynamic_crossing/motion/state')
