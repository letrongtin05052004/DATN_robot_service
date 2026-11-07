import pathlib,json,tomllib,urllib.request,subprocess
root=pathlib.Path.cwd();out=root/'outputs/dynamic_avoidance_20261102/implementation';cfg=tomllib.loads((pathlib.Path.home()/'.codex/config.toml').read_text())['model_providers']['9router'];stage=0;records=[]
cpp=root/'src/adam_corridor_controller/src/predictive_critic.cpp';test=root/'tests/check_invalid_ceiling.py';(out/'ceiling_before_predictive_critic.cpp').write_bytes(cpp.read_bytes())
checker=r'''#!/usr/bin/env python3
"""Run actual production guidance loop with invalid/valid/expired ceiling contexts."""
import pathlib,subprocess,tempfile
root=pathlib.Path(__file__).resolve().parents[1]
s=(root/'src/adam_corridor_controller/src/predictive_critic.cpp').read_text()
a=s.index('   for(size_t pi=0;pi<tracks.size();++pi){',s.index('double dbg_deficit='))
b=s.index('   const double gap_cost=',a)
loop=s[a:b]
fixture=r"""
#include <array>
#include <vector>
#include <cassert>
#include <cmath>
#include "adam_corridor_controller/predictive_gap.hpp"
struct Tensor { double value; double operator()(size_t,size_t)const{return value;} };
struct Data {struct {Tensor x{0.},y{.75},yaws{1.};}trajectories;};
std::array<double,4> run(bool valid,bool ceiling,bool committed,double front){
 Data data;
 std::vector<std::array<double,5>> tracks{{front,0.,-.3,0.,0.}};
 std::vector<double> preferred_cr{1.},preferred_sr{0.},preferred_sides{1.},preferred_distances{.70},preferred_anchor{0.};
 std::vector<bool> preferred_valid{valid},preferred_ceiling{ceiling},preferred_committed{committed};
 std::vector<size_t> deadline{1};
 const double age=0.,rx=0.,ry=0.,yaw0=0.,radius_=.3,side_weight_=35.,heading_weight_=12.;
 const size_t b=0,steps=4;
 double side_cost=0.,dbg_deficit=0.,dbg_heading=0.,dbg_overshoot=0.;
LOOP
 return {side_cost,dbg_deficit,dbg_heading,dbg_overshoot};
}
int main(){
 auto r=run(false,true,true,2.);
 assert(r[0]>0. && r[1]==0. && r[2]==0. && r[3]>0.);
 r=run(false,false,false,2.);assert(r[0]==0.);
 r=run(false,true,true,-1.);assert(r[0]==0.);
 r=run(true,false,true,2.);assert(r[2]>0. && r[3]>0.);
 auto kept=adam_corridor_controller::reuseCommit(1.,.70,1.,.80,[](double,double){return true;});
 assert(!kept.valid && kept.side==1. && std::abs(kept.distance-.70)<1e-9);
}
""".replace('LOOP',loop)
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp);(p/'check.cpp').write_text(fixture)
 subprocess.run(['g++','-std=c++17','-I'+str(root/'src/adam_corridor_controller/include'),str(p/'check.cpp'),'-o',str(p/'check')],check=True)
 subprocess.run([str(p/'check')],check=True)
print('INVALID_CEILING_PRODUCTION_LOOP_PASS')
'''
def check(cmd,name):
 q=subprocess.run(['bash','-c','source /opt/ros/jazzy/setup.bash\nsource install/setup.bash\nexport ROS_DOMAIN_ID=176\n'+cmd],capture_output=True,text=True,timeout=240);(out/name).write_text(q.stdout+q.stderr);return q

def execute(name):
 global stage
 if name=='write_regression':
  assert stage==0;test.write_text(checker);stage=1;return {'written':str(test.relative_to(root))}
 if name=='run_red':
  assert stage==1;q=check('python3 tests/check_invalid_ceiling.py','ceiling_red.log');assert q.returncode and 'r[0]>0.' in q.stderr;stage=2;return {'exit':q.returncode,'tail':q.stderr[-1300:]}
 if name=='apply_fix':
  assert stage==2;s=cpp.read_text()
  def repl(old,new):
   nonlocal s
   assert s.count(old)==1,old[:80];s=s.replace(old,new,1)
  repl('std::vector<bool> preferred_valid,preferred_committed;','std::vector<bool> preferred_valid,preferred_committed,preferred_ceiling;')
  repl('double selected_distance=side_distance_;bool valid=false;','double selected_distance=side_distance_;bool valid=false,ceiling=false;')
  repl('    if(keep.valid){\n     side=keep.side;selected_distance=keep.distance;valid=(cr!=0.||sr!=0.);','    side=keep.side;selected_distance=keep.distance;\n    if(keep.valid){\n     valid=(cr!=0.||sr!=0.);')
  repl('     matched->commit(side,selected_distance,matched->born,px,py,p[2],p[3],now,cr,sr,gx,gy,gyaw);\n    }','     matched->commit(side,selected_distance,matched->born,px,py,p[2],p[3],now,cr,sr,gx,gy,gyaw);\n    } else {\n     // Invalid lane retains restraint only; no deficit, heading or cruise attraction.\n     // Commit identity/TTL/goal/rewind/loss and passingCorridor still bound lifetime.\n     ceiling=(cr!=0.||sr!=0.);\n    }')
  repl('preferred_valid.push_back(valid);preferred_committed.push_back(committed);','preferred_valid.push_back(valid);preferred_committed.push_back(committed);preferred_ceiling.push_back(ceiling);')
  old='if((cr==0.&&sr==0.)||!preferred_valid[pi])continue;'
  pos=s.index(old,s.index('double dbg_deficit='));s=s[:pos]+s[pos:].replace(old,'if((cr==0.&&sr==0.)||(!preferred_valid[pi]&&!preferred_ceiling[pi]))continue;',1)
  repl('    const size_t dk=deadline[pi];\n    const double deficit=', '    if(preferred_valid[pi]){\n    const size_t dk=deadline[pi];\n    const double deficit=')
  repl('    dbg_deficit+=side_weight_*deficit*deficit;','    dbg_deficit+=side_weight_*deficit*deficit;\n    }')
  repl('     h+=adam_corridor_controller::passingHeadingPenalty(', '     if(preferred_valid[pi])h+=adam_corridor_controller::passingHeadingPenalty(')
  cpp.write_text(s);stage=3;return {'only_invalid_commit_overshoot_retained':True,'weights_yaml_unchanged':True}
 if name=='run_green':
  assert stage==3;q=check('python3 tests/check_invalid_ceiling.py && python3 tests/check_batch_diagnostics.py && colcon build --packages-select adam_corridor_controller --event-handlers console_direct+ && colcon test --packages-select adam_corridor_controller --event-handlers console_direct+ && colcon test-result --test-result-base build/adam_corridor_controller --verbose','ceiling_green.log');assert q.returncode==0;stage=4;return {'exit':q.returncode,'tail':q.stdout[-1200:]}
 raise ValueError(name)
specs=[{'type':'function','function':{'name':n,'description':n+' in approved invalid-ceiling fix','parameters':{'type':'object','properties':{},'additionalProperties':False}}} for n in ['write_regression','run_red','apply_fix','run_green']]
messages=[{'role':'system','content':'Gemini implementer replacingDeepSeek. Execute approved Claude invalidlaneceiling fix. Sharedworkspace notalone preserveothers, noagents/git. Onlycpp+tests/check_invalid_ceiling.py. Tools deterministic exact preparedpatch: keepcommittedside/distancewhenreuseinvalid, retainonlyovershootceiling whilevalidcommit/freshtrack/corridorgate, no attractingdeficit/heading/cruise oninvalid; exitsexistingTTL/goal/rewind/loss/behind. NoYAML/weights/geometrychanges. Regression extractsactualproductionscoringloop, REDoldinvaliddropsall thenGREENonlyover. Execute write_regression run_red apply_fix run_green in order no paralleltoolcalls. Reportevidence no runtimeclaims.'},{'role':'user','content':'Implement bounded defectfix now, run meaningfulRED/GREEN. Allblocked free tostop, ceilingonlyrestraint. No new bound/tune. Hypothesistested one Gazeborunafterreview.'}]
for turn in range(9):
 req=urllib.request.Request(cfg['base_url']+'/chat/completions',headers={**cfg.get('http_headers',{}),'Content-Type':'application/json'},data=json.dumps({'model':'ag/gemini-3.8-flash-high','messages':messages,'tools':specs,'tool_choice':'auto','reasoning_effort':'high','max_tokens':1800,'stream':False}).encode())
 with urllib.request.urlopen(req,timeout=180) as r:d=json.JSONDecoder().raw_decode(r.read().decode().lstrip())[0]
 msg=d['choices'][0]['message'];messages.append({k:v for k,v in msg.items() if k in ['role','content','tool_calls','reasoning_content']});records.append({'model':d.get('model'),'message':msg});calls=msg.get('tool_calls') or [];print(json.dumps({'turn':turn,'tools':[c['function']['name'] for c in calls],'content':msg.get('content'),'stage':stage}),flush=True)
 for c in calls:
  try:r=execute(c['function']['name'])
  except Exception as e:r={'error':str(e)}
  messages.append({'role':'tool','tool_call_id':c['id'],'content':json.dumps(r)})
 (out/'gemini_ceiling_api.json').write_text(json.dumps(records,indent=2))
 if not calls and stage==4:(out/'gemini_ceiling_report.md').write_text(msg.get('content') or 'Complete see ceiling_red/green logs');break
