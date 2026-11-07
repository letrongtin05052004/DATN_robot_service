"""Exercise real dashboard Backend command queue, leave one paused pedestrian."""
import json,os,pathlib,queue,subprocess,threading,time
ROOT=pathlib.Path(__file__).resolve().parents[2];DOC=pathlib.Path(__file__).resolve().parent
p=subprocess.Popen(['python3','scripts/manual_room_test.py','--cli','--json-events'],cwd=ROOT,env=os.environ,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=(DOC/'backend_controls.stderr').open('w'),text=True,bufsize=1)
q=queue.Queue();events=[];last={};session=None

def reader():
 for line in p.stdout:
  try:q.put(json.loads(line))
  except ValueError:pass
threading.Thread(target=reader,daemon=True).start()
def wait(predicate,seconds=25):
 global last,session
 end=time.monotonic()+seconds
 while time.monotonic()<end:
  try:e=q.get(timeout=.1)
  except queue.Empty:
   if p.poll() is not None:raise RuntimeError('Backend exited '+str(p.returncode))
   continue
  events.append(e)
  if e['type']=='snapshot':last=e
  if e['type']=='session':session=e['output_dir']
  if predicate():return
 raise TimeoutError(str(last.get('pedestrian')))
def send(cmd):p.stdin.write(cmd+'\n');p.stdin.flush()
try:
 wait(lambda:last.get('ready') and last.get('data_ready') and last.get('pedestrian',{}).get('present') is False and not last['pedestrian']['busy'])
 send('person spawn');wait(lambda:last.get('pedestrian',{}).get('appearance')=='person' and last['pedestrian']['fresh'] and not last['pedestrian']['busy'])
 send('person resume');wait(lambda:last.get('pedestrian',{}).get('active') is True and not last['pedestrian']['busy'])
 send('person pause');wait(lambda:last.get('pedestrian',{}).get('active') is False and not last['pedestrian']['busy'])
 result={'status':'PASS','session':session,'final_pedestrian':last['pedestrian'],'nav_ready':last['ready'],'robot_actual':last['actual'],'navigation_sent':False}
 send('quit');p.wait(timeout=20)
 assert p.returncode==0,p.returncode
 (DOC/'backend_controls.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
finally:
 (DOC/'backend_control_events.json').write_text(json.dumps(events)+'\n')
 if p.poll() is None:
  send('quit')
  try:p.wait(timeout=20)
  except subprocess.TimeoutExpired:p.terminate()
