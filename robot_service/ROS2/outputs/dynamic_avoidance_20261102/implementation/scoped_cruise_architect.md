**APPROVE**, with conditions below. Term is soft, finite, gated, and stays below every hard cost by more than three orders of magnitude.

**Bound rationale**
- Cost = `100·mean_i(max(0,.35−vx_i)/.35)²`.
  - Constant v=.1: 51.0
  - Constant v=.3: 2.04
  - v≥.35: 0
  - Full stop: 100
- Collision costs dominate. A stop costs at most 100. A candidate that crosses the critical gap costs ≥200000, and native collision costs 1e6. Every unsafe candidate stays above a stopped one by more than 2000×.
- Signed `vx` is used, not `abs`. Reverse at −.5 gives deficit 2.43 and cost 590. That is still finite and still below 200000, so reversing to escape stays possible when it is safe.
- When the .001 speed limit is active, all batches have deficit ≈1, so each gets about +100. MPPI normalizes by the minimum cost, so a uniform offset drops out of the softmax. The speed limit and CollisionMonitor are unchanged.

**Late-braking review (main risk)**
The soft gap band between .70 and .10 (`weight_·1.25·penalty`) can sit below 100. If so, cruise will trade away some of that preferred clearance, down to the .10 cliff. That trade is the intended "beats soft preferences" behavior. Braking reach at .35 m/s is ~0.12 m at 0.5 m/s². That fits inside the .10 critical margin plus the horizon lookahead, but **verify `predictivePenalty` at gap=.11**. If the soft band is mostly lost in logs, lower the weight to 60. Do not remove the gate.

**Gate** (computed once per `score`, not per batch):
- Any track is valid, committed-or-acquired, and still inside `passingCorridor`. This is the same condition the side loop uses, so the term turns off once the person has fully passed.
- `hypot(gx−rx, gy−ry) > 1.4`. This prevents fighting the goal approach.
- `cos(yaw0)·t̂x + sin(yaw0)·t̂y > .7`, using the path tangent. This blocks in-place startup rotation.
- Crossing bodies have no valid track, so the gate is off and the term contributes nothing.

**Diff**

`predictive_gap.hpp`:
```cpp
// ponytail: fixed target/weight; expose params only if tuning per-site is needed.
inline double cruiseDeficitSq(double vx,double target=.35){
  const double d=std::max(0.,target-vx)/target;return d*d;
}
inline bool cruiseActive(bool passing,double goal_dist,double hx,double hy,double tx,double ty){
  const double n=std::hypot(tx,ty);
  return passing&&goal_dist>1.4&&n>1e-6&&(hx*tx+hy*ty)/n>.7;
}
```

Critic, before the batch loop:
```cpp
  bool passing=false;
  for(size_t pi=0;pi<tracks.size();++pi){
   const auto & p=tracks[pi];const double px=p[0]+p[2]*age,py=p[1]+p[3]*age;
   if(preferred_valid[pi]&&adam_corridor_controller::passingCorridor(rx,ry,px,py,p[2],p[3],
      preferred_cr[pi],preferred_sr[pi],yaw0,radius_,preferred_committed[pi])){passing=true;break;}
  }
  const bool cruise=adam_corridor_controller::cruiseActive(passing,std::hypot(gx-rx,gy-ry),
    std::cos(yaw0),std::sin(yaw0),path_tx,path_ty);
```

Inside the batch loop, before `data.costs(b)+=`:
```cpp
   double cruise_cost=0.;
   if(cruise){
    for(size_t i=0;i<steps;++i)cruise_cost+=adam_corridor_controller::cruiseDeficitSq(data.state.vx(b,i));
    cruise_cost*=cruise_weight_/steps;
   }
   side_cost+=cruise_cost;
```

Member: `double cruise_weight_=100.;`. Add `cruise=%d` to the terms log. Do not add a parameter, which keeps the diff small.

**Check** (`test/cruise_check.cpp`, plain `assert`):
```cpp
#include <cassert>
#include <cmath>
#include "adam_corridor_controller/predictive_gap.hpp"
using namespace adam_corridor_controller;
int main(){
  auto c=[](double v){return 100*cruiseDeficitSq(v);};
  assert(std::abs(c(.1)-51.02)<.1&&std::abs(c(.3)-2.04)<.01&&c(.35)==0&&c(.5)==0);
  assert(c(0)==100&&c(0)<200000);                    // stop << critical gap
  assert(c(-.5)>c(0)&&std::isfinite(c(-.5)));        // signed, not abs
  double m=0;for(double v:{0.,.35,.35,.35})m+=c(v);  // numeric mean
  assert(std::abs(m/4-25)<1e-9);
  assert(!cruiseActive(true,1.4,1,0,1,0));           // goal off
  assert(!cruiseActive(false,5,1,0,1,0));            // crossing/no valid off
  assert(!cruiseActive(true,5,0,1,1,0));             // startup rotation off
  assert(cruiseActive(true,5,1,0,1,0));
}
```

**Caveats**
- A target of .35 biases the weighted MPPI average toward .3, but does not guarantee it. Confirm the raw OLS minimum stays ≥.3 over the straight runs.
- I chose mean-of-squares, not square-of-mean, so brief dips get penalized. A constant-speed run gives the same numbers either way.
- If late braking shows up in logs, lower the weight to 60. Do not touch the gate.

Skipped: ROS param for weight/target. Add when per-site tuning is needed.