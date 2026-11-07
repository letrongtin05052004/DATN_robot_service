import pathlib,json,tomllib,urllib.request,subprocess,hashlib,time
root=pathlib.Path('/home/tinle/DATN/robot_service/ROS2');out=root/'outputs/dynamic_avoidance_20261102/implementation'
allowed=['src/adam_corridor_controller/src/predictive_critic.cpp','src/adam_corridor_controller/mppi_critics.xml','src/adam_bringup/config/nav2_iuh_centered.yaml','outputs/dynamic_avoidance_20261102/implementation/check_costdiag.py'];seen={};checks=[];red=True
cfg=tomllib.loads((pathlib.Path.home()/'.codex/config.toml').read_text())['model_providers']['9router']
def spec(name,desc,props):return {'type':'function','function':{'name':name,'description':desc,'parameters':{'type':'object','properties':{x:{'type':'string'} for x in props},'required':props,'additionalProperties':False}}}
specs=[spec('read_file','Read owned file before edit',['path']),spec('replace_text','Replace exactly one literal text in already-read owned file; preserve other edits',['path','old','new']),spec('run_check','Fixed runner: colcon build adam_corridor_controller + isolated176 colcon test89results. No discovery or custom command capability.',[]),spec('write_file','Write owned outputs-only runnable checker',['path','content']),spec('write_report','Write final implementation and validation report',['content'])]
def execute(name,a):
 global red
 if name=='read_file':
  p=a['path'];f=root/p
  assert f.resolve().is_relative_to(root) or str(f).startswith('/opt/ros/jazzy/include/'), 'Read only ROS2 workspace or installed ROS headers'
  if f.is_dir():return {'files':[str(x.relative_to(root)) for x in f.iterdir()]}
  if not f.exists():return {'error':'Missing path: '+p,'known_sources':['src/adam_corridor_controller/src/predictive_critic.cpp','src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp','src/adam_corridor_controller/CMakeLists.txt'],'note':'No need new helper or test for diagnostic-only append; existing build and89tests are runner'}
  seen[p]=hashlib.sha256(f.read_bytes()).hexdigest();return {'text':f.read_text()}
 if name=='write_file':
  p=a['path'];assert p=='outputs/dynamic_avoidance_20261102/implementation/check_costdiag.py';f=root/p;f.write_text(a['content']);seen[p]=hashlib.sha256(f.read_bytes()).hexdigest();return {'written':p}
 if name=='replace_text':
  p=a['path'];assert p in allowed;f=root/p;assert seen.get(p)==hashlib.sha256(f.read_bytes()).hexdigest(),'Read current file before edit'
  assert red,'Write failing regression and run it before production edit'
  s=f.read_text();assert a['old'] and s.count(a['old'])==1,'old must match once'
  f.write_text(s.replace(a['old'],a['new'],1));seen[p]=hashlib.sha256(f.read_bytes()).hexdigest();return {'updated':p}
 if name=='run_check':
  q=subprocess.run(['bash','-lc','source /opt/ros/jazzy/setup.bash\nsource install/setup.bash\nexport ROS_DOMAIN_ID=176\npython3 -m py_compile outputs/dynamic_avoidance_20261102/implementation/check_costdiag.py && python3 outputs/dynamic_avoidance_20261102/implementation/check_costdiag.py --self-check && colcon build --packages-select adam_corridor_controller --event-handlers console_direct+ > outputs/dynamic_avoidance_20261102/implementation/gemini_costdiag_build.log 2>&1 && colcon test --packages-select adam_corridor_controller --event-handlers console_direct+ && colcon test-result --test-result-base build/adam_corridor_controller --verbose'],cwd=root,text=True,capture_output=True,timeout=240)
  d={'exit':q.returncode,'output':(q.stdout+q.stderr)[:6000]+(q.stdout+q.stderr)[-6000:]};checks.append(d)
  if q.returncode and ('FAIL' in d['output'] or 'Error' in d['output']):red=True
  (out/'gemini_costdiag_checks.json').write_text(json.dumps(checks,indent=2));return d
 if name=='write_report':(out/'gemini_costdiag_sync.md').write_text(a['content']);return {'written':True}
 raise ValueError(name)
prompt="Gemini Implementer temporary nativeCostCritic diagnostic task. Read FIRST outputs/dynamic_avoidance_20261102/implementation/costdiag_brief.md, exact requirements. Other developers share workspace: preserve edits. Ownership ONLY predictive_critic.cpp appendtemporaryclass+include, mppi_critics.xml extraexport, nav2_iuh_centered.yaml alias, outputs/.../implementation/check_costdiag.py. No nativefork/newC++file/CMake/package.xml/agents/git/simactions. Originalcosteffective10params rootverified baseline batchdiag_active_controller.yaml. Existinglibraryalreadylinks libmppi_critics, no build discoveryneeded. Read existingcpp+xml+yaml then implement minimum. Keep alloriginalAdam score arithmetic/logic EXACT, parentnativeCostCritic::score exactlyonce sole cost/failwriter. Eachfailheader+details1Hz, useprotectednativepredicate, stridedsubset, boundedraster4poses32x32 rawcosts. Detailed authoritativebrief corrects Claude pseudocode timestamp/category/geometry. A mastercenter is NOT firstfootprintcollisioncell. No controlbehavior/safety/radius/weightchanges. One outputs-only check uses argparse selfcheck + liveparameter/log mode: run_check fixed build89tests + py_compilechecker; runtimechecker run later byroot afterrestart. Include small diagnosticparserfixtures meaningfulindex0time=dt,255unknownvs254lethal/OOM/incompleteclipped/histsubset; don'tcopydisconnectedscoring. No gianttestframework. run_check cannotcustomcmd/probe; don't probe baseline repeatedly. Expect <=12tools: briefread, sourcesread, replacefiles, writechecker, build, report. If stop afterunfinishededit don'tclaimdone. Native1.3.13sources outputs/.../implementation/mppi_1_3_13_source/cost_critic.cpp +controller.cpp available ifneeded. Report exact tests/evidence concise, notgiantdiff. Leave sim untouched. No StageB fix."
messages=[{'role':'system','content':prompt},{'role':'user','content':'Implement approved diagnostic-only StageA exactly, validate, report.'}];records=[]
for turn in range(20):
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
 (out/'gemini_costdiag_api.json').write_text(json.dumps(records,indent=2))
 if not calls:break
