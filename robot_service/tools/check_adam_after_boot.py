"""Persistent laptop boot verification; does not mistake service restart for reboot."""
import json
import hashlib
from pathlib import Path
import subprocess
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / '.ai-flow/artifacts/checklist_closure_20261027/laptop_reboot'
out.mkdir(exist_ok=True)
before = (out/'boot_before.txt').read_text().strip()
after = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
assert before != after, 'Laptop has not rebooted'
manifest = json.loads((out/'source_before.json').read_text())
assert all(hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest
           for path, digest in manifest.items()), 'Source changed across laptop reboot'
adb = str(Path.home()/'.local/share/android-sdk/platform-tools/adb')
deadline = time.monotonic()+240
errors = []
while time.monotonic() < deadline:
    try:
        states = subprocess.check_output(['systemctl', '--user', 'is-active',
            'adam-backend', 'adam-ollama'], text=True, timeout=10).splitlines()
        assert states == ['active', 'active'], states
        devices = subprocess.check_output([adb, 'devices'], text=True, timeout=15)
        assert '5200488e4fd8b481\tdevice' in devices, devices
        subprocess.run([adb, 'shell', 'am', 'start', '-n',
            'com.example.apptest/.MainActivity'], check=True, capture_output=True, timeout=15)
        with urllib.request.urlopen('http://127.0.0.1:8008/status', timeout=5) as response:
            status = json.load(response)
        assert status.get('camera_active'), 'No camera packets after laptop reboot'
        sockets = subprocess.check_output(['ss', '-nt'], text=True, timeout=5)
        assert any(':8765' in line and '192.168.42.129:' in line
                   for line in sockets.splitlines()), 'Tablet WebSocket not reconnected'
        result = {'verdict': 'PASS', 'boot_before': before, 'boot_after': after,
                  'services': states, 'adb': devices, 'backend_status': status,
                  'scope': 'OS boot, service autostart, camera and authorized tablet; acoustic smoke separate'}
        (out/'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
        print(json.dumps(result, ensure_ascii=False), flush=True)
        break
    except Exception as exc:
        errors.append(str(exc))
        time.sleep(5)
else:
    (out/'result.json').write_text(json.dumps({'verdict':'CHANGES_REQUIRED',
        'boot_before':before, 'boot_after':after, 'errors':errors}, indent=2))
    raise SystemExit('Boot recovery checks failed; see result.json')
