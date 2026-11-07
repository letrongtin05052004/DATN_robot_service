**APPROVE, with one required change: validate the frozen lane too.**

**Evidence from your case.** Body line jitter is ±.04 m (−.44↔−.52, ~.08 m). Wall gap at the physical worst point is .158 m. Real geometry does not change, so the guidance should not change either. Today `passingObservedDeficit`, `passingObservedOvershoot` and the heading `observed_lateral` all re-anchor on live `px/py` every cycle. An .08 m lane jump costs about 12·(atan(.08/.8)/.10)² ≈ 12 in heading alone, plus deficit and overshoot swing. That matches the ~42 penalty that makes crawl the cheapest sample.

**Why freeze is principled.** The axis (`cr/sr`) is already frozen per commit. The perpendicular offset is the only route coordinate still chasing the body. Freezing it makes the lane world-fixed, which matches the existing axis semantics. It adds no filter and no new state machine.

**Gap in the proposal as written.** `side_blocked` probes `live + side·distance`. Guidance would target `anchor + side·distance`. If the body jitters .08 m toward the robot's side, the guided lane sits .08 m further toward the wall and nothing validated it. That reopens the wall-dive path. Fix: in a committed cycle, a lane counts as blocked if **either** the live or the frozen probe is blocked. It stays shallower-same-side-only, with no flip.

**Counterargument holds.** Real lateral motion keeps:
- `predictedGap` (live position plus velocity)
- the critical penalty
- the `crossingAhead` veto
- live probes

`deadlineIndex` uses the along-axis component only, and the shift is purely perpendicular, so it is unchanged. This does not guarantee clearance. It only removes jitter from the route terms.

### Header (`predictive_gap.hpp`)

```cpp
// Perpendicular shift of the observed body onto the frozen commit lane anchor.
// Along-axis component unchanged, so deadlines/fronts are unaffected.
// ponytail: anchor never re-centers within a commit (lateral drift up to the
// commitMatches .8m gate keeps the old lane); add bounded re-anchor only if
// runtime shows real sustained lateral steps.
inline std::array<double,2> anchoredBody(double px,double py,double cr,double sr,double anchor){
 const double d=(-sr*px+cr*py)-anchor;
 return {px+sr*d,py-cr*d};
}
```

In `PassingState`:

```cpp
 double side=0.,distance=0.,cr=0.,sr=0.,anchor=0.;
 ...
 void clear(){side=distance=cr=sr=anchor=0.;born=x=y=vx=vy=0.;last=-1e9;goal_x=goal_y=goal_yaw=0.;goal_seen=false;}
```

`commit()` and `touch()` leave `anchor` alone on purpose. Revalidation updates the distance only.

### Critic diff

```cpp
  std::vector<double> preferred_sides,preferred_distances,preferred_cr,preferred_sr,preferred_anchor;
  ...
   if(matched){
    matched->touch(px,py,p[2],p[3],now);
    cr=matched->cr;sr=matched->sr;
   }
   const double anchor=matched?matched->anchor:-sr*px+cr*py;
   const auto fb=adam_corridor_controller::anchoredBody(px,py,cr,sr,anchor);
   double side=(-sr*(rx-px)+cr*(ry-py))>=0.?1.:-1.;
   auto probe=[&](double bx,double by,double sign,double distance){
    for(double along:{-.30,0.,.30})for(double lateral:{-.28,0.,.28}){
     const double shift=(bx-rx)*cr+(by-ry)*sr-1.;
     double x=bx-shift*cr+along*cr-sr*(sign*distance+lateral);
     double y=by-shift*sr+along*sr+cr*(sign*distance+lateral);
     unsigned int mx,my;
     const bool inside=map->worldToMap(x,y,mx,my);
     if(!inside || map->getCost(mx,my)>=254){
      RCLCPP_INFO_THROTTLE(logger_,*clock_,1000,"ADAM lane blocked: side=%.0f distance=%.2f probe=(%.2f,%.2f) inside=%d cost=%u robot=(%.2f,%.2f) body=(%.2f,%.2f)",sign,distance,x,y,inside,static_cast<unsigned int>(inside?map->getCost(mx,my):255),rx,ry,bx,by);
      return true;
     }
    }
    return false;
   };
   // Committed: guided (frozen) lane AND live lane must both be free.
   auto side_blocked=[&](double sign,double distance){
    return probe(px,py,sign,distance)||(committed&&probe(fb[0],fb[1],sign,distance));
   };
  ...
     entry.commit(side,selected_distance,p[4],px,py,p[2],p[3],now,cr,sr,gx,gy,gyaw);
     entry.anchor=-sr*px+cr*py;
     commits_.push_back(entry);
  ...
   preferred_cr.push_back(cr);preferred_sr.push_back(sr);preferred_anchor.push_back(anchor);
```

Side-cost loop. The `passingCorridor` gate keeps live `px/py`. Only the three guidance terms switch to `g`:

```cpp
    const auto g=adam_corridor_controller::anchoredBody(px,py,cr,sr,preferred_anchor[pi]);
    const double deficit=adam_corridor_controller::passingObservedDeficit(
      data.trajectories.x(b,dk)-g[0],data.trajectories.y(b,dk)-g[1],
      cr,sr,side,preferred_distances[pi]);
    ...
     const double ox=data.trajectories.x(b,i)-g[0],oy=data.trajectories.y(b,i)-g[1];
```

### Test (`test/anchor_check.cpp`, plain asserts)

```cpp
#include <cassert>
#include <cmath>
#include "adam_corridor_controller/predictive_gap.hpp"
using namespace adam_corridor_controller;
int main(){
 const double cr=1.,sr=0.,tx=1.,ty=-.3;           // axis +x, traj point
 const double px=2.,py=-.44,anchor=-sr*px+cr*py;  // frozen at -.44
 // 1) .08 live jitter: guidance identical to commit-time body.
 auto g=anchoredBody(px,-.52,cr,sr,anchor);
 assert(std::abs(passingObservedDeficit(tx-g[0],ty-g[1],cr,sr,1.,.8)
               -passingObservedDeficit(tx-px,ty-py,cr,sr,1.,.8))<1e-12);
 assert(std::abs(g[0]-px)<1e-12);                 // along untouched
 // 2) physical gap still follows live body.
 assert(std::abs(predictedGap(tx,ty,0.,px,-.44,0.,0.,0.)-predictedGap(tx,ty,0.,px,-.52,0.,0.,0.))>1e-3);
 // 3) reset clears anchor; new commit re-anchors.
 PassingState s;s.commit(1.,.8,0.,px,py,0.,0.,0.,cr,sr,0.,0.);s.anchor=anchor;
 s.clear();assert(s.anchor==0.&&!s.valid());
 s.commit(1.,.8,1.,px,-.60,0.,0.,1.,cr,sr,0.,0.);s.anchor=-.60;
 s.commit(1.,.75,1.,px,-.52,0.,0.,1.1,cr,sr,0.,0.);assert(s.anchor==-.60); // revalidation keeps anchor
 // 4) real lateral crossing: veto independent of anchor.
 assert(crossingAhead(0.,0.,1.5,0.,0.,.5,1.,0.));
 return 0;
}
```

Skipped: weakening heading weight. It lowers jitter cost but uniformly weakens the anti-dive pull. Add it only if the freeze leaves a residual crawl.

Ceilings to note:
- **Stale anchor.** It persists until TTL, loss, rewind, goal change, or a `commitMatches` miss (>.8 m prediction error). A real slow lateral step keeps the old lane; only gap and veto react.
- **Stall risk.** Dual validation can declare the lane blocked more often near the wall. Invalid lane means no guidance and no cruise, so it can stall. Watch for `lane blocked` logs with `valid=0` in the next round.