import json,math,random
from pathlib import Path
root=Path('/home/tinle/DATN/robot_service/ROS2');base=root/'outputs/dynamic_avoidance_20261102/implementation';src=(root/'scripts/dynamic_speed_guard.py').read_text()
helper='''def long_facet(part):
 for i in range(len(part)-2):
  for j in range(i+2,len(part)):
   ps=part[i:j+1]
   if any(math.dist(a,b)>.067 for a,b in zip(ps,ps[1:])):break
   mx=sum(p[0]for p in ps)/len(ps);my=sum(p[1]for p in ps)/len(ps)
   xx=sum((p[0]-mx)**2 for p in ps);yy=sum((p[1]-my)**2 for p in ps);xy=sum((p[0]-mx)*(p[1]-my)for p in ps)
   a=.5*math.atan2(2*xy,xx-yy);ux,uy=math.cos(a),math.sin(a)
   vs=[ux*(p[0]-mx)+uy*(p[1]-my)for p in ps];es=[abs(-uy*(p[0]-mx)+ux*(p[1]-my))for p in ps]
   if max(vs)-min(vs)>2*.067 and max(es)<.018 and sum(es)/len(es)<.009:return True
 return False

'''
helper='''def rectangular_corner(part):
 if len(part)<7:return False
 def line(ps):
  mx=sum(p[0] for p in ps)/len(ps);my=sum(p[1] for p in ps)/len(ps)
  xx=sum((p[0]-mx)**2 for p in ps);yy=sum((p[1]-my)**2 for p in ps);xy=sum((p[0]-mx)*(p[1]-my)for p in ps)
  angle=.5*math.atan2(2*xy,xx-yy);ux,uy=math.cos(angle),math.sin(angle)
  along=[ux*(p[0]-mx)+uy*(p[1]-my)for p in ps]
  rms=math.sqrt(sum((-uy*(p[0]-mx)+ux*(p[1]-my))**2 for p in ps)/len(ps))
  return ux,uy,max(along)-min(along),rms
 for i in range(2,len(part)-2):
  u,v=line(part[:i+1]),line(part[i:]);lo,hi=sorted([u[2],v[2]])
  if lo>=.035 and hi>=.14 and abs(u[0]*v[0]+u[1]*v[1])<=.3 and max(u[3],v[3])<=.012:return True
 return False


'''
src=(root/'scripts/dynamic_speed_guard.py').read_text()
src=src[:src.index('def rectangular_corner')]+helper+src[src.index('def leg_surfaces'):]
ns={'__name__':'candidate'};exec(compile(src,'long_facet_candidate','exec'),ns)
box=json.loads((base/'static_repeat_fixture.json').read_text())['frames'];legs=json.loads((root/'tests/fixtures/pedestrian_leg_scans.json').read_text());out={'box_outputs':[ns['clusters'](f['points'],f['origin'])for f in box],'leg_outputs':[ns['clusters'](f['points'])for f in legs]}
print(json.dumps(out,indent=1));(base/'rms_facet_experiment.json').write_text(json.dumps(out,indent=2))
body_bad=[];body_count=0
for seed in range(5):
 rng=random.Random(seed)
 for deg in [60,90,120,180]:
  h=math.radians(deg)/2
  for th in [0.,.7,1.6,3.1,-2.2]:
   c,s=math.cos(th),math.sin(th);ox,oy=6.4,.33;points=[]
   for i in range(25):
    a=math.pi-h+2*h*i/24;r=.22+rng.gauss(0,.003);x,y=2+r*math.cos(a),r*math.sin(a);points.append((ox+c*x-s*y,oy+s*x+c*y))
   gs=ns['clusters'](points,(ox,oy));body_count+=1
   if len(gs)!=1 or math.dist(gs[0],(ox+c*2,oy+s*2))>=.08:body_bad.append([seed,deg,th,gs])
points=[]
for y in [1.915,2.085]:
 points.extend([(1+.067*math.cos(a*.08),y+.067*math.sin(a*.08))for a in range(23,55)]);points.append(None)
paired=ns['clusters'](points,(0,2))
arc=[(2+.067*math.cos(i*.04),3+.067*math.sin(i*.04))for i in range(14,65)]
single=ns['clusters'](arc)
# Downsampled dense true body: production bounds fitting to40 points.
dense=ns['clusters']([(2+.22*math.cos(.5+i*2/2000),3+.22*math.sin(.5+i*2/2000))for i in range(2001)],(2,5))
out.update(true_body_cases=body_count,true_body_failures=body_bad,synthetic_pair=paired,synthetic_single=single,dense_body=dense)
(base/'rms_facet_experiment.json').write_text(json.dumps(out,indent=2));print('body_cases',body_count,'failures',body_bad,'pair',paired,'single',single,'dense',dense)
base_ns={'__name__':'baseline'};exec(compile((root/'scripts/dynamic_speed_guard.py').read_text(),'baseline','exec'),base_ns)
ray_cases=[]
for spacing in [.12,.14,.17,.22,.30]:
 for heading in [0.,.4,.8,1.2,math.pi/2]:
  centers=[(2+sgn*spacing*.5*math.cos(heading),sgn*spacing*.5*math.sin(heading))for sgn in [-1,1]];ps=[];rng=random.Random(47)
  for i in range(501):
   a=-.25+i*.001;u,v=math.cos(a),math.sin(a);dist=[]
   for x,y in centers:
    along=x*u+y*v;perp=x*x+y*y-along*along
    if perp<.067**2:dist.append(along-math.sqrt(.067**2-perp))
   if dist:
    d=min(dist)+rng.gauss(0,.003);ps.append((d*u,d*v))
   else:ps.append(None)
  before=base_ns['clusters'](ps,(0,0));after=ns['clusters'](ps,(0,0))
  ray_cases.append({'spacing':spacing,'heading':heading,'before':before,'after':after})
out['raycast_paired_legs']=ray_cases
out['raycast_new_drops']=[c for c in ray_cases if c['before'] and not c['after']]
(base/'rms_facet_experiment.json').write_text(json.dumps(out,indent=2));print('raycast_new_drops',out['raycast_new_drops'])
