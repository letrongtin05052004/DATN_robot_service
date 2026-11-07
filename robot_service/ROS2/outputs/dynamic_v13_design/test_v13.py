"""Unit tests for v1.3 (onset_velocity, risk_inputs, YieldLatch). usage: python3 -I test_v13.py <guard.py>"""
import sys,math,runpy
from collections import deque
g=runpy.run_path(sys.argv[1]);OV=g['onset_velocity'];RI=g['risk_inputs'];YL=g['YieldLatch']
class SS:
    def __init__(self,blocked):self.b=blocked
    def blocks(self,t,q):return self.b
def track(pts,**kw):q={'points':deque(pts,maxlen=25),'vx':0.,'vy':0.,'x':pts[-1][1],'y':pts[-1][2]};q.update(kw);return q
# onset_velocity: needs >=3 samples over >=.2 s
assert OV(1.,track([(.9,0,0),(1.,0,.04)])) is None
assert OV(1.,track([(.95,0,0),(.97,0,0),(1.,0,.03)])) is None            # span < .2
v=OV(1.,track([(.6,0,0),(.7,0,.04),(.8,0,.08),(.9,0,.12),(1.,0,.16)]))  # .4 m/s in y, only last .4 s used
assert abs(v[0])<1e-9 and abs(v[1]-.4)<1e-9,v
# standing-start: blocked by L1.1, fresh, not was_moving, 1 s speed small, short speed .4 -> admitted with short velocity
pts=[(t/10,5.75,11.95) for t in range(0,7)]+[(.7,5.75,11.93),(.8,5.75,11.89),(.9,5.75,11.85),(1.,5.75,11.81)]
q=track(pts,fresh_ok=True);tp=(5.75,11.81,0.,-.05,1.)
out=RI(1.,[tp],[q],SS(True));assert len(out)==1 and out[0][0][3]<-.3 and out[0][1] is q,out
# not fresh -> blocked track stays out (static box behaviour unchanged)
assert RI(1.,[tp],[track(pts,fresh_ok=False)],SS(True))==[]
# already walking (was_moving) -> original tuple only if not blocked; never the short window
qw=track(pts,fresh_ok=True,was_moving=True)
assert RI(1.,[tp],[qw],SS(False))==[(tp,qw)] and RI(1.,[tp],[qw],SS(True))==[]
# 1 s speed already >= .20 -> unchanged
tp2=(5.75,11.81,0.,-.3,1.);assert RI(1.,[tp2],[q],SS(False))==[(tp2,q)]
# short-window speed below .20 -> unchanged
slow=track([(t/10,0,0.) for t in range(6)]+[(.6,0,.01),(.7,0,.02),(.8,0,.03),(.9,0,.04),(1.,0,.05)],fresh_ok=True)
assert RI(1.,[(0,.05,0,0,1.)],[slow],SS(True))==[]
# YieldLatch, corridor along x, robot at origin heading +x
def ev(tp):return [{'x':tp[0],'y':tp[1],'mode':'imminent_intersection'}]
L=YL();body={'x':1.0,'y':1.0,'vx':0.,'vy':-.4};tp=(1.0,1.0,0.,-.4,1.);pairs=[(tp,body)]
assert L.update(0.,(0,0,0),0.,pairs,ev(tp),[body])                       # armed (approaching from +y)
body.update(y=.3);tp=(1.,.3,0.,-.4,1.)
assert L.update(1.,(0,0,0),0.,[(tp,body)],[],[body])                     # inside lane, plain rule silent -> hold
body.update(y=-.5);tp=(1.,-.5,0.,-.4,1.)
assert L.update(2.,(0,0,0),0.,[(tp,body)],[],[body])                     # still inside (.5 <= .61)
body.update(y=-.7);tp=(1.,-.7,0.,-.4,1.)
assert not L.update(3.,(0,0,0),0.,[(tp,body)],[],[body]) and L.exits[-1][1]=='clear'
# exits: stopped / behind / gone / no axis / timeout
for setup,reason in [(dict(vy=-.05),'stopped'),(dict(x=-.6),'behind')]:
    L=YL();b={'x':1.,'y':.3,'vx':0.,'vy':-.4};t0=(1.,.3,0.,-.4,1.);L.update(0.,(0,0,0),0.,[(t0,b)],ev(t0),[b])
    b.update(setup);t1=(b['x'],b['y'],b['vx'],b['vy'],1.)
    assert not L.update(.5,(0,0,0),0.,[(t1,b)],[],[b]) and L.exits[-1][1]==reason,(reason,L.exits)
L=YL();b={'x':1.,'y':.3,'vx':0.,'vy':-.4};t0=(1.,.3,0.,-.4,1.);L.update(0.,(0,0,0),0.,[(t0,b)],ev(t0),[b])
assert not L.update(.1,(0,0,0),0.,[],[],[]) and L.exits[-1][1]=='gone'
L=YL();L.update(0.,(0,0,0),0.,[(t0,b)],ev(t0),[b]);assert not L.update(.1,(0,0,0),None,[(t0,b)],[],[b]) and L.exits[-1][1]=='no_axis'
L=YL();b={'x':1.,'y':.3,'vx':0.,'vy':.0001+.12};t0=(1.,.3,0.,.1201,1.);L.update(0.,(0,0,0),0.,[(t0,b)],ev(t0),[b])
assert L.update(7.9,(0,0,0),0.,[(t0,b)],[],[b]) and not L.update(8.1,(0,0,0),0.,[(t0,b)],[],[b]) and L.exits[-1][1]=='timeout'
# never arms without an imminent_intersection evidence for that exact track
L=YL();b={'x':1.,'y':.3,'vx':0.,'vy':-.4};assert not L.update(0.,(0,0,0),0.,[((1.,.3,0.,-.4,1.),b)],[{'x':9,'y':9,'mode':'imminent_intersection'}],[b])
print('V13_UNIT_PASS')
