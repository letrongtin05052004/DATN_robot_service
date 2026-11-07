**Pick: lane-error pure-pursuit heading.** Normalizing old heading keeps blend=.125 at lat .525, so it fights the initial turn. Native yaw resolution only shapes sampling and adds no alignment target. Pure-pursuit heading points at the lane: positive early (turn in), zero on lane (parallel), negative past lane (countersteer). No blend, no deadband.

Header: replace `passingHeadingPenalty`:

```cpp
// Pure-pursuit reference heading toward the selected lane on the observed body
// line: turns in while short, parallel on the lane, countersteers past it.
// Normalized so a .10 rad error is one unit.
// ponytail: fixed .80m lookahead; tune within .7..1.0 only from runtime evidence.
inline double passingHeadingPenalty(double yaw,double axis_yaw,double lateral,double side,double lane=.75){
 const double desired=axis_yaw+side*std::atan2(lane-lateral,.80);
 return (1.-std::cos(yaw-desired))/(1.-std::cos(.10));
}
```

Critic: in the heading loop, use observed lateral, not the velocity-extrapolated one. The future body position stays in `predictedGap`, untouched.

```cpp
    for(size_t i=0;i<steps;i+=2){
     const double ox=data.trajectories.x(b,i)-px,oy=data.trajectories.y(b,i)-py;
     const double lateral_i=side*(-sr*ox+cr*oy);
     overshoot=std::max(overshoot,adam_corridor_controller::passingObservedOvershoot(
       ox,oy,cr,sr,side,preferred_distances[pi]));
     h+=adam_corridor_controller::passingHeadingPenalty(data.trajectories.yaws(b,i),std::atan2(sr,cr),
       lateral_i,side,preferred_distances[pi]);++hn;
    }
```

The `t` and `hx/hy` lines go away.

Check, `test_heading.cpp` (`g++ -std=c++17 -I include test_heading.cpp && ./a.out`):

```cpp
#include <cassert>
#include <cmath>
#include "adam_corridor_controller/predictive_gap.hpp"
using adam_corridor_controller::passingHeadingPenalty;
int main(){
 const double d0=std::atan2(.275,.80);
 // on lane, parallel: zero
 assert(std::abs(passingHeadingPenalty(0.,0.,.80,1.,.80))<1e-12);
 // initial: yaw matching guidance is free; flat yaw pays
 assert(std::abs(passingHeadingPenalty(d0,0.,.525,1.,.80))<1e-12);
 assert(passingHeadingPenalty(0.,0.,.525,1.,.80)>20.);
 // mirrored side
 assert(std::abs(passingHeadingPenalty(-d0,0.,.525,-1.,.80))<1e-12);
 assert(std::abs(passingHeadingPenalty(.3,0.,.525,1.,.80)-passingHeadingPenalty(-.3,0.,.525,-1.,.80))<1e-12);
 // overshoot: countersteer cheaper than parallel, parallel cheaper than diving
 const double c=passingHeadingPenalty(-.12,0.,.90,1.,.80),z=passingHeadingPenalty(0.,0.,.90,1.,.80),
   v=passingHeadingPenalty(.12,0.,.90,1.,.80);
 assert(c<z&&z<v);
 // quantitative: yaw .194 abreast on lane, ~3.75 units, x12 weight ~45
 const double q=passingHeadingPenalty(.194,0.,.80,1.,.80);
 assert(std::abs(q-3.75)<.05);
 // initial yaw .6 at lat .525: error .269 rad, ~7.2 units
 assert(std::abs(passingHeadingPenalty(.6,0.,.525,1.,.80)-7.2)<.1);
}
```

Skipped: lookahead param and saturation. Large yaw errors grow up to about 400 units, so watch the startup-turn logs. Add a cap only if a valid commit forms at large yaw. Abreast wall gap rises only if MPPI pays the ~45 instead of 20. Not guaranteed; check rerun min gap vs .1.