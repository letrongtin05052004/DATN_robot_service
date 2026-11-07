"""Operator actions must be asynchronous and confirmed by fresh model state."""
import json,math,queue,sys,tempfile,threading,time,unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from dynamic_dashboard import PedestrianControl
from dynamic_speed_guard import clusters
from dynamic_scenarios import scenario
from pedestrian_model import human_links

class Controls(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.hold=threading.Event();self.hold.set();self.calls=[];self.control=None
  parent=self
  class RPC:
   def call(self,op,**kw):
    parent.calls.append((op,kw));parent.hold.wait(timeout=2)
    if op=='scene':return [{'name':'adam_dynamic_crossing','appearance':'person'}]
    if op=='enable':
     def reply():
      time.sleep(.06);parent.control._telemetry(SimpleNamespace(data=[1.,1.,5.75,11.,0.,0.,float(kw['enabled']),0.,1.,0.]))
     threading.Thread(target=reply,daemon=True).start()
    return True
   def close(self):pass
  self.control=PedestrianControl(self.tmp.name,rpc_factory=RPC)
  self.wait(lambda:not self.control.snapshot()['busy'])
 def tearDown(self):self.hold.set();self.control.close();self.tmp.cleanup()
 def wait(self,p):
  end=time.monotonic()+3
  while time.monotonic()<end:
   if p():return
   time.sleep(.01)
  self.fail('Timed out')
 def test_request_returns_without_waiting_for_rpc_and_rejects_double_click(self):
  self.hold.clear();t=time.monotonic();self.assertTrue(self.control.request('resume'));self.assertLess(time.monotonic()-t,.05)
  self.assertFalse(self.control.request('pause'));self.assertIsNone(self.control.snapshot()['active'])
  self.hold.set();self.wait(lambda:not self.control.snapshot()['busy']);self.assertTrue(self.control.snapshot()['active'])
 def test_pause_requires_new_telemetry_and_does_not_remove(self):
  self.control._telemetry(SimpleNamespace(data=[1.,1.,5.75,11.,0.,0.,1.,0.,1.,0.]))
  self.assertTrue(self.control.request('pause'));self.wait(lambda:not self.control.snapshot()['busy'])
  self.assertFalse(self.control.snapshot()['active']);self.assertTrue(self.control.snapshot()['present'])
  self.assertFalse(any(op=='remove' for op,_ in self.calls))
 def test_stale_telemetry_is_not_displayed_as_running(self):
  self.control._telemetry(SimpleNamespace(data=[1.,1.,5.75,11.,0.,0.,1.,0.,1.,0.]));self.control.received-=3
  self.assertFalse(self.control.snapshot()['fresh']);self.assertIsNone(self.control.snapshot()['active'])
 def test_remove_resets_status(self):
  self.control.request('remove');self.wait(lambda:not self.control.snapshot()['busy']);self.assertFalse(self.control.snapshot()['present'])

class BackendGate(unittest.TestCase):
 def setUp(self):
  from manual_room_test import Backend
  self.b=Backend.__new__(Backend);b=self.b;self.count=1
  def pubs(topic):return [SimpleNamespace(node_name='collision_monitor')] if topic=='/cmd_vel' else [SimpleNamespace(node_name='adam_dynamic_speed_guard') for _ in range(self.count)]
  b.node=SimpleNamespace(get_publishers_info_by_topic=pubs,get_clock=lambda:SimpleNamespace(now=lambda:SimpleNamespace(nanoseconds=100000000000)),get_node_names=lambda:['amcl','adam_dynamic_speed_guard'])
  b.dynamic_guard_received=time.monotonic();b.dynamic_guard_sim=100.;b.costmap_refresh_needed=False;b.costmap_refresh=None;b.map_verified=True;b.world_verified=True;b.nav=SimpleNamespace(server_is_ready=lambda:True);b.clock_received=time.monotonic();b.tf=SimpleNamespace(can_transform=lambda *a:True);b.rclpy=SimpleNamespace(time=SimpleNamespace(Time=lambda:None));b.states={'controller':3};b.state_clients={'controller':None}
 def test_single_fresh_guard_allows_ready(self):self.assertTrue(self.b.nav_ready())
 def test_two_guards_with_same_node_name_block_navigation(self):
  self.count=2;self.assertFalse(self.b.nav_ready())
 def test_missing_guard_blocks_navigation(self):
  self.count=0;self.assertFalse(self.b.nav_ready())


class HumanGeometry(unittest.TestCase):
 def test_human_profile_preserves_closed_route_and_conservative_radius(self):
  p=scenario('crossing',True,person=True);self.assertEqual(p['radius_m'],.25);self.assertEqual(p['appearance'],'person');self.assertEqual(p['waypoints'][0][1:],p['waypoints'][-1][1:])
  body,limbs=human_links();self.assertIn('human_head',body)
  for limb in ['left_leg','right_leg','left_arm','right_arm']:self.assertIn('name="'+limb+'"',limbs)
 def test_recorded_noisy_leg_pair_is_not_dropped(self):
  fixtures=json.loads((Path(__file__).parent/'fixtures/pedestrian_leg_scans.json').read_text())
  for frame in fixtures:
   result=clusters(frame['points']);self.assertTrue(result,frame['sim_s'])
   self.assertTrue(any(1.9<x<2.3 and -1.55<y<-.9 for x,y in result))
 def test_two_curved_legs_are_one_center(self):
  points=[]
  for y in [1.915,2.085]:
   points.extend([(1+.067*math.cos(a*.08),y+.067*math.sin(a*.08)) for a in range(23,55)])
   points.append(None)
  result=clusters(points,(0,2));self.assertEqual(len(result),1);self.assertAlmostEqual(result[0][0],1,places=6);self.assertAlmostEqual(result[0][1],2,places=6)

if __name__=='__main__':unittest.main()
