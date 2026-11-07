import pathlib,json,tomllib,urllib.request,subprocess,hashlib
root=pathlib.Path.cwd();out=root/'outputs/dynamic_avoidance_20261102/implementation';cfg=tomllib.loads((pathlib.Path.home()/'.codex/config.toml').read_text())['model_providers']['9router'];stage=0;records=[]
h=root/'src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp';cpp=root/'src/adam_corridor_controller/src/predictive_critic.cpp';t=root/'src/adam_corridor_controller/test/test_predictive_gap.cpp'
for p in [h,cpp,t]:(out/('probe_before_'+p.name)).write_bytes(p.read_bytes())
def execute(name):
 global stage
 if name=='write_regression':
  assert stage==0
  h.write_text(h.read_text().replace('namespace adam_corridor_controller {','namespace adam_corridor_controller {\ninline constexpr double kLaneProbeHalf=.28;',1))
  t.write_text(t.read_text()+'''\nTEST(PassingLaneProbe,ContainsPaddedRotatedFootprintAndHalfCell){
 const double hx=.27,hy=.26,cell_half=.025;
 for(int i=0;i<=6284;++i){
  const double yaw=i*.001,c=std::abs(std::cos(yaw)),s=std::abs(std::sin(yaw));
  ASSERT_LE(hx*c+hy*s+cell_half,adam_corridor_controller::kLaneProbeHalf);
  ASSERT_LE(hx*s+hy*c+cell_half,adam_corridor_controller::kLaneProbeHalf);
 }
}
''');stage=1;return {'regression_written':True,'old_lateral_half_extent':.28}
 if name in ['run_red','run_green']:
  assert stage==(1 if name=='run_red' else 3)
  cmd='source /opt/ros/jazzy/setup.bash\nsource install/setup.bash\nexport ROS_DOMAIN_ID=176\n'
  if name=='run_red':cmd+='cmake --build build/adam_corridor_controller --target test_predictive_gap -j2 && build/adam_corridor_controller/test_predictive_gap --gtest_filter=PassingLaneProbe.*'
  else:cmd+='colcon build --packages-select adam_corridor_controller --event-handlers console_direct+ && colcon test --packages-select adam_corridor_controller --event-handlers console_direct+ && colcon test-result --test-result-base build/adam_corridor_controller --verbose && python3 tests/check_batch_diagnostics.py'
  q=subprocess.run(['bash','-c',cmd],capture_output=True,text=True,timeout=240);(out/(name+'_probe.log')).write_text(q.stdout+q.stderr)
  if name=='run_red':assert q.returncode!=0 and '[  FAILED  ] PassingLaneProbe.' in q.stdout;stage=2
  else:assert q.returncode==0;stage=4
  return {'exit':q.returncode,'tail':(q.stdout+q.stderr)[-2200:]}
 if name=='apply_fix':
  assert stage==2
  s=h.read_text();assert s.count('inline constexpr double kLaneProbeHalf=.28;')==1
  h.write_text(s.replace('inline constexpr double kLaneProbeHalf=.28;','// Padded footprint circumscribed radius plus half a .05m costmap cell.\n// ponytail: fixed .27/.26m footprint and .05m resolution; derive if either changes.\ninline constexpr double kLaneProbeHalf=.40;'))
  old='for(double along:{-.30,0.,.30})for(double lateral:{-.28,0.,.28}){'
  new='const double half=adam_corridor_controller::kLaneProbeHalf;\n    // Retain every original probe veto while adding the rotated-corner extent.\n    for(double along:{-half,-.30,0.,.30,half})for(double lateral:{-half,-.28,0.,.28,half}){'
  s=cpp.read_text();assert s.count(old)==1;cpp.write_text(s.replace(old,new));stage=3;return {'half':.40,'probe_points':25,'old_nine_points_retained':True,'other_behavior_unchanged':True}
 raise ValueError(name)
names=['write_regression','run_red','apply_fix','run_green'];specs=[{'type':'function','function':{'name':n,'description':n+' for approved bounded geometry fix','parameters':{'type':'object','properties':{},'additionalProperties':False}}} for n in names]
messages=[{'role':'system','content':'Gemini implementer replaces DeepSeek. Task ONLY approved probegeometryfix, sharedcode preserveedits noagents/git. Claudeprincipal .4m cornerbound; GPT catches sparseprobe notsuperset so rootrules keepold9points+newouterpoints25total. NoYAML/weights/safety/control changes. Tools deterministicexact ownership threeexistingfiles header cpp test, snapshots saved. Execute write_regression then run_red(assert actualFAILED) then apply_fix then run_green(build90results+diagcheck). Report actual evidence; no additionaltool/scope. No new testfile/CMake. Fixedgeometryfiniteheuristic notfull sweptfootprint safetyproof.'},{'role':'user','content':'Execute allfourtools in order now. No paralleltoolcalls. YAML1e6 restored. Existinglivebaseline launch nottesting. Tests use isolateddomain176.'}]
for turn in range(9):
 body={'model':'ag/gemini-3.8-flash-high','messages':messages,'tools':specs,'tool_choice':'auto','reasoning_effort':'high','max_tokens':1800,'stream':False}
 req=urllib.request.Request(cfg['base_url']+'/chat/completions',headers={**cfg.get('http_headers',{}),'Content-Type':'application/json'},data=json.dumps(body).encode())
 with urllib.request.urlopen(req,timeout=180) as r:d=json.JSONDecoder().raw_decode(r.read().decode().lstrip())[0]
 msg=d['choices'][0]['message'];messages.append({k:v for k,v in msg.items() if k in ['role','content','tool_calls','reasoning_content']});records.append({'model':d.get('model'),'message':msg});calls=msg.get('tool_calls') or [];print(json.dumps({'turn':turn,'tools':[c['function']['name'] for c in calls],'content':msg.get('content'),'stage':stage}),flush=True)
 for c in calls:
  try:r=execute(c['function']['name'])
  except Exception as e:r={'error':str(e)}
  messages.append({'role':'tool','tool_call_id':c['id'],'content':json.dumps(r)})
 (out/'gemini_probe_api.json').write_text(json.dumps(records,indent=2))
 if not calls and stage==4:(out/'gemini_probe_report.md').write_text(msg.get('content') or 'All four fixedtools complete; run_red_probe.log and run_green_probe.log');break
