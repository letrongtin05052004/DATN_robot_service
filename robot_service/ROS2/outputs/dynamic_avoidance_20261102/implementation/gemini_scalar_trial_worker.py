import ast,hashlib,json,pathlib,tomllib,urllib.request
root=pathlib.Path('/home/tinle/DATN/robot_service/ROS2')
out=root/'outputs/dynamic_avoidance_20261102/implementation'
cfg=tomllib.loads((pathlib.Path.home()/'.codex/config.toml').read_text())['model_providers']['9router']
def restore():
 cpp=root/'src/adam_corridor_controller/src/predictive_critic.cpp';test=root/'tests/check_batch_diagnostics.py'
 for p,label in [(cpp,'cpp'),(test,'py')]: (out/('rejected_maskdiag_final.'+label)).write_bytes(p.read_bytes())
 t=ast.parse((out/'gemini_maskdiag_worker.py').read_text())
 prompts=[ast.literal_eval(n.value) for n in t.body if isinstance(n,ast.Assign) and any(isinstance(a,ast.Name) and a.id=='prompt' for a in n.targets)]
 assert len(prompts)==1
 marker='FILE tests/check_batch_diagnostics.py\n';assert prompts[0].count(marker)==1
 oldtest=prompts[0].split(marker,1)[1];assert '\nFILE ' not in oldtest and oldtest.startswith('#!/usr/bin/env python3\n')
 compile(oldtest,str(test),'exec');assert 'MaskSnapshot' not in oldtest
 cpp.write_bytes((out/'predictive_critic_before_maskdiag.cpp').read_bytes());test.write_text(oldtest)
 report={'cpp_sha256':hashlib.sha256(cpp.read_bytes()).hexdigest(),'test_sha256':hashlib.sha256(test.read_bytes()).hexdigest(),'test_lines':len(oldtest.splitlines()),'test_extraction':'ast.literal_eval(prompt); split exact FILE tests/check_batch_diagnostics.py newline to prompt EOF','cpp_exact_snapshot':cpp.read_bytes()==(out/'predictive_critic_before_maskdiag.cpp').read_bytes()}
 (out/'gemini_restore_trial_report.json').write_text(json.dumps(report,indent=2));return report
spec={'type':'function','function':{'name':'restore_exact_snapshots','description':'Archive unfinished mask source/test; restore exact validated pre-mask cpp and test prompt snapshot. No other edits.','parameters':{'type':'object','properties':{},'additionalProperties':False}}}
messages=[{'role':'system','content':'You are Gemini implementer, replacing DeepSeek, executing approved Claude bounded trial preparation. Other developers share code; preserve their edits. No agents/git. Call restore_exact_snapshots now. This is deterministic implementation ownership cpp and test ONLY. Then report results. Do not propose or redesign.'},{'role':'user','content':'Restore approved exact pre-mask snapshots now. YAML remains unchanged; no sim or builds in this tool.'}]
records=[]
for turn in range(3):
 req=urllib.request.Request(cfg['base_url']+'/chat/completions',headers={**cfg.get('http_headers',{}),'Content-Type':'application/json'},data=json.dumps({'model':'ag/gemini-3.8-flash-high','messages':messages,'tools':[spec],'tool_choice':'auto','reasoning_effort':'high','max_tokens':1200,'stream':False}).encode())
 with urllib.request.urlopen(req,timeout=180) as r:raw=r.read().decode().lstrip()
 data=json.JSONDecoder().raw_decode(raw)[0]
 msg=data['choices'][0]['message'];records.append({'model':data.get('model'),'message':msg});messages.append({k:v for k,v in msg.items() if k in ['role','content','tool_calls','reasoning_content']})
 calls=msg.get('tool_calls') or [];print(json.dumps({'turn':turn,'model':data.get('model'),'tools':[c['function']['name'] for c in calls],'content':msg.get('content')}),flush=True)
 for c in calls:
  assert c['function']['name']=='restore_exact_snapshots';result=restore();messages.append({'role':'tool','tool_call_id':c['id'],'content':json.dumps(result)})
 (out/'gemini_scalar_restore_api.json').write_text(json.dumps(records,indent=2))
 if not calls:break
