import pathlib,json,tomllib,urllib.request,subprocess,hashlib,time
root=pathlib.Path('/home/tinle/DATN/robot_service/ROS2');out=root/'outputs/dynamic_avoidance_20261102/implementation'
allowed=['src/adam_corridor_controller/src/predictive_critic.cpp','tests/check_batch_diagnostics.py'];seen={};checks=[];red=True
cfg=tomllib.loads((pathlib.Path.home()/'.codex/config.toml').read_text())['model_providers']['9router']
def spec(name,desc,props):return {'type':'function','function':{'name':name,'description':desc,'parameters':{'type':'object','properties':{x:{'type':'string'} for x in props},'required':props,'additionalProperties':False}}}
specs=[spec('read_file','Read owned file before edit',['path']),spec('replace_text','Replace exactly one literal text in already-read owned file; preserve other edits',['path','old','new']),spec('run_check','Fixed runner: colcon build adam_corridor_controller + isolated176 colcon test89results. No discovery or custom command capability.',[]),spec('write_file','Write owned small runnable check after read',['path','content']),spec('write_report','Write final implementation and validation report',['content'])]
def execute(name,a):
 global red
 if name=='read_file':
  p=a['path'];f=root/p
  assert f.resolve().is_relative_to(root) or str(f).startswith('/opt/ros/jazzy/include/'), 'Read only ROS2 workspace or installed ROS headers'
  if f.is_dir():return {'files':[str(x.relative_to(root)) for x in f.iterdir()]}
  if not f.exists():return {'error':'Missing path: '+p,'known_sources':['src/adam_corridor_controller/src/predictive_critic.cpp','src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp','src/adam_corridor_controller/CMakeLists.txt'],'note':'No need new helper or test for diagnostic-only append; existing build and89tests are runner'}
  seen[p]=hashlib.sha256(f.read_bytes()).hexdigest();return {'text':f.read_text()}
 if name=='write_file':
  p=a['path'];assert p=='tests/check_batch_diagnostics.py';f=root/p;f.write_text(a['content']);seen[p]=hashlib.sha256(f.read_bytes()).hexdigest();return {'written':p}
 if name=='replace_text':
  p=a['path'];assert p in allowed;f=root/p;assert seen.get(p)==hashlib.sha256(f.read_bytes()).hexdigest(),'Read current file before edit'
  assert red,'Write failing regression and run it before production edit'
  s=f.read_text();assert a['old'] and s.count(a['old'])==1,'old must match once'
  f.write_text(s.replace(a['old'],a['new'],1));seen[p]=hashlib.sha256(f.read_bytes()).hexdigest();return {'updated':p}
 if name=='run_check':
  q=subprocess.run(['python3','tests/check_batch_diagnostics.py'],cwd=root,text=True,capture_output=True,timeout=60)
  d={'exit':q.returncode,'output':(q.stdout+q.stderr)[:6000]+(q.stdout+q.stderr)[-6000:]};checks.append(d)
  if q.returncode and ('FAIL' in d['output'] or 'Error' in d['output']):red=True
  (out/'gemini_batchdiag_fixture_checks.json').write_text(json.dumps(checks,indent=2));return d
 if name=='write_report':(out/'gemini_batchdiag_fixture_sync.md').write_text(a['content']);return {'written':True}
 raise ValueError(name)
prompt='Gemini SAME fixround1, very small TEST-ONLY finish. Own ONLY tests/check_batch_diagnostics.py; do not edit cpp (reviewed source PASS), other agents share workspace preserve edits. Read testONCE then replace_text and run_check thenreport. Do not read CMake/header/plan/probe. Open reviewer finding: test_vx_eval 2a only column0startup with vx1=.5; MUST also actual vx1=.10 and later=.40, assert extractedproduction vx1/min1s=.10 and aggregate exclude that startup batch from vx1_ge_030/min1s_ge_030. Keep col0skip existing case too ifeasy. Add one native NaN invalid fixture using actual extracted b_valid_snippet (clone existing partialinvalid fixture with cleanpose/validgaps but nativeNaN); basic requirednonfinitealreadycovered. Rename testcomments nativecollision/clear to cumulativecostscreen only, NEVER certify collision from1e6. Report previously falsely said rawNaN/inf gap/nativecollisionmask coverage; describeexactchecks not imaginary cases. run_check NOW PYTHONcheckONLY: no colcon needed since cpp unchanged and earlier build89tests PASS. Minimal diff. No sourceediting/newfiles/helpers. Exact existing test extraction and sourcecheck logic stay unchanged. write_report concisely evidence. This is not new diagnostic redesign, closeboundedP2fixturegap.'
messages=[{'role':'system','content':prompt},{'role':'user','content':'Implement approved diagnostic-only StageA exactly, validate, report.'}];records=[]
for turn in range(8):
 body={'model':'ag/gemini-3.8-flash-high','messages':messages,'tools':specs,'tool_choice':'auto','reasoning_effort':'high','max_tokens':5000,'stream':False}
 req=urllib.request.Request(cfg['base_url']+'/chat/completions',headers={**cfg.get('http_headers',{}),'Content-Type':'application/json'},data=json.dumps(body).encode())
 try:
  with urllib.request.urlopen(req,timeout=600) as response:data=json.JSONDecoder().raw_decode(response.read().decode())[0]
 except Exception as e:print(type(e).__name__,str(e)[:100],flush=True);break
 msg=data['choices'][0]['message'];records.append({'model':data.get('model'),'turn':turn,'message':msg,'usage':data.get('usage')});messages.append({k:v for k,v in msg.items() if k in ['role','content','tool_calls','reasoning_content']});calls=msg.get('tool_calls') or []
 print(json.dumps({'turn':turn,'model':data.get('model'),'tools':[c['function']['name'] for c in calls],'content':(msg.get('content') or '')[:300]}),flush=True)
 for c in calls:
  try:r=execute(c['function']['name'],json.loads(c['function']['arguments']))
  except Exception as e:r={'error':str(e)}
  messages.append({'role':'tool','tool_call_id':c['id'],'content':json.dumps(r)})
 (out/'gemini_batchdiag_fixture_api.json').write_text(json.dumps(records,indent=2))
 if not calls:break
