import os,sys,signal,time,json
from pathlib import Path
required={b'ROS_DOMAIN_ID=76',b'GZ_PARTITION=adam_avoidance_ceiling_20261103'}
def identify(pid):
 try:
  p=Path('/proc')/str(pid)
  if not required.issubset(set((p/'environ').read_bytes().split(b'\0'))):return None
  stat=(p/'stat').read_text().split(') ',1)[1].split()
  return stat[19],(p/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace')
 except (OSError,IndexError):return None
owned={int(p.name):identify(int(p.name)) for p in Path('/proc').iterdir() if p.name.isdigit() and int(p.name)!=os.getpid()}
owned={p:v for p,v in owned.items() if v is not None}
print(json.dumps({'owned':[{'pid':p,'start_ticks':v[0],'command':v[1][:150]} for p,v in owned.items()]}),flush=True)
if len(sys.argv)<2 or sys.argv[1]!='stop':raise SystemExit(0)
for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGKILL):
 for p,v in owned.items():
  current=identify(p)
  if current is not None and current[0]==v[0]:
   try:os.kill(p,sig)
   except ProcessLookupError:pass
 if sig!=signal.SIGKILL:time.sleep(2)
remaining=[p for p,v in owned.items() if identify(p) is not None and identify(p)[0]==v[0]]
print(json.dumps({'remaining':remaining}),flush=True)
