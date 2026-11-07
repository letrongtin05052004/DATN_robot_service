## Facts vs hypothesis

**Facts (log/code):**
- Commit side=+1, lane .70. Wall lethal row sits at odom y≈.675.
- Anchored line ≈-.42 plus lane .70 puts the target at y≈.28. Probe half .40 reaches ≈.68, so wall-side probes sit on the 254 row. Lane is marginal by construction.
- Invalid at 420.43 with live body -.53. Robot at y=.19, yaw=.14, wz=+.20, still turning toward wall. Native fails 0.9s later at y≈.20–.21.
- When `keep.valid==false`, the code leaves `side=occupied`, `selected_distance=side_distance_` (.80; log shows `lane=0.80`) and `valid=false`. The scoring loop then `continue`s, so deficit, heading, **and overshoot** all go to zero.
- `reuseCommit` already returns `{committed side, committed distance, false}` on all-blocked. The caller discards it.

**Hypothesis (not proven):**
- Overshoot is the only term that penalizes going wall-ward past the lane. Dropping it at invalidation leaves only native cost (weight 6, steep only near lethal) plus warm-start wz>0. MPPI keeps the wall-ward sweep until the predicted footprint corner hits the upper row. This matches the costdiag replay: corners at y .657–.663 in row [.650,.700).

**Root-cause decision:**
- Invalidation is binary. It deletes a *restraining* term (overshoot ceiling, pushes away from wall) along with *attracting* terms (deficit/heading, pull toward wall-side lane). Only the attraction is unsafe once the lane is invalid.
- Fix: decouple them.

## Rejected
- **Anchor EMA near-pass:** moves the reference that attraction terms read, and reintroduces the jitter the anchor exists to suppress. That is a tuning change, not a defect fix.
- **Delete custom terms:** bigger diff. The log shows custom totals are small (`def≤7.7`), and native fails while custom terms are *zero*. So outcompeting is not supported here.
- **Heading hold, new bounds, geometry re-tune, 1e9:** excluded.

## Diff (predictive_critic.cpp only)

```cpp
// decl next to preferred_valid:
std::vector<bool> preferred_valid,preferred_committed,preferred_ceiling;

// matched branch, replace `if(keep.valid){...}`:
bool ceiling=false;
side=keep.side;selected_distance=keep.distance;   // committed side/lane even when invalid
if(keep.valid){
 valid=(cr!=0.||sr!=0.);
 matched->commit(side,selected_distance,matched->born,px,py,p[2],p[3],now,cr,sr,gx,gy,gyaw);
} else {
 // ponytail: invalid lane keeps ONLY the committed overshoot ceiling (restraint,
 // no attraction). Lives exactly as long as the commit: TTL/goal/rewind/loss via
 // prepare(), plus passingCorridor end gate below. No new bounds.
 ceiling=(cr!=0.||sr!=0.);
}
// after push_backs (non-matched path pushes false):
preferred_ceiling.push_back(matched?ceiling:false);

// scoring loop:
if((cr==0.&&sr==0.)||(!preferred_valid[pi]&&!preferred_ceiling[pi]))continue;
if(!adam_corridor_controller::passingCorridor(...,preferred_committed[pi]))continue;
...
if(preferred_valid[pi]){ /* deficit block unchanged */ }
for(...){
 overshoot=std::max(overshoot,...);
 if(preferred_valid[pi])h+=...;++hn;
}
```

Notes on the diff:
- `ceiling` is declared before the `if(matched)` and defaults to false.
- Cruise, `passing`, deadline and lane-blocked logic stay keyed on `preferred_valid`, so they are unchanged.
- End conditions are explicit: commit TTL .6s, goal change, rewind, track loss, and body behind (`front<-radius`) via `passingCorridor`.

## Check (`test/ceiling_check.cpp`, plain asserts)

```cpp
#include <cassert>
#include "adam_corridor_controller/predictive_gap.hpp"
using namespace adam_corridor_controller;
int main(){
 auto all=[](double,double){return true;};
 auto r=reuseCommit(1.,.70,1.,.80,all);
 assert(!r.valid&&r.side==1.&&std::abs(r.distance-.70)<1e-9);   // ceiling uses committed lane, not .80
 // axis +x, side +1, lane .70: .05m wall-ward past lane pays, at-lane pays 0
 assert(passingObservedOvershoot(0.,.75,1.,0.,1.,r.distance)>.49);
 assert(passingObservedOvershoot(0.,.70,1.,0.,1.,r.distance)==0.);
}
```

## One sim experiment
- Same scenario, same .40 geometry/YAML/seed as the failed trial. This diff is the only variable.
- Log check: `ADAM terms valid=0 ... over>0` must appear after invalidation.

**Gate:**
- `native_failures=0`
- `contacts=0`
- `gap ≥ .28`
- `proactive_pass`
- `crawl_min ≥ .30`
- goal/home SUCCEEDED
- 90 tests + GPT source + new check PASS
- YAML collision 1e6 unchanged

**Falsifier:** native fails persist while `over>0` during invalid. Hypothesis rejected. Revert this diff and revert .40 geometry to the .28 baseline. No stacking.

Skipped: anchor EMA and term deletion. Revisit only after the falsifier triggers.