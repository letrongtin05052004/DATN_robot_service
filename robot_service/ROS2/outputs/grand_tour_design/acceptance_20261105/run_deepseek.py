#!/usr/bin/env python3
import sys,json,hashlib,importlib.util,tomllib,urllib.request,datetime
from pathlib import Path
root=Path('/home/tinle/DATN/robot_service/ROS2')
w=root/'outputs/grand_tour_design/acceptance_20261105'
spec=importlib.util.spec_from_file_location('guarded',root.parent/'.cursor/skills/codex-antigravity-orchestrator/scripts/deepseek_executor.py')
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
task=json.loads(Path(sys.argv[1]).read_text());name=task['name']
allowed=task['allowed_files'];snapshots={p:g._sha256(root/p) for p in allowed}
for p in allowed:g._validate_owned_path(g._repo_path(root,p),root)
parts=['You are DeepSeek Implementer. Codex orchestrates/reviews; Claude is architect/critic. Do not delegate. Return ONLY JSON: {"summary":"...","edits":[{"path":"relative/path","operation":"create|replace","old_text":"unique exact old text for replace","new_text":"new text"}],"notes":[]}. Only edit allowed files. No weakened criteria, no fake telemetry or PASS, no missing-data defaults to success. Prefer small exact replacements. Allowed files: '+json.dumps(allowed),task['task']]
for ctx in task.get('context',[]):
 p=root/ctx['path'];lines=p.read_text().splitlines(keepends=True);ranges=ctx.get('ranges',[[1,len(lines)]])
 content=''.join(''.join(lines[a-1:b]) for a,b in ranges)
 g._assert_no_secret_content(str(p),content);parts.extend(['FILE '+ctx['path'],content])
prompt='\n'.join(parts);(w/(name+'_prompt.txt')).write_text(prompt)
if len(prompt)>28000:raise RuntimeError('Split task: prompt '+str(len(prompt)))
profile=tomllib.loads((Path.home()/'.codex/profiles/config.9router.toml').read_text());provider=profile['model_providers']['9router']
model='ds/deepseek-v4.1-flash'
req=urllib.request.Request(provider['base_url'].rstrip('/')+'/chat/completions',headers={'Content-Type':'application/json',**provider.get('http_headers',{})},data=json.dumps({'model':model,'messages':[{'role':'user','content':prompt}],'stream':False,'reasoning_effort':'medium','max_tokens':20000}).encode())
with urllib.request.urlopen(req,timeout=240) as res:data=json.load(res)
(w/(name+'_response.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2))
choice=data['choices'][0];response=g.parse_response(choice['message']['content'])
changed=g.apply_response(root,{'allowed_files':allowed},response,snapshots)
report={'model':data.get('model'), 'requested_model':model,'usage':data.get('usage'),'finish_reason':choice.get('finish_reason'),'changed':changed,'summary':response['summary'],'notes':response.get('notes'),'timestamp':datetime.datetime.now().astimezone().isoformat()}
(w/(name+'_report.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(report,ensure_ascii=False))
