import ast, math, runpy
from pathlib import Path

cand_path = str(Path(__file__).with_name('static_early_body_candidate.py'))
mod = runpy.run_path(cand_path)
fn = mod['body_tracks']

l1 = {'x': 0.1, 'y': 0.1, 'was_moving': True, 'id': 1}
l2 = {'x': 5.0, 'y': 5.0, 'was_moving': True, 'id': 2}
clutter = [{'x': 10., 'y': 10., 'last_center': 1, 'points': [0]*3} for _ in range(45)]
res = fn([l1, l2] + clutter, 1, 0., 0.)
assert res[:2] == [l1, l2] and l1 in res[:40]

res_prio = fn(clutter + [l1], 1, 0., 0.)
assert res_prio[0] == l1 and l1 in res_prio[:40]

near_u = {'x': 0.1, 'y': 0.1, 'last_center': 1, 'points': [0]*3}
far3 = {'x': 5., 'y': 5., 'last_center': 1, 'points': [0]*3}
stale = {'x': 5., 'y': 5., 'last_center': 0, 'points': [0]*3}
few = {'x': 5., 'y': 5., 'last_center': 1, 'points': [0]*2}
nan_t = {'x': float('nan'), 'y': 5., 'last_center': 1, 'points': [0]*3}
out = fn([near_u, far3, stale, few, nan_t], 1, 0., 0.)
assert out == [far3]

# Whole source AST must match after removing helper and restoring only body loop.
c_tree=ast.parse(Path(cand_path).read_text())
p_tree=ast.parse(Path('scripts/dynamic_speed_guard.py').read_text())
c_tree.body=[n for n in c_tree.body if not isinstance(n,ast.FunctionDef) or n.name!='body_tracks']
changed=0
for n in ast.walk(c_tree):
 if isinstance(n,ast.For) and isinstance(n.iter,ast.Call) and isinstance(n.iter.func,ast.Name) and n.iter.func.id=='body_tracks':
  n.iter=ast.parse('tracker.tracks',mode='eval').body
  n.body=[ast.If(test=ast.parse("track.get('was_moving',False)",mode='eval').body,body=n.body,orelse=[])]
  changed+=1
assert changed==1
assert ast.dump(c_tree,include_attributes=False)==ast.dump(p_tree,include_attributes=False)
margin=.4+math.hypot(.27,.26)
for x,expected in [(.76,False),(margin,False),(.78,True),(float('inf'),False)]:
 tr={'x':x,'y':0.,'last_center':1,'points':[0]*3}
 assert bool(fn([tr],1,0.,0.))==expected
print('PASS priority/cap/freshness/association/finite/exact-footprint margin; whole unchanged CV source AST')
