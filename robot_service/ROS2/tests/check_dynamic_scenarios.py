import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from dynamic_scenarios import scenario,validate
from dynamic_speed_guard import Tracker,risk_limit,clusters
from test_dynamic_navigation import proactive_metrics,speed_audit,audit_events,_path_ref,initial_map_path,mark_removal,visible_confirmed,track_confirmation,telemetry_coverage,proxy_telemetry_stale,crossing_yield_metrics,path_frame_row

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
 def test_opposing_person_can_stop_and_be_removed_without_new_framework(self):
  stop=scenario('opposing',person=True,stop=True)
  self.assertEqual(stop['appearance'],'person');self.assertEqual(stop['stop_after_s'],1.5)
  self.assertAlmostEqual(stop['waypoints'][-1][1],3.65)
  self.assertGreater(stop['waypoints'][-1][1]-stop['waypoints'][0][1],.3)
  self.assertLessEqual(stop['waypoints'][-1][0],stop['stop_after_s']+1e-9)
  remove=scenario('opposing',person=True,remove_after_s=2.)
  self.assertEqual(remove['remove_after_s'],2.)
  with self.assertRaises(ValueError):validate(scenario('opposing',remove_after_s=-1.))

 def test_north_destination_cli_has_a_and_b_default_a(self):
  src=(Path(__file__).resolve().parents[1]/'scripts/test_dynamic_navigation.py').read_text()
  self.assertIn("'--north-destination'",src)
  self.assertIn("choices=['pho_truong_khoa_a','pho_truong_khoa_b']",src)
  self.assertIn("default='pho_truong_khoa_a'",src)
  self.assertIn('a.north_destination',src)

class PathReference(unittest.TestCase):
 def test_nearest_segment_projection_on_collinear_path(self):
  path=[(0.,0.),(2.,0.),(4.,0.)]
  robot=_path_ref(path,3.,0.);person=_path_ref(path,1.,0.)
  self.assertAlmostEqual(robot[2],3.);self.assertAlmostEqual(robot[3],0.)
  self.assertAlmostEqual(person[2],1.);self.assertAlmostEqual(person[3],0.)
 def test_initial_path_must_be_map_frame_and_before_goal(self):
  plans=[{'frame':'odom','points':[[9.,9.],[8.,8.]]},
         {'frame':'map','phase':'after_goal','points':[[7.,7.],[6.,6.]]},
         {'frame':'map','phase':'outbound','points':[[1.,1.],[2.,2.]]}]
  self.assertEqual(initial_map_path(plans),[[1.,1.],[2.,2.]])
  self.assertIsNone(initial_map_path([]))

class AvoidanceMetrics(unittest.TestCase):
 def rows(self,shift=True,speed=.8,contact=1,leave_at=None,offset=0.,shift_at=1.,robot_contacts=0):
  out=[]
  for i in range(81):
   t=i*.1;x=1+speed*max(0.,t-1.)
   y=offset+(min(.25,.5*max(0.,t-shift_at)) if shift else 0.)
   py=.9 if leave_at is not None and t>=leave_at else 0.
   out.append({'sim_s':t,'proxy_sim_s':t,'proxy_elapsed':max(0.,t-1.),'proxy_active':int(t>=1.),'x':x,'y':y,'yaw':0.,'proxy_x':3.,'proxy_y':py,'proxy_done':0,'contact_available':contact,'robot_contacts':robot_contacts,'clearance_m':.3,'speed_mps':speed,'goal_distance_m':max(0.,10.-x),'nav_v':speed,'final_v':speed})
  return out
 def test_waiting_for_person_to_leave_is_not_proactive_pass(self):
  r=proactive_metrics(self.rows(shift=False),[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertLess(r['lateral_shift_m'],.20);self.assertIn('shift_change',r['failures'])
 def test_lateral_shift_must_happen_while_person_ahead_in_conflict_lane(self):
  r=proactive_metrics(self.rows(leave_at=1.2),[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertTrue(r['person_left_lane'])
 def test_shift_then_pass_inside_deadline_passes(self):
  r=proactive_metrics(self.rows(),[(0.,0.),(10.,0.)])
  self.assertTrue(r['pass']);self.assertGreaterEqual(r['lateral_shift_m'],.20)
  self.assertLessEqual(r['pass_time_s'],30.);self.assertAlmostEqual(r['signed_shift_m'],r['lateral_shift_m'])
 def test_shift_inside_controller_onset_range_counts_from_its_start(self):
  rows=[]
  for i in range(101):
   t=i*.1;x=-1.5+.8*max(0.,t-1.)
   y=min(.25,.5*max(0.,x+.8))
   rows.append({'sim_s':t,'proxy_sim_s':t,'proxy_elapsed':max(0.,t-1.),'proxy_active':int(t>=1.),'x':x,'y':y,'yaw':0.,'proxy_x':3.,'proxy_y':0.,'proxy_done':0,'contact_available':1,'robot_contacts':0,'clearance_m':.3,'speed_mps':.8,'goal_distance_m':max(0.,10.-x),'nav_v':.8,'final_v':.8})
  r=proactive_metrics(rows,[(0.,0.),(10.,0.)])
  self.assertTrue(r['pass'],r['failures'])
  self.assertAlmostEqual(r['lateral_shift_m'],.25,places=2)
  self.assertAlmostEqual(r['onset_signed_lateral_m'],0.,places=2)
  self.assertNotIn('shift_deadline',r['failures'])
 def test_shift_is_measured_from_lateral_at_conflict_onset(self):
  r=proactive_metrics(self.rows(offset=.3),[(0.,0.),(10.,0.)])
  self.assertTrue(r['pass']);self.assertAlmostEqual(r['onset_signed_lateral_m'],.3)
  self.assertAlmostEqual(r['lateral_shift_m'],.25);self.assertAlmostEqual(r['signed_shift_m'],.25)
 def test_preexisting_offset_without_new_shift_fails(self):
  r=proactive_metrics(self.rows(offset=.3,shift=False),[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIn('shift_change',r['failures'])
 def test_late_shift_after_three_second_onset_deadline_fails(self):
  r=proactive_metrics(self.rows(speed=.3,shift_at=4.5),[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIn('shift_deadline',r['failures'])
 def test_pass_time_is_elapsed_from_onset(self):
  r=proactive_metrics(self.rows(),[(0.,0.),(10.,0.)])
  self.assertTrue(r['pass']);self.assertAlmostEqual(r['pass_time_s'],3.3,delta=.2)
  self.assertLess(r['pass_time_s'],4.)
 def test_body_must_be_fully_behind_before_pass(self):
  rows=self.rows()
  for row in rows:
   if row['x']>3.3:row['x']=3.3
  r=proactive_metrics(rows,[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIn('pass_deadline',r['failures'])
 def test_shift_but_no_pass_by_deadline_fails(self):
  r=proactive_metrics(self.rows(speed=.02),[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIn('pass_deadline',r['failures'])
 def test_missing_contact_telemetry_or_data_cannot_pass(self):
  r=proactive_metrics(self.rows(contact=0),[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIn('contact_telemetry',r['failures'])
  r=proactive_metrics(self.rows(robot_contacts=1),[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIn('robot_contact',r['failures'])
  rows=self.rows();rows[20].pop('proxy_active')
  self.assertFalse(proactive_metrics(rows,[(0.,0.),(10.,0.)])['pass'])
  self.assertFalse(proactive_metrics([],[(0.,0.),(10.,0.)])['pass'])
  self.assertFalse(proactive_metrics(self.rows(),None)['pass'])

 def test_stopped_person_after_onset_stays_present_and_still_passes(self):
  rows=self.rows()
  for row in rows:
   row['proxy_present']=1
   if row['sim_s']>=2.:row['proxy_active']=0;row['proxy_done']=1;row['proxy_elapsed']=max(row['proxy_elapsed'],.5)
  r=proactive_metrics(rows,[(0.,0.),(10.,0.)])
  self.assertTrue(r['pass']);self.assertIsNotNone(r['pass_time_s'])
 def test_stopped_person_before_onset_still_establishes_conflict(self):
  rows=self.rows()
  for row in rows:
   row['proxy_active']=0;row['proxy_present']=1;row['proxy_done']=1;row['proxy_elapsed']=max(row['proxy_elapsed'],.5)
  r=proactive_metrics(rows,[(0.,0.),(10.,0.)])
  self.assertTrue(r['pass']);self.assertIsNotNone(r['onset_sim_s'])
 def test_removed_person_before_pass_is_never_counted_as_passed(self):
  rows=self.rows(leave_at=None)
  for row in rows:
   row['proxy_present']=int(row['sim_s']<3.)
   if row['sim_s']>=3.:row['proxy_active']=0;row['proxy_done']=1
  r=proactive_metrics(rows,[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIsNone(r['pass_time_s']);self.assertIn('pass_deadline',r['failures'])
 def test_shift_before_visibility_confirmed_is_not_counted(self):
  rows=self.rows()
  for row in rows:row['confirmed_visible']=int(row['sim_s']>=3.)
  r=proactive_metrics(rows,[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIn('lateral_shift',r['failures']);self.assertGreaterEqual(r['onset_sim_s'],2.9)
 def test_unseen_rear_and_pass_after_confirmed_onset_and_shift_still_pass(self):
  rows=self.rows()
  for row in rows:row['confirmed_visible']=int(row['sim_s']<2.)
  r=proactive_metrics(rows,[(0.,0.),(10.,0.)])
  self.assertTrue(r['pass']);self.assertIsNotNone(r['pass_time_s'])
 def test_invisible_onset_or_shift_still_fails(self):
  rows=self.rows()
  for row in rows:row['confirmed_visible']=False
  r=proactive_metrics(rows,[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIn('conflict',r['failures'])
  rows=self.rows()
  for row in rows:row['confirmed_visible']=int(abs(row['sim_s']-1.)<1e-9)
  r=proactive_metrics(rows,[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIn('lateral_shift',r['failures'])
 def test_confirmed_visibility_defaults_true_but_explicit_false_rejects(self):
  rows=self.rows();self.assertTrue(proactive_metrics(rows,[(0.,0.),(10.,0.)])['pass'])
  for row in rows:row['confirmed_visible']=False
  r=proactive_metrics(rows,[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIn('conflict',r['failures'])

class CrossingYield(unittest.TestCase):
 PATH=[(0.,0.),(10.,0.)]
 def rows(self,resume_delay=.5,geometry='cross',done=False,sync=True):
  out=[]
  for i in range(101):
   t=round(i*.1,10)
   if geometry=='cross':
    py=1.5 if t<1. else (max(-1.5,1.5-(t-1.)) if t<4. else -1.5)
   elif geometry=='outside':
    py=1.5
   elif geometry=='retained':
    py=max(.2,1.5-1.3*max(0.,t-1.)) if t<2. else .2
   else:raise ValueError(geometry)
   speed=.5 if t>=3.2+resume_delay else .05
   out.append({'sim_s':t,'proxy_sim_s':t if sync else t+.5,'proxy_elapsed':t,'proxy_active':int(t<3.2),'proxy_done':int(done and t>=2.),'proxy_present':1,'proxy_removed_sim_s':None,'x':.5*t,'y':0.,'yaw':0.,'proxy_x':3.,'proxy_y':py,'confirmed_visible':True,'contact_available':1,'robot_contacts':0,'clearance_m':.3,'center_distance_m':2.,'goal_distance_m':max(0.,10.-.5*t),'speed_mps':speed,'nav_v':speed,'nav_w':0.,'final_v':speed,'final_w':0.,'robot_interpolation_bracket_s':.05,'phase':'outbound'})
  return out
 def test_zero_lateral_shift_crossing_with_real_brake_and_bounded_resume_passes(self):
  rows=self.rows();self.assertTrue(all(r['y']==0. for r in rows))
  r=crossing_yield_metrics(rows,self.PATH,[{'kind':'brake','sim_s':1.4,'start':1.4,'end':1.4}])
  self.assertTrue(r['pass'],r['failures']);self.assertIsNotNone(r['clear_sim_s']);self.assertIsNotNone(r['resume_sim_s'])
  self.assertGreater(r['resume_sim_s']-r['clear_sim_s'],0.);self.assertLessEqual(r['resume_sim_s']-r['clear_sim_s'],3.+1e-9)
  self.assertAlmostEqual(r['yield_interval']['start'],1.4);self.assertEqual(r['yield_interval']['end'],r['resume_sim_s'])
 def test_identical_crossing_with_resume_after_three_seconds_fails(self):
  r=crossing_yield_metrics(self.rows(resume_delay=3.5),self.PATH,[{'kind':'brake','sim_s':1.4,'start':1.4,'end':1.4}])
  self.assertFalse(r['pass']);self.assertIn('resume',r['failures']);self.assertIsNone(r['resume_sim_s']);self.assertIsNone(r['yield_interval'])
 def test_outside_person_cannot_clear_without_entering_corridor(self):
  r=crossing_yield_metrics(self.rows(geometry='outside'),self.PATH)
  self.assertFalse(r['pass']);self.assertIn('crossing',r['failures']);self.assertIsNone(r['clear_sim_s'])
 def test_retained_done_person_inside_corridor_is_not_clear(self):
  r=crossing_yield_metrics(self.rows(geometry='retained',done=True),self.PATH,[{'kind':'brake','sim_s':1.4}])
  self.assertFalse(r['pass']);self.assertIn('clear',r['failures']);self.assertIsNone(r['clear_sim_s'])
  r=crossing_yield_metrics(self.rows(done=True),self.PATH)
  self.assertTrue(r['pass'],r['failures']);self.assertIsNotNone(r['clear_sim_s'])
 def test_unsynchronized_rows_cannot_pass(self):
  r=crossing_yield_metrics(self.rows(sync=False),self.PATH)
  self.assertFalse(r['pass']);self.assertIn('sync',r['failures'])
 def test_no_real_brake_event_still_exposes_crawl(self):
  rows=self.rows()
  r=speed_audit(rows,self.PATH,[])
  self.assertFalse(r['pass']);self.assertIn('crawl',r['failures'])
  r=speed_audit(rows,self.PATH,[{'kind':'brake','start':1.4,'end':3.7}])
  self.assertTrue(r['pass'],r['failures'])
 def test_audit_save_uses_crossing_yield_and_only_real_brake_interval(self):
  import collections,json,tempfile,threading,types
  from test_dynamic_navigation import Audit
  rows=self.rows()
  for row in rows:row['map_pose']=[row['x'],row['y'],row['yaw']]
  a=Audit.__new__(Audit);a.lock=threading.Lock()
  a.rows=rows;a.plans=[{'frame':'map','phase':'outbound','points':[list(p) for p in self.PATH]}]
  a.states=[];a.guard_states=[{'sim_s':1.4,'limit_mps':.03,'risk':[{'mode':'imminent_intersection'}]}]
  a.target=None;a.removed=False;a.last_sample=-1.;a.case='crossing';a.radius=.25
  a.cutoff=None;a.sync_failures=collections.deque(maxlen=100);a.scope_failures={'arming':0,'outbound':0,'other':0}
  a.perception={'scan_messages':1,'scan_hits_total':20,'scan_hits_max':2,'global_hits_max':1,'local_hits_max':1}
  a.b=types.SimpleNamespace(snapshot=lambda:{'sim_s':10.});a.topic='/model/x/motion/state';a.robot_history=collections.deque(maxlen=40)
  a.robot_finish_sim_s=10.;a.outbound_start=0.
  with tempfile.TemporaryDirectory() as d:data=a.save(Path(d))
  self.assertTrue(data['crossing_yield']['pass'],data['crossing_yield']['failures']);self.assertTrue(data['proactive_pass']);self.assertTrue(data['speed_pass'],data['speed']['failures'])
  a.guard_states=[]
  with tempfile.TemporaryDirectory() as d:data=a.save(Path(d))
  self.assertTrue(data['proactive_pass']);self.assertFalse(data['speed_pass']);self.assertIn('crawl',data['speed']['failures'])

class SpeedAudit(unittest.TestCase):
 def rows(self,speed=.5,yaw=0.,goal=5.,nav_v=None,nav_w=0.):
  return [{'sim_s':i*.1,'x':i*.05,'y':0.,'yaw':yaw,'speed_mps':speed,'goal_distance_m':goal,'nav_v':speed if nav_v is None else nav_v,'nav_w':nav_w,'final_v':speed} for i in range(81)]
 def test_steady_straight_speed_coverage_passes(self):
  r=speed_audit(self.rows(),[(0.,0.),(10.,0.)])
  self.assertTrue(r['pass']);self.assertGreaterEqual(r['straight_longest_s'],3.)
 def test_start_and_goal_approach_are_declared_exceptions(self):
  rows=self.rows();rows[5]['speed_mps']=.1
  for row in rows[-20:]:row['speed_mps']=.1;row['goal_distance_m']=.5
  self.assertTrue(speed_audit(rows,[(0.,0.),(10.,0.)])['pass'])
 def test_start_grace_is_one_point_five_seconds(self):
  rows=self.rows();rows[14]['speed_mps']=.1
  self.assertTrue(speed_audit(rows,[(0.,0.),(10.,0.)])['pass'])
  rows=self.rows();rows[16]['speed_mps']=.1
  r=speed_audit(rows,[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIn('crawl',r['failures'])
 def test_goal_exception_is_point_six_metres(self):
  rows=self.rows()
  for row in rows[60:]:row['speed_mps']=.1;row['goal_distance_m']=.8
  r=speed_audit(rows,[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIn('crawl',r['failures'])
 def test_crawl_outside_exception_fails(self):
  rows=self.rows();rows[30]['speed_mps']=.2
  r=speed_audit(rows,[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIn('crawl',r['failures'])
 def test_misaligned_moving_slow_sample_fails(self):
  r=speed_audit(self.rows(speed=.2,yaw=.2),[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIn('crawl',r['failures'])
 def test_straight_point_four_is_not_fast_enough(self):
  r=speed_audit(self.rows(speed=.4),[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIn('straight_speed',r['failures'])
 def test_explicit_in_place_turn_is_exception(self):
  rows=self.rows()
  for row in rows[30:40]:row['speed_mps']=0.;row['nav_v']=0.;row['nav_w']=.4
  r=speed_audit(rows,[(0.,0.),(10.,0.)])
  self.assertTrue(r['pass'])
 def test_reverse_turn_command_is_not_in_place_turn(self):
  rows=self.rows(speed=.2)
  for row in rows[30:40]:row['nav_v']=-.2;row['nav_w']=.4
  r=speed_audit(rows,[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIn('crawl',r['failures'])
  self.assertNotEqual(next(s for s in r['samples'] if abs(s['sim_s']-3.2)<1e-9)['phase'],'in_place_turn')
 def test_moving_despite_turn_command_is_not_in_place_turn(self):
  rows=self.rows(speed=.2)
  for row in rows[30:40]:row['nav_v']=0.;row['nav_w']=.4
  r=speed_audit(rows,[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIn('crawl',r['failures'])
  self.assertNotEqual(next(s for s in r['samples'] if abs(s['sim_s']-3.2)<1e-9)['phase'],'in_place_turn')
 def test_overspeed_fails_even_during_exception(self):
  rows=self.rows();rows[5]['speed_mps']=.601
  r=speed_audit(rows,[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIn('overspeed',r['failures'])
 def test_brake_event_allows_slow_sample(self):
  rows=self.rows();rows[30]['speed_mps']=.1
  self.assertTrue(speed_audit(rows,[(0.,0.),(10.,0.)],[{'sim_s':3.,'kind':'brake'}])['pass'])
 def test_conflict_suppresses_straight_but_not_minimum_speed(self):
  r=speed_audit(self.rows(speed=.2),[(0.,0.),(10.,0.)],[{'sim_s':i*.5,'kind':'conflict'} for i in range(17)])
  self.assertFalse(r['pass']);self.assertFalse(r['straight_pass']);self.assertIn('crawl',r['failures'])
 def test_missing_straight_window_or_heading_is_not_pass(self):
  self.assertFalse(speed_audit(self.rows(),[(0.,0.),(10.,0.)],[{'sim_s':i,'kind':'conflict'} for i in range(9)])['straight_pass'])
  self.assertFalse(speed_audit(self.rows(yaw=.2),[(0.,0.),(10.,0.)])['straight_pass'])
 def test_curved_or_short_forward_geometry_is_not_straight(self):
  self.assertFalse(speed_audit(self.rows(),[(0.,0.),(1.,0.)])['straight_pass'])
  self.assertFalse(speed_audit(self.rows(),[(0.,0.),(2.,0.),(2.1,2.)])['straight_pass'])
 def test_off_path_aligned_sample_is_steady_not_straight(self):
  rows=self.rows(speed=.4)
  for row in rows:row['y']=.4
  r=speed_audit(rows,[(0.,0.),(10.,0.)])
  self.assertEqual(next(s for s in r['samples'] if abs(s['sim_s']-3.)<1e-9)['phase'],'steady')
  self.assertNotIn('crawl',r['failures']);self.assertNotIn('straight_speed',r['failures'])
  self.assertFalse(r['straight_pass']);self.assertIn('straight_window',r['failures'])
 def test_sufficient_straight_samples_after_rejoin_still_pass(self):
  rows=[]
  for i in range(81):
   on=i>=40
   rows.append({'sim_s':i*.1,'x':i*.05,'y':0. if on else .4,'yaw':0.,'speed_mps':.5 if on else .4,'goal_distance_m':5.,'nav_v':.5 if on else .4,'nav_w':0.,'final_v':.5 if on else .4})
  r=speed_audit(rows,[(0.,0.),(10.,0.)])
  self.assertTrue(r['pass'],r['failures'])
  self.assertGreaterEqual(r['straight_longest_s'],3.)
  self.assertEqual(next(s for s in r['samples'] if abs(s['sim_s']-2.)<1e-9)['phase'],'steady')
  self.assertEqual(next(s for s in r['samples'] if abs(s['sim_s']-6.)<1e-9)['phase'],'straight')
 def test_missing_sample_data_cannot_pass(self):
  rows=self.rows();rows[30].pop('speed_mps')
  r=speed_audit(rows,[(0.,0.),(10.,0.)])
  self.assertFalse(r['pass']);self.assertIn('speed_data',r['failures'])
  rows=self.rows();rows[30].pop('yaw')
  self.assertFalse(speed_audit(rows,[(0.,0.),(10.,0.)])['pass'])
 def test_every_sample_has_phase_and_reasons(self):
  r=speed_audit(self.rows(),[(0.,0.),(10.,0.)])
  self.assertTrue(r['samples'])
  self.assertTrue(all('phase' in s and 'reasons' in s for s in r['samples']))
  self.assertEqual(next(s for s in r['samples'] if abs(s['sim_s']-1.4)<1e-9)['phase'],'start')
  self.assertEqual(next(s for s in r['samples'] if abs(s['sim_s']-3.)<1e-9)['phase'],'straight')

class AuditEvents(unittest.TestCase):
 def test_collision_action_persists_until_next_collision_state(self):
  states=[{'sim_s':1.,'action_type':1},{'sim_s':2.,'action_type':1},{'sim_s':3.,'action_type':0}]
  events=audit_events(states,[])
  collision=[e for e in events if e['kind']=='collision']
  self.assertEqual(len(collision),1);self.assertEqual(collision[0]['start'],1.);self.assertEqual(collision[0]['end'],3.)
 def test_speed_limit_zero_is_release_not_brake(self):
  guards=[{'sim_s':1.,'limit_mps':0.,'risk':[{'mode':'imminent_intersection'}]}]
  events=audit_events([],guards)
  self.assertFalse(any(e['kind']=='brake' for e in events))
  self.assertTrue(any(e['kind']=='conflict' for e in events))
 def test_guard_brake_requires_active_cap_and_imminent_risk(self):
  guards=[{'sim_s':2.,'limit_mps':.03,'risk':[{'mode':'imminent_close_body'}]},
          {'sim_s':3.,'limit_mps':.03,'risk':[{'mode':'lateral'}]},
          {'sim_s':4.,'limit_mps':.5,'risk':[{'mode':'imminent_intersection'}]}]
  events=audit_events([],guards)
  brakes=[e for e in events if e['kind']=='brake']
  self.assertEqual(len(brakes),1);self.assertEqual(brakes[0]['sim_s'],2.)
 def test_released_guard_does_not_excuse_slow_sample(self):
  rows=[{'sim_s':1.,'x':1.,'y':0.,'yaw':0.,'speed_mps':.1,'goal_distance_m':5.,'nav_v':.1,'nav_w':0.} for _ in range(41)]
  for i,r in enumerate(rows):r['sim_s']=i*.1;r['x']=i*.05
  events=audit_events([],[{'sim_s':2.,'limit_mps':0.,'risk':[{'mode':'imminent_intersection'}]}])
  r=speed_audit(rows,[(0.,0.),(10.,0.)],events)
  self.assertIn('crawl',r['failures'])

class PredictiveLimits(unittest.TestCase):
 def test_alternating_leg_visibility_does_not_invent_lateral_walking(self):
  t=Tracker()
  for i in range(25):result=t.update(i*.1,[(1+.3*i*.1,2+(.08 if i%2 else -.08))])
  self.assertAlmostEqual(result[0][2],.3,delta=.03)
  self.assertLess(abs(result[0][3]),.08)
 def test_dense_person_arc_keeps_center_with_bounded_fit_work(self):
  import math
  arc=[(2+.22*math.cos(.5+i*2./2000),3+.22*math.sin(.5+i*2./2000)) for i in range(2001)]
  result=clusters(arc,(2.,5.));self.assertEqual(len(result),1)
  self.assertAlmostEqual(result[0][0],2,places=5);self.assertAlmostEqual(result[0][1],3,places=5)
 def test_short_straight_box_face_is_not_a_person(self):
  self.assertEqual(clusters([(1+i*.01,2) for i in range(14)]),[])
 def test_noisy_straight_face_is_not_a_circle(self):
  import random
  rng=random.Random(73)
  points=[(1+i*.01,2+rng.gauss(0,.004)) for i in range(25)]
  self.assertEqual(clusters(points),[])
 def test_right_angle_box_faces_are_not_a_moving_body(self):
  for length in [.12,.18,.23]:
   corner=[(2-length+i*length/10,3.) for i in range(11)]+[(2.,3+j*length/10) for j in range(1,11)]
   self.assertEqual(clusters(corner),[])
 def test_curved_leg_is_preserved(self):
  import math
  arc=[(2+.067*math.cos(i*.04),3+.067*math.sin(i*.04)) for i in range(14,65)]
  self.assertEqual(len(clusters(arc)),1)
 def test_near_leg_hypotheses_are_not_two_moving_people(self):
  t=Tracker();p=t.update(0.,[(1,2),(1.3,1.85),(2.,2.)]);self.assertEqual(len(p),2)
 def test_existing_track_prefers_consistent_detection_over_near_ghost(self):
  t=Tracker();t.update(0.,[(1,2)]);t.update(.1,[(1.03,2.)]);p=t.update(.2,[(1.33,1.85),(1.06,2.)]);self.assertEqual(len(p),1);self.assertAlmostEqual(p[0][0],1.06)

 def test_close_person_keeps_steering_speed_instead_of_premature_stop(self):
  self.assertEqual(risk_limit((0,0,0),(.5,0),[(1.2,.7,-.3,0,1.)])[0],.35)
 def test_opposing_lateral_wobble_does_not_trigger_imminent_close_body(self):
  limit,evidence=risk_limit((0,.65,0),(.35,0),[(.75,0,-.38,.09,1.)],corridor_yaw=0.)
  self.assertEqual(limit,.35);self.assertEqual(evidence[0]['mode'],'close_steer')
 def test_imminent_crossing_brakes_before_body_is_already_close(self):
  limit,evidence=risk_limit((0,0,0),(.6,0),[(1.1,.65,0,-.4,1.)],corridor_yaw=0.)
  self.assertEqual(limit,.001);self.assertEqual(evidence[0]['mode'],'imminent_intersection')
 def test_early_crossing_brake_does_not_disable_oncoming_steering(self):
  self.assertEqual(risk_limit((0,0,0),(.5,0),[(1.2,.3,-.3,0,1.)],corridor_yaw=0.)[0],.35)
 def test_cap_release_is_continuous(self):
  from dynamic_speed_guard import AdvisoryLimiter
  l=AdvisoryLimiter();self.assertEqual(l.update(1.,.3),.3)
  value=l.update(1.1,0);self.assertAlmostEqual(value,.34)
  self.assertEqual(l.update(1.2,.001),.001)

 def test_curved_surface_center_is_view_independent_and_walls_rejected(self):
  import math
  arc=[(2+.22*math.cos(i*.05),3+.22*math.sin(i*.05)) for i in range(10,40)]
  result=clusters(arc,(2.,5.));self.assertEqual(len(result),1)
  self.assertAlmostEqual(result[0][0],2,places=6);self.assertAlmostEqual(result[0][1],3,places=6)
  self.assertEqual(clusters([(1+i*.02,2) for i in range(20)]),[])
 def test_circle_to_rotated_footprint_clearance(self):
  import math
  from test_dynamic_navigation import circle_clearance
  self.assertAlmostEqual(circle_clearance({'x':0,'y':0,'yaw':0},{'x':1,'y':0}),.51)
  self.assertAlmostEqual(circle_clearance({'x':0,'y':0,'yaw':math.pi/2},{'x':1,'y':0}),.52)
  self.assertLess(circle_clearance({'x':0,'y':0,'yaw':0},{'x':.1,'y':0}),0)
 def test_crossing_and_opposing_limits(self):
  limit,_=risk_limit((0,0,0),(.6,0),[(1.8,1.4,0,-.4,.6)])
  self.assertEqual(limit,.45)
  limit,_=risk_limit((0,0,0),(.6,0),[(2.,0,-.3,0,.6)])
  self.assertEqual(limit,.45)
 def test_yield_remains_when_robot_has_braked(self):
  self.assertEqual(risk_limit((0,0,0),(0,0),[(.75,.1,-.6,0,1.)])[0],.001)
 def test_far_approaching_person_slows_without_indefinite_near_stop(self):
  self.assertEqual(risk_limit((0,0,0),(0,0),[(4.,.4,-.6,0,1.)])[0],.50)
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
 def test_old_body_cannot_be_renewed_forever_by_background_surface(self):
  import math
  t=Tracker();t.update(0,[(1,2)]);t.tracks[0]['was_moving']=True
  arc=[(1+.22*math.cos(i*.1),2+.22*math.sin(i*.1)) for i in range(-5,6)]
  for i in range(1,21):t.update(i*.1,[],arc,(3,2))
  self.assertEqual(t.tracks,[])

class TrackerDefaultPath(unittest.TestCase):
 def test_default_tracker_keeps_raw_center_and_unshrunk_ols_velocity(self):
  default=Tracker();last=None;p=None
  for k in range(40):
   last=(.4*k*.1+(.15 if k%2 else -.15),2.)
   p=default.update(k*.1,[last])
  self.assertEqual((p[0][0],p[0][1]),last)
  self.assertAlmostEqual(p[0][2],.4,delta=.05)
  self.assertAlmostEqual(p[0][3],0.,delta=.02)

class StaticBoxClassifier(unittest.TestCase):
 def test_noisy_asymmetric_box_corner_is_not_a_person(self):
  import random
  from dynamic_speed_guard import rectangular_corner
  for seed in [0,7,8]:
   rng=random.Random(seed);n=rng.randint(3,18);m=rng.randint(3,18)
   l1=rng.uniform(.04,.35);l2=rng.uniform(.04,.3)
   part=[(2-l1+i*l1/(n-1)+rng.gauss(0,.003),3+rng.gauss(0,.003)) for i in range(n)]
   part+=[(2+rng.gauss(0,.003),3+j*l2/(m-1)+rng.gauss(0,.003)) for j in range(1,m)]
   self.assertTrue(rectangular_corner(part),(seed,len(part),l1,l2))
   self.assertEqual(clusters(part),[],seed)
 def test_noisy_true_circles_are_not_box_corners(self):
  import math,random
  from dynamic_speed_guard import rectangular_corner
  for r in [.045,.067,.1,.22,.25,.3,.4]:
   for span_deg in [60.,90.,120.,180.]:
    for seed in range(20):
     rng=random.Random(seed);span=math.radians(span_deg)
     part=[(2+r*math.cos(i*span/23)+rng.gauss(0,.003),3+r*math.sin(i*span/23)+rng.gauss(0,.003)) for i in range(24)]
     self.assertFalse(rectangular_corner(part),(r,span_deg,seed))

class ConcaveBodyFit(unittest.TestCase):
 def test_captured_static_box_return_never_promotes_a_person(self):
  import json,math
  frames=json.loads((Path(__file__).resolve().parent/'fixtures'/'static_box_return_scan.json').read_text())['frames']
  t=Tracker()
  for f in frames:
   points=[tuple(p) for p in f['points']];origin=tuple(f['origin'])
   t.update(f['sim_s'],clusters(points,origin),points,origin)
   for track in t.tracks:
    if f['sim_s']-track['born']>.45 and .15<math.hypot(track['vx'],track['vy'])<1.2:track['was_moving']=True
   self.assertFalse(any(q.get('was_moving') for q in t.tracks),f['sim_s'])
 def test_noisy_true_body_front_arcs_keep_center(self):
  import math,random
  for seed in range(5):
   rng=random.Random(seed)
   for deg in [60,90,120,180]:
    h=math.radians(deg)/2
    for th in [0.,.7,1.6,3.1,-2.2]:
     c,s=math.cos(th),math.sin(th);ox,oy=6.4,.33
     points=[]
     for i in range(25):
      a=math.pi-h+2*h*i/24;r=.22+rng.gauss(0,.003)
      x,y=2.+r*math.cos(a),r*math.sin(a)
      points.append((ox+c*x-s*y,oy+s*x+c*y))
     g=clusters(points,(ox,oy))
     self.assertEqual(len(g),1,(seed,deg,th))
     self.assertLess(math.dist(g[0],(ox+c*2.,oy+s*2.)),.08,(seed,deg,th))
 def test_concave_body_arc_center_closer_to_sensor_is_rejected(self):
  import math,random
  rng=random.Random(4)
  for th in [0.,1.2,-2.0]:
   c,s=math.cos(th),math.sin(th);ox,oy=4.,-1.
   points=[]
   for i in range(25):
    a=-.6+1.2*i/24;r=.30+rng.gauss(0,.003)
    x,y=1.+r*math.cos(a),r*math.sin(a)
    points.append((ox+c*x-s*y,oy+s*x+c*y))
   self.assertEqual(clusters(points,(ox,oy)),[],th)

class VisibilityConfirmation(unittest.TestCase):
 def test_confirmed_visibility_needs_fresh_scan_hit_and_track(self):
  self.assertTrue(visible_confirmed(5.,4.8,4.6))
  self.assertFalse(visible_confirmed(5.,4.6,4.6))
  self.assertFalse(visible_confirmed(5.,4.9,4.3))
  self.assertFalse(visible_confirmed(5.,None,4.9))
  self.assertFalse(visible_confirmed(5.,4.9,None))
 def test_track_confirmation_requires_age_and_bounded_speed(self):
  self.assertEqual(track_confirmation([3.,1.,2.,.3,0.,.5]),3.)
  self.assertIsNone(track_confirmation([3.,1.,2.,.3,0.,.2]))
  self.assertIsNone(track_confirmation([3.,1.,2.,2.,0.,.5]))
  self.assertIsNone(track_confirmation([3.,1.,2.]))
 def test_future_scan_or_track_stamp_is_not_confirmed(self):
  self.assertFalse(visible_confirmed(5.,5.2,4.9))
  self.assertFalse(visible_confirmed(5.,4.9,5.2))
 def test_track_confirmation_requires_exact_entry_layout(self):
  self.assertIsNone(track_confirmation([3.,1.,2.,.3,0.]))
  self.assertIsNone(track_confirmation([3.,1.,2.,.3,0.,.5,9.]))
  self.assertIsNone(track_confirmation([3.,float('nan'),2.,.3,0.,.5]))
  self.assertEqual(track_confirmation([3.,1.,2.,.3,0.,.5,1.5,2.,.2,0.,.5]),3.)

class ProxyStaleness(unittest.TestCase):
 def test_done_stopped_person_is_not_exempt_from_staleness(self):
  proxy={'sim_s':3.,'active':0,'done':1}
  self.assertTrue(proxy_telemetry_stale(proxy,3.31))
  self.assertFalse(proxy_telemetry_stale(proxy,3.29))
 def test_moving_person_uses_same_staleness_limit(self):
  self.assertTrue(proxy_telemetry_stale({'sim_s':1.,'active':1,'done':0},1.31))
 def test_only_explicit_removal_exempts_staleness(self):
  self.assertFalse(proxy_telemetry_stale({'sim_s':1.,'active':0,'done':1},9.,removed=True))
 def test_missing_or_nonfinite_proxy_or_robot_time_is_stale(self):
  for proxy in (None,{}, {'sim_s':None},{'sim_s':float('nan')},{'sim_s':float('inf')}):
   self.assertTrue(proxy_telemetry_stale(proxy,1.),proxy)
  for robot_sim_s in (None,float('nan'),float('inf')):
   self.assertTrue(proxy_telemetry_stale({'sim_s':1.},robot_sim_s),robot_sim_s)
 def test_fresh_done_one_person_is_not_stale(self):
  self.assertFalse(proxy_telemetry_stale({'sim_s':2.,'active':0,'done':1},2.2))

class TelemetryCoverage(unittest.TestCase):
 def test_genuine_synchronized_point_one_second_rows_pass(self):
  rows=AvoidanceMetrics().rows()
  c=telemetry_coverage(rows,0.,8.)
  self.assertTrue(c['pass'],c['failures']);self.assertAlmostEqual(c['max_gap_s'],.1)
  self.assertAlmostEqual(c['head_gap_s'],0.);self.assertAlmostEqual(c['tail_gap_s'],0.);self.assertEqual(c['samples'],81)
 def test_otherwise_passing_rows_with_internal_gap_fail(self):
  rows=AvoidanceMetrics().rows()
  gapped=[r for r in rows if not 3.0<=r['sim_s']<=3.5]
  c=telemetry_coverage(gapped,0.,8.)
  self.assertFalse(c['pass']);self.assertIn('gap',c['failures']);self.assertGreater(c['max_gap_s'],.2)
 def test_otherwise_passing_rows_with_stale_tail_fail(self):
  c=telemetry_coverage(AvoidanceMetrics().rows(),0.,10.)
  self.assertFalse(c['pass']);self.assertIn('tail',c['failures']);self.assertAlmostEqual(c['tail_gap_s'],2.)
 def test_missing_or_nonfinite_timestamps_and_endpoints_fail(self):
  rows=AvoidanceMetrics().rows();rows[20].pop('sim_s')
  c=telemetry_coverage(rows,0.,8.);self.assertFalse(c['pass']);self.assertIn('timestamp',c['failures'])
  rows=AvoidanceMetrics().rows();rows[20]['sim_s']=float('nan')
  self.assertIn('timestamp',telemetry_coverage(rows,0.,8.)['failures'])
  self.assertIn('start',telemetry_coverage(rows,None,8.)['failures'])
  self.assertIn('end',telemetry_coverage(rows,0.,None)['failures'])
  self.assertIn('end',telemetry_coverage(rows,0.,float('inf'))['failures'])
  c=telemetry_coverage([],0.,8.);self.assertFalse(c['pass']);self.assertIn('rows',c['failures'])
 def test_head_gap_beyond_tolerance_fails(self):
  rows=[r for r in AvoidanceMetrics().rows() if r['sim_s']>=.3]
  c=telemetry_coverage(rows,0.,8.)
  self.assertFalse(c['pass']);self.assertIn('head',c['failures']);self.assertAlmostEqual(c['head_gap_s'],.3)
 def test_removal_at_valid_last_row_cuts_coverage_before_later_goal_finish(self):
  rows=[r for r in AvoidanceMetrics().rows() if r['sim_s']<=3.]
  c=telemetry_coverage(rows,0.,8.,removed=3.)
  self.assertTrue(c['pass'],c['failures']);self.assertEqual(c['removal_sim_s'],3.)
  self.assertAlmostEqual(c['tail_gap_s'],0.)
 def test_missing_before_removal_is_not_excused(self):
  rows=[r for r in AvoidanceMetrics().rows() if r['sim_s']<=1. or 2.5<=r['sim_s']<=3.]
  c=telemetry_coverage(rows,0.,8.,removed=3.)
  self.assertFalse(c['pass']);self.assertIn('gap',c['failures'])
  rows=[r for r in AvoidanceMetrics().rows() if r['sim_s']<=2.9]
  c=telemetry_coverage(rows,0.,8.,removed=3.5)
  self.assertFalse(c['pass']);self.assertIn('tail',c['failures'])
 def test_invalid_or_premature_removal_fails_closed(self):
  rows=[r for r in AvoidanceMetrics().rows() if r['sim_s']<=3.]
  self.assertIn('removal',telemetry_coverage(rows,0.,8.,removed=float('nan'))['failures'])
  self.assertIn('removal',telemetry_coverage(rows,1.,8.,removed=.5)['failures'])
  late=telemetry_coverage(rows,0.,8.,removed=4.)
  self.assertFalse(late['pass']);self.assertIn('tail',late['failures'])

class ProxyLifecycle(unittest.TestCase):
 def test_removal_appends_presence_false_marker_with_sim_timestamp(self):
  rows=[{'sim_s':1.,'proxy_sim_s':1.,'proxy_present':1,'proxy_active':1,'proxy_elapsed':.5}]
  out=mark_removal(rows,2.)
  self.assertEqual(out[0]['proxy_present'],1)
  self.assertEqual(out[-1]['proxy_present'],0)
  self.assertEqual(out[-1]['proxy_sim_s'],2.)
  self.assertEqual(out[-1]['proxy_removed_sim_s'],2.)
  self.assertEqual(mark_removal([],2.),[])
 def test_removal_marker_copies_last_full_row(self):
  rows=[{'sim_s':1.,'proxy_sim_s':1.,'proxy_present':1,'proxy_active':1,'proxy_elapsed':.5,'clearance_m':.3,'center_distance_m':2.,'speed_mps':.4}]
  out=mark_removal(rows,2.)
  self.assertEqual(out[-1]['clearance_m'],.3);self.assertEqual(out[-1]['center_distance_m'],2.)
  self.assertEqual(out[-1]['proxy_present'],0);self.assertEqual(out[-1]['proxy_removed_sim_s'],2.)
 def test_runtime_audit_save_after_proactive_removal(self):
  import collections,csv,json,tempfile,threading,types
  from test_dynamic_navigation import Audit
  rows=[]
  for i in range(30):
   t=i*.1;y=min(.25,.5*max(0.,t-1.))
   rows.append({'sim_s':t,'proxy_sim_s':t,'proxy_elapsed':max(0.,t-1.),'proxy_active':int(t>=1.),'proxy_present':1,'proxy_removed_sim_s':None,'x':i*.05,'y':y,'yaw':0.,'proxy_x':3.,'proxy_y':0.,'proxy_done':0,'confirmed_visible':True,'contact_available':1,'robot_contacts':0,'clearance_m':.3,'center_distance_m':2.,'goal_distance_m':5.,'speed_mps':.5,'nav_v':.5,'nav_w':0.,'final_v':.5,'final_w':0.,'robot_interpolation_bracket_s':.05,'phase':'outbound','map_pose':[i*.05,y,0.]})
  a=Audit.__new__(Audit);a.lock=threading.Lock();a.rows=rows;a.plans=[{'frame':'map','phase':'outbound','points':[[0.,0.],[10.,0.]]}];a.states=[];a.guard_states=[];a.target=None;a.removed=False;a.last_sample=-1.
  a.cutoff=None;a.sync_failures=collections.deque(maxlen=100);a.scope_failures={'arming':0,'outbound':0,'other':0}
  a.perception={'scan_messages':1,'scan_hits_total':20,'scan_hits_max':2,'global_hits_max':1,'local_hits_max':1}
  a.mark_removed(3.05)
  self.assertEqual(a.rows[-1]['clearance_m'],.3)
  a.b=types.SimpleNamespace(snapshot=lambda:{'sim_s':9.});a.topic='/model/x/motion/state';a.robot_history=collections.deque(maxlen=40)
  a.robot_finish_sim_s=9.;a.outbound_start=0.
  before=len(a.rows);a.sample();self.assertEqual(len(a.rows),before)
  with tempfile.TemporaryDirectory() as d:
   data=a.save(Path(d))
   self.assertTrue((Path(d)/'metrics.json').exists());self.assertTrue((Path(d)/'trajectory.csv').exists())
   with (Path(d)/'trajectory.csv').open() as f:
    written=list(csv.DictReader(f))
   self.assertEqual(len(written),31);self.assertEqual(written[-1]['proxy_present'],'0')
   self.assertEqual(json.loads((Path(d)/'metrics.json').read_text())['samples'],30)
  self.assertFalse(data['proactive_pass']);self.assertIn('pass_deadline',data['proactive']['failures'])
  self.assertAlmostEqual(data['min_conservative_footprint_clearance_m'],.3)
  self.assertTrue(data['telemetry_pass'],data['coverage_failures']);self.assertEqual(data['coverage_failures'],[])
  self.assertAlmostEqual(data['coverage_max_gap_s'],.15);self.assertAlmostEqual(data['coverage_tail_gap_s'],0.)
 def test_save_without_robot_finish_is_fail_closed_without_crashing(self):
  import collections,json,tempfile,threading,types
  from test_dynamic_navigation import Audit
  rows=[{'sim_s':i*.1,'phase':'outbound','proxy_present':1,'proxy_active':1,'proxy_done':0,'proxy_removed_sim_s':None,'x':i*.05,'y':0.,'yaw':0.,'proxy_x':3.,'proxy_y':0.,'proxy_elapsed':1.,'confirmed_visible':True,'contact_available':1,'robot_contacts':0,'clearance_m':.3,'center_distance_m':2.,'goal_distance_m':5.,'speed_mps':.5,'nav_v':.5,'nav_w':0.,'final_v':.5,'final_w':0.,'robot_interpolation_bracket_s':.05} for i in range(30)]
  a=Audit.__new__(Audit);a.lock=threading.Lock();a.rows=rows;a.plans=[];a.states=[];a.guard_states=[];a.target=None;a.removed=False;a.last_sample=-1.
  a.cutoff=None;a.sync_failures=collections.deque(maxlen=100);a.scope_failures={'arming':0,'outbound':0,'other':0}
  a.perception={'scan_messages':1,'scan_hits_total':20,'scan_hits_max':2,'global_hits_max':1,'local_hits_max':1}
  a.b=types.SimpleNamespace(snapshot=None);a.topic=None;a.robot_history=[]
  with tempfile.TemporaryDirectory() as d:
   data=a.save(Path(d))
  self.assertFalse(data['coverage_pass']);self.assertFalse(data['telemetry_pass']);self.assertIn('end',data['coverage_failures'])
 def test_outbound_start_marker_precedes_goal_and_aborts_on_stale_proxy(self):
  src=(Path(__file__).resolve().parents[1]/'scripts/test_dynamic_navigation.py').read_text()
  self.assertIn('proxy_telemetry_stale(proxy',src)
  self.assertNotIn('outbound_expected_end',src)
  self.assertLess(src.index("audit.outbound_start="),src.index("commands.put({'command':'go','destination':goal})"))
  self.assertIn('robot_finish_sim_s',src)
  self.assertIn('stale proxy telemetry',src)
 def test_remove_branch_uses_ack_helper_then_clears_active_and_keeps_elapsed(self):
  src=(Path(__file__).resolve().parents[1]/'scripts/test_dynamic_navigation.py').read_text()
  self.assertIn("audit.remove_proxy(rpc,active_model);active_model=None;entry['removed_after_s']=proxy['elapsed']",src)
  self.assertNotIn("proxy['proxy_elapsed']",src)
  self.assertIn('def remove_proxy',src)
  self.assertIn('Model removal not confirmed',src)
  self.assertLess(src.index('audit.save(root)'),src.index('audit.detach()'))

class RemovalAcknowledgement(unittest.TestCase):
 def audit(self):
  import collections,threading
  from types import SimpleNamespace
  from test_dynamic_navigation import Audit
  a=Audit.__new__(Audit);a.lock=threading.Lock();a.rows=[{'sim_s':1.,'phase':'outbound','proxy_present':1}];a.removed=False
  a.cutoff=None;a.last_sample=-1.;a.proxy_history=collections.deque(maxlen=10)
  a.sync_failures=collections.deque(maxlen=100);a.scope_failures={'arming':0,'outbound':0,'other':0}
  a.outbound_start=None;a.robot_finish_sim_s=None;a.phase='outbound'
  a.b=SimpleNamespace(
   snapshot=lambda:{'sim_s':1.2},
   node=SimpleNamespace(get_clock=lambda:SimpleNamespace(now=lambda:SimpleNamespace(nanoseconds=1200000000)))
  )
  return a
 def test_ack_time_after_inflight_samples_and_late_sample_rejected(self):
  from types import SimpleNamespace
  a=self.audit();calls=[]
  def remove(op,**kw):
   calls.append((op,kw));a.rows.append({'sim_s':1.15,'phase':'outbound','proxy_present':1});return True
  a.remove_proxy(SimpleNamespace(call=remove),'owned')
  self.assertEqual(calls,[('remove',{'name':'owned'})]);self.assertTrue(a.removed)
  self.assertEqual([r['sim_s'] for r in a.rows[:2]],[1.,1.15]);self.assertAlmostEqual(a.rows[-1]['sim_s'],1.2)
  self.assertFalse(a.append_sample({'sim_s':1.25}));self.assertAlmostEqual(a.rows[-1]['sim_s'],1.2)
  self.assertTrue(telemetry_coverage(a.rows,1.,2.,1.2)['pass'])
 def test_false_ack_does_not_create_exemption(self):
  from types import SimpleNamespace
  a=self.audit()
  with self.assertRaisesRegex(RuntimeError,'^Model removal not confirmed$'):a.remove_proxy(SimpleNamespace(call=lambda *args,**kw:False),'owned')
  self.assertFalse(a.removed);self.assertEqual(len(a.rows),1)
 def test_old_marker_rejected_and_actual_gap_still_fails(self):
  a=self.audit()
  for bad in (.9,float('nan'),float('inf'),'x',True):
   with self.assertRaises(ValueError):a.mark_removed(bad)
  self.assertFalse(a.removed);self.assertEqual(len(a.rows),1)
  a.rows.append({'sim_s':1.5,'proxy_present':1});a.mark_removed(1.6)
  self.assertFalse(telemetry_coverage(a.rows,1.,2.,1.6)['pass'])

class FrameConversion(unittest.TestCase):
 ROW={'sim_s':1.,'x':2.,'y':3.,'yaw':.4,'proxy_x':4.2,'proxy_y':1.6,'proxy_present':1,'proxy_active':1,'proxy_done':0,
      'speed_mps':.5,'nav_v':.5,'nav_w':0.,'goal_distance_m':1.7,'clearance_m':.3,'center_distance_m':2.4}
 def test_rigid_rotation_translation_invariance(self):
  import math
  row=copy.deepcopy(self.ROW);dx,dy=row['proxy_x']-row['x'],row['proxy_y']-row['y']
  for mp in ([0.,0.,0.],[5.,-2.,1.1],[-3.,4.,-2.5]):
   q=path_frame_row(row,mp);self.assertAlmostEqual(q['x'],mp[0]);self.assertAlmostEqual(q['y'],mp[1]);self.assertAlmostEqual(q['yaw'],mp[2])
   d=mp[2]-row['yaw'];ex,ey=math.cos(d)*dx-math.sin(d)*dy,math.sin(d)*dx+math.cos(d)*dy
   self.assertAlmostEqual(q['proxy_x'],mp[0]+ex);self.assertAlmostEqual(q['proxy_y'],mp[1]+ey)
   self.assertAlmostEqual(math.hypot(q['proxy_x']-q['x'],q['proxy_y']-q['y']),math.hypot(dx,dy))
  self.assertEqual(row,self.ROW)
 def test_other_fields_and_speeds_unchanged(self):
  q=path_frame_row(self.ROW,[0.,0.,0.])
  for key in ('sim_s','speed_mps','nav_v','nav_w','goal_distance_m','clearance_m','center_distance_m','proxy_present','proxy_active','proxy_done'):
   self.assertEqual(q[key],self.ROW[key],key)
 def test_missing_or_nonfinite_map_pose_is_none_never_world_fallback(self):
  for mp in (None,{},[1.,2.],[1.,2.,float('nan')],[1.,float('inf'),0.],['1',2.,0.],[True,2.,0.]):
   self.assertIsNone(path_frame_row(self.ROW,mp),mp)
 def test_save_metrics_reference_map_frame_while_clearance_stays_world(self):
  import collections,tempfile,threading,types
  from test_dynamic_navigation import Audit
  rows=CrossingYield().rows()
  for r in rows:
   r['x']+=100.;r['y']+=200.;r['proxy_x']+=100.;r['proxy_y']+=200.;r['map_pose']=[r['x']-100.,r['y']-200.,r['yaw']]
  a=Audit.__new__(Audit);a.lock=threading.Lock();a.rows=rows
  a.plans=[{'frame':'map','phase':'outbound','points':[[0.,0.],[10.,0.]]}]
  a.states=[];a.guard_states=[{'sim_s':1.4,'limit_mps':.03,'risk':[{'mode':'imminent_intersection'}]}]
  a.target=None;a.removed=False;a.last_sample=-1.;a.case='crossing';a.radius=.25
  a.cutoff=None;a.sync_failures=collections.deque(maxlen=100);a.scope_failures={'arming':0,'outbound':0,'other':0}
  a.perception={'scan_messages':1,'scan_hits_total':20,'scan_hits_max':2,'global_hits_max':1,'local_hits_max':1}
  a.b=types.SimpleNamespace(snapshot=lambda:{'sim_s':10.});a.topic='/model/x/motion/state';a.robot_history=collections.deque(maxlen=40)
  a.robot_finish_sim_s=10.;a.outbound_start=0.
  with tempfile.TemporaryDirectory() as d:data=a.save(Path(d))
  self.assertTrue(data['crossing_yield']['pass'],data['crossing_yield']['failures'])
  self.assertTrue(data['proactive_pass'],data['proactive']['failures']);self.assertTrue(data['speed_pass'],data['speed']['failures'])
  self.assertAlmostEqual(data['min_conservative_footprint_clearance_m'],.3);self.assertEqual(data['samples'],len(rows))
 def test_save_fails_closed_without_map_pose_but_keeps_world_data(self):
  import collections,tempfile,threading,types
  from test_dynamic_navigation import Audit
  rows=CrossingYield().rows()
  for row in rows:row['map_pose']=[row['x'],row['y'],row['yaw']]
  rows[40]['map_pose']=None
  a=Audit.__new__(Audit);a.lock=threading.Lock();a.rows=rows
  a.plans=[{'frame':'map','phase':'outbound','points':[[0.,0.],[10.,0.]]}]
  a.states=[];a.guard_states=[];a.target=None;a.removed=False;a.last_sample=-1.;a.case='crossing';a.radius=.25
  a.cutoff=None;a.sync_failures=collections.deque(maxlen=100);a.scope_failures={'arming':0,'outbound':0,'other':0}
  a.perception={'scan_messages':1,'scan_hits_total':20,'scan_hits_max':2,'global_hits_max':1,'local_hits_max':1}
  a.b=types.SimpleNamespace(snapshot=lambda:{'sim_s':10.});a.topic='/model/x/motion/state';a.robot_history=collections.deque(maxlen=40)
  a.robot_finish_sim_s=10.;a.outbound_start=0.
  with tempfile.TemporaryDirectory() as d:data=a.save(Path(d))
  self.assertIn('data',data['proactive']['failures']);self.assertFalse(data['speed_pass']);self.assertIn('data',data['speed']['failures'])
  self.assertFalse(data['crossing_yield']['pass']);self.assertIn('data',data['crossing_yield']['failures'])
  self.assertEqual(data['samples'],len(rows));self.assertAlmostEqual(data['min_conservative_footprint_clearance_m'],.3)
 def test_off_path_rows_in_map_frame_still_fail(self):
  rows=CrossingYield().rows()
  for r in rows:r['map_pose']=[r['x'],r['y']+.5,r['yaw']]
  a=speed_audit([path_frame_row(r,r['map_pose']) for r in rows],[(0.,0.),(10.,0.)],[])
  self.assertFalse(a['pass']);self.assertIn('crawl',a['failures'])
 def test_sample_requests_exact_proxy_stamp_tf_and_map_goal_distance(self):
  src=(Path(__file__).resolve().parents[1]/'scripts/test_dynamic_navigation.py').read_text()
  self.assertIn("tf_time=rclpy.time.Time(seconds=p['sim_s'])",src)
  self.assertIn("math.hypot(map_pose[0]-self.target['x'],map_pose[1]-self.target['y'])",src)
  self.assertIn("row['map_pose']=",src)

class AuditSynchronization(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  if 'rclpy' not in sys.modules:
   import types
   m=types.ModuleType('rclpy');tm=types.ModuleType('rclpy.time')
   class FakeTime:
    def __init__(self,*,seconds=0,nanoseconds=0):
     self.nanoseconds=int(round(seconds*1e9)) if seconds else int(nanoseconds)
   tm.Time=FakeTime;m.time=tm
   sys.modules['rclpy']=m;sys.modules['rclpy.time']=tm

 class FakeTF:
  def __init__(self):
   self.available={}
   self.calls=[]
  def _key(self,target,source,t):
   ns=getattr(t,'nanoseconds',None)
   if ns is None and isinstance(t,(int,float)):ns=int(round(t*1e9))
   if target=='map' and source=='base_footprint':
    if ns is None or ns<=0:raise AssertionError(f'Zero/latest TF time rejected for {target}->{source}: {t}')
   self.calls.append((target,source,ns))
   return ns
  def can_transform(self,target,source,time_obj):
   ns=self._key(target,source,time_obj)
   k=round(ns*1e-9,4) if ns is not None else None
   return ns in self.available or k in self.available
  def lookup_transform(self,target,source,time_obj):
   ns=self._key(target,source,time_obj)
   k=round(ns*1e-9,4) if ns is not None else None
   key=ns if ns in self.available else k
   if key not in self.available:raise RuntimeError(f'TF not ready at {ns}')
   x,y,yaw=self.available[key]
   import types,math
   return types.SimpleNamespace(transform=types.SimpleNamespace(
    translation=types.SimpleNamespace(x=x,y=y,z=0.),
    rotation=types.SimpleNamespace(x=0.,y=0.,z=math.sin(yaw/2),w=math.cos(yaw/2))
   ))

 def fake_audit(self,fake_tf,robot_sim=1.10):
  import collections,threading,types
  from test_dynamic_navigation import Audit
  a=Audit.__new__(Audit);a.lock=threading.Lock()
  a.rows=[];a.plans=[];a.states=[];a.guard_states=[]
  a.phase='outbound';a.target=None;a.removed=False;a.last_sample=-1.
  a.robot_finish_sim_s=None;a.outbound_start=None;a.cutoff=None
  a.robot_history=collections.deque(maxlen=40);a.proxy_history=collections.deque(maxlen=10)
  a.odom_history=collections.deque(maxlen=50);a.cmd_history={'nav':collections.deque(maxlen=50),'final':collections.deque(maxlen=50)}
  a.scan_hits=collections.deque(maxlen=50);a.track_hits=collections.deque(maxlen=50)
  a.sync_failures=collections.deque(maxlen=100);a.scope_failures={'arming':0,'outbound':0,'other':0}
  a.topic='/model/x/motion/state';a.scan_hit_sim_s=None;a.track_sim_s=None;a.commands={}
  a.radius=.22;a.perception={'scan_messages':1,'scan_hits_total':20,'scan_hits_max':2,'global_hits_max':1,'local_hits_max':1}
  a.robot_history.append({'sim_s':1.00,'x':1.0,'y':0.0,'z':0.0,'yaw':0.0})
  a.robot_history.append({'sim_s':1.10,'x':1.1,'y':0.0,'z':0.0,'yaw':0.0})
  a.odom_history.append({'sim_s':1.00,'linear_speed':0.5})
  a.odom_history.append({'sim_s':1.10,'linear_speed':0.5})
  if robot_sim>1.10:
   a.robot_history.append({'sim_s':robot_sim,'x':robot_sim,'y':0.0,'z':0.0,'yaw':0.0})
   a.odom_history.append({'sim_s':robot_sim,'linear_speed':0.5})
  a.proxy_history.append({'sim_s':1.05,'elapsed':0.05,'x':3.0,'y':0.0,'z':0.0,'yaw':0.0,'active':1,'done':0,'contact_available':1,'robot_contacts':0})
  a.b=types.SimpleNamespace(
   snapshot=lambda:{'sim_s':robot_sim,'x':robot_sim,'y':0.0,'z':0.0,'yaw':0.0},
   tf=fake_tf,odom_sample=None,
   node=types.SimpleNamespace(get_clock=lambda:types.SimpleNamespace(now=lambda:types.SimpleNamespace(nanoseconds=int(round(robot_sim*1e9)))))
  )
  return a

 def test_sample_defers_pending_proxy_until_exact_tf_ready(self):
  tf=self.FakeTF();a=self.fake_audit(tf,robot_sim=1.10)
  a.sample()
  self.assertEqual(len(a.rows),0);self.assertEqual(a.last_sample,-1.)
  tf.available[1.05]=(1.05,0.0,0.0)
  a.sample()
  self.assertEqual(len(a.rows),1);self.assertEqual(a.rows[0]['sim_s'],1.05)
  self.assertEqual(a.rows[0]['map_pose'],[1.05,0.0,0.0]);self.assertEqual(a.last_sample,1.05)
  a.sample()
  self.assertEqual(len(a.rows),1)

 def test_sample_persistent_missing_tf_records_explicit_none_and_fails_audit(self):
  import tempfile
  tf=self.FakeTF();a=self.fake_audit(tf,robot_sim=1.26)
  a.plans=[{'frame':'map','phase':'outbound','points':[[0.,0.],[10.,0.]]}]
  a.robot_finish_sim_s=2.0;a.outbound_start=0.5
  a.sample()
  self.assertEqual(len(a.rows),1);self.assertEqual(a.rows[0]['sim_s'],1.05)
  self.assertIsNone(a.rows[0]['map_pose']);self.assertEqual(a.last_sample,1.05)
  with tempfile.TemporaryDirectory() as d:data=a.save(Path(d))
  self.assertFalse(data['speed_pass']);self.assertIn('data',data['speed']['failures'])
  self.assertFalse(data['proactive_pass']);self.assertIn('data',data['proactive']['failures'])

 def test_sample_removal_append_guard_preserves_unconsumed_last_sample(self):
  tf=self.FakeTF();tf.available[1.05]=(1.05,0.0,0.0)
  a=self.fake_audit(tf,robot_sim=1.10)
  a.rows=[{'sim_s':1.00,'proxy_sim_s':1.00,'proxy_present':1}]
  a.mark_removed(1.10)
  before_last=a.last_sample;before_count=len(a.rows)
  a.sample()
  self.assertEqual(len(a.rows),before_count);self.assertEqual(a.last_sample,before_last)

 def test_oldest_missing_bracket_with_newer_valid_bracket_fails_without_synthetic_row(self):
  tf=self.FakeTF()
  a=self.fake_audit(tf,robot_sim=1.35)
  # proxy 1.05 has no bracket in robot_history [1.25, 1.35]
  a.robot_history.clear()
  a.robot_history.append({'sim_s':1.25,'x':1.25,'y':0.,'z':0.,'yaw':0.})
  a.robot_history.append({'sim_s':1.35,'x':1.35,'y':0.,'z':0.,'yaw':0.})
  # candidate 1.30 has valid bracket, but older candidate 1.05 has no bracket and expired (>0.20s age)
  a.proxy_history.append({'sim_s':1.30,'elapsed':0.30,'x':3.0,'y':0.,'z':0.,'yaw':0.,'active':1,'done':0,'contact_available':1,'robot_contacts':0})
  a.sample()
  self.assertEqual(len(a.rows),0)
  self.assertTrue(len(getattr(a,'sync_failures',[]))>0)
  self.assertEqual(a.last_sample,1.05)

 def test_oldest_missing_bracket_with_newer_valid_odom(self):
  tf=self.FakeTF();tf.available[1.05]=(1.05,0.,0.);tf.available[1.30]=(1.30,0.,0.)
  a=self.fake_audit(tf,robot_sim=1.35)
  a.robot_history.clear()
  a.odom_history.clear()
  a.robot_history.append({'sim_s':1.25,'x':1.25,'y':0.,'z':0.,'yaw':0.})
  a.robot_history.append({'sim_s':1.35,'x':1.35,'y':0.,'z':0.,'yaw':0.})
  a.odom_history.append({'sim_s':1.25,'linear_speed':.5})
  a.odom_history.append({'sim_s':1.35,'linear_speed':.5})
  a.proxy_history.append({'sim_s':1.30,'elapsed':0.30,'x':3.0,'y':0.,'z':0.,'yaw':0.,'active':1,'done':0,'contact_available':1,'robot_contacts':0})
  a.sample()
  self.assertEqual(len(a.rows),0)
  self.assertTrue(any(f.get('reason') in ('missing_robot_bracket','missing_odom_bracket') and f.get('sim_s')==1.05 for f in a.sync_failures))
  self.assertEqual(a.last_sample,1.05)

 def test_historical_speed_chosen_over_future_measurement(self):
  tf=self.FakeTF();tf.available[1.05]=(1.05,0.,0.)
  a=self.fake_audit(tf,robot_sim=1.10)
  a.odom_history.clear()
  a.odom_history.append({'sim_s':1.05,'linear_speed':.1})
  a.odom_history.append({'sim_s':1.10,'linear_speed':.6})
  a.b.odom_sample={'sim_s':1.10,'linear_speed':.6}
  a.sample()
  self.assertEqual(len(a.rows),1)
  self.assertAlmostEqual(a.rows[0]['speed_mps'],.1)
  a2=self.fake_audit(tf,robot_sim=1.10)
  a2.odom_history.clear()
  a2.odom_history.append({'sim_s':0.85,'linear_speed':.1})
  a2.odom_history.append({'sim_s':1.06,'linear_speed':.6})
  a2.sample()
  self.assertEqual(len(a2.rows),0)

 def test_old_straight_command_vs_future_turn(self):
  import time
  tf=self.FakeTF();tf.available[1.05]=(1.05,0.,0.)
  a=self.fake_audit(tf,robot_sim=1.10)
  a.odom_history.append({'sim_s':1.00,'linear_speed':.5})
  a.odom_history.append({'sim_s':1.10,'linear_speed':.5})
  a.cmd_history['nav'].append((1.00,.5,0.))
  a.cmd_history['nav'].append((1.20,0.,.4))
  a.commands['nav']=(0.,.4,time.monotonic())
  a.sample()
  self.assertEqual(len(a.rows),1)
  self.assertAlmostEqual(a.rows[0]['nav_v'],.5)
  self.assertAlmostEqual(a.rows[0]['nav_w'],0.)
  a2=self.fake_audit(tf,robot_sim=1.10)
  a2.odom_history.append({'sim_s':1.00,'linear_speed':.5})
  a2.odom_history.append({'sim_s':1.10,'linear_speed':.5})
  a2.cmd_history['nav'].append((1.20,0.,.4))
  a2.commands['nav']=(0.,.4,time.monotonic())
  a2.sample()
  self.assertEqual(len(a2.rows),1)
  self.assertIsNone(a2.rows[0]['nav_v'])
  self.assertIsNone(a2.rows[0]['nav_w'])

 def test_too_wide_odom_bracket_past_twenty_deadline_sticky_fails(self):
  tf=self.FakeTF();tf.available[1.05]=(1.05,0.,0.)
  a=self.fake_audit(tf,robot_sim=1.10)
  a.odom_history.clear()
  a.odom_history.append({'sim_s':0.90,'linear_speed':.5})
  a.odom_history.append({'sim_s':1.15,'linear_speed':.5})
  a.sample()
  self.assertEqual(len(a.rows),0)
  a.b.snapshot=lambda:{'sim_s':1.30,'x':1.30,'y':0.,'z':0.,'yaw':0.}
  a.robot_history.append({'sim_s':1.30,'x':1.30,'y':0.,'z':0.,'yaw':0.})
  a.sample()
  self.assertEqual(len(a.rows),1)
  self.assertIsNone(a.rows[0]['speed_mps'])
  self.assertTrue(any(f.get('reason')=='invalid_odom_bracket' and f.get('sim_s')==1.05 for f in a.sync_failures))

 def test_queued_overflow_detects_pending_eviction(self):
  import threading,collections
  from types import SimpleNamespace
  from test_dynamic_navigation import Audit
  a=Audit.__new__(Audit);a.lock=threading.Lock()
  a.Double_V=object()
  a.perception={'scan_messages':0}
  a.proxy_history=collections.deque(maxlen=10)
  a.robot_history=collections.deque(maxlen=40)
  a.odom_history=collections.deque(maxlen=50)
  a.scan_hits=collections.deque(maxlen=50);a.track_hits=collections.deque(maxlen=50)
  a.cutoff=None;a.sync_failures=collections.deque(maxlen=100);a.scope_failures={'arming':0,'outbound':0,'other':0}
  a.cmd_history={'nav':collections.deque(maxlen=50),'final':collections.deque(maxlen=50)}
  subscribed=[]
  a.gz=SimpleNamespace(subscribe=lambda topic_type,topic,cb:subscribed.append(cb))
  a.attach({'name':'test_proxy','case':'crossing','radius_m':.22})
  cb=subscribed[0]
  for i in range(10):
   cb(SimpleNamespace(data=[1.0+i*.1, 0.0, 0.0, 0.0, 0.0, 0.0, 1, 0, 1, 0]))
  self.assertEqual(len(a.proxy_history),10)
  self.assertEqual(len(a.sync_failures),0)
  cb(SimpleNamespace(data=[2.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1, 0, 1, 0]))
  self.assertTrue(any(f['reason']=='proxy_queue_overflow' and f['sim_s']==1.0 for f in a.sync_failures))

 def test_pending_tail_save_and_removal_drains_queued_samples(self):
  import unittest.mock
  tf=self.FakeTF();tf.available[1.05]=(1.05,0.,0.)
  a=self.fake_audit(tf,robot_sim=1.10)
  a.odom_history.append({'sim_s':1.00,'linear_speed':.5})
  a.odom_history.append({'sim_s':1.10,'linear_speed':.5})
  self.assertEqual(len(a.rows),0)
  with unittest.mock.patch('time.sleep',side_effect=lambda s:a.sample()):
   a.drain(1.05)
  self.assertEqual(len(a.rows),1)
  self.assertEqual(a.last_sample,1.05)

 def test_removal_between_lookup_and_append_rejects_append(self):
  tf=self.FakeTF();tf.available[1.05]=(1.05,0.,0.)
  a=self.fake_audit(tf,robot_sim=1.10)
  a.odom_history.append({'sim_s':1.00,'linear_speed':.5})
  a.odom_history.append({'sim_s':1.10,'linear_speed':.5})
  a.mark_removed(1.08)
  before_count=len(a.rows)
  row={'sim_s':1.05,'speed_mps':.5,'phase':'outbound','proxy_present':1}
  res=a.append_sample(row)
  self.assertFalse(res)
  self.assertEqual(len(a.rows),before_count)

class AuditLifecycleConcurrency(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  if 'rclpy' not in sys.modules:
   import types
   m=types.ModuleType('rclpy');tm=types.ModuleType('rclpy.time')
   class FakeTime:
    def __init__(self,*,seconds=0,nanoseconds=0):
     self.nanoseconds=int(round(seconds*1e9)) if seconds else int(nanoseconds)
   tm.Time=FakeTime;m.time=tm
   sys.modules['rclpy']=m;sys.modules['rclpy.time']=tm

 def fake_audit(self,robot_sim=1.0):
  import collections,threading,types
  from test_dynamic_navigation import Audit
  a=Audit.__new__(Audit);a.lock=threading.Lock()
  a.rows=[];a.plans=[];a.states=[];a.guard_states=[]
  a.phase='arming';a.target=None;a.removed=False;a.last_sample=-1.
  a.robot_finish_sim_s=None;a.outbound_start=None;a.cutoff=None
  a.robot_history=collections.deque(maxlen=40);a.proxy_history=collections.deque(maxlen=10)
  a.odom_history=collections.deque(maxlen=50);a.cmd_history={'nav':collections.deque(maxlen=50),'final':collections.deque(maxlen=50)}
  a.scan_hits=collections.deque(maxlen=50);a.track_hits=collections.deque(maxlen=50)
  a.sync_failures=collections.deque(maxlen=100);a.scope_failures={'arming':0,'outbound':0,'other':0}
  a.topic=None;a.scan_hit_sim_s=None;a.track_sim_s=None;a.commands={}
  a.radius=.22;a.perception={'scan_messages':0,'scan_hits_total':0,'scan_hits_max':0,'global_hits_max':0,'local_hits_max':0}
  a.gz=types.SimpleNamespace(subscribe=lambda *args:None,unsubscribe=lambda *args:None)
  a.Double_V=object()
  a.b=types.SimpleNamespace(
   snapshot=lambda:{'sim_s':robot_sim,'x':1.0,'y':0.0,'z':0.0,'yaw':0.0},
   tf=types.SimpleNamespace(can_transform=lambda *args:True,lookup_transform=lambda *args:types.SimpleNamespace(transform=types.SimpleNamespace(translation=types.SimpleNamespace(x=0.,y=0.,z=0.),rotation=types.SimpleNamespace(x=0.,y=0.,z=0.,w=1.)))),
   odom_sample=None,
   node=types.SimpleNamespace(get_clock=lambda:types.SimpleNamespace(now=lambda:types.SimpleNamespace(nanoseconds=int(round(robot_sim*1e9)))))
  )
  return a

 def test_case1_to_case2_interval_reset(self):
  a=self.fake_audit()
  # Case 1 lifecycle
  a.attach({'name':'c1','case':'crossing','radius_m':.22})
  a.outbound_start=1.0
  a.robot_finish_sim_s=2.0
  a.phase='after_goal'
  # Case 2 attach must reset interval atomically
  a.attach({'name':'c2','case':'opposing','radius_m':.22})
  self.assertIsNone(a.outbound_start)
  self.assertIsNone(a.robot_finish_sim_s)
  self.assertIsNone(getattr(a,'cutoff',None))
  # Case 2 outbound with delayed tail
  a.outbound_start=5.0
  a.robot_history.append({'sim_s':5.45,'x':0.,'y':0.,'z':0.,'yaw':0.})
  a.robot_history.append({'sim_s':5.55,'x':0.,'y':0.,'z':0.,'yaw':0.})
  a.odom_history.append({'sim_s':5.45,'linear_speed':.5})
  a.odom_history.append({'sim_s':5.55,'linear_speed':.5})
  a.proxy_history.append({'sim_s':5.5,'elapsed':.5,'x':1.,'y':0.,'z':0.,'yaw':0.,'active':1,'done':0,'contact_available':1,'robot_contacts':0})
  a.b.snapshot=lambda:{'sim_s':5.55,'x':0.,'y':0.,'z':0.,'yaw':0.}
  a.sample()
  self.assertEqual(len(a.rows),1)
  self.assertEqual(a.rows[0]['phase'],'outbound')
  a.robot_finish_sim_s=6.0
  # Case 3 attach resets interval and arming failure does not drain against old finish
  a.attach({'name':'c3','case':'balcony','radius_m':.22})
  self.assertIsNone(a.outbound_start)
  self.assertIsNone(a.robot_finish_sim_s)

 def test_post_cutoff_inflight_append_rejected(self):
  a=self.fake_audit()
  a.attach({'name':'p1','case':'crossing','radius_m':.22})
  a.rows.append({'sim_s':1.0,'proxy_sim_s':1.0,'phase':'outbound','proxy_present':1})
  # Drain with cutoff 1.10 sets cutoff before wait
  a.drain(1.10)
  self.assertEqual(a.cutoff,1.10)
  # In-flight sample at 1.15 (> cutoff) must be rejected
  inflight_row={'sim_s':1.15,'proxy_sim_s':1.15,'phase':'outbound','proxy_present':1}
  appended=a.append_sample(inflight_row,cursor=1.15)
  self.assertFalse(appended)
  # Direct call without cursor also rejected by row sim_s > cutoff
  self.assertFalse(a.append_sample({'sim_s':1.20,'proxy_present':1}))
  # Removal marker at 1.10 succeeds without ValueError from newer rows
  a.mark_removed(1.10)
  self.assertTrue(a.removed)
  self.assertAlmostEqual(a.rows[-1]['sim_s'],1.10)

 def test_drain_cursor_advance_vs_inflight_append_no_rollback_duplicates(self):
  a=self.fake_audit(robot_sim=1.10)
  a.attach({'name':'p2','case':'crossing','radius_m':.22})
  a.proxy_history.append({'sim_s':1.05,'elapsed':.05,'x':1.,'y':0.,'z':0.,'yaw':0.,'active':1,'done':0,'contact_available':1,'robot_contacts':0})
  # Drain with immediate cutoff timeout (simulate timeout without sample running)
  import unittest.mock
  with unittest.mock.patch('time.monotonic',side_effect=[0.0, 3.0, 3.0]):
   a.drain(1.05)
  self.assertEqual(a.last_sample,1.05)
  self.assertTrue(any(f.get('reason')=='undrained_proxy_sample' and f.get('sim_s')==1.05 for f in a.sync_failures))
  # In-flight sample now completes with older/equal cursor 1.05: MUST reject
  row={'sim_s':1.05,'proxy_sim_s':1.05,'phase':'outbound','proxy_present':1}
  res=a.append_sample(row,cursor=1.05)
  self.assertFalse(res)
  self.assertEqual(len(a.rows),0)
  self.assertEqual(a.last_sample,1.05)

 def test_exception_finish_none_pending_failure(self):
  import tempfile
  a=self.fake_audit(robot_sim=1.20)
  a.attach({'name':'p3','case':'crossing','radius_m':.22})
  a.outbound_start=1.00
  a.plans=[{'frame':'map','phase':'outbound','points':[[0.,0.],[10.,0.]]}]
  # Queue proxy at 1.15 with missing robot bracket
  a.proxy_history.append({'sim_s':1.15,'elapsed':.15,'x':1.,'y':0.,'z':0.,'yaw':0.,'active':1,'done':0,'contact_available':1,'robot_contacts':0})
  a.robot_history.append({'sim_s':1.00,'x':0.,'y':0.,'z':0.,'yaw':0.})
  # No finish set (robot_finish_sim_s is None)
  self.assertIsNone(a.robot_finish_sim_s)
  # Backend clock/snapshot at 1.20
  a.b.snapshot=lambda:{'sim_s':1.20,'x':0.,'y':0.,'z':0.,'yaw':0.}
  # Drain loop exits when sim_now - start_sim > .20, or after 2s wall timeout
  with tempfile.TemporaryDirectory() as d:
   data=a.save(Path(d))
  # Must have drained against current sim 1.20 and failed closed with sync failure
  self.assertFalse(data['telemetry_pass'])
  self.assertFalse(data['coverage_pass'])
  self.assertTrue(any(f.get('reason') in ('missing_robot_bracket','undrained_proxy_sample') for f in data['sync_failures']))

 def test_bounded_failure_stress(self):
  a=self.fake_audit()
  a.attach({'name':'p4','case':'crossing','radius_m':.22})
  # Generate 300 arming failures
  for i in range(300):
   a._record_sync_failure('proxy_queue_overflow',0.1+i*0.001)
   a._record_sync_failure('missing_robot_bracket',0.1+i*0.001)
  # Failure list must be bounded
  self.assertLessEqual(len(a.sync_failures),100)
  # Now start outbound
  a.outbound_start=5.0
  a.robot_finish_sim_s=6.0
  # Outbound failure occurs
  a._record_sync_failure('missing_robot_bracket',5.5)
  # Coverage must catch outbound failure without arming saturation masking it
  c=a.coverage()
  self.assertFalse(c['pass'])
  self.assertIn('missing_robot_bracket',c['failures'])

 def test_audit_seal_lifecycle_and_dataset_stability(self):
  import csv,tempfile,types,unittest.mock
  a=self.fake_audit(robot_sim=1.10)
  subscribed=[]
  a.gz.subscribe=lambda *args:subscribed.append(args[2])
  a.attach({'name':'seal_test','case':'crossing','radius_m':.22})
  self.assertFalse(a.sealed)
  cb=subscribed[0]
  a.outbound_start=1.00
  a.plans=[{'frame':'map','phase':'outbound','points':[[0.,0.],[10.,0.]]}]
  row1={'sim_s':1.00,'proxy_sim_s':1.00,'proxy_x':3.,'proxy_y':0.,'phase':'outbound','proxy_present':1,'clearance_m':.3,'center_distance_m':2.,'speed_mps':.5,'contact_available':1,'robot_contacts':0,'map_pose':[1.,0.,0.],'goal_distance_m':5.}
  self.assertTrue(a.append_sample(row1,cursor=1.00))
  # In-flight completion during drain is allowed
  row_during={'sim_s':1.05,'proxy_sim_s':1.05,'proxy_x':3.,'proxy_y':0.,'phase':'outbound','proxy_present':1,'clearance_m':.3,'center_distance_m':2.,'speed_mps':.5,'contact_available':1,'robot_contacts':0,'map_pose':[1.05,0.,0.],'goal_distance_m':5.}
  appended_during=False
  def sleep_hook(s):
   nonlocal appended_during
   if not appended_during:
    # during drain append allowed
    appended_during=a.append_sample(row_during,cursor=1.05)
    # latest proxy reaches cutoff to unblock drain loop without 2s timeout
    a.proxy_history.append({'sim_s':1.10,'elapsed':.10,'x':1.,'y':0.,'z':0.,'yaw':0.,'active':1,'done':0,'contact_available':1,'robot_contacts':0})
    a.last_sample=1.10
  with unittest.mock.patch('time.sleep',side_effect=sleep_hook):
   a.drain(1.10)
  self.assertTrue(appended_during)
  self.assertTrue(a.sealed)
  # Delayed eligible completion after sealed must be rejected
  row_late={'sim_s':1.08,'proxy_sim_s':1.08,'phase':'outbound','proxy_present':1,'clearance_m':.3,'center_distance_m':2.,'speed_mps':.5,'contact_available':1,'robot_contacts':0}
  self.assertFalse(a.append_sample(row_late,cursor=1.08))
  # Proxy cb post-seal ignored without failure mutations
  cb(types.SimpleNamespace(data=[1.08, 0.0, 0.0, 0.0, 0.0, 0.0, 1, 0, 1, 0]))
  a._record_sync_failure('post_seal_failure',1.08)
  self.assertFalse(any(f['sim_s']==1.08 for f in a.sync_failures))
  with tempfile.TemporaryDirectory() as d:
   data=a.save(Path(d))
   with (Path(d)/'trajectory.csv').open() as f:
    rows_written=list(csv.DictReader(f))
   self.assertEqual(len(rows_written),2)
   self.assertEqual(data['samples'],2)
   self.assertEqual(data['drain_sim_deadline_s'],.20)
   self.assertEqual(data['drain_wall_deadline_s'],2.0)
  # Attach resets sealed state and allows new samples
  a.attach({'name':'seal_test2','case':'crossing','radius_m':.22})
  self.assertFalse(a.sealed)
  self.assertTrue(a.append_sample({'sim_s':2.00,'proxy_sim_s':2.00,'phase':'outbound','proxy_present':1},cursor=2.00))

class RestartSpeedAudit(unittest.TestCase):
 def rows(self):
  rows=[]
  for i in range(101):
   t=i*.1;turn=2.<=t<=3.;ramp=3.<t<4.5
   rows.append({'sim_s':t,'x':t*.4,'y':0.,'yaw':0.,'goal_distance_m':20.-t*.4,
    'speed_mps':0. if turn else .2 if ramp else .55,'nav_v':0. if turn else .55,
    'nav_w':.4 if turn else 0.,'angular_speed_rps':.4 if turn else 0.})
  return rows
 def test_only_opted_in_measured_turn_gets_restart(self):
  rows=self.rows();path=[(0.,0.),(20.,0.)]
  self.assertFalse(speed_audit(rows,path)['pass'])
  audit=speed_audit(rows,path,restart_grace=1.5)
  self.assertTrue(audit['pass'],audit['failures'])
  self.assertTrue(any(s['phase']=='restart' for s in audit['samples']))
  for row in rows:row.pop('angular_speed_rps')
  self.assertFalse(speed_audit(rows,path,restart_grace=1.5)['pass'])
 def test_deadline_stop_and_overspeed_still_fail(self):
  for t,speed in [(4.5,.2),(6.,0.),(3.5,.61)]:
   rows=self.rows();rows[round(t*10)]['speed_mps']=speed
   self.assertFalse(speed_audit(rows,[(0.,0.),(20.,0.)],restart_grace=1.5)['pass'])
 def test_rejected_grace_values(self):
  for value in [-1.,1.51,float('nan'),True]:
   rows=self.rows()
   for row in rows:row.update(speed_mps=.55,nav_v=.55,nav_w=0.,angular_speed_rps=0.)
   self.assertFalse(speed_audit(rows,[(0.,0.),(20.,0.)],restart_grace=value)['pass'])

class LatestPlanSpeedAudit(unittest.TestCase):
 def rows(self):
  return [dict(r,phase='home') for r in SpeedAudit().rows()]
 def plan(self,index,receipt,header,y=0.,phase='home',frame='map'):
  return dict(index=index,sim_seconds=receipt,header_sim_s=header,phase=phase,frame=frame,points=[(0.,y),(20.,y)])
 def test_lower_first_path_upper_replan(self):
  rows=self.rows()
  for r in rows:
   if r['sim_s']>=4.:r['y']=1.
  plans=[self.plan(0,0.,0.),self.plan(1,4.,4.,1.)]
  audit=speed_audit(rows,[],plans=plans)
  self.assertTrue(audit['pass'],audit['failures'])
  self.assertEqual(audit['samples'][39]['plan_index'],0)
  self.assertEqual(audit['samples'][40]['plan_index'],1)
  self.assertEqual(audit['samples'][40]['plan_header_sim_s'],4.)
 def test_future_and_other_leg_plans_not_selected(self):
  plans=[self.plan(0,0.,0.),self.plan(1,3.,6.,1.),self.plan(2,10.,0.,1.),self.plan(3,3.,3.,1.,phase='outbound'),self.plan(4,3.,3.,1.,frame='odom')]
  audit=speed_audit(self.rows(),[],plans=plans)
  self.assertEqual(audit['samples'][40]['plan_index'],0)
  self.assertEqual(audit['samples'][60]['plan_index'],1)
 def test_receipt_order_and_equal_receipt_latest_observed(self):
  plans=[self.plan(2,2.,1.,1.),self.plan(0,0.,0.),self.plan(3,2.,0.,0.)]
  audit=speed_audit(self.rows(),[],plans=plans)
  self.assertEqual(audit['samples'][30]['plan_index'],3)
 def test_missing_after_start_is_data_failure(self):
  audit=speed_audit(self.rows(),[],plans=[self.plan(0,2.,2.)])
  self.assertIn('speed_data',audit['failures'])
  self.assertIn('speed_data',speed_audit(self.rows(),[],plans=[])['failures'])
  rows=self.rows()
  for row in rows:row.pop('phase')
  plan=self.plan(0,0.,0.);plan.pop('phase')
  self.assertIn('speed_data',speed_audit(rows,[],plans=[plan])['failures'])
 def test_initial_no_plan_keeps_all_speed_checks(self):
  rows=self.rows();plans=[self.plan(0,1.4,1.4)]
  self.assertTrue(speed_audit(rows,[],plans=plans)['pass'])
  rows[2]['speed_mps']=.61
  self.assertIn('overspeed',speed_audit(rows,[],plans=plans)['failures'])
 def test_malformed_plan_times_fail_even_with_valid_plan(self):
  for key in ['sim_seconds','header_sim_s']:
   for value in [float('nan'),float('inf'),-1.,True,'0',None]:
    plans=[self.plan(0,0.,0.),self.plan(1,1.,1.)];plans[1][key]=value
    self.assertIn('speed_data',speed_audit(self.rows(),[],plans=plans)['failures'])
 def test_degenerate_reference_fails_but_short_goal_chord_is_not_data_error(self):
  rows=self.rows();plan=self.plan(0,0.,0.);plan['points']=[(0.,0.),(0.,0.)]
  self.assertIn('speed_data',speed_audit(rows,[],plans=[plan])['failures'])
  plan['points']=[(0.,0.),(4.1,0.)]
  self.assertNotIn('speed_data',speed_audit(rows,[],plans=[plan])['failures'])
 def test_bad_plan_containers_fail_without_losing_speed_checks(self):
  rows=self.rows();rows[0]['speed_mps']=.61
  for plans in [True,1,'bad',{}]:
   audit=speed_audit(rows,[],plans=plans)
   self.assertIn('speed_data',audit['failures']);self.assertIn('overspeed',audit['failures'])
 def test_omitted_plans_keeps_legacy_result(self):
  rows=self.rows();path=[(0.,0.),(20.,0.)]
  self.assertEqual(speed_audit(rows,path),speed_audit(rows,path,plans=()))

if __name__=='__main__':unittest.main()

