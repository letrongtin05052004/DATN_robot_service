"""Bounded live-service soak; run acoustic workload separately, without restarts."""
import argparse
import json
from pathlib import Path
import subprocess
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--seconds', type=int, default=2700)
args = parser.parse_args()
assert args.seconds >= 2700, 'Acceptance requires at least 45 minutes'
out = ROOT / '.ai-flow/artifacts/checklist_closure_20261027/soak'
out.mkdir(exist_ok=False)
ssh = ['ssh', '-i', str(Path.home()/'.ssh/adam_pi5_ed25519'),
       '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5',
       '-o', 'StrictHostKeyChecking=yes', '-o', 'HostKeyAlias=robot-pi5',
       '-o', 'UserKnownHostsFile='+str(ROOT/'.ai-flow/artifacts/live_setup_20261027/known_hosts'),
       'pi5@192.168.1.121']
remote = '''import json,subprocess,pathlib
units=['audio-service','adam-vision','mosquitto']
states={u:dict(line.split('=',1) for line in subprocess.check_output(['systemctl','show',u,'-p','ActiveState','-p','MainPID','-p','NRestarts'],text=True).splitlines()) for u in units}
print(json.dumps({'services':states,'boot_id':pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip(),'throttle':subprocess.check_output(['vcgencmd','get_throttled'],text=True).strip(),'temperature_c':float(pathlib.Path('/sys/class/thermal/thermal_zone0/temp').read_text())/1000,'available_kb':int(next(x for x in pathlib.Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')).split()[1])}))
'''
samples = []
failures = []
started = time.monotonic()
while True:
    sample = {'elapsed_s': round(time.monotonic()-started, 2), 'epoch': time.time()}
    try:
        services = {}
        for unit in ('adam-backend', 'adam-ollama'):
            data = subprocess.check_output(['systemctl', '--user', 'show', unit,
                '-p', 'ActiveState', '-p', 'MainPID', '-p', 'NRestarts'], text=True, timeout=5)
            services[unit] = dict(line.split('=', 1) for line in data.splitlines())
        sample['services'] = services
        pid = services['adam-backend']['MainPID']
        sample['backend_rss_kb'] = int(next(line for line in Path(f'/proc/{pid}/status').read_text().splitlines() if line.startswith('VmRSS:')).split()[1])
        with urllib.request.urlopen('http://127.0.0.1:8008/status', timeout=5) as response:
            sample['backend_status'] = json.load(response)
        result = subprocess.run([*ssh, '/usr/bin/python3 -'], input=remote,
                                text=True, capture_output=True, check=True, timeout=15)
        sample['pi'] = json.loads(result.stdout)
        assert all(state['ActiveState']=='active' for state in services.values()), 'Laptop service inactive'
        assert all(state['ActiveState']=='active' for state in sample['pi']['services'].values()), 'Pi service inactive'
        assert sample['pi']['throttle']=='throttled=0x0', 'Pi throttled'
        assert sample['pi']['temperature_c'] < 80, 'Pi temperature >=80C'
        assert sample['pi']['available_kb'] > 200000, 'Pi available RAM <200MB'
        first = next((previous for previous in samples if 'pi' in previous and 'error' not in previous), None)
        if first is not None:
            assert services == first['services'], 'Laptop service PID/restart changed'
            assert sample['pi']['services'] == first['pi']['services'], 'Pi service PID/restart changed'
            assert sample['pi']['boot_id'] == first['pi']['boot_id'], 'Pi rebooted during soak'
            assert sample['backend_rss_kb'] - first['backend_rss_kb'] <= 150*1024, 'Backend RSS grew >150MiB'
    except Exception as exc:
        sample['error'] = str(exc)
        failures.append({'elapsed_s': sample['elapsed_s'], 'error': str(exc)})
    samples.append(sample)
    with (out/'samples.jsonl').open('a') as handle:
        handle.write(json.dumps(sample, ensure_ascii=False)+'\n')
    if time.monotonic()-started >= args.seconds:
        break
    time.sleep(min(15, args.seconds-(time.monotonic()-started)))
result = {'verdict': 'PASS' if not failures else 'CHANGES_REQUIRED',
          'duration_s': time.monotonic()-started, 'samples': len(samples),
          'failures': failures, 'scope': 'service stability; acoustic workload evidence evaluated separately'}
(out/'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
print(json.dumps(result, ensure_ascii=False, indent=2))
raise SystemExit(bool(failures))
