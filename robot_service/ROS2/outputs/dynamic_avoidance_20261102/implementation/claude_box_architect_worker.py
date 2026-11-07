import pathlib,json,tomllib,urllib.request
root=pathlib.Path.cwd();out=root/'outputs/dynamic_avoidance_20261102/implementation'
cfg=tomllib.loads((pathlib.Path.home()/'.codex/config.toml').read_text())['model_providers']['9router']
code=(root/'scripts/dynamic_speed_guard.py').read_text().split('def risk_limit')[0]
prompt="""Principal ROS2 architect read-only. Proven staticbox at(2,11.025),size(.4,.32) falsely classified as two legs by leg_surfaces. Reproduced rawscan exact false center, OLS speed .1523 exceeds .15, was_moving then .8m lethalbody makes costmap StartOccupied/Home205. Preserve originalCV+MPPIstack, physical radii, stop margins, no delaydebounce. Need minimum geometryfix separating noisy box facets from true leg arcs, retain all existing pedestrian fixtures. Current rectangular_corner may reject strictcorner only beforelegfit, raw falsecorner bypassed. Return short critique and justified geometric invariant, not blind numericaltuning. No completeclaim until regression+runtime. Sourcebelow:\n"""+code
body={'model':'cc/claude-opus-5-5','messages':[{'role':'user','content':prompt}],'max_tokens':12000,'reasoning_effort':'low','stream':False}
req=urllib.request.Request(cfg['base_url']+'/chat/completions',headers={**cfg.get('http_headers',{}),'Content-Type':'application/json'},data=json.dumps(body).encode())
with urllib.request.urlopen(req,timeout=600) as r:d=json.JSONDecoder().raw_decode(r.read().decode())[0]
(out/'claude_box_architect_next.md').write_text(d['choices'][0]['message']['content'])
print('Review saved; provider model:',d.get('model'),'finish:',d['choices'][0].get('finish_reason'),'chars:',len(d['choices'][0]['message'].get('content') or ''))
