import pathlib,gzip,json,math,runpy,copy,bisect,hashlib
out=pathlib.Path(__file__).resolve().parent;select=runpy.run_path(str(out/'static_early_retained_candidate.py'))['body_tracks'];frames=json.load(gzip.open(out/'static_box_raw_frames.json.gz','rt'));globalraw=json.loads((out/'static_box_raw_global_timing.json').read_text());margin=.4+math.hypot(.27,.26)+.5*math.hypot(.05,.05)
rows=[];maxextra=total=0;bad=[]
for f in frames:
 tracks=[{**q,'points':q['history']} for q in f['tracks']];t=f['sim_s'];bx,by=f['robot_odom'];before=copy.deepcopy(tracks);chosen=select(tracks,t,bx,by)[:40];old=[q for q in tracks if q.get('was_moving',False)][:40];assert all(any(q is c for c in chosen) for q in old);assert tracks==before
 early=[q for q in chosen if not q.get('was_moving',False)];total+=len(early);maxextra=max(maxextra,len(early));detail=[]
 for q in early:
  age=t-q['last_center'];dist=math.hypot(q['x']-bx,q['y']-by);assert 0<=age<.4 and len(q['points'])>=3 and dist>margin and math.isfinite(q['x']) and math.isfinite(q['y']);detail.append({'born':q['born'],'last_center':q['last_center'],'age':age,'distance_to_robot':dist,'position':[q['x'],q['y']],'world':q['world']})
 rows.append({'sim_s':t,'old_count':len(old),'candidate_count':len(chosen),'early_count':len(early),'early':detail})
assert len(rows)==1955
by={round(f['sim_s'],6):f for f in rows};times=[f['sim_s'] for f in rows];timing=[]
for g in globalraw['rows']:
 t=g['global_header'];header=rows[bisect.bisect_right(times,t)-1];receipt=by[round(g['latest_candidate_by_body_bag_order']['stamp'],6)]
 def join(f):
  age=t-f['sim_s'];return {'scan_stamp':f['sim_s'],'candidate_count':f['candidate_count'],'early_count':f['early_count'],'age_at_header':age,'ttl_valid':-.1<=age<.6,'early_available':f['early_count']>0 and -.1<=age<.6}
 timing.append({'global_header':t,'bag_record_ns':g['bag_record_ns'],'recorded_clock':g['clock_at_record'],'header_order':join(header),'bag_body_order':join(receipt)})
pre=[x for x in timing if 291<=x['global_header']<293.7];timing_pass=len(pre)==2 and all(x['header_order']['early_available'] and x['bag_body_order']['early_available'] for x in pre);empty290=next(x for x in timing if x['global_header']==290.843);assert not empty290['header_order']['early_available'] and not empty290['bag_body_order']['early_available']
report={'candidate_sha256':hashlib.sha256((out/'static_early_retained_candidate.py').read_bytes()).hexdigest(),'margin_exact':margin,'frames':len(rows),'total_extra_early_cell_samples':total,'frames_with_early':sum(f['early_count']>0 for f in rows),'maximum_early_per_frame':maxextra,'max_over_two':maxextra>2,'old_body_loss':0,'nonfinite_early':0,'age_outside_existing_retention':0,'cv_ast':'checked by static_early_retained_check.py','timing_gate_pass':timing_pass,'decision':'STOP: no product trial; keep exact thresholds' if not timing_pass else 'timing gate PASS; other approvals still needed','timing':timing,'per_frame':rows}
(out/'static_early_retained_replay.json').write_text(json.dumps(report,indent=2));(out/'static_early_retained_timing.json').write_text(json.dumps({k:v for k,v in report.items() if k not in ['per_frame']},indent=2));print(json.dumps({k:v for k,v in report.items() if k not in ['per_frame']},indent=2))
