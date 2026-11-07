import json,math
from pathlib import Path
base=Path('/home/tinle/DATN/robot_service/ROS2/outputs/dynamic_avoidance_20261102/implementation')
static=json.loads((base/'static_repeat_fixture.json').read_text())['frames'];human=json.loads((base/'person_temporal_fixture.json').read_text())['frames']
def line(ps):
 mx=sum(p[0]for p in ps)/len(ps);my=sum(p[1]for p in ps)/len(ps);xx=sum((p[0]-mx)**2 for p in ps);yy=sum((p[1]-my)**2 for p in ps);xy=sum((p[0]-mx)*(p[1]-my)for p in ps);a=.5*math.atan2(2*xy,xx-yy);d=(math.cos(a),math.sin(a));vals=[d[0]*(p[0]-mx)+d[1]*(p[1]-my)for p in ps];return (mx,my),d,max(vals)-min(vals)
def residual(p,m):return abs(-m[1][1]*(p[0]-m[0][0])+m[1][0]*(p[1]-m[0][1]))
def candidate(frames):
 # All potential split fits from first frame; fixed spatial lines, no per-frame recentering.
 pts=frames[0]['points'];pts=pts if len(pts)<=40 else[pts[round(i*(len(pts)-1)/39)]for i in range(40)];models=[]
 for i in range(2,len(pts)-2):
  a,b=line(pts[:i+1]),line(pts[i:]);lo,hi=sorted([a[2],b[2]])
  if lo<.035 or hi<.14 or abs(sum(x*y for x,y in zip(a[1],b[1])))>.3:continue
  rs=[min(residual(p,a),residual(p,b))for f in frames for p in f['points']];rms=math.sqrt(sum(x*x for x in rs)/len(rs))
  supports=[]
  for f in frames:
   spans=[]
   for m in [a,b]:
    ps=[p for p in f['points']if residual(p,m)<=.012]
    vals=[m[1][0]*(p[0]-m[0][0])+m[1][1]*(p[1]-m[0][1])for p in ps]
    spans.append(max(vals)-min(vals)if len(vals)>=3 else 0.)
   lo2,hi2=sorted(spans);supports.append(lo2>=.035 and hi2>=.14)
  models.append({'split':i,'rms_all_frames':rms,'all_frames_both_facets':all(supports),'supported_frames':sum(supports),'frames':len(frames),'accept':rms<=.012 and all(supports)})
 return min(models,key=lambda m:m['rms_all_frames'])if models else None
out={'static':candidate(static),'human':candidate(human)}
# Fixed tangent facets observable in foreground/background can coexist with moving person.
# This is semantic provenance ambiguity: model scores cannot tell ownership.
facets=[(2+i*.01,0)for i in range(21)]+[(2,.01*i)for i in range(1,12)]
scene=[{'sim_s':k*.1,'origin':[-.2+.02*k,.3],'points':facets}for k in range(11)]
out['stationary_facets_with_occluded_mover']=candidate(scene);out['counterexample']='Same raw stationary facets with real person fully/partly occluded behind them cannot justify deleting nearby person identity; no point ownership from aggregate fit.'
(base/'persistent_facet_experiment.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
def ray(centers,origin):
 ps=[];h=math.atan2(sum(y for x,y in centers)/2-origin[1],sum(x for x,y in centers)/2-origin[0])
 for i in range(401):
  a=h-.2+i*.001;u,v=math.cos(a),math.sin(a);ds=[]
  for x,y in centers:
   x-=origin[0];y-=origin[1];al=x*u+y*v;per=x*x+y*y-al*al
   if per<.067**2:ds.append(al-math.sqrt(.067**2-per))
  if ds:
   d=min(ds);ps.append((origin[0]+d*u,origin[1]+d*v))
 return ps
cases=[]
for speed in [0.,.15,.3,.6]:
 for spacing in [.12,.17,.3]:
  for angle in [.4,.8,1.2]:
   frames=[]
   for k in range(11):
    t=k*.1;cs=[(2+sgn*spacing*.5*math.cos(angle)+speed*t,sgn*spacing*.5*math.sin(angle))for sgn in [-1,1]];o=(-.1+.25*t,.1*t);frames.append({'points':ray(cs,o),'origin':o,'sim_s':t})
   m=candidate(frames);cases.append({'speed':speed,'spacing':spacing,'angle':angle,'model':m})
out['raycast_pairs']=cases;out['raycast_accepts']=[c for c in cases if c['model']and c['model']['accept']]
(base/'persistent_facet_experiment.json').write_text(json.dumps(out,indent=2));print('raycast_accepts',out['raycast_accepts'])
