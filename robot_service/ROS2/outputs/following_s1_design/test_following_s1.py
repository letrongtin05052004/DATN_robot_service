"""Unit tests for FollowingHeadway v2+S1 + corridor_free_gaps, in the ODOM frame with a non-identity map transform.
usage: python3 -I test_following_v2.py <guard.py>"""
import sys,math,runpy
from collections import deque
g=runpy.run_path(sys.argv[1]);FH=g['FollowingHeadway'];GAPS=g['corridor_free_gaps']
# map: north corridor walls at map y 9.825 / 12.225; odom = map rotated by pi about Home (8, 10.5)
def to_map(x,y):return 8.-x,10.5-y
def occ_factory(extra=None):
    def occ(x,y):
        mx,my=to_map(x,y)
        if my<=9.825 or my>=12.225:return True
        return bool(extra and extra(mx,my))
    return occ
def odom(mx,my):return 8.-mx,10.5-my
AXIS=math.pi/2-math.pi/2   # plan axis 0 (map x) minus map yaw pi -> -pi (odom); pass the unsigned 0 like production
CY=0.-math.pi              # corridor_yaw = plan_axis - map_yaw
# robot heading west in map = +x in odom (yaw 0)
# 1 free gaps: person at map y 10.65 -> north gap 12.225-10.65-.25 = 1.325, south gap 10.65-9.825-.25 = .575
px,py=odom(1.0,10.65);gl,gr=GAPS(px,py,0.,occ_factory())
assert abs(max(gl,gr)-1.325)<=.06 and abs(min(gl,gr)-.575)<=.06,(gl,gr)
# person on centre 11.025 with a box narrowing north to make 0.95 m
px,py=odom(1.0,11.025);gl,gr=GAPS(px,py,0.,occ_factory(lambda mx,my:my>=11.025+.25+.95))
assert max(gl,gr)<1.03,(gl,gr)
def body(mx,my,vx=0.,vy=0.):x,y=odom(mx,my);return {'x':x,'y':y,'vx':vx,'vy':vy,'points':deque([(0,x,y)])}
def step(h,t,robot_map,b,v=.3,gap_fn=None,cy=CY):
    rx,ry=odom(*robot_map);tp=(b['x'],b['y'],b['vx'],b['vy'],2.)
    return h.update(t,(rx,ry,0.),v,cy,[(tp,b)],[b],gap_fn)
gap_ok=lambda px,py,a:GAPS(px,py,a,occ_factory())
gap_narrow=lambda px,py,a:GAPS(px,py,a,occ_factory(lambda mx,my:my>=11.025+.25+.95 or my<=11.025-.25-.4))
# 2 arming + follow: same-direction walker ahead 1.6 m (odom +x, walking +x at .35) -> follow cap < .59
h=FH();b=body(3.0,11.025,.35,0.);l,ev=step(h,0.,(4.6,11.025),b)
assert ev and ev[0]['mode']=='headway_follow' and l<.59,(l,ev)
# 3 oncoming body (walking -x odom) is NOT armed (Case 1)
h=FH();l,ev=step(h,0.,(5.0,11.025),body(3.0,11.025,-.4,0.));assert l is None and ev==[],ev
# 4 stationary + gap ok + front<=2 -> passing after .5 s; NOT before
h=FH();b=body(3.5,10.65)
for k in range(5):l,ev=step(h,k/10,(5.0,11.025),b,gap_fn=gap_ok)
assert ev[0]['state']!='passing'
for k in range(5,8):l,ev=step(h,k/10,(5.0,11.025),b,gap_fn=gap_ok)
assert ev[0]['state']=='passing' and abs(l-.35)<1e-9,(l,ev)
# 5 single-frame speed noise does not leave passing / reset stationary
b['vx']=.2;l,ev=step(h,.8,(5.0,11.025),b,gap_fn=gap_ok);b['vx']=0.
assert ev[0]['state']=='passing'
# 5b noise frame DURING stationary confirmation must not restart the .5 s clock (run_1 chatter mechanism)
h=FH();b=body(3.5,10.65)
for k in range(4):step(h,k/10,(5.0,11.025),b,gap_fn=gap_ok)
b['vx']=.2;step(h,.4,(5.0,11.025),b,gap_fn=gap_ok);b['vx']=0.
for k in range(5,7):l,ev=step(h,k/10,(5.0,11.025),b,gap_fn=gap_ok)
assert ev[0]['state']=='passing',ev
# 6 real resume >= .25 for >= .5 s leaves passing
b['vx']=.35
for k in range(9,16):l,ev=step(h,k/10,(5.0,11.025),b,gap_fn=gap_ok)
assert ev[0]['state']!='passing' and any(r=='resumed' for _,r,*_ in h.exits),h.exits
# 7 narrow gap (0.95 m) -> never passing, stops behind
h=FH();b=body(3.9,11.025)
for k in range(12):l,ev=step(h,k/10,(5.0,11.025),b,gap_fn=gap_narrow)
assert ev[0]['state']=='stopped_behind' and l==.001,(l,ev)
# 8 no gap function or no corridor axis -> passing forbidden
h=FH();b=body(3.5,10.65)
for k in range(12):l,ev=step(h,k/10,(5.0,11.025),b,gap_fn=None)
assert ev[0]['state']!='passing'
h=FH()
for k in range(12):l,ev=step(h,k/10,(5.0,11.025),b,gap_fn=gap_ok,cy=None)
assert ev[0]['state']!='passing'
# 9 side by side (robot at lateral .75, front .16) in follow state -> no 0.001 (B3)
h=FH();b=body(3.5,10.65,.0,0.)
step(h,0.,(5.0,10.65),b)                                    # armed while behind in lane
l,ev=step(h,.1,(3.66,10.65+.75),b);assert ev[0]['state']=='beside' and l==.35,(l,ev)
# 10 robot past the body -> exit 'behind'
l,ev=step(h,.2,(3.0,11.4),b);assert l is None and any(r=='behind' for _,r,*_ in h.exits)
# 11 corridor axis sign: robot heading map +x (odom -x) with unsigned axis must still see a body ahead
h=FH();bx,by=odom(6.0,11.025);bb={'x':bx,'y':by,'vx':-.35,'vy':0.,'points':deque([(0,bx,by)])}
rx,ry=odom(4.5,11.025);l,ev=h.update(0.,(rx,ry,math.pi),.3,CY,[((bx,by,-.35,0.,2.),bb)],[bb],gap_ok)
assert ev and ev[0]['front_m']>0,(l,ev)
# 12 S1: decelerating walker with noisy lateral .53-.66 at front ~1.5 (diagnostic_v2_headway_1 27-43 s) -> NEVER beside
h=FH();b=body(3.0,10.65,.35,0.);step(h,0.,(4.5,10.65),b)      # armed earlier, in lane (as in the run)
for k,lt in enumerate([.53,.66,.58,.62,.55,.64,.60,.57]):
    l,ev=step(h,(k+1)/10,(4.5,10.65+lt),b)
    assert ev[0]['state']!='beside',(k,lt,ev)
# 13 S1 hysteresis at front 1.5: .82 enters, .75 holds, .68 leaves
h=FH();b=body(3.0,10.65,.35,0.);step(h,0.,(4.5,10.65),b)
l,ev=step(h,.1,(4.5,10.65+.82),b);assert ev[0]['state']=='beside' and l==.35,ev
l,ev=step(h,.2,(4.5,10.65+.75),b);assert ev[0]['state']=='beside',ev
l,ev=step(h,.3,(4.5,10.65+.68),b);assert ev[0]['state']!='beside',ev
# 14 S1 alongside (front <= .30) even at lat .45 -> beside, no 0.001
h=FH();b=body(3.0,10.65,0.,0.);step(h,0.,(4.5,10.65),b)
l,ev=step(h,.1,(3.25,10.65+.45),b);assert ev[0]['state']=='beside' and l==.35,(l,ev)
# 15 S1 robot behind at lat .62 (old threshold would say beside) with person stopped at front 1.0 -> stop-behind 0.001
h=FH();b=body(3.0,10.65,0.,0.);step(h,0.,(4.5,10.65),b)
l,ev=step(h,.1,(4.0,10.65+.62),b);assert ev[0]['state']=='stopped_behind' and l==.001,(l,ev)
print('FOLLOWING_S1_UNIT_PASS')
