from pathlib import Path
import sys,json
from concurrent.futures import ProcessPoolExecutor,as_completed
r=Path('/home/tinle/DATN/robot_service/ROS2');sys.path.insert(0,str(r/'scripts'))
from grand_tour_metrics import audit_grand_tour
w=r/'outputs/grand_tour_design/acceptance_20261105'
def audit(rd):
 rd=Path(rd);dest=w/'reaudit'/rd.parent.name/(rd.name+'.json');dest.parent.mkdir(parents=True,exist_ok=True)
 try:
  json.loads(dest.read_text());return str(rd)+' cached'
 except (OSError,ValueError):pass
 sc=json.loads((rd/'scenario.json').read_text());res=audit_grand_tour(rd,sc);dest.write_text(json.dumps(res,indent=2,allow_nan=False));return str(rd)+' complete'
if __name__=='__main__':
 rounds=[str(rd) for f in sorted(r.glob('outputs/grand_tour_acceptance_*')) for rd in sorted(f.glob('round_*')) if (rd/'scenario.json').exists()]
 with ProcessPoolExecutor(max_workers=4) as ex:
  for f in as_completed([ex.submit(audit,rd) for rd in rounds]):print(f.result(),flush=True)
