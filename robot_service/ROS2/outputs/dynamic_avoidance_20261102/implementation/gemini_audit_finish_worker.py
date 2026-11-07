import pathlib,json,tomllib,urllib.request,subprocess,hashlib,time
root=pathlib.Path('/home/tinle/DATN/robot_service/ROS2');out=root/'outputs/dynamic_avoidance_20261102/implementation'
allowed=['scripts/test_dynamic_navigation.py','tests/check_dynamic_scenarios.py'];seen={};checks=[];red=True
cfg=tomllib.loads((pathlib.Path.home()/'.codex/config.toml').read_text())['model_providers']['9router']
def spec(name,desc,props):return {'type':'function','function':{'name':name,'description':desc,'parameters':{'type':'object','properties':{x:{'type':'string'} for x in props},'required':props,'additionalProperties':False}}}
specs=[spec('read_file','Read owned file before edit',['path']),spec('replace_text','Replace exactly one literal text in already-read owned file; preserve other edits',['path','old','new']),spec('run_check','Run Python regression suite; no arguments',[]),spec('write_report','Write final implementation and validation report',['content'])]
def execute(name,a):
 global red
 if name=='read_file':
  p=a['path'];assert p in allowed;f=root/p;seen[p]=hashlib.sha256(f.read_bytes()).hexdigest();return {'text':f.read_text()}
 if name=='replace_text':
  p=a['path'];assert p in allowed;f=root/p;assert seen.get(p)==hashlib.sha256(f.read_bytes()).hexdigest(),'Read current file before edit'
  assert red or p.startswith('tests/'),'Write failing regression and run it before production edit'
  s=f.read_text();assert a['old'] and s.count(a['old'])==1,'old must match once'
  f.write_text(s.replace(a['old'],a['new'],1));seen[p]=hashlib.sha256(f.read_bytes()).hexdigest();return {'updated':p}
 if name=='run_check':
  q=subprocess.run(['bash','-lc','source /opt/ros/jazzy/setup.bash\nsource install/setup.bash\npython3 tests/check_dynamic_scenarios.py'],cwd=root,text=True,capture_output=True,timeout=90)
  d={'exit':q.returncode,'output':(q.stdout+q.stderr)[:3500]+'\n...\n'+(q.stdout+q.stderr)[-2000:]};checks.append(d)
  if q.returncode and ('FAIL' in d['output'] or 'Error' in d['output']):red=True
  (out/'gemini_audit_finish_checks.json').write_text(json.dumps(checks,indent=2));return d
 if name=='write_report':(out/'gemini_audit_finish_sync.md').write_text(a['content']);return {'written':True}
 raise ValueError(name)
prompt='Gemini implementer: finish audit repair, previous worker hit20turn cap midtask. Own ONLY scripts/test_dynamic_navigation.py and tests/check_dynamic_scenarios.py. Other people share workspace, preserve edits. No robot control/config/Git/subagents. Read FULL owned files once then minimum fixes. Required remaining issues currentcode: (1) speed nearest-odom fallback can select future measurement; current b.odom_sample fallback without stamp must be removed. Use finite exact-stamped speed or interpolation of bracketing stamped history with0<bracket<=.15; no fabricated default0 values. If no validhistorical bracket yet and proxyage<=.20 wait; afterdeadline explicitNone+sticky failure. (2) nav/final command fallback to self.commands latest walltime must be removed. Only stampedhistory at/before p withsim age<=.3, else None+relevant datafail for outbound (ensure no turn exemptionfromfuture). (3) source currently missing full bounded drain/save/removal+overflow protection despite sync_failures attr. Preserve oldest untilrecordedorstickyfail. cb detects pendingeviction before append; no silentdrop. Snapshot init/attachreset histories+sticky. Lifecycle save/removal: add small drain(cutoff) mainthread helper (notunderlock, nevercalledinside ROSexecutor); wait timerbackground until all queuedproxy stamps<=cutoff consumed, max.20sim elapsed and finitewall escape ifsimpaused; then stickyfail any outstanding. save calls before report using robot_finish cutoff. remove_proxy trueack first, freeze cutoffsim atack, drain pending samples<=cutoff then mark_removed underlock; preserve no appendafterremoved. Derive outbound phase by timestamp intervalalreadyadded. Pending arming samples beforeoutbound must notpoison outbound acceptance. (4) Historical visibility historiesalreadyadded must keep at/beforestamp. (5) Regressiontests are insufficient: first add actualmethod tests for historical speed.1 vs futurecurrent.6; old straightcommandvsfutureturn.2, onlyfuture shouldnotfill; oldest missing bracket withnewervalid; too-widebracket past.20; queuedoverflow; pendingtail save/removal; removal between lookupandappend. Need finite fakeclock fixtures, no sleepsuite. Keep all numerical safety/acceptance thresholds unchanged (.20 coverageactual/.30stale/.15bracket), no newdependency/framework. Actualtests notsource-string. TDD newbehaviorRED then minimal productionGREEN. run_check output headtailavailable. Do not stop at testsred; do not hide failure via compatibility fallback. Finish runcheckGREEN thenreport listing implementedtests and pendingissues honestly. Max24turns, avoid rereadloops. Read current beforeedit. Toolhash enforcesnooverwrite.'
messages=[{'role':'system','content':prompt},{'role':'user','content':'Complete these exact remaining audit corrections now. First tests, then source, GREEN report.'}];records=[]
for turn in range(24):
 body={'model':'ag/gemini-3.8-flash-high','messages':messages,'tools':specs,'tool_choice':'auto','reasoning_effort':'high','max_tokens':10000,'stream':False}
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
 (out/'gemini_audit_finish_api.json').write_text(json.dumps(records,indent=2))
 if not calls:
  messages.append({'role':'user','content':'Task incomplete unless all requested fixes implemented and tests GREEN. Continue tools or write precise blocked report.'})
  if turn>17:break
