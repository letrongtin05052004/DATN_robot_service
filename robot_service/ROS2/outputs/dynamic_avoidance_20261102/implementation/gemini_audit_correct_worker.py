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
  (out/'gemini_audit_correct_checks.json').write_text(json.dumps(checks,indent=2));return d
 if name=='write_report':(out/'gemini_audit_correct_sync.md').write_text(a['content']);return {'written':True}
 raise ValueError(name)
prompt="Gemini implementer, finish precise remaining audit issues. Own ONLY scripts/test_dynamic_navigation.py/tests/check_dynamic_scenarios.py; other people shareworkspace preserveedits, no subagents/Git/control/config/thresholdchanges. Prior128tests have3failures: historicalspeed,missingodom,wideodom. ROOT REVIEW: fake_audit preloads odom [1.0,1.1] with.5 so tests that appendcustomhistory mustCLEAR odom_history first; otherwise defaultvalidbracket makes wrong expected0. Fixfixtures exactly, notweakenassertions. Productionbug: sample overwrites r['sim_s']=proxytime BEFORE odomdeadline logic; age becomes0. Save current_sim before interpolation and use it for all age/deadlines; minimumchange. Remove .get('linear_speed',0.) fabrication, validatefinite/nonbool/nonnnegative odom speed beforeuse, no future-nearestfallback. Exact stamp requireactualequality to ns rounding, not arbitrary1e-4futuretolerance. Invalid speed must explicitNone+stickyfailure after .20 deadline.\nConcurrency/lifecycle rootreview: drain currently calls sample() frommainthread while ROStimeralsocalls sample, riskingduplicate rows/cursor. REMOVE direct samplecall fromdrain; backgroundexecutorowns sampling. Fake tests may patch time.sleep to drive sample on fakebackground/tick; don'taddrealtestthreads. drain .20 WALL cap incorrectlyshorterthan .20SIM whenRTF<1; use finite2s wallescape with unchanged .20simlimit. Do notholdlockwhilewait. Ackremovalclock MUST be ROSnodeclock at trueRPCack, capturedunderlockbefore drain, then mark_removed(ackstamp) after drain. Remove fabricatedcutoff0fallback; missingclock error rather thaninvent. ExistingRemovalAcknowledgementfakeclockprovided, adaptnewfixtures accordingly.\nStickyerrors scopedoutbound interval only: armingfailuresmustnotpoison acceptance; filter failures by outbound_start<=stamp<=finish/removalcutoff whenboundariesavailable, retainallerrorsinreportfortransparency. Missingcommands nofuturefallback alreadyremoved, preserve. Sourceclassattributesfixturefresh cases mayneed newfields, no semanticsfallback. Add focused regressions fordeadlineusingrealcurrentsim, invalidspeed, drainmainthreadnosamplecall/pausedclockbounded/removalrace and armingerrornotoutboundfail. Run fullsuiteGREEN then WRITE_REPORT and stop. TDD meaningfulnewtests first; sourcealreadyRED but don'tskip focusedregression. No newframework/deps. Avoidwholesaleclassrewrite. Rootfullcheck logfile outputs/.../audit_finish_root_check.log identifies3fails. Completeworknotjustack."
messages=[{'role':'system','content':prompt},{'role':'user','content':'Complete these exact remaining audit corrections now. First tests, then source, GREEN report.'}];records=[]
for turn in range(20):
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
 (out/'gemini_audit_correct_api.json').write_text(json.dumps(records,indent=2))
 if not calls:
  messages.append({'role':'user','content':'Task incomplete unless all requested fixes implemented and tests GREEN. Continue tools or write precise blocked report.'})
  if turn>17:break
