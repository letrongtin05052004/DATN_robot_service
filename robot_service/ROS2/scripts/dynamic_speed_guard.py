#!/usr/bin/env python3
"""LiDAR cluster motion / closest-approach speed limits through Nav2 SpeedLimit.

No Gazebo state or cmd_vel publisher. Geometry/map, goals and collision monitor
remain owned by Nav2. This is a conservative constant-velocity heuristic.
"""
import json,math
from collections import deque


def rectangular_corner(part):
    if len(part)<7:return False
    a,z=part[0],part[-1]
    # ponytail: asymmetric short-face guard (lo>=.035 beside hi>=.14, longer
    # than 2r=.134) catches noisy box facets. Short/short corners need a
    # separate rule; do not widen this one.
    for i in range(2,len(part)-2):
        b=part[i];u=(b[0]-a[0],b[1]-a[1]);v=(z[0]-b[0],z[1]-b[1])
        lu,lv=math.hypot(*u),math.hypot(*v);lo,hi=min(lu,lv),max(lu,lv)
        if not (lo>=.07 or (lo>=.035 and hi>=.14)):continue
        if abs((u[0]*v[0]+u[1]*v[1])/(lu*lv))>.3:continue
        e1=max(abs(u[0]*(p[1]-a[1])-u[1]*(p[0]-a[0]))/lu for p in part[:i+1])
        e2=max(abs(v[0]*(p[1]-b[1])-v[1]*(p[0]-b[0]))/lv for p in part[i:])
        if max(e1,e2)<.012:return True
    return False


def leg_surfaces(part,origin=(0.,0.)):
    """Robust small-cylinder fit tolerating the simulated LiDAR noise.

    Pair hypotheses use a leg radius prior, visible-side checks and >=3 returns.
    Two nearby arcs are merged; no simulator identity or pose is used.
    """
    if len(part)<3:return []
    a,b=part[0],part[-1];span=math.dist(a,b)
    if span<.05:return []
    bend=max(abs((b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0]))/span for p in part)
    if bend<max(.018,span*.12):return []
    remaining=list(part);found=[]
    for _ in range(2):
        best=None;radius=.067
        for i,a in enumerate(remaining):
            for j in range(i+2,len(remaining)):
                b=remaining[j];chord=math.dist(a,b)
                if not .05<chord<2*radius:continue
                mx,my=(a[0]+b[0])/2,(a[1]+b[1])/2
                h=math.sqrt(radius*radius-chord*chord/4);nx,ny=-(b[1]-a[1])/chord,(b[0]-a[0])/chord
                for x,y in [(mx+h*nx,my+h*ny),(mx-h*nx,my-h*ny)]:
                    inliers=[k for k,p in enumerate(remaining) if abs(math.dist(p,(x,y))-radius)<.018 and (p[0]-x)*(origin[0]-x)+(p[1]-y)*(origin[1]-y)>-.001]
                    if len(inliers)<3:continue
                    pts=[remaining[k] for k in inliers]
                    if max(math.dist(a,b) for a in pts for b in pts)<.065:continue
                    residual=sum(abs(math.dist(p,(x,y))-radius) for p in pts)/len(pts)
                    if residual>.009:continue
                    score=len(inliers)-residual*10
                    if best is None or score>best[2]:best=((x,y),inliers,score)
        if best is None:break
        center,indices,_=best;found.append(center);used=set(indices);remaining=[p for j,p in enumerate(remaining) if j not in used]
    if len(found)==2 and .12<math.dist(*found)<.32:return found
    if len(found)==1 and len(remaining)<=.4*len(part):return found
    return []


def clusters(points,origin=(0.,0.)):
    groups=[];legs=[];part=[];last=None
    for point in points+[None]:
        if point is None or (last is not None and math.dist(point,last)>.16):
            # Leg fitting enumerates pairs and scores every return (O(n^3)).
            # Bound fitting work so a dense near-field arc cannot starve TF,
            # scan processing and the guard heartbeat. Raw /scan is unchanged.
            if len(part)>40:
                part=[part[round(i*(len(part)-1)/39)] for i in range(40)]
            if len(part)>=3 and not rectangular_corner(part):
                xs=[p[0] for p in part];ys=[p[1] for p in part]
                if .045<math.hypot(max(xs)-min(xs),max(ys)-min(ys))<1.05:
                    # Fit the curved surface rather than its visible centroid:
                    # wall fragments/box edges change centroid while ADAM turns
                    # and must not be mistaken for moving pedestrians.
                    a,b,c=part[0],part[len(part)//2],part[-1]
                    den=2*(a[0]*(b[1]-c[1])+b[0]*(c[1]-a[1])+c[0]*(a[1]-b[1]))
                    accepted=None;concave=False
                    if abs(den)>1e-7:
                        aa=a[0]*a[0]+a[1]*a[1];bb=b[0]*b[0]+b[1]*b[1];cc=c[0]*c[0]+c[1]*c[1]
                        x=(aa*(b[1]-c[1])+bb*(c[1]-a[1])+cc*(a[1]-b[1]))/den
                        y=(aa*(c[0]-b[0])+bb*(a[0]-c[0])+cc*(b[0]-a[0]))/den
                        radius=math.dist(a,(x,y))
                        residual=max(abs(math.dist(p,(x,y))-radius) for p in part)
                        if .045<radius<.10 and residual<.012:
                            legs.append((x,y));accepted='leg'
                        elif .12<radius<.40 and residual<.025:
                            # Convex body surface seen from the sensor puts the
                            # fit centre behind the arc; a centre closer than
                            # the visible centroid is a concave wall/corner.
                            concave=math.dist((x,y),origin)<=math.hypot(sum(xs)/len(xs)-origin[0],sum(ys)/len(ys)-origin[1])
                            if not concave:accepted=(x,y)
                    if accepted is None and not concave:
                        small=leg_surfaces(part,origin)
                        if small:legs.extend(small);accepted='leg'
                    # GPU cylinders are rendered with flat facets. A short
                    # visible facet may be collinear even for a curved proxy.
                    # Fit the documented 0.22m proxy radius as a fallback;
                    # long straight walls remain excluded by chord/residual.
                    if accepted is None and not concave:
                        chord=math.dist(a,c);radius=.22
                        bend=max(abs((c[0]-a[0])*(p[1]-a[1])-(c[1]-a[1])*(p[0]-a[0]))/chord for p in part) if chord else 0.
                        if .08<chord<2*radius and bend>.018:
                            mx,my=(a[0]+c[0])/2,(a[1]+c[1])/2
                            h=math.sqrt(radius*radius-chord*chord/4);nx,ny=-(c[1]-a[1])/chord,(c[0]-a[0])/chord
                            candidates=[(mx+h*nx,my+h*ny),(mx-h*nx,my-h*ny)]
                            center=max(candidates,key=lambda p:math.dist(p,origin))
                            if max(abs(math.dist(p,center)-radius) for p in part)<.025:accepted=center
                    if accepted is not None and accepted!='leg':groups.append(accepted)
            part=[]
        if point is not None:part.append(point)
        last=point
    # Two visible trouser legs represent one pedestrian. A single leg still
    # remains an observation when the other is occluded; prediction margins
    # cover the conservative body envelope, not only the leg surface.
    used=set()
    for i,a in enumerate(legs):
        if i in used:continue
        matches=[(math.dist(a,b),j,b) for j,b in enumerate(legs) if j>i and j not in used and .12<math.dist(a,b)<.32]
        if matches:
            _,j,b=min(matches);used.add(j);groups.append(((a[0]+b[0])/2,(a[1]+b[1])/2))
        else:groups.append(a)
    return groups


ONSET_WINDOW_S=.4
ONSET_SPEED=.18


def onset_velocity(t,track,window=ONSET_WINDOW_S):
    """OLS velocity of a track's raw centres over the last `window` s, or None.

    Needs >= 3 samples spanning >= .2 s. Used only for a standing-start body,
    whose 1 s regression still averages the standing history (crossing replay:
    true .39 m/s, 1 s estimate .06 -> .16 -> .21 over the first .6 s)."""
    h=[p for p in track['points'] if t-p[0]<=window+1e-9]
    if len(h)<3 or h[-1][0]-h[0][0]<.2-1e-9:return None
    mt=sum(p[0] for p in h)/len(h);mx=sum(p[1] for p in h)/len(h);my=sum(p[2] for p in h)/len(h)
    den=sum((p[0]-mt)**2 for p in h)
    if den<=1e-9:return None
    return (sum((p[0]-mt)*(p[1]-mx) for p in h)/den,sum((p[0]-mt)*(p[2]-my) for p in h)/den)


def risk_inputs(t,tracks,tracker_tracks,static_support):
    """(tuple, track) pairs fed to risk_limit (v1.3).

    Unchanged for every track except a STANDING-START body: never confirmed
    moving (was_moving False), free-space evidence (StaticSupport fresh_ok),
    1 s speed still < ONSET_SPEED and short-window speed >= ONSET_SPEED. A body
    already walking is excluded: passing close, its 1 s speed can dip below .20
    while the short window is leg-noise dominated (opposing replay 15.9 s:
    transverse .27 from alternating legs -> false imminent_intersection). Such a track reaches risk_limit with its short-window
    velocity even while L1.1 still holds its body/forecast in the CLEAN window.
    Bodies, forecasts, promotion and published tracks are untouched."""
    out=[]
    for tp,q in zip(tracks,tracker_tracks):
        x,y,vx,vy,age=tp
        if not q.get('was_moving',False) and q.get('fresh_ok',False) and math.hypot(vx,vy)<ONSET_SPEED:
            sv=onset_velocity(t,q)
            if sv is not None and math.hypot(sv[0],sv[1])>=ONSET_SPEED:
                out.append(((x,y,sv[0],sv[1],age),q));continue
        if not static_support.blocks(t,q):out.append((tp,q))
    return out


class YieldLatch:
    """Hold an imminent_intersection near-stop for the SAME track until it has crossed the robot lane.

    Without it the rule re-evaluates every frame: once the robot slows, the
    relative closest approach grows past .65 and the cap is released while the
    body is still crossing (acceptance_run2 23.0-23.4 s). Hold while the body is
    inside the lane (|lateral| <= LANE) or still approaching it. Release when it
    is outside and not approaching, behind the robot, slower than MIN_SPEED,
    gone from the tracker, after TIMEOUT, or without a corridor axis (fail-safe:
    the plain rule still applies every frame)."""
    # TIMEOUT: crossing a 2.4 m corridor at a slow .3 m/s takes 8 s. A 3 s timeout
    # released the hold with the body still on the robot centreline (replay
    # lateral -.04..+.09 m). Deadlock is covered by MIN_SPEED (a body standing
    # in the lane is left to the costmap body / MPPI).
    LANE=.61;BEHIND=-.4;TIMEOUT=8.;MIN_SPEED=.12
    def __init__(self):self.armed={};self.exits=[]
    def reset(self):self.armed.clear()
    def update(self,t,robot,corridor_yaw,pairs,evidence,tracker_tracks):
        rx,ry,yaw=robot;c,s=math.cos(yaw),math.sin(yaw)
        live={id(q):q for q in tracker_tracks}
        for k in [k for k in self.armed if k not in live]:del self.armed[k];self.exits.append((t,'gone',None))
        if corridor_yaw is None:
            if self.armed:self.exits.append((t,'no_axis',None))
            self.armed.clear();return []
        velocity={id(q):(tp[2],tp[3]) for tp,q in pairs}
        ax,ay=-math.sin(corridor_yaw),math.cos(corridor_yaw)
        for e in evidence:
            if e.get('mode')!='imminent_intersection':continue
            for tp,q in pairs:
                if tp[0]==e['x'] and tp[1]==e['y']:
                    dx,dy=q['x']-rx,q['y']-ry;lat=ax*dx+ay*dy
                    if id(q) not in self.armed:self.armed[id(q)]=(t,lat)
        hold=[]
        for k,(armed_at,init_lat) in list(self.armed.items()):
            q=live[k];vx,vy=velocity.get(k,(q['vx'],q['vy']))
            dx,dy=q['x']-rx,q['y']-ry;bx=c*dx+s*dy;by=-s*dx+c*dy
            front=bx;lateral=ax*dx+ay*dy;lateral_v=ax*vx+ay*vy
            inside=abs(lateral)<=self.LANE;approaching=lateral*lateral_v<0
            has_crossed=(init_lat*lateral<-1e-4) if abs(init_lat)>0.15 else False
            moving_away=(lateral*lateral_v>0)
            clr=math.hypot(max(abs(bx)-.27,0.),max(abs(by)-.265,0.))-.25
            # Kinematic projected clearance (Claude, 2026-11-04):
            # T: robot arrival time at person's along position with acceleration 0.5 m/s^2
            t_arrival=math.sqrt(2.*max(front-.27-.25,0.)/0.5)
            pred_lat=abs(lateral)+abs(lateral_v)*t_arrival
            kinematic_clear=(has_crossed and moving_away and pred_lat>=0.765 and clr>=.25)
            cleared=(not(inside or approaching)) or kinematic_clear
            # Fast stopped-body check via short-window:
            # Inside the corridor lane (|lateral| <= LANE), require sustained stop (span >= 0.5s, window <= 0.65s)
            # so that a 0.2-0.35s mid-lane hesitation does NOT release the latch prematurely.
            # Outside the lane, a short 0.20s window is sufficient.
            short_stopped = False
            pts = q.get('points')
            if pts:
                req_span = 0.50 if inside else 0.20
                win_time = 0.65 if inside else 0.35
                sh = [p for p in pts if t - p[0] <= win_time]
                if len(sh) >= 3 and sh[-1][0] - sh[0][0] >= req_span:
                    dt_sh = sh[-1][0] - sh[0][0]
                    if math.hypot(sh[-1][1] - sh[0][1], sh[-1][2] - sh[0][2]) / dt_sh < self.MIN_SPEED:
                        short_stopped = True
            is_stopped = (math.hypot(vx,vy) < self.MIN_SPEED) or short_stopped
            reason=('timeout' if t-armed_at>self.TIMEOUT else 'behind' if front<self.BEHIND
                    else 'stopped' if is_stopped else 'clear' if cleared else None)
            if reason:
                del self.armed[k];self.exits.append((t,reason,lateral));self.exits[:]=self.exits[-32:];continue
            hold.append({'x':q['x'],'y':q['y'],'vx':vx,'vy':vy,'lateral_m':lateral,'limit_mps':.001,
                         'mode':'imminent_intersection','latched':True,'held_s':t-armed_at})
        return hold


def corridor_free_gaps(px,py,axis,occupied,person_r=.25,step=.05,max_m=1.6):
    """Free space beside a body, perpendicular to the corridor axis, from the STATIC map.

    (px, py) and axis are in the tracker (odom) frame; occupied(x, y) answers in that same frame
    (process_scan wraps the odom->map transform). Marches both sides until an occupied/unknown
    cell; returns (gap_left, gap_right) = free distance minus the body radius. Frame-agnostic by
    construction: no hard-coded corridor bounds (the old (9.9, 12.1) map-y bounds were compared
    with odom y, so every gap read ~12 m)."""
    nx,ny=-math.sin(axis),math.cos(axis);gaps=[]
    for sgn in (1.,-1.):
        d=0.
        while d<max_m:
            d+=step
            if occupied(px+sgn*nx*d,py+sgn*ny*d):break
        gaps.append(max(0.,d-step-person_r))
    return gaps[0],gaps[1]


class FollowingHeadway:
    """Following headway + stopped-body overtake decision for a body AHEAD in the robot lane (Case 3).

    v2 (Claude, 2026-11-04):
     - Geometry in the CORRIDOR frame, axis oriented with the robot's travel direction (plan_axis is
       0 or pi/2 without a sign). No corridor axis -> follow rules only, passing forbidden.
     - Arms only for a body on a collision course in the robot lane (|lateral| <= 0.50, below the .515
       contact width: track centres are biased ~5 cm toward the sensor, so a centre lateral of .55 is a
       true ~.60 side clearance, Case 2 end pose, not a lane blocker) that is neither oncoming (along >= -0.10 m/s, Case 1) nor crossing (transverse
       <= 0.16 m/s, the A2 split; Case 2 belongs to imminent_intersection / YieldLatch).
     - Passing gap from the static map (corridor_free_gaps), not from fixed map-y bounds.
     - Passing hysteresis: enter when the body has been stationary >= 0.5 s (single-frame speed noise
       < 0.3 s does not reset it), gap >= 1.03 m and front <= 2.0 m; stay until the robot is past
       (front < -0.4), the body really resumes (>= 0.25 m/s for >= 0.5 s) or 15 s timeout.
     - Side-by-side (S1): the stop-behind rule is suspended (cap PASSING_CAP) only once the robot is
       REALLY in the passing lane: |lateral| >= .80 to enter, < .70 to leave (contact .515 + clearance
       .25 ~ .77), or the robot is alongside the body (front <= .30). With a single .60 threshold the
       noisy lateral (.53-.66) of a decelerating walker flipped following<->beside, the .35 cap let the
       robot close to front .8 / lat .4 and MPPI got trapped against the body disk
       (diagnostic_v2_headway_1). Otherwise the 1.2 m standoff holds, leaving room to follow the
       global detour. Collision avoidance stays with YieldLatch / imminent rules / costmap / MPPI.
     - exits[] logs (t, reason, front, lateral) for audit."""
    D_STANDSTILL=1.20;HEADWAY_TIME=1.0;KP=0.5;A_BRAKE=0.4;DELAY=0.3
    PASSING_GAP_MIN=1.03;STATIONARY_SPEED=.08;STATIONARY_CONFIRM_S=.5;NOISE_GRACE_S=.3
    RESUME_SPEED=.25;RESUME_CONFIRM_S=.5;PASSING_TIMEOUT_S=15.;PASSING_FRONT_MAX=2.0
    BESIDE_ENTER_LAT=.80;BESIDE_EXIT_LAT=.70;BESIDE_FRONT=.30;PASSING_CAP=.35;ARM_FRONT=(.5,3.5);ARM_LAT=.50;ONCOMING_V=-.10;CROSSING_V=.16;BEHIND=-.4;LOST_HOLD_S=1.0
    CROSSING_TRANSVERSE_V=.16;CROSSING_CONFIRM_S=.3;CROSSING_FRONT_MAX=3.5
    def __init__(self):
        self.active_tracks={}
        self.exits=[]
        self.crossing_owned=set()
        self.transverse_since={}
    def reset(self):
        self.active_tracks.clear()
        self.crossing_owned.clear()
        self.transverse_since.clear()
    @property
    def state(self):return next((v['state'] for v in self.active_tracks.values()),'idle')
    def _exit(self,t,reason,front=None,lat=None):
        self.exits.append((t,reason,front,lat));self.exits[:]=self.exits[-64:]
    def update(self,t,robot,robot_v,corridor_yaw,pairs,tracker_tracks,free_gap=None,yield_latch=None):
        rx,ry,yaw=robot
        axis=yaw if corridor_yaw is None else corridor_yaw
        if math.cos(yaw-axis)<0:axis+=math.pi          # orient the unsigned plan axis forward
        ax,ay=math.cos(axis),math.sin(axis)
        live={id(q):q for q in tracker_tracks};velocity={id(q):(tp[2],tp[3]) for tp,q in pairs}
        hold_conservative=False

        # Clean up stale track references
        for tid in list(self.crossing_owned):
            if tid not in live:self.crossing_owned.discard(tid)
        for tid in list(self.transverse_since):
            if tid not in live:del self.transverse_since[tid]

        # Condition 1: YieldLatch armed tracks are crossing owned
        if yield_latch is not None and getattr(yield_latch,'armed',None):
            for y_tid in yield_latch.armed:
                self.crossing_owned.add(y_tid)

        def frame(q):
            dx,dy=q['x']-rx,q['y']-ry;return ax*dx+ay*dy,-ay*dx+ax*dy

        # Condition 2: transverse velocity > 0.16 m/s continuously for >= 0.3s while ahead within 3.5m
        for tp,q in pairs:
            tid=id(q)
            front,lat=frame(q)
            transverse=abs(-ay*tp[2]+ax*tp[3])
            along=ax*tp[2]+ay*tp[3]
            if 0.<front<=self.CROSSING_FRONT_MAX and transverse>self.CROSSING_TRANSVERSE_V:
                if tid not in self.transverse_since or self.transverse_since[tid] is None:
                    self.transverse_since[tid]=t
                elif t-self.transverse_since[tid]>=self.CROSSING_CONFIRM_S-1e-9:
                    self.crossing_owned.add(tid)
            else:
                self.transverse_since[tid]=None

            # Discard crossing_owned if body is moving along corridor (leader to follow, Case 3/Case 4)
            if along>=0.15:
                self.crossing_owned.discard(tid)
            # Discard crossing_owned in narrow corridors where passing is impossible (max free gap < PASSING_GAP_MIN)
            if free_gap is not None and corridor_yaw is not None and tid in self.crossing_owned:
                gl,gr=free_gap(q['x'],q['y'],axis)
                if max(gl,gr)<self.PASSING_GAP_MIN:
                    self.crossing_owned.discard(tid)

        # Drop active tracks that became crossing_owned
        for tid in list(self.active_tracks):
            if tid in self.crossing_owned:
                info=self.active_tracks[tid]
                front=info.get('last_front')
                del self.active_tracks[tid]
                self._exit(t,'crossing_owned',front,None)

        for tid in list(self.active_tracks):
            if tid not in live:
                info=self.active_tracks[tid]
                if t-info['seen_at']>self.LOST_HOLD_S:del self.active_tracks[tid];self._exit(t,'gone')
                elif info.get('last_front',999.)<2.0:hold_conservative=True

        for tp,q in pairs:
            tid=id(q)
            if tid in self.active_tracks or tid in self.crossing_owned:continue
            front,lat=frame(q);along=ax*tp[2]+ay*tp[3];transverse=abs(-ay*tp[2]+ax*tp[3])
            if (self.ARM_FRONT[0]<front<self.ARM_FRONT[1] and abs(lat)<=self.ARM_LAT and along>=self.ONCOMING_V
                    and transverse<=self.CROSSING_V):
                self.active_tracks[tid]={'seen_at':t,'state':'following','stationary_since':None,'moving_since':None,
                                         'resume_since':None,'passing_since':None,'last_front':front,'beside':False}
        if not self.active_tracks:
            return (.35,[{'mode':'headway_lost_conservative','limit_mps':.35}]) if hold_conservative else (None,[])
        min_limit=None;evidences=[]
        for tid,info in list(self.active_tracks.items()):
            if tid not in live:continue
            q=live[tid];info['seen_at']=t
            front,lat=frame(q);info['last_front']=front
            vx,vy=velocity.get(tid,(q.get('vx',0.),q.get('vy',0.)))
            speed=math.hypot(vx,vy);along=max(0.,ax*vx+ay*vy)
            if front<self.BEHIND:
                del self.active_tracks[tid];self._exit(t,'behind',front,lat);continue
            # stationary confirmation with single-frame noise grace
            if speed<self.STATIONARY_SPEED:
                info['moving_since']=None
                if info['stationary_since'] is None:info['stationary_since']=t
            else:
                if info['moving_since'] is None:info['moving_since']=t
                if t-info['moving_since']>=self.NOISE_GRACE_S:info['stationary_since']=None
            info['resume_since']=(info['resume_since'] or t) if speed>=self.RESUME_SPEED else None
            stationary=info['stationary_since'] is not None and t-info['stationary_since']>=self.STATIONARY_CONFIRM_S
            gap=None
            if info['state']!='passing' and stationary and front<=self.PASSING_FRONT_MAX and free_gap is not None and corridor_yaw is not None:
                gl,gr=free_gap(q['x'],q['y'],axis);gap=max(gl,gr)
                if gap>=self.PASSING_GAP_MIN:info['state']='passing';info['passing_since']=t
            if info['state']=='passing':
                if info['resume_since'] is not None and t-info['resume_since']>=self.RESUME_CONFIRM_S:
                    info['state']='following';self._exit(t,'resumed',front,lat)
                elif t-info['passing_since']>self.PASSING_TIMEOUT_S:
                    info['state']='following';self._exit(t,'passing_timeout',front,lat)
            # Side-by-side hysteresis (S1): enter >= .80, leave < .70, or alongside (front <= .30).
            lat_gate=self.BESIDE_EXIT_LAT if info.get('beside',False) else self.BESIDE_ENTER_LAT
            info['beside']=abs(lat)>=lat_gate or front<=self.BESIDE_FRONT
            if info['state']=='passing':
                limit=self.PASSING_CAP
                ev={'mode':'headway_passing','front_m':front,'lat_m':lat,'gap_m':gap,'limit_mps':limit,'state':'passing'}
            elif info['beside']:
                limit=self.PASSING_CAP;info['state']='beside'
                ev={'mode':'headway_beside','front_m':front,'lat_m':lat,'limit_mps':limit,'state':'beside'}
            else:
                s_dist=max(0.,front);v_rob=max(0.,robot_v)
                d_target=self.D_STANDSTILL+self.HEADWAY_TIME*v_rob
                v_follow=max(0.,along+self.KP*(s_dist-d_target))
                g=max(0.,s_dist-self.D_STANDSTILL)
                v_brake=max(0.,math.sqrt((self.A_BRAKE*self.DELAY)**2+2.*self.A_BRAKE*g)-self.A_BRAKE*self.DELAY)
                v_cap=min(v_follow,v_brake)
                if s_dist<=self.D_STANDSTILL or v_cap<.03:limit=.001;info['state']='stopped_behind'
                else:limit=max(.001,min(.59,v_cap));info['state']='following'
                ev={'mode':'headway_follow','front_m':front,'lat_m':lat,'s_dist_m':s_dist,'v_cap':v_cap,'gap_m':gap,'limit_mps':limit,'state':info['state']}
            evidences.append(ev);min_limit=limit if min_limit is None else min(min_limit,limit)
        if min_limit is None and hold_conservative:return .35,[{'mode':'headway_lost_conservative','limit_mps':.35}]
        return min_limit,evidences


def risk_limit(robot,velocity,tracks,corridor_yaw=None):
    """Advisory only: leave room/time for MPPI lateral avoidance.

    Caps are 0.3..0.5 for a predicted encounter. Near-stop is reserved for
    imminent body proximity; raw collision monitor/footprint remain independent.
    """
    rx,ry,yaw=robot;rvx,rvy=velocity;result=0.;evidence=[]
    c,s=math.cos(yaw),math.sin(yaw)
    for x,y,vx,vy,age in tracks:
        speed=math.hypot(vx,vy)
        if age<.35 or not .12<speed<1.5:continue
        dx,dy=x-rx,y-ry;front=c*dx+s*dy;distance=math.hypot(dx,dy)
        if front<-.4 or distance>4.5:continue
        own_t=-(dx*vx+dy*vy)/(speed*speed)
        own_miss=math.hypot(dx+vx*max(0.,own_t),dy+vy*max(0.,own_t))
        ux,uy=vx-rvx,vy-rvy;den=ux*ux+uy*uy
        t=max(0.,min(2.8,-(dx*ux+dy*uy)/den)) if den>.001 else 0.
        closest=math.hypot(dx+ux*t,dy+uy*t)
        transverse=abs(-math.sin(corridor_yaw)*vx+math.cos(corridor_yaw)*vy) if corridor_yaw is not None else 0.
        eval_t,eval_miss=own_t,own_miss
        if corridor_yaw is not None and transverse<=.16:
            cc,ss=math.cos(corridor_yaw),math.sin(corridor_yaw)
            v_long=cc*vx+ss*vy
            if abs(v_long)>.12:
                pvx,pvy=v_long*cc,v_long*ss
                pspeed=abs(v_long)
                eval_t=-(dx*pvx+dy*pvy)/(pspeed*pspeed)
                eval_miss=math.hypot(dx+pvx*max(0.,eval_t),dy+pvy*max(0.,eval_t))
        own_risk=0<own_t<10. and min(own_miss,eval_miss)<.7
        if closest>.9 and not own_risk:continue
        if transverse>.16 and transverse>.5*speed and distance<2.4 and 0<t<=2.5 and closest<.85:
            # Brake before entering an imminent crossing, allowing the
            # velocity smoother's .5m/s² deceleration time. Waiting until
            # centre distance .8m leaves too little room at .6m/s.
            limit=.001;mode='imminent_intersection'
        elif distance<.80 and 0<eval_t<1.5 and eval_miss<.55:limit=.001;mode='imminent_close_body'
        elif distance<1.4:limit=.35;mode='close_steer'
        elif distance<2.6:limit=.45;mode='approach_steer'
        else:limit=.50;mode='early_steer'
        result=limit if result==0 else min(result,limit)
        evidence.append({'x':x,'y':y,'vx':vx,'vy':vy,'ttc_sim_s':t,'closest_center_m':closest,'limit_mps':limit,'mode':mode})
    return result,evidence

class AdvisoryLimiter:
    """Release a cap gradually; tightening remains immediate for safety."""
    def __init__(self,rate=.4):self.value=.6;self.last=None;self.rate=rate
    def update(self,t,limit):
        if self.last is None or t<self.last:self.value=.6
        dt=0. if self.last is None else max(0.,min(.25,t-self.last));self.last=t
        target=limit if limit>0 else .6
        self.value=min(target,self.value+self.rate*dt) if target>self.value else target
        return 0. if self.value>=.599 else self.value


class Tracker:
    def __init__(self):self.tracks=[];self.last_time=None
    def update(self,t,centers,observed_points=(),origin=(0.,0.)):
        if self.last_time is not None and (t<=self.last_time or t-self.last_time>1.):self.tracks=[]
        self.last_time=t;used=set();updated=[]
        # A partial leg arc can produce a second body hypothesis for one
        # person. Associate the most prediction-consistent candidates first.
        if self.tracks:
            def residual(p):
                return min(math.hypot(p[0]-q['points'][-1][1]-q['vx']*(t-q['last']),p[1]-q['points'][-1][2]-q['vy']*(t-q['last'])) for q in self.tracks)
            centers=sorted(centers,key=residual)
        for x,y in centers:
            if any(math.hypot(x-q['points'][-1][1],y-q['points'][-1][2])<.42 for q in updated):continue
            options=[]
            for i,track in enumerate(self.tracks):
                if i in used or t-track['last']>.4:continue
                dt=t-track['last'];px,py=track['points'][-1][1:]
                d=math.hypot(x-px-track['vx']*dt,y-py-track['vy']*dt)
                if d<.40:options.append((d,i))
            if options:
                _,i=min(options);track=self.tracks[i];used.add(i)
            else:track={'points':deque(maxlen=25),'vx':0.,'vy':0.,'born':t,'x':x,'y':y}
            track['points'].append((t,x,y));track['last']=t;track['last_center']=t
            # Regress multiple compensated observations. Endpoint differencing
            # mistakes alternating visible trouser legs for lateral velocity,
            # making the selected passing axis flicker during a straight walk.
            # Raw centre + plain 1s OLS EMA .5. A slope-shrink/fitted-position
            # variant was trialled and removed; it did not fix primary speed
            # and attenuated slow motion. ponytail: re-add only with runtime
            # slow-walker evidence.
            track['x'],track['y']=x,y
            history=[p for p in track['points'] if t-p[0]<=1.]
            if len(history)>=4 and history[-1][0]-history[0][0]>=.3:
                mt=sum(p[0]-t for p in history)/len(history)
                mx=sum(p[1] for p in history)/len(history);my=sum(p[2] for p in history)/len(history)
                den=sum((p[0]-t-mt)**2 for p in history)
                if den>1e-8:
                    vx=sum((p[0]-t-mt)*(p[1]-mx) for p in history)/den
                    vy=sum((p[0]-t-mt)*(p[2]-my) for p in history)/den
                    track['vx']=.5*track['vx']+.5*vx;track['vy']=.5*track['vy']+.5*vy
            updated.append(track)
        # Retain a briefly occluded / facet-split cluster across up to 0.4 s.
        # A one-frame detection gap must not reset the motion confirmation age.
        for i,track in enumerate(self.tracks):
            if i in used:continue
            _,x,y=track['points'][-1]
            # A body parked beside a wall can merge into the wall's scan
            # cluster. Keep its confirmed track only while raw returns on its
            # visible surface remain present (structural-map returns excluded).
            matches=0
            if track.get('was_moving',False):
                for px,py in observed_points:
                    if abs(math.hypot(px-x,py-y)-.22)<.035 and (px-x)*(origin[0]-x)+(py-y)*(origin[1]-y)>0:matches+=1
            # Surface-only support must not renew a body forever: after a
            # person disappears, returns from a nearby wall/box can support
            # the same old ring. Require a real cluster to renew its lifetime.
            if matches>=3 and t-track.get('last_center',track['born'])<=.8:
                track['points'].append((t,x,y));track['last']=t;track['vx']*=.5;track['vy']*=.5
                updated.append(track)
            elif 0<=t-track['last']<.4:updated.append(track)
        self.tracks=updated
        return [(p['x'],p['y'],p['vx'],p['vy'],t-p['born']) for p in updated]


class StaticSupport:
    """Odom-frame scan memory: L1 static-support veto + L1.1 free-space / displacement checks.

    L1  : a cell is PERSISTENT once hit continuously (gaps <= GAP) for >= PERSIST s.
          Support on persistent cells blocks promotion until CLEAN s of positive non-static evidence.
    L1.1: (b) promotion also needs FREE-SPACE evidence: >= FRESH_MIN of the support points lie in cells a
          past beam (scan age FRESH_LAG..FRESH_WINDOW s) passed THROUGH (range > d + FRESH_MARGIN). A walking
          body enters recently-free space; a newly revealed static surface (behind a corner, or a face that
          just became visible) was blocked or unobserved before. Unknown is not motion.
          (a) backstop: demote a confirmed track that never really moved (lifetime displacement of the
          3-sample median < DISP) and has sat on persistent support (f >= DEMOTE_F) for >= DEMOTE_S.
          A real body that walked and then stopped has metres of displacement and keeps its body.
    ponytail: fixed constants, replay-verified (rehearsal + 4 static + 3 person fixtures).
    """
    RES=.05;PERSIST=1.0;GAP=.25;RADIUS=.30;FRACTION=.5;MIN_POINTS=3;CLEAN=.3;CLEAN_POINTS=5
    FRESH_LAG=.2;FRESH_WINDOW=1.0;FRESH_MARGIN=.10;FRESH_MIN=.5;RANGE_MAX=5.
    DISP=.20;DEMOTE_F=.9;DEMOTE_S=1.0
    def __init__(self):self.first={};self.last={};self.t=None;self.scans=[]
    def reset(self):self.first.clear();self.last.clear();self.t=None;self.scans=[]
    def _cell(self,x,y):return (math.floor(x/self.RES),math.floor(y/self.RES))
    @staticmethod
    def _beams(points,origin):
        """Replay only: (a0,inc,ranges) fitted from the per-beam point list (FOV need not be 360 deg).
        None beam = no valid return -> treated as free to RANGE_MAX."""
        idx=[(i,math.atan2(p[1]-origin[1],p[0]-origin[0])) for i,p in enumerate(points) if p is not None]
        if len(idx)<2:return None
        steps=sorted(math.remainder(b-a,2*math.pi)/(j-i) for (i,a),(j,b) in zip(idx,idx[1:]) if j-i<=3)
        if not steps:return None
        inc=steps[len(steps)//2]
        if not inc:return None
        s=c=0.
        for i,ang in idx:s+=math.sin(ang-i*inc);c+=math.cos(ang-i*inc)
        return (math.atan2(s,c),inc,[math.inf if p is None else math.hypot(p[0]-origin[0],p[1]-origin[1]) for p in points])
    def update(self,t,points,origin=None,beam=None):
        """beam=(a0,inc,ranges) from the LaserScan (production); replay estimates it from points."""
        if not math.isfinite(t):return
        if self.t is not None and t==self.t:return            # duplicate stamp: no-op, never reset
        if self.t is not None and (t<self.t or t-self.t>1.):self.reset()
        self.t=t
        for p in points:
            if p is None or not (math.isfinite(p[0]) and math.isfinite(p[1])):continue
            c=self._cell(p[0],p[1])
            if c not in self.last or t-self.last[c]>self.GAP:self.first[c]=t
            self.last[c]=t
        for c in [c for c,l in self.last.items() if t-l>self.GAP]:del self.last[c];del self.first[c]
        if origin is not None and all(math.isfinite(v) for v in origin):
            b=beam if beam is not None else self._beams(points,origin)
            if b is not None:self.scans.append((t,origin[0],origin[1])+b)
        self.scans=[s for s in self.scans if t-s[0]<=self.FRESH_WINDOW]
    def _persistent(self,t,x,y):
        cx,cy=self._cell(x,y)
        for i in (-1,0,1):
            for j in (-1,0,1):
                c=(cx+i,cy+j)
                if c in self.first and self.last[c]==t and t-self.first[c]>=self.PERSIST:return True
        return False
    def _was_free(self,t,x,y):
        for st,ox,oy,a0,inc,ranges in self.scans:
            if not self.FRESH_LAG<=t-st<=self.FRESH_WINDOW:continue
            d=math.hypot(x-ox,y-oy)
            if d+self.FRESH_MARGIN>=self.RANGE_MAX or d<.15:continue
            k=math.remainder(math.atan2(y-oy,x-ox)-a0,2*math.pi)/inc
            if k<-.5:k+=2*math.pi/abs(inc)
            i=round(k)
            if not 0<=i<len(ranges):continue          # outside the FOV: unobserved, not free
            if ranges[i]>d+self.FRESH_MARGIN:return True
        return False
    def _support(self,center,points):
        return [p for p in points if p is not None and math.hypot(p[0]-center[0],p[1]-center[1])<=self.RADIUS]
    def fraction(self,t,center,points):
        support=self._support(center,points)
        if len(support)<self.MIN_POINTS:return None,len(support)
        return sum(self._persistent(t,p[0],p[1]) for p in support)/len(support),len(support)
    def fresh(self,t,center,points):
        support=self._support(center,points)
        if len(support)<self.MIN_POINTS:return None
        return sum(self._was_free(t,p[0],p[1]) for p in support)/len(support)
    @staticmethod
    def _med3(pts):
        xs=sorted(p[1] for p in pts);ys=sorted(p[2] for p in pts);return (xs[1],ys[1])
    def mark(self,t,track,points):
        pts=list(track.get('points',()))
        if len(pts)>=3:
            if 'disp_origin' not in track:track['disp_origin']=self._med3(pts[:3])
            track['disp_max']=max(track.get('disp_max',0.),math.dist(track['disp_origin'],self._med3(pts[-3:])))
        f,n=self.fraction(t,(track['x'],track['y']),points)
        if track.get('was_moving',False):
            # (a) demotion backstop
            if track.get('disp_max',0.)<self.DISP and f is not None and f>=self.DEMOTE_F:
                track.setdefault('static_since',t)
                if t-track['static_since']>=self.DEMOTE_S:
                    track['was_moving']=False;track['static_seen']=True;track['static_until']=t+self.CLEAN
                    track['demoted']=track.get('demoted',0)+1
            else:track.pop('static_since',None)
            return
        weak=f is None or n<self.CLEAN_POINTS
        if (f is not None and f>=self.FRACTION) or (weak and track.get('static_seen',False)):
            track['static_seen']=True;track['static_until']=t+self.CLEAN
        fr=self.fresh(t,(track['x'],track['y']),points)
        track['fresh_ok']=fr is not None and fr>=self.FRESH_MIN
    def blocks(self,t,track):
        if track.get('was_moving',False):return False
        return t<track.get('static_until',-math.inf) or not track.get('fresh_ok',False)


def main():
    import rclpy
    from rclpy.parameter import Parameter
    from rclpy.qos import qos_profile_sensor_data
    from rclpy.qos import QoSProfile,DurabilityPolicy,ReliabilityPolicy
    from sensor_msgs.msg import LaserScan
    from nav_msgs.msg import Odometry,GridCells,OccupancyGrid,Path
    from geometry_msgs.msg import Point
    from nav2_msgs.msg import SpeedLimit
    from nav2_msgs.action import NavigateToPose
    from std_msgs.msg import String,Float64MultiArray,MultiArrayDimension
    from tf2_ros import Buffer,TransformListener
    rclpy.init();n=rclpy.create_node('adam_dynamic_speed_guard',parameter_overrides=[Parameter('use_sim_time',value=True)])
    tf=Buffer();listener=TransformListener(tf,n);tracker=Tracker();static_support=StaticSupport();yield_latch=YieldLatch();following_headway=FollowingHeadway();odom=None;hold_until=-1.;held=0.;last_scan=-1.;last_stamp=-1.;controller_until=-1.;goal_feedback=None
    plan_axis=None
    limiter=AdvisoryLimiter(rate=1.0);pending=deque(maxlen=8);frame_counts={'received':0,'processed':0,'expired':0};structure=None
    pub=n.create_publisher(SpeedLimit,'/speed_limit',10);diag=n.create_publisher(String,'/dynamic_speed_guard/state',10)
    predictions=n.create_publisher(GridCells,'/dynamic_obstacle_predictions',1)
    bodies_pub=n.create_publisher(GridCells,'/dynamic_obstacle_bodies',1)
    tracks_pub=n.create_publisher(Float64MultiArray,'/dynamic_obstacle_tracks',1)
    selector=n.create_publisher(String,'/controller_selector',QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL,reliability=ReliabilityPolicy.RELIABLE))
    def on_odom(m):
        nonlocal odom
        odom=m
    def on_feedback(m):
        nonlocal goal_feedback
        goal_feedback=(n.get_clock().now().nanoseconds*1e-9,m.feedback.distance_remaining)
    def on_map(m):
        nonlocal structure
        structure=m
    def on_path(m):
        nonlocal plan_axis
        if structure is None or m.header.frame_id!=structure.header.frame_id or len(m.poses)<2:return
        first=m.poses[0].pose.position;last=first;travel=0.
        for pose in m.poses[1:]:
            p=pose.pose.position;travel+=math.hypot(p.x-last.x,p.y-last.y);last=p
            if travel>=2.:break
        dx,dy=last.x-first.x,last.y-first.y
        if math.hypot(dx,dy)<.4:return
        if abs(dx)>1.4*abs(dy):plan_axis=0.
        elif abs(dy)>1.4*abs(dx):plan_axis=math.pi/2
    def process_scan(m):
        nonlocal hold_until,held,last_scan,last_stamp,controller_until
        t=m.header.stamp.sec+m.header.stamp.nanosec*1e-9
        if odom is None or structure is None:return
        if t<last_scan:tracker.tracks=[];static_support.reset();yield_latch.reset();following_headway.reset();hold_until=-1.;held=0.;controller_until=-1.
        last_scan=t
        try:
            laser=tf.lookup_transform('odom',m.header.frame_id,rclpy.time.Time.from_msg(m.header.stamp)).transform
            base=tf.lookup_transform('odom','base_footprint',rclpy.time.Time.from_msg(m.header.stamp)).transform
            map_tf=tf.lookup_transform(structure.header.frame_id,'odom',rclpy.time.Time.from_msg(m.header.stamp)).transform
        except Exception:return
        frame_counts['processed']+=1
        q=laser.rotation;a=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z));points=[]
        for i,v in enumerate(m.ranges):
            if not math.isfinite(v) or not max(.15,m.range_min)<v<min(5.,m.range_max):points.append(None);continue
            angle=a+m.angle_min+i*m.angle_increment
            points.append((laser.translation.x+v*math.cos(angle),laser.translation.y+v*math.sin(angle)))
        static_support.update(t,points,(laser.translation.x,laser.translation.y),(a+m.angle_min,m.angle_increment,
            [v if math.isfinite(v) and v>=m.range_min else (0. if math.isfinite(v) else math.inf) for v in m.ranges]))
        candidates=clusters(points,(laser.translation.x,laser.translation.y))
        q=map_tf.rotation;ma=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z));mc,ms=math.cos(ma),math.sin(ma)
        def near_structure(p,radius=.22):
            x=map_tf.translation.x+mc*p[0]-ms*p[1];y=map_tf.translation.y+ms*p[0]+mc*p[1]
            info=structure.info;res=info.resolution;ix=math.floor((x-info.origin.position.x)/res);iy=math.floor((y-info.origin.position.y)/res);cells=math.ceil(radius/res)
            for j in range(max(0,iy-cells),min(info.height,iy+cells+1)):
                for i in range(max(0,ix-cells),min(info.width,ix+cells+1)):
                    if structure.data[j*info.width+i]>=65 and math.hypot((i+.5)*res+info.origin.position.x-x,(j+.5)*res+info.origin.position.y-y)<radius:return True
            return False
        candidates=[p for p in candidates if not near_structure(p)]
        retention_points=[p for p in points if p is not None and not near_structure(p,.04)]
        tracks=tracker.update(t,candidates,retention_points,(laser.translation.x,laser.translation.y))
        # L1: Tracker.update returns tuples in tracker.tracks order. Vetoed
        # static-support tracks reach NO consumer: forecast, risk_limit, body, track.
        for track in tracker.tracks:static_support.mark(t,track,points)
        vetoed=sum(static_support.blocks(t,track) for track in tracker.tracks)
        risk_pairs=risk_inputs(t,tracks,tracker.tracks,static_support)  # v1.3: before L1.1 filtering
        tracks=[tp for tp,track in zip(tracks,tracker.tracks) if not static_support.blocks(t,track)]
        q=base.rotation;yaw=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
        selection='FollowPath'  # MPPI continuously; RotationShim handles terminal heading.
        selector.publish(String(data=selection))
        cloud=GridCells();cloud.header=m.header;cloud.header.frame_id='odom';cloud.cell_width=1.5;cloud.cell_height=1.5
        moving=False
        for x,y,vx,vy,age in tracks:
            if age<.45 or not .15<math.hypot(vx,vy)<1.2:continue
            moving=True
            for dt in [0.,.4,.8,1.2]:cloud.cells.append(Point(x=x+vx*dt,y=y+vy*dt,z=0.))
        for track in tracker.tracks:
            if t-track['born']>.45 and .15<math.hypot(track['vx'],track['vy'])<1.2 and not static_support.blocks(t,track):track['was_moving']=True
            elif track.get('was_moving',False):
                # Keep an 8cm extra margin while the stopped body is still
                # observed; a fixed timer can expire before ADAM passes it.
                # Lost tracks expire after 0.4s; forecast TTL remains 0.6s.
                cloud.cells.append(Point(x=track['x'],y=track['y'],z=0.))
        if not moving:cloud.cell_width=.6;cloud.cell_height=.6
        body_cloud=GridCells();body_cloud.header=cloud.header;body_cloud.cell_width=.80;body_cloud.cell_height=.80
        for track in tracker.tracks:
            if track.get('was_moving',False):
                body_cloud.cells.append(Point(x=track['x'],y=track['y'],z=0.))
        message=Float64MultiArray();message.layout.dim=[MultiArrayDimension(label='odom',size=5,stride=5)];message.data=[t]
        for track in tracker.tracks:
            if track.get('was_moving',False):
                message.data.extend([track['x'],track['y'],track['vx'],track['vy'],t-track['born']])
        message.data=message.data[:121];tracks_pub.publish(message)
        body_cloud.cells=body_cloud.cells[:40];bodies_pub.publish(body_cloud)
        cloud.cells=cloud.cells[:240];predictions.publish(cloud)
        corridor=None if plan_axis is None else plan_axis-ma
        v=odom.twist.twist.linear.x;limit,evidence=risk_limit((base.translation.x,base.translation.y,yaw),(v*math.cos(yaw),v*math.sin(yaw)),[tp for tp,_ in risk_pairs],corridor)
        hold=yield_latch.update(t,(base.translation.x,base.translation.y,yaw),corridor,risk_pairs,evidence,tracker.tracks)
        if hold:limit=.001 if limit==0 else min(limit,.001);evidence=evidence+hold
        def static_occupied(x,y):  # odom point -> static map cell; unknown / outside counts as occupied
            wx=map_tf.translation.x+mc*x-ms*y;wy=map_tf.translation.y+ms*x+mc*y
            info=structure.info;res=info.resolution
            i=math.floor((wx-info.origin.position.x)/res);j=math.floor((wy-info.origin.position.y)/res)
            if not(0<=i<info.width and 0<=j<info.height):return True
            v=structure.data[j*info.width+i];return v>=65 or v<0
        hw_limit,hw_ev=following_headway.update(t,(base.translation.x,base.translation.y,yaw),v,corridor,risk_pairs,tracker.tracks,
            lambda px,py,axis:corridor_free_gaps(px,py,axis,static_occupied),yield_latch=yield_latch)
        if hw_limit is not None:limit=hw_limit if limit==0 else min(limit,hw_limit);evidence=evidence+hw_ev
        held=limiter.update(t,limit)
        msg=SpeedLimit();msg.header.stamp=n.get_clock().now().to_msg();msg.header.frame_id='odom';msg.percentage=False;msg.speed_limit=held;pub.publish(msg)
        if held or t-last_stamp>=.25:
            last_stamp=t;diag.publish(String(data=json.dumps({'sim_s':t,'limit_mps':held,'controller':selection,'controller_kind':'MPPI_RotationShim','observed_bodies':[[p.x,p.y] for p in body_cloud.cells],'forecast_width_m':cloud.cell_width,'moving_tracks':sum(math.hypot(p[2],p[3])>.12 for p in tracks),'static_vetoed':vetoed,'risk':evidence,'frames':frame_counts.copy()})))
    def on_scan(m):
        frame_counts['received']+=1;pending.append(m)
    def drain():
        # A scan can arrive before the EKF TF for the same stamp. Let the ROS
        # executor receive TF first instead of blocking it or dropping every
        # moving-frame scan. Stale frames cannot enter the tracker.
        now=n.get_clock().now().nanoseconds*1e-9
        while pending and now-(pending[0].header.stamp.sec+pending[0].header.stamp.nanosec*1e-9)>.35:
            pending.popleft();frame_counts['expired']+=1
        if not pending:return
        m=pending[0];stamp=rclpy.time.Time.from_msg(m.header.stamp)
        if structure is None or not tf.can_transform('odom',m.header.frame_id,stamp) or not tf.can_transform('odom','base_footprint',stamp) or not tf.can_transform(structure.header.frame_id,'odom',stamp):return
        pending.popleft();process_scan(m)
    n.create_subscription(Odometry,'/odom',on_odom,qos_profile_sensor_data);n.create_subscription(LaserScan,'/scan',on_scan,qos_profile_sensor_data)
    n.create_subscription(NavigateToPose.Impl.FeedbackMessage,'/navigate_to_pose/_action/feedback',on_feedback,10)
    n.create_subscription(OccupancyGrid,'/map',on_map,QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL,reliability=ReliabilityPolicy.RELIABLE))
    n.create_subscription(Path,'/plan',on_path,10)
    n.create_timer(.02,drain)
    try:rclpy.spin(n)
    except KeyboardInterrupt:pass
    finally:
        # Only releases an advisory cap; independent collision checking remains.
        if rclpy.ok():pub.publish(SpeedLimit(speed_limit=0.,percentage=False))
        n.destroy_node()
        if rclpy.ok():rclpy.shutdown()

if __name__=='__main__':main()
