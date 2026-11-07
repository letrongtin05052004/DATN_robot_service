# Task 1 — Pure-pursuit passing heading (TDD report)

## Change
`passingHeadingPenalty(yaw, axis_yaw, lateral, side, lane=.75)` in `include/adam_corridor_controller/predictive_gap.hpp`:

```cpp
const double desired=axis_yaw+side*std::atan2(lane-lateral,.80);
return (1.-std::cos(std::remainder(yaw-desired,2.*M_PI)))/(1.-std::cos(.10));
```

Replaces the old `blend*(1-cos(yaw-axis_yaw))` cost, which was ~.2 at .2 rad and never asked for the lane. Now the reference heading turns in early on lane deficit, is parallel on the lane, countersteers past it, and is normalized by the .10 rad cone.

Caller `src/predictive_critic.cpp`: `side` passed; guidance lateral is the per-sample robot offset on the OBSERVED body line (`ox,oy` same as the overshoot term), not a velocity extrapolation. Removed unused `t/hx/hy` loop lines. `predictedGap` future forecast untouched. Weights unchanged (`heading_weight_=12`, side 35, cruise 200/.4, gateway/side/commit unchanged). No controller/planner switch, no new velocity command, no params, no new files.

## RED
New 5-arg tests + updated 4-arg stopped-axis test compiled against the old 4-arg signature:
`error: too many arguments to function 'passingHeadingPenalty(double,double,double,double)'` — build failed as intended.

## GREEN
`run_check(cpp)`: `100% tests passed, 0 tests failed out of 3` (`Summary: 64 tests, 0 errors, 0 failures, 0 skipped`), including the full `test_predictive_gap` suite.

## Quantitative coverage (asserted, not loosened)
- lane .80, lateral .80, yaw 0 => 0 (on lane, parallel).
- lateral .525: desired `atan2(.275,.80)~.3311`; matched heading 0 cost, flat heading `(1-cos(.3311))/(1-cos(.10))~10.86`.
- side -1 exact mirror for all lanes .70/.75/.80 and lateral set.
- lateral .90: desired < 0; cost(-.12) < cost(0) < cost(+.12).
- yaw .194 on lane: `3.75` normalized, `12*3.75~45`.
- initial yaw .6 vs desired => error .269, normalized `~7.2`.
- angle wrap: +-2pi invariant via `std::remainder`.
- stopped-passing forward (+x) and back (-x) explicit lane .80 side 1: aligned samples 0.
- arrival at lane .70/.75/.80: yaw 0 => 0, +-.1 rad => exactly 1.

## Scope
Owned files only: hpp, cpp, existing gtest. No Git, sim, deps, config, new files. Actual runtime behaviour still decides; no guarantee.
