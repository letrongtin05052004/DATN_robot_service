import ast,math,pathlib,runpy,copy
out=pathlib.Path(__file__).resolve().parent
p=out/'static_early_retained_candidate.py';fn=runpy.run_path(str(p))['body_tracks']
def track(**kw):return dict(x=2.,y=0.,last_center=0.,points=[0]*3,**kw)
for age,expected in [(-.01,False),(.3999,True),(.4,False)]:
 q=track();assert bool(fn([q],age,0.,0.))==expected,(age,expected)
for dist,expected in [(.8101,False),(.8102,True),(.4+math.hypot(.27,.26)+.5*math.hypot(.05,.05),False)]:
 q=track();q['x']=dist;assert bool(fn([q],0.,0.,0.))==expected
for bad in [float('nan'),float('inf'),-float('inf')]:
 for field in ['x','y','last_center']:
  q=track();q[field]=bad;assert not fn([q],0.,0.,0.)
q=track();q['points']=[0]*2;assert not fn([q],0.,0.,0.)
q=track();del q['last_center'];assert not fn([q],0.,0.,0.)
q=track();assert fn([q],0.,0.,0.) and not fn([q],0.,1.3,0.),'must use publication-time robot position'
clutter=[track() for i in range(45)];human={'was_moving':True,'x':.1,'y':.1};before=copy.deepcopy(clutter+[human]);chosen=fn(clutter+[human],0.,0.,0.);assert chosen[0] is human and human in chosen[:40];assert before==clutter+[human]
c=ast.parse(p.read_text());b=ast.parse(pathlib.Path('scripts/dynamic_speed_guard.py').read_text());c.body=[n for n in c.body if not isinstance(n,ast.FunctionDef) or n.name!='body_tracks'];changed=0
for n in ast.walk(c):
 if isinstance(n,ast.For) and isinstance(n.iter,ast.Call) and isinstance(n.iter.func,ast.Name) and n.iter.func.id=='body_tracks':
  n.iter=ast.parse('tracker.tracks',mode='eval').body;n.body=[ast.If(test=ast.parse("track.get('was_moving',False)",mode='eval').body,body=n.body,orelse=[])];changed+=1
assert changed==1
assert ast.dump(c,include_attributes=False)==ast.dump(b,include_attributes=False),'CV/Tracker/latch/forecast/TTL/topic source AST changed'
# Actual Tracker unmatched non-latched retention has no synthetic history append.
Tracker=runpy.run_path('scripts/dynamic_speed_guard.py')['Tracker'];tr=Tracker();tr.update(0.,[(2.,0.)]);q=tr.tracks[0];n=len(q['points']);tr.update(.3999,[]);assert len(tr.tracks)==1 and len(q['points'])==n and q['last']==q['last_center']==0.;tr.update(.4,[]);assert not tr.tracks
print('PASS actual helper boundaries, nonfinite, history, robot pose, priority/cap, no mutation, AST one-loop substitution, exact Tracker retention')
