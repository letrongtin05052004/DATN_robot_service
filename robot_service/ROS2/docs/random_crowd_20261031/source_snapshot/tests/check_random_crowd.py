import sys,unittest,math,queue,threading,time,tempfile
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from crowd_scenarios import crowd,make_grid,free_points,NAMES
from crowd_dashboard import CrowdControl

class Setup(unittest.TestCase):
 def test_spread_replay_and_new_seed(self):
  a=crowd(6,31,(8,10.5));b=crowd(6,31,(8,10.5));self.assertEqual(a,b);self.assertNotEqual(a['people'],crowd(6,32,(8,10.5))['people'])
  for i,p in enumerate(a['people']):
   self.assertGreaterEqual(math.dist(p['xy'],(8,10.5)),2.5)
   for q in a['people'][i+1:]:self.assertGreaterEqual(math.dist(p['xy'],q['xy']),2.)
 def test_counts_rejected(self):
  for count in [0,7,True]:
   with self.assertRaises(ValueError):crowd(count,31,(8,10.5))
 def test_grid_stays_out_of_core_rooms_and_outside_balcony(self):
  g=make_grid();points=free_points(g);self.assertGreater(len(points),300)
  self.assertTrue(all(not(-9.5<x<9.5 and -12.5<y<9.2) for x,y in points));self.assertTrue(all(y>=-14.675 for x,y in points))

class AsyncControls(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.calls=[];self.models={n:{} for n in NAMES[:3]};self.c=None;self.block=threading.Event();self.block.set();parent=self
  class RPC:
   def call(self,op,**kw):
    parent.calls.append((op,kw));parent.block.wait(2)
    if op=='scene':return [{'name':n} for n in parent.models]
    if op=='remove':parent.models.pop(kw['name'],None)
    if op=='enable':
     def reply():
      time.sleep(.06);v=[1.]*18;v[6]=float(kw['enabled']);parent.c._telemetry(kw['name'],SimpleNamespace(data=v))
     threading.Thread(target=reply,daemon=True).start()
    return True
   def close(self):pass
  self.c=CrowdControl(self.temp.name,rpc_factory=RPC);self.wait(lambda:not self.c.snapshot()['busy'])
 def tearDown(self):self.block.set();self.c.close();self.temp.cleanup()
 def wait(self,p):
  until=time.monotonic()+3
  while time.monotonic()<until:
   if p():return
   time.sleep(.01)
  self.fail('Timeout')
 def test_pause_and_resume_confirm_every_model_nonblocking(self):
  self.block.clear();t=time.monotonic();self.assertTrue(self.c.request('resume'));self.assertLess(time.monotonic()-t,.04);self.assertFalse(self.c.request('pause'));self.block.set();self.wait(lambda:not self.c.snapshot()['busy']);self.assertEqual(self.c.snapshot()['active_count'],3)
  self.c.request('pause');self.wait(lambda:not self.c.snapshot()['busy']);self.assertFalse(self.c.snapshot()['active'])
 def test_one_stale_person_does_not_show_whole_group_ready(self):
  for n in NAMES[:3]:self.c._telemetry(n,SimpleNamespace(data=[1.]*18))
  self.c.rows[NAMES[1]]=(time.monotonic()-3,[1.]*18);self.assertFalse(self.c.snapshot()['fresh'])
 def test_remove_every_owned_name(self):
  self.c.request('remove');self.wait(lambda:not self.c.snapshot()['busy']);self.assertFalse(self.c.snapshot()['present']);self.assertEqual(len([op for op,_ in self.calls if op=='remove']),3)

class Reconnect(unittest.TestCase):
 def test_retry_after_initial_connection_failure(self):
  calls=[]
  class RPC:
   def call(self,op,**kw):return []
   def close(self):pass
  def factory():
   calls.append(1)
   if len(calls)==1:raise RuntimeError('Gazebo not ready')
   return RPC()
  with tempfile.TemporaryDirectory() as folder:
   c=CrowdControl(folder,rpc_factory=factory)
   try:
    for _ in range(100):
     if not c.snapshot()['busy']:break
     time.sleep(.01)
    self.assertIn('Gazebo not ready',c.snapshot()['error']);self.assertTrue(c.request('inspect'))
    for _ in range(100):
     if not c.snapshot()['busy']:break
     time.sleep(.01)
    self.assertFalse(c.snapshot()['present']);self.assertFalse(c.snapshot()['error'])
   finally:c.close()


if __name__=='__main__':unittest.main()
