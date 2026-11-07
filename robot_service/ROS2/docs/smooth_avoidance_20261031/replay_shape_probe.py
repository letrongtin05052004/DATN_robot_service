"""Replay measured raw scan around known static R02, only for offline audit."""
import importlib.util,json,math,sys
from pathlib import Path
P=Path(__file__).resolve().parent;sys.path.insert(0,str(P.parents[1]/'scripts'))
import dynamic_speed_guard as new
spec=importlib.util.spec_from_file_location('guard_v9',P/'v9_source/dynamic_speed_guard.py');old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
rows=json.loads((P/'static_scan_probe.json').read_text());result={'scans':len(rows),'R02_center_for_audit_m':[1.403,11.366]}
for name,module in [('V9',old),('candidate_filter',new)]:
 t=module.Tracker();detections=0;moving=0;seenscans=0
 for row in rows:
  x,y,yaw=row['origin'];points=[]
  for i,r in enumerate(row['ranges']):
   a=yaw+row['angle_min']+i*row['angle_increment'];points.append((x+r*math.cos(a),y+r*math.sin(a)) if r else None)
  centers=[p for p in module.clusters(points,(x,y)) if math.dist(p,(1.403,11.366))<.55]
  detections+=len(centers);seenscans+=bool(centers)
  tracks=t.update(row['stamp_s'],centers)
  moving+=sum(age>.45 and .15<math.hypot(vx,vy)<1.2 for _,_,vx,vy,age in tracks)
 result[name]={'body_hypotheses':detections,'frames_with_box_as_body':seenscans,'moving_box_hypotheses':moving}
(P/'shape_probe_result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
