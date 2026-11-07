import json,math,sys
from pathlib import Path
root=Path('/home/tinle/DATN/robot_service/ROS2');base=root/'outputs/dynamic_avoidance_20261102/implementation';sys.path.insert(0,str(root/'scripts'));from dynamic_speed_guard import clusters

def score(old,new,delta):
 shifted=[(x+delta[0],y+delta[1])for x,y in old]
 return .5*(sum(min((x-u)**2+(y-v)**2 for u,v in shifted)for x,y in new)/len(new)+sum(min((x-u)**2+(y-v)**2 for u,v in new)for x,y in shifted)/len(shifted))
def compare(old,new,delta):
 z=score(old,new,(0,0));m=score(old,new,delta);return {'zero_rms':math.sqrt(z),'cv_rms':math.sqrt(m),'zero_wins':z<=m}
D=json.loads((base.parent/'live/static_scan_capture.json').read_text());history=[];static=[]
for f in D['frames']:
 ps=[p for p in f['points']if p is not None and 5.5<p[0]<6.6 and -1.15<p[1]<-.1]
 cs=clusters(ps,f['origin']) if ps else []
 cs=[p for p in cs if 5.5<p[0]<6.6 and -1.15<p[1]<-.1]
 center=cs[0]if cs else None
 history.append((f['sim_s'],ps,center))
 if len(history)<=10 or not center:continue
 t,old,oc=history[-11]
 if not old or not oc or abs(f['sim_s']-t-1)>.01:continue
 delta=(center[0]-oc[0],center[1]-oc[1]);v=math.hypot(*delta)
 if v<.12:continue
 static.append({'t':f['sim_s'],'delta':delta,**compare(old,ps,delta)})
legs=json.loads((root/'tests/fixtures/pedestrian_leg_scans.json').read_text());synthetic=[]
for speed in [.15,.3,.6]:
 for direction in [(1,0),(0,1),(-1,0)]:
  delta=[speed*v for v in direction]
  for i,old in enumerate(legs):
   for j,new in enumerate(legs):
    p=old['points'];q=[(x+delta[0],y+delta[1])for x,y in new['points']]
    synthetic.append({'speed':speed,'direction':direction,'old_fixture':i,'new_fixture':j,**compare(p,q,delta)})
# Strong identity/occlusion ambiguity: real two-leg body translates one legspacing;
# old visible legA and new visible legB occupy same world surface.
ambiguity=[]
for speed in [.15,.3,.6]:
 spacing=.17;elapsed=spacing/speed
 old=[(2+.067*math.cos(a),-.085+.067*math.sin(a))for a in [math.pi-.6+i*.06 for i in range(21)]]
 new=[(x,y)for x,y in old] # other leg translates -.17m along legseparation
 ambiguity.append({'speed':speed,'elapsed_s':elapsed,'note':'LegA disappears; translated legB now occupies same old raw surface. Origin may move without resolving fully occluded other leg.','delta':[0,-spacing],**compare(old,new,[0,-spacing])})
out={'score':'Symmetric mean nearest-neighbor squared distance, zero versus known/center-displacement CV translation. No threshold tuning, no classification proposed.','static_window_count':len(static),'static':static,'synthetic':synthetic,'synthetic_zero_wins':sum(r['zero_wins']for r in synthetic),'occlusion_ambiguity':ambiguity};(base/'surface_motion_experiment.json').write_text(json.dumps(out,indent=2));print('static',len(static),'zero_wins',sum(r['zero_wins']for r in static),'synthetic',len(synthetic),'zero_wins',out['synthetic_zero_wins']);print('failurewindow',[r for r in static if 1075<r['t']<1077]);print('ambiguity',ambiguity)
def ray_cloud(centers,origin):
 ps=[];heading=math.atan2(sum(y for x,y in centers)/len(centers)-origin[1],sum(x for x,y in centers)/len(centers)-origin[0])
 for i in range(501):
  a=heading-.25+i*.001;u,v=math.cos(a),math.sin(a);ds=[]
  for x,y in centers:
   x-=origin[0];y-=origin[1];along=x*u+y*v;perp=x*x+y*y-along*along
   if perp<.067**2:ds.append(along-math.sqrt(.067**2-perp))
  if ds:
   d=min(ds);ps.append((origin[0]+d*u,origin[1]+d*v))
 return ps
rays=[]
for speed in [.15,.3,.6]:
 for direction in [(1,0),(0,1),(-1,0)]:
  delta=[speed*v for v in direction]
  for heading in [0.,.4,.8,1.2,math.pi/2]:
   centers=[(2+sgn*.085*math.cos(heading),sgn*.085*math.sin(heading))for sgn in [-1,1]]
   old=ray_cloud(centers,(-.1,0));new=ray_cloud([(x+delta[0],y+delta[1])for x,y in centers],(.15,.1))
   rays.append({'speed':speed,'direction':direction,'leg_heading':heading,'origins':[[-.1,0],[.15,.1]],**compare(old,new,delta)})
out['raycast_origin_change']=rays;out['raycast_zero_wins']=[r for r in rays if r['zero_wins']]
amb=[]
for speed in [.15,.3,.6]:
 spacing=min(.3,speed);elapsed=spacing/speed
 old=[(2+.067*math.cos(a),-spacing/2+.067*math.sin(a))for a in [math.pi-.6+i*.06 for i in range(21)]]
 amb.append({'speed':speed,'elapsed_s':elapsed,'spacing':spacing,'note':'Swap which leg visible; other leg translated to old visible surface. Identical current surface is possible under changing occlusion.','delta':[0,-spacing],**compare(old,old,[0,-spacing])})
out['occlusion_ambiguity']=amb
(base/'surface_motion_experiment.json').write_text(json.dumps(out,indent=2));print('raycast',len(rays),'zero_wins',out['raycast_zero_wins']);print('one_second_ambiguity',amb)
normalized=[]
for speed in [.15,.3,.6]:
 for direction in [(1,0),(0,1),(-1,0)]:
  delta=[speed*v for v in direction]
  for i,old in enumerate(legs):
   for j,new in enumerate(legs):
    oc=clusters(old['points'])[0];nc=clusters(new['points'])[0]
    p=[(x-oc[0],y-oc[1])for x,y in old['points']];q=[(x-nc[0]+delta[0],y-nc[1]+delta[1])for x,y in new['points']]
    normalized.append({'speed':speed,'direction':direction,'old_fixture':i,'new_fixture':j,**compare(p,q,delta)})
out['normalized_fixture_translation']=normalized;out['normalized_zero_wins']=[r for r in normalized if r['zero_wins']]
(base/'surface_motion_experiment.json').write_text(json.dumps(out,indent=2));print('normalized',len(normalized),'zero_wins',out['normalized_zero_wins'])
