"""Live native crowd audit; same async controller as dashboard, no robot goals."""
import sys,json,time,math,threading
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from crowd_dashboard import CrowdControl
from crowd_scenarios import NAMES
from dynamic_scenarios import TransportClient
from gz.transport13 import Node
from gz.msgs10.double_v_pb2 import Double_V
DOC=Path(__file__).resolve().parent;gz=Node();rows={n:[] for n in NAMES};rpc=TransportClient();before=rpc.call('scene')
for name in NAMES:gz.subscribe(Double_V,f'/model/{name}/motion/state',lambda m,name=name:rows[name].append(list(m.data)))
c=CrowdControl(ROOT/'outputs/random_crowd',gz)
def wait(p,seconds=30):
 end=time.monotonic()+seconds
 while time.monotonic()<end:
  if p():return
  time.sleep(.03)
 raise TimeoutError(str(c.snapshot()))
def action(a,**kwargs):
 assert c.request(a,**kwargs);wait(lambda:not c.snapshot()['busy'],45);assert not c.snapshot()['error'],c.snapshot()
try:
 wait(lambda:not c.snapshot()['busy']);action('spawn',count=4,seed=3103101);action('resume')
 wait(lambda:all(rows[n] for n in NAMES[:4]));start=rows[NAMES[0]][-1][0]
 end=time.monotonic()+230
 while rows[NAMES[0]][-1][0]-start<65 and time.monotonic()<end:
  if any(rows[n] and any(v>0 for v in [rows[n][-1][9],rows[n][-1][15],rows[n][-1][16]]) for n in NAMES[:4]):raise RuntimeError('Physical contact detected')
  time.sleep(.1)
 action('pause');frozen={n:list(rows[n][-1]) for n in NAMES[:4]};wait(lambda:rows[NAMES[0]][-1][0]>frozen[NAMES[0]][0]+1.2)
 pause_ok=all(rows[n][-1][1:6]==frozen[n][1:6] for n in NAMES[:4]);assert pause_ok
 people={}
 for n in NAMES[:4]:
  rr=rows[n];travel=sum(math.dist(a[2:4],b[2:4]) for a,b in zip(rr,rr[1:]));speeds=[math.dist(a[2:4],b[2:4])/(b[0]-a[0]) for a,b in zip(rr,rr[1:]) if 0<b[0]-a[0]<.2]
  people[n]={'samples':len(rr),'travel_m':travel,'goal_selections':max(r[13] for r in rr),'max_measured_speed_mps':max(speeds,default=0),'robot_contacts':max(r[9] for r in rr),'people_contacts':max(r[15] for r in rr),'wall_contacts':max(r[16] for r in rr),'contact_available':all(r[8]==1 for r in rr),'final_xy':rr[-1][2:4]}
 result={'status':'PASS' if pause_ok and all(v['travel_m']>2 and v['max_measured_speed_mps']<.51 and v['contact_available'] and v['robot_contacts']==v['people_contacts']==v['wall_contacts']==0 for v in people.values()) else 'FAIL','sim_duration_s':rows[NAMES[0]][-1][0]-start,'people':people,'pause_frozen':pause_ok,'seed':3103101,'no_robot_goal':True}
 (DOC/'crowd_probe.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
finally:
 try:
  if not c.snapshot()['busy']:c.request('pause');wait(lambda:not c.snapshot()['busy'],15)
 except Exception:pass
 for n in NAMES:gz.unsubscribe(f'/model/{n}/motion/state')
 (DOC/'crowd_telemetry.json').write_text(json.dumps(rows)+'\n');c.close();rpc.close()
