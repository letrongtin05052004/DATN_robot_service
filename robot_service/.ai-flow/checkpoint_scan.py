"""List safe checkpoint candidates; no file mutations or secret values printed."""
import argparse
import json
import re
import subprocess
from pathlib import Path


def git(*args):
    return subprocess.check_output(['git', '-c', 'core.safecrlf=false', *args], stderr=subprocess.DEVNULL).decode('utf-8').split('\0')


paths = set(git('diff', 'HEAD', '--name-only', '-z') + git('ls-files', '--others', '--exclude-standard', '-z'))
extensions = set('.py .ps1 .bat .sh .md .mdc .json .txt .yaml .yml .toml .ini .cfg .dart .gradle .kts .xml .html .css .js .ts .lock .example .gitignore .properties .kt .java .swift .h .m .c .cpp'.split())
selected, risks, omitted = [], [], []
for name in sorted(paths):
    if not name:
        continue
    path = Path(name)
    if any(part in {'venv', '.venv', '.train-venv', '__pycache__', '.git', '.dart_tool', 'build', 'node_modules', 'dataset', 'vector_db', 'log'} or '.backup' in part or '.broken' in part for part in path.parts):
        omitted.append(name)
        continue
    if path.suffix.lower() not in extensions and path.name not in {'.gitignore', 'CMakeLists.txt', 'Dockerfile'}:
        omitted.append(name)
        continue
    if name.startswith('artifacts/') and path.suffix not in {'.py', '.ps1', '.lock'} and not (path.name.startswith('env_') and path.name.endswith('.freeze.txt')) and path.name != 'pytest_ENVRESTORE_full.xml':
        omitted.append(name)
        continue
    if (path.name.startswith('.env') and path.name != '.env.example') or re.search(r'(?i)(credentials|id_rsa|id_ed25519|token_cache|identity.*json|face.*json)', name):
        risks.append({'path': name, 'reason': 'sensitive filename'})
        continue
    if path.is_file():
        if path.stat().st_size > 5_000_000:
            omitted.append(name)
            continue
        try:
            content = path.read_text(encoding='utf-8')
        except UnicodeError:
            omitted.append(name)
            continue
        if re.search(r'-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----|\b(?:sk-[A-Za-z0-9_-]{24,}|AKIA[A-Z0-9]{16}|gh[pousr]_[A-Za-z0-9]{24,})', content):
            risks.append({'path': name, 'reason': 'credential pattern'})
            continue
        if re.search(r'''(?im)^\s*(?:AZURE_SPEECH_KEY|DEEPSEEK_API_KEY|DEEPSEEK_HELPER_API_KEY|api_key|apiKey)\s*[:=]\s*["']?[A-Za-z0-9_-]{28,}["']?\s*[,;]?\s*$''', content):
            risks.append({'path': name, 'reason': 'literal API key'})
            continue
    selected.append(name)
parser = argparse.ArgumentParser()
parser.add_argument('--start', type=int)
parser.add_argument('--end', type=int)
args = parser.parse_args()
assert all(not Path(name).is_absolute() and '..' not in Path(name).parts for name in selected)
assert not any('\n' in name or '\r' in name for name in selected)
if args.start is not None:
    print(json.dumps(selected[args.start:args.end]))
else:
    print(json.dumps({'selected_count': len(selected), 'risks': risks, 'omitted_count': len(omitted)}))
