"""Unit tests for StaticSupport L1 + L1.1. usage: python3 -I test_l11_static_support.py <guard.py>"""
import sys,math,runpy
from collections import deque
S=runpy.run_path(sys.argv[1])['StaticSupport']
INC=math.radians(200)/359;A0=-math.radians(100)   # 200 deg FOV like the sim LiDAR
def scan(origin,objs,yaw=0.):
    """Ray-cast circles (x,y,r); returns per-beam points (None = no return within 5 m)."""
    pts=[]
    for i in range(360):
        a=yaw+A0+i*INC;dx,dy=math.cos(a),math.sin(a);best=None
        for cx,cy,r in objs:
            fx,fy=origin[0]-cx,origin[1]-cy;b=fx*dx+fy*dy;c=fx*fx+fy*fy-r*r;disc=b*b-c
            if disc>=0:
                t=-b-math.sqrt(disc)
                if .15<t<5. and (best is None or t<best):best=t
        pts.append(None if best is None else (origin[0]+best*dx,origin[1]+best*dy))
    return pts
def track(x,y,hist):return {'x':x,'y':y,'points':deque(hist,maxlen=25)}
O=(0.,0.)
# 1 walking body entering previously-observed free space -> fresh_ok, not blocked
ss=S()
for k in range(11):t=k/10;ss.update(t,scan(O,[(2.,-.5+.3*t,.15)]),O)
q=track(2.,-.5+.3,[(t,2.,-.5+.3*t) for t in (.8,.9,1.)]);ss.mark(1.,q,scan(O,[(2.,-.2,.15)]))
assert q['fresh_ok'] and not ss.blocks(1.,q)
# 2 static object revealed from behind an occluder -> no free evidence -> blocked
ss=S()
for k in range(11):
    t=k/10;objs=[(2.,.5,.15)]+([(1.,.25,.12)] if t<.95 else [])   # occluder removed at t=1.0
    ss.update(t,scan(O,objs),O)
q=track(2.,.5,[(t,2.,.5) for t in (.8,.9,1.)]);ss.mark(1.,q,scan(O,[(2.,.5,.15)]))
assert not q['fresh_ok'] and ss.blocks(1.,q)
# 3 object in the rear blind sector earlier (outside 200 deg FOV) -> unobserved, not free
ss=S();front=[(3.,y,.3) for y in (-2.,-1.,0.,1.,2.)]                         # visible geometry ahead
for k in range(11):t=k/10;ss.update(t,scan(O,[(-2.,0.,.15)]+front,yaw=0.),O)   # (-2,0) behind: invisible
assert ss.scans,'test needs stored scans'
pts=scan(O,[(-2.,0.,.15)]+front,yaw=math.pi)                                   # robot turned around
ss.update(1.1,pts,O);q=track(-2.,0.,[(t,-2.,0.) for t in (.9,1.,1.1)]);ss.mark(1.1,q,pts)
assert not q['fresh_ok'] and ss.blocks(1.1,q)
# 4 persistence veto still works (L1)
ss=S();box=[(2.+i*.02,1.) for i in range(10)]
for k in range(15):ss.update(k/10,box,None)
assert ss.fraction(1.4,(2.1,1.),box)[0]==1.
# 5 duplicate stamp no-op; rewind resets memory and scans
ss.update(1.4,box,None);assert ss.fraction(1.4,(2.1,1.),box)[0]==1.
ss.update(.5,box,None);assert ss.fraction(.5,(2.1,1.),box)[0]==0. and ss.scans==[]
# 6 demotion backstop: confirmed, never moved, persistent support >= DEMOTE_S -> demoted, cannot re-promote
ss=S();q=track(2.1,1.,[(k/10,2.1,1.) for k in range(3)]);q['was_moving']=True
for k in range(30):
    t=k/10;ss.update(t,box,None);q['points'].append((t,2.1,1.));ss.mark(t,q,box)
assert not q['was_moving'] and q['demoted']==1 and ss.blocks(2.9,q)
# 7 a real body that walked >= DISP then stopped is NEVER demoted
ss=S();q=track(0.,0.,[(0.,0.,0.),(.1,.1,0.),(.2,.2,0.)]);q['was_moving']=True;ss.mark(.2,q,[])
for k in range(3,40):
    t=k/10;x=min(.1*k,1.);q['points'].append((t,x,0.));q['x']=x
    pts=[(x+.01*i,0.) for i in range(6)];ss.update(t,pts,None);ss.mark(t,q,pts)
assert q['was_moving'] and q.get('demoted',0)==0 and q['disp_max']>=.2
# 8 unknown (no support / no scans) is never motion
ss=S();q=track(5.,5.,[(0.,5.,5.)]*3);ss.mark(0.,q,[]);assert ss.blocks(0.,q)
# 9 non-finite input ignored
ss=S();ss.update(float('nan'),box,O);assert ss.t is None;ss.update(0.,[(float('nan'),1.),None]+box,(float('nan'),0.));assert ss.scans==[]
print('L11_UNIT_PASS')
