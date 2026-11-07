import ast,csv,json,math,re
from pathlib import Path
base=Path(__file__).resolve().parents[1]/'live';p=base/'opposing_lidar_final/opposing'
ns={'math':math};tree=ast.parse(Path('scripts/test_dynamic_navigation.py').read_text());names={'_path_projection','_path_ref','_straight_geometry','initial_map_path','path_frame_row'}
exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[]),'<audit geometry>','exec'),ns)
rows=[]
for r in csv.DictReader((p/'trajectory.csv').open()):
 for k,v in list(r.items()):
  if k=='map_pose':r[k]=ast.literal_eval(v)
  elif v not in ('','True','False'):
   try:r[k]=float(v)
   except ValueError:pass
 rows.append(r)
guard=json.loads((p/'speed_guard_states.json').read_text());plans=json.loads((p/'planned_paths.json').read_text());path=ns['initial_map_path'](plans)
def desc(r):
 m=ns['path_frame_row'](r,r['map_pose']);ref=ns['_path_ref'](path,m['x'],m['y']);geom=ns['_straight_geometry'](path,ref)
 y=r['y'];yaw=r['yaw'];half=.27*abs(math.sin(yaw))+.26*abs(math.cos(yaw))
 return {k:round(v,6) if isinstance(v,float) else v for k,v in dict(sim_s=r['sim_s'],x=r['x'],y=y,yaw=yaw,speed=r['speed_mps'],nav_v=r['nav_v'],nav_w=r['nav_w'],gap=r['clearance_m'],south_wall_gap=y-half-9.825,initial_path_dist=math.sqrt(ref[0]),initial_path_signed=ref[1],initial_heading_error=abs(math.remainder(m['yaw']-geom[1],2*math.pi)) if geom else None,initial_path_bend=geom[0] if geom else None).items()}
for t in [391.321,394.65,396.32,398,404,406,408,410,414,418]:print(desc(min(rows,key=lambda r:abs(r['sim_s']-t))))
print('INITIAL PATH',len(path),path[0],path[-1])
# Match logged odom robot positions to reconstructed historical odom positions.
for l in (base/'launch_lidar_bt_final.log').read_text().splitlines():
 if 'ADAM predict active' not in l or not any('['+str(k) in l for k in range(1793634724,1793634736)):continue
 q=re.search(r'robot=\(([-\d.]+),([-\d.]+)\)',l);x,y=map(float,q.groups())
 def err(r):
  g=min(guard,key=lambda g:abs(g['sim_s']-r['sim_s']));tx,ty,a=g['audit_map_from_odom'];mx,my,_=r['map_pose'];ox=math.cos(a)*(mx-tx)+math.sin(a)*(my-ty);oy=-math.sin(a)*(mx-tx)+math.cos(a)*(my-ty)
  return math.hypot(ox-x,oy-y)
 r=min(rows,key=err);print('LOGMATCH',l.split(']')[2],r['sim_s'],round(err(r),4))
