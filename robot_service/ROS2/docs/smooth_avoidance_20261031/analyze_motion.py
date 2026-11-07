"""Offline pose/velocity audit, never controls simulation."""
import json,math,sys,csv
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'));from random_static_obstacles import geometry

def segment_distance(p,a,b):
 dx=b[0]-a[0];dy=b[1]-a[1];den=dx*dx+dy*dy;t=max(0.,min(1.,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/den)) if den else 0.
 return math.hypot(p[0]-a[0]-t*dx,p[1]-a[1]-t*dy)
def clearance(row,box):
 x,y,yaw=row['x'],row['y'],row['yaw'];c,s=math.cos(yaw),math.sin(yaw)
 a=[(x+c*u-s*v,y+s*u+c*v) for u,v in [(.27,.26),(.27,-.26),(-.27,-.26),(-.27,.26)]]
 x0,x1,y0,y1=box;b=[(x0,y0),(x1,y0),(x1,y1),(x0,y1)];axes=[(1,0),(0,1),(c,s),(-s,c)]
 overlaps=[]
 for u,v in axes:
  aa=[px*u+py*v for px,py in a];bb=[px*u+py*v for px,py in b];overlaps.append(min(max(aa),max(bb))-max(min(aa),min(bb)))
 if min(overlaps)>=0:return -min(overlaps)
 return min([segment_distance(p,b[i],b[(i+1)%4]) for p in a for i in range(4)]+[segment_distance(p,a[i],a[(i+1)%4]) for p in b for i in range(4)])

def main():
 root=Path(sys.argv[1]);report=json.loads((root/'report.json').read_text());samples=json.loads((root/'robot_samples.json').read_text())
 boxes,_=geometry();obstacles=list(boxes.values())
 for folder in ['20261031_seed31031','20261031_balcony_center','20261031_ptn_co_dien_tu_block']:
  for o in json.loads((ROOT/'outputs/manual_static_random'/folder/'scenario.json').read_text())['obstacles']:
   sx,sy,_=o['size'];obstacles.append([o['x']-sx/2,o['x']+sx/2,o['y']-sy/2,o['y']+sy/2])
 result=[]
 for goal in report['goals']:
  rows=[r for r in samples if r['test_id']==goal['test_id']];active=[r for r in rows if math.hypot(r['x']-goal['target_x_cm']/100,r['y']-goal['target_y_cm']/100)>.6]
  speeds=[r['speed_mps'] for r in active];moving=[v for v in speeds if v>.03]
  stopped=sum(min(.2,b['sim_s']-a['sim_s']) for a,b in zip(active,active[1:]) if a['speed_mps']<.03 and b['sim_s']>a['sim_s'])
  # Endpoint mean-speed changes: measures smoothness at sample stamps,
  # excluding duplicates/stale/nonpositive intervals.
  accels=[(b['speed_mps']-a['speed_mps'])/(b['sim_s']-a['sim_s']) for a,b in zip(active,active[1:]) if .02<b['sim_s']-a['sim_s']<.2]
  minimum=min((clearance(r,box) for r in rows[::2] for box in obstacles),default=None)
  entry={'destination_id':goal['destination_id'],'duration_sim_s':goal['measured_sim_s']-goal['started_sim_s'],'travel_m':sum(math.hypot(b['x']-a['x'],b['y']-a['y']) for a,b in zip(rows,rows[1:])),'stopped_far_from_goal_sim_s':stopped,'moving_mean_speed_mps':sum(moving)/len(moving) if moving else 0,'max_speed_mps':max(speeds,default=0),'min_static_wall_footprint_gap_m':minimum,'recoveries':goal['recoveries'],'dx_cm':goal['dx_cm'],'dy_cm':goal['dy_cm'],'yaw_error_deg':goal['yaw_error_deg'],'max_abs_accel_mps2':max(map(abs,accels),default=0)};result.append(entry)
 (root/'motion_metrics.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
