"""Actual audit helpers: reject future commands, bad samples and coverage gaps."""
import importlib.util,pathlib,math
p=pathlib.Path(__file__).with_name('static_speed_runner.py');spec=importlib.util.spec_from_file_location('runner',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
h=[(9.9,.2,.1),(10.3,0.,.4)]
assert m.command_at(h,10.)==(9.9,.2,.1)
assert m.command_at(h,10.1) is None and m.command_at([],10.) is None
r={'sim_s':10.,'received':10.01,'frame':'odom','child':'base_footprint','vx':.5,'vy':0.}
assert m.odom_error(r,None) is None
for patch,previous in [({'frame':'map'},None),({'child':'laser'},None),({'sim_s':11.},None),({'vx':math.nan},None),({},10.),({},10.1)]:
 assert m.odom_error({**r,**patch},previous)
assert m.coverage_ok([1.15,1.30,1.45],{'start':1.,'end':1.6},[])
for times,bounds,errors in [([1.16,1.3],{'start':1.,'end':1.4},[]),([1.,1.16],{'start':1.,'end':1.16},[]),([1.,1.],{'start':1.,'end':1.},[]),([1.,.9],{'start':1.,'end':1.},[]),([1.,1.1],{'start':1.},[]),([1.,1.1],{'start':1.,'end':1.1},[{'error':'TF'}])]:
 assert not m.coverage_ok(times,bounds,errors)
print('PASS actual audit helper counterexamples')
# Execute actual finalization with an early output failure: raw survives and cleanup runs.
import ast,tempfile,types,json
src=ast.parse(p.read_text());main=next(n for n in src.body if isinstance(n,ast.FunctionDef) and n.name=='main');write=next(n for n in main.body if isinstance(n,ast.FunctionDef) and n.name=='write_speed');outer=next(n for n in main.body if isinstance(n,ast.Try) and n.finalbody)
class BrokenReport(dict):
 def __setitem__(self,key,value):
  if key=='last_phase':raise ValueError('injected derived output failure')
  super().__setitem__(key,value)
with tempfile.TemporaryDirectory() as tmp:
 target=pathlib.Path(tmp)/'result.json';called=[]
 ns={'args':types.SimpleNamespace(output=target),'json':json,'raw_odom':[{'proof':1}],'leg_times':{},'extraction_errors':{},'report':BrokenReport(),'phase':'test','save':lambda:None,'gz':types.SimpleNamespace(unsubscribe=lambda t:called.append('gz')),'topic':'test','node':types.SimpleNamespace(destroy_node=lambda:called.append('node')),'rclpy':types.SimpleNamespace(shutdown=lambda:called.append('ros'))}
 exec(compile(ast.fix_missing_locations(ast.Module(body=[write],type_ignores=[])),str(p),'exec'),ns)
 try:exec(compile(ast.fix_missing_locations(ast.Module(body=outer.finalbody,type_ignores=[])),str(p),'exec'),ns)
 except ValueError as e:assert str(e)=='injected derived output failure'
 else:raise AssertionError('failure path not exercised')
 dest=target.with_name('result_speed.json');saved=dest.read_text();assert json.loads(saved)['raw_odom']==[{'proof':1}] and called==['gz','node','ros']
 try:ns['write_speed']({'bad':object()})
 except TypeError:pass
 else:raise AssertionError('serialization failure missing')
 assert dest.read_text()==saved
print('PASS actual finalization failure preserves raw/atomic checkpoint and cleans all surfaces')
