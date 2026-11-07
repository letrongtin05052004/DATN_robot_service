#!/usr/bin/env python3
import json,math,os,queue,sys,tempfile,unittest
from types import SimpleNamespace
from unittest import mock
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from adam_manual_core import Coordinator,Recorder,StallWatchdog,CostmapRefreshGate,refresh_after_home,destinations,error_row,angle_delta
try:
 from rcl_interfaces.srv import GetParameters
 from lifecycle_msgs.srv import GetState
 ROS_MSGS=True
except ImportError:ROS_MSGS=False


class FakeFuture:
 def __init__(self):self.callbacks=[];self.result_value=None
 def add_done_callback(self,callback):self.callbacks.append(callback)
 def result(self):return self.result_value


class FakeClient:
 def __init__(self):self.calls=0;self.removed=[];self.future=None
 def service_is_ready(self):return True
 def call_async(self,request):self.calls+=1;self.future=FakeFuture();return self.future
 def remove_pending_request(self,future):self.removed.append(future)
REG=ROOT/'src/adam_bringup/config/iuh_x03_waypoints.yaml'

class ManualCore(unittest.TestCase):
 def setUp(self):
  self.dest=destinations(yaml.safe_load(REG.read_text()));self.home=self.dest['home'];self.room=self.dest['giao_vu_khoa'];self.flow=Coordinator(self.home)
 def test_units_and_wrap(self):
  target={'x':1.,'y':2.,'z':0.,'yaw':math.radians(359)};actual={'x':1.1,'y':1.8,'z':.001,'yaw':math.radians(1)};e=error_row(target,actual)
  self.assertAlmostEqual(e['dx_cm'],10);self.assertAlmostEqual(e['dy_cm'],-20);self.assertAlmostEqual(e['dz_cm'],.1);self.assertAlmostEqual(e['yaw_error_deg'],2);self.assertFalse(e['axis_15_pass'])
 def test_invalid_not_zero(self):
  e=error_row(self.room,None);self.assertIsNone(e['xy_cm']);self.assertIsNone(e['dx_cm']);self.assertIsNone(e['axis_15_pass'])
  with self.assertRaises(ValueError):error_row(self.room,{'x':math.nan,'y':0,'z':0,'yaw':0})
 def test_registry_has_alternate_and_home(self):
  self.assertIn('ptn_nha_may_thong_minh/west',self.dest);self.assertEqual(self.home['x'],8);self.assertEqual(self.home['y'],10.5)
 def test_wrong_frame_rejected(self):
  r=yaml.safe_load(REG.read_text());r['frame_id']='odom'
  with self.assertRaises(ValueError):destinations(r)
 def test_no_second_goal(self):
  self.assertEqual(self.flow.start(self.room)[0][0],'send');self.assertEqual(self.flow.start(self.home)[0][0],'message')
 def test_home_before_handle_waits_and_cancels(self):
  self.flow.start(self.room);self.assertEqual(self.flow.home_request(),[]);handle=object();e=self.flow.accepted(1,handle)
  self.assertEqual([k for k,v in e],['watch_result','cancel']);self.assertEqual(self.flow.current['target']['id'],self.room['id']);self.assertEqual(self.flow.phase,'CANCELLING')
 def test_home_during_motion_waits_result_and_measurement(self):
  self.flow.start(self.room);handle=object();self.flow.accepted(1,handle)
  self.assertEqual(self.flow.home_request(),[('cancel',handle)]);self.assertEqual(self.flow.home_request(),[])
  self.flow.cancel_reply(True);self.assertEqual(self.flow.current['target']['id'],self.room['id'])
  self.assertEqual(self.flow.result(1,{'status':'CANCELED'})[0][0],'measure');self.assertEqual(self.flow.phase,'MEASURING')
  e=self.flow.measured();self.assertEqual(e[0][0],'send');self.assertEqual(self.flow.current['target']['id'],'home');self.assertEqual(self.flow.current['id'],2)
 def test_denied_cancel_does_not_send_home(self):
  self.flow.start(self.room);handle=object();self.flow.accepted(1,handle);self.flow.home_request();self.flow.cancel_reply(False)
  self.assertEqual(self.flow.phase,'CANCELLING');self.assertEqual(self.flow.current['id'],1);self.assertEqual(self.flow.home_request(),[('cancel',handle)])
 def test_late_cancel_reply_does_not_touch_new_goal(self):
  self.flow.start(self.room);self.flow.accepted(1,object());self.flow.home_request();self.flow.result(1,{'status':'CANCELED'});self.flow.measured();phase=self.flow.phase
  self.assertEqual(self.flow.cancel_reply(False,serial=1),[]);self.assertEqual(self.flow.phase,phase)
 def test_stop_revokes_queued_home_and_close_can_be_revoked(self):
  self.flow.start(self.room);self.flow.accepted(1,object());self.flow.home_request();self.flow.stop_request();self.flow.result(1,{'status':'CANCELED'});self.assertEqual(self.flow.measured(),[])
  self.flow.start(self.room);self.flow.accepted(2,object());self.flow.stop_request(close=True);self.flow.home_request();self.assertFalse(self.flow.closing);self.assertTrue(self.flow.pending_home)
 def test_cancelled_and_stale_records_retained(self):
  with tempfile.TemporaryDirectory() as tmp:
   rec=Recorder(Path(tmp)/'session',{});job={'id':1,'target':self.room};row=rec.record(job,{'status':'CANCELED'},dict(x=8,y=10.5,z=0,yaw=math.pi,sim_s=1),{'note':'SETTLED_GAZEBO','age':.1},'now')
   self.assertEqual(row['accuracy_result'],'KHONG_CHAM_DIEM');self.assertGreater(row['xy_cm'],100)
   stale=rec.record({'id':2,'target':self.home},{'status':'SUCCEEDED'},None,{'note':'STALE'},'now');rec.close()
   self.assertFalse(stale['measurement_valid']);self.assertIsNone(stale['dx_cm']);self.assertEqual(stale['accuracy_result'],'THIEU_DATA');self.assertEqual(len(json.loads((Path(tmp)/'session/results.json').read_text())),2)
 def test_auto_home_keeps_reason_waits_terminal_then_measure(self):
  self.flow.start(self.room);handle=object();self.flow.accepted(1,handle)
  self.assertEqual(self.flow.home_request(reason='blocked_20s_auto_home'),[('cancel',handle)])
  self.assertEqual(self.flow.intent,'blocked_20s_auto_home');self.assertEqual(self.flow.current['target']['id'],self.room['id'])
  self.flow.result(1,{'status':'CANCELED'});self.assertEqual(self.flow.phase,'MEASURING')
  self.assertEqual(self.flow.measured()[0][0],'send');self.assertEqual(self.flow.current['target']['id'],'home')
 def test_user_stop_revokes_automatic_home(self):
  self.flow.start(self.room);self.flow.accepted(1,object());self.flow.home_request(reason='blocked_20s_auto_home')
  self.flow.stop_request();self.flow.result(1,{'status':'CANCELED'});self.assertEqual(self.flow.measured(),[])
  self.assertIsNone(self.flow.current);self.assertFalse(self.flow.pending_home)
 def test_blocked_home_stops_without_loop(self):
  self.flow.start(self.home);self.flow.accepted(1,object());self.flow.stop_request(reason='auto_home_blocked')
  self.assertEqual(self.flow.intent,'auto_home_blocked');self.flow.result(1,{'status':'CANCELED'})
  self.assertEqual(self.flow.measured(),[]);self.assertFalse(self.flow.pending_home)


class StallPolicy(unittest.TestCase):
 def setUp(self):self.guard=StallWatchdog()
 def sample(self,t,p=(1.,2.),distance=5.,key=1):return self.guard.update(key,t,p,distance)
 def test_deadline_and_latch(self):
  self.assertEqual(self.sample(10)['state'],'ARMED');self.assertFalse(self.sample(29.99)['trigger'])
  hit=self.sample(30);self.assertTrue(hit['trigger']);self.assertEqual(hit['anchor_sim_s'],10)
  self.assertFalse(self.sample(31)['trigger'])
 def test_progress_resets_only_when_exceeding_radius(self):
  self.sample(0,(0.,0.));self.assertFalse(self.sample(10,(.2,0.))['trigger'])
  r=self.sample(19,(.21,0.));self.assertEqual(r['state'],'PROGRESSED');self.assertEqual(r['elapsed_s'],0)
  self.assertFalse(self.sample(38,(.21,0.))['trigger']);self.assertTrue(self.sample(39,(.21,0.))['trigger'])
 def test_back_and_forth_does_not_accumulate_distance(self):
  self.sample(0)
  for t in range(1,20):self.assertFalse(self.sample(t,(1.+(.1 if t%2 else -.1),2.))['trigger'])
  self.assertTrue(self.sample(20)['trigger'])
 def test_paused_simulation_does_not_advance(self):
  self.sample(3)
  for _ in range(100):self.assertEqual(self.sample(3)['elapsed_s'],0.)
 def test_clock_rewind_and_new_job_start_new_window(self):
  self.sample(100);self.assertEqual(self.sample(1)['elapsed_s'],0.)
  self.assertFalse(self.sample(20)['trigger']);self.assertEqual(self.sample(21,key=2)['elapsed_s'],0.)
 def test_missing_data_near_goal_and_nonfinite_reset_window(self):
  self.sample(0);self.assertEqual(self.sample(19,None)['state'],'NO_DATA')
  self.assertEqual(self.sample(30)['elapsed_s'],0.)
  self.assertEqual(self.sample(49,distance=.1)['state'],'NEAR_GOAL')
  self.assertEqual(self.sample(50)['elapsed_s'],0.)
  self.assertEqual(self.sample(60,(math.nan,2))['state'],'NO_DATA')
 def test_idle_clears_armed_window(self):
  self.sample(0);self.assertEqual(self.sample(19,key=None)['state'],'IDLE')
  self.assertEqual(self.sample(40)['elapsed_s'],0.)
 def test_bt_retries_without_spin_backup_or_clearing(self):
  import xml.etree.ElementTree as ET
  tree=ET.parse(ROOT/'src/adam_bringup/config/nav_to_pose_stall_watchdog.xml')
  self.assertIsNotNone(tree.find('.//ComputePathToPose'));self.assertIsNotNone(tree.find('.//FollowPath'))
  self.assertTrue(all(float(w.get('wait_duration'))<=.25 for w in tree.findall('.//Wait')))
  self.assertIsNone(tree.find('.//PathLongerOnApproach'))
  self.assertIsNone(tree.find('.//ControllerSelector'))
  self.assertEqual(tree.find('.//RateController').get('hz'),'2.0')
  for tag in ['Spin','BackUp','ClearEntireCostmap']:self.assertIsNone(tree.find('.//'+tag))

class HomeRefreshPolicy(unittest.TestCase):
 def test_only_successful_home_triggers_refresh(self):
  home={'target':{'id':'home'}};room={'target':{'id':'ptn_co_dien_tu'}}
  self.assertTrue(refresh_after_home(home,{'status':'SUCCEEDED'}))
  self.assertFalse(refresh_after_home(room,{'status':'SUCCEEDED'}))
  for status in ['CANCELED','ABORTED','REJECTED','INTERRUPTED']:
   self.assertFalse(refresh_after_home(home,{'status':status}))
 def test_both_acknowledgments_required_even_with_recent_grids(self):
  g=CostmapRefreshGate(0);g.acknowledge('local',100)
  self.assertEqual(g.status(1,104,{'local':104,'global':104},104)[0],'CLEARING')
  g.acknowledge('global',101)
  self.assertEqual(g.status(2,104,{'local':104,'global':104},104)[0],'READY')
 def test_stale_scan_or_one_stale_grid_keeps_gate_closed(self):
  g=CostmapRefreshGate(0);g.acknowledge('local',100);g.acknowledge('global',100)
  self.assertEqual(g.status(1,102,{'local':102,'global':102},100)[0],'REBUILDING')
  self.assertEqual(g.status(2,102,{'local':99,'global':102},102)[0],'REBUILDING')
  self.assertEqual(g.status(3,102,{'local':102},102)[0],'REBUILDING')
  self.assertEqual(g.status(4,102,{'local':102,'global':102},102)[0],'READY')
 def test_service_error_timeout_and_clock_rewind_cannot_release_gate(self):
  g=CostmapRefreshGate(0);g.fail('service failed')
  self.assertEqual(g.status(1,102,{'local':102,'global':102},102)[0],'FAILED')
  self.assertEqual(CostmapRefreshGate(0).status(10,100,{},None)[0],'FAILED')
  g=CostmapRefreshGate(0);g.acknowledge('local',100);g.acknowledge('global',100)
  self.assertEqual(g.status(1,99,{},None)[0],'FAILED')
 def test_paused_simulation_does_not_accept_pre_clear_frames(self):
  g=CostmapRefreshGate(0);g.acknowledge('local',100);g.acknowledge('global',100)
  self.assertEqual(g.status(5,100,{'local':100,'global':100},100)[0],'REBUILDING')
 def backend(self):
  from types import SimpleNamespace
  from manual_room_test import Backend
  b=Backend.__new__(Backend);b.costmap_refresh=None;b.costmap_refresh_needed=True;b.events=[]
  b.record=SimpleNamespace(event=lambda kind,**kw:b.events.append((kind,kw)));return b
 def test_new_room_command_rejected_until_refresh_succeeds(self):
  b=self.backend();b.command({'command':'go','destination':'ptn_co_dien_tu'})
  self.assertIn('Bấm Về Home',b.message)
  b.costmap_refresh={'pending':True};b.command({'command':'go','destination':'ptn_co_dien_tu'})
  self.assertIn('Đang làm mới',b.message)
 def test_home_after_failure_retries_refresh_without_new_navigation(self):
  b=self.backend();calls=[];b.begin_costmap_refresh=lambda job_id:calls.append(job_id)
  b.command({'command':'home'});self.assertEqual(calls,[None])
 def test_failure_releases_completed_job_but_keeps_motion_gate_closed(self):
  b=self.backend();dest=destinations(yaml.safe_load(REG.read_text()));b.flow=Coordinator(dest['home'])
  b.flow.start(dest['home']);b.flow.accepted(1,object());b.flow.result(1,{'status':'SUCCEEDED'})
  b.costmap_refresh={'job_id':1,'gate':CostmapRefreshGate(0)};b.costmap_grids={};effects=[];b.effects=effects.extend
  b.finish_costmap_refresh('FAILED','timeout')
  self.assertTrue(b.costmap_refresh_needed);self.assertIsNone(b.flow.current)
  self.assertIsNone(b.costmap_refresh);self.assertEqual(effects,[])


@unittest.skipUnless(ROS_MSGS,'ROS service imports required')
class ProbeTimeout(unittest.TestCase):
 def backend(self):
  from manual_room_test import Backend
  b=Backend.__new__(Backend);b.map_client=FakeClient();b.state_clients={'bt_navigator':FakeClient()};b.requesting={};b.map_verified=False;b.map_error='';b.states={};b.world_verified=True
  return b
 def test_lost_requests_timeout_retry_and_late_replies_ignored(self):
  b=self.backend()
  with mock.patch('time.monotonic',return_value=100.):b.probe()
  old_map=b.requesting['map'][1];old_state=b.requesting['bt_navigator'][1]
  self.assertEqual((b.map_client.calls,b.state_clients['bt_navigator'].calls),(1,1))
  b.map_verified=True;b.states['bt_navigator']=3
  with mock.patch('time.monotonic',return_value=104.):b.probe()
  self.assertEqual(b.map_client.removed,[old_map]);self.assertEqual(b.state_clients['bt_navigator'].removed,[old_state])
  new_map=b.requesting['map'][1];new_state=b.requesting['bt_navigator'][1]
  self.assertIsNot(new_map,old_map);self.assertIsNot(new_state,old_state)
  self.assertFalse(b.map_verified);self.assertEqual(b.states['bt_navigator'],0)
  self.assertEqual((b.map_client.calls,b.state_clients['bt_navigator'].calls),(2,2))
  old_map.callbacks[0](old_map);old_state.callbacks[0](old_state)
  self.assertIs(b.requesting['map'][1],new_map);self.assertIs(b.requesting['bt_navigator'][1],new_state)
  new_state.result_value=SimpleNamespace(current_state=SimpleNamespace(id=3))
  new_state.callbacks[0](new_state)
  self.assertEqual(b.states['bt_navigator'],3);self.assertNotIn('bt_navigator',b.requesting)


@unittest.skipUnless(os.environ.get('DISPLAY'),'GUI test requires DISPLAY')
class ManualGUI(unittest.TestCase):
 def test_buttons_use_same_command_queue_home_available_while_busy(self):
  import tkinter as tk
  from manual_room_test import Panel
  root=tk.Tk();root.withdraw();events=queue.Queue();commands=queue.Queue();p=Panel(root,events,commands)
  try:
   entries=destinations(yaml.safe_load(REG.read_text()));events.put({'type':'session','output_dir':'/tmp','destinations':list(entries.values())});p.poll()
   s={'message':'Sẵn sàng','ready':True,'data_ready':True,'busy':False,'external_active':False,'target':None,'actual':None,'output_dir':'/tmp'};p.update_view(s);p.go.invoke();self.assertEqual(commands.get_nowait()['command'],'go')
   s['busy']=True;p.update_view(s);self.assertIn('disabled',p.go.state());p.home.invoke();self.assertEqual(commands.get_nowait()['command'],'home');p.stop.invoke();self.assertEqual(commands.get_nowait()['command'],'stop')
  finally:root.destroy()

if __name__=='__main__':unittest.main()
