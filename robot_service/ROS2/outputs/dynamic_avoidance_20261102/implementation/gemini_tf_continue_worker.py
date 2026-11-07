import pathlib,json,tomllib,urllib.request,subprocess,hashlib,time
root=pathlib.Path('/home/tinle/DATN/robot_service/ROS2');out=root/'outputs/dynamic_avoidance_20261102/implementation'
allowed=['scripts/test_dynamic_navigation.py','tests/check_dynamic_scenarios.py'];seen={};checks=[];red=True
cfg=tomllib.loads((pathlib.Path.home()/'.codex/config.toml').read_text())['model_providers']['9router']
def spec(name,desc,props):return {'type':'function','function':{'name':name,'description':desc,'parameters':{'type':'object','properties':{x:{'type':'string'} for x in props},'required':props,'additionalProperties':False}}}
specs=[spec('read_file','Read owned file before edit',['path']),spec('replace_text','Replace exactly one literal text in already-read owned file; preserve other edits',['path','old','new']),spec('run_check','Run Python regression suite; no arguments',[]),spec('write_report','Write final implementation and validation report',['content'])]
def execute(name,a):
 global red
 if name=='read_file':
  p=a['path'];assert p in allowed;f=root/p;seen[p]=hashlib.sha256(f.read_bytes()).hexdigest();return {'text':f.read_text()[f.read_text().find('    def sample(self):'):f.read_text().find('    def save(self,root):')] if p.startswith('scripts/') else f.read_text()[f.read_text().find('class AuditSynchronization'):]}
 if name=='replace_text':
  p=a['path'];assert p in allowed;f=root/p;assert seen.get(p)==hashlib.sha256(f.read_bytes()).hexdigest(),'Read current file before edit'
  assert red or p.startswith('tests/'),'Write failing regression and run it before production edit'
  s=f.read_text();assert a['old'] and s.count(a['old'])==1,'old must match once'
  f.write_text(s.replace(a['old'],a['new'],1));seen[p]=hashlib.sha256(f.read_bytes()).hexdigest();return {'updated':p}
 if name=='run_check':
  q=subprocess.run(['bash','-lc','source /opt/ros/jazzy/setup.bash\nsource install/setup.bash\npython3 tests/check_dynamic_scenarios.py'],cwd=root,text=True,capture_output=True,timeout=90)
  d={'exit':q.returncode,'output':(q.stdout+q.stderr)[-14000:]};checks.append(d)
  if q.returncode and ('FAIL' in d['output'] or 'Error' in d['output']):red=True
  (out/'gemini_tf_continue_checks.json').write_text(json.dumps(checks,indent=2));return d
 if name=='write_report':(out/'gemini_tf_continue_sync.md').write_text(a['content']);return {'written':True}
 raise ValueError(name)
prompt='''You are Gemini 3.8 Flash High implementer, replacing DeepSeek at user request. Execute task with supplied tools now. Own only scripts/test_dynamic_navigation.py and tests/check_dynamic_scenarios.py. Other people share workspace; preserve existing edits. No sim/goals/cmd_vel/Git/new dependencies. Approved ROS2 task implementation, no further design approval needed.
Bug proven in frame25: Audit.sample chooses newest proxy<=current robot and sets last_sample before exact timestamp TF lookup. EKF TF lags .05-.10 simulation seconds, 191/693 rows have map_pose=None -> path metrics rightly FAIL data. Fix synchronization, not thresholds: defer oldest pending unconsumed proxy until matching-time TF is ready. Bound wait by .20 simulation seconds (existing coverage limit); if still unavailable, record explicit missing map_pose to FAIL audit. Never latest-TF fallback, never invent pose, never silently discard missing row to PASS. Keep .20 coverage/.30 stale, speed/proactive gates, world physical fields, map-path conversion, removal lock. Buffer robot_history40 and proxy_history10 already exist. Do not consume last_sample before successful append/timeout decision; ROS executor must not block waiting TF. rclpy imported local in sample currently. Use can_transform or lookup nonblocking, hold pending until exact TF; timestamped transform cache lookup tested.
TDD: actual Audit.sample fakeTF with pending unavailable then exactTF ready (record once correct stamp), persistentmissing -> explicit None and FAIL, late/removal append guard preserved. Tests should call method, not mirror/source-string only. Fake rclpy in sys.modules allowed for no ROS core test. Existing117checks remain. First write tests then run_check RED, then minimum production edit and GREEN. No broad helper/framework. Batch reads/edits. Tools are callable. Finish report only once checks pass. If first test ImportError missing API, that's acceptable but prefer behavior RED for existingmethod. At most20 turns. Read both files first.'''
messages=[{'role':'system','content':prompt},{'role':'user','content':'CONTINUE: your prior run added AuditSynchronization tests, 120 tests now have 2 expected behavior failures. RED gate already met. Read sample method, apply production synchronization now. Persistentmissing fixture also has invalid .26s robot bracket: preserve original historical 1.0,1.1 samples while current snapshot1.26 to test timeout; fix that fixture if necessary. Handle oldest proxy older than available robot bracket without head-of-line deadlock; missing coverage must still FAIL. Do not stop at RED, finish GREEN and report. Empty reply is not completion.'}];records=[]
for turn in range(20):
 body={'model':'ag/gemini-3.8-flash-high','messages':messages,'tools':specs,'tool_choice':'auto','reasoning_effort':'high','max_tokens':7000,'stream':False}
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
 (out/'gemini_tf_continue_api.json').write_text(json.dumps(records,indent=2))
 if not calls:
  messages.append({'role':'user','content':'Continue. Task incomplete until source fix and GREEN tests. Use tools now.'})
  if turn>12:break
