**Decision: one bounded experiment, two stages in the same run. Stage A only instruments (scoring stays bit-identical). Stage B swaps guidance under a flag. If Stage A shows no feasible ≥.30 m/s batch, stop scope. Do not run Stage B.**

## Physical feasibility, worked from the report numbers

- Corridor: wall faces at 9.825 and 12.225, so 2.40 m wide.
- Person line: selected .80 lane puts robot at y 10.225, so person is near y 11.025.
- Parallel robot half-width is .26.
- Wall constraint: center y ≥ 9.825+.26 = 10.085, plus costmap margin.
- Person constraint with critical .10: |y−py| ≥ .26+.30+.10 = .66, so y ≤ 10.365.
- Static band: [10.085+m, 10.365], about .28 m minus inflation margin. Narrow but nonzero.

The current probe samples lateral ±.28 around the lane center, landing at y 9.945, which is .12 m from the wall face. That is inside the inscribed .26 radius, so cost 254 there is expected, not a sign the footprint collides. Fixing the probe/footprint mismatch is a correctness fix, not a safety reduction. The real footprint check stays in CostCritic.

The more likely gap explosion (206772, which means below critical): `predictedGap` extrapolates the live transverse velocity of ~.173 m/s over a 2.4 s horizon. That moves the person ~.41 m sideways, straight into the only feasible band, so every batch looks infeasible.

Stage A must separate three possible infeasibility sources:

- **Forecast:** forecast person enters the band.
- **Costmap:** native collision.
- **Probe:** probe/footprint mismatch.

Neither forecast nor the costmap constraint may be dropped.

## Stage A: instrumentation only (no score change)

Add to `predictive_gap.hpp`:

```cpp
// Per-batch raw constraint record, before any weighting.
struct BatchDiag {double v_min1s,min_gap,min_gap_t;bool native_collision;double wall_clear;};
// Feasible lateral band at the body's along-position: footprint-true, not probe-true.
// Scans costmap cells for lethal (>=253 inscribed) along the lateral line; returns [lo,hi]
// in corridor-lateral coords, lo>hi means infeasible.
template<class CostAt>
inline std::array<double,2> lateralBand(double cx,double cy,double cr,double sr,double half_w,
  double body_lat,double body_need,CostAt cost,double reach=1.5,double res=.025){
 double lo=-reach,hi=reach;
 for(double l=0.;l<=reach;l+=res){if(cost(cx-sr*l,cy+cr*l)>=253){hi=std::min(hi,l-half_w);break;}}
 for(double l=0.;l<=reach;l+=res){if(cost(cx+sr*l,cy-cr*l)>=253){lo=std::max(lo,-l+half_w);break;}}
 // ponytail: single lateral line at the body's along-position; sample along +-.3 if walls vary.
 // Remove person exclusion interval [body_lat-body_need, body_lat+body_need]; keep larger side.
 const double a=body_lat-body_need,b=body_lat+body_need;
 const std::array<double,2> L{lo,std::min(hi,a)},R{std::max(lo,b),hi};
 return (L[1]-L[0]>=R[1]-R[0])?L:R;
}
```

In `score()`, read-only, throttled at 10 Hz during encounters:

- `band=[lo,hi]` with `half_w=.26`, `body_need=.66`, at the **live** and the **forecast-at-deadline** body.
- Batch counts:
  - `n_fast` = batches with `min(vx[1..1s]) ≥ .30`
  - `n_fast_safe` = `n_fast` with `min_gap ≥ critical_` and native cost < 1e6
  - `n_fast_safe_noforecast` = same, but gap computed with the person held at the age-compensated position, **diagnostic only, never scored**
- Executed `cmd_vel` alongside `data.state.vx(best,1)`.

Read Stage A:

| Observation near 395.7–396.1 | Verdict |
|---|---|
| `n_fast_safe=0` and `n_fast_safe_noforecast=0`, band empty | Geometry/costmap infeasible. **Scope stop**: .30 m/s strict is not achievable with this map and inflation without lowering safety. Report it. |
| `n_fast_safe=0`, `noforecast>0` | Forecast is the blocker. **Scope stop for controller.** Next item is perception: lateral-velocity filtering/covariance in the tracker, not the critic. |
| `n_fast_safe>0` but executed <.30 or optimizer fails | Guidance conflict confirmed. Proceed to Stage B. |
| Startup 391.3: `n_fast_safe>0`, heading term dominant | Same, Stage B. |

## Stage B: single-reference guidance (flag `guidance_mode: corridor_ref`, default `legacy`)

Remove under the flag: the deficit, overshoot, heading pursuit, anchor settle, and the probe lane selection. Keep unchanged: the gap cost, crossing veto, cruise, CostCritic, CM, the guard, and every threshold.

One reference:

- **Route:** original route polyline captured at goal acceptance (`data.path` on first cycle after `goalChanged`), stored in odom/global frame and re-expressed through TF each cycle.
- **Offset:** `off(s)` = the committed side times `clamp(midpoint of band toward the side, band)` inside the passing envelope (front ∈ [−rear_extent, 4.5]), cosine ramp over .8 m in and out, 0 elsewhere.
- **Empty band:** no offset and no preference, so the robot is free to stop. No forced speed.

```cpp
// Squared lateral error to the offset original route, mean over every 2nd step. No heading term.
inline double refLateralCost(double ex_over_scale_sum,std::size_t n){return n?ex_over_scale_sum/n:0.;}
// lateral error of point (x,y) to polyline segment nearest, signed left-positive
double lateralToPolyline(const std::vector<std::array<double,2>>& ref,double x,double y,double* s_out);
inline double rampOffset(double front,double rear,double off){
 if(front>4.5||front< -rear-.8)return 0.;
 const double in=std::clamp((4.5-front)/.8,0.,1.),out=std::clamp((front+rear+.8)/.8,0.,1.);
 return off*.5*(1-std::cos(M_PI*std::min(in,out)));
}
```

Critic cost: `ref_weight_ * mean(((lat−off)/.10)²)`, with `ref_weight_=35` reusing `side_weight_`.

**Must run when tracks are empty too.** The current early return on idle is exactly why post-pass drift goes uncorrected. Move the reference term above the `tracks.empty()` return.

Self-check (`test/ref_check.cpp`, plain asserts):

```cpp
#include <cassert>
#include "adam_corridor_controller/predictive_gap.hpp"
int main(){using namespace adam_corridor_controller;
 assert(rampOffset(10,.6,.4)==0.); assert(std::abs(rampOffset(2,.6,.4)-.4)<1e-9);
 auto free=[](double,double){return 0;};
 auto b=lateralBand(0,0,1,0,.26,.80,.66,[&](double,double y){return std::abs(y)>1.2?254:0;});
 assert(b[0]<b[1] && b[1]<=.80-.66+1e-9);              // robot stays .66 off person line
 auto e=lateralBand(0,0,1,0,.26,.20,.66,[&](double,double y){return std::abs(y)>.6?254:0;});
 assert(e[0]>e[1]-1e-9 || e[1]-e[0]<.1);               // too narrow: reported, not forced
 (void)free;}
```

## Gazebo run (one launch, opposing scenario, same seed/spawn)

1. Run legacy with Stage A diagnostics enabled. Confirm scoring is identical: same terms as the existing log within float noise.
2. Apply the Stage A verdict. If it says stop, write the infeasibility report with band numbers and batch counts, then end.
3. Otherwise relaunch with `guidance_mode:=corridor_ref`, same scenario.

Pass criteria for candidate, **all** required:

- **Safety:** physical padded gap ≥ .298 (≥ legacy), no contact, CM never exempted, zero stationary-near.
- **Speed:** no crawl samples below .30 in the speed-gated window, against the unchanged threshold.
- **Optimizer:** zero "optimizer failure/reset" between 395 and 397.
- **Route:** original-route error ≤ .05 m for ≥ 3 s at .50–.60 m/s post-pass. Measure against the **original** plan, never a refreshed one.
- **Score:** goal SUCCESS, proactive PASS, 134 + 89 tests still PASS.

Any fail falsifies the hypothesis. Revert the flag to `legacy` and report which criterion broke.

**Scope:** passing one opposing run does not prove a fix. Stopped and crossing scenarios must repeat before any claim. Optimizer infeasibility may still come from tracker forecast noise, and that would be a perception fix, outside this experiment.

Skipped: along-varying band sampling and the tracker lateral-velocity filter. Add them when Stage A shows wall-profile or forecast blocking.