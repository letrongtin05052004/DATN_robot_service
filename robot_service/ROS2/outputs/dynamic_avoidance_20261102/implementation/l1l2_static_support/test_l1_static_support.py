"""Unit tests for StaticSupport. usage: python3 -I test_l1_static_support.py <guard.py>"""
import sys,math,runpy
S=runpy.run_path(sys.argv[1])['StaticSupport']
def scan(t,ss,pts):ss.update(t,pts)
box=[(2.+i*.02,1.) for i in range(10)]
# 1 persistent after >=1.0s continuous hits, not before
ss=S()
for k in range(10):scan(k/10,ss,box)
assert ss.fraction(.9,(2.1,1.),box)[0]==0.
scan(1.0,ss,box);assert ss.fraction(1.0,(2.1,1.),box)[0]==1.
# 2 duplicate stamp is a no-op (never resets memory)
scan(1.0,ss,box);assert ss.fraction(1.0,(2.1,1.),box)[0]==1.
# 3 time rewind and >1s gap reset
s2=S();[scan(k/10,s2,box) for k in range(12)];scan(.5,s2,box);assert s2.fraction(.5,(2.1,1.),box)[0]==0.
s3=S();[scan(k/10,s3,box) for k in range(12)];scan(3.,s3,box);assert s3.fraction(3.,(2.1,1.),box)[0]==0.
# 4 gap > GAP breaks continuity
s4=S();[scan(k/10,s4,box) for k in range(6)];scan(.9,s4,box);scan(1.5,s4,box);assert s4.fraction(1.5,(2.1,1.),box)[0]==0.
# 5 moving body (0.3 m/s) never persistent
s5=S()
for k in range(40):
    t=k/10;leg=[(1.+.3*t+.01*i,0.) for i in range(6)];scan(t,s5,leg)
    f,_=s5.fraction(t,(1.+.3*t,0.),leg);assert f is None or f<.5,(t,f)
# 6 mark/blocks/hysteresis
s6=S();[scan(k/10,s6,box) for k in range(15)];tr={'x':2.1,'y':1.}
s6.mark(1.4,tr,box);assert tr['static_seen'] and s6.blocks(1.4,tr) and s6.blocks(1.69,tr) and not s6.blocks(1.71,tr)
tr2={'x':2.1,'y':1.,'was_moving':True};s6.mark(1.4,tr2,box);assert 'static_until' not in tr2 and not s6.blocks(1.4,tr2)
# 7 weak support (None or < CLEAN_POINTS) extends block only for static_seen tracks
s6.mark(1.6,tr,[]);assert s6.blocks(1.85,tr)
fresh={'x':9.,'y':9.};s6.mark(1.6,fresh,[]);assert not s6.blocks(1.6,fresh)
# 8 non-finite inputs ignored
s8=S();s8.update(float('nan'),box);assert s8.t is None;s8.update(0.,[(float('nan'),1.),None]+box);assert len(s8.last)>0
print('L1_UNIT_PASS')
