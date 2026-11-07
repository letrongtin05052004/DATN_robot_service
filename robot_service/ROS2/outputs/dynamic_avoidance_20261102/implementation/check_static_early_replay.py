"""Replay actual body-selection helper over source-identical recorded tracker states."""
import pathlib,json,gzip,runpy,math
out=pathlib.Path(__file__).parent;select=runpy.run_path(str(out/'static_early_body_candidate.py'))['body_tracks'];frames=json.loads(gzip.open(out/'static_box_raw_frames.json.gz','rt').read());oldcmp=json.loads((out/'static_box_raw_early_comparison.json').read_text());extra=0;first=None
for f,expected in zip(frames,oldcmp['per_frame']):
 assert f['sim_s']==expected['sim_s']
 tracks=[{**q,'points':q['history']} for q in f['tracks']];t=f['sim_s'];bx,by=f['robot_odom'];chosen=select(tracks,t,bx,by)[:40];old=[q for q in tracks if q.get('was_moving',False)][:40]
 assert all(any(q is c for c in chosen) for q in old),'old body lost'
 assert len(chosen)==expected['candidate_count']
 for q in chosen:
  assert all(math.isfinite(q[k]) for k in ['x','y'])
  if not q.get('was_moving',False):
   assert q['last_center']==t and len(q['points'])>=3 and math.hypot(q['x']-bx,q['y']-by)>.4+math.hypot(.27,.26)
   extra+=1
   if first is None:first=t
assert len(frames)==len(oldcmp['per_frame'])==1955 and extra==7
report={'pass':True,'frames':len(frames),'extra_early_cells':extra,'first_extra':first,'old_body_loss':0,'cv_proof':'whole source AST unchanged except body helper/call, checked separately','limits':'Early coverage is intermittent; no counterfactual costmap/planner safety or speed claim.'};(out/'static_early_actual_replay.json').write_text(json.dumps(report,indent=2));print(report)
