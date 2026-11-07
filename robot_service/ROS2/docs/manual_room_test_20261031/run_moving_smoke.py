"""End-to-end commands through the same backend as the manual GUI."""
import csv,json,math,os,queue,subprocess,sys,threading,time
from pathlib import Path
from gz.transport13 import Node
from gz.msgs10.pose_v_pb2 import Pose_V
ROOT=Path(__file__).resolve().parent;ROS=ROOT.parents[1];events=queue.Queue();last={};records=[];session=None;truth={};lock=threading.Lock()
gz=Node()
def pose(m):
 for p in m.pose:
  if p.name=='adam_robot':
   with lock:truth.update(x=p.position.x,y=p.position.y,z=p.position.z,received=time.monotonic())
gz.subscribe(Pose_V,'/world/iuh_x03_world/dynamic_pose/info',pose)
cmd=[sys.executable,str(ROS/'scripts/manual_room_test.py'),'--cli','--json-events','--output-root',str(ROOT/'moving_sessions')]
log=(ROOT/'moving_backend.log').open('w');err=(ROOT/'moving_stderr.log').open('w');proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,text=True,bufsize=1)
def read():
 for line in proc.stdout:
  log.write(line);log.flush()
  try:events.put(json.loads(line))
  except json.JSONDecodeError:pass
threading.Thread(target=read,daemon=True).start()
def wait(predicate,seconds=120):
 global last,session
 end=time.monotonic()+seconds
 while time.monotonic()<end:
  if proc.poll() is not None:raise RuntimeError('Backend exited '+str(proc.returncode)+'; see smoke_stderr.log')
  try:e=events.get(timeout=.2)
  except queue.Empty:continue
  if e['type']=='snapshot':last=e
  if e['type']=='session':session=e['output_dir']
  if e['type']=='job_finished':records.append(e['record']);print('RESULT',e['record']['destination_id'],e['record']['nav2_status'],'valid',e['record']['measurement_valid'],'xy',e['record']['xy_cm'],flush=True)
  if e['type']=='error':print('BACKEND',e['message'],flush=True)
  if predicate(e):return e
 raise TimeoutError('Timed out; last state '+str(last))
def send(text):print('COMMAND',text,flush=True);proc.stdin.write(text+'\n');proc.stdin.flush()
try:
 wait(lambda e:e['type']=='snapshot' and e['ready'] and e['data_ready'] and not e['busy'],100)
 send('go ptn_nha_may_thong_minh/west')
 first=wait(lambda e:e['type']=='snapshot' and e['phase']=='RUNNING' and e['feedback'].get('distance_remaining_m',0)>15,45)
 distance=first['feedback']['distance_remaining_m']
 wait(lambda e:e['type']=='snapshot' and e['phase']=='RUNNING' and 5<e['feedback'].get('distance_remaining_m',1e6)<distance-1.,70)
 send('home')
 canceled=wait(lambda e:e['type']=='job_finished' and e['record']['destination_id']=='ptn_nha_may_thong_minh/west',80)['record'];assert canceled['nav2_status']=='CANCELED' and canceled['cancel_reason']=='home'
 home=wait(lambda e:e['type']=='job_finished' and e['record']['destination_id']=='home',180)['record'];assert home['nav2_status']=='SUCCEEDED' and home['measurement_valid']
 with lock:actual=dict(truth)
 assert time.monotonic()-actual['received']<1
 for axis in ['x','y','z']:assert abs(100*actual[axis]-home['actual_'+axis+'_cm'])<.02,(axis,actual,home)
 rows=list(csv.DictReader((Path(session)/'results.csv').open(encoding='utf-8-sig')));assert len(rows)==2
 for row in rows:
  for axis in ['x','y','z']:assert abs(float(row['actual_'+axis+'_cm'])-float(row['target_'+axis+'_cm'])-float(row['d'+axis+'_cm']))<1e-8
 history=[json.loads(x) for x in (Path(session)/'events.jsonl').read_text().splitlines()];measure_index=next(i for i,e in enumerate(history) if e['kind']=='measurement' and e['record']['test_id']==1);home_send=next(i for i,e in enumerate(history) if e['kind']=='send' and e['test_id']==2);assert measure_index<home_send
 summary={'verdict':'PASS','session':session,'records':records,'home_sent_after_cancel_measurement':True,'independent_gazebo_pose_matches':True,'csv_math_checks':'PASS','translation_confirmed_by_nav2_feedback':True}
 (ROOT/'moving_result.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n');send('quit');proc.wait(timeout=15);assert proc.returncode==0;print('SMOKE PASS',session,flush=True)
finally:
 if proc.poll() is None:
  send('quit')
  try:proc.wait(timeout=20)
  except subprocess.TimeoutExpired:proc.terminate()
 gz.unsubscribe('/world/iuh_x03_world/dynamic_pose/info');log.close();err.close()
