import json,math,random
from pathlib import Path
root=Path('/home/tinle/DATN/robot_service/ROS2');src=(root/'scripts/dynamic_speed_guard.py').read_text();box=json.loads((root/'outputs/dynamic_avoidance_20261102/implementation/static_repeat_fixture.json').read_text())['frames'];legs=json.loads((root/'tests/fixtures/pedestrian_leg_scans.json').read_text())
fun='''def rectangular_corner(part):
 if len(part)<7:return False
 def line(ps):
  mx=sum(p[0] for p in ps)/len(ps);my=sum(p[1] for p in ps)/len(ps)
  xx=sum((p[0]-mx)**2 for p in ps);yy=sum((p[1]-my)**2 for p in ps);xy=sum((p[0]-mx)*(p[1]-my)for p in ps)
  angle=.5*math.atan2(2*xy,xx-yy);ux,uy=math.cos(angle),math.sin(angle)
  along=[ux*(p[0]-mx)+uy*(p[1]-my)for p in ps];errs=sorted(abs(-uy*(p[0]-mx)+ux*(p[1]-my))for p in ps)
  return ux,uy,max(along)-min(along),errs[int(Q*(len(ps)-1))]
 for i in range(2,len(part)-2):
  u,v=line(part[:i+1]),line(part[i:]);lo,hi=sorted([u[2],v[2]])
  if lo>=.035 and hi>2*.067 and abs(u[0]*v[0]+u[1]*v[1])<=.3 and max(u[3],v[3])<.012:return True
 return False


'''
results=[]
for q in [1.]:
 for trim in [0,1,2]:
  s=src[:src.index('def rectangular_corner')]+fun.replace('Q',str(q)).replace(' if len(part)<7:return False',' part=part[TRIM:len(part)-TRIM]\n if len(part)<7:return False').replace('TRIM',str(trim)).replace('lo>=.035 and hi>2*.067','(lo>=.07 or (lo>=.035 and hi>=.14))')+src[src.index('def leg_surfaces'):]
  ns={'__name__':'candidate'};exec(compile(s,'candidate','exec'),ns)
  bad=[]
  for r in [.045,.067,.1,.22,.25,.3,.4]:
   for deg in [60.,90.,120.,180.]:
    for seed in range(20):
     rng=random.Random(seed);span=math.radians(deg);p=[(2+r*math.cos(i*span/23)+rng.gauss(0,.003),3+r*math.sin(i*span/23)+rng.gauss(0,.003))for i in range(24)]
     if ns['rectangular_corner'](p):bad.append([r,deg,seed])
  results.append({'q':q,'trim':trim,'box_outputs':[len(ns['clusters'](f['points'],f['origin']))for f in box],'leg_outputs':[len(ns['clusters'](f['points']))for f in legs],'circle_false_rejects':bad})
 print(json.dumps(results,indent=2));(root/'outputs/dynamic_avoidance_20261102/implementation/tls_trim_experiment.json').write_text(json.dumps(results,indent=2))
