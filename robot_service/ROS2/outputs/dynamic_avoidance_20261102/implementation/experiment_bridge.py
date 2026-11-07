import json,math
from pathlib import Path
root=Path('/home/tinle/DATN/robot_service/ROS2');base=root/'outputs/dynamic_avoidance_20261102/implementation';box=json.loads((base/'static_repeat_fixture.json').read_text())['frames'];out=[]
for f in box:
 cs=f['false_leg_centers'];ps=f['points'];ps=ps if len(ps)<=40 else [ps[round(i*(len(ps)-1)/39)]for i in range(40)]
 if len(cs)!=2:out.append({'t':f['sim_s'],'pair':False});continue
 a,b=cs;d=math.dist(a,b);ux,uy=(b[0]-a[0])/d,(b[1]-a[1])/d
 bridge=[p for p in ps if 0<(p[0]-a[0])*ux+(p[1]-a[1])*uy<d and min(math.dist(p,a),math.dist(p,b))>.067+.018]
 residual=None
 if len(bridge)>=3:
  mx=sum(p[0]for p in bridge)/len(bridge);my=sum(p[1]for p in bridge)/len(bridge);xx=sum((p[0]-mx)**2 for p in bridge);yy=sum((p[1]-my)**2 for p in bridge);xy=sum((p[0]-mx)*(p[1]-my)for p in bridge);ang=.5*math.atan2(2*xy,xx-yy);residual=max(abs(-math.sin(ang)*(p[0]-mx)+math.cos(ang)*(p[1]-my))for p in bridge)
 out.append({'t':f['sim_s'],'spacing':d,'nominal_gap':d-2*.067,'resolvable_gap_gt_2inlier_noise':d-2*.067>2*.018,'bridge_count':len(bridge),'bridge_tls_max':residual,'unresolved_bridge_veto':len(bridge)>=3 and residual<.012,'resolved_bridge_veto':d-2*.067>2*.018 and len(bridge)>=3 and residual<.012})
(base/'bridge_experiment.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=1))
