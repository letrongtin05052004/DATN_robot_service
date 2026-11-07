**Decision: option B, heading-only hold while commit invalid.** No new lane depth, no `.80` restore, no cost-unit change, no mask before this trial.

**Why B, from your data**
- At T0 `(2.219,.222,yaw .069)` the footprint is clear (zero lethal). A straight pose at y≈.30 fits between the body top edge (-.05) and the wall bottom edge (.65): width .52 inside a .70 gap.
- The representatives collide because of **yaw**, not lateral position. At yaw ≈.5, front-left reach is .27·sin + .26·cos ≈ .36, so y .30 + .36 = .66, which enters the `.675` row. At yaw ≈.07 the same y is clear.
- Warmstart `w≈.27–.31` held for 0.9–1.75 s gives Δyaw ≈ .3–.5. That matches the first-hit window (k17–34) and the representative yaws.
- When all lanes are blocked, `reuseCommit` returns invalid. That removes heading, deficit and overshoot terms, and cruise. Gap cost still pushes away from the body (left), and nothing penalizes continued left yaw.
- Last blocked log is 50.7 (throttled 1 s); fails are 51.035–51.164. Invalid guidance at the fail is **likely, not proven**. The diff below logs it unthrottled.
- Option A changes which lanes exist. It does not address yaw momentum when every lane is blocked.
- Option C stays blocked behind your mask gate. Nothing here needs it.

**Diff (`AdamPredictiveCritic` only)**
```cpp
// lane loop: next to preferred_valid
std::vector<bool> preferred_hold;           // decl with others
bool hold=false;
if(matched){
  auto keep=...;
  if(keep.valid){...}
  else hold=(cr!=0.||sr!=0.);   // commit kept, every lane blocked
}
...
preferred_hold.push_back(hold);

// batch side loop: replace the `!preferred_valid[pi]` continue
const bool hold=preferred_hold[pi];
if((cr==0.&&sr==0.)||(!preferred_valid[pi]&&!hold))continue;
if(!passingCorridor(...,preferred_committed[pi]))continue;
if(hold){
  // ponytail: axis-parallel heading hold only while every committed lane is
  // blocked; no lane, deficit, overshoot or cruise. Upgrade to a lane return
  // reference only if held fails persist.
  double h=0.;size_t hn=0;
  for(size_t i=0;i<steps;i+=2){
    // lateral==lane makes desired == axis yaw
    h+=passingHeadingPenalty(data.trajectories.yaws(b,i),std::atan2(sr,cr),1.,1.,1.);++hn;
  }
  const double hc=heading_weight_*h/std::max<size_t>(hn,1);
  side_cost+=hc;dbg_heading+=hc;
  continue;
}

// after the batch loop, unthrottled, only on native all-collide
if(data.fail_flag)
  RCLCPP_WARN(logger_,"ADAM FAILCTX now=%.3f valid=%d hold=%d committed=%d lane=%.2f head_best=%.2f",
    now,preferred_valid[0]?1:0,preferred_hold[0]?1:0,preferred_committed[0]?1:0,
    preferred_distances[0],terms[best][3]);
```

Check that `AdamPredictiveCritic` is listed **after** `CostDiagCritic` in `critics:`. Otherwise `fail_flag` is not set yet when `FAILCTX` runs.

Hold is bounded by the existing commit lifetime: TTL, rewind, goal change and loss already clear it. Crossing and uncommitted bodies never hold. Cruise gating is unchanged because `passing` still requires `preferred_valid`. Cost ceiling: yaw .5 costs ≈24.5 × 12 ≈ 294, far below the 1e6 collision cost and 200k critical gap. It cannot override physical costs.

**Self-check (one file, assert)**
```cpp
#include "adam_corridor_controller/predictive_gap.hpp"
#include <cassert>
using namespace adam_corridor_controller;
int main(){
  assert(passingHeadingPenalty(0.,0.,1.,1.,1.)<1e-12);                // parallel free
  assert(passingHeadingPenalty(.5,0.,1.,1.,1.)>20.);                  // wall-ward yaw paid
  assert(std::abs(passingHeadingPenalty(.5,0.,1.,1.,1.)-passingHeadingPenalty(-.5,0.,1.,1.,1.))<1e-12); // no side bias
  assert(12.*passingHeadingPenalty(.5,0.,1.,1.,1.)<1e4);              // finite, below gap/collision
}
```

**Acceptance (next opposing run, then stopped / crossing / static unchanged)**
- Goal and Home SUCCESS, contact 0, min gap ≥ .25, proactive coverage PASS, straight PASS.
- `COSTDIAG FAIL_HEADER` count 0 (was 3).
- Every `FAILCTX` line read and reported, whatever it shows.
- Speed: report crawl samples and min speed in the 51.0–51.6 window. Speed PASS is the goal. Hold disables cruise, so crawl may persist; that is a known risk, not a reason to widen this fix.
- Crossing: hold count 0, since crossing bodies never commit.
- Stopped and static: no new lane changes, no contact.

**What refutes B**
- A fail with `valid=1 hold=0`: invalidation is not the cause. The guidance hierarchy itself is suspect, so move to the mask gate below.
- A fail with `hold=1`: heading hold is too weak against warmstart momentum. Do not raise the weight; move to the mask gate.
- Fails gone but `head_best` dominant and the robot stalls nose-straight short of the body: the hold over-constrains. Revert and report.

**Mask gate (only if refuted; diagnostics only, no behavior change)**

In `CostDiagCritic::score`:
- Before `CostCritic::score`, copy `pre = data.costs`. After it, compute `delta = data.costs - pre`.
- Per batch: `coll = delta >= collision_cost_`.
- Log `n_coll`, `n_free`, `min_delta_free`, `min_delta_coll`.

At the end of `AdamPredictiveCritic::score` (last critic):
- Log `min data.costs` over free batches and over collided batches, plus `best_is_coll`.
- Label the output "pre-softmax, NOT the final weight", since the gamma noise term is added later.

The gate for option C (cost-unit trial) passes only if collided batches beat free batches on cost while `n_free > 0`.

**Reviewer risks**
- `FAILCTX` reports track 0 only. With multiple tracks the context can be wrong.
- If MPPI's fail-reset zeroes the warmstart, failures can still happen within the hold window.

Skipped: oriented lane probe and `.80` restore; add only if hold-free invalid windows recur with straight poses still clear.