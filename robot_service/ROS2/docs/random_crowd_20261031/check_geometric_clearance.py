"""Independent circle/wall clearance audit; static-static contacts may be omitted by physics."""
from pathlib import Path
import sys,json,math,bisect
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'));from random_static_obstacles import geometry
DOC=Path(__file__).resolve().parent;rows={n:r for n,r in json.loads((DOC/'crowd_telemetry.json').read_text()).items() if r};boxes,_=geometry();obstacles=list(boxes.values())
for folder in ['20261031_seed31031','20261031_balcony_center','20261031_ptn_co_dien_tu_block']:
 for o in json.loads((ROOT/'outputs/manual_static_random'/folder/'scenario.json').read_text())['obstacles']:
  sx,sy,_=o['size'];obstacles.append([o['x']-sx/2,o['x']+sx/2,o['y']-sy/2,o['y']+sy/2])
wall={n:min(math.hypot(max(a-v[2],v[2]-b,0),max(c-v[3],v[3]-d,0))-.25 for v in r for a,b,c,d in obstacles) for n,r in rows.items()}
pairs={};names=list(rows)
for i,n in enumerate(names):
 for other in names[i+1:]:
  rr=rows[other];times=[r[0] for r in rr];minimum=math.inf
  for v in rows[n]:
   j=bisect.bisect_left(times,v[0])
   if not 0<j<len(rr):continue
   a,b=rr[j-1],rr[j];dt=b[0]-a[0]
   if not 0<dt<.2:continue
   f=(v[0]-a[0])/dt;x=a[2]+(b[2]-a[2])*f;y=a[3]+(b[3]-a[3])*f
   minimum=min(minimum,math.hypot(v[2]-x,v[3]-y)-.5)
  pairs[n+' / '+other]=minimum
out={'status':'PASS' if min(wall.values())>=.10 and min(pairs.values())>=.10 else 'FAIL','minimum_wall_or_static_gap_m':wall,'minimum_people_surface_gap_m':pairs,'method':'R0.25 circles, world wall boxes +10 fixtures; interpolate person pairs to equal sim stamps, samples ~20Hz. Static-static physics counters alone are insufficient.'}
(DOC/'geometric_clearance.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
