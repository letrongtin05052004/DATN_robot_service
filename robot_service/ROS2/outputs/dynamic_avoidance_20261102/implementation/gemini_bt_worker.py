import pathlib,json,tomllib,urllib.request,subprocess,hashlib,time
root=pathlib.Path('/home/tinle/DATN/robot_service/ROS2');out=root/'outputs/dynamic_avoidance_20261102/implementation'
allowed=['src/adam_bringup/launch/centered_navigation.launch.py'];seen={};checks=[];red=True
cfg=tomllib.loads((pathlib.Path.home()/'.codex/config.toml').read_text())['model_providers']['9router']
def spec(name,desc,props):return {'type':'function','function':{'name':name,'description':desc,'parameters':{'type':'object','properties':{x:{'type':'string'} for x in props},'required':props,'additionalProperties':False}}}
specs=[spec('read_file','Read owned file before edit',['path']),spec('replace_text','Replace exactly one literal text in already-read owned file; preserve other edits',['path','old','new']),spec('run_check','Run Python regression suite; no arguments',[]),spec('write_report','Write final implementation and validation report',['content'])]
def execute(name,a):
 global red
 if name=='read_file':
  p=a['path'];assert p in allowed;f=root/p;seen[p]=hashlib.sha256(f.read_bytes()).hexdigest();return {'text':f.read_text()}
 if name=='replace_text':
  p=a['path'];assert p in allowed;f=root/p;assert seen.get(p)==hashlib.sha256(f.read_bytes()).hexdigest(),'Read current file before edit'
  assert red,'Write failing regression and run it before production edit'
  s=f.read_text();assert a['old'] and s.count(a['old'])==1,'old must match once'
  f.write_text(s.replace(a['old'],a['new'],1));seen[p]=hashlib.sha256(f.read_bytes()).hexdigest();return {'updated':p}
 if name=='run_check':
  q=subprocess.run(['bash','-lc','source /opt/ros/jazzy/setup.bash\nsource install/setup.bash\npython3 -m py_compile src/adam_bringup/launch/centered_navigation.launch.py\npython3 tests/check_scaffold.py'],cwd=root,text=True,capture_output=True,timeout=60)
  d={'exit':q.returncode,'output':(q.stdout+q.stderr)[:6000]+(q.stdout+q.stderr)[-6000:]};checks.append(d)
  if q.returncode and ('FAIL' in d['output'] or 'Error' in d['output']):red=True
  (out/'gemini_bt_checks.json').write_text(json.dumps(checks,indent=2));return d
 if name=='write_report':(out/'gemini_bt_sync.md').write_text(a['content']);return {'written':True}
 raise ValueError(name)
prompt="Gemini implementer approved oneconfigurationfix. OwnONLY src/adam_bringup/launch/centered_navigation.launch.py. Otherpeople shareworkspacepreserveedits. NoGit/subagents/newXML/otherentrypointupdates. PrincipalClaudeapprovedexactdiffbelow, GPTreview staticruntimeproofexistingBTrecover2055Waitactions safegaps. Applyexactdiff in mapping_navigation INCLUDE, notlocalizationinclude. Importsalreadypresent. Thistrivialnativeconfigdoesnotneednewtests; run_checkcompile+scaffold, alsofunctionallyverifyJazzyRewrittenYaml substitution dottedkey insertsdefaultparameter existingtestavailable? Toolrunonlycompile/scaffold rootruntimewillvalidateparamafterrestart. Readfilethenreplaceonce. Finishreport. EXACTAPPROVAL:\n**Verdict: APPROVE narrow change**, conditional on live parameter readback after restart. Not acceptance of persistent-person, cancel/preemption, runtime-default, or dynamic-speed behavior. Those remain pending.\n\n## Diff (centered launch only)\n\n```python\n        IncludeLaunchDescription(PythonLaunchDescriptionSource(os.path.join(pkg,'launch','mapping_navigation.launch.py')),\n            launch_arguments={'params_file':RewrittenYaml(source_file=LaunchConfiguration('params_file'),\n                param_rewrites={'bt_navigator.ros__parameters.default_nav_to_pose_bt_xml':\n                    os.path.join(pkg,'config','nav_to_pose_stall_watchdog.xml')},\n                convert_types=True)}.items()),\n```\n\nImports already present. `pkg` comes from `get_package_share_directory`, so no workspace path is hardcoded. Dotted key is required: a leaf-only key is silently dropped because the parameter is absent from the YAML. `navigation.launch.py` and direct `mapping_navigation` callers stay on the stock tree; this scoping is intentional.\n\n## Review agrees on\n\n- Static evidence holds: COMPLETED both directions, clearance 15.58/13.21 cm, Home error 2.07 cm. Recovery from 205 took 5 Waits plus replan, with lethal body occupancy still present, so no semantic suppression was involved.\n- Retry math is correct: 60 is per-goal and does not reset on RUNNING. 15 s is total Wait time only, not a deadline.\n- No nesting, no new XML, no changes to CV/MPPI/Smac/CM/radii/sensing.\n\n## Material risks\n\n1. **Behavior change for empty-BT callers on centered stack.** They lose stock Nav2 recoveries (ClearCostmap, Spin, BackUp) and the stock `GoalUpdated`/`RemovePassedGoals` structure. Any FollowPath or ComputePath failure, not just 205, now retries up to 60×. This is intended, but it is a policy change. Release notes needed.\n2. **No goal deadline in BT.** A persistent blocker ends only after 60 recoveries plus planning and progress-checker time, which could be tens of seconds or more. Direct clients have no 20 s watchdog. Their action timeout or cancel is the only real bound. Must be verified in persistent-person test.\n3. **Preemption.** The new goal is picked up via `{goal}` at 2 Hz replan, but the retry budget carries over because preemption does not halt. Cancel and replace remain untested.\n4. **Safety while waiting.** Wait does not command zero velocity. The stop relies on FollowPath being halted by RecoveryNode. Confirm `/cmd_vel` stays at zero during the Wait cycles in the persistent-person run.\n5. **Unverified selection.** No live proof yet that bt_navigator loaded this XML. Required after restart:\n\n   ```\n   ros2 param get /bt_navigator default_nav_to_pose_bt_xml\n   ```\n\n   Expected value is the installed share path. If it is not, approval is void.\n6. **Single-run evidence.** Five Waits sufficed once. Ghost-clear timing depends on TTL and scan, so margin is unknown.\n\nSkipped: `navigation.launch.py` and direct `mapping_navigation` override. Add when entry-point consistency is required."
messages=[{'role':'system','content':prompt},{'role':'user','content':'Apply exact approved centeredlaunch defaultBT diff now, run_check, report.'}];records=[]
for turn in range(6):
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
 (out/'gemini_bt_api.json').write_text(json.dumps(records,indent=2))
 if not calls:break
