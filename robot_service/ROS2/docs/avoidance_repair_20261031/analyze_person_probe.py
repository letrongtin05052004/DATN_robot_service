import sys,json,math
from pathlib import Path
P=Path(__file__).resolve().parent;sys.path.insert(0,str(P.parents[1]/'scripts'))
from dynamic_speed_guard import clusters,Tracker
D=json.loads((P/'person_scan_probe.json').read_text());tele=D['person_telemetry'];tracker=Tracker();stats={'scans':0,'raw_seen':0,'cluster_seen':0,'moving_seen':0};misses=[]
for r in D['scans']:
 p=min(tele,key=lambda p:abs(p[0]-r['stamp'])) if tele else None
 if not p or abs(p[0]-r['stamp'])>.15:continue
 x,y,yaw=r['origin'];pts=[];near=[]
 for i,v in enumerate(r['ranges']):
  a=yaw+r['angle_min']+i*r['angle_increment'];pt=(x+v*math.cos(a),y+v*math.sin(a)) if v else None;pts.append(pt)
  if pt and math.dist(pt,p[2:4])<.4:near.append(pt)
 centers=clusters(pts,(x,y));cs=[q for q in centers if math.dist(q,p[2:4])<.4];tracks=tracker.update(r['stamp'],cs)
 stats['scans']+=1;stats['raw_seen']+=bool(near);stats['cluster_seen']+=bool(cs);stats['moving_seen']+=any(age>.45 and .15<math.hypot(vx,vy)<1.2 for _,_,vx,vy,age in tracks)
 if near and not cs and len(misses)<8:misses.append({'person':p[2:4],'origin':[x,y],'near_points':near})
result={'counts':stats,'misses':misses};(P/'person_probe_analysis.json').write_text(json.dumps(result,indent=2));print(json.dumps(stats));print(json.dumps(misses[:2]))
