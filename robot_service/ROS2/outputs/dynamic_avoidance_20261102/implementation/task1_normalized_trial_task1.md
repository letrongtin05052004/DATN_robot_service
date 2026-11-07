# Task1 fix report — normalized passing overshoot

## Change
`src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp`
```cpp
inline double passingOvershoot(double lateral,double lane=.75){
 // ponytail: fixed .10m scale; parameterize only if width profiles need it.
 return std::max(0.,lateral-lane)/.10;
}
```
Comment now states normalized excess (metres / .10), not metres.

`src/adam_corridor_controller/src/predictive_critic.cpp`: unchanged. Runtime path stays
`max(0, overshoot)` per sample then `side_weight_*overshoot*overshoot`; only the helper's
unit changed, so no code edit was needed (identical expression, identical control flow).

## Why
Physical overshoot cost was `35*.06² = .126`, negligible against PathFollow ≈10. With the
.10 m scale, `.06 m` overshoot is `.6` units and costs `35*.6² = 12.6`, comparable to
PathFollow. One-sided and finite: inside/at lane stays 0, a sample above the lane pays,
and a diver that returns by endpoint still pays via horizon max. Candidate above lane
.75 is pulled back by cost, not blocked by a hard constraint.

## TDD
RED first (tests updated before helper): 2 failed, 21 passed.
- `passingOvershoot(.865,.75)` = .115, expected 1.15
- `passingOvershoot(.80,.75)` = .05, expected .5
- `passingOvershoot(.90,.75)` = .15, expected 1.5
- `35*passingOvershoot(.86,.80)²` = .126, expected 12.6
- Mid-horizon max = .115, expected 1.15; side cost = .462875, expected 46.2875

GREEN: `colcon test` → 40 tests, 0 errors, 0 failures (test_predictive_gap 23/23,
test_corridor 13/13, test_prediction_layer 1/1).

## Tests touched
`src/adam_corridor_controller/test/test_predictive_gap.cpp`
- Renamed overshoot test to `InsideAndAtLaneZeroBeyondLaneIsNormalizedExcess`; expects
  1.15/.5/1.5 and asserts `35.*pow(passingOvershoot(.86,.80),2) == 12.6`.
- `MaxMidHorizonOvershootSurvivesEndpointReturn` expects overshoot 1.15, side cost 46.2875,
  keeps endpoint zero and finiteness assertion.

No new helper, config, or parameter. Others' files untouched.
