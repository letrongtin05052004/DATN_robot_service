"""Run with Pi vision Python -s; bridge actual APT camera dependencies only."""
from importlib import metadata, util
import json
from pathlib import Path
import subprocess
import sys
import sysconfig

from packaging.requirements import Requirement

prefix = Path(sys.prefix)
assert prefix == Path('/home/pi5/Computer_vision_1/.venv'), prefix
site = Path(sysconfig.get_path('purelib'))
queue = list(metadata.distributions(path=[str(site)]))
queue += [metadata.distribution(name) for name in ('picamera2', 'paho-mqtt')]
selected = {}
while queue:
    dist = queue.pop()
    name = dist.metadata['Name'].lower()
    if name in selected:
        continue
    selected[name] = dist
    for raw in dist.requires or []:
        req = Requirement(raw)
        if not req.marker or req.marker.evaluate({'extra': ''}):
            queue.append(metadata.distribution(req.name))

sources = [Path(dist._path).resolve() for dist in selected.values()
           if str(Path(dist._path).resolve()).startswith('/usr/lib/python3/dist-packages/')]
# Debian splits this FER runtime import out of setuptools without Requires-Dist.
sources.append(Path('/usr/lib/python3/dist-packages/pkg_resources'))
for module in ('libcamera', 'pykms'):
    spec = util.find_spec(module)
    assert spec and spec.origin, module
    sources.append(Path(spec.origin).resolve())

packages = set()
for source in sources:
    owner = subprocess.check_output(['dpkg-query', '-S', str(source)], text=True)
    packages.update(line.rsplit(': ', 1)[0] for line in owner.splitlines())

links = {}
apt_site = Path('/usr/lib/python3/dist-packages')
for package in sorted(packages):
    files = subprocess.check_output(['dpkg-query', '-L', package], text=True)
    for raw in files.splitlines():
        path = Path(raw)
        if not path.is_relative_to(apt_site) or path == apt_site:
            continue
        source = apt_site / path.relative_to(apt_site).parts[0]
        if source.name == '__pycache__' or not source.exists():
            continue
        target = site / source.name
        if target.exists() and target.resolve() != source.resolve():
            raise RuntimeError(f'APT bridge would overwrite {target}')
        links[str(target)] = str(source)

backup = Path('/home/pi5/deploy_backups/checklist_closure_20261027')
backup.mkdir(parents=True, exist_ok=True)
manifest = {'apt_packages': sorted(packages), 'links': links}
(backup / 'apt_bridge.json').write_text(json.dumps(manifest, indent=2))
for target, source in links.items():
    path = Path(target)
    if not path.exists():
        path.symlink_to(source)
cfg = prefix / 'pyvenv.cfg'
original = cfg.read_text()
if not (backup / 'pyvenv_before_isolation.cfg').exists():
    (backup / 'pyvenv_before_isolation.cfg').write_text(original)
cfg.write_text(original.replace('include-system-site-packages = true',
                                'include-system-site-packages = false'))
result = subprocess.run([sys.executable, '-m', 'pip', 'check'])
if result.returncode:
    cfg.write_text(original)
    raise SystemExit('Dependency audit failed; restored original pyvenv.cfg')
print(f'PASS: isolated venv, {len(packages)} real APT packages bridged; no user-site')
