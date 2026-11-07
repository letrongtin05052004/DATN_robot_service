import csv,json,re,sys
from pathlib import Path
launch=Path(sys.argv[1]);case=Path(sys.argv[2]);out=Path(sys.argv[3])
rows=list(csv.DictReader((case/'trajectory.csv').open()))
for r in rows:
 for k in ['sim_s','speed_mps','clearance_m','nav_v','nav_w','final_v','final_w']:
  r[k]=float(r[k]) if r[k] else None
records=[];cur=None;pending_terms=None
for line in launch.read_text().splitlines():
 if 'ADAM terms ' in line:pending_terms=line.split('ADAM terms ')[1]
 if 'ADAM diag meta:' in line:
  m=re.search(r'now=([\d.]+)',line)
  if m:cur={'sim_s':float(m[1]),'meta':line.split('ADAM diag meta:')[1],'terms':pending_terms};records.append(cur)
 elif cur is not None and 'ADAM diag sampled_chosen:' in line:cur['sampled_chosen']=line.split('ADAM diag sampled_chosen:')[1]
 elif cur is not None and 'ADAM diag counts:' in line:
  cur['counts']={k:int(v) for k,v in re.findall(r'(batches|valid|invalid|vx1_ge_030|min1s_ge_030|min1s_cv_crit|min1s_held_crit|screened_cv|screened_held)=(\d+)',line)}
lo=min(r['sim_s'] for r in rows);hi=max(r['sim_s'] for r in rows)
filtered=[]
for d in records:
 if not lo<=d['sim_s']<=hi:continue
 r=min(rows,key=lambda r:abs(r['sim_s']-d['sim_s']))
 d['audit_delta_s']=r['sim_s']-d['sim_s'];d['audit']={k:r[k] for k in ['sim_s','phase','speed_mps','clearance_m','nav_v','nav_w','final_v','final_w']};filtered.append(d)
out.write_text(json.dumps(filtered,indent=2))
print('aligned',len(filtered),'sampled-only; native mask UNKNOWN')
for d in filtered:
 if d['audit']['phase']=='outbound':print(json.dumps(d))
