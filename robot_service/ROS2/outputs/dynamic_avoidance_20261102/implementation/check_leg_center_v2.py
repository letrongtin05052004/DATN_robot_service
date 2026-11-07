#!/usr/bin/env python3
"""Pre-registered truth/observed-support gates; evaluation only, never product input."""
import pathlib,json,gzip,runpy,math,sys,statistics
root=pathlib.Path.cwd();out=root/'outputs/dynamic_avoidance_20261102/implementation';tag=sys.argv[1] if len(sys.argv)>1 else 'stopped_scan';fixture=json.loads(gzip.open(out/(tag+'_fixture.json.gz'),'rt').read());oldmod=runpy.run_path(str(root/'scripts/dynamic_speed_guard.py'));newmod=runpy.run_path(str(out/'leg_center_candidate.py'));old,new=oldmod['Tracker'](),newmod['Tracker']();rows=[];failures=[];counts={'coverage_frames':0,'raw_returns':0,'previously_covered_uncovered':0,'all_support_uncovered':0,'moving_frames':0,'confirmed_moving_frames':0,'crossing_veto_frames':0,'slow_sign_components':0,'primary_birth_differences':0,'primary_drops':0,'secondary_focus_frames':0,'retention_focus_frames':0};moving=[];confirmed=[]
def snap(q):return {k:q.get(k) for k in ['x','y','vx','vy','born','was_moving','raw']}
def failure(kind,t,detail):failures.append({'kind':kind,'sim_s':t,'detail':detail})
for f in fixture['frames']:
 t=f['sim_s'];points=[None if p is None else tuple(p) for p in f['points']];origin=tuple(f['origin']);centers=[tuple(p) for p in f['candidates']];support=[tuple(p) for p in f['retention_points']];meta={};groups=newmod['clusters'](points,origin,meta=meta)
 assert groups==oldmod['clusters'](points,origin),'metadata altered raw cluster list'
 old.update(t,centers,support,origin);new.update(t,centers,support,origin,meta=meta)
 for tracker in [old,new]:
  for q in tracker.tracks:
   if t-q['born']>.45 and .15<math.hypot(q['vx'],q['vy'])<1.2:q['was_moving']=True
 truth=f.get('truth')
 if not truth:continue
 c=truth['center'];v=truth['velocity'];present=truth['present'];oldbody=[(q['x'],q['y']) for q in old.tracks if q.get('was_moving',False)];newbody=[(q['x'],q['y']) for q in new.tracks if q.get('was_moving',False)]
 # Actual proxy collision cylinder radius .25 encloses leg visuals at LiDAR height.
 attributed=[p for p in support if math.dist(p,c)<=.25] if present else []
 lost=[];uncovered=[]
 if oldbody and attributed:
  counts['coverage_frames']+=1;counts['raw_returns']+=len(attributed)
  for p in attributed:
   oc=min(math.dist(p,q) for q in oldbody)<=.4;nc=any(math.dist(p,q)<=.4 for q in newbody)
   if not nc:uncovered.append(p)
   if oc and not nc:lost.append(p)
  counts['previously_covered_uncovered']+=len(lost);counts['all_support_uncovered']+=len(uncovered)
  if uncovered:failure('raw_support_uncovered',t,{'n':len(uncovered),'old_covered_n':len(lost),'points':uncovered[:5]})
 oq=min(old.tracks,key=lambda q:math.dist((q['x'],q['y']),c)) if old.tracks else None;nq=min(new.tracks,key=lambda q:math.dist((q['x'],q['y']),c)) if new.tracks else None
 if oq and math.dist((oq['x'],oq['y']),c)<=.4:
  if not nq or math.dist((nq['x'],nq['y']),c)>.4:counts['primary_drops']+=1;failure('primary_drop',t,{})
  elif oq['born']!=nq['born']:counts['primary_birth_differences']+=1;failure('primary_birth',t,{'old':oq['born'],'new':nq['born']})
 if oq and nq and truth['speed']>.15:
  oe=math.dist((oq['vx'],oq['vy']),v);ne=math.dist((nq['vx'],nq['vy']),v);item={'sim_s':t,'old_error':oe,'new_error':ne,'old_v':[oq['vx'],oq['vy']],'new_v':[nq['vx'],nq['vy']],'truth_v':v};moving.append(item);counts['moving_frames']+=1
  if t-oq['born']>=.45 and t-nq['born']>=.45:confirmed.append(item);counts['confirmed_moving_frames']+=1
  if ne>oe+.05:failure('moving_velocity_error',t,item)
 if oq and nq:
  for axis,key in enumerate(['vx','vy']):
   if oq[key]*v[axis]>0:
    counts['slow_sign_components']+=1
    if nq[key]*v[axis]<0:failure('slow_sign_flip',t,{'axis':axis,'old':oq[key],'new':nq[key],'truth':v[axis]})
 if oq and nq and abs(oq['vy'])>.18 and abs(v[1])>.18:
  counts['crossing_veto_frames']+=1
  if abs(nq['vy'])<=.18 or nq['vy']*v[1]<=0:failure('crossing_veto',t,{'old':oq['vy'],'new':nq['vy'],'truth':v[1]})
 focus=''
 if tag=='stopped_scan' and 410.0-1e-6<=t<=410.4+1e-6:
  counts['secondary_focus_frames']+=1;focus='secondary'
  if not attributed or not oldbody:failure('secondary_support_unavailable',t,{})
 if tag=='stopped_scan' and any(abs(t-x)<1e-6 for x in [417.3,417.4]):
  counts['retention_focus_frames']+=1;focus='retention'
  if not present or not any(math.dist(q,c)<=.4 for q in newbody):failure('retention_truth',t,{'present':present,'center':c,'newbody':newbody})
 rows.append({'sim_s':t,'truth':truth,'old_tracks':[snap(q) for q in old.tracks],'new_tracks':[snap(q) for q in new.tracks],'old_body':oldbody,'new_body':newbody,'attributed_returns':len(attributed),'uncovered_returns':len(uncovered),'previously_covered_lost':len(lost),'focus':focus})
if (tag in ['motion_opposing','motion_crossing'] and not counts['moving_frames']) or (tag=='motion_crossing' and not counts['crossing_veto_frames']):failure('missing_motion_evidence',0,counts)
if not counts['coverage_frames']:failure('missing_coverage_evidence',0,{})
if tag=='stopped_scan' and (counts['secondary_focus_frames']!=5 or counts['retention_focus_frames']!=2):failure('missing_focus_evidence',0,counts)
def stats(items):return {'n':len(items),'old_mean_error':statistics.mean(r['old_error'] for r in items) if items else None,'new_mean_error':statistics.mean(r['new_error'] for r in items) if items else None,'max_new_minus_old':max((r['new_error']-r['old_error'] for r in items),default=None)}
report={'pass':not failures,'counts':counts,'failure_count':len(failures),'failures':failures,'moving':stats(moving),'confirmed_moving':stats(confirmed),'fixture_limits':fixture['report'],'candidate_scope':'offline only; same-bag gates learned after v1 FAIL, second moving+crossing recording still required','rows':rows};(out/(tag+'_leg_v2.json')).write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k!='rows'},indent=2));raise SystemExit(0 if report['pass'] else 1)
