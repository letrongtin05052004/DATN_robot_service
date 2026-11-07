import pathlib,json,tomllib,urllib.request
root=pathlib.Path.cwd();out=root/'outputs/dynamic_avoidance_20261102/implementation';p=root/'src/adam_corridor_controller/src/predictive_critic.cpp';before=p.read_text()
old=before[before.index('  if(tracks.empty()||age<-.1||age>ttl_){'):before.index('  const double now=clock_->now().seconds();')]
prompt='''Implement C++ replacement idle IF block below. Return ONLY complete block, no markdown/JSON/prose. Helpers already exist unchanged gates:
cruiseActive(bool,double goal,double hx,double hy,double tx,double ty): passing && goal>1.4 && heading/pathcos>.7.
cruiseCost(size_t S,double dt,callback,double target=.40): weight200 mean firstsecond, skips column0. Use static target .55.
Keep clears/log/return. Add objective ONLY tracks.empty() && finite age && age>=-.1 (never stale/future nonempty tracks). Empty means no tracks, NOT obstaclefree. Before indexing validate x/y/yaws trajectories dimension2 with same B>0,S>=2; state.vx same B/S dimension2; costs dimension1 lengthB; path x/y dimension1 equal size>=2; finite positive model_dt. All pathpoints finite. robot=data.state.pose.pose, goal=data.goal.position: finite robot positionxy/quaternionxyzw and goalxy, quaternion norm>1e-12. yaw=atan2(2*(w*z+x*y),1-2*(y*y+z*z)). path tx,ty chord endpoints0 andmin(size-1,30). Gate cruiseActive(true,hypot(goal-robot),cos(yaw),sin(yaw),tx,ty). For each batch allfuturevx i1..S-1 finite else skipbatch. penalty=cruiseCost(S,data.model_dt,lambda,.55). Add only finite currentcost+penalty and total within floatmax: abs(total)<=std::numeric_limits<float>::max(). Return without cost on malformed. No newhelper/YAML/log/failflag/native edits. Short compact code, <=900tokens.
Existing block:\n'''+old
(out/'gemini_static_cruise_final_prompt.txt').write_text(prompt)
cfg=tomllib.loads((pathlib.Path.home()/'.codex/config.toml').read_text())['model_providers']['9router']
req=urllib.request.Request(cfg['base_url']+'/chat/completions',headers={**cfg.get('http_headers',{}),'Content-Type':'application/json'},data=json.dumps({'model':'ag/gemini-3.8-flash-high','messages':[{'role':'user','content':prompt}],'max_tokens':900,'stream':False,'reasoning_effort':'high'}).encode())
with urllib.request.urlopen(req,timeout=90) as r:d=json.JSONDecoder().raw_decode(r.read().decode().lstrip())[0]
(out/'gemini_static_cruise_final_response.json').write_text(json.dumps(d,indent=2));code=d['choices'][0]['message']['content'].strip().removeprefix('```cpp').removeprefix('```c++').removesuffix('```').strip()
(out/'gemini_static_cruise_final_idle.cpp').write_text(code+'\n')
assert code.startswith('if(tracks.empty()||age<-.1||age>ttl_){') or code.startswith('if (tracks.empty()')
assert code.count('{')==code.count('}') and 'cruiseCost(' in code and 'cruiseActive(' in code
assert p.read_text()==before,'Concurrent edits; refusing stale replacement'
p.write_text(before.replace(old,'  '+code+'\n',1));print('model',d.get('model'),'applied idle block only')
