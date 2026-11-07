"""Distinguish active avoidance from waiting until the scripted human stops."""
import sys,json,csv,math
from pathlib import Path
root=Path(sys.argv[1]);rows=[]
for row in csv.DictReader((root/'trajectory.csv').open()):
 if row['phase']=='outbound':rows.append({k:(float(v) if v not in ['',None] and k!='phase' else v) for k,v in row.items()})
case=json.loads((root/'scenario.json').read_text())['case'];crossovers=[]
for a,b in zip(rows,rows[1:]):
 sa=a['x']-a['proxy_x'];sb=b['x']-b['proxy_x']
 if sa>=0 and sb<0:
  crossovers.append({'sim_s':b['sim_s'],'person_active':bool(b['proxy_active']),'speed_mps':b['speed_mps'],'lateral_separation_m':abs(b['y']-b['proxy_y']),'clearance_m':b['clearance_m'],'robot_xy':[b['x'],b['y']],'person_xy':[b['proxy_x'],b['proxy_y']]})
minrow=min(rows,key=lambda r:r['clearance_m']);moving=[r for r in rows if r['proxy_active'] and r['center_distance_m']<2.5 and r['goal_distance_m']>.6]
wait=sum(min(.2,b['sim_s']-a['sim_s']) for a,b in zip(rows,rows[1:]) if a['center_distance_m']<2.5 and a['speed_mps']<.03 and a['goal_distance_m']>.6)
result={'case':case,'crossovers':crossovers,'passed_while_person_moving':any(r['person_active'] and r['speed_mps']>.10 for r in crossovers),'min_clearance_m':minrow['clearance_m'],'robot_xy_at_min_gap':[minrow['x'],minrow['y']],'person_xy_at_min_gap':[minrow['proxy_x'],minrow['proxy_y']],'person_active_at_min_gap':bool(minrow['proxy_active']),'stopped_near_person_sim_s':wait,'max_lateral_separation_while_moving_near_m':max((abs(r['y']-r['proxy_y']) for r in moving),default=None)}
(root/'active_avoidance.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
