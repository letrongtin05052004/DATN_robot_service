import json,math,random
from pathlib import Path
root=Path('/home/tinle/DATN/robot_service/ROS2');src=(root/'scripts/dynamic_speed_guard.py').read_text();box=json.loads((root/'outputs/dynamic_avoidance_20261102/implementation/static_repeat_fixture.json').read_text())['frames'];legs=json.loads((root/'tests/fixtures/pedestrian_leg_scans.json').read_text())
results=[]
for quantile in [.8,.9,.95,1.]:
 s=src.replace('if not (lo>=.07 or (lo>=.035 and hi>=.14)):continue','if not (lo>=.035 and hi>2*.067):continue')
 s=s.replace('e1=max(abs(u[0]*(p[1]-a[1])-u[1]*(p[0]-a[0]))/lu for p in part[:i+1])',f'e1=sorted(abs(u[0]*(p[1]-a[1])-u[1]*(p[0]-a[0]))/lu for p in part[:i+1])[int({quantile}*(i))]')
 s=s.replace('e2=max(abs(v[0]*(p[1]-b[1])-v[1]*(p[0]-b[0]))/lv for p in part[i:])',f'e2=sorted(abs(v[0]*(p[1]-b[1])-v[1]*(p[0]-b[0]))/lv for p in part[i:])[int({quantile}*(len(part)-i-1))]')
 ns={'__name__':'candidate'};exec(compile(s,'candidate','exec'),ns)
 true_false=[]
 for r in [.045,.067,.1,.22,.25,.3,.4]:
  for span_deg in [60.,90.,120.,180.]:
   for seed in range(20):
    rng=random.Random(seed);span=math.radians(span_deg);p=[(2+r*math.cos(i*span/23)+rng.gauss(0,.003),3+r*math.sin(i*span/23)+rng.gauss(0,.003))for i in range(24)]
    if ns['rectangular_corner'](p):true_false.append([r,span_deg,seed])
 results.append({'q':quantile,'box_outputs':[len(ns['clusters'](f['points'],f['origin']))for f in box],'leg_outputs':[len(ns['clusters'](f['points']))for f in legs],'true_circle_false_rejects':true_false})
print(json.dumps(results,indent=2));(root/'outputs/dynamic_avoidance_20261102/implementation/box_facet_experiment.json').write_text(json.dumps(results,indent=2))
