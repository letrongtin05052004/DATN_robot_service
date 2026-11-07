## Decision

Do not keep 1e9. Restore and keep `collision_cost: 1000000.0` (already rolled back). Fix the wall failure with geometry instead. Do not relabel the scalar trial as PASS.

Two reasons:
1. **1e9 caused the startup crawl.** The 1e6 baseline at the same heading had no startup crawl. The 1e9 trial crawled only at startup. Observed acceleration was Δv .088 over .556s, about .16 m/s². Limits allow .4 m/s² (`ax_max`, smoother `max_accel`). So the crawl was a controller choice, not a physical limit. 1e9 is a weight change and its gate failed, so it is rejected. No hierarchy re-justification.
2. **The wall failure has a concrete geometric root.** The lane probe in `predictive_critic.cpp` checks lateral ±.28 and along ±.30, which assumes an axis-aligned footprint. `passingHeadingPenalty` asks for yaw up to `atan2(.8,.8)` = 45° during the lane change. At that yaw the padded corner extent is `.27·sin45+.26·cos45 = .375` m, which is more than .28. This matches costdiag: a future corner reaches the upper wall row at t .90–1.75s, while the current footprint is clean. The probe accepted lane .8 because it could not see the corner sweep.

Audit anomaly, check before trusting the gate: first crawl sample is 31.913, but start 30.468 + 1.5 = 31.968. That sample is inside the grace window. Confirm which timestamp the auditor uses as the grace anchor. Do not change the 1.5s value; only report the anchor.

## Diff (Gemini)

`include/adam_corridor_controller/predictive_gap.hpp`, add near `passingLane`:
```cpp
// Lane probe half-extent: circumscribed padded footprint hypot(.27,.26)=.375
// plus half a .05 cell, since native collision fires on boundary-cell overlap.
// Heading guidance yaws up to 45deg mid-lane-change; .28 missed corner sweep.
// ponytail: fixed footprint/res; derive from costmap footprint if either changes.
inline constexpr double kLaneProbeHalf=.40;
```

`src/predictive_critic.cpp`, in the `probe` lambda:
```cpp
for(double along:{-kLaneProbeHalf,0.,kLaneProbeHalf})for(double lateral:{-kLaneProbeHalf,0.,kLaneProbeHalf}){
```
(use `adam_corridor_controller::kLaneProbeHalf`)

Leave everything else alone: lane .8, .75 fallback, never deeper, gates, MPPI/Smac/Shim/smoother/CM, CV, radii, YAML (1e6).

## Test: `test/test_probe_extent.cpp`
```cpp
#include <cassert>
#include <cmath>
#include "adam_corridor_controller/predictive_gap.hpp"
int main(){
 const double hx=.26+.01,hy=.25+.01;            // footprint + padding
 for(double yaw=0;yaw<=M_PI/4+1e-9;yaw+=.01){    // guidance max atan2(.8,.8)
  const double c=std::abs(std::cos(yaw)),s=std::abs(std::sin(yaw));
  assert(hx*s+hy*c+.025<=adam_corridor_controller::kLaneProbeHalf); // lateral
  assert(hx*c+hy*s+.025<=adam_corridor_controller::kLaneProbeHalf); // along
 }
}
```
- RED: with .28 inlined, the assert fails at yaw≈0.
- GREEN: passes with .40.
- Add to CMake with `ament_add_gtest`-free `add_executable` + `add_test`.

## Runtime acceptance (sim, same heading as baseline, 1e6)
- `native_failures` = 0 for the entire run (baseline fail at 51.035 is gone).
- `proactive_pass`, `robot_contact_samples`=0, min footprint clearance ≥ .2766.
- `speed_pass` true with the 1.5s grace unchanged.
- `straight_longest` ≥ prior; goal and Home SUCCEEDED; recoveries 0.

If every lane is blocked at that spot, preference goes invalid and the robot may crawl mid-pass. Report it as FAIL. No tuning.

## If startup crawl reappears at 1e6
Physics allows it: an aligned start reaches .3 m/s in about .75s at .4 m/s², so 1.5s is feasible. Strict 1.5s becomes impossible only if RotationShim must rotate first (path heading error > `angular_dist_threshold` .50 rad). For example, rotating .5+ rad at .4 rad/s plus acceleration exceeds 1.5s.

Evidence needed, all from existing logs/bags (no new instrumentation):
- initial heading error vs path
- `/cmd_vel` linear.x and angular.z from 30.55 to 32.5
- `ADAM terms` line (`cruise` flag, `head` term)

If shim rotation explains the delay, apply the user-permitted startup exception. The binding gate stays fixed.

Skipped: per-footprint-polygon probe; add only if a non-axis-aligned wall defeats the 3×3 grid.