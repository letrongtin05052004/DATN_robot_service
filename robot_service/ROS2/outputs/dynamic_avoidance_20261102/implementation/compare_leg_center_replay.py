import pathlib,json,gzip,runpy,math,statistics
root=pathlib.Path.cwd();out=root/'outputs/dynamic_avoidance_20261102/implementation';baseline=runpy.run_path(str(root/'scripts/dynamic_speed_guard.py'));candidate=runpy.run_path(str(out/'leg_center_candidate.py'));old,new=baseline['Tracker'](),candidate['Tracker']();fixture=json.loads(gzip.open(out/'stopped_scan_fixture.json.gz','rt').read());rows=[]
for f in fixture['frames']:
 t=f['sim_s'];points=[None if p is None else tuple(p) for p in f['points']];origin=tuple(f['origin']);meta={};groups=candidate['clusters'](points,origin,meta=meta);assert groups==baseline['clusters'](points,origin),'metadata changed centers'
 centers=[tuple(p) for p in f['candidates']];retention=[tuple(p) for p in f['retention_points']]
 old.update(t,centers,retention,origin);new.update(t,centers,retention,origin,meta=meta)
 for tracker in [old,new]:
  for q in tracker.tracks:
   if t-q['born']>.45 and .15<math.hypot(q['vx'],q['vy'])<1.2:q['was_moving']=True
 if not f['truth']:continue
 truth=f['truth'];cx,cy=truth['center'];record={'sim_s':t,'truth':truth,'old_count':len(old.tracks),'new_count':len(new.tracks)}
 for name,tracker in [('old',old),('new',new)]:
  if tracker.tracks:
   q=min(tracker.tracks,key=lambda q:math.hypot(q['x']-cx,q['y']-cy))
   record[name]={'center':[q['x'],q['y']],'v':[q['vx'],q['vy']],'speed':math.hypot(q['vx'],q['vy']),'born':q['born'],'error':math.hypot(q['x']-cx,q['y']-cy),'raw':q.get('raw'),'confirmed':q.get('was_moving',False)}
 if 'old' in record and 'new' in record:
  record['velocity_delta']=math.dist(record['old']['v'],record['new']['v']);record['born_equal']=record['old']['born']==record['new']['born']
 rows.append(record)
def stats(values):return {'n':len(values),'mean':statistics.mean(values) if values else None,'max':max(values) if values else None}
matched=[r for r in rows if 'velocity_delta' in r];stopped=[r for r in matched if r['truth']['speed']<1e-6 and 410<=r['sim_s']<=417];moving=[r for r in matched if r['truth']['speed']>.15]
summary={'source_fixture':fixture['report'],'row_count':len(rows),'track_count_differences':sum(r['old_count']!=r['new_count'] for r in rows),'born_differences':sum(not r['born_equal'] for r in matched),'velocity_delta':stats([r['velocity_delta'] for r in matched]),'moving_velocity_delta':stats([r['velocity_delta'] for r in moving]),'stopped':{name:{'center_error':stats([r[name]['error'] for r in stopped]),'false_speed':stats([r[name]['speed'] for r in stopped])} for name in ['old','new']},'moving':{name:{'speed_error':stats([abs(r[name]['speed']-r['truth']['speed']) for r in moving]),'center_error':stats([r[name]['error'] for r in moving])} for name in ['old','new']},'old_new_birth_count_gate':all(r['old_count']==r['new_count'] for r in rows) and all(r['born_equal'] for r in matched),'principal_moving_delta_le_005_gate':all(r['velocity_delta']<=.05 for r in moving),'limits':'Sim truth via exact odom-base TF plus bounded <=.20s synchronized audit world pose/proxy interpolation; discrete replay only, transport loss retained.'}
(out/'leg_center_replay_comparison.json').write_text(json.dumps({'summary':summary,'rows':rows},indent=2));print(json.dumps(summary,indent=2))
