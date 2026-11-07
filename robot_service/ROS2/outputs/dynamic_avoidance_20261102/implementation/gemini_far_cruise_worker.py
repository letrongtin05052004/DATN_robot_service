import pathlib,json,tomllib,urllib.request,subprocess
root=pathlib.Path.cwd();out=root/'outputs/dynamic_avoidance_20261102/implementation';cfg=tomllib.loads((pathlib.Path.home()/'.codex/config.toml').read_text())['model_providers']['9router'];stage=0;records=[]
h=root/'src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp';cpp=root/'src/adam_corridor_controller/src/predictive_critic.cpp';t=root/'src/adam_corridor_controller/test/test_predictive_gap.cpp';y=root/'src/adam_bringup/config/nav2_iuh_centered.yaml'
for p in [h,cpp,t,y]:(out/('far_before_'+p.name)).write_bytes(p.read_bytes())
signature='inline bool conflictBeyondHorizon(double rx,double ry,double tx,double ty,double px,double py,\n double vx,double vy,std::size_t steps,double dt,double preferred,double radius)'
helper=signature+'''{
 const double n=std::hypot(tx,ty),horizon=static_cast<double>(steps)*dt;
 if(steps==0||!(dt>0.)||!std::isfinite(dt)||!std::isfinite(horizon)||!std::isfinite(n)||n<1e-6)return false;
 for(double v:{rx,ry,px,py,vx,vy,preferred,radius})if(!std::isfinite(v))return false;
 if(preferred<0.||radius<0.)return false;
 const double ux=tx/n,uy=ty/n,yaw=std::atan2(uy,ux);
 for(std::size_t i=0;i<steps;++i){
  const double time=static_cast<double>(i)*dt;
  const double gap=predictedGap(rx+ux*.40*time,ry+uy*.40*time,yaw,px,py,vx,vy,time,radius);
  if(!std::isfinite(gap)||gap<preferred)return false;
 }
 const double gap=predictedGap(rx+ux*.40*horizon,ry+uy*.40*horizon,yaw,px,py,vx,vy,horizon,radius);
 return std::isfinite(gap)&&gap>=preferred;
}
'''
tests='''
TEST(FarCruise,RequiresEverySampleClearIncludingEndpoint){
 EXPECT_TRUE(conflictBeyondHorizon(0,0,1,0,4.7,0,-.5,0,48,.05,.5,.3));
 EXPECT_FALSE(conflictBeyondHorizon(0,0,1,0,2.,0,-.5,0,48,.05,.5,.3));
 EXPECT_FALSE(conflictBeyondHorizon(0,0,1,0,1.2,-.4,0,0,48,.05,.5,.3));
 EXPECT_FALSE(conflictBeyondHorizon(0,0,0,0,4.7,0,-.5,0,48,.05,.5,.3));
 EXPECT_FALSE(conflictBeyondHorizon(0,0,1,0,NAN,0,0,0,48,.05,.5,.3));
 EXPECT_FALSE(conflictBeyondHorizon(0,0,1,0,4.7,0,-.5,0,0,.05,.5,.3));
 EXPECT_FALSE(conflictBeyondHorizon(0,0,1,0,4.7,0,-.5,0,48,-.05,.5,.3));
 EXPECT_FALSE(conflictBeyondHorizon(0,0,1,0,4.7,0,-.5,0,48,INFINITY,.5,.3));
 EXPECT_FALSE(conflictBeyondHorizon(0,0,1,0,4.7,0,-.5,0,48,NAN,.5,.3));
 EXPECT_FALSE(conflictBeyondHorizon(0,0,1,0,4.7,0,-.5,0,48,.05,-.5,.3));
 // Only the endpoint violates the gap: floor-only sampling would miss it.
 EXPECT_FALSE(conflictBeyondHorizon(0,0,1,0,1.45,0,-.5,0,1,.5,.5,.3));
}
'''
def run(cmd,name):
 q=subprocess.run(['bash','-c','source /opt/ros/jazzy/setup.bash\nsource install/setup.bash\nexport ROS_DOMAIN_ID=176\n'+cmd],capture_output=True,text=True,timeout=240);(out/name).write_text(q.stdout+q.stderr);return q

def execute(name):
 global stage
 if name=='write_regression':
  assert stage==0;s=h.read_text();pos=s.rfind('\n}');h.write_text(s[:pos]+'\n'+signature+'{return false;}\n'+s[pos:]);t.write_text(t.read_text()+tests);stage=1;return {'red_stub_always_false':True,'test_existing_file':True}
 if name=='run_red':
  assert stage==1;q=run('cmake --build build/adam_corridor_controller --target test_predictive_gap -j2 && build/adam_corridor_controller/test_predictive_gap --gtest_filter=FarCruise.*','far_red.log');assert q.returncode and '[  FAILED  ] FarCruise.' in q.stdout;stage=2;return {'exit':q.returncode,'tail':q.stdout[-1200:]}
 if name=='apply_fix':
  assert stage==2;s=h.read_text();old=signature+'{return false;}';assert s.count(old)==1
  h.write_text(s.replace(old,'// Far-start eligibility checks the same CV/footprint gap at native horizon samples.\n// ponytail: straight chord at existing .40m/s cruise target; use path arc if curved starts fail.\n'+helper,1))
  old='''  const bool cruise_active=adam_corridor_controller::cruiseActive(
    passing&&!crossing_veto,std::hypot(gx-rx,gy-ry),std::cos(yaw0),std::sin(yaw0),path_tx,path_ty);'''
  new='''  // Far-start objective needs no passing commit; invalid near-pass stays off.
  bool far_cruise=!passing&&commits_.empty()&&
    std::none_of(preferred_valid.begin(),preferred_valid.end(),[](bool v){return v;});
  for(size_t pi=0;pi<tracks.size()&&far_cruise;++pi){
   const auto & p=tracks[pi];
   far_cruise=adam_corridor_controller::conflictBeyondHorizon(rx,ry,path_tx,path_ty,
     p[0]+p[2]*age,p[1]+p[3]*age,p[2],p[3],steps,data.model_dt,preferred_,radius_);
  }
  const bool cruise_active=adam_corridor_controller::cruiseActive(
    (passing||far_cruise)&&!crossing_veto,std::hypot(gx-rx,gy-ry),std::cos(yaw0),std::sin(yaw0),path_tx,path_ty);'''
  s=cpp.read_text();assert s.count(old)==1;s=s.replace(old,new)
  s=s.replace('cruise=%d/%.2f total=%.2f','far=%d cruise=%d/%.2f total=%.2f',1).replace('    cruise_active?1:0,terms[best][5],','    far_cruise?1:0,cruise_active?1:0,terms[best][5],',1)
  s=s.replace('// CostCritic collision (1e6), so clearance wins.','// CostCritic collision (~492k with collision_cost 1e9); native/CM remain active.')
  cpp.write_text(s);s=y.read_text();assert s.count('collision_cost: 1000000.0')==1;y.write_text(s.replace('collision_cost: 1000000.0','collision_cost: 1000000000.0',1));stage=3;return {'helper_cv_samples':True,'same_prescribed_cost':1e9,'native_geometry_cv_limits_unchanged':True}
 if name=='run_green':
  assert stage==3;q=run('colcon build --packages-select adam_corridor_controller --event-handlers console_direct+ && colcon test --packages-select adam_corridor_controller --event-handlers console_direct+ && colcon test-result --test-result-base build/adam_corridor_controller --verbose && python3 tests/check_batch_diagnostics.py','far_green.log');assert q.returncode==0;stage=4;return {'exit':q.returncode,'tail':q.stdout[-1200:]}
 raise ValueError(name)
specs=[{'type':'function','function':{'name':n,'description':n+' approved far-cruise and hierarchy defectfix','parameters':{'type':'object','properties':{},'additionalProperties':False}}} for n in ['write_regression','run_red','apply_fix','run_green']]
messages=[{'role':'system','content':'Gemini implementer replacingDeepSeek, sharedworkspace preserveotheredits noagents/git. Own onlyhpp/cpp/existinggtest/YAML fourfiles. Claudeprincipalapproves same1e9value(no sweep) +finitefarstartupcruise existing.4/200 objective freshtracks/no commits/no validlanes/everyCVhorizonsampleclear/crossingveto/pathaligned/goalfar. Earlyreturnempty/stale unchanged, invalidnearpass cannotenable. Nogeometry/otherweightschange. Execute write_regression run_red apply_fix run_green sequentially. Fixedtools contain exactapprovedpatch/test, no otheractions. Report actualtests notruntime. Modelusesexistingnative48steps insteadfloatinghorizonloop finiteinputs. OldscalartrialFAIL remainsFAIL.'},{'role':'user','content':'Execute fourtools in order now; meaningfulRED thenGREEN. No extra discovery. End report actualchecks.'}]
for turn in range(9):
 req=urllib.request.Request(cfg['base_url']+'/chat/completions',headers={**cfg.get('http_headers',{}),'Content-Type':'application/json'},data=json.dumps({'model':'ag/gemini-3.8-flash-high','messages':messages,'tools':specs,'tool_choice':'auto','reasoning_effort':'high','max_tokens':1800,'stream':False}).encode())
 with urllib.request.urlopen(req,timeout=180) as r:d=json.JSONDecoder().raw_decode(r.read().decode().lstrip())[0]
 msg=d['choices'][0]['message'];messages.append({k:v for k,v in msg.items() if k in ['role','content','tool_calls','reasoning_content']});records.append({'model':d.get('model'),'message':msg});calls=msg.get('tool_calls') or [];print(json.dumps({'turn':turn,'tools':[c['function']['name'] for c in calls],'content':msg.get('content'),'stage':stage}),flush=True)
 for c in calls:
  try:r=execute(c['function']['name'])
  except Exception as e:r={'error':str(e)}
  messages.append({'role':'tool','tool_call_id':c['id'],'content':json.dumps(r)})
 (out/'gemini_far_api.json').write_text(json.dumps(records,indent=2))
 if not calls and stage==4:(out/'gemini_far_report.md').write_text(msg.get('content') or 'Complete see far_red/green.log');break
