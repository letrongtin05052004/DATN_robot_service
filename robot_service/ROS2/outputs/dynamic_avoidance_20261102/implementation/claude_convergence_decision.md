# Decision: APPROVE both changes as one explicit bugfix. Not a sweep.

Two separate defects, each with a stated invariant:

1. **Hierarchy bug (YAML).** The invariant is that native collision must outrank the custom critical gap. Today native collision normalizes to about 492, while the custom critical gap is about 200k, so the hierarchy is inverted. `collision_cost: 1e9` gives about 492k, which is greater than 200k plus the custom side, heading and cruise terms. This is the only value tested, and it is justified by the inequality, not by tuning. No further sweep.
2. **Cruise reachability bug (C++).** `cruiseActive` needs `passing`. At startup the body is 4.7m away, so no valid lane exists, and the existing finite objective (0.40 target, weight 200) can never apply. The far-conflict check below uses only existing quantities: horizon (`steps*dt`), the 0.40 target, `predictedGap`, `preferred_` and `radius_`. No new threshold.

Evidence classification, recorded as is:
- **1e9 single trial: FAIL.** Do not relabel it PASS. Near-pass clearance is fixed (0.282 gap, 0 contacts, 0 native fails). The only remaining failure is the startup crawl.
- **Warm-start effect of the large custom terms: UNPROVEN.** Not a cause, not cleared.
- **0.40 geometry and ceiling: falsified.** Stay reverted.

## `predictive_gap.hpp` (append)

```cpp
// Startup cruise eligibility: ego advancing straight down the path chord at the
// cruise target keeps >= preferred gap from the CV-predicted body for the WHOLE
// horizon. All bounds come from existing horizon/target/footprint/clearance.
// ponytail: straight-chord ego model; replace with path-arc rollout only if
// curved-start runtime evidence shows false eligibility.
inline bool conflictBeyondHorizon(double rx,double ry,double tx,double ty,double px,double py,
  double vx,double vy,double horizon,double dt,double preferred,double radius){
 const double n=std::hypot(tx,ty);
 if(!(dt>0.)||!std::isfinite(horizon)||!std::isfinite(n)||n<1e-6)return false;
 for(double v:{rx,ry,px,py,vx,vy,preferred,radius})if(!std::isfinite(v))return false;
 const double ux=tx/n,uy=ty/n,yaw=std::atan2(uy,ux);
 for(double t=0.;t<=horizon+1e-9;t+=dt)
  if(predictedGap(rx+ux*.40*t,ry+uy*.40*t,yaw,px,py,vx,vy,t,radius)<preferred)return false;
 return true;
}
```

## `predictive_critic.cpp` (replace `cruise_active` block)

```cpp
  // Startup only: no commit, no valid lane, every track's first CV conflict is
  // beyond the horizon. Invalid near-pass (conflict inside horizon) never enables.
  bool far_cruise=!passing&&commits_.empty()&&
    std::none_of(preferred_valid.begin(),preferred_valid.end(),[](bool v){return v;});
  for(size_t pi=0;pi<tracks.size()&&far_cruise;++pi){
   const auto & p=tracks[pi];
   far_cruise=adam_corridor_controller::conflictBeyondHorizon(rx,ry,path_tx,path_ty,
     p[0]+p[2]*age,p[1]+p[3]*age,p[2],p[3],steps*data.model_dt,data.model_dt,preferred_,radius_);
  }
  const bool cruise_active=adam_corridor_controller::cruiseActive(
    (passing||far_cruise)&&!crossing_veto,std::hypot(gx-rx,gy-ry),std::cos(yaw0),std::sin(yaw0),path_tx,path_ty);
```

Also add `far=%d` to the `ADAM terms` log line. The valid passing path stays unchanged. The early return on empty or stale tracks stays fail-safe.

## Check: `test/far_cruise_check.cpp`

```cpp
#include <cassert>
#include <cmath>
#include "adam_corridor_controller/predictive_gap.hpp"
using namespace adam_corridor_controller;
int main(){
 assert( conflictBeyondHorizon(0,0,1,0, 4.7,0,-.5,0, 2.4,.05,.5,.3)); // startup case
 assert(!conflictBeyondHorizon(0,0,1,0, 2.0,0,-.5,0, 2.4,.05,.5,.3)); // near: never
 assert(!conflictBeyondHorizon(0,0,1,0, 3.0,-.4,0,0, 2.4,.05,.5,.3)); // stopped close-ish in lane
 assert(!conflictBeyondHorizon(0,0,0,0, 4.7,0,-.5,0, 2.4,.05,.5,.3)); // no chord
 assert(!conflictBeyondHorizon(0,0,1,0, NAN,0,0,0, 2.4,.05,.5,.3));   // non-finite
}
```

Source check: `grep -c conflictBeyondHorizon` should show exactly 1 in the hpp and 1 in the cpp. `cruiseCost` and the weights stay byte-identical. The diff touches the hpp, the cpp and `collision_cost` only.

## Runtime gates

All must pass in one full run on the original stack (LiDAR, Smac, MPPI, Shim, CV, smoother, CM). No waiver.

1. 0 native fails and 0 contacts.
2. Conservative gap at least 0.10, proactive pass.
3. No speed failure: no crawl, startup at or under the 1.5s grace.
4. Goal and home both SUCCEEDED.
5. `far=1` appears only before the first commit, and never while a lane-blocked body is inside the horizon.

If this fails, stop guidance work. Next step is warm-start evidence: log `cwz0` and `vx1` for the first 2s with `far` forced to 0 vs 1. No new terms.

Skipped: path-arc rollout for curved starts. Add it only if `far=1` shows up mid-turn in logs. The lead can reject `far_cruise` alone and keep the 1e9 hierarchy fix.