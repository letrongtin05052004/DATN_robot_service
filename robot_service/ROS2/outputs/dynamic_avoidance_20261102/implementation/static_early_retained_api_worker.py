import pathlib,json,tomllib,urllib.request
out=pathlib.Path(__file__).resolve().parent
cfg=tomllib.loads((pathlib.Path.home()/'.codex/config.toml').read_text())['model_providers']['9router']
prompt='Return JSON ONLY {helper: string}. Write minimal Python function body_tracks(tracks,t,bx,by), math already imported. Dict tracks fields was_moving,x,y,last_center,points. Return latched tracks first preserving order ALWAYS, followed by unlatched only len(points)>=3, last_center finite, 0<=t-last_center<.4, finite x/y, math.hypot(x-bx,y-by) > .4+math.hypot(.27,.26)+.5*math.hypot(.05,.05). No rounding, extrapolation, history modification, cap, side effects, dependencies, thresholds changes. Existing caller caps40. Missing last_center excluded. Comment ponytail: existing Tracker retention only; no new hold; fixed padded footprint and raster half diagonal. No other code.'
req=urllib.request.Request(cfg['base_url']+'/chat/completions',headers={**cfg.get('http_headers',{}),'Content-Type':'application/json'},data=json.dumps({'model':'ag/gemini-3.8-flash-high','messages':[{'role':'user','content':prompt}],'max_tokens':1500,'reasoning_effort':'high','stream':False}).encode())
with urllib.request.urlopen(req,timeout=60) as r:d=json.JSONDecoder().raw_decode(r.read().decode().lstrip())[0]
(out/'static_early_retained_api_response.json').write_text(json.dumps(d,indent=2))
raw=d['choices'][0]['message']['content'].strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip();a=json.loads(raw)
(out/'static_early_retained_helper.py').write_text('import math\n\n'+a['helper']+'\n')
print(a['helper'])
