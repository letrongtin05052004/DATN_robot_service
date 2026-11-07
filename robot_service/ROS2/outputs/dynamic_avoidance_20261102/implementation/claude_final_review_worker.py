import pathlib,json,tomllib,urllib.request
root=pathlib.Path.cwd();out=root/'outputs/dynamic_avoidance_20261102/implementation'
cfg=tomllib.loads((pathlib.Path.home()/'.codex/config.toml').read_text())['model_providers']['9router']
paths=['src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp','src/adam_corridor_controller/src/predictive_critic.cpp','src/adam_bringup/config/nav2_iuh_centered.yaml']
prompt="""Principal ROS2 architect, read-only current code review. User needs proactive moving/stopped person avoidance, emergency stop if danger, recover Home, static avoidance, steady forward .3-.6m/s straight .5-.6; retain MPPI/Smac/CollisionMonitor/CV. Runtime still pending. Focus concrete critical safety or algorithm defects in current code only; do not assert runtime success or change acceptance. Latest settleAnchor tau .5/front>2 addition production independently reviewed, broken fixture repairs pending. Frozen axis/side, reference settling, physical live predicted gaps must remain safe. Return SPEC verdict, QUALITY verdict and concrete findings, no implementation. Read code below.
"""+'\n'.join('FILE '+p+'\n'+(root/p).read_text() for p in paths)
body={'model':'cc/claude-opus-5-5','messages':[{'role':'user','content':prompt}],'max_tokens':7000,'stream':False}
req=urllib.request.Request(cfg['base_url']+'/chat/completions',headers={**cfg.get('http_headers',{}),'Content-Type':'application/json'},data=json.dumps(body).encode())
with urllib.request.urlopen(req,timeout=600) as r:d=json.JSONDecoder().raw_decode(r.read().decode())[0]
(out/'claude_final_architecture.md').write_text(d['choices'][0]['message']['content'])
print('Review saved; provider model:',d.get('model'))
