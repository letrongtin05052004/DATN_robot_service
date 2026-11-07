#!/usr/bin/env python3
import json,math,os,queue,sys,tempfile,unittest
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from adam_manual_core import Coordinator,Recorder,destinations,error_row,angle_delta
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
