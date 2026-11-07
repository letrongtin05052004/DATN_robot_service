import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from dynamic_scenarios import scenario,validate
from dynamic_speed_guard import Tracker,risk_limit,clusters

class DynamicRoutes(unittest.TestCase):
 def test_routes_stay_inside_measured_hallways(self):
  for case in ['crossing','opposing','balcony']:
   self.assertEqual(validate(scenario(case))['case'],case)
 def test_loop_closes_without_jump(self):
  s=scenario('crossing',True);self.assertEqual(s['waypoints'][0][1:],s['waypoints'][-1][1:])
  s['waypoints'][-1][2]-=.1
  with self.assertRaises(ValueError):validate(s)
 def test_speed_or_wall_violation_is_rejected(self):
  s=scenario('crossing');s['waypoints'][1][0]=.1
  with self.assertRaises(ValueError):validate(s)
  s=scenario('crossing');s['waypoints'][0][2]=12.2
  with self.assertRaises(ValueError):validate(s)
 def test_unverified_loops_are_rejected(self):
  with self.assertRaises(ValueError):scenario('balcony',True)

class PredictiveLimits(unittest.TestCase):
 def test_curved_surface_center_is_view_independent_and_walls_rejected(self):
  import math
  arc=[(2+.22*math.cos(i*.05),3+.22*math.sin(i*.05)) for i in range(10,40)]
  result=clusters(arc);self.assertEqual(len(result),1)
  self.assertAlmostEqual(result[0][0],2,places=6);self.assertAlmostEqual(result[0][1],3,places=6)
  self.assertEqual(clusters([(1+i*.02,2) for i in range(20)]),[])
 def test_circle_to_rotated_footprint_clearance(self):
  import math
  from test_dynamic_navigation import circle_clearance
  self.assertAlmostEqual(circle_clearance({'x':0,'y':0,'yaw':0},{'x':1,'y':0}),.51)
  self.assertAlmostEqual(circle_clearance({'x':0,'y':0,'yaw':math.pi/2},{'x':1,'y':0}),.52)
  self.assertLess(circle_clearance({'x':0,'y':0,'yaw':0},{'x':.1,'y':0}),0)
 def test_crossing_and_opposing_limits(self):
  limit,_=risk_limit((0,0,0),(.6,0),[(1.35,.8,0,-.4,.6)])
  self.assertEqual(limit,.08)
  limit,_=risk_limit((0,0,0),(.6,0),[(2.,0,-.3,0,.6)])
  self.assertEqual(limit,.001)
 def test_yield_remains_when_robot_has_braked(self):
  self.assertEqual(risk_limit((0,0,0),(0,0),[(1.5,.2,-.3,0,1.)])[0],.001)
 def test_far_approaching_person_slows_without_indefinite_near_stop(self):
  self.assertEqual(risk_limit((0,0,0),(0,0),[(4.,.4,-.3,0,1.)])[0],.30)
 def test_static_receding_or_unconfirmed_tracks_do_not_limit(self):
  self.assertEqual(risk_limit((0,0,0),(.6,0),[(1,0,0,0,2)])[0],0)
  self.assertEqual(risk_limit((0,0,0),(.6,0),[(1,0,0,-.4,.1)])[0],0)
  self.assertEqual(risk_limit((0,0,0),(.6,0),[(2,2,.4,.4,1)])[0],0)
 def test_tracker_uses_odom_compensated_motion_and_resets_on_rewind(self):
  t=Tracker()
  for i in range(10):p=t.update(i*.1,[(1.,2.)])
  self.assertAlmostEqual(p[0][2],0);self.assertAlmostEqual(p[0][3],0)
  t=Tracker()
  for i in range(10):p=t.update(i*.1,[(1.,2.-.4*i*.1)])
  self.assertAlmostEqual(p[0][3],-.4,delta=.04)
  p=t.update(0,[(1,2)]);self.assertEqual(p[0][4],0)
 def test_brief_occlusion_preserves_confirmation_age(self):
  t=Tracker();t.update(0,[(1,2)]);t.update(.1,[(1,1.97)]);t.update(.2,[])
  p=t.update(.3,[(1,1.91)]);self.assertEqual(len(p),1);self.assertAlmostEqual(p[0][4],.3)
  self.assertEqual(t.update(.8,[]),[])
 def test_confirmed_parked_body_kept_only_while_scan_surface_present(self):
  import math
  t=Tracker();t.update(0,[(1,2)]);t.tracks[0]['was_moving']=True
  arc=[(1+.22*math.cos(i*.1),2+.22*math.sin(i*.1)) for i in range(-5,6)]
  p=t.update(.6,[],arc,(3,2));self.assertEqual(len(p),1)
  self.assertEqual(t.update(1.1,[],(),(3,2)),[])

if __name__=='__main__':unittest.main()
