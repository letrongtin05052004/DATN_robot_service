import pathlib,json,tomllib,urllib.request,difflib
root=pathlib.Path.cwd();out=root/'outputs/dynamic_avoidance_20261102/implementation'
h=root/'src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp'
c=root/'src/adam_corridor_controller/src/predictive_critic.cpp'
hbefore=h.read_text();cbefore=c.read_text()
hold=hbefore[hbefore.index('inline double cruiseDeficitSq('):hbefore.index('// Cruise stays off')]
cold=cbefore[cbefore.index('  if(tracks.empty()||age<-.1||age>ttl_){'):cbefore.index('  const double now=clock_->now().seconds();')]
prompt='''Gemini implementer, principal approved ONE bounded static cruise trial. Return ONLY JSON {"helper_new":string,"idle_new":string}; actual replacement C++ code, no markdown or workflow. Own only these two exact blocks. Other developers preserve edits. No YAML/native diagnostic edits. Source helper and existing idle block below.
Requirements:
1. Optional double target=.40 on cruiseDeficitSq and cruiseCost. Default dynamic MUST stay bitwise identical for valid inputs incl signed reverse/nonfinite speed fallback. Validate target finite and >0: invalid deficit returns1, invalid cruiseCost returns0. Keep first-second window, weight200, skip measured column0 unchanged; pass target to deficit. ponytail comment fixed .40 dynamic/.55 static and add parameter only when cruise target changes. No claim bounded200 or collision dominance: reverse cost unbounded; finite objective, never velocity floor. Do not change cruiseActive gate.
2. Idle block keep clears/log/return and add static objective ONLY if tracks.empty(), finite age >=-.1; stale/future NONEMPTY tracks never receive static cost. Empty tracks does NOT mean obstacle-free.
3. Gate exact existing adam_corridor_controller::cruiseActive(true,goal_dist,cos(yaw),sin(yaw),tx,ty), untouched goal>1.4 and cosine>.7. goal= data.goal.position xy; robot=data.state.pose.pose; path chord index min(path.x.size()-1,30), no frame changes.
4. Validate before indexing: trajectories x/y/yaws dimensions2, B>0/S>=2 exact equal shapes; state.vx dimension2 shape B/S; data.costs dimension1 size B; path x/y dimension1 equal size>=2. Positive finite data.model_dt. Validate all path x/y finite; relevant robot position and quaternion + goal position finite; quaternion nonzero norm, finite derived yaw/goal/chord. On invalid return original idle return with zero added cost.
5. For each b validate all FUTURE vx i=1..S-1 finite, then existing cruiseCost(S,data.model_dt,lambda,.55); add only if cost and resulting cost sum finite and existing cost finite. Preserve nonempty active code byte-identical. No abstraction/new helper/config/log needed. Do not mutate fail_flag. Use size_t, std::isfinite, std::hypot etc existing includes.
6. Static objective finite not physical speed guarantee; native collision scoring untouched. Keep shortest correct diff. Return complete replacement blocks only.
Existing helper block:\n'''+hold+'\nExisting idle block:\n'+cold+'''
Available gate definition (DO NOT REPLACE):
inline bool cruiseActive(bool passing,double goal_dist,double hx,double hy,double tx,double ty){const double nh=std::hypot(hx,hy),nt=std::hypot(tx,ty);if(!std::isfinite(goal_dist)||!std::isfinite(nh)||!std::isfinite(nt))return false;if(!passing||goal_dist<=1.4||nh<1e-6||nt<1e-6)return false;return(hx*tx+hy*ty)/(nh*nt)>.7;}
'''
(out/'gemini_static_cruise_prompt.txt').write_text(prompt)
cfg=tomllib.loads((pathlib.Path.home()/'.codex/config.toml').read_text())['model_providers']['9router']
req=urllib.request.Request(cfg['base_url']+'/chat/completions',headers={**cfg.get('http_headers',{}),'Content-Type':'application/json'},data=json.dumps({'model':'ag/gemini-3.8-flash-high','messages':[{'role':'user','content':prompt}],'max_tokens':2000,'stream':False,'reasoning_effort':'high'}).encode())
with urllib.request.urlopen(req,timeout=150) as r:result=json.JSONDecoder().raw_decode(r.read().decode().lstrip())[0]
(out/'gemini_static_cruise_response.json').write_text(json.dumps(result,indent=2))
raw=result['choices'][0]['message']['content'].strip().removeprefix('```json').removesuffix('```').strip();patch=json.loads(raw)
assert set(patch)=={'helper_new','idle_new'} and all(isinstance(v,str) for v in patch.values())
assert patch['helper_new'].count('inline double cruiseDeficitSq(')==1 and patch['helper_new'].count('inline double cruiseCost(')==1
assert 'cruiseActive(' not in patch['helper_new'] and 'CostCritic' not in patch['idle_new']
assert h.read_text()==hbefore and c.read_text()==cbefore,'Concurrent product edits; refusing stale replacement'
h.write_text(hbefore.replace(hold,patch['helper_new'].rstrip()+'\n',1));c.write_text(cbefore.replace(cold,patch['idle_new'].rstrip()+'\n',1))
print('model',result.get('model'),'applied helper+idle blocks only')
