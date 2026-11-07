import ast,hashlib,json,pathlib,tomllib,urllib.request
root=pathlib.Path('/home/tinle/DATN/robot_service/ROS2')
out=root/'outputs/dynamic_avoidance_20261102/implementation'
cfg=tomllib.loads((pathlib.Path.home()/'.codex/config.toml').read_text())['model_providers']['9router']
def restore():
 p=root/'src/adam_bringup/config/nav2_iuh_centered.yaml'
 before=p.read_text();old='        collision_cost: 1000000.0';new='        collision_cost: 1000000000.0'
 assert before.count(old)==1 and new not in before
 (out/'scalar_trial_before.yaml').write_text(before)
 p.write_text(before.replace(old,new,1))
 return {'changed':'CostDiagCritic.collision_cost','from':1000000.0,'to':1000000000.0,'other_edits':False}
spec={'type':'function','function':{'name':'apply_single_scalar_trial','description':'Change only CostDiagCritic.collision_cost 1e6 to1e9 in centered YAML, preserving every other byte.','parameters':{'type':'object','properties':{},'additionalProperties':False}}}
messages=[{'role':'system','content':'You are Gemini implementer, replacing DeepSeek, executing approved Claude bounded single scalar experiment. Other developers share code; preserve their edits. No agents/git. Call apply_single_scalar_trial now. Ownership YAML one exact scalar ONLY. Then report results. Do not propose or redesign.'},{'role':'user','content':'Precondition exact restore complete. Apply Claude approved only scalar1e6 to1e9 now; no sim or builds.'}]
records=[]
for turn in range(3):
 req=urllib.request.Request(cfg['base_url']+'/chat/completions',headers={**cfg.get('http_headers',{}),'Content-Type':'application/json'},data=json.dumps({'model':'ag/gemini-3.8-flash-high','messages':messages,'tools':[spec],'tool_choice':'auto','reasoning_effort':'high','max_tokens':1200,'stream':False}).encode())
 with urllib.request.urlopen(req,timeout=180) as r:raw=r.read().decode().lstrip()
 data=json.JSONDecoder().raw_decode(raw)[0]
 msg=data['choices'][0]['message'];records.append({'model':data.get('model'),'message':msg});messages.append({k:v for k,v in msg.items() if k in ['role','content','tool_calls','reasoning_content']})
 calls=msg.get('tool_calls') or [];print(json.dumps({'turn':turn,'model':data.get('model'),'tools':[c['function']['name'] for c in calls],'content':msg.get('content')}),flush=True)
 for c in calls:
  assert c['function']['name']=='apply_single_scalar_trial';result=restore();messages.append({'role':'tool','tool_call_id':c['id'],'content':json.dumps(result)})
 (out/'gemini_scalar_change_api.json').write_text(json.dumps(records,indent=2))
 if not calls:break
