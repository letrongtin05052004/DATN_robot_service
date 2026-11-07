"""Outputs-only original cluster/Tracker trace using captured processed-frame fixture."""
import gzip, hashlib, inspect, json, math, runpy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent
source_path=ROOT/'scripts/dynamic_speed_guard.py'
src=source_path.read_text(); original=runpy.run_path(str(source_path))
# Diagnostic locals only: distinguish accepted generic arc from .22 proxy fallback.
replacements={
 'groups=[];legs=[];':'groups=TraceList();legs=[];',
 'accepted=None;concave=False':'accepted=None;concave=False;accepted_kind=None',
 'if not concave:accepted=(x,y)':"if not concave:accepted=(x,y);accepted_kind='body_arc'",
 'if max(abs(math.dist(p,center)-radius) for p in part)<.025:accepted=center':"if max(abs(math.dist(p,center)-radius) for p in part)<.025:accepted=center;accepted_kind='proxy_radius_fallback'",
}
traced=src
for before,after in replacements.items():
 assert traced.count(before)==1,before
 traced=traced.replace(before,after,1)
class TraceList(list):
 def __init__(self):super().__init__();self.events=[]
 def append(self,value):
  frame=inspect.currentframe().f_back;ctx=frame.f_locals
  statement=src.splitlines()[frame.f_lineno-1].strip()
  kind='pair' if 'groups.append(((a[0]' in statement else 'single_leg' if 'groups.append(a)' in statement else ctx['accepted_kind']
  legs=[ctx['a'],ctx['b']] if kind=='pair' else [ctx['a']] if kind=='single_leg' else []
  self.events.append(dict(center=value,kind=kind,legs=legs,line=frame.f_lineno,statement=statement))
  super().append(value)
ns={'__name__':'offline_trace','TraceList':TraceList};exec(compile(traced,'offline_trace.py','exec'),ns)
fixture=json.load(gzip.open(OUT/'motion_opposing_fixture.json.gz','rt'))
tracker=original['Tracker']();fidelity=[];trace=[];track_mismatches=[]
for f in fixture['frames']:
 t=f['sim_s'];centers=[tuple(p) for p in f['candidates']];origin=tuple(f['origin'])
 tracker.update(t,centers,[tuple(p) for p in f['retention_points']],origin)
 for q in tracker.tracks:
  if t-q['born']>.45 and .15<math.hypot(q['vx'],q['vy'])<1.2:q['was_moving']=True
 compact=[{k:q[k] for k in ['x','y','vx','vy','born']}|{'was_moving':q.get('was_moving',False)} for q in tracker.tracks]
 if compact!=f['baseline_tracks']:track_mismatches.append(t)
 bodies=[(q['x'],q['y']) for q in tracker.tracks if q.get('was_moving',False)]
 if f['published']:
  actual=[tuple(p) for p in f['published']]
  error=max([math.dist(a,b) for a,b in zip(actual,bodies)],default=0.) if len(actual)==len(bodies) else None
  fidelity.append(dict(sim_s=t,count_equal=len(actual)==len(bodies),max_error=error))
 if not 1911.8<=t<=1912.4:continue
 points=[None if p is None else tuple(p) for p in f['points']]
 groups=ns['clusters'](points,origin)
 assert groups==original['clusters'](points,origin),'diagnostic marker changed clusters'
 entries=[]
 for q in tracker.tracks:
  current=q['last_center']==t
  exact=[e for e in groups.events if e['center']==(q['x'],q['y'])] if current else []
  candidate=(q['x'],q['y']) in centers if current else False
  history=[p for p in q['points'] if t-p[0]<=1.]
  entries.append(dict(center=[q['x'],q['y']],published=(q['x'],q['y']) in bodies,born=q['born'],age=t-q['born'],last=q['last'],last_center=q['last_center'],was_moving=q.get('was_moving',False),velocity=[q['vx'],q['vy']],points=list(q['points']),ols_history=history,observation_status='exact_raw_candidate' if current and candidate and exact else 'no_exact_raw_retained' if not current else 'no_exact_raw',exact_raw_events=exact))
 trace.append(dict(sim_s=t,published=f['published'],truth=f['truth'],origin=origin,candidates=centers,raw_events=groups.events,tracks=entries))
summary=dict(frames=len(fixture['frames']),source_sha256=hashlib.sha256(src.encode()).hexdigest(),published_body_frames=len(fidelity),exact_published_frames=sum(r['count_equal'] and r['max_error']<1e-6 for r in fidelity),max_published_error=max(r['max_error'] for r in fidelity if r['max_error'] is not None),baseline_track_mismatch_frames=track_mismatches,trace_frames=len(trace),fixture_report=fixture['report'])
result=dict(summary=summary,fidelity=fidelity,frames=trace,limits='Captured processed-frame intersection only; fixture truth only; transport loss retained. Diagnostic source additions change locals/list subclass only. Exact branch attribution requires current last_center and identical raw center; retained states have no exact raw observation.')
(OUT/'motion_opposing_branch_trace.json').write_text(json.dumps(result,indent=2)+'\n')
assert summary['published_body_frames']==133 and summary['exact_published_frames']==133
assert not track_mismatches
print(json.dumps({k:v for k,v in summary.items() if k!='fixture_report'},indent=2))
for f in trace:
 print(f['sim_s'],[(q['center'],q['observation_status'],[e['kind'] for e in q['exact_raw_events']],q['velocity'],q['born']) for q in f['tracks']])
