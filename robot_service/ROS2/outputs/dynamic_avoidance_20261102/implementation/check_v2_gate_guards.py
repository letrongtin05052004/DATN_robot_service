"""Run actual evaluator AST blocks against missing evidence and slow sign flips."""
import ast,pathlib
p=pathlib.Path(__file__).with_name('check_leg_center_v2.py');tree=ast.parse(p.read_text())
def block(kind):
 hits=[n for n in ast.walk(tree) if isinstance(n,(ast.If,ast.For)) and any(isinstance(q,ast.Call) and isinstance(q.func,ast.Name) and q.func.id=='failure' and q.args and isinstance(q.args[0],ast.Constant) and q.args[0].value==kind for q in ast.walk(n))]
 assert hits,kind+' gate absent'
 if kind=='slow_sign_flip':hits=[n for n in hits if isinstance(n,ast.For)]
 return min(hits,key=lambda n:len(list(ast.walk(n))))
def run(kind,**args):
 found=[];ns={'failure':lambda *a:found.append(a),'t':1.,'counts':{'slow_sign_components':0},**args};exec(compile(ast.fix_missing_locations(ast.Module(body=[block(kind)],type_ignores=[])),str(p),'exec'),ns);return found
for tag,moving,crossing,expected in [('motion_opposing',0,0,True),('motion_opposing',1,0,False),('motion_crossing',0,1,True),('motion_crossing',1,0,True),('motion_crossing',1,1,False)]:
 assert bool(run('missing_motion_evidence',tag=tag,counts={'moving_frames':moving,'crossing_veto_frames':crossing}))==expected
# Small nonzero speeds deliberately below .18; test both components and signs.
for axis in [0,1]:
 for sign in [-1,1]:
  ov=[0.,0.];nv=[0.,0.];tv=[0.,0.];ov[axis]=sign*.02;tv[axis]=sign*.01;nv[axis]=-sign*.005
  args={'axis':axis,'oq':dict(zip(['vx','vy'],ov)),'nq':dict(zip(['vx','vy'],nv)),'v':tv}
  assert run('slow_sign_flip',**args)
  args['nq'][['vx','vy'][axis]]=0.;assert not run('slow_sign_flip',**args)
  args['nq'][['vx','vy'][axis]]=sign*.005;assert not run('slow_sign_flip',**args)
print('PASS: actual applicability/sign blocks; positive evidence, both signs/axes, zero/same-sign controls')
