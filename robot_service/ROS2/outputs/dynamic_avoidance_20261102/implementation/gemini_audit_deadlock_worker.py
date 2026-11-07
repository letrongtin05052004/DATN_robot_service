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
  q=subprocess.run(['bash','-lc','source /opt/ros/jazzy/setup.bash\nsource install/setup.bash\npython3 tests/check_dynamic_scenarios.py'],cwd=root,text=True,capture_output=True,timeout=40)
  d={'exit':q.returncode,'output':(q.stdout+q.stderr)[:3500]+'\n...\n'+(q.stdout+q.stderr)[-2000:]};checks.append(d)
  if q.returncode and ('FAIL' in d['output'] or 'Error' in d['output']):red=True
  (out/'gemini_audit_deadlock_checks.json').write_text(json.dumps(checks,indent=2));return d
 if name=='write_report':(out/'gemini_audit_deadlock_sync.md').write_text(a['content']);return {'written':True}
 raise ValueError(name)
prompt="Gemini implementer urgent scoped repair; previous toolcalls failed because omitrequiredpath and literalbackslash-n oldtext. All replace_text args MUST include path,old,new andactualnewlines JSON. Ownonlyscripts/test_dynamic_navigation.py/tests/check_dynamic_scenarios.py. Sharedworkspacepreserveedits noGit/control/config/subagents. CurrentAudit patch DEADLOCK: _record_sync_failure acquires self.lock, callersalreadyholdnonreentrantLock. Fixminimumhelperexplicitcallerlock contract, removehelperinnerlock anddedent, allproductioncallsalreadylockedverify; directtestsinglethreadcallsokay. Or RLock inproductionAND allAuditfixturelocks, but shortestcorrectdiff preferred. run_check timeout40s, iffailreadHEAD errors, not endlesslyretrytimeout. Previoussuitenow133testnewlifecycle. NeedactualGREENbeforefinish. Keepall5lifecyclefindings testsandimplementation; don'tdeleteregressions. Actualsourcehelperpluswholeclassread. PossiblemissingfieldsAudit.__new__fixturemustinitializeproperlyinsteadprodcompatfallback. Ifmorebugsfound reportexactrepair no weakeningassertions. Toolarguments schema exact. Write_report onlyafterfullsuiteGREEN andreturndone. Max12turns; readonetime, editthenruncheck. No finalcompletionclaimunlesspasses."
messages=[{'role':'system','content':prompt},{'role':'user','content':'Complete these exact remaining audit corrections now. First tests, then source, GREEN report.'}];records=[]
for turn in range(12):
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
  print(json.dumps({'tool':c['function']['name'],'result':str(r)[:350]}),flush=True)
  messages.append({'role':'tool','tool_call_id':c['id'],'content':json.dumps(r)})
 (out/'gemini_audit_deadlock_api.json').write_text(json.dumps(records,indent=2))
 if not calls:
  messages.append({'role':'user','content':'Task incomplete unless all requested fixes implemented and tests GREEN. Continue tools or write precise blocked report.'})
  if turn>17:break
