"""Restart only our verified navigation group with ADAM stationary."""
import sys,json,pathlib,os,signal,time,subprocess
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'))
from crowd_scenarios import fresh_robot
for proc in pathlib.Path('/proc').iterdir():
 if not proc.name.isdigit():continue
 try:
  args=(proc/'cmdline').read_bytes().split(b'\0')
  if len(args)>1 and any(args[1].decode().endswith('/'+name) or args[1].decode()==name for name in ['test_dynamic_navigation.py','test_random_crowd_navigation.py','manual_room_test.py']):
   raise RuntimeError('Close/cancel the active dashboard/test before restarting navigation: '+proc.name)
 except (FileNotFoundError,PermissionError):pass
print('Stationary:',fresh_robot(),flush=True)
p=pathlib.Path(__file__).resolve().parent;d=json.loads((p/'runtime.json').read_text());pid=d['navigation']
cmd=pathlib.Path(f'/proc/{pid}/cmdline').read_bytes().decode()
assert 'mapping_navigation.launch.py' in cmd and os.getpgid(pid)==pid
os.killpg(pid,signal.SIGINT)
for _ in range(150):
 if not pathlib.Path(f'/proc/{pid}').exists():break
 time.sleep(.1)
else:raise RuntimeError('Previous navigation group still alive')
revision=sys.argv[1];f=(p/f'navigation_{revision}.log').open('w')
r=subprocess.Popen(['ros2','launch','adam_bringup','mapping_navigation.launch.py'],stdout=f,stderr=subprocess.STDOUT,start_new_session=True,cwd=ROOT)
d['navigation']=r.pid;d['revision']=revision;(p/'runtime.json').write_text(json.dumps(d,indent=2)+'\n');print(d,flush=True)
