#!/usr/bin/env python3
"""Audit existing online random NPCs with Nav2 actions, no direct velocity commands."""
import argparse,json,queue,sys,time,threading,math
from pathlib import Path
from manual_room_test import Backend
from test_dynamic_navigation import Audit
from dynamic_scenarios import TransportClient
from crowd_scenarios import NAMES
ROOT=Path(__file__).resolve().parents[1]

def main():
 import rclpy
 from rclpy.signals import SignalHandlerOptions
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--static',action='store_true');p.add_argument('--run',action='store_true');p.add_argument('--output-dir',type=Path,required=True);p.add_argument('--goals',nargs='+',default=['pho_truong_khoa_b','ptn_do_luong','home']);a=p.parse_args()
 if not a.run:p.error('--run required')
 a.output_dir.mkdir(parents=True,exist_ok=True);rpc=TransportClient();before=rpc.call('scene');names=[m['name'] for m in before if m['name'] in NAMES]
 if not a.static and len(names)<2:raise RuntimeError('Spawn at least two paused crowd models first')
 if a.static and names:raise RuntimeError('Remove crowd before static-only benchmark')
 rclpy.init(signal_handler_options=SignalHandlerOptions.NO);ui=queue.Queue();commands=queue.Queue();b=Backend(argparse.Namespace(registry=ROOT/'install/adam_bringup/share/adam_bringup/config/iuh_x03_waypoints.yaml',output_root=a.output_dir/'sessions',screenshot=None,disable_pedestrian_control=True),ui,commands)
 audits={name:Audit(b) for name in names}
 for name,au in audits.items():au.attach({'name':name,'case':'random_crowd','radius_m':.25});au.phase='outbound'
 samples=[]
 def sample():
  r=b.snapshot();v=b.odom_sample
  if r and v:samples.append({**{k:r[k] for k in ['sim_s','x','y','z','yaw']},'speed_mps':v['linear_speed'],'angular_speed_rps':v['angular_speed'],'test_id':b.flow.current['id'] if b.flow.current else None})
 b.node.create_timer(.05,sample)
 thread=threading.Thread(target=b.run);thread.start();last={};finished=[];report={'goals':[],'names':names,'session':str(b.record.root),'status':'RUNNING'}
 def pump():
  nonlocal last
  try:
   while True:
    e=ui.get_nowait()
    if e['type']=='snapshot':last=e
    elif e['type']=='job_finished':finished.append(e['record']);print('MEASURE',json.dumps(e['record']),flush=True)
  except queue.Empty:pass
 def wait(predicate,timeout,label):
  end=time.monotonic()+timeout;log=time.monotonic()
  while time.monotonic()<end:
   pump()
   if predicate():return
   if time.monotonic()>log:print(label,last.get('message'),flush=True);log=time.monotonic()+15
   time.sleep(.05)
  raise TimeoutError(label+': '+str(last.get('message')))
 def ready():return last.get('ready') and last.get('data_ready') and not last.get('busy') and not last.get('external_active')
 def stop():
  commands.put({'command':'stop'});wait(lambda:not last.get('busy') and not last.get('external_active'),35,'stop')
 try:
  wait(ready,60,'readiness')
  initial=len(finished);commands.put({'command':'home'});wait(lambda:len(finished)>initial,240,'setup Home');wait(ready,60,'setup Home refresh');report['initial_home']=finished[initial]
  if report['initial_home']['nav2_status']!='SUCCEEDED':raise RuntimeError('Home setup failed')
  for name in names:rpc.call('enable',name=name,enabled=True)
  for key in a.goals:
   count=len(finished)
   for au in audits.values():au.target=b.targets[key]
   commands.put({'command':'home'} if key=='home' else {'command':'go','destination':key});end=time.monotonic()+300;log=time.monotonic()
   while len(finished)==count and time.monotonic()<end:
    pump()
    for name,au in audits.items():
     proxy=au.snapshot()
     if proxy and proxy['robot_contacts']>0:raise RuntimeError('Physics contact '+name)
     if au.rows and au.rows[-1]['clearance_m']<.02:raise RuntimeError('Footprint clearance <2cm '+name)
    if time.monotonic()>log:print('GOAL',key,'robot',b.snapshot(),'closest_m',min((au.rows[-1]['clearance_m'] for au in audits.values() if au.rows),default=None),last.get('message'),flush=True);log=time.monotonic()+15
    time.sleep(.05)
   if len(finished)==count:raise TimeoutError('goal '+key)
   row=finished[count];report['goals'].append(row);(a.output_dir/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n');wait(ready,300,'refresh after '+key)
   if row['destination_id']!=key or row['nav2_status']!='SUCCEEDED':raise RuntimeError('Requested goal failed or auto-returned: '+key)
  report['status']='PASS'
 except (Exception,KeyboardInterrupt) as e:
  report.update(status='FAIL',error=repr(e));print('FAIL',repr(e),flush=True);stop()
 finally:
  for name in names:
   try:rpc.call('enable',name=name,enabled=False)
   except Exception:pass
  try:report['people_metrics']={name:au.save(a.output_dir/name) for name,au in audits.items()}
  except Exception as e:
   report.update(status='FAIL',metrics_error=repr(e),people_metrics={})
  report['accuracy_pass']=len(report['goals'])==len(a.goals) and all(r['axis_15_pass'] for r in report['goals'])
  report['min_clearance_m']=min((m['min_conservative_footprint_clearance_m'] for m in report['people_metrics'].values() if m['min_conservative_footprint_clearance_m'] is not None),default=None)
  report['avoidance_pass']=a.static or report['min_clearance_m'] is not None and report['min_clearance_m']>=.10 and all(m['robot_contact_steps']==0 for m in report['people_metrics'].values())
  if report['status']=='PASS' and not (report['accuracy_pass'] and report['avoidance_pass']):report['status']='FAIL'
  if not ready():
   try:stop()
   except Exception:pass
  commands.put({'command':'quit'});thread.join(25)
  for au in audits.values():au.detach()
  if not thread.is_alive():b.close();rclpy.shutdown()
  after=rpc.call('scene');rpc.close();fixed=lambda ss:sorted([m for m in ss if m['name']!='adam_robot' and not m['name'].startswith('adam_dynamic_')],key=lambda m:m['name']);report['static_scene_unchanged']=fixed(before)==fixed(after)
  if not report['static_scene_unchanged']:report['status']='FAIL'
  (a.output_dir/'robot_samples.json').write_text(json.dumps(samples)+'\n')
  (a.output_dir/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n');print('FINAL',report['status'],report.get('error'),report['min_clearance_m'],flush=True)
if __name__=='__main__':main()
