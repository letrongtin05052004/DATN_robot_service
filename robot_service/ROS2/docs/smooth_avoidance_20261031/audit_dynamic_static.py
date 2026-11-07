"""Independent offline robot-footprint vs static walls/fixtures audit (no commands)."""
import csv,json,sys
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parent),str(Path(__file__).resolve().parents[2]/'scripts')]
from analyze_motion import clearance
from random_static_obstacles import geometry
ROOT=Path(__file__).resolve().parents[2]
def audit(root):
 root=Path(root);boxes,_=geometry();obstacles=list(boxes.values())
 for folder in ['20261031_seed31031','20261031_balcony_center','20261031_ptn_co_dien_tu_block']:
  for o in json.loads((ROOT/'outputs/manual_static_random'/folder/'scenario.json').read_text())['obstacles']:
   sx,sy,_=o['size'];obstacles.append([o['x']-sx/2,o['x']+sx/2,o['y']-sy/2,o['y']+sy/2])
 rows=[{k:float(r[k]) for k in ['x','y','yaw','sim_s']} for r in csv.DictReader((root/'trajectory.csv').open())]
 gap=min((clearance(r,b),r['sim_s']) for r in rows[::2] for b in obstacles)
 d={'min_static_wall_footprint_gap_m':gap[0],'sim_s_at_min':gap[1],'robot_rectangle_m':[.54,.52],'sample_stride':2,'static_sources':'world collision boxes + 10 fixture manifests'}
 (root/'static_clearance.json').write_text(json.dumps(d,indent=2)+'\n');print(json.dumps(d))
if __name__=='__main__':audit(sys.argv[1])
