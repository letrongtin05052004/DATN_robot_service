import difflib
import json
import pathlib
import tomllib
import urllib.request

root = pathlib.Path.cwd()
out = root / 'outputs/dynamic_avoidance_20261102/implementation'
p = root / 'src/adam_bringup/config/nav2_iuh_centered.yaml'
before = p.read_text()
old = '      regenerate_noises: false\n'
new = '      regenerate_noises: true\n'
assert before.count(old) == 1
(out / 'static_noise_before.yaml').write_text(before)
cfg = tomllib.loads((pathlib.Path.home() / '.codex/config.toml').read_text())['model_providers']['9router']
prompt = (
    'Gemini implementer. Principal Claude approved diagnostic-only native MPPI config change. '
    'Return ONLY JSON {"old":string,"new":string,"reason":string}. '
    'Exact existing YAML line is ' + json.dumps(old) + '. '
    'Change ONLY regenerate_noises false to true. Preserve six leading spaces and final newline. '
    'Do not alter any other parameter, code, weights, safety policy, or controller behavior. '
    'Fresh noise tests stale-noise exploration collapse; this is diagnostic candidate, not acceptance. '
    'Other developers share workspace; preserve all their edits. No workflow prose.'
)
req = urllib.request.Request(
    cfg['base_url'] + '/chat/completions',
    headers={**cfg.get('http_headers', {}), 'Content-Type': 'application/json'},
    data=json.dumps({'model': 'ag/gemini-3.8-flash-high', 'messages': [{'role': 'user', 'content': prompt}],
                     'max_tokens': 350, 'stream': False, 'reasoning_effort': 'high'}).encode(),
)
with urllib.request.urlopen(req, timeout=90) as response:
    result = json.JSONDecoder().raw_decode(response.read().decode().lstrip())[0]
(out / 'gemini_static_noise_response.json').write_text(json.dumps(result, indent=2))
raw = result['choices'][0]['message']['content'].strip().removeprefix('```json').removesuffix('```').strip()
patch = json.loads(raw)
assert patch['old'] == old and patch['new'] == new, 'Gemini patch differs from authorized one-line change'
assert p.read_text() == before, 'Concurrent YAML edit; refusing stale replacement'
after = before.replace(patch['old'], patch['new'], 1)
assert after.splitlines() == [line.replace('regenerate_noises: false', 'regenerate_noises: true') if line == old.rstrip('\n') else line for line in before.splitlines()]
p.write_text(after)
(out / 'static_noise.diff').write_text(''.join(difflib.unified_diff(before.splitlines(True), after.splitlines(True), fromfile='before', tofile=str(p))))
print('model', result.get('model'), 'changed_one_parameter', patch['reason'])
