import json,subprocess,os,datetime,hashlib
from pathlib import Path
w=Path('/home/tinle/DATN/robot_service/ROS2/outputs/grand_tour_design/acceptance_20261105');cp=w/'review'
import re
slug=re.sub(r'[^A-Za-z0-9-]', '-', str(cp));sessions=list((Path.home()/'.claude/projects'/slug).glob('*.jsonl'))
assert len(sessions)==1,[p.name for p in sessions]
sid=sessions[0].stem
role=Path('/home/tinle/Documents/Codex/2026-11-05/b-n-v-c/outputs/claude-codex/CLAUDE_ROLE.md').read_text()
sh=hashlib.sha256((cp/'source_manifest.json').read_bytes()).hexdigest();eh=hashlib.sha256((cp/'evidence_manifest.json').read_bytes()).hexdigest()
prompt=role+'\nRetry same REVIEW checkpoint, prior CLI killed at300s before JSON output; NOT approval. You already inspected immutable snapshot extensively. Do not reexplore. No tools on this retry; complete verdict from inspected evidence. REVIEW_ID: grand-tour-review\nSOURCE: source_manifest_sha256 = '+sh+'\nEVIDENCE_MANIFEST_SHA256: '+eh+'\nReturn final verdict NOW, concise actionable findings and conditions. Do not summarize entire history. Preserve role Codex implements, Claude critiques. No 9Router.\n'
(cp/'retry_request.txt').write_text(prompt)
env={k:v for k,v in os.environ.items() if not k.startswith('ANTHROPIC_') and not k.startswith('CLAUDE_CODE_USE_') and k not in ['OPENAI_BASE_URL','OPENAI_API_KEY']}
cmd=['/home/tinle/.local/bin/claude','-p','--resume',sid,'--model','opus','--effort','medium','--setting-sources','user','--strict-mcp-config','--mcp-config','{"mcpServers":{}}','--tools','','--output-format','json']
start=datetime.datetime.now().astimezone().isoformat();p=subprocess.run(cmd,input=prompt,text=True,capture_output=True,env=env,cwd=cp,timeout=300)
(cp/'retry_response.json').write_text(p.stdout);(cp/'retry_stderr.log').write_text(p.stderr)
(cp/'retry_execution.json').write_text(json.dumps({'command':cmd,'exit_code':p.returncode,'started_at':start,'ended_at':datetime.datetime.now().astimezone().isoformat(),'source_manifest_sha256':sh,'evidence_manifest_sha256':eh,'session_id':sid},indent=2))
d=json.loads(p.stdout);result=d.get('result','');(cp/'verdict.md').write_text(result)
assert p.returncode==0 and not d.get('is_error')
assert all(x in result for x in ['grand-tour-review',sh,eh])
print(result)
